"""El importador de calendario dentro de la app REAL (index.html abierto desde disco), manejado solo por su interfaz.

Cada prueba usa un perfil de navegador nuevo y aislado (nunca el del usuario) con datos de ejemplo sembrados en su
localStorage. Se omiten si Playwright o un navegador (Edge/Chrome) no están disponibles.
Qué comprueban: que importar un rango guarda date/endDate correctos, que los rangos imposibles no crean eventos, que la
exportación conserva los rangos y que ni la importación de un respaldo inválido ni nada de esto toca los datos
personales existentes ni el calendario institucional (otra clave de almacenamiento)."""
import copy
import json
import os
import pathlib
import unittest

from tests.importer.harness import INDEX, ROOT  # noqa: F401  (prepara sys.path de tests)

try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001
    sync_playwright = None

URI = pathlib.Path(INDEX).resolve().as_uri()
KEY = 'planificador-universitario:v2'
BKEY = 'planificador-universitario:respaldos'
INST_KEY = 'planificador-universitario:inst-v1'
INST_URL = 'https://calendario.invalid/latest.json'

SEED = {
    'v': 2, 'settings': {'ob': 1, 'tutVisto': 1, 'name': 'Ana'},
    'periods': [{'id': 'p1', 'name': 'Mi periodo', 'type': 'cuatrimestre', 'start': '2027-01-11', 'end': '2027-04-30', 'color': '#1d5fd6'}],
    'subjects': [], 'currentPeriodId': 'p1', 'updatedAt': 5,
    'activities': [{'id': 'a1', 'name': 'Entrega personal', 'date': '2027-02-01', 'endDate': '2027-02-03', 'cat': 'personal'}],
    'acad': [{'id': 'ac1', 'title': 'Receso personal', 'type': 'feriado', 'date': '2027-03-29', 'endDate': '2027-04-04', 'note': 'x'},
             {'id': 'ac2', 'title': 'Examen personal', 'type': 'evaluacion', 'date': '2027-02-10', 'endDate': '', 'note': ''}],
}
OTRO = {'v': 2, 'settings': {'ob': 1, 'tutVisto': 1}, 'periods': [{'id': 'q9', 'name': 'Otro', 'type': 'trimestre', 'start': '2027-05-01', 'end': '2027-07-30', 'color': '#a12855'}],
        'subjects': [], 'activities': [], 'acad': [], 'currentPeriodId': 'q9', 'updatedAt': 1}

# Orden original de las entradas. Una fecha válida con año escrito («Receso uno … de 2027») fija el año de las líneas SIGUIENTES:
# las tres de abajo, que no traen año, se guardan en 2027 (el año de referencia elegido en el importador es 2026).
LINEAS = ['Receso uno: del 29 de marzo al 4 de abril de 2027',
          'Receso dos: del 29 de diciembre al 4 de enero',
          'Receso tres: del 2 al 4 de marzo',
          'Pago de cuota: 5 de febrero']
ESPERADO = {'Receso uno': ('2027-03-29', '2027-04-04'), 'Receso dos': ('2027-12-29', '2028-01-04'),
            'Receso tres': ('2027-03-02', '2027-03-04'), 'Pago de cuota': ('2027-02-05', '')}
# Con una línea ANTERIOR al rango con año explícito: esa se queda en el año de referencia (2026) y las posteriores pasan a 2027.
LINEAS_CON_ANTERIOR = ['Inscripción previa: 5 de enero'] + LINEAS
ESPERADO_CON_ANTERIOR = dict(ESPERADO, **{'Inscripción previa': ('2026-01-05', '')})


def _lanzar(pw):
    for canal in ('msedge', 'chrome', None):
        try:
            return pw.chromium.launch(channel=canal, headless=True) if canal else pw.chromium.launch(headless=True)
        except Exception:  # noqa: BLE001
            continue
    return None


