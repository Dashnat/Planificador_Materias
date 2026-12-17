"""Clasificación de las categorías del calendario institucional con el código REAL de index.html (instCat / instValidate), en Node.

El extractor guarda el apartado de la página en «category» («Académico», «Pruebas»…) y un subgrupo informativo en «section»
(«Docencia», «POMA/PACE»…). Estas pruebas fijan que los seis apartados oficiales se reconocen, que un subgrupo no cambia el apartado,
que lo desconocido va a «Otras» y que clasificar no modifica ni duplica los eventos."""
import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.calendar.helpers import NOW_REAL, ROOT, load_real
from tests.calendar.test_gate_contract import _extraer_validador
from tools.calendar.build import build

NODE = shutil.which('node')
APARTADOS = {'Admisiones': 'admisiones', 'Matriculación': 'matriculacion', 'Académico': 'academico',
             'Pruebas': 'pruebas', 'Graduaciones': 'graduaciones', 'Pagos': 'pagos'}

JS = r'''
const casos = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
const out = {};
out.cat = casos.cat.map(([c, s]) => { const r = instCat(c, s); return [r.key, r.label, r.color]; });
out.docs = casos.docs.map(raw => {
  const antes = JSON.stringify(raw), v = instValidate(raw);
  return {ok: v.ok, error: v.error, intacto: antes === JSON.stringify(raw), skipped: v.skipped.length, dups: v.dups.length,
    events: v.events.map(e => ({id: e.id, title: e.title, category: e.category, section: e.section, catKey: e.catKey, catLabel: e.catLabel, color: e.color}))};
});
out.cats = INST_CATS.map(c => [c[0], c[1], c[3]]);
out.otras = INST_OTRAS;
console.log(JSON.stringify(out));
'''


def correr(cat=(), docs=()):
    d = tempfile.mkdtemp(prefix='inst-cat-')
    try:
        with open(os.path.join(d, 'v.js'), 'w', encoding='utf-8') as f:
            f.write(_extraer_validador() + JS)
        with open(os.path.join(d, 'c.json'), 'w', encoding='utf-8') as f:
            json.dump({'cat': [list(c) for c in cat], 'docs': list(docs)}, f, ensure_ascii=False)
        r = subprocess.run([NODE, os.path.join(d, 'v.js'), os.path.join(d, 'c.json')], capture_output=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode('utf-8', 'replace'))
        return json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])
    finally:
        shutil.rmtree(d, True)


def claves(*pares):
    return [x[0] for x in correr(cat=pares)['cat']]


def doc_con(eventos):
    base = build(load_real(), now=NOW_REAL)['contract']
    d = copy.deepcopy(base)
    d['events'] = eventos
    return d


def evento(i, categoria='Pagos', seccion='Pagos', **kw):
    e = {'id': 'x-%s' % i, 'title': 'Evento %s' % i, 'start': '2026-12-%02d' % (i + 1), 'status': 'pending', 'affectsClasses': False}
    if categoria is not None:
        e['category'] = categoria
    if seccion is not None:
        e['section'] = seccion
    e.update(kw)
    return e


@unittest.skipUnless(NODE, 'node no está disponible')
class ClasificacionDeApartados(unittest.TestCase):
    def test_los_seis_apartados_oficiales_se_reconocen(self):
        res = correr(cat=[(n, n) for n in APARTADOS])['cat']
        self.assertEqual([r[0] for r in res], list(APARTADOS.values()))
        self.assertEqual([r[1] for r in res], list(APARTADOS))  # nombre visible = nombre del apartado en la página

    def test_cada_apartado_tiene_clave_nombre_y_color_propios(self):
        r = correr()
        self.assertEqual([c[0] for c in r['cats']], list(APARTADOS.values()))
        self.assertEqual([c[1] for c in r['cats']], list(APARTADOS))
        colores = [c[2] for c in r['cats']] + [r['otras'][2]]
        self.assertEqual(len(set(colores)), 7, 'seis apartados + «Otras» con siete colores distintos')

    def test_mayusculas_tildes_espacios_y_signos_no_cambian_el_apartado(self):
        variantes = {'admisiones': ['ADMISIONES', '  admisiones ', 'Admisión', 'admision'],
                     'matriculacion': ['MATRICULACIÓN', 'matriculacion', 'Matrícula', 'matricula', 'Matriculación:', ' Matriculación '],
                     'academico': ['ACADÉMICO', 'academico', 'Académico.', 'Academica', ' Académico \t'],
                     'pruebas': ['PRUEBAS', 'prueba', 'Pruebas '],
                     'graduaciones': ['GRADUACIONES', 'Graduación', 'graduacion', '\nGraduaciones'],
                     'pagos': ['PAGOS', 'Pago', ' pagos ', 'Pagos.']}
        for clave, lista in variantes.items():
            for v in lista:
                with self.subTest(v=v):
                    self.assertEqual(claves((v, None)), [clave])
                    self.assertEqual(claves((v, 'Docencia')), [clave])

    def test_categorias_desconocidas_van_a_otras(self):
        for v in ('Becas', 'Calendario', 'Docencia', 'Acogida', 'Evaluaciones', 'Vacaciones', 'Pagos de Admisiones', 'Admisiones y Matrícula',
                  'Académico y Pruebas', 'Pruebas especiales', 'Subpagos', 'Desacademico', 'La Vega', '2026', '???'):
            with self.subTest(v=v):
                self.assertEqual(claves((v, None)), ['otras'])

    def test_sin_categoria_ni_seccion_va_a_otras(self):
        self.assertEqual(claves((None, None), ('', ''), ('   ', '  '), ('', 'Docencia'), (None, 'POMA/PACE')), ['otras'] * 5)

    def test_la_seccion_se_usa_solo_si_la_categoria_viene_vacia(self):
        self.assertEqual(claves((None, 'Pruebas'), ('', 'Académico'), ('  ', 'Pagos'), (None, 'Matriculación')),
                         ['pruebas', 'academico', 'pagos', 'matriculacion'])

    def test_un_subgrupo_no_cambia_el_apartado(self):
        # «Académico / Admisiones» (Medicina) sigue siendo Académico; «Pruebas / POMA/PACE» sigue siendo Pruebas
        self.assertEqual(claves(('Académico', 'Admisiones'), ('Pruebas', 'POMA/PACE'), ('Pagos', 'Matriculación'), ('Admisiones', 'Pagos')),
                         ['academico', 'pruebas', 'pagos', 'admisiones'])

    def test_una_categoria_nueva_no_se_reclasifica_por_su_seccion(self):
        self.assertEqual(claves(('Becas', 'Pagos'), ('Becas', 'Admisiones')), ['otras', 'otras'])


