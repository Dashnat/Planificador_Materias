"""La app REAL leyendo el calendario institucional desde una dirección estable (index.html desde disco, Playwright, sin red real).

Un servidor simulado (route.fulfill) sirve `latest.json` desde una publicación construida con el mismo código que usa el flujo diario
(tools/calendar/publication.py), con las mismas cabeceras que GitHub (texto plano, CORS abierto). Se comprueba: carga, copia guardada,
funcionamiento sin conexión, peticiones justas, rechazo de respuestas dañadas o incompatibles sin perder la última versión válida,
y la separación entre lo personal y lo institucional (datos, exportación y respaldos). Se omiten si no hay Playwright o navegador."""
import json
import os
import re
import tempfile
import unittest

from tests.calendar.helpers import NOW_REAL, load_real
from tests.calendar.test_publication import DIA, ENV, con_cambio, mover_inicio, quitar_uno, rmtree
from tests.importer.harness import INDEX
from tests.importer.test_app_real import BKEY, INST_KEY, KEY, OTRO, SEED, Sesion, _lanzar, sin_marcas, sync_playwright
from tools.calendar import publication as pub
from tools.calendar.build import build

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
STABLE = 'https://publicacion.invalid/calendario-publicado/latest.json'
CORS = {'access-control-allow-origin': '*', 'cache-control': 'max-age=300', 'x-content-type-options': 'nosniff'}


class Servidor:
    """Sirve latest.json de una publicación real, como lo haría raw.githubusercontent.com, y deja fallar de formas controladas."""

    def __init__(self, root):
        self.root, self.cola, self.modo, self.peticiones = root, [], ('ok',), []

    def latest(self):
        with open(os.path.join(self.root, 'latest.json'), 'rb') as f:
            return f.read()

    def __call__(self, route):
        req = route.request
        self.peticiones.append({'url': req.url, 'accept': req.headers.get('accept'), 'cookie': req.headers.get('cookie'), 'auth': req.headers.get('authorization')})
        modo = self.cola.pop(0) if self.cola else self.modo
        if modo[0] == 'abort':
            return route.abort()
        if modo[0] == 'status':
            return route.fulfill(status=modo[1], body='error', headers=CORS, content_type='text/plain')
        cuerpo = modo[1] if modo[0] == 'body' else self.latest()
        return route.fulfill(status=200, body=cuerpo, headers=CORS, content_type='text/plain; charset=utf-8')

    @property
    def n(self):
        return len(self.peticiones)


def json_bytes(d):
    return json.dumps(d, ensure_ascii=False).encode('utf-8')