class Sesion:
    """Una pestaña con la app real, en un contexto aislado."""

    def __init__(self, browser, seed=SEED, inst_payload=None, viewport=None, inst_url=None, rutas=(), espera_ms=1500):
        movil = {'viewport': viewport, 'is_mobile': True, 'has_touch': True} if viewport else {}
        self.ctx = browser.new_context(locale='es-DO', service_workers='block', accept_downloads=True, **movil)
        self.errores = []
        if seed is not None:
            self.ctx.add_init_script("if(!localStorage.getItem(%s))localStorage.setItem(%s,%s)" % tuple(json.dumps(x) for x in (KEY, KEY, json.dumps(seed))))
        if inst_url is not None:  # dirección explícita (p. ej. la de un servidor local de pruebas); '' = no conectado
            self.ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:%s};" % json.dumps(inst_url))
        elif inst_payload is None:  # la app trae una dirección por defecto: estas pruebas no usan la red ni el calendario institucional
            self.ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:''};")
        if inst_payload is not None:
            cfg = "window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:%s};" % json.dumps(inst_url if inst_url is not None else INST_URL)
            cache = json.dumps({'v': 1, 'url': INST_URL, 'fetchedAt': '2026-12-16T23:00:00Z', 'payload': inst_payload})
            self.ctx.add_init_script(cfg + "if(!localStorage.getItem(%s))localStorage.setItem(%s,%s)" % tuple(json.dumps(x) for x in (INST_KEY, INST_KEY, cache)))
            self.ctx.route('https://calendario.invalid/**', lambda r: r.abort())  # sin red: la actualización falla y se conserva la copia
        for patron, manejador in rutas:  # servidores simulados (p. ej. la publicación estable) antes de abrir la app
            self.ctx.route(patron, manejador)
        self.page = self.ctx.new_page()
        self.page.on('pageerror', lambda e: self.errores.append(str(e)))
        self.page.goto(URI + '#calendario', wait_until='load')
        self.page.wait_for_selector('#v-calendario [data-mode="acad"]')
        self.page.wait_for_timeout(espera_ms)  # deja correr el primer intento de actualización institucional (700 ms)

    def cerrar(self):
        self.ctx.close()

    def ls(self, clave):
        return self.page.evaluate('k => localStorage.getItem(k)', clave)

    def estado(self):
        return json.loads(self.ls(KEY))

    def respaldos(self):
        r = self.ls(BKEY)
        return json.loads(r) if r else []

    def importar_texto(self, texto, anio='2026'):
        p = self.page
        p.locator('#v-calendario [data-mode="acad"]').click()
        p.locator('[data-aimp]').first.click()
        p.fill('#aiText', texto)
        p.select_option('#aiYear', anio)
        p.click('#aiGo')
        p.wait_for_timeout(250)

    def guardar_importacion(self):
        self.page.click('#aiSave')
        self.page.wait_for_timeout(300)

    def exportar(self):
        self.page.evaluate("location.hash='#configuracion'")
        self.page.wait_for_selector('[data-a="exp"]')
        with self.page.expect_download() as d:
            self.page.click('[data-a="exp"]')
        with open(d.value.path(), encoding='utf-8') as f:
            return json.load(f)

    def importar_archivo(self, nombre, contenido):
        self.page.evaluate("location.hash='#configuracion'")
        self.page.set_input_files('#impFile', files=[{'name': nombre, 'mimeType': 'application/json', 'buffer': contenido}])
        self.page.wait_for_selector('#dMsg[open]')
        return self.page.inner_text('#dMsg')


def sin_marcas(estado):
    """El estado sin las marcas de tiempo que la app actualiza sola."""
    e = copy.deepcopy(estado)
    e.pop('updatedAt', None)
    return e


