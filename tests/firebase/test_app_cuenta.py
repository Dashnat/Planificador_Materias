"""La app REAL con la cuenta UniTrack (index.html + js/unitrack/ servidos por HTTP local, Playwright) y un Firebase FALSO.

El SDK de Firebase de Google (gstatic) se sustituye en el navegador por tests/firebase/fake_sdk/: no se usa red ni ninguna cuenta real. Eso prueba
el código de UniTrack (pantallas, sesión, rutas a las que accede, compatibilidad con el almacenamiento local), NO el servicio real de Google, las reglas
publicadas ni el envío de correos: eso solo se puede comprobar en Firebase Console con una cuenta real (ver docs/FIREBASE-UNITRACK.md).
Se omiten si no hay Playwright o un navegador."""
import functools
import http.server
import json
import os
import threading
import unittest

from tests.importer.harness import INDEX, ROOT
from tests.importer.test_app_real import BKEY, KEY, SEED, URI, Sesion, _lanzar, sync_playwright

FAKE = os.path.join(ROOT, 'tests', 'firebase', 'fake_sdk')
GSTATIC = 'https://www.gstatic.com/firebasejs/13.5.1/'
CLAVE = 'Clave2026ok'
CLAVES_DE_LA_APP = {KEY, BKEY, 'planificador-universitario:inst-v1', 'planificador-universitario:cuenta-v1', 'planificador-universitario:sync-v1'}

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
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(_Manejador, directory=ROOT))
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
    def abrir(self, seed=SEED, nube=None, sdk='fake', hash_='#configuracion'):
        """Contexto nuevo (almacenamiento propio). `nube`: copia de 'fake:*' de otro dispositivo (usuarios y datos de la «nube» compartida)."""
        ctx = self.browser.new_context(locale='es-DO', service_workers='block', accept_downloads=True)
        self.addCleanup(ctx.close)
        ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:''};")
        if seed is not None:
            ctx.add_init_script("if(!localStorage.getItem(%s))localStorage.setItem(%s,%s)" % tuple(json.dumps(x) for x in (KEY, KEY, json.dumps(seed))))
        for k, v in (nube or {}).items():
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
        pagina.goto(self.base + hash_, wait_until='load')
        pagina.wait_for_function('window.UniTrackCloud!==undefined&&document.getElementById("cfgCuenta")!==null', timeout=15000)
        pagina.wait_for_timeout(150)
        return pagina

    def ls(self, p, clave):
        return p.evaluate('k => localStorage.getItem(k)', clave)

    def claves(self, p):
        return set(p.evaluate('() => Object.keys(localStorage)'))

    def nube_de(self, p):
        return p.evaluate('() => { const o = {}; for (const k of Object.keys(localStorage)) if (k.startsWith("fake:")) o[k] = localStorage.getItem(k); return o; }')

    def fake(self, p, expr):
        return p.evaluate('() => { const F = window.__FAKE_FB__; return %s }' % expr)

    def abrir_cuenta(self, p):
        p.click('[data-cu-open]')
        p.wait_for_selector('#dCuenta[open]')
        p.wait_for_selector('#cu-titulo')

    def registrar(self, p, nombre='Ana Prueba', correo='ana@example.com', clave=CLAVE):
        self.abrir_cuenta(p)
        p.click('#dCuenta button:has-text("Crear cuenta")')
        p.fill('#cu-nombre', nombre)
        p.fill('#cu-correo', correo)
        p.fill('#cu-clave', clave)
        p.fill('#cu-confirmar', clave)
        p.check('#cu-acepta')
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#cu-titulo:has-text("Tu cuenta")', timeout=10000)
        p.wait_for_selector('#dCuenta :text("Sesión activa")', timeout=10000)

    def entrar(self, p, correo='ana@example.com', clave=CLAVE):
        self.abrir_cuenta(p)
        p.click('#dCuenta button:has-text("Iniciar sesión")')
        p.fill('#cu-correo', correo)
        p.fill('#cu-clave', clave)
        p.click('#dCuenta form button[type=submit]')

    # ---------- sin cuenta: todo como antes ----------
    def test_sin_cuenta_no_se_toca_firebase_ni_el_almacenamiento(self):
        p = self.abrir(SEED_CON_DATOS)
        self.assertEqual(p.sdk_pedido, [], 'sin cuenta no debe pedirse el SDK de Firebase')
        self.assertIsNone(self.fake(p, 'F'))
        self.assertEqual(self.claves(p) - CLAVES_DE_LA_APP, set())
        self.assertNotIn('planificador-universitario:cuenta-v1', self.claves(p))
        texto = p.inner_text('#cfgCuenta')
        self.assertIn('Cuenta UniTrack', texto)
        self.assertIn('Sin sesión', texto)
        self.assertIn('Opcional', texto)
        self.assertEqual(p.errores, [])
        externas = [u for u in p.peticiones if not u.startswith('http://127.0.0.1')]
        self.assertEqual([u for u in externas if 'fonts.' not in u], [], 'sin cuenta no hay ninguna petición a Google/Firebase (solo las fuentes que la app ya pedía)')

    def test_la_tarjeta_va_al_final_y_el_orden_de_las_demas_no_cambia(self):
        p = self.abrir(SEED_CON_DATOS)
        titulos = p.evaluate('() => [...document.querySelectorAll("#v-configuracion .cfg > .card")].map(c => (c.querySelector("h2") || {}).textContent.trim())')
        self.assertEqual(titulos[-1], 'Cuenta UniTrack')
        self.assertEqual(titulos[:2], ['Perfil', 'Preferencias'])
        self.assertIn('Respaldos', titulos[:4])
        self.assertIn('Borrar todos los datos', titulos[:5])

    def test_modo_archivo_local_funciona_sin_nube(self):
        s = Sesion(self.browser, seed=SEED_CON_DATOS, inst_url='', espera_ms=200)
        self.addCleanup(s.cerrar)
        s.page.evaluate('h => location.hash = h', '#configuracion')
        s.page.wait_for_selector('#cfgCuenta')
        self.assertIsNone(s.page.evaluate('window.UniTrackCloud'))
        self.assertIn('desde su sitio web', s.page.inner_text('#cfgCuenta'))
        self.assertTrue(s.page.evaluate('document.getElementById("navCuenta").hidden'))
        self.assertEqual(s.errores, [])

    # ---------- registro, sesión y cierre ----------
    def test_registro_inicio_cierre_y_persistencia(self):
        p = self.abrir(SEED_CON_DATOS)
        antes = self.ls(p, KEY)
        self.registrar(p)
        self.assertIn('ana@example.com', p.inner_text('#dCuenta'))
        self.assertIn('Ana Prueba', p.inner_text('#dCuenta'))
        self.assertIn('todavía no está activada', p.inner_text('#dCuenta'), 'la sincronización de datos NO está activa')
        self.assertEqual(self.ls(p, KEY), antes, 'registrarse no cambia los datos locales')
        pista = json.loads(self.ls(p, 'planificador-universitario:cuenta-v1'))
        self.assertEqual(set(pista), {'uid', 'email', 'displayName', 'at'})
        # contraseña: ni en claro ni en ningún valor de localStorage
        for k in self.claves(p):
            self.assertNotIn(CLAVE, self.ls(p, k) or '', k)
        # tarjeta de Configuración
        p.click('#dCuenta .x')
        p.wait_for_function('!document.getElementById("dCuenta").open')
        self.assertIn('Sesión iniciada', p.inner_text('#cfgCuenta'))
        # persistencia: recargar mantiene la sesión
        p.reload(wait_until='load')
        p.wait_for_function('window.UniTrackCloud&&document.getElementById("cfgCuenta")&&document.getElementById("cfgCuenta").innerText.includes("Sesión iniciada")', timeout=10000)
        self.assertEqual(self.fake(p, 'F.inits'), 1, 'una sola instancia de Firebase tras recargar')
        # cerrar sesión
        p.click('#cfgCuenta [data-cu=salir]')
        p.wait_for_function('document.getElementById("cfgCuenta").innerText.includes("Sin sesión")', timeout=10000)
        self.assertIsNone(self.ls(p, 'planificador-universitario:cuenta-v1'))
        self.assertEqual(self.ls(p, KEY), antes, 'cerrar sesión tampoco borra ni cambia los datos locales')
        # volver a entrar
        self.entrar(p)
        p.wait_for_selector('#dCuenta :text("Sesión activa")', timeout=10000)
        self.assertEqual(p.errores, [])

    def test_validaciones_y_errores_en_espanol(self):
        p = self.abrir(SEED_CON_DATOS)
        self.abrir_cuenta(p)
        p.click('#dCuenta button:has-text("Crear cuenta")')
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

    def test_recuperar_contrasena_responde_igual_exista_o_no(self):
        p = self.abrir(SEED_CON_DATOS)
        self.abrir_cuenta(p)
        p.click('#dCuenta button:has-text("Iniciar sesión")')
        p.click('#dCuenta button:has-text("¿Olvidaste tu contraseña?")')
        mensajes = []
        for correo in ('nadie@example.com', 'otro@example.com'):
            p.fill('#cu-correo', correo)
            p.click('#dCuenta form button[type=submit]')
            p.wait_for_selector('#cu-general.cu-ok', timeout=10000)
            mensajes.append(p.inner_text('#cu-general'))
        self.assertEqual(mensajes[0], mensajes[1])
        self.assertIn('Si existe una cuenta', mensajes[0])

    def test_sin_el_servicio_de_google_la_app_sigue_en_modo_local(self):
        p = self.abrir(SEED_CON_DATOS, sdk='caido')
        self.abrir_cuenta(p)
        p.click('#dCuenta button:has-text("Iniciar sesión")')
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
        p.click('#dCuenta button:has-text("Cerrar sesión")')
        p.wait_for_selector('#cu-titulo:has-text("Bienvenido")', timeout=10000)
        p.keyboard.press('Escape')
        self.registrar(p, nombre='Beto Prueba', correo='beto@example.com')
        uid_b = self.fake(p, 'F.auth.currentUser.uid')
        self.assertNotEqual(uid_a, uid_b)
        inicio = self.fake(p, 'F.log.length')
        # B no puede leer ni escribir lo de A (el Firestore falso aplica la misma regla que firestore.rules)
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
        # lo que UniTrack mismo pidió siempre colgó del uid de quien tenía la sesión
        propias = p.evaluate('() => window.__FAKE_FB__.log.map(x => [x.uid, x.ruta])')
        for uid, ruta in propias[:inicio]:
            self.assertTrue(ruta == 'users/' + uid or ruta.startswith('users/' + uid + '/'), (uid, ruta))
        # las cuentas B y A tienen documentos separados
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
        nube.pop('fake:session', None)  # el otro dispositivo no tiene la sesión abierta: debe iniciarla
        b = self.abrir(seed=None, nube=nube)
        self.entrar(b)
        b.wait_for_selector('#dCuenta :text("Sesión activa")', timeout=10000)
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
        self.assertTrue(any(c['label'] == 'Antes de sincronizar con la nube' for c in copias), 'se crea una copia antes de aplicar lo de la nube')
        # repetir no duplica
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
        p.keyboard.press('Escape')
        with p.expect_download() as d:
            p.click('#v-configuracion [data-a=exp]')
        ruta = d.value.path()
        with open(ruta, encoding='utf-8') as f:
            exp = json.load(f)
        self.assertEqual(exp['app'], 'planificador-universitario')
        self.assertEqual(exp['version'], 2)
        self.assertEqual(set(exp['data']), {'settings', 'study', 'comp', 'periods', 'subjects', 'activities', 'acad', 'pensum', 'pensumHist', 'trash', 'currentPeriodId', 'updatedAt'})
        texto = json.dumps(exp)
        uid = self.fake(p, 'F.auth.currentUser.uid')
        self.assertNotIn(uid, texto)
        self.assertNotIn(CLAVE, texto)
        self.assertNotIn('cuenta-v1', texto)
        self.assertEqual(self.claves(p) - CLAVES_DE_LA_APP - {k for k in self.claves(p) if k.startswith('fake:')}, set())

    def test_las_secciones_siguen_sin_errores_con_sesion_iniciada(self):
        p = self.abrir(SEED_CON_DATOS)
        self.registrar(p)
        p.keyboard.press('Escape')
        for ruta in ('inicio', 'calendario', 'horario', 'periodos', 'materias', 'notas', 'asistencia', 'pensum', 'actividades', 'estudio', 'ayuda', 'configuracion'):
            p.evaluate('h => location.hash = h', '#' + ruta)
            p.wait_for_selector('#v-%s' % ruta, state='attached')
            p.wait_for_timeout(120)
        self.assertEqual(p.errores, [])
        self.assertEqual(self.fake(p, 'F.inits'), 1)
        self.assertEqual(self.fake(p, 'F.apps.length'), 1)

    def test_el_tour_de_configuracion_sigue_apuntando_a_sus_tarjetas(self):
        p = self.abrir(SEED_CON_DATOS)
        nombres = p.evaluate('() => [1, 2, 3, 4].map(n => { const c = document.querySelector("#v-configuracion .cfg .card:nth-child(" + n + ")"); return c ? c.querySelector("h2").textContent.trim() : null; })')
        self.assertEqual(nombres[0], 'Perfil')
        self.assertEqual(nombres[1], 'Preferencias')
        self.assertEqual(nombres[2], 'Respaldos')
        self.assertEqual(nombres[3], 'Borrar todos los datos')


if __name__ == '__main__':
    unittest.main()
