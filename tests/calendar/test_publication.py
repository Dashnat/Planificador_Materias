"""Publicación por generaciones inmutables (tools/calendar/publication.py) y su integración con run.py. Sin red."""
import contextlib
import copy
import datetime
import io
import json
import os
import shutil
import stat
import tempfile
import threading
import unittest

from tests.calendar.helpers import NOW_REAL, ROOT, edit_items, load_real, mutate
from tools.calendar import publication as pub
from tools.calendar import run as run_mod
from tools.calendar.build import build
from tools.calendar.snapshot import SOURCE_URL

DIA = datetime.timedelta(days=1)
ENV = {'GITHUB_REPOSITORY': 'Dashnat/Planificador_Universitario', 'GITHUB_RUN_ID': '123', 'GITHUB_WORKFLOW': 'Calendario', 'GITHUB_RUN_ATTEMPT': '1',
       'GITHUB_SHA': 'abc', 'GITHUB_EVENT_NAME': 'schedule', 'SECRETO': 'no-debe-aparecer'}


def rmtree(p):
    def _onerr(fn, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        fn(path)
    shutil.rmtree(p, onerror=_onerr)


def leer(p):
    with open(p, 'rb') as f:
        return f.read()


def hashes(root):
    """Huella de cada archivo publicado (sin trabajo interno)."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith('.')]
        for f in files:
            if not f.startswith('.tmp-'):
                out[os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/')] = pub.sha256(leer(os.path.join(d, f)))
    return out


def con_cambio(cand, now, fn=None):
    """Copia del candidato con otra fecha de generación y, si se pide, un cambio de contenido (fn recibe el contrato)."""
    c = copy.deepcopy(cand)
    if fn:
        fn(c['contract'])
        ids = {e['id'] for e in c['contract']['events']}
        c['evidence']['events'] = {k: v for k, v in c['evidence']['events'].items() if k in ids}
    c['contract']['version'], c['contract']['generatedAt'] = now.strftime('%Y%m%d.%H%M'), now.strftime('%Y-%m-%dT%H:%M:%SZ')
    c['evidence']['version'], c['evidence']['generatedAt'] = c['contract']['version'], c['contract']['generatedAt']
    return c


def mover_inicio(contract):
    e = next(x for x in contract['events'] if x['id'].startswith('web-') and x.get('end'))
    e['start'] = e['start'][:8] + ('10' if e['start'][8:] != '10' else '11')
    e['year'] = int(e['start'][:4])


def quitar_uno(contract):
    contract['events'].pop(5)


def escribir_instantanea(snapshot, d):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(snapshot['meta'], f)
    for vista, capas in snapshot['views'].items():
        for capa, texto in capas.items():
            with open(os.path.join(d, '%s.%s.html' % (vista, capa)), 'w', encoding='utf-8', newline='') as f:
                f.write(texto)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = load_real()
        cls.base = build(cls.snap, now=NOW_REAL)  # captura REAL de Santo Domingo

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='cal-pub-')
        self.work = tempfile.mkdtemp(prefix='cal-work-')
        self.addCleanup(rmtree, self.root)
        self.addCleanup(rmtree, self.work)

    def publicar(self, cand=None, **kw):
        kw.setdefault('env', ENV)
        return pub.publish_generation(self.root, cand or self.base, **kw)

    def estado(self):
        return hashes(self.root)

    def sintetica(self):
        """La misma captura marcada como sintética: la compuerta la bloquea (instantanea_sintetica)."""
        s = copy.deepcopy(self.snap)
        s['meta']['synthetic'] = True
        return s

    def gens(self):
        d = os.path.join(self.root, 'generations')
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def vigente(self):
        return pub.read_pointer(self.root)['generation']


class GeneracionesYManifiesto(Base):
    def test_la_primera_publicacion_crea_una_generacion_completa_y_verificable(self):
        r = self.publicar()
        self.assertEqual(r['action'], 'published')
        gid = r['generation']
        self.assertEqual(self.gens(), [gid])
        for f in ('calendar.json', 'evidence.json', 'manifest.json'):
            self.assertTrue(os.path.isfile(os.path.join(self.root, 'generations', gid, f)), f)
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])
        self.assertEqual(leer(os.path.join(self.root, 'latest.json')), leer(os.path.join(self.root, 'generations', gid, 'calendar.json')))

    def test_el_calendario_publicado_es_el_contrato_sin_campos_nuevos(self):
        gid = self.publicar()['generation']
        pubd = json.loads(leer(os.path.join(self.root, 'generations', gid, 'calendar.json')))
        self.assertEqual(pubd, self.base['contract'])
        self.assertEqual(set(pubd), {'schema', 'version', 'generatedAt', 'source', 'events'})
        self.assertEqual(pubd['schema'], 'unphu-calendar/1')

    def test_el_manifiesto_trae_los_datos_exigidos(self):
        gid = self.publicar()['generation']
        m = json.loads(leer(os.path.join(self.root, 'generations', gid, 'manifest.json')))
        c = self.base['contract']
        self.assertEqual((m['schema'], m['generation'], m['previous']), ('unphu-calendar-manifest/1', gid, None))
        self.assertEqual(m['contract'], {'schema': 'unphu-calendar/1', 'version': c['version'], 'generatedAt': c['generatedAt']})
        self.assertEqual(m['createdAt'], c['generatedAt'])
        for f in ('calendar.json', 'evidence.json'):
            raw = leer(os.path.join(self.root, 'generations', gid, f))
            self.assertEqual(m['files'][f], {'sha256': pub.sha256(raw), 'bytes': len(raw)})
        self.assertEqual(m['counts']['events'], len(c['events']))
        self.assertEqual(sum(m['counts']['byCategory'].values()), len(c['events']))
        self.assertEqual(m['validation']['status'], 'valid')
        self.assertTrue(m['validation']['checks'])
        self.assertEqual(m['validation']['incidents']['bloquea'], 0)
        self.assertTrue(m['validation']['pomaIncluded'])

    def test_procedencia_y_vigencia_se_conservan_sin_interpretarse(self):
        gid = self.publicar()['generation']
        m = json.loads(leer(os.path.join(self.root, 'generations', gid, 'manifest.json')))
        p = m['provenance']
        self.assertEqual((p['sourceUrl'], p['scope']), (SOURCE_URL, 'santo-domingo'))
        self.assertEqual(p['capturedAtUtc'], self.base['evidence']['source']['capturedAtUtc'])
        self.assertEqual(p['runner']['runId'], '123')
        self.assertNotIn('SECRETO', json.dumps(m), 'solo variables de GitHub conocidas, nunca el entorno completo')
        self.assertNotIn('no-debe-aparecer', json.dumps(m))
        self.assertIn('ninguna', p['vigencia']['interpretacion'])
        self.assertGreater(p['vigencia']['eventosConIndicador'], 0)
        ev = json.loads(leer(os.path.join(self.root, 'generations', gid, 'evidence.json')))
        self.assertTrue(all('indicadorVerde' in o for o in ev['events'].values()), 'el indicador por evento viaja en la evidencia')

    def test_los_eventos_siguen_pending_sin_suspender_clases_y_con_titulos_y_categorias_originales(self):
        gid = self.publicar()['generation']
        pubd = json.loads(leer(os.path.join(self.root, 'generations', gid, 'calendar.json')))
        self.assertTrue(all(e['status'] == 'pending' and e['affectsClasses'] is False for e in pubd['events']))
        self.assertEqual([(e['title'], e['category']) for e in pubd['events']], [(e['title'], e['category']) for e in self.base['contract']['events']])
        self.assertEqual({e['category'] for e in pubd['events']}, {'Admisiones', 'Matriculación', 'Académico', 'Pruebas', 'Graduaciones', 'Pagos'})
        self.assertEqual(len({e['id'] for e in pubd['events']}), len(pubd['events']), 'sin duplicados')

    def test_el_puntero_describe_la_generacion_vigente(self):
        gid = self.publicar()['generation']
        p = pub.read_pointer(self.root)
        self.assertEqual((p['schema'], p['generation'], p['previous']), ('unphu-calendar-pointer/1', gid, None))
        for clave, f in (('manifest', 'manifest.json'), ('calendar', 'calendar.json'), ('evidence', 'evidence.json')):
            self.assertEqual(p[clave]['path'], 'generations/%s/%s' % (gid, f))
            self.assertEqual(p[clave]['sha256'], pub.sha256(leer(os.path.join(self.root, 'generations', gid, f))))

    def test_el_trabajo_interno_no_se_versiona(self):
        self.publicar()
        gi = leer(os.path.join(self.root, '.gitignore')).decode()
        self.assertIn('.lock/', gi)
        self.assertIn('.staging/', gi)
        self.assertTrue(os.path.exists(os.path.join(self.root, '.nojekyll')))
        self.assertEqual(os.listdir(os.path.join(self.root, '.staging')), [])


class Inmutabilidad(Base):
    def test_una_generacion_publicada_no_cambia_al_publicar_otras(self):
        g1 = self.publicar()['generation']
        antes = {k: v for k, v in self.estado().items() if k.startswith('generations/')}
        g2 = self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))['generation']
        self.assertNotEqual(g1, g2)
        despues = self.estado()
        for k, v in antes.items():
            self.assertEqual(despues[k], v, k)
        self.assertEqual(len([k for k in despues if k.startswith('generations/')]), 6)

    def test_los_archivos_publicados_son_de_solo_lectura(self):
        gid = self.publicar()['generation']
        if hasattr(os, 'geteuid') and os.geteuid() == 0:
            self.skipTest('root ignora los permisos')
        with self.assertRaises(PermissionError):
            open(os.path.join(self.root, 'generations', gid, 'calendar.json'), 'w').close()

    def test_no_se_sobrescribe_una_generacion_existente_con_otro_contenido(self):
        c = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        gid = pub.make_id(c['contract'], pub._bytes(c['contract']))
        os.makedirs(os.path.join(self.root, 'generations', gid))
        with open(os.path.join(self.root, 'generations', gid, 'calendar.json'), 'w') as f:
            f.write('{"otra":"cosa"}')
        with self.assertRaises(pub.ImmutableError):
            self.publicar(c)
        self.assertEqual(leer(os.path.join(self.root, 'generations', gid, 'calendar.json')), b'{"otra":"cosa"}', 'la existente no se tocó')
        self.assertEqual(os.listdir(os.path.join(self.root, 'generations', gid)), ['calendar.json'])
        self.assertIsNone(pub.read_pointer(self.root))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'latest.json')))

    def test_la_identificacion_depende_del_contenido(self):
        a = self.publicar()['generation']
        b = self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))['generation']
        c = pub.make_id(self.base['contract'], pub._bytes(self.base['contract']))
        self.assertEqual(a, c)
        self.assertRegex(a, r'^\d{8}T\d{6}Z-[0-9a-f]{8}$')
        self.assertNotEqual(a, b)


class CorrespondenciaEntreArchivos(Base):
    def setUp(self):
        super().setUp()
        self.g1 = self.publicar()['generation']
        self.g2 = self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))['generation']

    def copia(self, gid):
        d = os.path.join(tempfile.mkdtemp(dir=self.work), gid)
        shutil.copytree(os.path.join(self.root, 'generations', gid), d)
        for f in os.listdir(d):
            os.chmod(os.path.join(d, f), stat.S_IWRITE | stat.S_IREAD)
        return d

    def problemas(self, d, gid):
        return pub.check_generation(d, gid)[0]

    def test_la_copia_intacta_es_valida(self):
        self.assertEqual(self.problemas(self.copia(self.g1), self.g1), [])

    def test_evidencia_de_otra_generacion_se_detecta(self):
        d = self.copia(self.g1)
        shutil.copy(os.path.join(self.root, 'generations', self.g2, 'evidence.json'), os.path.join(d, 'evidence.json'))
        p = self.problemas(d, self.g1)
        self.assertTrue(any('huella' in x for x in p), p)

    def test_evidencia_cambiada_con_manifiesto_ajustado_sigue_sin_corresponder(self):
        d = self.copia(self.g1)
        ev = json.loads(leer(os.path.join(d, 'evidence.json')))
        ev['generatedAt'] = '2030-01-01T00:00:00Z'
        raw = pub._bytes(ev)
        with open(os.path.join(d, 'evidence.json'), 'wb') as f:
            f.write(raw)
        m = json.loads(leer(os.path.join(d, 'manifest.json')))
        m['files']['evidence.json'] = {'sha256': pub.sha256(raw), 'bytes': len(raw)}
        with open(os.path.join(d, 'manifest.json'), 'wb') as f:
            f.write(pub._bytes(m))
        self.assertTrue(any('generatedAt distinto' in x for x in self.problemas(d, self.g1)))

    def test_evidencia_sin_la_procedencia_de_un_evento(self):
        d = self.copia(self.g1)
        ev = json.loads(leer(os.path.join(d, 'evidence.json')))
        ev['events'].pop(next(iter(ev['events'])))
        raw = pub._bytes(ev)
        with open(os.path.join(d, 'evidence.json'), 'wb') as f:
            f.write(raw)
        m = json.loads(leer(os.path.join(d, 'manifest.json')))
        m['files']['evidence.json'] = {'sha256': pub.sha256(raw), 'bytes': len(raw)}
        with open(os.path.join(d, 'manifest.json'), 'wb') as f:
            f.write(pub._bytes(m))
        self.assertTrue(any('no corresponde a los eventos' in x for x in self.problemas(d, self.g1)))

    def test_archivo_ausente(self):
        for f in ('evidence.json', 'manifest.json', 'calendar.json'):
            with self.subTest(f=f):
                d = self.copia(self.g1)
                os.remove(os.path.join(d, f))
                self.assertIn('falta ' + f, self.problemas(d, self.g1))

    def test_json_invalido(self):
        for f in ('evidence.json', 'manifest.json', 'calendar.json'):
            with self.subTest(f=f):
                d = self.copia(self.g1)
                with open(os.path.join(d, f), 'w') as fh:
                    fh.write('{no es json')
                self.assertTrue(any('no es JSON válido' in x for x in self.problemas(d, self.g1)))

    def test_manifiesto_incompleto_o_de_otro_tipo(self):
        for cambio in (lambda m: m.pop('files'), lambda m: m.pop('validation'), lambda m: m.update(schema='otro/1'),
                       lambda m: m.update(generation='20300101T000000Z-deadbeef'), lambda m: m['contract'].update(version='x'),
                       lambda m: m['counts'].update(events=1), lambda m: m['validation'].update(status='invalid')):
            with self.subTest(cambio=cambio):
                d = self.copia(self.g1)
                m = json.loads(leer(os.path.join(d, 'manifest.json')))
                cambio(m)
                with open(os.path.join(d, 'manifest.json'), 'wb') as f:
                    f.write(pub._bytes(m))
                self.assertTrue(self.problemas(d, self.g1))

    def test_un_calendario_distinto_con_el_manifiesto_ajustado_ya_no_es_esa_generacion(self):
        """El id es la huella del contenido: aunque alguien rehaga las huellas del manifiesto, la generación deja de ser la que su nombre dice."""
        d = self.copia(self.g1)
        con = json.loads(leer(os.path.join(d, 'calendar.json')))
        con['events'][0]['title'] = con['events'][0]['title'] + ' (alterado)'
        raw = pub._bytes(con)
        with open(os.path.join(d, 'calendar.json'), 'wb') as f:
            f.write(raw)
        m = json.loads(leer(os.path.join(d, 'manifest.json')))
        m['files']['calendar.json'] = {'sha256': pub.sha256(raw), 'bytes': len(raw)}
        with open(os.path.join(d, 'manifest.json'), 'wb') as f:
            f.write(pub._bytes(m))
        self.assertEqual(self.problemas(d, self.g1), ['la identificación de la generación no corresponde al contenido del calendario'])

    def test_archivo_inesperado_en_la_generacion(self):
        d = self.copia(self.g1)
        with open(os.path.join(d, 'extra.txt'), 'w') as f:
            f.write('x')
        self.assertTrue(any('inesperados' in x for x in self.problemas(d, self.g1)))

    def test_calendario_con_un_campo_cambiado_rompe_la_huella(self):
        d = self.copia(self.g1)
        t = leer(os.path.join(d, 'calendar.json')).replace(b'Pagos', b'Pagox', 1)
        with open(os.path.join(d, 'calendar.json'), 'wb') as f:
            f.write(t)
        self.assertTrue(any('huella' in x for x in self.problemas(d, self.g1)))

    def test_la_verificacion_profunda_detecta_una_generacion_vieja_alterada(self):
        p = os.path.join(self.root, 'generations', self.g1, 'evidence.json')
        os.chmod(p, stat.S_IWRITE)
        with open(p, 'ab') as f:
            f.write(b' ')
        self.assertEqual(pub.check_pointer(self.root, deep=False), [], 'la vigente sigue bien')
        self.assertTrue(any(self.g1 in x for x in pub.check_pointer(self.root, deep=True)))


class PunteroAtomico(Base):
    class Corte(Exception):
        pass

    def corte(self, donde):
        def f(nombre):
            if nombre == donde:
                raise self.Corte(nombre)
        return f

    def test_un_corte_antes_de_mover_no_deja_nada_publicado(self):
        with self.assertRaises(self.Corte):
            self.publicar(fault=self.corte('staged'))
        self.assertIsNone(pub.read_pointer(self.root))
        self.assertEqual(self.gens(), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, 'latest.json')))
        self.assertEqual(os.listdir(os.path.join(self.root, '.staging')), [], 'el trabajo a medias se limpia')

    def test_un_corte_con_la_generacion_ya_movida_no_cambia_lo_vigente(self):
        g1 = self.publicar()['generation']
        antes = (leer(os.path.join(self.root, 'current.json')), leer(os.path.join(self.root, 'latest.json')))
        c2 = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        with self.assertRaises(self.Corte):
            self.publicar(c2, fault=self.corte('moved'))
        self.assertEqual((leer(os.path.join(self.root, 'current.json')), leer(os.path.join(self.root, 'latest.json'))), antes)
        self.assertEqual(self.vigente(), g1)
        self.assertEqual(len(self.gens()), 2, 'la generación huérfana está completa pero no es la vigente')
        # el reintento reutiliza la generación idéntica y avanza el puntero
        r = self.publicar(c2)
        self.assertEqual(r['action'], 'published')
        self.assertEqual(self.vigente(), r['generation'])
        self.assertEqual(len(self.gens()), 2)
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_un_corte_entre_el_puntero_y_latest_se_repara_desde_el_puntero(self):
        g1 = self.publicar()['generation']
        cal1 = leer(os.path.join(self.root, 'latest.json'))
        c2 = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        with self.assertRaises(self.Corte):
            self.publicar(c2, fault=self.corte('pointer'))
        g2 = self.vigente()
        self.assertNotEqual(g1, g2)
        # lo que lee la app sigue siendo un calendario COMPLETO de una sola generación (la anterior)
        self.assertEqual(leer(os.path.join(self.root, 'latest.json')), cal1)
        self.assertTrue(any('latest.json' in x for x in pub.check_pointer(self.root)))
        self.assertTrue(pub.reconcile(self.root))
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])
        self.assertEqual(leer(os.path.join(self.root, 'latest.json')), leer(os.path.join(self.root, 'generations', g2, 'calendar.json')))

    def test_la_siguiente_publicacion_repara_latest_antes_de_comparar(self):
        self.publicar()
        with self.assertRaises(self.Corte):
            self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio), fault=self.corte('pointer'))
        r = self.publicar(con_cambio(self.base, NOW_REAL + 2 * DIA, mover_inicio))
        self.assertEqual(r['action'], 'unchanged')  # idéntico al que quedó vigente por el puntero
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_todo_lo_que_se_lee_siempre_es_una_sola_generacion(self):
        """Mientras otro hilo publica sin parar, cada lectura de latest.json es un calendario completo y válido de una generación existente."""
        self.publicar()
        cands = [con_cambio(self.base, NOW_REAL + (i + 1) * DIA, mover_inicio if i % 2 == 0 else quitar_uno) for i in range(6)]
        fin, malas = threading.Event(), []

        def lector():
            while not fin.is_set():
                try:
                    raw = leer(os.path.join(self.root, 'latest.json'))
                except PermissionError:  # solo Windows: el destino se está reemplazando en ese instante
                    continue
                try:
                    d = json.loads(raw.decode('utf-8'))
                    if pub.validate_contract(d):
                        malas.append('contrato inválido')
                    if not os.path.isdir(os.path.join(self.root, 'generations', pub.make_id(d, raw))):
                        malas.append('latest.json no es de una generación publicada')
                except ValueError:
                    malas.append('lectura a medias')
        t = threading.Thread(target=lector)
        t.start()
        try:
            for c in cands:
                self.publicar(c)
        finally:
            fin.set()
            t.join()
        self.assertEqual(malas, [])


class CambiosYNoCambios(Base):
    def test_sin_cambios_no_se_crea_una_generacion_nueva(self):
        g1 = self.publicar()['generation']
        antes = self.estado()
        r = self.publicar(con_cambio(self.base, NOW_REAL + DIA))
        self.assertEqual((r['action'], r['generation']), ('unchanged', g1))
        self.assertEqual(self.estado(), antes)

    def test_un_cambio_real_crea_una_generacion_nueva_encadenada(self):
        g1 = self.publicar()['generation']
        r = self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))
        self.assertEqual((r['action'], r['previous']), ('published', g1))
        self.assertEqual(self.vigente(), r['generation'])
        self.assertEqual(pub.read_pointer(self.root)['previous'], g1)
        m = json.loads(leer(os.path.join(self.root, 'generations', r['generation'], 'manifest.json')))
        self.assertEqual(m['previous'], g1)
        self.assertEqual(self.gens(), sorted([g1, r['generation']]))
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_un_evento_retirado_es_un_cambio(self):
        self.publicar()
        r = self.publicar(con_cambio(self.base, NOW_REAL + DIA, quitar_uno))
        self.assertEqual(r['action'], 'published')

    def test_solo_cambia_la_fecha_de_captura_no_es_un_cambio(self):
        self.publicar()
        c = con_cambio(self.base, NOW_REAL + DIA)
        for e in c['contract']['events']:
            e['extractedAt'] = '2027-01-01'
        self.assertEqual(self.publicar(c)['action'], 'unchanged')


class ConservacionDeLaUltimaValida(Base):
    def assertIntacto(self, antes):
        self.assertEqual(self.estado(), antes)
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_ningun_fallo_toca_lo_vigente(self):
        self.publicar()
        antes = self.estado()
        # 1. candidato más antiguo
        r = self.publicar(con_cambio(self.base, NOW_REAL - DIA, mover_inicio))
        self.assertEqual(r['action'], 'blocked')
        self.assertIn('más antiguo', r['reasons'][0])
        self.assertIntacto(antes)
        # 2. misma fecha con contenido distinto
        c = con_cambio(self.base, NOW_REAL, mover_inicio)
        self.assertEqual(self.publicar(c)['action'], 'blocked')
        self.assertIntacto(antes)
        # 3. contrato incompatible
        for cambio in (lambda c: c.update(schema='unphu-calendar/2'), lambda c: c.update(generatedAt='ayer'), lambda c: c.update(events=[]),
                       lambda c: c['events'][0].update(affectsClasses=True), lambda c: c['events'][0].update(status='raro')):
            malo = con_cambio(self.base, NOW_REAL + DIA)
            cambio(malo['contract'])
            r = self.publicar(malo)
            self.assertEqual(r['action'], 'blocked', cambio)
            self.assertIntacto(antes)
        # 4. incidencia que bloquea (extracción incompleta o contradictoria)
        bloq = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        bloq['incidents'] = [{'code': 'x', 'severity': 'bloquea', 'where': '', 'message': 'extracción incompleta'}]
        self.assertEqual(self.publicar(bloq)['action'], 'blocked')
        self.assertIntacto(antes)
        # 5. evidencia que no corresponde al calendario
        mala = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        mala['evidence']['events'].pop(next(iter(mala['evidence']['events'])))
        r = self.publicar(mala)
        self.assertEqual(r['action'], 'blocked')
        self.assertIn('no superó la verificación', r['reasons'][0])
        self.assertIntacto(antes)
        self.assertEqual(os.listdir(os.path.join(self.root, '.staging')), [], 'lo descartado no deja restos')

    def test_una_extraccion_bloqueada_real_no_publica(self):
        self.publicar()
        antes = self.estado()
        cand = build(self.sintetica(), pub.current_state(self.root)[1], None, None, NOW_REAL + DIA)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('instantanea_sintetica', [i['code'] for i in cand['incidents']])
        r = self.publicar(cand)
        self.assertEqual(r['action'], 'blocked')
        self.assertIntacto(antes)

    def test_un_error_real_del_sistema_de_archivos_deja_lo_vigente_intacto(self):
        g1 = self.publicar()['generation']
        antes = self.estado()
        latest = os.path.join(self.root, 'latest.json')
        os.remove(latest)
        os.mkdir(latest)  # un directorio ocupa el lugar de latest.json: escribir ahí falla de verdad en cualquier sistema (sin simulacros)
        nuevo = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        with self.assertRaises(OSError):
            self.publicar(nuevo)
        self.assertEqual(self.vigente(), g1)
        self.assertEqual(self.gens(), [g1], 'no se creó ninguna generación a medias')
        self.assertEqual({k: v for k, v in self.estado().items() if k != 'latest.json'}, {k: v for k, v in antes.items() if k != 'latest.json'})
        self.assertFalse([n for n in os.listdir(self.root) if n.startswith('.tmp-')], 'sin archivos temporales sueltos')
        self.assertFalse(os.path.exists(os.path.join(self.root, '.lock')), 'el bloqueo se libera')
        os.rmdir(latest)  # al retirar el obstáculo, la publicación se recupera sola y avanza
        r = self.publicar(nuevo)
        self.assertEqual((r['action'], r['previous']), ('published', g1))
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_un_puntero_ilegible_impide_publicar_encima(self):
        self.publicar()
        with open(os.path.join(self.root, 'current.json'), 'w') as f:
            f.write('basura')
        with self.assertRaises(pub.PublicationError):
            self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))
        self.assertEqual(self.gens(), [self.gens()[0]])

    def test_una_generacion_vigente_corrupta_impide_publicar_encima(self):
        g1 = self.publicar()['generation']
        p = os.path.join(self.root, 'generations', g1, 'calendar.json')
        os.chmod(p, stat.S_IWRITE)
        with open(p, 'ab') as f:
            f.write(b' ')
        with self.assertRaises(pub.PublicationError):
            self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))
        self.assertEqual(len(self.gens()), 1)


class AlcanceYFuente(Base):
    def test_una_vista_de_la_vega_en_la_evidencia_no_se_publica(self):
        c = con_cambio(self.base, NOW_REAL)
        c['evidence']['source']['views']['la-vega'] = {'url': SOURCE_URL + '?campus=la-vega'}
        r = self.publicar(c)
        self.assertEqual(r['action'], 'blocked')
        self.assertIn('fuera de alcance', r['reasons'][0])
        self.assertEqual(self.gens(), [])

    def test_otra_fuente_no_se_publica(self):
        for url in ('https://example.com/calendario', SOURCE_URL + '?campus=la-vega', 'http://unphu.edu.do/admisiones/calendario',
                    'https://unphu.edu.do/otra-pagina'):
            with self.subTest(url=url):
                c = con_cambio(self.base, NOW_REAL)
                c['evidence']['source']['url'] = url
                self.assertEqual(self.publicar(c)['action'], 'blocked')
                c = con_cambio(self.base, NOW_REAL)
                c['contract']['events'][0]['sourceUrl'] = url
                self.assertEqual(self.publicar(c)['action'], 'blocked')
        self.assertEqual(self.gens(), [])

    def test_una_instantanea_sintetica_no_se_publica(self):
        c = con_cambio(self.base, NOW_REAL)
        c['evidence']['synthetic'] = True
        self.assertEqual(self.publicar(c)['action'], 'blocked')


class PomaPaceFalla(Base):
    def test_si_poma_falla_se_publica_el_resto_sin_poma(self):
        def f(items):
            for r in items:
                if r.get('campus') == 'santo-domingo' and r['label'].startswith('POMA'):
                    r['campus'] = 'la-vega'
                    break
            return items
        cand = build(edit_items(self.snap, f), None, None, None, NOW_REAL)
        self.assertEqual(cand['status'], 'publishable')
        r = self.publicar(cand)
        self.assertEqual(r['action'], 'published')
        gid = r['generation']
        c = json.loads(leer(os.path.join(self.root, 'generations', gid, 'calendar.json')))
        self.assertEqual([e for e in c['events'] if e['id'].startswith('poma-')], [])
        self.assertEqual(len(c['events']), self.base['summary']['eventosTabla'], 'las demás categorías siguen completas')
        m = json.loads(leer(os.path.join(self.root, 'generations', gid, 'manifest.json')))
        self.assertFalse(m['validation']['pomaIncluded'])
        self.assertTrue(m['validation']['pomaExcluded'])
        self.assertEqual(m['validation']['incidents']['bloquea'], 0)
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_una_actualizacion_posterior_con_poma_sano_lo_recupera(self):
        sin = build(edit_items(self.snap, lambda items: [r for r in items if not r['label'].startswith('POMA')]), None, None, None, NOW_REAL)
        self.publicar(sin)
        r = self.publicar(con_cambio(self.base, NOW_REAL + DIA))
        self.assertEqual(r['action'], 'published')
        c = json.loads(leer(os.path.join(self.root, 'generations', r['generation'], 'calendar.json')))
        self.assertTrue([e for e in c['events'] if e['id'].startswith('poma-')])


class Concurrencia(Base):
    def test_un_bloqueo_vigente_impide_publicar(self):
        with pub.Lock(self.root):
            with self.assertRaises(pub.LockBusy):
                self.publicar()
        self.assertEqual(self.gens(), [])
        self.assertEqual(self.publicar()['action'], 'published', 'liberado el bloqueo, ya se puede')
        self.assertFalse(os.path.exists(os.path.join(self.root, '.lock')))

    def test_un_bloqueo_huerfano_se_recupera(self):
        os.makedirs(os.path.join(self.root, '.lock'))
        viejo = os.path.getmtime(os.path.join(self.root, '.lock')) - 7200
        os.utime(os.path.join(self.root, '.lock'), (viejo, viejo))
        self.assertEqual(self.publicar()['action'], 'published')

    def test_un_bloqueo_se_libera_aunque_falle_la_publicacion(self):
        with self.assertRaises(KeyError):
            self.publicar(fault=lambda n: (_ for _ in ()).throw(KeyError(n)))
        self.assertFalse(os.path.exists(os.path.join(self.root, '.lock')))

    def test_dos_publicaciones_a_la_vez_sobre_la_misma_base_no_se_pisan(self):
        g0 = self.publicar()['generation']
        a = con_cambio(self.base, NOW_REAL + DIA, mover_inicio)
        b = con_cambio(self.base, NOW_REAL + 2 * DIA, quitar_uno)
        res, barrera = {}, threading.Barrier(2)

        def correr(nombre, cand):
            barrera.wait()
            try:
                res[nombre] = pub.publish_generation(self.root, cand, based_on=g0, env=ENV, wait=20)
            except Exception as e:  # noqa: BLE001
                res[nombre] = e
        hilos = [threading.Thread(target=correr, args=(n, c)) for n, c in (('a', a), ('b', b))]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        acciones = sorted(r['action'] for r in res.values() if isinstance(r, dict))
        self.assertEqual(acciones, ['conflict', 'published'], res)
        self.assertEqual(len(self.gens()), 2, 'solo una generación nueva')
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])
        ganadora = next(r for r in res.values() if r['action'] == 'published')['generation']
        self.assertEqual(self.vigente(), ganadora)
        self.assertEqual(leer(os.path.join(self.root, 'latest.json')), leer(os.path.join(self.root, 'generations', ganadora, 'calendar.json')))

    def test_muchas_publicaciones_en_paralelo_dejan_un_estado_consistente(self):
        self.publicar()
        cands = [con_cambio(self.base, NOW_REAL + (i + 1) * DIA, mover_inicio if i % 2 == 0 else quitar_uno) for i in range(6)]
        res = []

        def correr(c):
            try:
                res.append(pub.publish_generation(self.root, c, env=ENV, wait=30)['action'])
            except Exception as e:  # noqa: BLE001
                res.append(repr(e))
        hilos = [threading.Thread(target=correr, args=(c,)) for c in cands]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertFalse([r for r in res if r not in ('published', 'unchanged', 'blocked')], res)
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])
        self.assertEqual(os.listdir(os.path.join(self.root, '.staging')), [])

    def test_dos_procesos_reales_a_la_vez(self):
        import subprocess
        import sys
        d = os.path.join(self.work, 'snap')
        escribir_instantanea(self.snap, d)
        # Cada proceso es independiente y también en modo aislado (-I: ni el directorio actual ni PYTHONPATH): la raíz entra por código, no por el entorno.
        arranque = 'import sys; sys.path.insert(0, %r); from tools.calendar.run import main; sys.exit(main(sys.argv[1:]))' % ROOT
        base = [sys.executable, '-B', '-I', '-c', arranque, '--snapshot', d, '--publish', self.root, '--now', '2026-12-16T23:00:00Z', '--out']
        cmd, cmd2 = base + [os.path.join(self.work, 'w1')], base + [os.path.join(self.work, 'w2')]
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        ps = [subprocess.Popen(c, cwd=self.work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for c in (cmd, cmd2)]
        salidas = [p.communicate(timeout=180) for p in ps]
        codigos = [p.returncode for p in ps]
        # 0 = publicó o vio que ya estaba publicado; 3 = encontró el bloqueo ocupado. Nunca un fallo inesperado (p. ej. no poder importar).
        self.assertTrue(all(c in (0, 3) for c in codigos), (codigos, [s[1].decode('utf-8', 'replace')[-400:] for s in salidas]))
        self.assertIn(0, codigos)
        for c, (out, err) in zip(codigos, salidas):
            self.assertIn(b'PUBLISHED' if c == 0 and b'PUBLISHED' in out else (b'UNCHANGED' if c == 0 else b'Otra ejecuci'), out + err)
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])
        self.assertEqual(len(self.gens()), 1)


class Restauracion(Base):
    def test_restaurar_publica_una_generacion_nueva_con_el_contenido_de_la_anterior(self):
        g1 = self.publicar()['generation']
        g2 = self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))['generation']
        r = pub.restore(self.root, g1, NOW_REAL + 2 * DIA, env=ENV)
        self.assertEqual(r['action'], 'published')
        g3 = r['generation']
        self.assertNotIn(g3, (g1, g2))
        c1 = json.loads(leer(os.path.join(self.root, 'generations', g1, 'calendar.json')))
        c3 = json.loads(leer(os.path.join(self.root, 'generations', g3, 'calendar.json')))
        self.assertEqual(c3['events'], c1['events'])
        self.assertGreater(c3['generatedAt'], c1['generatedAt'])
        m = json.loads(leer(os.path.join(self.root, 'generations', g3, 'manifest.json')))
        self.assertEqual((m['previous'], m['provenance']['restauradaDe']), (g2, g1))
        self.assertEqual(self.gens(), sorted([g1, g2, g3]), 'la historia no se reescribe')
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_no_se_restaura_una_generacion_corrupta(self):
        g1 = self.publicar()['generation']
        self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))
        p = os.path.join(self.root, 'generations', g1, 'evidence.json')
        os.chmod(p, stat.S_IWRITE)
        with open(p, 'ab') as f:
            f.write(b' ')
        with self.assertRaises(pub.PublicationError):
            pub.restore(self.root, g1, NOW_REAL + 2 * DIA)


class PunteroManipulado(Base):
    """current.json es la única fuente de verdad de lo vigente: si está incompleto o no cuadra con la generación, NO se publica encima."""

    def setUp(self):
        super().setUp()
        self.g1 = self.publicar()['generation']
        self.g2 = self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))['generation']
        self.ptr_path = os.path.join(self.root, 'current.json')
        self.original = json.loads(leer(self.ptr_path))

    def poner(self, ptr):
        with open(self.ptr_path, 'wb') as f:
            f.write(pub._bytes(ptr) if not isinstance(ptr, bytes) else ptr)

    def cambiar(self, f):
        p = json.loads(json.dumps(self.original))
        f(p)
        self.poner(p)

    CAMBIOS_DE_FORMA = {
        'sin generation': lambda p: p.pop('generation'),
        'generation con formato raro': lambda p: p.update(generation='../../etc/passwd'),
        'sin publishedAt': lambda p: p.pop('publishedAt'),
        'publishedAt inválida': lambda p: p.update(publishedAt='ayer'),
        'sin contract': lambda p: p.pop('contract'),
        'contract sin versión': lambda p: p['contract'].pop('version'),
        'contract de otro esquema': lambda p: p['contract'].update(schema='unphu-calendar/2'),
        'sin calendar': lambda p: p.pop('calendar'),
        'calendar sin huella': lambda p: p['calendar'].pop('sha256'),
        'huella que no es SHA-256': lambda p: p['calendar'].update(sha256='abc'),
        'calendar sin tamaño': lambda p: p['calendar'].pop('bytes'),
        'sin manifest': lambda p: p.pop('manifest'),
        'evidence sin ruta': lambda p: p['evidence'].pop('path'),
        'previous inválida': lambda p: p.update(previous='cualquier-cosa'),
        'esquema distinto': lambda p: p.update(schema='otro/1'),
    }

    CAMBIOS_DE_CONTENIDO = {
        'huella del calendario cambiada': lambda p: p['calendar'].update(sha256='0' * 64),
        'huella del manifiesto cambiada': lambda p: p['manifest'].update(sha256='1' * 64),
        'huella de la evidencia cambiada': lambda p: p['evidence'].update(sha256='2' * 64),
        'tamaño cambiado': lambda p: p['calendar'].update(bytes=p['calendar']['bytes'] + 1),
        'ruta de otra generación': lambda p: p['calendar'].update(path=p['calendar']['path'].replace(p['generation'], '20200101T000000Z-deadbeef')),
        'versión del contrato cambiada': lambda p: p['contract'].update(version='9999.1'),
        'previous que no es la del manifiesto': lambda p: p.update(previous=None),
        'señala una generación que no existe': lambda p: p.update(generation='20300101T000000Z-deadbeef'),
    }

    def test_un_puntero_incompleto_o_mal_formado_se_rechaza_y_no_se_publica_encima(self):
        antes = self.estado()
        for nombre, f in self.CAMBIOS_DE_FORMA.items():
            with self.subTest(caso=nombre):
                self.cambiar(f)
                with self.assertRaises(pub.PublicationError):
                    pub.read_pointer(self.root)
                self.assertTrue(pub.check_pointer(self.root, deep=True))
                with self.assertRaises(pub.PublicationError):
                    pub.current_state(self.root)
                with self.assertRaises(pub.PublicationError):
                    self.publicar(con_cambio(self.base, NOW_REAL + 2 * DIA, quitar_uno))
                self.assertEqual(self.gens(), sorted([self.g1, self.g2]), 'no se creó ninguna generación')
        self.poner(pub._bytes(self.original))
        self.assertEqual(self.estado(), antes, 'restaurado el puntero, todo vuelve a estar como estaba')

    def test_un_puntero_que_no_cuadra_con_la_generacion_se_rechaza(self):
        for nombre, f in self.CAMBIOS_DE_CONTENIDO.items():
            with self.subTest(caso=nombre):
                self.cambiar(f)
                self.assertTrue(pub.check_pointer(self.root), 'check_pointer lo detecta')
                with self.assertRaises(pub.PublicationError):
                    pub.current_state(self.root)  # antes de este cambio solo se miraba la generación, no su correspondencia con el puntero
                with self.assertRaises(pub.PublicationError):
                    pub.reconcile(self.root)
                with self.assertRaises(pub.PublicationError):
                    self.publicar(con_cambio(self.base, NOW_REAL + 2 * DIA, quitar_uno))
                self.assertEqual(self.gens(), sorted([self.g1, self.g2]))

    def test_un_puntero_ilegible_o_que_no_es_un_objeto(self):
        for contenido in (b'', b'basura', b'[]', b'null', b'"texto"', b'{"schema": "unphu-calendar-pointer/1"}'):
            with self.subTest(contenido=contenido):
                self.poner(contenido)
                with self.assertRaises(pub.PublicationError):
                    pub.read_pointer(self.root)

    def test_las_ordenes_de_estado_y_verificacion_no_se_caen_con_un_puntero_malo(self):
        self.cambiar(self.CAMBIOS_DE_FORMA['sin publishedAt'])
        for args in (['status', self.root], ['verify', self.root], ['verify', self.root, '--deep', '--repair'], ['restore', self.root, self.g1]):
            with self.subTest(args=args):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = pub.main(args)
                self.assertIn(code, (3, 4), 'un código de error, nunca una excepción sin controlar')
                self.assertIn('puntero', err.getvalue().lower())

    def test_un_puntero_a_una_generacion_corrupta_no_deja_publicar(self):
        p = os.path.join(self.root, 'generations', self.g2, 'calendar.json')
        os.chmod(p, stat.S_IWRITE)
        with open(p, 'ab') as f:
            f.write(b' ')
        with self.assertRaises(pub.PublicationError):
            self.publicar(con_cambio(self.base, NOW_REAL + 2 * DIA, quitar_uno))
        self.assertEqual(self.gens(), sorted([self.g1, self.g2]))

    def test_un_retroceso_manual_del_puntero_a_una_generacion_vieja_y_valida_es_coherente_y_se_recupera_latest(self):
        # volver a g1 a mano (con sus huellas y su cadena) es un puntero válido: latest.json se rehace desde él y la verificación pasa
        g1_manifest = json.loads(leer(os.path.join(self.root, 'generations', self.g1, 'manifest.json')))
        ptr = pub._pointer_for(self.g1, pub.check_generation(os.path.join(self.root, 'generations', self.g1), self.g1)[1], g1_manifest['previous'], self.original['publishedAt'])
        self.poner(ptr)
        self.assertTrue(pub.check_pointer(self.root), 'latest.json aún es el de g2')
        self.assertTrue(pub.reconcile(self.root))
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])
        self.assertEqual(leer(os.path.join(self.root, 'latest.json')), leer(os.path.join(self.root, 'generations', self.g1, 'calendar.json')))


class LimpiezaYAndamiaje(Base):
    def test_lo_abandonado_por_una_ejecucion_que_murio_se_limpia_y_lo_reciente_no(self):
        self.publicar()
        viejo = os.path.getmtime(self.root) - 7200
        sueltos = {'.tmp-viejo.json': 'f', '.lock.stale-aaaa1111': 'd', os.path.join('.staging', 'abandonada'): 'd'}
        recientes = {'.tmp-reciente.json': 'f', '.lock.stale-bbbb2222': 'd', os.path.join('.staging', 'en-curso'): 'd'}
        for rel, tipo in list(sueltos.items()) + list(recientes.items()):
            p = os.path.join(self.root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if tipo == 'd':
                os.makedirs(p)
            else:
                open(p, 'w').close()
        for rel in sueltos:
            os.utime(os.path.join(self.root, rel), (viejo, viejo))
        self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))
        for rel in sueltos:
            self.assertFalse(os.path.exists(os.path.join(self.root, rel)), rel)
        for rel in recientes:
            self.assertTrue(os.path.exists(os.path.join(self.root, rel)), rel)

    def test_gitignore_y_gitattributes_se_mantienen_exactos(self):
        self.publicar()
        for nombre in ('.gitignore', '.gitattributes'):
            with open(os.path.join(self.root, nombre), 'w') as f:
                f.write('# alguien lo cambió\n')
        self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))
        self.assertEqual(leer(os.path.join(self.root, '.gitattributes')), b'* -text\n')
        gi = leer(os.path.join(self.root, '.gitignore')).decode()
        for linea in ('.lock/', '.staging/', '.tmp-*'):
            self.assertIn(linea, gi)


class LineaDeComandosYRun(Base):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_mod.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def instantanea(self, nombre='snap', snapshot=None):
        d = os.path.join(self.work, nombre)
        escribir_instantanea(snapshot or self.snap, d)
        return d

    def corrida(self, snap_dir, now, publish=None, extra=()):
        return self.run_main('--snapshot', snap_dir, '--out', os.path.join(self.work, 'trabajo'), '--publish', publish or self.root, '--now', now, *extra)

    def test_run_publica_y_la_segunda_corrida_sin_cambios_no_crea_nada(self):
        d = self.instantanea()
        code, out, _ = self.corrida(d, '2026-12-16T23:00:00Z')
        self.assertEqual(code, 0, out)
        self.assertIn('PUBLISHED', out)
        g1 = self.vigente()
        antes = self.estado()
        code, out, _ = self.corrida(d, '2026-12-17T23:00:00Z')
        self.assertEqual(code, 0)
        self.assertIn('UNCHANGED', out)
        self.assertEqual(self.estado(), antes)
        self.assertEqual(self.vigente(), g1)
        self.assertTrue(os.path.exists(os.path.join(self.work, 'trabajo', 'candidates', '20261217T230000Z', 'review.md')))
        self.assertEqual(pub.check_pointer(self.root, deep=True), [])

    def test_run_con_una_estructura_cambiada_aborta_y_conserva_lo_vigente(self):
        d = self.instantanea()
        self.assertEqual(self.corrida(d, '2026-12-16T23:00:00Z')[0], 0)
        antes = self.estado()
        roto = copy.deepcopy(self.snap)
        roto['views']['santo-domingo']['dom'] = roto['views']['santo-domingo']['dom'].replace('id="section-pagos"', 'id="section-otra"')
        code, _, err = self.corrida(self.instantanea('roto', roto), '2026-12-17T23:00:00Z')
        self.assertEqual(code, 3)
        self.assertIn('ABORTADO', err)
        self.assertIn('la última versión válida sigue vigente', err)
        self.assertEqual(self.estado(), antes)

    def test_run_sin_instantanea_legible_aborta(self):
        self.assertEqual(self.corrida(os.path.join(self.work, 'no-existe'), '2026-12-16T23:00:00Z')[0], 3)
        self.assertIsNone(pub.read_pointer(self.root))

    def test_run_bloqueado_por_la_compuerta_sale_con_2_y_no_publica(self):
        d = self.instantanea()
        self.assertEqual(self.corrida(d, '2026-12-16T23:00:00Z')[0], 0)
        antes = self.estado()
        code, out, _ = self.corrida(self.instantanea('malo', self.sintetica()), '2026-12-17T23:00:00Z')
        self.assertEqual(code, 2)
        self.assertIn('BLOCKED', out)
        self.assertEqual(self.estado(), antes)
        rev = leer(os.path.join(self.work, 'trabajo', 'candidates', '20261217T230000Z', 'review.md')).decode('utf-8')
        self.assertIn('NO se publicó', rev)

    def test_run_con_el_bloqueo_ocupado_aborta(self):
        d = self.instantanea()
        with pub.Lock(self.root):
            code, _, err = self.corrida(d, '2026-12-16T23:00:00Z')
        self.assertEqual(code, 3)
        self.assertIn('Otra ejecución está publicando', err)
        self.assertIsNone(pub.read_pointer(self.root))

    def test_run_con_un_puntero_danado_aborta_sin_tocar_nada(self):
        d = self.instantanea()
        self.assertEqual(self.corrida(d, '2026-12-16T23:00:00Z')[0], 0)
        with open(os.path.join(self.root, 'current.json'), 'w') as f:
            f.write('{}')
        antes = self.estado()
        code, _, err = self.corrida(d, '2026-12-17T23:00:00Z')
        self.assertEqual(code, 3)
        self.assertEqual(self.estado(), antes)

    def test_run_sin_publish_conserva_el_comportamiento_anterior(self):
        d = self.instantanea()
        out = os.path.join(self.work, 'legacy')
        code, text, _ = self.run_main('--snapshot', d, '--out', out, '--now', '2026-12-16T23:00:00Z')
        self.assertEqual(code, 0, text)
        self.assertTrue(os.path.exists(os.path.join(out, 'latest.json')))
        self.assertFalse(os.path.exists(os.path.join(out, 'current.json')))

    def test_run_usa_el_archivo_de_decisiones_indicado_y_nunca_valida_poma(self):
        d = self.instantanea()
        cand = self.base['contract']['events']
        tabla = next(e for e in cand if e['id'].startswith('web-'))
        poma = next(e for e in cand if e['id'].startswith('poma-'))
        dec = os.path.join(self.work, 'decisions.json')
        with open(dec, 'w') as f:
            json.dump({'validate': [{'id': tabla['id'], 'by': 'prueba', 'at': '2026-12-16'}, {'id': poma['id'], 'by': 'prueba', 'at': '2026-12-16'}]}, f)
        self.assertEqual(self.corrida(d, '2026-12-16T23:00:00Z', extra=('--decisions', dec))[0], 0)
        gid = self.vigente()
        c = json.loads(leer(os.path.join(self.root, 'generations', gid, 'calendar.json')))
        est = {e['id']: e['status'] for e in c['events']}
        self.assertEqual((est[tabla['id']], est[poma['id']]), ('validated', 'pending'))
        self.assertTrue(all(e['affectsClasses'] is False for e in c['events']))

    def test_verify_status_y_restore_por_linea_de_comandos(self):
        d = self.instantanea()
        self.assertEqual(self.corrida(d, '2026-12-16T23:00:00Z')[0], 0)
        g1 = self.vigente()
        self.publicar(con_cambio(self.base, NOW_REAL + DIA, mover_inicio))  # otra generación, para que restaurar la primera sea un cambio
        g2 = self.vigente()
        self.assertNotEqual(g1, g2)
        ptr = pub.read_pointer(self.root)

        def cli(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = pub.main(list(args))
            return code, out.getvalue(), err.getvalue()
        code, out, _ = cli('status', self.root)
        self.assertEqual(code, 0)
        self.assertIn(g2, out)
        self.assertIn(ptr['contract']['version'], out)
        self.assertIn('anterior: ' + g1, out)
        code, out, err = cli('verify', self.root, '--deep')
        self.assertEqual((code, err), (0, ''))
        self.assertIn('Publicación válida', out)
        code, out, _ = cli('restore', self.root, g1, '--now', '2026-12-18T10:00:00Z')
        self.assertEqual(code, 0)
        self.assertIn('PUBLISHED', out)
        g3 = self.vigente()
        self.assertNotIn(g3, (g1, g2))
        self.assertIn(g3, out)
        self.assertEqual(len(self.gens()), 3)
        self.assertEqual(cli('restore', self.root, '20200101T000000Z-deadbeef')[0], 3, 'una generación que no existe no se restaura')
        self.assertEqual(self.vigente(), g3)
        # una publicación dañada se reconoce, se describe y se repara
        bueno = leer(os.path.join(self.root, 'latest.json'))
        with open(os.path.join(self.root, 'latest.json'), 'w') as f:
            f.write('{}')
        code, out, err = cli('verify', self.root)
        self.assertEqual(code, 4)
        self.assertIn('latest.json no es el calendario de la generación vigente', err)
        self.assertIn('NO válida', out)
        code, out, err = cli('verify', self.root, '--repair')
        self.assertEqual((code, err), (0, ''))
        self.assertIn('reparado', out)
        self.assertEqual(leer(os.path.join(self.root, 'latest.json')), bueno)
        # un puntero ilegible no se «repara»: se informa
        with open(os.path.join(self.root, 'current.json'), 'w') as f:
            f.write('basura')
        code, _, err = cli('verify', self.root, '--repair')
        self.assertEqual(code, 3)
        self.assertIn('puntero', err)


if __name__ == '__main__':
    unittest.main()
