"""La app REAL con la cuenta UniTrack (index.html + js/unitrack/ servidos por HTTP local, Playwright) y un Firebase FALSO.

El SDK de Firebase de Google (gstatic) se sustituye en el navegador por tests/firebase/fake_sdk/: no se usa red ni ninguna cuenta real. Eso prueba
el código de UniTrack (pantallas, sesión, rutas a las que accede, compatibilidad con el almacenamiento local), NO el servicio real de Google, las reglas
publicadas ni el envío de correos: eso solo se puede comprobar en Firebase Console con una cuenta real (ver docs/FIREBASE-UNITRACK.md).
Se omiten si no hay Playwright o un navegador."""
import functools
import http.server
import json
import os
import re
import threading
import unittest

from tests.importer.harness import INDEX, ROOT
from tests.importer.test_app_real import BKEY, KEY, SEED, URI, Sesion, _lanzar, sync_playwright

FAKE = os.path.join(ROOT, 'tests', 'firebase', 'fake_sdk')
GSTATIC = 'https://www.gstatic.com/firebasejs/13.5.1/'
CLAVE = 'Clave2026ok'
NUEVA = 'Otra2027clave'
FOTO = 'planificador-universitario:foto-v1'
ACCESO = 'planificador-universitario:acceso-v1'
CUENTA = 'planificador-universitario:cuenta-v1'
CLAVES_DE_LA_APP = {KEY, BKEY, 'planificador-universitario:inst-v1', CUENTA, 'planificador-universitario:sync-v1', FOTO, ACCESO}

MATERIA = {'id': 's1', 'periodId': 'p1', 'name': 'Diseño I', 'code': 'ARQ-101', 'section': '01', 'prof': '', 'room': '', 'credits': 4, 'color': '#1d5fd6', 'mode': 'presencial',
           'sessions': [{'id': 'h1', 'day': 1, 'start': 480, 'end': 600, 'room': ''}], 'grades': [80, None, None, None], 'lit': '', 'att': {'2027-01-12': 'p'}, 'attH': {}, 'attLim': 25}
SEED_CON_DATOS = dict(SEED, subjects=[MATERIA], activities=[{'id': 'a1', 'periodId': 'p1', 'subjectId': 's1', 'name': 'Entrega 1', 'date': '2027-02-01', 'type': 'tarea', 'done': False}], updatedAt=77)


class _Manejador(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **{'.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html'})

    def log_message(self, *a):
        pass