@unittest.skipUnless(NODE, 'node no está disponible')
class ClasificarNoTocaLosDatos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = build(load_real(), now=NOW_REAL)['contract']
        cls.res = correr(docs=[cls.doc])['docs'][0]

    def test_el_calendario_real_se_acepta_y_ningun_evento_cae_en_otras(self):
        self.assertTrue(self.res['ok'], self.res['error'])
        self.assertEqual(self.res['skipped'], 0)
        self.assertEqual(self.res['dups'], 0)
        self.assertEqual({e['catKey'] for e in self.res['events']}, set(APARTADOS.values()))
        self.assertEqual([e for e in self.res['events'] if e['catKey'] == 'otras'], [])

    def test_cada_evento_queda_en_el_apartado_de_su_category_del_extractor(self):
        for src, e in zip(self.doc['events'], self.res['events']):
            self.assertEqual(e['catKey'], APARTADOS[src['category']], src['title'])
            self.assertEqual(e['catLabel'], src['category'])

    def test_sin_perdidas_ni_duplicados_y_titulos_originales(self):
        self.assertEqual(len(self.res['events']), len(self.doc['events']))
        self.assertEqual(len({e['id'] for e in self.res['events']}), len(self.doc['events']))
        self.assertEqual([e['id'] for e in self.res['events']], [e['id'] for e in self.doc['events']])
        self.assertEqual([e['title'] for e in self.res['events']], [e['title'] for e in self.doc['events']])
        self.assertEqual([e['category'] for e in self.res['events']], [e['category'] for e in self.doc['events']])
        self.assertEqual([e['section'] for e in self.res['events']], [e['section'] for e in self.doc['events']])

    def test_el_documento_original_no_se_modifica(self):
        self.assertTrue(self.res['intacto'])

    def test_las_secciones_originales_se_conservan(self):
        secciones = {e['section'] for e in self.res['events'] if e['catKey'] == 'academico'}
        self.assertIn('Docencia', secciones)
        self.assertIn('Admisiones', secciones, 'el subgrupo «Admisiones» de Académico se conserva como sección')
        self.assertEqual({e['catKey'] for e in self.res['events'] if e['section'] == 'POMA/PACE'}, {'pruebas'})

    def test_datos_con_uno_de_los_dos_campos_ausentes(self):
        eventos = [evento(0, 'Pruebas', None), evento(1, None, 'Pruebas'), evento(2, 'Becas', None), evento(3, None, None),
                   evento(4, 'Académico', 'Admisiones'), evento(5, '', 'Pagos'), evento(6, 'Pagos', 'Pagos')]
        r = correr(docs=[doc_con(eventos)])['docs'][0]
        self.assertTrue(r['ok'], r['error'])
        self.assertEqual([e['catKey'] for e in r['events']], ['pruebas', 'pruebas', 'otras', 'otras', 'academico', 'pagos', 'pagos'])
        self.assertEqual([e['title'] for e in r['events']], ['Evento %d' % i for i in range(7)])
        self.assertEqual(r['events'][2]['category'], 'Becas', 'el nombre original de un apartado nuevo se conserva')
        self.assertEqual(len(r['events']), 7, 'tener category y section no duplica eventos')

    def test_mismo_evento_con_category_y_section_iguales_no_se_duplica(self):
        r = correr(docs=[doc_con([evento(0, 'Pagos', 'Pagos'), evento(1, 'Pagos', 'Pagos')])])['docs'][0]
        self.assertEqual(len(r['events']), 2)
        self.assertEqual(len({e['id'] for e in r['events']}), 2)


class ColoresDeLasCategorias(unittest.TestCase):
    def test_los_siete_colores_se_distinguen(self):
        import itertools
        import math
        with open(os.path.join(ROOT, 'index.html'), encoding='utf-8') as f:
            html = f.read()
        bloque = html[html.index('const INST_CATS=['):html.index('const _instNorm=')]
        colores = re.findall(r"'(#[0-9a-fA-F]{6})'", bloque)
        self.assertEqual(len(colores), 7)

        def lab(h):
            v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
            X, Y, Z = (.4124 * v[0] + .3576 * v[1] + .1805 * v[2]) / .95047, .2126 * v[0] + .7152 * v[1] + .0722 * v[2], (.0193 * v[0] + .1192 * v[1] + .9505 * v[2]) / 1.08883
            f = lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116  # noqa: E731
            return 116 * f(Y) - 16, 500 * (f(X) - f(Y)), 200 * (f(Y) - f(Z))
        minimo = min(math.dist(lab(a), lab(b)) for a, b in itertools.combinations(colores, 2))
        self.assertGreaterEqual(minimo, 28, 'separación mínima entre colores (ΔE)')


if __name__ == '__main__':
    unittest.main()