@unittest.skipUnless(sync_playwright and os.path.exists(INDEX), 'Playwright no está disponible')
class AppConPublicacionEstable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._pw = sync_playwright().start()
        cls.browser = _lanzar(cls._pw)
        if cls.browser is None:
            cls._pw.stop()
            raise unittest.SkipTest('no hay un navegador Chromium/Edge/Chrome para las pruebas de la app')
        cls.base = build(load_real(), now=NOW_REAL)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='cal-app-')
        self.addCleanup(rmtree, self.root)
        self.srv = Servidor(self.root)
        self.g1 = pub.publish_generation(self.root, self.base, env=ENV)['generation']

    # ---- ayudas ----
    def publicar(self, dias, cambio=mover_inicio):
        r = pub.publish_generation(self.root, con_cambio(self.base, NOW_REAL + dias * DIA, cambio), env=ENV)
        self.assertEqual(r['action'], 'published')
        return r['generation']

    def calendario(self, gid=None):
        with open(os.path.join(self.root, 'generations', gid or pub.read_pointer(self.root)['generation'], 'calendar.json'), 'rb') as f:
            return f.read()

    def abrir(self, **kw):
        kw.setdefault('inst_url', STABLE)
        kw.setdefault('espera_ms', 400)
        s = Sesion(self.browser, rutas=[(STABLE, self.srv)], **kw)
        self.addCleanup(s.cerrar)
        return s

    def esperar_intento(self, s):
        s.page.wait_for_function('window.__inst && window.__inst.tried === true', timeout=15000)

    def pasan_horas(self, s, horas):
        """Simula que pasó el tiempo desde la última actualización correcta y desde el último intento automático."""
        s.page.evaluate("h => { window.__inst.fetchedAt = new Date(Date.now() - h * 36e5).toISOString(); window.__inst.lastAuto = Date.now() - h * 36e5 }", horas)

    def personal(self, estado):
        return {k: estado[k] for k in ('activities', 'acad', 'periods', 'subjects')}

    def personal_sin_institucional(self):
        """Los datos personales tal como los deja la app con los mismos datos de ejemplo pero SIN calendario institucional conectado."""
        base = Sesion(self.browser, seed=SEED, inst_url='', espera_ms=100)
        self.addCleanup(base.cerrar)
        return self.personal(base.estado())

    def informe(self, s):
        return s.page.evaluate('window.__inst.report()')

    def refrescar(self, s, manual=True):
        return s.page.evaluate('m => window.__inst.refresh(m)', manual)

    def cache(self, s):
        c = s.ls(INST_KEY)
        return json.loads(c) if c else None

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

    def abierta(self):
        """Sesión ya cargada desde la publicación estable."""
        s = self.abrir()
        self.esperar_intento(s)
        s.page.evaluate('window.__inst.retryMs = 30')  # las pruebas no esperan 2 s entre reintentos
        self.assertEqual(self.informe(s)['estado'], 'ok')
        return s

    # ---- carga ----
    def test_carga_el_calendario_desde_la_direccion_estable(self):
        s = self.abierta()
        c = self.base['contract']
        r = self.informe(s)
        self.assertEqual((r['version'], r['eventos'], r['url']), (c['version'], len(c['events']), STABLE))
        self.assertEqual(s.errores, [])
        self.assertEqual(self.srv.n, 1)
        q = self.srv.peticiones[0]
        self.assertEqual(q['url'], STABLE)
        self.assertEqual(q['accept'], 'application/json')
        self.assertIsNone(q['cookie'], 'sin credenciales')
        self.assertIsNone(q['auth'])

    def test_la_copia_guardada_es_la_generacion_publicada_sin_cambiar_la_clave(self):
        s = self.abierta()
        c = self.cache(s)
        self.assertEqual(set(c), {'v', 'url', 'fetchedAt', 'payload'})
        self.assertEqual((c['v'], c['url']), (1, STABLE))
        self.assertEqual(c['payload'], json.loads(self.calendario()))
        self.assertEqual(c['payload']['schema'], 'unphu-calendar/1')
        self.assertEqual(INST_KEY, 'planificador-universitario:inst-v1')

    def test_la_direccion_por_defecto_es_la_publicacion_del_repositorio(self):
        s = Sesion(self.browser, seed=SEED, inst_payload=None, rutas=[('https://raw.githubusercontent.com/**', self.srv)], espera_ms=100)
        self.addCleanup(s.cerrar)
        # Sesion fuerza una configuración vacía; aquí se quita para ver la dirección que trae la app.
        url = s.page.evaluate("(() => { const c = window.PLANIFICADOR_CONFIG; delete window.PLANIFICADOR_CONFIG; const u = window.__inst.url(); window.PLANIFICADOR_CONFIG = c; return u })()")
        self.assertEqual(url, 'https://raw.githubusercontent.com/Dashnat/Planificador_Universitario/calendario-publicado/latest.json')

    def test_solo_se_aceptan_direcciones_seguras(self):
        for url, ok in (('http://ejemplo.com/latest.json', False), ('ftp://x/latest.json', False), ('//x/latest.json', False), ('javascript:alert(1)', False),
                        ('https://x.example/latest.json', True), ('http://localhost:8000/latest.json', True), ('http://127.0.0.1:8000/latest.json', True),
                        ('http://localhost.evil.com/latest.json', False)):
            with self.subTest(url=url):
                s = self.abrir(inst_url=url, espera_ms=100)
                self.assertEqual(bool(s.page.evaluate('window.__inst.url()')), ok)
                if not ok:
                    self.assertEqual(self.informe(s)['estado'], 'not_configured')
        self.assertEqual(self.srv.n, 0, 'una dirección insegura no genera peticiones al servidor')

    # ---- peticiones justas ----
    def test_no_se_repiten_peticiones_innecesarias(self):
        s = self.abierta()
        self.assertEqual(self.srv.n, 1)
        for _ in range(3):
            self.refrescar(s, manual=False)
        s.page.evaluate("document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('online'))")
        s.page.wait_for_timeout(300)
        self.assertEqual(self.srv.n, 1, 'con una copia reciente no se vuelve a pedir')
        s.page.reload()
        s.page.wait_for_selector('#v-calendario [data-mode="acad"]')
        s.page.wait_for_timeout(1200)
        self.assertEqual(self.srv.n, 1, 'ni al recargar la app')
        self.assertEqual(self.informe(s)['eventos'], len(self.base['contract']['events']), 'se muestra la copia guardada')
        self.refrescar(s)  # la persona lo pide
        self.assertEqual(self.srv.n, 2)

    def test_la_actualizacion_diaria_se_hace_al_pasar_el_tiempo(self):
        s = self.abierta()
        v1 = self.informe(s)['version']
        g2 = self.publicar(1)
        self.pasan_horas(s, 7)
        s.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        s.page.wait_for_function('window.__inst.report().version !== %s' % json.dumps(v1), timeout=10000)
        r = self.informe(s)
        self.assertEqual(r['estado'], 'ok')
        self.assertEqual(r['version'], json.loads(self.calendario(g2))['version'])
        self.assertEqual(self.cache(s)['payload'], json.loads(self.calendario(g2)))
        self.assertEqual(self.srv.n, 2)

    def test_el_limite_entre_intentos_automaticos_se_respeta_aunque_falle(self):
        s = self.abierta()
        self.pasan_horas(s, 7)
        self.srv.modo = ('abort',)
        self.refrescar(s, manual=False)
        self.assertEqual(self.srv.n, 2)
        for _ in range(3):
            self.refrescar(s, manual=False)
        self.assertEqual(self.srv.n, 2, 'tras un intento automático no se insiste durante 10 minutos')
        self.refrescar(s)  # manual: siempre
        self.assertEqual(self.srv.n, 3)

    def test_sin_cambios_no_hay_cambios_visibles(self):
        s = self.abierta()
        antes = self.cache(s)['payload']
        r = self.refrescar(s)
        self.assertEqual(r, 'ok')
        d = self.informe(s)['diff']
        self.assertEqual((d['nuevos'], d['modificados'], d['eliminados']), ([], [], []))
        self.assertEqual(self.cache(s)['payload'], antes)

    def test_un_cambio_real_publicado_se_refleja(self):
        s = self.abierta()
        self.publicar(1, quitar_uno)
        self.assertEqual(self.refrescar(s), 'ok')
        r = self.informe(s)
        self.assertEqual(len(r['diff']['eliminados']), 1)
        self.assertEqual(r['eventos'], len(self.base['contract']['events']) - 1)

    # ---- sin conexión y fallos: se conserva la última copia válida ----
    def test_sin_conexion_se_sigue_viendo_la_ultima_copia(self):
        s = self.abierta()
        antes = s.ls(INST_KEY)
        v = self.informe(s)['version']
        s.ctx.set_offline(True)
        s.page.reload()
        s.page.wait_for_selector('#v-calendario [data-mode="acad"]')
        s.page.wait_for_timeout(1000)
        r = self.informe(s)
        self.assertEqual((r['estado'], r['version'], r['eventos']), ('cached', v, len(self.base['contract']['events'])))
        self.assertEqual(s.ls(INST_KEY), antes)
        self.assertEqual(self.refrescar(s), 'cached')
        self.assertEqual(self.informe(s)['error']['kind'], 'offline')
        self.assertEqual(s.ls(INST_KEY), antes)
        s.page.locator('#v-calendario [data-mode="acad"]').click()
        self.assertIn('Mostrando la última copia guardada', s.page.inner_text('.instnote'))
        s.ctx.set_offline(False)
        self.assertEqual(self.refrescar(s), 'ok', 'al volver la conexión se actualiza')

    def test_ninguna_respuesta_mala_pisa_la_ultima_copia_valida(self):
        base = json.loads(self.calendario())
        g2 = json.loads(self.calendario(self.publicar(1)))  # la que la app ya tiene

        def con(f, fuente=g2):
            d = json.loads(json.dumps(fuente))
            f(d)
            return json_bytes(d)
        casos = [
            ('HTTP 500', ('status', 500), 'http', 2),
            ('HTTP 503', ('status', 503), 'http', 2),
            ('HTTP 404', ('status', 404), 'unpublished', 1),
            ('HTTP 403', ('status', 403), 'http', 1),
            ('sin red', ('abort',), 'network', 1),
            ('respuesta vacía', ('body', b''), 'invalid', 1),
            ('solo espacios', ('body', b'  \n '), 'invalid', 1),
            ('HTML en vez de JSON', ('body', b'<!DOCTYPE html><html><body>Just a moment...</body></html>'), 'invalid', 1),
            ('JSON roto', ('body', b'{"schema": "unphu-calendar/1", "events": ['), 'invalid', 1),
            ('JSON que no es un objeto', ('body', b'[1,2,3]'), 'invalid', 1),
            ('contrato incompatible', ('body', con(lambda d: d.update(schema='unphu-calendar/2'))), 'invalid', 1),
            ('sin eventos', ('body', con(lambda d: d.update(events=[]))), 'invalid', 1),
            ('eventos inválidos', ('body', con(lambda d: d.update(events=[{'id': 'x'}]))), 'invalid', 1),
            ('fecha de generación inválida', ('body', con(lambda d: d.update(generatedAt='ayer'))), 'invalid', 1),
            ('más antigua que la guardada', ('body', json_bytes(base)), 'stale', 1),
            ('misma fecha y otro contenido', ('body', con(lambda d: d['events'][0].update(title='Otro título'))), 'inconsistent', 1),
            ('demasiado grande', ('body', b'{"x":"' + b'a' * 2_100_000 + b'"}'), 'invalid', 1),
        ]
        s = self.abierta()
        self.refrescar(s)  # trae g2
        antes_cache = s.ls(INST_KEY)
        ev = self.informe(s)
        self.assertEqual(ev['version'], g2['version'])
        for nombre, modo, kind, peticiones in casos:
            with self.subTest(caso=nombre):
                self.srv.peticiones.clear()
                self.srv.modo = modo
                self.assertEqual(self.refrescar(s), 'cached')
                r = self.informe(s)
                self.assertEqual(r['error']['kind'], kind, r['error'])
                self.assertEqual((r['version'], r['eventos']), (ev['version'], ev['eventos']), 'sigue mostrando la última versión válida')
                self.assertEqual(s.ls(INST_KEY), antes_cache, 'la copia guardada no cambió ni un byte')
                self.assertEqual(self.srv.n, peticiones, 'solo se reintenta ante 5xx o tiempo agotado')
        self.assertEqual(s.errores, [])

    def test_un_5xx_pasajero_se_recupera_con_un_reintento(self):
        s = self.abierta()
        self.publicar(1)
        self.srv.peticiones.clear()
        self.srv.cola = [('status', 502)]
        self.assertEqual(self.refrescar(s), 'ok')
        self.assertEqual(self.srv.n, 2)

    def test_sin_copia_previa_un_fallo_deja_un_estado_de_error_claro_sin_tocar_lo_personal(self):
        for modo, texto in ((('status', 404), 'Todavía no se ha publicado'), (('abort',), 'No se pudo conectar'), (('body', b'<html>'), 'JSON')):
            with self.subTest(modo=modo):
                self.srv.modo = modo
                s = self.abrir()
                self.esperar_intento(s)
                s.page.locator('#v-calendario [data-mode="acad"]').click()
                r = self.informe(s)
                self.assertEqual((r['estado'], r['eventos'], r['version']), ('error', 0, None))
                nota = s.page.inner_text('.instnote')
                self.assertIn('No se pudo cargar el calendario de la UNPHU', nota)
                self.assertIn(texto, nota)
                self.assertIn('Tus fechas personales no se ven afectadas', nota)
                self.assertIsNone(s.ls(INST_KEY), 'no se guardó nada')
                self.assertEqual(self.personal(s.estado()), self.personal_sin_institucional())

    def test_la_copia_de_otra_direccion_no_se_usa(self):
        s = self.abierta()
        guardada = s.ls(INST_KEY)
        s.ctx.close()
        self.srv.modo = ('abort',)
        s2 = Sesion(self.browser, seed=SEED, inst_url=STABLE + '?otra', rutas=[(STABLE + '**', self.srv)], espera_ms=100)
        self.addCleanup(s2.cerrar)
        s2.page.evaluate('k => localStorage.setItem(k, %s)' % json.dumps(guardada), INST_KEY)
        s2.page.reload()
        s2.page.wait_for_selector('#v-calendario [data-mode="acad"]')
        s2.page.wait_for_timeout(1000)
        self.assertEqual(self.informe(s2)['eventos'], 0)

    # ---- separación personal / institucional ----
    def test_lo_personal_no_se_toca_y_no_contiene_nada_institucional(self):
        s = self.abierta()
        titulos = {e['title'] for e in self.base['contract']['events']}
        ids = {e['id'] for e in self.base['contract']['events']}
        est = s.estado()
        self.assertEqual(self.personal(est), self.personal_sin_institucional(), 'cargar el calendario institucional no cambia los datos personales')
        self.assertEqual([a['title'] for a in est['acad']], [a['title'] for a in SEED['acad']])
        texto = json.dumps(est, ensure_ascii=False)
        self.assertFalse([t for t in titulos if t in texto])
        self.assertFalse([i for i in ids if i in texto])
        self.assertNotEqual(KEY, INST_KEY)
        respaldos = json.dumps(s.respaldos(), ensure_ascii=False)  # la app guarda sola un respaldo de lo personal: tampoco lleva lo institucional
        self.assertFalse([t for t in titulos if t in respaldos])
        self.assertFalse([i for i in ids if i in respaldos])

    def test_la_exportacion_personal_no_lleva_fechas_institucionales(self):
        s = self.abierta()
        datos = s.exportar()
        texto = json.dumps(datos, ensure_ascii=False)
        for e in self.base['contract']['events']:
            self.assertNotIn(e['id'], texto)
            self.assertNotIn(e['title'], texto)
        self.assertNotIn('unphu-calendar', texto)
        self.assertEqual(self.personal(datos['data']), self.personal_sin_institucional())
        self.assertEqual([a['title'] for a in datos['data']['acad']], [a['title'] for a in SEED['acad']])
        self.assertNotIn('inst', ' '.join(datos['data'].keys()).lower())

    def test_los_respaldos_no_llevan_fechas_institucionales_y_restaurar_no_toca_la_copia(self):
        s = self.abierta()
        antes = s.ls(INST_KEY)
        msg = s.importar_archivo('otro.json', json.dumps(OTRO).encode('utf-8'))
        self.assertTrue(msg)
        respaldos = json.dumps(s.respaldos(), ensure_ascii=False)
        self.assertTrue(s.respaldos(), 'al importar se guarda un respaldo de lo anterior')
        for e in self.base['contract']['events']:
            self.assertNotIn(e['id'], respaldos)
            self.assertNotIn(e['title'], respaldos)
        self.assertEqual(s.ls(INST_KEY), antes, 'importar o restaurar datos personales no toca el calendario institucional')
        self.assertEqual(self.informe(s)['eventos'], len(self.base['contract']['events']))

    def test_los_eventos_institucionales_son_de_solo_lectura(self):
        s = self.abierta()
        s.page.locator('#v-calendario [data-mode="acad"]').click()
        s.page.wait_for_selector('[data-aic]')
        guardado = s.ls(KEY)
        cache = s.ls(INST_KEY)
        e = self.base['contract']['events'][0]
        # el mes del primer evento
        self.ir_a(s, e['start'][:7])
        s.page.wait_for_selector('.alist li[data-ie]')
        s.page.locator('.alist li[data-ie]').first.click()
        s.page.wait_for_selector('#dMsg[open]')
        txt = s.page.inner_text('#dMsg')
        self.assertIn('solo de lectura', txt)
        botones = ' '.join(s.page.locator('#dMsg button').all_inner_texts()).lower()
        self.assertIn('cerrar', botones)
        for accion in ('editar', 'eliminar', 'guardar', 'borrar'):
            self.assertNotIn(accion, botones, 'sin editar ni eliminar')
        s.page.locator('#dMsg button', has_text='Cerrar').click()
        self.assertEqual(s.ls(KEY), guardado)
        self.assertEqual(s.ls(INST_KEY), cache)
        marcados = s.page.evaluate("window.__inst.events().filter(x => x.affectsClasses || x.status !== 'pending').length")
        self.assertEqual(marcados, 0, 'todo llega pendiente y sin suspender clases')

    def test_lo_institucional_pendiente_no_suspende_clases(self):
        s = self.abierta()
        for e in self.base['contract']['events']:
            self.assertFalse(s.page.evaluate('d => !!window.__inst.offOn(d)', e['start']))


if __name__ == '__main__':
    unittest.main()
