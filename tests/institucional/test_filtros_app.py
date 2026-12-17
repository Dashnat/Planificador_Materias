"""Filtros y presentación de las categorías del calendario institucional en la app REAL (index.html desde disco).

Mismo mecanismo que tests/importer/test_app_real.py: Playwright con Edge/Chrome, un perfil nuevo y aislado por prueba, la copia
institucional sembrada en su clave propia y sin red. Se omiten si Playwright o el navegador no están disponibles."""
import copy
import json
import os
import unittest
from collections import Counter

from tests.calendar.helpers import NOW_REAL, load_real
from tests.importer.harness import INDEX
from tests.importer.test_app_real import BKEY, INST_KEY, KEY, SEED, Sesion, _lanzar, sync_playwright
from tools.calendar.build import build

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
APARTADOS = [('admisiones', 'Admisiones', 'Admisiones'), ('matriculacion', 'Matriculación', 'Matriculación'), ('academico', 'Académico', 'Académico'),
             ('pruebas', 'Pruebas', 'Pruebas'), ('graduaciones', 'Graduaciones', 'Graduaciones'), ('pagos', 'Pagos', 'Pagos')]
CLAVE_DE = {nombre: clave for clave, nombre, _ in APARTADOS}
PROPIO = ['activities', 'acad', 'periods', 'subjects', 'currentPeriodId']


def payload_real():
    return build(load_real(), now=NOW_REAL)['contract']


