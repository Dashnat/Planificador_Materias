"""Pruebas de construcción y de POMA/PACE sobre la instantánea SINTÉTICA (datos artificiales, solo para pruebas) y,
donde se indica, sobre la captura real de Santo Domingo. Alcance: solo la vista de Santo Domingo."""
import copy
import unittest
from functools import partial

from tests.calendar.helpers import NOW, codes, edit_items, load_real, load_snapshot, mutate
from tools.calendar.build import build as _build
from tools.calendar.parse_dom import StructureError
from tools.calendar.poma import parse_title

build = partial(_build, allow_synthetic=True)  # las fixtures sintéticas solo se construyen en pruebas


def poma(cand):
    return [e for e in cand['contract']['events'] if e['id'].startswith('poma-')]


def tabla(cand):
    return [e for e in cand['contract']['events'] if not e['id'].startswith('poma-')]


class PomaCompleto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = load_snapshot()
        cls.cand = build(cls.snap, now=NOW)

    def test_publicable_y_sin_bloqueos(self):
        self.assertEqual(self.cand['status'], 'publishable')
        self.assertEqual(codes(self.cand, 'bloquea'), [])

    def test_convocatorias_individuales_solo_de_santo_domingo(self):
        ev = poma(self.cand)
        self.assertEqual(len(ev), 13)
        por = {}
        for e in ev:
            por[e['title']] = por.get(e['title'], 0) + 1
        self.assertEqual(por, {'POMA/PACE Carreras generales (Santo Domingo)': 12,
                               'POMA/PACE Carreras Educación (Santo Domingo)': 1})
        self.assertEqual(self.cand['evidence']['poma']['counts'],
                         {'santo-domingo|Carreras generales': 12, 'santo-domingo|Carreras Educación': 1})
        for e in self.cand['contract']['events']:
            self.assertNotIn('la vega', e['title'].lower())
        self.assertEqual(self.cand['evidence']['scope'], 'santo-domingo')
        self.assertIn('La Vega no está incluida', self.cand['evidence']['scopeNote'])

    def test_la_vega_se_ignora_aunque_sus_datos_esten_rotos(self):
        def f(items):
            for r in items:
                if r.get('campus') == 'la-vega':
                    r['date'] = '2031-99-99'
                    r['category'] = 'Cualquiera'
            return items
        cand = build(edit_items(self.snap, f), now=NOW)
        self.assertEqual(cand['status'], 'publishable')
        self.assertEqual(len(poma(cand)), 13)
        self.assertEqual(codes(cand, 'excluye_poma'), [])

    def test_pending_y_sin_suspension_de_clases(self):
        for e in self.cand['contract']['events']:
            self.assertEqual(e['status'], 'pending', e['id'])
            self.assertIs(e['affectsClasses'], False, e['id'])

    def test_procedencia_en_archivo_lateral(self):
        ev = poma(self.cand)[0]
        origen = self.cand['evidence']['events'][ev['id']]
        self.assertEqual(origen['type'], 'datos-embebidos')
        self.assertTrue(origen['recordId'])
        self.assertNotIn('origin', ev)  # el contrato no cambia: la procedencia no va en el evento
        self.assertEqual(self.cand['evidence']['poma']['origin'], 'datos embebidos de la página oficial')

    def test_contrato_sin_campos_nuevos(self):
        permitidos = {'id', 'title', 'category', 'section', 'period', 'start', 'end', 'year', 'sourceUrl', 'pdfUrl',
                      'extractedAt', 'publishedAt', 'status', 'affectsClasses'}
        for e in self.cand['contract']['events']:
            self.assertLessEqual(set(e), permitidos, e['id'])
        self.assertEqual(set(self.cand['contract']), {'schema', 'version', 'generatedAt', 'source', 'events'})

    def test_titulo_de_recinto(self):
        self.assertEqual(parse_title('POMA/PACE Carreras generales (La Vega)'), ('Carreras generales', 'la-vega'))
        self.assertIsNone(parse_title('POMA/PACE Carreras generales'))
        self.assertIsNone(parse_title('POMA/PACE Carreras generales (Puerto Plata)'))


