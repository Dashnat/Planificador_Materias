import unittest

from tests.calendar.helpers import load_snapshot, mutate  # noqa: F401  (también prepara sys.path)
from tools.calendar.normalize import DateError, fold, group_for, is_empty_cell, parse_dmy, safe_id
from tools.calendar.parse_dom import StructureError, is_poma, parse_view, view_events


class Normalize(unittest.TestCase):
    def test_formatos_de_fecha_del_calendario(self):
        self.assertEqual(parse_dmy('05/01/27'), '2027-01-05')
        self.assertEqual(parse_dmy('5/01/27'), '2027-01-05')
        self.assertEqual(parse_dmy('5/4/2027'), '2027-04-05')
        self.assertEqual(parse_dmy('28/01/2027'), '2027-01-28')
        self.assertEqual(parse_dmy('14/01/28'), '2028-01-14')

    def test_fechas_imposibles_o_ambiguas_se_rechazan(self):
        for bad in ('31/02/27', '00/01/27', '2027-01-05', '5-1-27', '', '/', 'abc'):
            with self.assertRaises(DateError, msg=bad):
                parse_dmy(bad)

    def test_celda_vacia(self):
        for t in ('/', '', ' / ', '-', '—'):
            self.assertTrue(is_empty_cell(t))
        self.assertFalse(is_empty_cell('05/01/27'))

    def test_fold_y_id_seguro(self):
        self.assertEqual(fold('  Matriculación   en LÍNEA '), 'matriculacion en linea')
        i = safe_id('abc DEF/ñ', 'poma-')
        self.assertRegex(i, r'^[A-Za-z0-9_.:\-]{1,80}$')
        self.assertLessEqual(len(safe_id('x' * 200)), 80)

    def test_subgrupo_informativo(self):
        self.assertEqual(group_for('academico', 'Encuentro de acogida a estudiantes de nuevo ingreso GRADO'), 'Acogida')
        self.assertEqual(group_for('academico', 'Vacaciones Colectivas 2026-2027'), 'Vacaciones')
        self.assertEqual(group_for('pagos', '1er. Pago'), 'Pagos')  # sin regla: nombre original de la pestaña


class TablasVisibles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = load_snapshot()
        cls.sd = parse_view(cls.snap['views']['santo-domingo']['dom'])

    def test_recinto_seleccionado_y_solo_santo_domingo_en_la_instantanea(self):
        self.assertEqual(self.sd['campus'], 'santo-domingo')
        self.assertEqual(list(self.snap['views']), ['santo-domingo'])  # La Vega no forma parte del alcance

    def test_seis_secciones_con_sus_filas(self):
        rows = {t['section']: len(t['rows']) for t in self.sd['tables']}
        self.assertEqual(rows, {'admisiones': 3, 'matriculacion': 5, 'academico': 15, 'pruebas': 8, 'graduaciones': 5, 'pagos': 5})

    def test_graduaciones_cuatro_convocatorias_ocho_columnas(self):
        g = next(t for t in self.sd['tables'] if t['section'] == 'graduaciones')
        self.assertEqual(len(g['periods']), 4)
        self.assertTrue(all(len(r['cells']) == 8 for r in g['rows']))
        evs, inc = view_events('santo-domingo', {'tables': [g]})
        grad = [e for e in evs if e['title'] == 'Fecha de graduación*']
        self.assertEqual([e['start'] for e in grad], ['2027-01-28', '2027-04-22', '2027-07-29', '2027-11-18'])
        self.assertTrue(all(e['end'] == '' for e in grad))  # inicio = final -> evento de una sola fecha

    def test_celdas_con_barra_no_generan_evento(self):
        evs, _ = view_events('santo-domingo', self.sd)
        vac = [e for e in evs if e['title'].startswith('Vacaciones Colectivas')]
        self.assertEqual(len(vac), 1)
        self.assertEqual((vac[0]['start'], vac[0]['end']), ('2026-12-23', '2027-01-04'))

    def test_poma_no_sale_de_las_tablas(self):
        evs, _ = view_events('santo-domingo', self.sd)
        self.assertFalse([e for e in evs if is_poma(e['title'])])

    def test_placeholder_se_excluye_con_incidencia(self):
        tabla = {'tables': [{'section': 'academico', 'periods': ['Enero-Abril'], 'periods_green': [False],
                             'rows': [{'label': 'example message', 'cells': ['15/09/26', '20/09/26'], 'green': [False, False]}]}]}
        evs, inc = view_events('santo-domingo', tabla)
        self.assertEqual(evs, [])
        self.assertIn('placeholder_excluido', [i['code'] for i in inc])

    def test_el_titulo_es_el_de_la_pagina_sin_recinto_inventado(self):
        evs, _ = view_events('santo-domingo', self.sd)
        for e in evs:
            self.assertNotIn('la vega', e['title'].lower())
            self.assertNotIn('recinto', e['origin'])

    def test_eventos_de_una_fecha_y_rangos(self):
        evs, _ = view_events('santo-domingo', self.sd)
        a = [e for e in evs if e['title'].startswith('Encuentro de acogida') and e['title'].endswith('GRADO')]
        self.assertEqual([(e['start'], e['end']) for e in a], [('2027-01-05', ''), ('2027-05-03', ''), ('2027-09-01', '')])
        sol = next(e for e in evs if e['title'] == 'Solicitud de Nuevo Ingreso' and e['period'] == 'Enero-Abril')
        self.assertEqual((sol['start'], sol['end']), ('2026-09-14', '2026-12-09'))  # se toma lo que muestra la página

    def test_ids_estables_y_unicos(self):
        evs, _ = view_events('santo-domingo', self.sd)
        ids = [e['id'] for e in evs]
        self.assertEqual(len(ids), len(set(ids)))
        evs2, _ = view_events('santo-domingo', parse_view(self.snap['views']['santo-domingo']['dom']))
        self.assertEqual(ids, [e['id'] for e in evs2])


class CambiosDeEstructura(unittest.TestCase):
    def test_seccion_desconocida(self):
        s = mutate(load_snapshot(), old='id="section-pagos"', new='id="section-nueva"')
        with self.assertRaises(StructureError):
            parse_view(s['views']['santo-domingo']['dom'])

    def test_fila_con_columnas_de_mas(self):
        s = mutate(load_snapshot(), old='<td><span>/</span></td>', new='<td><span>/</span></td><td><span>/</span></td>')
        with self.assertRaises(StructureError):
            parse_view(s['views']['santo-domingo']['dom'])

    def test_tabla_sin_encabezado(self):
        s = mutate(load_snapshot(), old='<thead>', new='<thead hidden="x"><!--', count=1)
        s['views']['santo-domingo']['dom'] = s['views']['santo-domingo']['dom'].replace('</thead>', '--></thead>', 1)
        # el encabezado de la primera tabla quedó comentado: debe detectarse
        with self.assertRaises(StructureError):
            parse_view(s['views']['santo-domingo']['dom'])


if __name__ == '__main__':
    unittest.main()
