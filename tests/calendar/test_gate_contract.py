import copy
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from functools import partial
from unittest import mock

from tests.calendar.helpers import FIXTURE, NOW, NOW_REAL, REAL, ROOT, edit_items, load_real, load_snapshot, mutate
from tools.calendar import gate
from tools.calendar.build import build as _build
from tools.calendar.run import main as run_main

build = partial(_build, allow_synthetic=True)  # solo para las fixtures SINTÉTICAS; la captura real usa _build tal cual


def leer(path):
    with open(path, 'rb') as f:
        return f.read()


class Compuerta(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp(prefix='cal-gate-')
        self.snap = load_snapshot()
        self.addCleanup(shutil.rmtree, self.out, True)

    def correr(self, snap, now=NOW, decisions=None):
        cand = build(snap, gate.read_json(os.path.join(self.out, 'latest.json')),
                     gate.read_json(os.path.join(self.out, 'latest.evidence.json')), decisions, now)
        return cand, gate.publish(cand, self.out, now.strftime('%Y%m%dT%H%M%SZ'))

    def test_primera_publicacion(self):
        cand, res = self.correr(self.snap)
        self.assertEqual(res['action'], 'published')
        doc = json.loads(leer(os.path.join(self.out, 'latest.json')))
        self.assertEqual(doc['schema'], 'unphu-calendar/1')
        self.assertEqual(len(doc['events']), 131)  # 118 de las tablas + 13 POMA/PACE de Santo Domingo
        self.assertTrue(os.path.exists(os.path.join(self.out, 'latest.evidence.json')))
        self.assertTrue(os.path.exists(os.path.join(res['candidateDir'], 'review.md')))
        self.assertEqual(gate.validate_contract(doc), [])

    def test_sin_cambios_no_reescribe(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        _c, res = self.correr(self.snap, NOW + datetime.timedelta(hours=1))
        self.assertEqual(res['action'], 'unchanged')
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)

    def test_bloqueo_deja_la_ultima_version_intacta(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        antes_ev = leer(os.path.join(self.out, 'latest.evidence.json'))
        malo = mutate(self.snap, old='<span>04/03/27</span>', new='<span>06/03/27</span>')
        _c, res = self.correr(malo, NOW + datetime.timedelta(hours=1))
        self.assertEqual(res['action'], 'blocked')
        self.assertTrue(res['reasons'])
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)
        self.assertEqual(leer(os.path.join(self.out, 'latest.evidence.json')), antes_ev)
        self.assertTrue(os.path.exists(os.path.join(res['candidateDir'], 'candidate.json')))  # se guarda para revisión

    def test_poma_excluido_publica_el_resto_y_no_borra_la_version_anterior(self):
        self.correr(self.snap)
        sin = edit_items(self.snap, lambda items: [r for r in items if not r['label'].startswith('POMA')])
        _c, res = self.correr(sin, NOW + datetime.timedelta(hours=1))
        self.assertEqual(res['action'], 'published')
        doc = json.loads(leer(os.path.join(self.out, 'latest.json')))
        self.assertFalse([e for e in doc['events'] if e['id'].startswith('poma-')])
        hist = os.listdir(os.path.join(self.out, 'history'))
        self.assertTrue(any(h.endswith('.json') and not h.endswith('.evidence.json') for h in hist))
        previo = json.loads(leer(os.path.join(self.out, 'history', [h for h in hist if not h.endswith('.evidence.json')][0])))
        self.assertEqual(len([e for e in previo['events'] if e['id'].startswith('poma-')]), 13)  # la anterior se conserva íntegra

    def test_version_mas_antigua_se_rechaza(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        cand, res = self.correr(self.snap, NOW - datetime.timedelta(days=1))
        # mismo contenido y fecha anterior: es 'stale' (más antigua) y no se publica
        self.assertEqual(res['action'], 'blocked')
        self.assertIn('más antiguo', ' '.join(res['reasons']))
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)

    def test_misma_fecha_con_contenido_distinto_se_rechaza(self):
        self.correr(self.snap)
        otro = mutate(self.snap, old='<span>14/04/27</span>', new='<span>15/04/27</span>')
        otro = edit_items(otro, lambda items: [dict(r, date='2027-04-15') if r['label'].startswith('Matriculación en Línea (Nuevo') and r['date'] == '2027-04-14' else r for r in items])
        _c, res = self.correr(otro, NOW)
        self.assertEqual(res['action'], 'blocked')
        self.assertIn('Misma fecha', ' '.join(res['reasons']))

    def test_escritura_atomica_si_falla_el_reemplazo(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        otro = edit_items(self.snap, lambda items: [r for r in items if not r['label'].startswith('POMA')])
        with mock.patch('tools.calendar.gate.os.replace', side_effect=OSError('disco lleno')):
            with self.assertRaises(OSError):
                self.correr(otro, NOW + datetime.timedelta(hours=2))
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)
        self.assertEqual([f for f in os.listdir(self.out) if f.startswith('.tmp-')], [])  # sin temporales huérfanos

    def test_error_de_estructura_aborta_sin_tocar_latest(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        roto = tempfile.mkdtemp(prefix='cal-snap-')
        self.addCleanup(shutil.rmtree, roto, True)
        shutil.copytree(FIXTURE, roto, dirs_exist_ok=True)
        p = os.path.join(roto, 'santo-domingo.dom.html')
        with open(p, encoding='utf-8') as f:
            t = f.read()
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t.replace('id="section-pagos"', 'id="section-otra"'))
        rc = run_main(['--snapshot', roto, '--out', self.out, '--now', '2026-12-17T10:00:00Z'])
        self.assertEqual(rc, 3)
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)

    def test_instantanea_inexistente_aborta(self):
        rc = run_main(['--snapshot', os.path.join(self.out, 'no-existe'), '--out', self.out, '--now', '2026-12-17T10:00:00Z'])
        self.assertEqual(rc, 3)
        self.assertFalse(os.path.exists(os.path.join(self.out, 'latest.json')))

    def test_cli_codigos_de_salida(self):
        with mock.patch('tools.calendar.run.build', build):  # permite construir la fixture sintética
            self.assertEqual(run_main(['--snapshot', FIXTURE, '--out', self.out, '--now', '2026-12-16T21:30:00Z']), 0)
            self.assertEqual(run_main(['--snapshot', FIXTURE, '--out', self.out, '--now', '2026-12-16T22:30:00Z']), 0)  # sin cambios

    def test_la_cli_nunca_publica_una_instantanea_sintetica(self):
        rc = run_main(['--snapshot', FIXTURE, '--out', self.out, '--now', '2026-12-16T21:30:00Z'])
        self.assertEqual(rc, 2)
        self.assertFalse(os.path.exists(os.path.join(self.out, 'latest.json')))
        cand = os.path.join(self.out, 'candidates', '20261216T213000Z')
        self.assertTrue(os.path.exists(os.path.join(cand, 'review.md')))  # queda para revisión, pero no se publica
        with open(os.path.join(cand, 'review.md'), encoding='utf-8') as f:
            self.assertIn('instantanea_sintetica', f.read())

    def test_decisions_json_valida_pero_no_toca_poma(self):
        c0, _ = self.correr(self.snap)
        eid = next(e['id'] for e in c0['contract']['events'] if e['id'].startswith('web-'))
        dec = {'validate': [{'id': eid, 'by': 'revisora', 'at': '2026-12-17'}]}
        _c, res = self.correr(self.snap, NOW + datetime.timedelta(hours=1), dec)
        self.assertEqual(res['action'], 'published')  # el contenido cambió (status): versión nueva
        doc = json.loads(leer(os.path.join(self.out, 'latest.json')))
        self.assertEqual(next(e for e in doc['events'] if e['id'] == eid)['status'], 'validated')

    def test_contrato_invalido_no_se_publica(self):
        cand = build(self.snap, now=NOW)
        cand['contract']['events'][0]['affectsClasses'] = True
        res = gate.publish(cand, self.out, 'x')
        self.assertEqual(res['action'], 'blocked')
        self.assertFalse(os.path.exists(os.path.join(self.out, 'latest.json')))

    def test_validate_contract_rechaza_lo_que_instValidate_rechaza(self):
        base = build(self.snap, now=NOW)['contract']
        for campo, valor in (('generatedAt', '2026-12-16 20:31:37'), ('generatedAt', '2026-02-30T20:31:37Z'), ('schema', 'otro/1')):
            d = json.loads(json.dumps(base))
            d[campo] = valor
            self.assertTrue(gate.validate_contract(d), (campo, valor))
        d = json.loads(json.dumps(base))
        d['events'] = []
        self.assertTrue(gate.validate_contract(d))