class PomaInvalido(unittest.TestCase):
    """Cada falla excluye POMA/PACE, documenta la incidencia y NO bloquea el resto."""

    @classmethod
    def setUpClass(cls):
        cls.snap = load_snapshot()
        cls.base_tabla = len(tabla(build(cls.snap, now=NOW)))

    def verificar(self, cand, codigo):
        self.assertIn(codigo, codes(cand, 'excluye_poma'))
        self.assertFalse(cand['summary']['pomaIncluido'])
        self.assertEqual(poma(cand), [])
        self.assertEqual(cand['status'], 'publishable', 'POMA/PACE no debe bloquear las demás categorías')
        self.assertEqual(len(tabla(cand)), self.base_tabla)
        self.assertFalse(cand['evidence']['poma']['included'])

    def test_sin_datos_embebidos(self):
        s = copy_without_payload(self.snap)
        self.verificar(build(s, now=NOW), 'poma_sin_datos_embebidos')

    def test_recinto_incoherente(self):
        def f(items):
            for r in items:
                if r.get('campus') == 'santo-domingo' and r['label'].startswith('POMA'):
                    r['campus'] = 'la-vega'  # el título dice Santo Domingo y el registro dice otro recinto
                    break
            return items
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_recinto_incoherente')

    def test_registro_sin_recinto_ni_titulo_reconocible(self):
        def f(items):
            for r in items:
                if r.get('campus') == 'santo-domingo' and r['label'].startswith('POMA/PACE Carreras Educ'):
                    r['label'] = 'POMA/PACE Carreras Educación'
                    del r['campus']
            return items
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_titulo_no_reconocido')

    def test_anio_distinto_al_que_muestra_la_pagina(self):
        def f(items):
            for r in items:
                if r['label'].startswith('POMA') and r['date'] == '2027-02-01':
                    r['date'] = '2031-02-01'
            return items
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_anio_distinto')

    def test_fecha_visible_sin_registro_embebido(self):
        def f(items):
            return [r for r in items if not (r['label'].startswith('POMA/PACE Carreras generales (Santo') and r['date'] == '2027-01-11')]
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_fecha_visible_sin_registro')

    def test_convocatoria_repetida(self):
        def f(items):
            dup = copy.deepcopy(next(r for r in items if r['label'].startswith('POMA') and r['date'] == '2027-02-08'))
            dup['id'] = 'otro-id'
            return items + [dup]
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_duplicada')

    def test_registro_con_fecha_invalida(self):
        def f(items):
            for r in items:
                if r['label'].startswith('POMA') and r['date'] == '2027-02-08':
                    r['date'] = '2027-02-30'
            return items
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_registro_invalido')

    def test_perdida_frente_a_la_ultima_version(self):
        prev = build(self.snap, now=NOW)
        def f(items):
            # desaparece una convocatoria de Santo Domingo que NO es visible en la tabla
            r0 = next(r for r in items if r['label'].startswith('POMA/PACE Carreras generales (Santo') and r['date'] not in ('2027-01-11', '2027-04-05'))
            return [r for r in items if r is not r0]
        cand = build(edit_items(self.snap, f), previous_contract=prev['contract'], previous_evidence=prev['evidence'], now=NOW)
        self.verificar(cand, 'poma_perdida')

    def test_conteos_previos_de_otros_recintos_no_cuentan(self):
        prev = build(self.snap, now=NOW)
        ev = copy.deepcopy(prev['evidence'])
        ev['poma']['counts']['la-vega|Carreras generales'] = 10  # una versión anterior que sí traía La Vega
        cand = build(self.snap, previous_contract=prev['contract'], previous_evidence=ev, now=NOW)
        self.assertEqual(cand['status'], 'publishable')
        self.assertTrue(cand['summary']['pomaIncluido'])
        self.assertEqual(codes(cand, 'excluye_poma'), [])

    def test_categoria_inesperada(self):
        def f(items):
            for r in items:
                if r['label'].startswith('POMA') and r['date'] == '2027-02-08':
                    r['category'] = 'Pagos'
            return items
        self.verificar(build(edit_items(self.snap, f), now=NOW), 'poma_categoria_inesperada')


def copy_without_payload(snapshot):
    s = copy.deepcopy(snapshot)
    for layers in s['views'].values():
        layers['raw'] = '<html><body>sin datos</body></html>'
    return s