@unittest.skipUnless(sync_playwright and os.path.exists(INDEX), 'Playwright no está disponible')
class ImportadorEnLaApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._pw = sync_playwright().start()
        cls.browser = _lanzar(cls._pw)
        if cls.browser is None:
            cls._pw.stop()
            raise unittest.SkipTest('no hay un navegador Chromium/Edge/Chrome para las pruebas de la app')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()

    def abrir(self, **kw):
        s = Sesion(self.browser, **kw)
        self.addCleanup(s.cerrar)
        return s

    # ---- rangos ----
    def test_importar_guarda_rangos_con_date_y_endDate_correctos(self):
        s = self.abrir()
        antes = s.estado()
        s.importar_texto('\n'.join(LINEAS))
        s.guardar_importacion()
        despues = s.estado()
        nuevos = [a for a in despues['acad'] if a['id'] not in {x['id'] for x in antes['acad']}]
        self.assertEqual({a['title']: (a['date'], a['endDate']) for a in nuevos}, ESPERADO)
        for a in nuevos:
            self.assertEqual(set(a), {'id', 'title', 'type', 'date', 'endDate', 'note'}, 'los campos del evento personal no cambian')
        self.assertEqual({a['title']: a['type'] for a in nuevos}['Receso uno'], 'feriado')
        self.assertEqual(s.errores, [])

    def test_eventos_anteriores_y_posteriores_a_un_rango_con_anio_explicito_se_guardan_con_su_anio(self):
        """El anterior queda en el año de referencia (2026); el rango con año escrito y los posteriores, en 2027/2028."""
        s = self.abrir()
        antes = s.estado()
        s.importar_texto('\n'.join(LINEAS_CON_ANTERIOR))
        s.guardar_importacion()
        nuevos = [a for a in s.estado()['acad'] if a['id'] not in {x['id'] for x in antes['acad']}]
        self.assertEqual({a['title']: (a['date'], a['endDate']) for a in nuevos}, ESPERADO_CON_ANTERIOR)
        self.assertEqual(s.estado()['acad'][:len(antes['acad'])], antes['acad'], 'las fechas personales previas no cambian')

    def test_la_exportacion_conserva_las_fechas_anteriores_y_posteriores_al_rango_con_anio(self):
        s = self.abrir()
        s.importar_texto('\n'.join(LINEAS_CON_ANTERIOR))
        s.guardar_importacion()
        exp = s.exportar()
        acad = {a['title']: (a['date'], a['endDate']) for a in exp['data']['acad']}
        for titulo, rango in ESPERADO_CON_ANTERIOR.items():
            self.assertEqual(acad[titulo], rango, titulo)
        self.assertEqual(acad['Receso personal'], ('2027-03-29', '2027-04-04'))
        self.assertEqual(exp['data']['acad'], s.estado()['acad'])

    def test_los_datos_personales_existentes_no_cambian(self):
        s = self.abrir()
        antes = s.estado()
        respaldos_antes = {b['id'] for b in s.respaldos()}
        s.importar_texto('\n'.join(LINEAS))
        s.guardar_importacion()
        despues = s.estado()
        self.assertEqual(despues['acad'][:len(antes['acad'])], antes['acad'])  # lo guardado antes sigue idéntico y en su sitio
        for k in ('periods', 'activities', 'subjects', 'settings', 'currentPeriodId', 'pensum', 'trash', 'study', 'comp'):
            self.assertEqual(despues[k], antes[k], k)
        self.assertTrue(respaldos_antes <= {b['id'] for b in s.respaldos()}, 'los respaldos existentes se conservan')
        nuevo = next(b for b in s.respaldos() if b['id'] not in respaldos_antes)
        self.assertEqual(nuevo['label'], 'Antes de importar calendario académico')
        self.assertEqual(json.loads(nuevo['data'])['data']['acad'], antes['acad'])  # el respaldo previo permite volver atrás

    def test_un_rango_imposible_no_crea_eventos_y_avisa(self):
        s = self.abrir()
        antes_raw, resp_antes = s.ls(KEY), s.ls(BKEY)
        s.importar_texto('Receso falso: del 29 de febrero al 1 de marzo de 2027\nOtro: del 31 de abril al 2 de mayo de 2027\nAl revés: del 5 de marzo al 2 de marzo de 2026')
        nota = s.page.inner_text('#aiNote')
        self.assertIn('No se importó ninguna fecha', nota)
        self.assertIn('imposibles', nota)
        self.assertIn('la fecha inicial no existe', nota)
        self.assertEqual(s.page.locator('#aiSave').count(), 0)  # no se llegó a la pantalla de revisión
        self.assertEqual(s.ls(KEY), antes_raw)
        self.assertEqual(s.ls(BKEY), resp_antes)

    def test_un_rango_imposible_junto_a_uno_valido_solo_importa_el_valido(self):
        s = self.abrir()
        s.importar_texto('Receso bueno: del 29 de diciembre al 4 de enero\nReceso falso: del 29 de febrero al 1 de marzo de 2027')
        cuerpo = s.page.inner_text('#aiBody')
        self.assertIn('Se detectaron 1 fecha', cuerpo)
        self.assertIn('Se omitió una línea con fechas imposibles', cuerpo)
        s.guardar_importacion()
        nuevos = [a for a in s.estado()['acad'] if a['id'] not in ('ac1', 'ac2')]
        self.assertEqual([(a['title'], a['date'], a['endDate']) for a in nuevos], [('Receso bueno', '2026-12-29', '2027-01-04')])

    def test_el_aviso_de_lineas_omitidas_no_se_arrastra_a_otra_deteccion(self):
        s = self.abrir()
        s.importar_texto('Receso falso: del 29 de febrero al 1 de marzo de 2027\nReceso bueno: del 2 al 4 de marzo')
        self.assertIn('Se omitió una línea', s.page.inner_text('#aiBody'))
        s.page.click('#aiBack')
        s.page.fill('#aiText', 'Receso bueno: del 2 al 4 de marzo')
        s.page.click('#aiGo')
        s.page.wait_for_timeout(250)
        self.assertNotIn('omitió', s.page.inner_text('#aiBody'))
        self.assertNotIn('omitieron', s.page.inner_text('#aiBody'))

    def test_un_rango_sin_titulo_se_informa_y_no_cambia_ningun_dato(self):
        s = self.abrir()
        antes = {k: s.ls(k) for k in (KEY, BKEY)}
        s.importar_texto('Del 2 al 4 de marzo')
        nota = s.page.inner_text('#aiNote')
        self.assertIn('No se importó ninguna fecha', nota)
        self.assertIn('rango detectado sin título', nota)
        self.assertEqual(s.page.locator('#aiSave').count(), 0)
        self.assertEqual({k: s.ls(k) for k in (KEY, BKEY)}, antes)

    def test_un_titulo_con_numero_se_importa_como_rango_con_aviso_de_revision(self):
        s = self.abrir()
        s.importar_texto('Examen 2 - 15 de marzo')
        cuerpo = s.page.inner_text('#aiBody')
        self.assertIn('Revisa «2 - 15 de marzo»', cuerpo)
        self.assertIn('dos puntos', cuerpo)
        s.guardar_importacion()
        nuevo = [a for a in s.estado()['acad'] if a['id'] not in ('ac1', 'ac2')]
        self.assertEqual([(a['title'], a['date'], a['endDate']) for a in nuevo], [('Examen', '2026-03-02', '2026-03-15')])
        self.assertEqual(set(nuevo[0]), {'id', 'title', 'type', 'date', 'endDate', 'note'})

    def test_el_anio_escrito_en_una_fecha_rige_las_lineas_siguientes_en_la_app(self):
        s = self.abrir()
        s.importar_texto('Pago: 15 de marzo de 2027\nExamen: 10 de abril\nCalendario 2037 - 15 de mayo')
        s.guardar_importacion()
        nuevo = {a['title']: (a['date'], a['endDate']) for a in s.estado()['acad'] if a['id'] not in ('ac1', 'ac2')}
        self.assertEqual(nuevo, {'Pago': ('2027-03-15', ''), 'Examen': ('2027-04-10', ''), 'Calendario 2037': ('2037-05-15', '')})

    def test_eventos_de_una_sola_fecha_siguen_funcionando(self):
        s = self.abrir()
        s.importar_texto('Pago de cuota: 5 de febrero\nInicio de clases: 12 de enero de 2027\nExamen final: 28/04/2027')
        s.guardar_importacion()
        nuevos = {a['title']: (a['date'], a['endDate']) for a in s.estado()['acad'] if a['id'] not in ('ac1', 'ac2')}
        self.assertEqual(nuevos, {'Pago de cuota': ('2026-02-05', ''), 'Inicio de clases': ('2027-01-12', ''), 'Examen final': ('2027-04-28', '')})

    # ---- exportación ----
    def test_la_exportacion_conserva_los_rangos(self):
        s = self.abrir()
        s.importar_texto('\n'.join(LINEAS))
        s.guardar_importacion()
        exp = s.exportar()
        self.assertEqual(exp['app'], 'planificador-universitario')
        acad = {a['title']: (a['date'], a['endDate']) for a in exp['data']['acad']}
        self.assertEqual(acad['Receso personal'], ('2027-03-29', '2027-04-04'))  # el que ya existía
        for titulo, rango in ESPERADO.items():
            self.assertEqual(acad[titulo], rango, titulo)
        self.assertEqual(exp['data']['acad'], s.estado()['acad'])

    def test_exportar_e_importar_en_otro_navegador_conserva_los_rangos(self):
        a = self.abrir()
        a.importar_texto('\n'.join(LINEAS))
        a.guardar_importacion()
        exp = a.exportar()
        b = self.abrir(seed=OTRO)
        txt = b.importar_archivo('respaldo.json', json.dumps(exp).encode('utf-8'))
        self.assertIn('Archivo válido', txt)
        b.page.get_by_role('button', name='Reemplazar todo').click()
        b.page.wait_for_timeout(300)
        self.assertEqual(b.estado()['acad'], exp['data']['acad'])
        self.assertEqual(b.errores, [])

    # ---- respaldos inválidos ----
    def test_un_respaldo_invalido_no_modifica_ningun_dato(self):
        s = self.abrir()
        antes = {k: s.ls(k) for k in (KEY, BKEY)}
        invalidos = {
            'no-es-json.json': b'esto no es json {',
            'rango-al-reves.json': json.dumps({'app': 'planificador-universitario', 'version': 2, 'data': dict(SEED, acad=[
                {'id': 'x1', 'title': 'Receso', 'type': 'feriado', 'date': '2027-04-04', 'endDate': '2027-03-29', 'note': ''}])}).encode(),
            'fecha-imposible.json': json.dumps({'app': 'planificador-universitario', 'version': 2, 'data': dict(SEED, acad=[
                {'id': 'x2', 'title': 'Receso', 'type': 'feriado', 'date': '2027-02-29', 'endDate': '', 'note': ''}])}).encode(),
            'actividad-imposible.json': json.dumps({'app': 'planificador-universitario', 'version': 2, 'data': dict(SEED, activities=[
                {'id': 'a9', 'name': 'Mala', 'date': '2027-04-31', 'endDate': '', 'cat': 'personal'}])}).encode(),
            'otra-app.json': json.dumps({'app': 'otra-cosa', 'data': {}}).encode(),
        }
        for nombre, contenido in invalidos.items():
            txt = s.importar_archivo(nombre, contenido)
            self.assertRegex(txt, r'No se (puede importar|modificó)|no es un JSON válido', nombre)
            self.assertIn('No se modificó ningún dato', txt, nombre)
            s.page.get_by_role('button', name='Entendido').click()
            self.assertEqual({k: s.ls(k) for k in (KEY, BKEY)}, antes, nombre)
        self.assertEqual(s.errores, [])

    # ---- calendario institucional ----
    def test_el_calendario_institucional_no_se_toca(self):
        from tests.calendar.helpers import NOW_REAL, load_real
        from tools.calendar.build import build
        payload = build(load_real(), now=NOW_REAL)['contract']
        s = self.abrir(inst_payload=payload)
        cache_antes = s.ls(INST_KEY)
        self.assertIsNotNone(cache_antes)

        def institucional():
            """Lo que la app muestra del calendario institucional en el mes de hoy: aviso de estado y filas oficiales."""
            p = s.page
            p.evaluate("location.hash = '#calendario'")
            p.wait_for_selector('#v-calendario [data-mode="acad"]')
            p.locator('#v-calendario [data-mode="acad"]').click()
            p.locator('#v-calendario').get_by_role('button', name='Hoy', exact=True).click()
            p.wait_for_timeout(250)
            ids = sorted(p.eval_on_selector_all('[data-ie]', 'els => els.map(e => e.dataset.ie)'))
            return p.inner_text('.instnote'), ids

        antes = institucional()
        self.assertIn('Mostrando la última copia guardada del calendario UNPHU', antes[0], 'la app cargó la copia institucional sembrada')
        self.assertGreater(len(antes[1]), 0, 'hay filas institucionales visibles para comparar')
        s.importar_texto('\n'.join(LINEAS))
        s.guardar_importacion()
        s.exportar()
        s.importar_archivo('malo.json', b'no json')
        s.page.get_by_role('button', name='Entendido').click()
        self.assertEqual(institucional(), antes, 'lo que la app muestra del calendario institucional no cambia')
        self.assertEqual(s.ls(INST_KEY), cache_antes, 'la copia institucional vive en otra clave y no cambia')
        ids = {e['id'] for e in payload['events']}
        titulos = {e['title'] for e in payload['events']}
        for a in s.estado()['acad']:
            self.assertNotIn(a['id'], ids)
            self.assertNotIn(a['title'], titulos)
        self.assertNotIn('unphu-calendar', json.dumps(s.estado()))  # nada del contrato institucional entró en los datos personales
        self.assertEqual(s.errores, [])


if __name__ == '__main__':
    unittest.main()