def _extraer_validador():
    """Extrae de index.html (sin modificarlo) el código real de instValidate y sus dependencias."""
    with open(os.path.join(ROOT, 'index.html'), encoding='utf-8') as f:
        html = f.read()
    mk = re.search(r'^const mk=.*$', html, re.M).group(0)
    pd = re.search(r'^const pd=.*$', html, re.M).group(0)
    a = html.index("const INST_OFICIAL=")
    b = html.index('/* Compara dos listas')
    return mk + '\n' + pd + '\n' + html[a:b]


@unittest.skipUnless(shutil.which('node'), 'node no está disponible')
class ContratoContraInstValidate(unittest.TestCase):
    def test_salida_aceptada_por_instValidate_real(self):
        doc = _build(load_real(), now=NOW_REAL)['contract']  # captura REAL de Santo Domingo, sin allow_synthetic
        js = _extraer_validador() + '''
const raw = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
const v = instValidate(raw);
console.log(JSON.stringify({ok: v.ok, error: v.error, n: v.events.length, skipped: v.skipped.length, dups: v.dups.length,
  statuses: [...new Set(v.events.map(e => e.status))], affects: [...new Set(v.events.map(e => e.affectsClasses))],
  gen: v.meta && v.meta.generatedAt, otras: v.events.filter(e => e.catKey === 'otras').length}));
'''
        d = tempfile.mkdtemp(prefix='cal-contract-')
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, 'v.js'), 'w', encoding='utf-8') as f:
            f.write(js)
        with open(os.path.join(d, 'doc.json'), 'w', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False)
        r = subprocess.run(['node', os.path.join(d, 'v.js'), os.path.join(d, 'doc.json')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(out['ok'], out['error'])
        self.assertEqual(out['n'], len(doc['events']))
        self.assertEqual(out['skipped'], 0)
        self.assertEqual(out['dups'], 0)
        self.assertEqual(out['statuses'], ['pending'])  # ninguno validated: ninguno puede suspender clases
        self.assertEqual(out['affects'], [False])
        self.assertEqual(out['gen'], doc['generatedAt'])

    def test_ningun_evento_suspende_clases(self):
        doc = build(load_snapshot(), now=NOW)['contract']
        js = _extraer_validador() + '''
const raw = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
const v = instValidate(raw);
const off = v.events.some(e => e.status === 'validated' && e.affectsClasses);
console.log(JSON.stringify({off}));
'''
        d = tempfile.mkdtemp(prefix='cal-contract-')
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, 'v.js'), 'w', encoding='utf-8') as f:
            f.write(js)
        with open(os.path.join(d, 'doc.json'), 'w', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False)
        r = subprocess.run(['node', os.path.join(d, 'v.js'), os.path.join(d, 'doc.json')], capture_output=True, text=True, timeout=60)
        self.assertFalse(json.loads(r.stdout.strip().splitlines()[-1])['off'])