class BloqueosDeLasDemasCategorias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = load_snapshot()

    def test_misma_actividad_con_fechas_distintas_bloquea(self):
        # se duplica una fila de la tabla con otras fechas: contradicción dentro de la propia página
        fila = '<tr><td>Retiro de Asignaturas</td><td><span>06/01/27</span></td><td><span>17/03/27</span></td>'
        s = mutate(self.snap, old='<tr><td>Retiro de Asignaturas</td>', new=fila + '<td><span>/</span></td><td><span>/</span></td><td><span>/</span></td><td><span>/</span></td></tr><tr><td>Retiro de Asignaturas</td>')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('contradiccion_fechas', codes(cand, 'bloquea'))

    def test_fila_repetida_identica_no_bloquea(self):
        s = mutate(self.snap, old='<tr><td>Modificación</td>', new='<tr><td>Modificación</td><td><span>21/12/26</span></td><td><span>22/12/26</span></td><td><span>29/04/27</span></td><td><span>30/04/27</span></td><td><span>27/08/27</span></td><td><span>28/08/27</span></td></tr><tr><td>Modificación</td>')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'publishable')
        self.assertIn('fila_repetida', codes(cand, 'info'))

    def test_fin_anterior_al_inicio_bloquea(self):
        s = mutate(self.snap, old='<span>11/01/27</span></td><td><span>31/03/27</span>', new='<span>11/01/27</span></td><td><span>31/12/26</span>')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('fin_anterior_inicio', codes(cand, 'bloquea'))

    def test_fecha_visible_sin_registro_embebido_bloquea(self):
        s = mutate(self.snap, old='<span>04/03/27</span>', new='<span>06/03/27</span>')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('fecha_visible_sin_registro', codes(cand, 'bloquea'))

    def test_fecha_con_formato_irreconocible_bloquea(self):
        s = mutate(self.snap, old='<span>04/03/27</span>', new='<span>marzo 4</span>')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('celda_invalida', codes(cand, 'bloquea'))

    def test_celda_con_una_sola_fecha_bloquea(self):
        s = mutate(self.snap, old='<span>04/03/27</span></td><td><span>10/03/27</span>', new='<span>04/03/27</span></td><td><span>/</span>')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('celda_invalida', codes(cand, 'bloquea'))

    def test_si_la_pagina_no_muestra_santo_domingo_seleccionado_bloquea(self):
        s = mutate(self.snap, old='aria-selected="true"><span>Santo Domingo', new='aria-selected="false"><span>Santo Domingo')
        cand = build(s, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('recinto_no_coincide', codes(cand, 'bloquea'))

    def test_sin_la_vista_de_santo_domingo_se_aborta(self):
        s = copy.deepcopy(self.snap)
        del s['views']['santo-domingo']
        with self.assertRaises(StructureError):
            build(s, now=NOW)

    def test_la_ausencia_de_la_vega_no_bloquea_ni_cambia_nada(self):
        self.assertEqual(list(self.snap['views']), ['santo-domingo'])  # load() ya no trae La Vega
        cand = build(self.snap, now=NOW)
        self.assertEqual(cand['status'], 'publishable')
        self.assertEqual([i for i in cand['incidents'] if 'vega' in (i['code'] + i['message'] + i['where']).lower()], [])

    def test_instantanea_sintetica_no_es_publicable_sin_permiso_explicito(self):
        cand = _build(self.snap, now=NOW)  # sin allow_synthetic
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('instantanea_sintetica', codes(cand, 'bloquea'))
        self.assertTrue(cand['evidence']['synthetic'])

    def test_seccion_ausente_aborta(self):
        s = copy.deepcopy(self.snap)
        dom = s['views']['santo-domingo']['dom']
        i = dom.index('<section id="section-pagos"')
        s['views']['santo-domingo']['dom'] = dom[:i] + '</main>'
        with self.assertRaises(StructureError):
            build(s, now=NOW)

    def test_perdida_masiva_bloquea(self):
        prev = build(self.snap, now=NOW)
        # la versión previa tenía muchos más eventos de tabla de los que la página muestra ahora
        extra = [dict(e, id='web-viejo-%d' % i) for i, e in enumerate(tabla(prev)[:60])]
        pc = copy.deepcopy(prev['contract'])
        pc['events'] = pc['events'] + extra
        cand = build(self.snap, previous_contract=pc, now=NOW)
        self.assertEqual(cand['status'], 'blocked')
        self.assertIn('perdida_masiva', codes(cand, 'bloquea'))

    def test_perdida_menor_solo_informa(self):
        prev = build(self.snap, now=NOW)
        pc = copy.deepcopy(prev['contract'])
        pc['events'].append(dict(tabla(prev)[0], id='web-viejo-1'))
        cand = build(self.snap, previous_contract=pc, now=NOW)
        self.assertEqual(cand['status'], 'publishable')
        self.assertIn('eventos_retirados', codes(cand, 'info'))

    def test_sin_datos_embebidos_no_bloquea_las_tablas(self):
        cand = build(copy_without_payload(self.snap), now=NOW)
        self.assertEqual(cand['status'], 'publishable')
        self.assertIn('sin_datos_embebidos_para_cotejo', codes(cand, 'info'))
        self.assertGreater(len(tabla(cand)), 100)


class Decisiones(unittest.TestCase):
    def test_validated_solo_con_aprobacion_explicita_y_nunca_poma(self):
        snap = load_snapshot()
        base = build(snap, now=NOW)
        eid = tabla(base)[0]['id']
        pid = poma(base)[0]['id']
        dec = {'validate': [{'id': eid, 'by': 'revisora', 'at': '2026-12-17'},
                            {'id': pid, 'by': 'revisora', 'at': '2026-12-17'},
                            {'id': tabla(base)[1]['id']}]}  # sin autor ni fecha: ignorada
        c = build(snap, decisions=dec, now=NOW)
        estado = {e['id']: e['status'] for e in c['contract']['events']}
        self.assertEqual(estado[eid], 'validated')
        self.assertEqual(estado[pid], 'pending')
        self.assertEqual(estado[tabla(base)[1]['id']], 'pending')
        self.assertTrue(all(e['affectsClasses'] is False for e in c['contract']['events']))
        self.assertIn('decision_ignorada', codes(c, 'info'))


if __name__ == '__main__':
    unittest.main()
