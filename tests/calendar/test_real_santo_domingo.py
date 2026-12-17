"""El parser contra la captura REAL y COMPLETA de la vista de Santo Domingo (2026-12-16, con meta.json).
Las pruebas se omiten si la carpeta no está. La captura parcial anterior (web-2026-12-16, sin meta.json) se conserva
como evidencia y aquí solo se comprueba que su contenido coincide con la completa."""
import collections
import json
import os
import unittest

from tests.calendar.helpers import REAL, REAL_PARCIAL
from tools.calendar.parse_dom import is_poma, parse_view, view_events
from tools.calendar.parse_embedded import find_items
from tools.calendar.poma import parse_title

DOM = os.path.join(REAL, 'santo-domingo.dom.html')
RAW = os.path.join(REAL, 'santo-domingo.raw.html')


@unittest.skipUnless(os.path.exists(DOM) and os.path.exists(RAW) and os.path.exists(os.path.join(REAL, 'meta.json')),
                     'no está la captura real completa de Santo Domingo')
class SantoDomingoReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(DOM, encoding='utf-8') as f:
            cls.parsed = parse_view(f.read())
        with open(RAW, encoding='utf-8') as f:
            cls.items = find_items(f.read())

    def test_las_seis_secciones_de_la_pagina(self):
        self.assertEqual(self.parsed['campus'], 'santo-domingo')
        self.assertEqual({t['section']: len(t['rows']) for t in self.parsed['tables']},
                         {'admisiones': 3, 'matriculacion': 5, 'academico': 15, 'pruebas': 8, 'graduaciones': 5, 'pagos': 5})
        self.assertEqual([t['section'] for t in self.parsed['tables']],
                         ['admisiones', 'matriculacion', 'academico', 'pruebas', 'graduaciones', 'pagos'])
        grad = next(t for t in self.parsed['tables'] if t['section'] == 'graduaciones')
        self.assertEqual(len(grad['periods']), 4)

    def test_eventos_de_tabla_sin_incidencias(self):
        evs, inc = view_events('santo-domingo', self.parsed)
        self.assertEqual(len(evs), 118)
        self.assertEqual(inc, [])
        self.assertEqual(len({e['id'] for e in evs}), 118)
        self.assertEqual({e['category'] for e in evs}, {'Admisiones', 'Matriculación', 'Académico', 'Pruebas', 'Graduaciones', 'Pagos'})

    def test_datos_embebidos_y_poma_de_santo_domingo(self):
        self.assertEqual(len(self.items), 142)
        poma = [r for r in self.items if r['label'].startswith('POMA/PACE')]
        c = collections.Counter((r.get('campus'), parse_title(r['label'])[0]) for r in poma)
        self.assertEqual(c[('santo-domingo', 'Carreras generales')], 12)
        self.assertEqual(c[('santo-domingo', 'Carreras Educación')], 1)
        # los datos embebidos traen también las de La Vega: están en la página, pero fuera del alcance (no se incorporan)
        self.assertEqual(c[('la-vega', 'Carreras generales')], 10)
        visibles = [r for t in self.parsed['tables'] for r in t['rows'] if is_poma(r['label'])]
        self.assertEqual(len(visibles), 2)  # la tabla solo resume: 2 filas visibles frente a 13 convocatorias

    def test_indicador_verde_en_la_columna_enero_abril(self):
        pr = next(t for t in self.parsed['tables'] if t['section'] == 'admisiones')
        self.assertEqual(pr['periods_green'], [True, False, False])  # encabezados: solo Enero-Abril es verde
        fila = next(r for r in pr['rows'] if r['label'] == 'Solicitud de Nuevo Ingreso')
        self.assertEqual(fila['green'], [False, False, True, True, False, False])


@unittest.skipUnless(os.path.exists(DOM) and os.path.exists(os.path.join(REAL_PARCIAL, 'santo-domingo.dom.html')),
                     'faltan las capturas')
class CapturaParcialAnterior(unittest.TestCase):
    def test_mismo_contenido_que_la_completa(self):
        def leer(d, n):
            with open(os.path.join(d, n), encoding='utf-8') as f:
                return f.read()
        self.assertEqual(parse_view(leer(REAL_PARCIAL, 'santo-domingo.dom.html')), parse_view(leer(REAL, 'santo-domingo.dom.html')))
        key = lambda it: sorted(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in it)  # noqa: E731
        self.assertEqual(key(find_items(leer(REAL_PARCIAL, 'santo-domingo.raw.html'))), key(find_items(leer(REAL, 'santo-domingo.raw.html'))))
        self.assertFalse(os.path.exists(os.path.join(REAL_PARCIAL, 'meta.json')))  # sigue siendo la captura parcial


if __name__ == '__main__':
    unittest.main()