def _sha_archivos_fuera_de_la_fase():
    """SHA-256 de todos los archivos del repositorio salvo .git y lo que la fase sí produce (tools, tests, docs, data)."""
    out = {}
    for raiz, dirs, archivos in os.walk(ROOT):
        rel = os.path.relpath(raiz, ROOT)
        top = rel.split(os.sep)[0]
        if top in ('.git', 'tools', 'tests', 'docs', 'data', '__pycache__', 'node_modules'):
            dirs[:] = []
            continue
        for a in archivos:
            p = os.path.join(raiz, a)
            with open(p, 'rb') as f:
                out[os.path.relpath(p, ROOT)] = hashlib.sha256(f.read()).hexdigest()
    return out


class ConLaCapturaReal(unittest.TestCase):
    """El pipeline completo sobre la captura REAL de Santo Domingo (2026-12-16)."""

    def setUp(self):
        self.out = tempfile.mkdtemp(prefix='cal-real-')
        self.addCleanup(shutil.rmtree, self.out, True)
        self.snap = load_real()

    def correr(self, snap, now=NOW_REAL):
        cand = _build(snap, gate.read_json(os.path.join(self.out, 'latest.json')),
                      gate.read_json(os.path.join(self.out, 'latest.evidence.json')), None, now)
        return cand, gate.publish(cand, self.out, now.strftime('%Y%m%dT%H%M%SZ'))

    def test_publica_la_captura_real(self):
        cand, res = self.correr(self.snap)
        self.assertEqual(res['action'], 'published', res['reasons'])
        self.assertEqual(cand['summary'], {'eventos': 131, 'eventosTabla': 118, 'eventosPoma': 13, 'pomaIncluido': True, 'bloqueos': 0,
                                           'incidencias': {'bloquea': 0, 'excluye_poma': 0, 'info': 0}})
        doc = json.loads(leer(os.path.join(self.out, 'latest.json')))
        self.assertEqual(doc['schema'], 'unphu-calendar/1')
        self.assertEqual(gate.validate_contract(doc), [])
        self.assertTrue(all(e['affectsClasses'] is False and e['status'] == 'pending' for e in doc['events']))

    def test_el_json_real_no_contiene_eventos_artificiales_ni_de_la_vega(self):
        cand, _res = self.correr(self.snap)
        sinteticos = {e['id'] for e in build(load_snapshot(), now=NOW)['contract']['events'] if e['id'].startswith('poma-')}
        for e in cand['contract']['events']:
            self.assertNotIn(e['id'], sinteticos)  # los ids de POMA/PACE sintéticos son 'fx....'
            self.assertNotIn('la vega', e['title'].lower(), e['title'])
            self.assertNotIn('example', e['title'].lower(), e['title'])
        self.assertFalse(cand['evidence']['synthetic'])
        self.assertEqual(cand['evidence']['scope'], 'santo-domingo')
        # mismos hashes que declara el meta.json de la captura real
        h = cand['evidence']['source']['views']['santo-domingo']
        self.assertEqual(h['rawSha256'], self.snap['meta']['views']['santo-domingo']['rawSha256'])

    def test_conserva_la_ultima_version_valida_ante_un_error_de_extraccion(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        antes_ev = leer(os.path.join(self.out, 'latest.evidence.json'))
        malo = copy.deepcopy(self.snap)
        malo['views']['santo-domingo']['dom'] = malo['views']['santo-domingo']['dom'].replace('11/01/27', '45/13/27', 1)
        _c, res = self.correr(malo, NOW_REAL + datetime.timedelta(hours=1))
        self.assertEqual(res['action'], 'blocked')
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)
        self.assertEqual(leer(os.path.join(self.out, 'latest.evidence.json')), antes_ev)

    def test_seccion_incompleta_aborta_y_conserva(self):
        self.correr(self.snap)
        antes = leer(os.path.join(self.out, 'latest.json'))
        roto = copy.deepcopy(self.snap)
        dom = roto['views']['santo-domingo']['dom']
        roto['views']['santo-domingo']['dom'] = dom.replace('id="section-pagos"', 'id="section-otra"')
        with self.assertRaises(Exception) as cm:
            _build(roto, now=NOW_REAL + datetime.timedelta(hours=1))
        self.assertEqual(type(cm.exception).__name__, 'StructureError')
        self.assertEqual(leer(os.path.join(self.out, 'latest.json')), antes)

    def test_si_falla_poma_se_publican_las_demas_categorias(self):
        self.correr(self.snap)
        sin = copy.deepcopy(self.snap)
        sin['views']['santo-domingo']['raw'] = '<html><body>sin datos embebidos</body></html>'
        cand, res = self.correr(sin, NOW_REAL + datetime.timedelta(hours=1))
        self.assertEqual(res['action'], 'published', res['reasons'])
        self.assertFalse(cand['summary']['pomaIncluido'])
        self.assertEqual(cand['summary']['eventosTabla'], 118)
        doc = json.loads(leer(os.path.join(self.out, 'latest.json')))
        self.assertFalse([e for e in doc['events'] if e['id'].startswith('poma-')])
        self.assertTrue(any('poma_sin_datos_embebidos' == i['code'] for i in cand['incidents']))
        hist = [h for h in os.listdir(os.path.join(self.out, 'history')) if not h.endswith('.evidence.json')]
        previo = json.loads(leer(os.path.join(self.out, 'history', hist[0])))
        self.assertEqual(len([e for e in previo['events'] if e['id'].startswith('poma-')]), 13)

    def test_cli_sobre_la_captura_real(self):
        self.assertEqual(run_main(['--snapshot', REAL, '--out', self.out, '--now', '2026-12-16T23:00:00Z']), 0)
        self.assertEqual(run_main(['--snapshot', REAL, '--out', self.out, '--now', '2026-12-16T23:30:00Z']), 0)  # sin cambios
        doc = json.loads(leer(os.path.join(self.out, 'latest.json')))
        self.assertEqual(len(doc['events']), 131)

    def test_la_procedencia_conserva_los_indicadores_verdes(self):
        cand, _res = self.correr(self.snap)
        ev = cand['evidence']['events']
        tablas = [o for o in ev.values() if o['type'] == 'tabla']
        self.assertEqual(len(tablas), 118)
        verdes = [o for o in tablas if o['indicadorVerde']['inicio'] or o['indicadorVerde']['final']]
        self.assertGreater(len(verdes), 0)
        self.assertTrue(all(set(o['indicadorVerde']) == {'inicio', 'final', 'encabezado'} for o in tablas))
        # la columna Enero-Abril está resaltada en verde (celdas y encabezado) en la página del 2026-12-16
        ene = [o for o in tablas if o['column'] == 'Enero-Abril' and o['tab'] != 'graduaciones']
        self.assertTrue(ene and all(o['indicadorVerde']['encabezado'] for o in ene))
        # POMA/PACE: la bandera 'featured' de los datos y el indicador de la celda visible, cuando la tabla muestra esa fecha
        pomas = [o for o in ev.values() if o['type'] == 'datos-embebidos']
        self.assertEqual(len(pomas), 13)
        self.assertTrue(all('featured' in o and 'indicadorVerde' in o for o in pomas))
        self.assertGreaterEqual(len([o for o in pomas if o['indicadorVerde'] is not None]), 2)

    def test_eventos_sin_recinto_explicito_no_reciben_uno(self):
        cand, _res = self.correr(self.snap)
        tablas = [o for o in cand['evidence']['events'].values() if o['type'] == 'tabla']
        sin = [o for o in tablas if o['recintoEnDatos'] in ([None], [])]
        self.assertGreater(len(sin), 80)  # la mayoría de los eventos de la página no declara recinto
        self.assertTrue(all('recinto no declarado' in o['alcance'] for o in sin))
        for e in cand['contract']['events']:
            self.assertNotIn('campus', e)
            self.assertNotIn('recinto', e)

    def test_el_pipeline_no_modifica_nada_fuera_de_su_carpeta_de_salida(self):
        antes = _sha_archivos_fuera_de_la_fase()
        self.assertIn('index.html', antes)
        self.correr(self.snap)
        self.assertEqual(_sha_archivos_fuera_de_la_fase(), antes)  # index.html, sw.js, manifest, iconos... intactos