@unittest.skipUnless(sync_playwright and os.path.exists(INDEX), 'Playwright no está disponible')
class AppCuenta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._pw = sync_playwright().start()
        cls.browser = _lanzar(cls._pw)
        if cls.browser is None:
            cls._pw.stop()
            raise unittest.SkipTest('no hay un navegador Chromium/Edge/Chrome para las pruebas de la app')
        class _Servidor(http.server.ThreadingHTTPServer):
            request_queue_size = 128  # la cola por defecto (5) rechaza conexiones cuando el navegador pide varios módulos a la vez
            daemon_threads = True
        cls.srv = _Servidor(('127.0.0.1', 0), functools.partial(_Manejador, directory=ROOT))
        cls.hilo = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.hilo.start()
        cls.base = 'http://127.0.0.1:%d/index.html' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.browser.close()
        cls._pw.stop()

    # ---------- ayudas ----------
    def abrir(self, seed=SEED, nube=None, sdk='fake', hash_='#cuenta', extra=None, viewport=None, esperar_nube=True, transformar_html=None):
        """Contexto nuevo (almacenamiento propio). `nube`: copia de 'fake:*' de otro dispositivo. `extra`: {clave: valor} de localStorage ya existente."""
        ctx = self.browser.new_context(locale='es-DO', service_workers='block', accept_downloads=True, **({'viewport': viewport} if viewport else {}))
        self.addCleanup(ctx.close)
        ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:''};")
        if seed is not None:
            ctx.add_init_script("if(!localStorage.getItem(%s))localStorage.setItem(%s,%s)" % tuple(json.dumps(x) for x in (KEY, KEY, json.dumps(seed))))
        for k, v in list((nube or {}).items()) + list((extra or {}).items()):
            ctx.add_init_script("if(!localStorage.getItem(%s))localStorage.setItem(%s,%s)" % tuple(json.dumps(x) for x in (k, k, v)))
        pagina = ctx.new_page()
        pagina.errores, pagina.peticiones, pagina.sdk_pedido = [], [], []
        pagina.on('pageerror', lambda e: pagina.errores.append(str(e)))
        pagina.on('console', lambda m: pagina.errores.append('console: ' + m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)

        def gstatic(ruta):
            nombre = ruta.request.url.split('/')[-1]
            pagina.sdk_pedido.append(nombre)
            if sdk == 'caido':
                return ruta.abort()
            archivo = os.path.join(FAKE, nombre)
            if not os.path.isfile(archivo):
                return ruta.abort()
            with open(archivo, 'rb') as f:
                ruta.fulfill(status=200, body=f.read(), headers={'content-type': 'text/javascript', 'access-control-allow-origin': '*'})

        def resto(ruta):
            u = ruta.request.url
            pagina.peticiones.append(u)
            if u.startswith('http://127.0.0.1'):
                return ruta.continue_()
            ruta.abort()  # ninguna otra salida a internet (ni Google real)
        ctx.route('**/*', resto)
        ctx.route(GSTATIC + '*', gstatic)
        if transformar_html:  # para probar con datos de biblioteca que la app real aún no trae (p. ej. una segunda versión de un pensum)
            def pagina_modificada(ruta):
                with open(INDEX, encoding='utf-8') as fh:
                    html = fh.read()
                ruta.fulfill(status=200, body=transformar_html(html).encode('utf-8'), headers={'content-type': 'text/html; charset=utf-8'})
            ctx.route(re.compile(r'/index\.html(\?.*)?$'), pagina_modificada)
        pagina.goto(self.base + hash_, wait_until='load')
        if esperar_nube:
            try:
                pagina.wait_for_function('window.UniTrackCloud!==undefined', timeout=30000)
            except Exception as e:  # diagnóstico: por qué no cargó el módulo (error de carga, peticiones pendientes, errores de página)
                raise AssertionError('UniTrackCloud no se definió: error=%r, sdk_pedido=%r, errores=%r' % (pagina.evaluate('window.UniTrackCloudError ? String(window.UniTrackCloudError) : null'), pagina.sdk_pedido, pagina.errores)) from e
        pagina.wait_for_timeout(150)
        return pagina

    def ls(self, p, clave):
        return p.evaluate('k => localStorage.getItem(k)', clave)

    def claves(self, p):
        return set(p.evaluate('() => Object.keys(localStorage)'))

    def estado(self, p):
        return json.loads(self.ls(p, KEY))

    def nube_de(self, p):
        return p.evaluate('() => { const o = {}; for (const k of Object.keys(localStorage)) if (k.startsWith("fake:")) o[k] = localStorage.getItem(k); return o; }')

    def fake(self, p, expr):
        return p.evaluate('() => { const F = window.__FAKE_FB__; return %s }' % expr)

    def perfil_nube(self, p):
        uid = self.fake(p, 'F.auth.currentUser.uid')
        fs = json.loads(self.ls(p, 'fake:fs') or '{}')
        return fs.get('users/' + uid)

    def ir_cuenta(self, p):
        p.evaluate("() => { location.hash = '#cuenta'; }")
        p.wait_for_selector('#ctaHead')

    def carreras(self, p):
        """[(id, nombre)] del desplegable de carrera (se abre y se cierra)."""
        p.click('#acCbBtn')
        ops = p.evaluate("() => [...document.querySelectorAll('#acCbList [role=option]')].map(o => [o.dataset.v, o.innerText.trim()])")
        p.keyboard.press('Escape')
        return ops

    def elegir_carrera(self, p, cid=None, indice=0):
        p.click('#acCbBtn')
        if cid:
            p.click('#acCbList [role=option][data-v="%s"]' % cid)
        else:
            p.locator('#acCbList [role=option]').nth(indice).click()
        p.wait_for_selector('#acCbPop', state='hidden')

    def cerrar_sesion(self, p):
        p.click('#cp-salir')
        p.wait_for_selector('#dMsg[open]')
        p.click('#mFoot button:has-text("Cerrar sesión")')

    def llenar_registro(self, p, nombre='Ana Prueba', correo='ana@example.com', clave=CLAVE):
        p.wait_for_selector('#dCuenta[open] #cu-nombre')
        p.fill('#cu-nombre', nombre)
        p.fill('#cu-correo', correo)
        p.fill('#cu-clave', clave)
        p.fill('#cu-confirmar', clave)
        p.check('#cu-acepta')
        p.click('#dCuenta form button[type=submit]')

    def registrar(self, p, nombre='Ana Prueba', correo='ana@example.com', clave=CLAVE):
        """Desde «Mi cuenta» (sin asistente)."""
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=registro]')
        self.llenar_registro(p, nombre, correo, clave)
        p.wait_for_selector('#cp-form', timeout=10000)

    def entrar(self, p, correo='ana@example.com', clave=CLAVE):
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open] #cu-correo')
        p.fill('#cu-correo', correo)
        p.fill('#cu-clave', clave)
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cp-form', timeout=10000)

    def elegir_carrera_en_asistente(self, p, texto='Arquitectura'):
        p.wait_for_selector('#wzQ')
        p.fill('#wzQ', texto)
        p.click('#wz [data-wz=car]')
        p.click('#wz [data-wz=next]')

    def terminar_asistente(self, p):
        """Desde la carrera: acepta el pensum que haya, deja el período para después y termina sin recorrido."""
        if p.query_selector('#wz [data-wz=pen]'):
            p.click('#wz [data-wz=pen]')
            p.click('#wz [data-wz=next]')
        p.wait_for_selector('#wz [data-wz=pskip]')
        p.click('#wz [data-wz=pskip]')
        p.click('#wz [data-wz=next]')
        p.wait_for_selector('#wz [data-wz=end]')
        p.click('#wz [data-wz=end]')
        p.wait_for_selector('#wz', state='detached')

    # ---------- sin cuenta: todo como antes ----------
    def test_sin_cuenta_no_se_toca_firebase_ni_el_almacenamiento(self):
        p = self.abrir(SEED_CON_DATOS)
        self.assertEqual(p.sdk_pedido, [], 'sin cuenta no debe pedirse el SDK de Firebase')
        self.assertIsNone(self.fake(p, 'F'))
        self.assertEqual(self.claves(p) - CLAVES_DE_LA_APP, set())
        self.assertNotIn(CUENTA, self.claves(p))
        texto = p.inner_text('#v-cuenta')
        self.assertIn('Cuenta UniTrack', texto)
        self.assertIn('Sin cuenta', texto)
        self.assertIn('Opcional', texto)
        self.assertIn('no sube ni sincroniza', texto)
        self.assertEqual(p.errores, [])
        externas = [u for u in p.peticiones if not u.startswith('http://127.0.0.1')]
        self.assertEqual([u for u in externas if 'fonts.' not in u], [], 'sin cuenta no hay ninguna petición a Google/Firebase (solo las fuentes que la app ya pedía)')

    def test_navegacion_mi_cuenta_y_configuracion_sin_perfil_ni_cuenta(self):
        p = self.abrir(SEED_CON_DATOS, hash_='#inicio')
        self.assertIsNone(p.query_selector('#navCuenta'), 'ya no existe el botón suelto «Cuenta UniTrack»')
        enlace = p.query_selector('a[data-r=cuenta]')
        self.assertIsNotNone(enlace)
        self.assertIn('Mi cuenta', enlace.inner_text())
        self.assertTrue(enlace.query_selector('svg'), 'lleva icono de usuario')
        enlace.click()
        p.wait_for_selector('#ctaHead')
        self.assertEqual(enlace.get_attribute('aria-current'), 'page', 'se marca como activo')
        p.evaluate("() => { location.hash = '#configuracion'; }")
        p.wait_for_selector('#v-configuracion .cfg')
        titulos = p.evaluate('() => [...document.querySelectorAll("#v-configuracion .cfg > .card")].map(c => (c.querySelector("h2") || {}).textContent.trim())')
        self.assertNotIn('Perfil', titulos)
        self.assertNotIn('Cuenta UniTrack', titulos)
        self.assertEqual(titulos[0], 'Preferencias')
        self.assertIn('Respaldos', titulos)
        self.assertIn('Borrar todos los datos', titulos)
        self.assertIsNone(p.query_selector('#cfgCuenta'))
        self.assertEqual(p.errores, [])

    def test_modo_archivo_local_funciona_sin_nube(self):
        s = Sesion(self.browser, seed=SEED_CON_DATOS, inst_url='', espera_ms=200)
        self.addCleanup(s.cerrar)
        s.page.evaluate('h => location.hash = h', '#cuenta')
        s.page.wait_for_selector('#ctaHead')
        self.assertIsNone(s.page.evaluate('window.UniTrackCloud'))
        self.assertIn('desde su sitio web', s.page.inner_text('#cuentaNube'))
        # el perfil local sigue editable sin nube
        s.page.fill('#ctaNombre', 'Nombre Local')
        s.page.click('#ctaNG')
        s.page.wait_for_function('document.getElementById("ctaN").textContent.includes("Nombre Local")')
        self.assertEqual(s.errores, [])

    # ---------- bienvenida ----------
    def test_primera_visita_muestra_bienvenida_con_tres_opciones_en_espanol(self):
        p = self.abrir(None, hash_='?welcome#inicio')
        p.wait_for_selector('#wz [data-wz=login]')
        texto = p.inner_text('#wz')
        self.assertIn('Bienvenido a UniTrack', texto)
        self.assertIn('Tu vida universitaria, bajo control.', texto)
        self.assertEqual(p.inner_text('#wz [data-wz=login] b'), 'Iniciar sesión')
        self.assertEqual(p.inner_text('#wz [data-wz=signup] b'), 'Crear cuenta')
        self.assertEqual(p.inner_text('#wz [data-wz=local] b'), 'Continuar sin cuenta')
        estilos = p.evaluate('() => ["login", "signup", "local"].map(a => { const s = getComputedStyle(document.querySelector("#wz [data-wz=" + a + "]")); return [s.backgroundColor, s.borderStyle]; })')
        self.assertEqual(len({tuple(e) for e in estilos}), 3, 'las tres acciones se distinguen visualmente')
        self.assertEqual(p.errores, [])

    def test_bienvenida_en_movil_cabe_en_pantalla(self):
        p = self.abrir(None, hash_='?welcome#inicio', viewport={'width': 375, 'height': 700})
        p.wait_for_selector('#wz [data-wz=local]')
        ancho = p.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
        self.assertLessEqual(ancho[0], ancho[1], 'sin desborde horizontal')
        for a in ('login', 'signup', 'local'):
            caja = p.query_selector('#wz [data-wz=%s]' % a).bounding_box()
            self.assertGreaterEqual(caja['height'], 44, 'área táctil suficiente')
            self.assertLessEqual(caja['x'] + caja['width'], 376)

    def test_registro_desde_la_bienvenida_no_repite_nombre_ni_correo(self):
        p = self.abrir(None, hash_='?welcome#inicio')
        p.click('#wz [data-wz=signup]')
        self.llenar_registro(p)
        # sigue directo con la información académica: ni nombre ni correo otra vez
        p.wait_for_selector('#wzQ', timeout=10000)
        self.assertIsNone(p.query_selector('#wzName'))
        self.assertIsNone(p.query_selector('#wzMail'))
        self.assertEqual(p.query_selector('#wz input[readonly]').input_value(), 'UNPHU', 'la universidad ya viene elegida')
        self.assertEqual(p.evaluate('() => document.querySelectorAll("#wz select").length'), 0)
        self.elegir_carrera_en_asistente(p, 'Arquitectura')
        self.terminar_asistente(p)
        e = self.estado(p)
        self.assertEqual(e['settings']['name'], 'Ana Prueba')
        self.assertTrue(e['settings']['lib']['c'])
        self.assertTrue(e['settings']['lib']['p'])
        self.assertTrue(e['settings']['career'])
        self.assertEqual(json.loads(self.ls(p, ACCESO))['modo'], 'cuenta')
        # cuenta: nombre y correo correctos, perfil con UID y carrera
        self.assertEqual(self.fake(p, 'F.auth.currentUser.displayName'), 'Ana Prueba')
        self.assertEqual(self.fake(p, 'F.auth.currentUser.email'), 'ana@example.com')
        p.wait_for_function('() => { const f = JSON.parse(localStorage.getItem("fake:fs") || "{}"); return Object.values(f).some(d => d && d.preferences && d.preferences.carreraId); }', timeout=10000)
        self.ir_cuenta(p)
        self.assertEqual(p.inner_text('#ctaN'), 'Ana Prueba')
        self.assertIn('ana@example.com', p.inner_text('#ctaHead'))
        self.assertIn('Cuenta UniTrack activa', p.inner_text('#ctaSt'))
        self.assertIn(e['settings']['career'], p.inner_text('#ctaHead'))
        # recargar: ya no se vuelve a mostrar la bienvenida ni se pide nada
        p.goto(self.base + '?welcome#inicio', wait_until='load')
        p.wait_for_function('window.UniTrackCloud!==undefined')
        p.wait_for_timeout(400)
        self.assertEqual(self.estado(p)['settings']['ob'], 1)
        self.assertIsNone(p.query_selector('#wz'))
        self.assertEqual(p.errores, [])

    def test_el_nombre_aparece_enseguida_aunque_auth_tarde_en_guardarlo(self):
        """Antes se veía «—» hasta recargar: updateProfile terminaba después de onAuthStateChanged."""
        p = self.abrir(SEED_CON_DATOS)
        # el SDK falso se carga al abrir el diálogo; se fija la demora cuando ya existe
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=registro]')
        p.wait_for_function('window.__FAKE_FB__ && window.__FAKE_FB__.opts')
        p.evaluate('() => { window.__FAKE_FB__.opts.updateProfileDemora = 700; }')
        self.llenar_registro(p, nombre='Rosa Vargas')
        p.wait_for_selector('#cp-form', timeout=15000)
        self.assertEqual(p.inner_text('#ctaN'), 'Rosa Vargas')
        self.assertNotIn('—', p.inner_text('#ctaHead'))
        p.wait_for_function('(k) => JSON.parse(localStorage.getItem(k)).settings.name === "Rosa Vargas"', arg=KEY, timeout=10000)
        p.wait_for_timeout(1200)  # llega el updateProfile atrasado: sigue igual
        self.assertEqual(p.inner_text('#ctaN'), 'Rosa Vargas')
        self.assertEqual(self.fake(p, 'F.auth.currentUser.displayName'), 'Rosa Vargas')
        p.wait_for_function('() => { const f = JSON.parse(localStorage.getItem("fake:fs") || "{}"); return Object.values(f).some(d => d && d.displayName === "Rosa Vargas"); }', timeout=10000)
        self.assertEqual(p.errores, [])

    # ---------- continuar sin cuenta ----------
    def test_continuar_sin_cuenta_guarda_perfil_local_y_no_pide_nada_mas(self):
        p = self.abrir(None, hash_='?welcome#inicio')
        p.click('#wz [data-wz=local]')
        p.wait_for_selector('#wzName')
        self.assertIsNone(p.query_selector('#wzMail'), 'sin cuenta no se pide correo')
        self.assertIsNone(p.query_selector('#wz input[type=password]'), 'ni contraseña')
        p.fill('#wzName', 'Luis Mena')
        p.click('#wz [data-wz=next]')
        self.elegir_carrera_en_asistente(p, 'Ingeniería')
        self.terminar_asistente(p)
        self.assertEqual(p.sdk_pedido, [], 'sin cuenta no se usa Firebase')
        e = self.estado(p)
        self.assertEqual(e['settings']['name'], 'Luis Mena')
        self.assertTrue(e['settings']['lib']['c'])
        self.assertEqual(json.loads(self.ls(p, ACCESO))['modo'], 'local')
        self.assertEqual(self.claves(p) - CLAVES_DE_LA_APP, set())
        # recargar sin perder nada ni volver a pedir cuenta
        p.reload(wait_until='load')
        p.wait_for_timeout(500)
        self.assertIsNone(p.query_selector('#wz'))
        self.assertEqual(self.estado(p)['settings']['name'], 'Luis Mena')
        self.assertEqual(self.estado(p)['settings']['lib'], e['settings']['lib'])
        # incluso con ?welcome, quien eligió «sin cuenta» no vuelve a ver las tres opciones
        p.goto(self.base + '?welcome#inicio', wait_until='load')
        p.wait_for_timeout(500)
        self.assertEqual(self.estado(p)['settings']['name'], 'Luis Mena')
        self.assertEqual(p.sdk_pedido, [])
        self.assertEqual(p.errores, [])

    def test_crear_cuenta_despues_conserva_los_datos_locales_y_no_sube_nada(self):
        p = self.abrir(None, hash_='?welcome#inicio')
        p.click('#wz [data-wz=local]')
        p.fill('#wzName', 'Luis Mena')
        p.click('#wz [data-wz=next]')
        self.elegir_carrera_en_asistente(p, 'Arquitectura')
        self.terminar_asistente(p)
        antes = self.estado(p)
        self.ir_cuenta(p)
        self.assertIn('Luis Mena', p.inner_text('#ctaHead'))
        p.click('#cuentaNube [data-cu=registro]')
        p.wait_for_selector('#dCuenta[open] #cu-nombre')
        self.assertEqual(p.input_value('#cu-nombre'), 'Luis Mena', 'el nombre que ya tenía se reutiliza')
        p.fill('#cu-correo', 'luis@example.com')
        p.fill('#cu-clave', CLAVE); p.fill('#cu-confirmar', CLAVE); p.check('#cu-acepta')
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cp-form', timeout=10000)
        despues = self.estado(p)
        self.assertEqual(despues['settings']['lib'], antes['settings']['lib'], 'la carrera y el pensum no se tocan')
        self.assertEqual(despues['settings']['career'], antes['settings']['career'])
        self.assertEqual(despues['pensum']['name'], antes['pensum']['name'])
        self.assertEqual(despues['settings']['name'], 'Luis Mena')
        # el perfil de la nube nace con su carrera y su pensum (los que ya tenía), pero NADA se sube ni se sincroniza
        perfil = self.perfil_nube(p)
        self.assertEqual(perfil['preferences']['carreraId'], antes['settings']['lib']['c'])
        self.assertEqual(perfil['preferences']['universidad'], 'UNPHU')
        rutas = json.loads(self.ls(p, 'fake:fs') or '{}')
        self.assertEqual([r for r in rutas if '/subjects/' in r or '/activities/' in r or '/periods/' in r], [], 'no se migra ni se sube ningún dato sin consentimiento')
        self.assertEqual(json.loads(self.ls(p, ACCESO))['modo'], 'cuenta')
        self.assertEqual(p.errores, [])

    # ---------- iniciar sesión ----------
    def test_iniciar_sesion_con_cuenta_existente_desde_la_bienvenida_y_persistencia(self):
        a = self.abrir(SEED_CON_DATOS)
        self.registrar(a)
        nube = self.nube_de(a)
        nube.pop('fake:session', None)
        b = self.abrir(None, nube=nube, hash_='?welcome#inicio')
        b.click('#wz [data-wz=login]')
        b.wait_for_selector('#dCuenta[open] #cu-correo')
        b.fill('#cu-correo', 'ana@example.com'); b.fill('#cu-clave', CLAVE)
        b.click('#dCuenta form button[type=submit]')
        b.wait_for_selector('#wzQ', timeout=10000)  # sigue con lo académico
        self.assertIsNone(b.query_selector('#wzName'))
        self.elegir_carrera_en_asistente(b, 'Arquitectura')
        self.terminar_asistente(b)
        self.assertEqual(self.estado(b)['settings']['name'], 'Ana Prueba')
        b.reload(wait_until='load')
        b.wait_for_function('window.UniTrackCloud&&window.UniTrackCloud.sesion.instantanea().usuario', timeout=10000)
        self.assertIsNone(b.query_selector('#wz'))
        self.ir_cuenta(b)
        b.wait_for_selector('#cp-form')
        self.assertIn('Sesión activa', b.inner_text('#cu-estado-sesion'))

    def test_recuperar_contrasena_responde_igual_exista_o_no(self):
        p = self.abrir(SEED_CON_DATOS)
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open]')
        p.click('#dCuenta button:has-text("¿Olvidaste tu contraseña?")')
        mensajes = []
        for correo in ('nadie@example.com', 'otro@example.com'):
            p.fill('#cu-correo', correo)
            p.click('#dCuenta form button[type=submit]')
            p.wait_for_selector('#cu-general.cu-ok', timeout=10000)
            mensajes.append(p.inner_text('#cu-general'))
        self.assertEqual(mensajes[0], mensajes[1])
        self.assertIn('Si existe una cuenta', mensajes[0])

    def test_validaciones_y_errores_en_espanol(self):
        p = self.abrir(SEED_CON_DATOS)
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=registro]')
        p.wait_for_selector('#dCuenta[open] #cu-nombre')
        p.fill('#cu-nombre', '')
        p.click('#dCuenta form button[type=submit]')
        for campo, frag in (('nombre', 'nombre'), ('correo', 'correo'), ('clave', 'contraseña'), ('acepta', 'Confirma')):
            self.assertIn(frag, p.inner_text('#cu-%s-e' % campo), campo)
        p.fill('#cu-nombre', 'Ana Prueba'); p.fill('#cu-correo', 'sin-arroba'); p.fill('#cu-clave', 'corta'); p.fill('#cu-confirmar', 'otra')
        p.click('#dCuenta form button[type=submit]')
        self.assertIn('no parece válido', p.inner_text('#cu-correo-e'))
        self.assertIn('al menos 8', p.inner_text('#cu-clave-e'))
        p.click('#dCuenta button:has-text("Ya tengo cuenta")')
        p.fill('#cu-correo', 'nadie@example.com'); p.fill('#cu-clave', 'Incorrecta99')
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cu-general:not([hidden])', timeout=10000)
        self.assertIn('Correo o contraseña incorrectos', p.inner_text('#cu-general'))
        self.assertNotIn('Incorrecta99', p.inner_text('#dCuenta'))
        self.assertEqual(p.errores, [])

    def test_sin_el_servicio_de_google_la_app_sigue_en_modo_local(self):
        p = self.abrir(SEED_CON_DATOS, sdk='caido')
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open] #cu-correo')
        p.fill('#cu-correo', 'ana@example.com'); p.fill('#cu-clave', CLAVE)
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cu-general:not([hidden])', timeout=10000)
        self.assertIn('No se pudo cargar el servicio de cuentas', p.inner_text('#cu-general'))
        self.assertIn('sigue funcionando', p.inner_text('#cu-general'))
        p.keyboard.press('Escape')
        p.evaluate('h => location.hash = h', '#materias')
        p.wait_for_selector('#v-materias', state='attached')
        self.assertIn('Diseño I', p.inner_text('#v-materias'))
        self.assertEqual([e for e in p.errores if 'pageerror' in e or not e.startswith('console:')], [])

    # ---------- Mi cuenta ----------
    def test_mi_cuenta_registro_cierre_y_persistencia(self):
        p = self.abrir(SEED_CON_DATOS)
        antes = self.estado(p)
        self.registrar(p)
        self.assertIn('ana@example.com', p.inner_text('#ctaHead'))
        self.assertEqual(p.inner_text('#ctaN'), 'Ana Prueba')
        self.assertIn('Cuenta UniTrack activa', p.inner_text('#ctaSt'))
        despues = self.estado(p)
        for k in ('subjects', 'activities', 'periods', 'acad', 'pensum'):
            self.assertEqual(despues[k], antes[k], 'registrarse no cambia ' + k)
        pista = json.loads(self.ls(p, CUENTA))
        self.assertEqual(set(pista), {'uid', 'email', 'displayName', 'at'})
        for k in self.claves(p):
            self.assertNotIn(CLAVE, self.ls(p, k) or '', k)
        p.reload(wait_until='load')
        p.wait_for_selector('#cp-form', timeout=10000)
        self.assertEqual(self.fake(p, 'F.inits'), 1, 'una sola instancia de Firebase tras recargar')
        self.cerrar_sesion(p)
        p.wait_for_selector('#cuentaNube [data-cu=entrar]', timeout=10000)
        self.assertIsNone(self.ls(p, CUENTA))
        self.assertEqual([m['id'] for m in self.estado(p)['subjects']], [m['id'] for m in antes['subjects']], 'cerrar sesión no borra datos locales')
        self.assertEqual(self.estado(p)['settings']['name'], 'Ana Prueba', 'el perfil local sigue')
        self.assertIn('Sin cuenta', p.inner_text('#ctaSt'))
        self.entrar(p)
        self.assertEqual(p.errores, [])

    def test_mi_cuenta_cambiar_nombre_con_cuenta_actualiza_auth_perfil_y_local(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        p.fill('#ctaNombre', 'Ana María Prueba')
        p.click('#ctaNG')
        p.wait_for_function('document.getElementById("ctaN").textContent==="Ana María Prueba"', timeout=10000)
        self.assertEqual(self.fake(p, 'F.auth.currentUser.displayName'), 'Ana María Prueba')
        self.assertEqual(self.perfil_nube(p)['displayName'], 'Ana María Prueba')
        self.assertEqual(self.estado(p)['settings']['name'], 'Ana María Prueba')
        # nombre vacío o demasiado corto: se rechaza con mensaje
        p.fill('#ctaNombre', ' ')
        p.click('#ctaNG')
        self.assertIn('nombre', p.inner_text('#ctaNe').lower())
        self.assertEqual(self.estado(p)['settings']['name'], 'Ana María Prueba')
        self.assertEqual(p.errores, [])

    def test_mi_cuenta_correo_no_es_un_campo_normal(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        c = p.query_selector('#ctaCorreo')
        self.assertEqual(c.get_attribute('readonly'), '')
        self.assertEqual(c.input_value(), 'ana@example.com')
        self.assertIn('proceso seguro', p.inner_text('#v-cuenta'))

    def test_mi_cuenta_cambiar_carrera_y_pensum_protege_los_datos(self):
        seed = json.loads(json.dumps(SEED_CON_DATOS))
        p = self.abrir(seed)
        opciones = self.carreras(p)
        self.assertGreater(len(opciones), 3)
        self.assertEqual(p.input_value('#v-cuenta input[value=UNPHU]'), 'UNPHU')
        # un solo componente: la búsqueda está DENTRO del desplegable (no hay un buscador y un selector sueltos)
        self.assertEqual(p.locator('#acQ').count(), 0)
        self.assertEqual(p.evaluate('() => [...document.querySelectorAll("#v-cuenta select")].map(s => s.id)'), ['acP'])
        p.click('#acCbBtn')
        p.fill('#acCbQ', 'arquitect')
        filtradas = p.locator('#acCbList [role=option]').count()
        self.assertGreaterEqual(filtradas, 1)
        self.assertLess(filtradas, len(opciones))
        p.keyboard.press('Escape')
        self.elegir_carrera(p, indice=1)
        pens = p.evaluate('() => [...document.querySelectorAll("#acP option")].map(o => [o.value, o.textContent]).filter(o => o[0])')
        self.assertTrue(pens)
        p.select_option('#acP', value=pens[-1][0])
        antes = self.estado(p)
        p.click('#acGo')
        # si pidió confirmar (ya había pensum), se acepta
        boton = p.query_selector('dialog[open] button:has-text("Cambiar pensum")')
        if boton:
            boton.click()
        p.wait_for_function('(k) => { const d = JSON.parse(localStorage.getItem(k)); return d.settings.lib && d.settings.lib.p; }', arg=KEY, timeout=5000)
        e = self.estado(p)
        self.assertEqual(e['settings']['lib']['p'], pens[-1][0])
        self.assertEqual(e['settings']['career'], dict(opciones)[e['settings']['lib']['c']], 'el nombre de la carrera se deriva del id de la biblioteca')
        self.assertEqual(e['subjects'], antes['subjects'], 'las materias del horario no se tocan')
        self.assertIn(e['settings']['career'], p.inner_text('#ctaHead'))
        # segundo cambio (ya hay un pensum): avisa qué pasa con lo marcado, y cancelar no cambia nada
        ids_carreras = [o[0] for o in opciones]
        otra = [c for c in ids_carreras if c != e['settings']['lib']['c']][0]
        self.elegir_carrera(p, cid=otra)
        pid2 = p.evaluate('() => [...document.querySelectorAll("#acP option")].filter(o => o.value).pop().value')
        p.select_option('#acP', value=pid2)
        p.click('#acGo')
        p.wait_for_selector('#dMsg[open]')
        self.assertIn('Cambiar tu pensum', p.inner_text('#mTitle'))
        self.assertIn('copia de seguridad', p.inner_text('#mBody'))
        p.click('#mFoot button:has-text("Cancelar")')
        self.assertEqual(self.estado(p)['settings']['lib'], e['settings']['lib'], 'cancelar no cambia nada')
        p.click('#acGo')
        p.wait_for_selector('#dMsg[open]')
        p.click('#mFoot button:has-text("Cambiar pensum")')
        p.wait_for_function('(a) => JSON.parse(localStorage.getItem(a[0])).settings.lib.p === a[1]', arg=[KEY, pid2], timeout=5000)
        copias = json.loads(self.ls(p, BKEY) or '[]')
        self.assertTrue(any('pensum' in c['label'].lower() for c in copias), 'copia de seguridad antes del cambio')
        self.assertEqual([m['id'] for m in self.estado(p)['subjects']], ['s1'], 'las materias del horario no se tocan')
        self.assertEqual(p.errores, [])

    def test_cambiar_carrera_con_sesion_actualiza_el_perfil_de_la_nube(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        self.elegir_carrera(p, indice=2)
        pid = p.evaluate('() => [...document.querySelectorAll("#acP option")].filter(o => o.value).pop().value')
        p.select_option('#acP', value=pid)
        p.click('#acGo')
        boton = p.query_selector('dialog[open] button:has-text("Cambiar pensum")')
        if boton:
            boton.click()
        p.wait_for_function('(k) => { const d = JSON.parse(localStorage.getItem(k)); return d.settings.lib && d.settings.lib.p; }', arg=KEY, timeout=5000)
        cid = self.estado(p)['settings']['lib']['c']
        p.wait_for_function('() => { const f = JSON.parse(localStorage.getItem("fake:fs") || "{}"); return Object.values(f).some(d => d && d.preferences && d.preferences.carreraId); }', timeout=10000)
        perfil = self.perfil_nube(p)
        self.assertEqual(perfil['preferences']['carreraId'], cid)
        self.assertEqual(perfil['preferences']['pensumId'], pid)
        self.assertEqual(perfil['preferences']['universidad'], 'UNPHU')

    def test_foto_local_sin_firebase_storage(self):
        p = self.abrir(SEED_CON_DATOS)
        png = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082')
        p.set_input_files('#ctaFile', files=[{'name': 'f.png', 'mimeType': 'image/png', 'buffer': png}])
        p.wait_for_selector('#ctaHead img.av-img', timeout=5000)
        self.assertTrue(self.ls(p, FOTO).startswith('data:image/jpeg;base64,'))
        self.assertIn('solo en este dispositivo', p.inner_text('#v-cuenta'))
        self.assertEqual(p.sdk_pedido, [])
        for k, v in json.loads(self.ls(p, KEY)).items():
            self.assertNotIn('data:image', json.dumps(v), 'la foto no se mezcla con los datos exportables')
        p.click('#ctaFotoQ')
        p.wait_for_selector('#ctaHead .av-ini')
        self.assertIsNone(self.ls(p, FOTO))

    def test_cambiar_contrasena(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.wait_for_selector('#cp-form')
        # contraseña actual incorrecta: error en el campo, sin cerrar nada
        p.fill('#cp-actual', 'Incorrecta99'); p.fill('#cp-nueva', NUEVA); p.fill('#cp-confirmar', NUEVA)
        p.click('#cp-form button[type=submit]')
        p.wait_for_selector('#cp-actual-e:not([hidden])', timeout=10000)
        self.assertIn('no es correcta', p.inner_text('#cp-actual-e'))
        # no coinciden
        p.fill('#cp-actual', CLAVE); p.fill('#cp-confirmar', 'Distinta2027x')
        p.click('#cp-form button[type=submit]')
        self.assertIn('no coinciden', p.inner_text('#cp-confirmar-e').lower())
        # correcta
        p.fill('#cp-confirmar', NUEVA)
        p.click('#cp-form button[type=submit]')
        p.wait_for_selector('#v-cuenta :text("Contraseña actualizada")', timeout=10000)
        self.assertEqual(p.input_value('#cp-actual'), '', 'los campos se vacían')
        for k in self.claves(p):
            v = self.ls(p, k) or ''
            self.assertNotIn(CLAVE, v, k); self.assertNotIn(NUEVA, v, k)
        # cerrar sesión y entrar con la nueva (la vieja ya no sirve)
        self.cerrar_sesion(p)
        p.wait_for_selector('#cuentaNube [data-cu=entrar]')
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open] #cu-correo')
        p.fill('#cu-correo', 'ana@example.com'); p.fill('#cu-clave', CLAVE)
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cu-general:not([hidden])', timeout=10000)
        self.assertIn('incorrectos', p.inner_text('#cu-general'))
        p.fill('#cu-clave', NUEVA)
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cp-form', timeout=10000)
        self.assertEqual(p.errores, [])

    def test_enlace_para_restablecer_contrasena_desde_mi_cuenta(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.click('#cp-olvido-abrir')
        p.wait_for_selector('#cp-olvido')
        self.assertEqual(p.inner_text('#cp-olvido-correo'), 'ana@example.com', 'confirma el correo de la cuenta')
        self.assertEqual(p.locator('#cp-olvido input[type=password]').count(), 0, 'no pide la contraseña actual')
        self.assertEqual(self.fake(p, 'F.resets.length'), 0)
        p.click('#cp-recuperar')
        p.wait_for_selector('#v-cuenta :text("Te enviamos un enlace para restablecer tu contraseña a ana@example.com")', timeout=10000)
        self.assertEqual(self.fake(p, 'F.resets.length'), 1)

    def test_eliminar_cuenta_pide_confirmacion_y_conserva_los_datos_locales(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        # subir algo a la nube para comprobar que también se borra
        p.evaluate('async () => { await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); }')
        uid = self.fake(p, 'F.auth.currentUser.uid')
        self.assertTrue([r for r in json.loads(self.ls(p, 'fake:fs')) if r.startswith('users/' + uid + '/')])
        local_antes = self.estado(p)
        self.assertEqual(p.inner_text('#cp-salir'), 'Cerrar sesión')
        self.assertNotEqual(p.inner_text('#ce-abrir'), 'Cerrar sesión', 'cerrar sesión y eliminar son acciones separadas')
        p.click('#ce-abrir')
        p.wait_for_selector('#ce-form')
        self.assertIn('no se puede deshacer', p.inner_text('#ce-form'))
        self.assertIn('NO se elimina lo que tienes en este dispositivo', p.inner_text('#ce-form'))
        # sin confirmar no pasa nada
        p.fill('#ce-clave', CLAVE)
        p.click('#ce-form button[type=submit]')
        self.assertIn('casilla', p.inner_text('#ce-confirma-e'))
        self.assertIsNotNone(self.fake(p, 'F.auth.currentUser'))
        # contraseña incorrecta: no se borra nada
        p.fill('#ce-clave', 'Incorrecta99'); p.check('#ce-confirma')
        p.click('#ce-form button[type=submit]')
        p.wait_for_selector('#ce-clave-e:not([hidden])', timeout=10000)
        self.assertTrue([r for r in json.loads(self.ls(p, 'fake:fs')) if r.startswith('users/' + uid + '/')], 'con la contraseña mal no se borra nada')
        # confirmada
        p.fill('#ce-clave', CLAVE)
        p.click('#ce-form button[type=submit]')
        p.wait_for_selector('#cuentaNube [data-cu=registro]', timeout=10000)
        self.assertIn('Tu cuenta se eliminó', p.inner_text('#cuentaNube'))
        restos = [r for r in json.loads(self.ls(p, 'fake:fs') or '{}') if r == 'users/' + uid or r.startswith('users/' + uid + '/')]
        self.assertEqual(restos, [], 'no quedan documentos huérfanos en la nube')
        self.assertNotIn(uid, json.dumps(json.loads(self.ls(p, 'fake:users') or '{}')), 'la cuenta de acceso ya no existe')
        self.assertIsNone(self.ls(p, CUENTA))
        despues = self.estado(p)
        for k in ('subjects', 'activities', 'periods', 'pensum'):
            self.assertEqual(despues[k], local_antes[k], 'los datos locales siguen')
        self.assertEqual(json.loads(self.ls(p, ACCESO))['modo'], 'local')
        # ya no se puede entrar con esa cuenta
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open] #cu-correo')
        p.fill('#cu-correo', 'ana@example.com'); p.fill('#cu-clave', CLAVE)
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cu-general:not([hidden])', timeout=10000)
        self.assertIn('incorrectos', p.inner_text('#cu-general'))
        self.assertEqual(p.errores, [])

    def test_eliminar_cuenta_si_la_nube_no_responde_no_se_finge_exito(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        p.evaluate('async () => { await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); }')
        p.evaluate('() => { window.__FAKE_FB__.opts.offline = true; }')
        p.click('#ce-abrir')
        p.fill('#ce-clave', CLAVE); p.check('#ce-confirma')
        p.click('#ce-form button[type=submit]')
        p.wait_for_selector('#ce-general:not([hidden])', timeout=10000)
        self.assertNotIn('se eliminó', p.inner_text('#v-cuenta'))
        self.assertIsNotNone(self.fake(p, 'F.auth.currentUser'), 'la cuenta sigue existiendo')
        self.assertIn('cp-form', p.evaluate('() => document.body.innerHTML'))
        self.assertEqual([m['name'] for m in self.estado(p)['subjects']], ['Diseño I'])

    def test_eliminar_cuenta_con_reglas_que_niegan_el_borrado_no_elimina_la_cuenta(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        p.evaluate('async () => { await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); }')
        p.evaluate('() => { window.__FAKE_FB__.opts.denyFirestore = true; }')
        p.click('#ce-abrir')
        p.fill('#ce-clave', CLAVE); p.check('#ce-confirma')
        p.click('#ce-form button[type=submit]')
        p.wait_for_selector('#ce-general:not([hidden])', timeout=10000)
        self.assertIsNotNone(self.fake(p, 'F.auth.currentUser'))
        self.assertNotIn('Tu cuenta se eliminó', p.inner_text('#v-cuenta'))

    # ---------- botón mostrar/ocultar contraseña ----------
    def _revisar_ojo(self, p, campo, boton):
        c = p.query_selector(campo).bounding_box()
        b = p.query_selector(boton).bounding_box()
        self.assertGreaterEqual(b['x'], c['x'] - 1)
        self.assertLessEqual(b['x'] + b['width'], c['x'] + c['width'] + 1, 'el botón queda dentro del campo')
        self.assertGreaterEqual(b['y'], c['y'] - 1)
        self.assertLessEqual(b['y'] + b['height'], c['y'] + c['height'] + 1)
        self.assertAlmostEqual((b['y'] + b['height'] / 2), (c['y'] + c['height'] / 2), delta=2, msg='centrado en vertical')
        self.assertGreaterEqual(b['width'], 36); self.assertGreaterEqual(b['height'], 32)

    def _probar_ojo(self, p, prefijo, abrir_panel):
        abrir_panel()
        inp = '#%s' % prefijo
        self.assertEqual(p.get_attribute(inp, 'type'), 'password')
        boton = '%s ~ .cu-ojo' % inp
        self.assertEqual(p.get_attribute(boton, 'aria-pressed'), 'false')
        self.assertIn('Mostrar', p.get_attribute(boton, 'aria-label'))
        self.assertEqual(p.get_attribute(boton, 'aria-controls'), prefijo)
        # el texto largo no queda tapado por el botón
        p.fill(inp, 'A' * 60)
        e = p.evaluate('(s) => { const i = document.querySelector(s); const b = i.parentElement.querySelector(".cu-ojo"); return [i.getBoundingClientRect().right, b.getBoundingClientRect().left]; }', inp)
        self.assertLessEqual(e[0], e[1] + 1, 'el campo y el botón no se superponen')
        self._revisar_ojo(p, '%s' % inp + ' >> xpath=..', boton)
        p.click(boton)
        self.assertEqual(p.get_attribute(inp, 'type'), 'text')
        self.assertEqual(p.get_attribute(boton, 'aria-pressed'), 'true')
        self.assertIn('Ocultar', p.get_attribute(boton, 'aria-label'))
        # por teclado
        p.focus(boton)
        p.keyboard.press('Enter')
        self.assertEqual(p.get_attribute(inp, 'type'), 'password')
        p.keyboard.press('Space')
        self.assertEqual(p.get_attribute(inp, 'type'), 'text')

    def test_boton_de_contrasena_en_registro_entrada_y_cambio_en_escritorio(self):
        p = self.abrir(SEED_CON_DATOS, viewport={'width': 1280, 'height': 800})
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open] #cu-clave')
        self._probar_ojo(p, 'cu-clave', lambda: None)
        p.click('#dCuenta button:has-text("Crear cuenta")')
        p.wait_for_selector('#cu-confirmar')
        self._probar_ojo(p, 'cu-clave', lambda: None)
        self._probar_ojo(p, 'cu-confirmar', lambda: None)
        p.fill('#cu-nombre', 'Ana Prueba'); p.fill('#cu-correo', 'ana@example.com'); p.fill('#cu-clave', CLAVE); p.fill('#cu-confirmar', CLAVE); p.check('#cu-acepta')
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cp-form', timeout=10000)
        p.wait_for_selector('#cp-actual')
        for pref in ('cp-actual', 'cp-nueva', 'cp-confirmar'):
            self._probar_ojo(p, pref, lambda: None)
        self.assertEqual(p.errores, [])

    def test_boton_de_contrasena_en_movil(self):
        p = self.abrir(SEED_CON_DATOS, viewport={'width': 360, 'height': 740})
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=registro]')
        p.wait_for_selector('#dCuenta[open] #cu-clave')
        self._probar_ojo(p, 'cu-clave', lambda: None)
        self._probar_ojo(p, 'cu-confirmar', lambda: None)
        ancho = p.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
        self.assertLessEqual(ancho[0], ancho[1])
        # con ayuda larga bajo la etiqueta el botón no se desplaza (antes dependía de un «top» fijo)
        c = p.query_selector('#cu-clave').bounding_box()
        b = p.query_selector('#cu-clave ~ .cu-ojo').bounding_box()
        self.assertAlmostEqual(b['y'] + b['height'] / 2, c['y'] + c['height'] / 2, delta=2)

    def test_mi_cuenta_en_movil_no_desborda(self):
        p = self.abrir(SEED_CON_DATOS, viewport={'width': 360, 'height': 740})
        self.registrar(p)
        ancho = p.evaluate('() => [document.documentElement.scrollWidth, window.innerWidth]')
        self.assertLessEqual(ancho[0], ancho[1])
        for sel in ('#ctaNG', '#cp-guardar', '#cp-salir', '#ce-abrir', '#acGo'):
            caja = p.query_selector(sel).bounding_box()
            self.assertGreaterEqual(caja['height'], 36, sel)
            self.assertLessEqual(caja['x'] + caja['width'], 361, sel)

    # ---------- accesibilidad ----------
    def test_accesibilidad_basica_de_los_formularios(self):
        p = self.abrir(SEED_CON_DATOS)
        self.ir_cuenta(p)
        sin_etiqueta = p.evaluate('''() => [...document.querySelectorAll("#v-cuenta input:not([type=hidden]):not([type=file]), #v-cuenta select")].filter(i => {
            if (i.getAttribute("aria-label") || i.getAttribute("aria-labelledby")) return false;
            return !(i.id && document.querySelector('label[for="' + i.id + '"]')) && !i.closest("label"); }).map(i => i.id || i.outerHTML.slice(0, 60))''')
        self.assertEqual(sin_etiqueta, [])
        p.click('#cuentaNube [data-cu=registro]')
        p.wait_for_selector('#dCuenta[open] #cu-nombre')
        sin = p.evaluate('''() => [...document.querySelectorAll("#dCuenta input:not([type=hidden])")].filter(i => !(i.id && document.querySelector('label[for="' + i.id + '"]')) && !i.closest("label")).map(i => i.id)''')
        self.assertEqual(sin, [])
        p.click('#dCuenta form button[type=submit]')
        self.assertEqual(p.get_attribute('#cu-correo', 'aria-invalid'), 'true')
        self.assertEqual(p.get_attribute('#cu-correo-e', 'role'), 'alert')

    # ---------- migración y compatibilidad ----------
    def test_migracion_carrera_antigua_en_texto_pasa_a_la_biblioteca_sin_perder_datos(self):
        seed = json.loads(json.dumps(SEED_CON_DATOS))
        seed['settings'].update({'career': 'arquitectura', 'name': 'Marta Gil', 'account': {'id': 'x1', 'email': 'marta@example.com', 'createdAt': 1}, 'totCr': 200})
        p = self.abrir(seed)
        e = self.estado(p)
        self.assertTrue(e['settings']['lib']['c'], 'la carrera escrita a mano se vincula a la biblioteca')
        self.assertNotEqual(e['settings']['career'], 'arquitectura', 'se usa el nombre canónico')
        self.assertEqual(e['settings']['name'], 'Marta Gil')
        self.assertEqual(e['settings']['account']['email'], 'marta@example.com', 'el campo antiguo no se borra')
        self.assertEqual(e['settings']['totCr'], 200)
        self.assertEqual([m['id'] for m in e['subjects']], ['s1'])
        self.assertEqual(e['subjects'][0]['grades'], [80, None, None, None])
        self.assertEqual(e['subjects'][0]['att'], {'2027-01-12': 'p'})
        self.assertEqual([a['id'] for a in e['activities']], ['a1'])
        self.assertIn('Marta Gil', p.inner_text('#ctaHead'))
        self.assertIn('marta@example.com', p.inner_text('#ctaHead'))
        self.assertEqual(p.input_value('#acC'), e['settings']['lib']['c'])
        self.assertEqual(p.errores, [])

    def test_migracion_carrera_libre_que_no_existe_no_se_pierde(self):
        seed = json.loads(json.dumps(SEED_CON_DATOS))
        seed['settings']['career'] = 'Carrera inventada que no está en la biblioteca'
        p = self.abrir(seed)
        e = self.estado(p)
        self.assertEqual(e['settings']['career'], 'Carrera inventada que no está en la biblioteca', 'no se borra un dato que no se puede traducir')
        self.assertFalse(e['settings']['lib']['c'])
        self.assertIn('Sin carrera elegida', p.inner_text('#ctaHead'))

    def test_usuario_antiguo_con_datos_no_ve_la_bienvenida(self):
        seed = json.loads(json.dumps(SEED_CON_DATOS))
        p = self.abrir(seed, hash_='?welcome#inicio')
        p.wait_for_timeout(500)
        self.assertIsNone(p.query_selector('#wz'))
        self.assertEqual(p.sdk_pedido, [])

    def test_con_pista_de_sesion_previa_no_se_ofrece_registrarse_de_nuevo(self):
        a = self.abrir(SEED_CON_DATOS)
        self.registrar(a)
        nube = self.nube_de(a)
        pista = self.ls(a, CUENTA)
        b = self.abrir(None, nube=nube, extra={CUENTA: pista}, hash_='?welcome#inicio')
        b.wait_for_selector('#wz')
        texto = b.inner_text('#wz')
        self.assertNotIn('Bienvenido a UniTrack', texto, 'quien ya tiene sesión no vuelve a las tres opciones')
        self.assertIsNone(b.query_selector('#wz [data-wz=signup]'))

    def test_claves_nuevas_no_tocan_las_existentes(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        self.assertEqual(self.claves(p) - CLAVES_DE_LA_APP - {k for k in self.claves(p) if k.startswith('fake:')}, set())

    # ---------- protección, aislamiento y rutas ----------
    def test_sin_sesion_la_nube_esta_protegida(self):
        p = self.abrir(SEED_CON_DATOS)
        r = p.evaluate('''async () => { try { await window.UniTrackCloud.sincronizacion.vistaPrevia({}); return 'sin error'; } catch (e) { return e.code + '|' + e.message; } }''')
        self.assertTrue(r.startswith('unauthenticated|'), r)
        self.assertIn('Inicia sesión', r)

    def test_aislamiento_entre_cuentas_y_rutas_permitidas(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p, correo='ana@example.com')
        uid_a = self.fake(p, 'F.auth.currentUser.uid')
        r = p.evaluate('async () => { const x = await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); return x.ok; }')
        self.assertTrue(r)
        self.cerrar_sesion(p)
        p.wait_for_selector('#cuentaNube [data-cu=registro]', timeout=10000)
        self.registrar(p, nombre='Beto Prueba', correo='beto@example.com')
        uid_b = self.fake(p, 'F.auth.currentUser.uid')
        self.assertNotEqual(uid_a, uid_b)
        inicio = self.fake(p, 'F.log.length')
        denegado = p.evaluate('''async (uidA) => {
            const { fb } = window.UniTrackCloud.sesion.requerirSesion();
            const F = fb.mods.fs;
            const salidas = [];
            for (const ruta of [['users', uidA], ['users', uidA, 'subjects', 's1']]) {
                try { await F.getDoc(F.doc(fb.db, ...ruta)); salidas.push('permitido'); } catch (e) { salidas.push(e.code); }
            }
            try { await F.getDocs(F.collection(fb.db, 'users', uidA, 'subjects')); salidas.push('permitido'); } catch (e) { salidas.push(e.code); }
            return salidas; }''', uid_a)
        self.assertEqual(denegado, ['permission-denied'] * 3)
        propias = p.evaluate('() => window.__FAKE_FB__.log.map(x => [x.uid, x.ruta])')
        for uid, ruta in propias[:inicio]:
            self.assertTrue(ruta == 'users/' + uid or ruta.startswith('users/' + uid + '/'), (uid, ruta))
        rutas = p.evaluate('() => Object.keys(JSON.parse(localStorage.getItem("fake:fs") || "{}"))')
        self.assertTrue(any(r.startswith('users/%s/subjects/' % uid_a) for r in rutas))
        self.assertTrue(all(r.split('/')[1] in (uid_a, uid_b) for r in rutas))

    def test_sincronizar_entre_dos_dispositivos_con_el_puente_real(self):
        a = self.abrir(SEED_CON_DATOS)
        self.registrar(a)
        res = a.evaluate('async () => { const x = await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); return { ok: x.ok, subidos: x.informe && x.informe.subidos }; }')
        self.assertTrue(res['ok'], res)
        self.assertGreaterEqual(res['subidos'], 5)
        datos_a = json.loads(self.ls(a, KEY))
        nube = self.nube_de(a)
        nube.pop('fake:session', None)
        b = self.abrir(seed=None, nube=nube)
        self.entrar(b)
        res = b.evaluate('async () => { const x = await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); return { ok: x.ok, bajados: x.informe && x.informe.bajados, err: x.error && x.error.message }; }')
        self.assertTrue(res['ok'], res)
        datos_b = json.loads(self.ls(b, KEY))
        self.assertEqual([m['id'] for m in datos_b['subjects']], ['s1'])
        mb = datos_b['subjects'][0]
        self.assertEqual(mb['name'], 'Diseño I')
        self.assertEqual(mb['grades'], [80, None, None, None])
        self.assertEqual(mb['att'], {'2027-01-12': 'p'})
        self.assertEqual(mb['sessions'][0]['start'], 480)
        self.assertEqual([x['id'] for x in datos_b['activities']], ['a1'])
        self.assertEqual([x['id'] for x in datos_a['activities']], ['a1'])
        copias = json.loads(self.ls(b, BKEY) or '[]')
        self.assertTrue(any(c['label'] == 'Antes de sincronizar con la nube' for c in copias))
        b.evaluate('async () => { await window.UniTrackCloud.sincronizacion.ejecutar({}); }')
        self.assertEqual(len(json.loads(self.ls(b, KEY))['subjects']), 1)
        self.assertEqual(b.errores, [])

    def test_sin_conexion_con_la_nube_no_se_pierde_nada(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.evaluate('async () => { await window.UniTrackCloud.sincronizacion.ejecutar({ estrategia: "fusionar" }); }')
        antes = self.ls(p, KEY)
        p.evaluate('() => { window.__FAKE_FB__.opts.offline = true; }')
        r = p.evaluate('async () => { const x = await window.UniTrackCloud.sincronizacion.ejecutar({}); return { ok: x.ok, msg: x.error && x.error.message }; }')
        self.assertFalse(r['ok']); self.assertIn('datos siguen guardados', r['msg'])
        self.assertEqual(self.ls(p, KEY), antes)

    # ---------- compatibilidad ----------
    def test_exportar_e_importar_no_cambian_y_no_incluyen_datos_de_la_cuenta(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.evaluate("() => { location.hash = '#configuracion'; }")
        p.wait_for_selector('#v-configuracion [data-a=exp]')
        with p.expect_download() as d:
            p.click('#v-configuracion [data-a=exp]')
        with open(d.value.path(), encoding='utf-8') as f:
            exp = json.load(f)
        self.assertEqual(exp['app'], 'planificador-universitario')
        self.assertEqual(exp['version'], 2)
        self.assertEqual(set(exp['data']), {'settings', 'study', 'comp', 'periods', 'subjects', 'activities', 'acad', 'pensum', 'pensumHist', 'progreso', 'progresoMig', 'trash', 'currentPeriodId', 'updatedAt'})
        texto = json.dumps(exp)
        uid = self.fake(p, 'F.auth.currentUser.uid')
        self.assertNotIn(uid, texto)
        self.assertNotIn(CLAVE, texto)
        self.assertNotIn('cuenta-v1', texto)

    def test_las_secciones_siguen_sin_errores_con_sesion_iniciada(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        for ruta in ('inicio', 'calendario', 'horario', 'periodos', 'materias', 'notas', 'asistencia', 'pensum', 'actividades', 'estudio', 'ayuda', 'configuracion', 'cuenta'):
            p.evaluate('h => location.hash = h', '#' + ruta)
            p.wait_for_selector('#v-%s' % ruta, state='attached')
            p.wait_for_timeout(120)
        self.assertEqual(p.errores, [])
        self.assertEqual(self.fake(p, 'F.inits'), 1)
        self.assertEqual(self.fake(p, 'F.apps.length'), 1)

    def test_el_tour_de_configuracion_sigue_apuntando_a_sus_tarjetas(self):
        p = self.abrir(SEED_CON_DATOS, hash_='#configuracion')
        p.wait_for_selector('#v-configuracion .cfg')
        nombres = p.evaluate('() => [1, 2, 3].map(n => { const c = document.querySelector("#v-configuracion .cfg .card:nth-child(" + n + ")"); return c ? c.querySelector("h2").textContent.trim() : null; })')
        self.assertEqual(nombres, ['Preferencias', 'Respaldos', 'Borrar todos los datos'])


if __name__ == '__main__':
    unittest.main()