def meses_de(e):
    """Meses (AAAA-MM) que toca un evento."""
    ini, fin = e['start'][:7], (e.get('end') or e['start'])[:7]
    out, a, m = [], int(ini[:4]) * 12 + int(ini[5:]) - 1, int(fin[:4]) * 12 + int(fin[5:]) - 1
    for x in range(a, m + 1):
        out.append('%04d-%02d' % (x // 12, x % 12 + 1))
    return out


def en_mes(eventos, ym):
    return [e for e in eventos if ym in meses_de(e)]


def mes_mas_cargado(eventos):
    c = Counter(m for e in eventos for m in meses_de(e))
    return sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


@unittest.skipUnless(sync_playwright and os.path.exists(INDEX), 'Playwright no está disponible')
class FiltrosDelCalendarioInstitucional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._pw = sync_playwright().start()
        cls.browser = _lanzar(cls._pw)
        if cls.browser is None:
            cls._pw.stop()
            raise unittest.SkipTest('no hay un navegador Chromium/Edge/Chrome para las pruebas de la app')
        cls.payload = payload_real()
        cls.eventos = cls.payload['events']

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()

    # ---- ayudas ----
    def abrir(self, payload=None, **kw):
        s = Sesion(self.browser, inst_payload=payload or self.payload, **kw)
        self.addCleanup(s.cerrar)
        s.page.locator('#v-calendario [data-mode="acad"]').click()
        s.page.wait_for_selector('[data-aic]')
        return s

    def ir_a(self, s, ym):
        p = s.page
        destino = int(ym[:4]) * 12 + int(ym[5:]) - 1
        for _ in range(80):
            nombre, anio = p.inner_text('.caltitle').strip().lower().split()
            actual = int(anio) * 12 + MESES.index(nombre)
            if actual == destino:
                return
            p.click('[data-an="%d"]' % (1 if destino > actual else -1))
        self.fail('no se llegó a ' + ym)

    def chips(self, s):
        return {c['k']: c for c in s.page.eval_on_selector_all('[data-aic]', '''els => els.map(e => ({k: e.dataset.aic, on: e.getAttribute('aria-pressed') === 'true',
            txt: e.innerText.trim(), n: +e.querySelector('.cnt').innerText, zero: e.classList.contains('zero')}))''')}

    def activas(self, s):
        return sorted(k for k, c in self.chips(s).items() if c['on'])

    def lista(self, s):
        """Filas institucionales del listado del mes: [(id, texto de la etiqueta)]."""
        return s.page.eval_on_selector_all('.alist li[data-ie]', "els => els.map(e => [e.dataset.ie, e.querySelector('.tg').innerText.trim()])")

    def ids(self, s):
        return [i for i, _ in self.lista(s)]

    def personales(self, s):
        return s.page.eval_on_selector_all('.alist li[data-ae]', 'els => els.map(e => e.dataset.ae)')

    def vacio(self, s):
        l = s.page.locator('.alist li[data-vacio]')
        return l.inner_text() if l.count() else None

    def solo(self, s, *claves):
        s.page.click('[data-aicall="none"]')
        for k in claves:
            s.page.click('[data-aic="%s"]' % k)

    def esperados(self, claves, ym):
        return sorted(e['id'] for e in en_mes(self.eventos, ym) if CLAVE_DE[e['category']] in claves)

    # ---- chips ----
    def test_los_seis_apartados_aparecen_con_su_nombre_conteo_y_sin_otras(self):
        s = self.abrir()
        chips = self.chips(s)
        self.assertEqual(list(chips), [k for k, _, _ in APARTADOS])
        cuenta = Counter(CLAVE_DE[e['category']] for e in self.eventos)
        for k, nombre, _ in APARTADOS:
            self.assertTrue(chips[k]['txt'].startswith(nombre), chips[k]['txt'])
            self.assertEqual(chips[k]['n'], cuenta[k], k)
            self.assertTrue(chips[k]['on'] and not chips[k]['zero'], k)
        self.assertNotIn('otras', chips, 'sin apartados desconocidos no hay chip «Otras»')
        self.assertEqual(s.errores, [])

    def test_cada_apartado_se_selecciona_individualmente(self):
        s = self.abrir()
        for k, nombre, _ in APARTADOS:
            with self.subTest(apartado=k):
                ym = mes_mas_cargado([e for e in self.eventos if CLAVE_DE[e['category']] == k])
                self.ir_a(s, ym)
                self.solo(s, k)
                self.assertEqual(self.activas(s), [k])
                self.assertEqual(sorted(self.ids(s)), self.esperados({k}, ym))
                self.assertGreater(len(self.ids(s)), 0)
                self.assertEqual({t for _, t in self.lista(s)}, {nombre}, 'la etiqueta de cada fila es el apartado elegido')
                self.assertEqual(len(self.ids(s)), len(set(self.ids(s))), 'sin duplicados')
                # y en la cuadrícula del mes solo hay botones de ese apartado
                celdas = s.page.eval_on_selector_all('.month [data-ie]', 'els => els.map(e => e.dataset.ie)')
                self.assertTrue(set(celdas) <= set(self.esperados({k}, ym)))
        self.assertEqual(s.errores, [])

    def test_combinar_varios_apartados_y_desactivarlos(self):
        s = self.abrir()
        ym = mes_mas_cargado(self.eventos)
        self.ir_a(s, ym)
        self.solo(s, 'pruebas', 'pagos')
        self.assertEqual(self.activas(s), ['pagos', 'pruebas'])
        self.assertEqual(sorted(self.ids(s)), self.esperados({'pruebas', 'pagos'}, ym))
        self.assertEqual(len(self.ids(s)), len(set(self.ids(s))))
        s.page.click('[data-aic="pagos"]')  # se desactiva
        self.assertEqual(self.activas(s), ['pruebas'])
        self.assertEqual(sorted(self.ids(s)), self.esperados({'pruebas'}, ym))
        s.page.click('[data-aic="academico"]')  # se activa otro
        self.assertEqual(sorted(self.ids(s)), self.esperados({'pruebas', 'academico'}, ym))
        self.assertEqual(s.errores, [])

    def test_activar_y_desactivar_vuelve_al_estado_inicial(self):
        s = self.abrir()
        ym = mes_mas_cargado(self.eventos)
        self.ir_a(s, ym)
        todos = sorted(self.ids(s))
        self.assertEqual(todos, self.esperados(set(CLAVE_DE.values()), ym))
        s.page.click('[data-aic="academico"]')
        self.assertEqual(sorted(self.ids(s)), self.esperados(set(CLAVE_DE.values()) - {'academico'}, ym))
        s.page.click('[data-aic="academico"]')
        self.assertEqual(sorted(self.ids(s)), todos)
        s.page.click('[data-aicall="none"]')
        self.assertEqual(self.ids(s), [])
        s.page.click('[data-aicall="all"]')
        self.assertEqual(sorted(self.ids(s)), todos)
        self.assertEqual(len(self.activas(s)), 6)

    def test_sin_ninguna_categoria_hay_un_estado_vacio_claro(self):
        s = self.abrir()
        self.ir_a(s, mes_mas_cargado(self.eventos))
        s.page.click('[data-aicall="none"]')
        self.assertEqual(self.activas(s), [])
        self.assertEqual(s.page.locator('[data-ie]').count(), 0, 'ni en el listado ni en la cuadrícula')
        self.assertIn('Ocultaste todas las categorías de la UNPHU', self.vacio(s))

    def test_un_apartado_sin_eventos_se_muestra_en_cero_y_da_un_estado_vacio(self):
        doc = copy.deepcopy(self.payload)
        doc['events'] = [e for e in doc['events'] if e['category'] != 'Pagos']
        s = self.abrir(payload=doc)
        chips = self.chips(s)
        self.assertEqual(list(chips), [k for k, _, _ in APARTADOS], 'los seis siguen disponibles')
        self.assertEqual((chips['pagos']['n'], chips['pagos']['zero']), (0, True))
        self.ir_a(s, mes_mas_cargado(doc['events']))
        self.solo(s, 'pagos')
        self.assertEqual(self.ids(s), [])
        self.assertIn('No hay fechas este mes con las categorías de la UNPHU elegidas', self.vacio(s))
        self.assertEqual(s.errores, [])

    def test_los_apartados_desconocidos_van_solo_a_otras(self):
        doc = copy.deepcopy(self.payload)
        base = doc['events'][0]
        extra = [dict(base, id='x-becas', title='Beca de excelencia', category='Becas', section='Pagos', start='2026-12-10', end=''),
                 dict(base, id='x-sincat', title='Fecha sin categoría', start='2026-12-11', end=''),
                 dict(base, id='x-solosec', title='Solo con sección', start='2026-12-12', end='', section='Pruebas')]
        for e in extra[1:]:
            e.pop('category', None)
        extra[1].pop('section', None)
        doc['events'] += extra
        s = self.abrir(payload=doc)
        chips = self.chips(s)
        self.assertEqual(list(chips), [k for k, _, _ in APARTADOS] + ['otras'])
        self.assertEqual(chips['otras']['n'], 2)  # Becas + sin categoría; el que solo trae sección es de Pruebas
        self.ir_a(s, '2026-12')
        self.solo(s, 'otras')
        self.assertEqual(sorted(self.lista(s)), sorted([['x-becas', 'Becas'], ['x-sincat', 'Sin categoría']]))
        self.solo(s, 'pruebas')  # Ninguna + Pruebas
        self.assertIn(['x-solosec', 'Pruebas'], self.lista(s))
        self.assertNotIn('x-becas', self.ids(s))
        self.assertNotIn('x-sincat', self.ids(s))
        # los eventos conocidos nunca aparecen bajo «Otras»
        self.solo(s, 'otras')
        self.assertTrue(set(self.ids(s)) <= {'x-becas', 'x-sincat'})
        self.assertEqual(s.errores, [])

    def test_los_filtros_se_conservan_al_recargar_y_no_tocan_los_datos(self):
        s = self.abrir()
        self.solo(s, 'pruebas')
        s.page.reload(wait_until='load')
        s.page.wait_for_selector('#v-calendario [data-mode="acad"]')
        s.page.locator('#v-calendario [data-mode="acad"]').click()
        s.page.wait_for_selector('[data-aic]')
        self.assertEqual(self.activas(s), ['pruebas'])

    # ---- los filtros solo cambian lo que se ve ----
    def test_los_filtros_no_modifican_datos_personales_ni_institucionales(self):
        s = self.abrir()
        antes = s.estado()
        cache = s.ls(INST_KEY)
        respaldos = s.respaldos()
        ym = mes_mas_cargado(self.eventos)
        self.ir_a(s, ym)
        for k, _, _ in APARTADOS:
            self.solo(s, k)
        s.page.click('[data-aicall="none"]')
        s.page.click('[data-aicall="all"]')
        s.page.click('[data-asrc="unphu"]')
        s.page.click('[data-asrc="all"]')
        despues = s.estado()
        for campo in PROPIO:
            self.assertEqual(despues[campo], antes[campo], campo)
        self.assertEqual(s.ls(INST_KEY), cache, 'la copia institucional no cambia')
        self.assertEqual(s.respaldos(), respaldos)
        self.assertEqual(s.errores, [])

    def test_los_eventos_personales_siguen_visibles_con_cualquier_filtro(self):
        s = self.abrir()
        self.ir_a(s, '2027-02')
        self.assertIn('ac2', self.personales(s))
        s.page.click('[data-aicall="none"]')
        self.assertIn('ac2', self.personales(s), 'ocultar categorías de la UNPHU no oculta fechas personales')
        self.assertEqual(self.ids(s), [])

    def test_los_eventos_institucionales_son_de_solo_lectura(self):
        s = self.abrir()
        ym = mes_mas_cargado(self.eventos)
        self.ir_a(s, ym)
        antes, cache = s.estado(), s.ls(INST_KEY)
        s.page.locator('.alist li[data-ie]').first.click()
        s.page.wait_for_selector('#dMsg[open]')
        txt = s.page.inner_text('#dMsg')
        self.assertIn('solo de lectura', txt)
        self.assertEqual(s.page.locator('#dMsg input, #dMsg textarea, #dMsg select').count(), 0)
        botones = [b.strip() for b in s.page.locator('#dMsg button').all_inner_texts()]
        self.assertIn('Cerrar', botones)
        self.assertEqual([b for b in botones if len(b) > 1 and b != 'Cerrar'], [], 'solo se puede cerrar: nada de editar ni eliminar')
        self.assertEqual(s.page.locator('#dAe[open]').count(), 0, 'no se abre el editor de fechas personales')
        s.page.locator('#dMsg button', has_text='Cerrar').first.click()
        # ni los botones de la cuadrícula ni las filas del listado son editables
        self.assertEqual(s.page.locator('[data-ie][data-ae]').count(), 0)
        s.page.locator('.month [data-ie]').first.click()
        s.page.wait_for_selector('#dMsg[open]')
        self.assertEqual(s.page.locator('#dAe[open]').count(), 0)
        s.page.locator('#dMsg button', has_text='Cerrar').first.click()
        self.assertEqual(s.estado()['acad'], antes['acad'])
        self.assertEqual(s.ls(INST_KEY), cache)
        self.assertEqual(s.errores, [])

    def test_la_exportacion_personal_no_incluye_eventos_institucionales(self):
        s = self.abrir()
        s.page.click('[data-aic="pagos"]')  # una preferencia de vista no cambia lo exportado de más
        exp = s.exportar()
        texto = json.dumps(exp, ensure_ascii=False)
        for e in self.eventos:
            self.assertNotIn(e['id'], texto)
        self.assertNotIn('unphu-calendar', texto)
        self.assertNotIn('catKey', texto)
        self.assertEqual(exp['data']['acad'], SEED['acad'], 'solo las fechas personales')
        self.assertEqual(s.estado()['acad'], SEED['acad'])

    def test_un_respaldo_personal_no_incorpora_eventos_institucionales(self):
        s = self.abrir()
        s.importar_texto('Pago de cuota: 5 de febrero')
        s.guardar_importacion()
        ids = {e['id'] for e in self.eventos}
        self.assertTrue(s.respaldos(), 'importar crea un respaldo previo')
        for r in s.respaldos():
            texto = json.dumps(r, ensure_ascii=False)
            for i in ids:
                self.assertNotIn(i, texto, 'sin eventos institucionales en los respaldos')
            self.assertNotIn('unphu-calendar', texto)
        for a in s.estado()['acad']:
            self.assertNotIn(a['id'], ids)

    # ---- presentación ----
    def test_la_etiqueta_y_los_detalles_muestran_el_apartado_oficial(self):
        s = self.abrir()
        ym = mes_mas_cargado([e for e in self.eventos if e['category'] == 'Académico'])
        self.ir_a(s, ym)
        self.solo(s, 'academico')
        fila = s.page.locator('.alist li[data-ie]').first
        self.assertEqual(fila.locator('.tg').inner_text().strip(), 'Académico')
        fila.click()
        s.page.wait_for_selector('#dMsg[open]')
        txt = s.page.inner_text('#dMsg')
        self.assertIn('Categoría: Académico', txt)
        self.assertNotIn('Grupo: Otras', txt)
        s.page.locator('#dMsg button', has_text='Cerrar').first.click()
        # el título del evento llega tal cual del calendario
        titulos = {e['title'] for e in self.eventos}
        for t in s.page.eval_on_selector_all('.alist li[data-ie] b', 'els => els.map(e => e.innerText)'):
            self.assertIn(t, titulos)

    def test_fechas_y_rangos_se_presentan_con_ano(self):
        s = self.abrir()
        rangos = [e for e in self.eventos if e.get('end') and e['end'] != e['start']]
        self.assertTrue(rangos)
        e = rangos[0]
        self.ir_a(s, e['start'][:7])
        fila = s.page.locator('.alist li[data-ie="%s"]' % e['id'])
        self.assertEqual(fila.count(), 1)
        self.assertRegex(fila.locator('.muted').first.inner_text(), r'^\d{1,2} \w{3} \d{4} – \d{1,2} \w{3} \d{4}$')

    def test_en_movil_los_controles_caben_y_funcionan(self):
        s = self.abrir(viewport={'width': 375, 'height': 812})
        p = s.page
        ym = mes_mas_cargado(self.eventos)
        self.ir_a(s, ym)
        self.assertEqual(len(self.chips(s)), 6)
        grupo = p.locator('[aria-label="Categorías de la UNPHU"]')
        caja = grupo.bounding_box()
        self.assertLessEqual(caja['x'] + caja['width'], 376, 'el grupo de categorías no se sale de la pantalla')
        for c in p.locator('[data-aic], [data-aicall]').all():
            b = c.bounding_box()
            self.assertGreaterEqual(b['height'], 32, 'objetivo táctil mínimo')
            self.assertLessEqual(b['x'] + b['width'], 376)
        self.assertLessEqual(p.eval_on_selector('#v-calendario', 'e => e.scrollWidth - e.clientWidth'), 1, 'sin desplazamiento horizontal')
        self.solo(s, 'pruebas')
        self.assertEqual(sorted(self.ids(s)), self.esperados({'pruebas'}, ym))
        self.assertEqual(s.errores, [])


if __name__ == '__main__':
    unittest.main()