class CapturaRealCompleta(unittest.TestCase):
    """La instantánea real de Santo Domingo está completa y es verificable."""

    def test_meta_y_hashes(self):
        with open(os.path.join(REAL, 'meta.json'), encoding='utf-8') as f:
            meta = json.load(f)
        self.assertEqual(meta['sourceUrl'], 'https://unphu.edu.do/admisiones/calendario')
        self.assertEqual(meta['scope'], 'santo-domingo')
        self.assertNotIn('synthetic', meta)
        self.assertRegex(meta['capturedAtUtc'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertTrue(meta['browserChannel'] and meta['browserVersion'])
        self.assertEqual(list(meta['views']), ['santo-domingo'])
        v = meta['views']['santo-domingo']
        self.assertEqual(v['url'], 'https://unphu.edu.do/admisiones/calendario')
        self.assertEqual(v['finalUrl'], v['url'])
        self.assertEqual(v['httpStatus'], 200)
        for capa in ('raw', 'dom'):
            with open(os.path.join(REAL, 'santo-domingo.%s.html' % capa), encoding='utf-8', newline='') as f:
                t = f.read()
            self.assertEqual(hashlib.sha256(t.encode('utf-8')).hexdigest(), v[capa + 'Sha256'], capa)
            self.assertEqual(len(t.encode('utf-8')), v[capa + 'Bytes'], capa)

    def test_no_es_la_fixture_sintetica(self):
        with open(os.path.join(FIXTURE, 'meta.json'), encoding='utf-8') as f:
            sint = json.load(f)
        self.assertTrue(sint['synthetic'])
        self.assertNotEqual(os.path.abspath(REAL), os.path.abspath(FIXTURE))
        self.assertTrue(os.path.exists(os.path.join(FIXTURE, 'LEEME-SINTETICO.txt')))

    def test_la_captura_parcial_anterior_se_conserva(self):
        for n in ('santo-domingo.raw.html', 'santo-domingo.dom.html'):
            self.assertTrue(os.path.exists(os.path.join(ROOT, 'tests', 'fixtures', 'calendar', 'web-2026-12-16', n)), n)


class ProduccionSinDatosArtificiales(unittest.TestCase):
    """Si ya existe un JSON de producción en data/calendar, no puede venir de datos artificiales."""

    def test_latest_json_de_produccion(self):
        p = os.path.join(ROOT, 'data', 'calendar', 'latest.json')
        if not os.path.exists(p):
            self.skipTest('todavía no hay data/calendar/latest.json')
        doc = json.loads(leer(p))
        self.assertEqual(gate.validate_contract(doc), [])
        ev = json.loads(leer(os.path.join(ROOT, 'data', 'calendar', 'latest.evidence.json')))
        self.assertIs(ev['synthetic'], False)
        self.assertEqual(ev['scope'], 'santo-domingo')
        with open(os.path.join(FIXTURE, 'meta.json'), encoding='utf-8') as f:
            sint = json.load(f)
        self.assertNotEqual(ev['source']['capturedAtUtc'], sint['capturedAtUtc'])
        for v in ev['source']['views'].values():
            self.assertNotIn(v['rawSha256'], [m['rawSha256'] for m in sint['views'].values()])
        for e in doc['events']:
            self.assertFalse(e['id'].startswith('fx'), e['id'])
            self.assertNotIn('example', e['title'].lower())
            self.assertNotIn('la vega', e['title'].lower())
            self.assertIs(e['affectsClasses'], False)


class CalendarioPersonalIntacto(unittest.TestCase):
    def test_el_extractor_no_referencia_ni_modifica_la_app(self):
        # La fase solo escribe en data/calendar (--out) y no importa nada de la app ni de Firebase.
        for raiz, _d, archivos in os.walk(os.path.join(ROOT, 'tools', 'calendar')):
            for a in archivos:
                if a.endswith('.py'):
                    with open(os.path.join(raiz, a), encoding='utf-8') as f:
                        t = f.read()
                    self.assertIsNone(re.search(r'import\s+firebase|firebaseio|firebaseapp|firestore\.googleapis', t, re.I), a)
                    self.assertNotIn('S.acad', t, a)


if __name__ == '__main__':
    unittest.main()
