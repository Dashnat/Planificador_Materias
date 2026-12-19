"""Fase 0 de la sincronización (app REAL + Firebase FALSO, sin red): la prueba beta es opcional, está apagada por defecto, solo OBSERVA (copia sombra en
IndexedDB + cola derivada + indicador de estado), no envía nada a la nube, no cambia los datos de la persona y no deja rastro si está apagada.
Reutiliza la infraestructura de test_app_cuenta.py. Nada de esto toca Firebase real."""
import json
import unittest

import tests.firebase.test_app_cuenta as base
from tests.importer.test_app_real import KEY

SEED = base.SEED_CON_DATOS
BETA = 'planificador-universitario:sync-beta-v1'
DISPOSITIVO = 'planificador-universitario:dispositivo-v1'
NUEVAS = {BETA, DISPOSITIVO}


@unittest.skipUnless(base.sync_playwright, 'Playwright no está disponible')
class SyncBase(base.AppCuenta):
    pass


for _n in [n for n in dir(base.AppCuenta) if n.startswith('test_')]:
    setattr(SyncBase, _n, None)


class SyncFase0(SyncBase):
    # ---------- ayudas ----------
    def cuenta(self, p):
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        p.wait_for_selector('#sy-seccion')
        return self.fake(p, 'F.auth.currentUser.uid')

    def bases_idb(self, p):
        return p.evaluate('async () => (await indexedDB.databases()).map(d => d.name)')

    def claves_idb(self, p):
        return p.evaluate("""async () => {
          const db = await new Promise((ok, mal) => { const r = indexedDB.open('unitrack-sync'); r.onsuccess = () => ok(r.result); r.onerror = () => mal(r.error); });
          const claves = await new Promise((ok, mal) => { const t = db.transaction('kv').objectStore('kv').getAllKeys(); t.onsuccess = () => ok(t.result); t.onerror = () => mal(t.error); });
          db.close(); return claves; }""")

    def esperar_claves(self, p, condicion, intentos=60):
        for _ in range(intentos):
            try:
                if p.evaluate('async () => (await indexedDB.databases()).some(d => d.name === "unitrack-sync")'):
                    claves = self.claves_idb(p)
                    if condicion(claves):
                        return claves
            except Exception:
                pass
            p.wait_for_timeout(100)
        self.fail('la copia sombra no llegó al estado esperado')

    def activar(self, p):
        """Activa la prueba y espera a que la instantánea inicial (la copia sombra) esté guardada: lo que se cambie después es «pendiente»."""
        uid = self.fake(p, 'F.auth.currentUser.uid')
        p.check('#sy-beta')
        p.wait_for_selector('#sy-chip')
        p.wait_for_function('() => document.querySelector("#sy-chip").dataset.estado === "observacion"')
        self.esperar_claves(p, lambda c: ('m|' + uid) in c)

    def cambiar(self, p, fn_js):
        """Cambia los datos de la app como lo haría la interfaz (misma ruta: aplicarEstado → commit → persist) y espera el repintado."""
        p.evaluate('() => { const S = JSON.parse(JSON.stringify(UniTrackBridge.leerEstado())); (%s)(S); UniTrackBridge.aplicarEstado(S); }' % fn_js)

    def detalle(self, p):
        return p.inner_text('#sy-detalle')

    def fs_nube(self, p):
        return json.loads(self.ls(p, 'fake:fs') or '{}')

    # ---------- apagada: sin rastro ----------
    def test_sin_cuenta_no_aparece_nada_ni_se_crea_nada(self):
        p = self.abrir(SEED)
        self.assertEqual(p.locator('#sy-seccion').count(), 0)
        self.assertFalse(self.claves(p) & NUEVAS)
        self.assertEqual(self.bases_idb(p), [])
        self.assertEqual(p.sdk_pedido, [])
        self.assertEqual(p.errores, [])

    def test_con_cuenta_la_prueba_esta_apagada_y_no_crea_nada(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.assertFalse(p.is_checked('#sy-beta'))
        self.assertTrue(p.locator('#sy-cuerpo').is_hidden())
        self.assertFalse(self.claves(p) & NUEVAS)
        self.assertEqual(self.bases_idb(p), [])
        self.assertIn('Todavía no se envía ni se cambia nada', p.inner_text('#sy-seccion'))
        # la cuenta funciona igual que antes: guardar datos no activa nada
        antes = self.ls(p, KEY)
        self.cambiar(p, 'S => { S.activities.push({ id: "z1", name: "Nueva", date: "2027-03-01", type: "tarea", done: false }); }')
        p.wait_for_timeout(900)
        self.assertEqual(self.bases_idb(p), [])
        self.assertNotEqual(self.ls(p, KEY), antes)
        self.assertEqual(p.errores, [])

    def test_la_tarjeta_va_despues_de_informacion_academica_y_antes_de_seguridad(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        orden = p.evaluate("""() => {
          const pos = s => { const e = document.querySelector(s); return e ? [...document.querySelectorAll('#v-cuenta section')].indexOf(e.closest('section')) : -1; };
          return [pos('#ctaAT'), pos('#cu-h-sync'), pos('#cu-h-seg'), pos('#cu-h-adm')]; }""")
        self.assertTrue(all(x >= 0 for x in orden), orden)
        self.assertEqual(orden, sorted(orden), 'orden: Información académica → Sincronización (beta) → Seguridad → Administrar')
        self.assertEqual(p.inner_text('#cu-h-sync'), 'Sincronización de datos · beta')

    def test_oculta_sin_cuenta_y_tambien_al_iniciar_sesion_con_cuenta_existente(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        nube = self.nube_de(p)
        self.cerrar_sesion(p)
        p.wait_for_selector('#cuentaNube [data-cu=entrar]')
        self.assertEqual(p.locator('#sy-seccion').count(), 0)
        p.click('#cuentaNube [data-cu=entrar]')
        p.fill('#cu-correo', 'ana@example.com'); p.fill('#cu-clave', base.CLAVE)
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#sy-seccion', timeout=10000)
        self.assertFalse(p.is_checked('#sy-beta'))

    # ---------- activada: solo observa ----------
    def test_activar_crea_la_copia_sombra_y_no_envia_nada_a_la_nube(self):
        p = self.abrir(SEED)
        uid = self.cuenta(p)
        fs_antes = self.fs_nube(p)
        datos_antes = self.ls(p, KEY)
        peticiones = len(p.peticiones)
        self.activar(p)
        self.assertEqual(json.loads(self.ls(p, BETA)), {uid: True})
        self.assertRegex(json.loads(self.ls(p, DISPOSITIVO))['id'], r'^d-[a-z0-9]{16}$')
        p.wait_for_function('async () => (await indexedDB.databases()).some(d => d.name === "unitrack-sync")')
        claves = self.claves_idb(p)
        self.assertIn('m|' + uid, claves)
        self.assertIn('s|%s|subjects/s1' % uid, claves)
        self.assertIn('s|%s|grades/s1' % uid, claves)
        self.assertIn('s|%s|attendance/s1' % uid, claves)
        self.assertIn('s|%s|tasks/a1' % uid, claves)
        self.assertEqual(self.fs_nube(p), fs_antes, 'la nube falsa no recibió ni una escritura')
        self.assertEqual(self.ls(p, KEY), datos_antes, 'los datos de la persona no cambian')
        self.assertEqual(p.peticiones[peticiones:], [], 'no hubo peticiones de red')
        self.assertEqual(p.inner_text('#sy-chip'), 'Observación local')
        self.assertIn('Sin cambios nuevos', self.detalle(p))
        self.assertIn('no se envía nada', self.detalle(p))
        self.assertEqual(p.errores, [])

    def test_los_cambios_se_registran_como_pendientes_sin_enviarse(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.activar(p)
        fs_antes = self.fs_nube(p)
        self.cambiar(p, 'S => { S.activities.push({ id: "z1", name: "Nueva", date: "2027-03-01", type: "tarea", done: false }); }')
        p.wait_for_function('() => /1 cambio registrado/.test(document.querySelector("#sy-detalle").textContent)')
        self.cambiar(p, 'S => { S.subjects[0].grades[1] = 91; S.subjects[0].att["2027-01-19"] = "a"; }')
        p.wait_for_function('() => /3 cambios registrados/.test(document.querySelector("#sy-detalle").textContent)')
        self.assertEqual(self.fs_nube(p), fs_antes)
        # volver a como estaba = ya no hay nada pendiente (la cola se DERIVA, no se acumula)
        self.cambiar(p, 'S => { S.activities = S.activities.filter(a => a.id !== "z1"); S.subjects[0].grades[1] = null; delete S.subjects[0].att["2027-01-19"]; }')
        p.wait_for_function('() => /Sin cambios nuevos/.test(document.querySelector("#sy-detalle").textContent)')
        self.assertEqual(p.errores, [])

    def test_los_cambios_pendientes_sobreviven_a_recargar(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.activar(p)
        self.cambiar(p, 'S => { S.activities.push({ id: "z1", name: "Nueva", date: "2027-03-01", type: "tarea", done: false }); }')
        p.wait_for_function('() => /1 cambio registrado/.test(document.querySelector("#sy-detalle").textContent)')
        p.reload(wait_until='load')
        p.wait_for_function('() => window.UniTrackCloud && window.UniTrackCloud.sesion.instantanea().estado === "listo"', timeout=30000)
        self.ir_cuenta(p)
        p.wait_for_selector('#sy-chip')
        self.assertTrue(p.is_checked('#sy-beta'))
        p.wait_for_function('() => /1 cambio registrado/.test(document.querySelector("#sy-detalle").textContent)', timeout=10000)
        self.assertEqual(p.errores, [])

    def test_desactivar_quita_la_copia_de_control_y_la_preferencia(self):
        p = self.abrir(SEED)
        uid = self.cuenta(p)
        self.activar(p)
        self.assertTrue(self.claves_idb(p))
        p.uncheck('#sy-beta')
        p.wait_for_function('() => document.querySelector("#sy-cuerpo").hidden')
        p.wait_for_function("() => !localStorage.getItem('%s') || !JSON.parse(localStorage.getItem('%s'))['%s']" % (BETA, BETA, uid))
        self.assertEqual(self.esperar_claves(p, lambda c: c == []), [])
        datos = self.estado(p)
        self.assertEqual(len(datos['subjects']), 1, 'ningún dato de la persona se tocó')

    def test_cerrar_sesion_detiene_la_observacion_y_conserva_los_datos(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.activar(p)
        self.cerrar_sesion(p)
        p.wait_for_selector('#cuentaNube [data-cu=entrar]')
        self.assertEqual(p.locator('#sy-seccion').count(), 0)
        self.assertEqual(len(self.estado(p)['subjects']), 1)
        self.cambiar(p, 'S => { S.activities.push({ id: "z9", name: "Sin sesión", date: "2027-03-01", type: "tarea", done: false }); }')
        p.wait_for_timeout(900)
        self.assertEqual(p.errores, [])

    def test_otra_cuenta_no_hereda_la_prueba_de_la_primera(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.activar(p)
        self.cerrar_sesion(p)
        p.wait_for_selector('#cuentaNube [data-cu=registro]')
        p.click('#cuentaNube [data-cu=registro]')
        self.llenar_registro(p, 'Otra Persona', 'otra@example.com')
        p.wait_for_selector('#sy-seccion', timeout=10000)
        self.assertFalse(p.is_checked('#sy-beta'))
        self.assertTrue(p.locator('#sy-cuerpo').is_hidden())

    def test_sin_indexeddb_se_avisa_sin_romper_nada(self):
        p = self.abrir(SEED, extra=None)
        p.add_init_script('Object.defineProperty(window, "indexedDB", { value: undefined, configurable: true });')
        p.reload(wait_until='load')
        p.wait_for_function('() => window.UniTrackCloud !== undefined', timeout=30000)
        self.cuenta(p)
        p.check('#sy-beta')
        p.wait_for_function('() => document.querySelector("#sy-chip").dataset.estado === "error"')
        self.assertIn('modo privado', self.detalle(p))
        self.assertEqual(len(self.estado(p)['subjects']), 1)

    def test_la_tarjeta_cabe_en_un_celular(self):
        p = self.abrir(SEED, viewport={'width': 375, 'height': 800})
        self.cuenta(p)
        self.activar(p)
        ancho = p.evaluate('() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]')
        self.assertLessEqual(ancho[0], ancho[1] + 1)
        caja = p.locator('#sy-seccion').bounding_box()
        self.assertLessEqual(caja['x'] + caja['width'], 376)


class ActualizacionConServiceWorker(SyncBase):
    """Reproduce el problema que hacía invisible la tarjeta: con el Service Worker «copia primero», tras publicar una versión nueva la primera
    recarga seguía usando el módulo viejo. Ahora los módulos van «red primero»: un cambio en js/ se ve en la PRIMERA recarga."""

    def test_un_modulo_nuevo_se_ve_en_la_primera_recarga(self):
        import functools
        import http.server
        import shutil
        import tempfile
        import threading
        import os
        raiz = tempfile.mkdtemp(prefix='unitrack-sw-')
        self.addCleanup(shutil.rmtree, raiz, True)
        for f in ('index.html', 'sw.js', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'apple-touch-icon.png', 'firestore.rules'):  # el SDK falso aplica las reglas reales
            if os.path.exists(os.path.join(base.ROOT, f)):
                shutil.copy(os.path.join(base.ROOT, f), raiz)
        shutil.copytree(os.path.join(base.ROOT, 'js'), os.path.join(raiz, 'js'))

        class S(http.server.ThreadingHTTPServer):
            request_queue_size = 128
            daemon_threads = True
        srv = S(('127.0.0.1', 0), functools.partial(base._Manejador, directory=raiz))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        url = 'http://127.0.0.1:%d/index.html' % srv.server_address[1]

        ctx = self.browser.new_context(locale='es-DO', service_workers='allow')
        self.addCleanup(ctx.close)
        ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:''};")
        ctx.add_init_script("if(!localStorage.getItem(%s))localStorage.setItem(%s,%s)" % tuple(json.dumps(x) for x in (KEY, KEY, json.dumps(SEED))))

        def gstatic(ruta):
            f = os.path.join(base.FAKE, ruta.request.url.split('/')[-1])
            if not os.path.isfile(f):
                return ruta.abort()
            with open(f, 'rb') as fh:
                ruta.fulfill(status=200, body=fh.read(), headers={'content-type': 'text/javascript', 'access-control-allow-origin': '*'})
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
        ctx.route(base.GSTATIC + '*', gstatic)
        p = ctx.new_page()
        errores = []
        p.on('pageerror', lambda e: errores.append(str(e)))
        p.on('console', lambda m: errores.append(m.text) if m.type == 'error' else None)
        p.on('requestfailed', lambda r: errores.append('FALLÓ ' + r.url[-60:] + ' ' + str(r.failure)))
        p.on('response', lambda r: errores.append('HTTP %s %s' % (r.status, r.url[-60:])) if r.status >= 400 else None)
        p.goto(url + '#cuenta', wait_until='load')
        p.wait_for_function('window.UniTrackCloud!==undefined', timeout=30000)
        p.wait_for_function('async () => { const r = await navigator.serviceWorker.ready; return !!r.active; }')
        p.reload(wait_until='load')  # ya controlada por el Service Worker, con los módulos guardados
        p.wait_for_function('window.UniTrackCloud!==undefined', timeout=30000)
        p.wait_for_function('() => !!navigator.serviceWorker.controller')
        # «se publica» una versión nueva del módulo de Mi cuenta (cambia el título de la tarjeta)
        ruta = os.path.join(raiz, 'js', 'unitrack', 'cuenta-pagina.js')
        with open(ruta, encoding='utf-8') as fh:
            codigo = fh.read()
        assert 'Sincronización de datos · beta' in codigo
        with open(ruta, 'w', encoding='utf-8') as fh:
            fh.write(codigo.replace('Sincronización de datos · beta', 'Sincronización de datos · beta (nueva versión)'))
        p.reload(wait_until='load')
        p.wait_for_function('window.UniTrackCloud!==undefined', timeout=30000)
        p.click('#cuentaNube [data-cu=registro]')
        p.wait_for_selector('#dCuenta[open] #cu-nombre')
        for sel, v in (('#cu-nombre', 'Ana Prueba'), ('#cu-correo', 'ana@example.com'), ('#cu-clave', base.CLAVE), ('#cu-confirmar', base.CLAVE)):
            p.fill(sel, v)
        p.check('#cu-acepta')
        p.click('#dCuenta form button[type=submit]')
        try:
            p.wait_for_selector('#cp-form', timeout=10000)
        except Exception:
            self.fail('no se completó el registro: ' + p.inner_text('#dCuenta')[:400] + ' | errores=' + repr(errores))
        self.assertEqual(p.locator('#cu-h-sync').count(), 1, 'la tarjeta no apareció: ' + p.inner_text('#cuentaNube')[:300])
        self.assertIn('(nueva versión)', p.inner_text('#cu-h-sync'), 'la primera recarga ya usa el módulo nuevo')


if __name__ == '__main__':
    unittest.main()
