"""Fase 1 de la sincronización (app REAL en el navegador + Firebase FALSO que aplica las reglas reales de firestore.rules con un intérprete propio).

Cada «dispositivo» es un contexto de navegador con su propio almacenamiento. La nube falsa vive en localStorage («fake:fs»), así que para que dos
dispositivos compartan «la misma nube» se copia ese archivo de uno a otro (ver `pasar_nube`): se simula un Firestore compartido, atendido de uno en uno.

⚠ Esto prueba el código de UniTrack (pantallas, motor, recuperación, decisiones) contra un Firebase SIMULADO. NO prueba el servicio real de Google ni las
reglas publicadas (siguen sin publicarse). El comportamiento de las reglas contra el EMULADOR OFICIAL de Firestore se prueba en tests/firebase/rules/.
"""
import json
import unittest

import tests.firebase.test_app_cuenta as base
from tests.importer.test_app_real import BKEY, KEY

SEED = base.SEED_CON_DATOS
BETA = 'planificador-universitario:sync-beta-v1'
DISPOSITIVO = 'planificador-universitario:dispositivo-v1'
NUEVAS = {BETA, DISPOSITIVO}


@unittest.skipUnless(base.sync_playwright, 'Playwright no está disponible')
class SyncBase(base.AppCuenta):
    pass


for _n in [n for n in dir(base.AppCuenta) if n.startswith('test_')]:
    setattr(SyncBase, _n, None)


class Ayudas(SyncBase):
    __test__ = False

    # ---------- ayudas ----------
    def cuenta(self, p, **kw):
        self.registrar(p, **kw)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        p.wait_for_selector('#sy-seccion')
        return self.fake(p, 'F.auth.currentUser.uid')

    def estado_sync(self, p):
        return p.evaluate('() => { const c = document.querySelector("#sy-chip"); return c ? c.dataset.estado : null; }')

    def esperar_estado(self, p, estado, timeout=15000):
        try:
            p.wait_for_function('e => { const c = document.querySelector("#sy-chip"); return !!c && c.dataset.estado === e; }', arg=estado, timeout=timeout)
        except Exception:
            self.fail('el indicador no llegó a «%s» (está en «%s»: %s) · errores=%r' % (estado, self.estado_sync(p), p.evaluate('() => (document.querySelector("#sy-detalle")||{}).textContent'), p.errores))

    def activar(self, p):
        p.check('#sy-beta')
        self.esperar_estado(p, 'sincronizado')

    def sincronizar(self, p):
        """Pide una pasada y espera a que termine en reposo (sin pendientes)."""
        p.evaluate('() => window.UniTrackCloud.sincronizacionBeta.sincronizarAhora()')
        p.evaluate('() => window.UniTrackCloud.sincronizacionBeta.esperarReposo()')
        p.wait_for_function('() => { const c = document.querySelector("#sy-chip"); return !c || c.dataset.estado !== "sincronizando"; }')

    def pasar_nube(self, origen, destino):
        """«Mismo Firestore» entre dos dispositivos: copia la nube falsa de uno al otro (se hace entre pasadas, de una en una)."""
        for k in ('fake:fs', 'fake:users'):
            v = self.ls(origen, k)
            if v is not None:
                destino.evaluate('([k, v]) => localStorage.setItem(k, v)', [k, v])

    def fs(self, p):
        return json.loads(self.ls(p, 'fake:fs') or '{}')

    def docs(self, p, uid, coleccion):
        pre = 'users/%s/%s/' % (uid, coleccion)
        return {r[len(pre):]: d for r, d in self.fs(p).items() if r.startswith(pre)}

    def S(self, p):
        return self.estado(p)

    def js(self, p, codigo):
        """Cambia los datos como lo hace la interfaz (misma ruta: aplicarEstado → commit → persist). `S` es una copia que se puede modificar."""
        p.evaluate('() => { const S = JSON.parse(JSON.stringify(UniTrackBridge.leerEstado())); %s UniTrackBridge.aplicarEstado(S); }' % codigo)

    def elegir_pensum(self, p, pid):
        """Como la pantalla de Información académica: carrera + versión + «Aplicar cambios» (con la confirmación si ya había un pensum)."""
        self.ir_cuenta(p)
        cid = {'pen-arq-1': 'car-arq', 'pen-med-1': 'car-med'}[pid]
        self.elegir_carrera(p, cid)
        p.select_option('#acP', pid)
        p.click('#acGo')
        if p.locator('#dMsg[open]').count():
            p.click('#mFoot button:has-text("Cambiar pensum")')
        p.wait_for_function('pid => JSON.parse(localStorage.getItem("%s")).settings.lib.p === pid' % KEY, arg=pid)
        p.wait_for_timeout(200)

    def aprobar(self, p, n=2, desde=0):
        """Marca como aprobadas `n` materias del pensum activo (como lo hace la pantalla del pensum) y guarda."""
        return p.evaluate('([n, d]) => { const S = JSON.parse(JSON.stringify(UniTrackBridge.leerEstado())); const c = S.pensum.subjects.slice(d, d + n).map(s => s.code); c.forEach(k => { if (!S.pensum.passed.includes(k)) S.pensum.passed.push(k); }); UniTrackBridge.aplicarEstado(S); return c; }', [n, desde])
    def aprobadas(self, p):
        return sorted(self.S(p)['pensum']['passed'])

    def avance(self, p, clave):
        e = (self.S(p).get('progreso') or {}).get(clave)
        return sorted(e['passed']) if e else None

    def configurar_dispositivo_a(self, **kw):
        """Dispositivo A: datos propios, cuenta, Arquitectura con 2 materias aprobadas y la sincronización activada. Devuelve (página, uid)."""
        a = self.abrir(SEED)
        uid = self.cuenta(a, **kw)
        self.elegir_pensum(a, 'pen-arq-1')
        self.aprobar(a, 2)
        self.activar(a)
        return a, uid

    def dispositivo_b(self, a):
        """Un dispositivo NUEVO (sin datos) con la misma nube; la sesión de A no se hereda (hay que iniciar sesión)."""
        nube = self.nube_de(a)
        nube.pop('fake:session', None)
        return self.abrir(None, nube=nube, hash_='?welcome#inicio')

    def entrar_en_bienvenida(self, b, correo='ana@example.com'):
        b.click('#wz [data-wz=login]')
        b.wait_for_selector('#dCuenta[open] #cu-correo')
        b.fill('#cu-correo', correo)
        b.fill('#cu-clave', base.CLAVE)
        b.evaluate("() => { window.__rec = []; new MutationObserver(() => { const e = document.getElementById('rec'); if (e) window.__rec.push(e.textContent); }).observe(document.body, { childList: true, subtree: true }); }")
        b.click('#dCuenta form button[type=submit]')


class SyncFase1(Ayudas):
    __test__ = True

    # ---------- apagada: sin rastro ----------
    def test_sin_cuenta_no_aparece_nada_ni_se_crea_nada(self):
        p = self.abrir(SEED)
        self.assertEqual(p.locator('#sy-seccion').count(), 0)
        self.assertFalse(self.claves(p) & NUEVAS)
        self.assertEqual(p.evaluate('async () => (await indexedDB.databases()).map(d => d.name)'), [])
        self.assertEqual(p.sdk_pedido, [])
        self.assertEqual(p.errores, [])

    def test_con_cuenta_la_sincronizacion_esta_apagada_y_no_envia_nada(self):
        p = self.abrir(SEED)
        uid = self.cuenta(p)
        self.assertFalse(p.is_checked('#sy-beta'))
        self.assertTrue(p.locator('#sy-cuerpo').is_hidden())
        self.assertFalse(self.claves(p) & NUEVAS)
        self.assertIn('Antes de activarla se crea una copia de seguridad', p.inner_text('#sy-seccion'))
        # guardar datos no activa nada ni sube nada
        self.js(p, 'S.activities.push({ id: "z1", name: "Nueva", date: "2027-03-01", type: "tarea", done: false });')
        p.wait_for_timeout(2200)
        self.assertEqual(self.docs(p, uid, 'tasks'), {})
        self.assertEqual(self.docs(p, uid, 'subjects'), {})
        self.assertEqual(p.evaluate('async () => (await indexedDB.databases()).map(d => d.name)'), [])
        self.assertEqual(p.errores, [])

    def test_la_tarjeta_va_despues_de_informacion_academica_y_antes_de_seguridad(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        orden = p.evaluate("""() => {
          const pos = s => { const e = document.querySelector(s); return e ? [...document.querySelectorAll('#v-cuenta section')].indexOf(e.closest('section')) : -1; };
          return [pos('#ctaAT'), pos('#cu-h-sync'), pos('#cu-h-seg'), pos('#cu-h-adm')]; }""")
        self.assertTrue(all(x >= 0 for x in orden), orden)
        self.assertEqual(orden, sorted(orden))
        self.assertEqual(p.inner_text('#cu-h-sync'), 'Sincronización de datos · beta')

    def test_otra_cuenta_no_hereda_la_activacion_de_la_primera(self):
        a, _ = self.configurar_dispositivo_a()
        self.cerrar_sesion(a)
        a.wait_for_selector('#cuentaNube [data-cu=registro]')
        a.click('#cuentaNube [data-cu=registro]')
        self.llenar_registro(a, 'Otra Persona', 'otra@example.com')
        a.wait_for_selector('#sy-seccion', timeout=10000)
        self.assertFalse(a.is_checked('#sy-beta'))
        self.assertTrue(a.locator('#sy-cuerpo').is_hidden())

    # ---------- activar: copia de seguridad + subida ----------
    def test_activar_hace_copia_y_sube_los_datos_a_la_cuenta(self):
        p = self.abrir(SEED)
        uid = self.cuenta(p)
        antes = json.loads(self.ls(p, KEY))
        self.elegir_pensum(p, 'pen-arq-1')
        self.aprobar(p, 2)
        antes = json.loads(self.ls(p, KEY))
        n_copias = len(json.loads(self.ls(p, BKEY) or '[]'))
        self.activar(p)
        self.assertEqual(json.loads(self.ls(p, BETA)), {uid: True})
        copias = json.loads(self.ls(p, BKEY))
        self.assertGreater(len(copias), n_copias)
        self.assertIn('Antes de activar la sincronización', [c['label'] for c in copias])
        for col, id_ in (('subjects', 's1'), ('grades', 's1'), ('attendance', 's1'), ('schedules', 's1'), ('tasks', 'a1'), ('userTools', 'academic'), ('pensumProgress', 'current')):
            self.assertIn(id_, self.docs(p, uid, col), col)
        acad = self.docs(p, uid, 'userTools')['academic']['data']
        self.assertEqual(acad['lib'], {'c': 'car-arq', 'p': 'pen-arq-1'})
        self.assertEqual(acad['university'] if 'university' in acad else 'UNPHU', acad.get('university', 'UNPHU'))
        for d in self.docs(p, uid, 'subjects').values():
            self.assertEqual(d['rev'], 1)
            self.assertRegex(d['device'], r'^d-[a-z0-9]{16}$')
        despues = json.loads(self.ls(p, KEY))
        for k in ('subjects', 'activities', 'periods', 'pensum', 'pensumHist'):
            self.assertEqual(despues[k], antes[k], 'los datos de la persona no cambian: ' + k)
        perfil = self.perfil_nube(p)
        self.assertTrue(perfil['preferences']['sincronizacion']['activa'])
        self.assertEqual([u for u in p.peticiones if 'firestore.googleapis' in u or 'identitytoolkit' in u or 'firebaseio' in u], [], 'ninguna petición real a Google (todo fue contra el SDK falso)')
        self.assertEqual(p.errores, [])

    def test_desactivar_conserva_todo_y_no_borra_la_nube(self):
        a, uid = self.configurar_dispositivo_a()
        docs = self.docs(a, uid, 'subjects')
        a.uncheck('#sy-beta')
        a.wait_for_function('() => document.querySelector("#sy-cuerpo").hidden')
        a.wait_for_function("([k, u]) => !JSON.parse(localStorage.getItem(k) || '{}')[u]", arg=[BETA, uid])
        self.assertEqual(self.docs(a, uid, 'subjects'), docs, 'la nube no se tocó')
        self.assertEqual(len(self.S(a)['subjects']), 1, 'los datos locales siguen')
        self.assertFalse(self.perfil_nube(a)['preferences']['sincronizacion']['activa'])

    def test_sin_permiso_en_la_nube_se_avisa_amablemente_y_no_se_pierde_nada(self):
        """Hoy las reglas NO están publicadas (Firestore real negaría todo): lo simulamos negando solo las colecciones de datos."""
        p = self.abrir(SEED)
        self.cuenta(p)
        self.elegir_pensum(p, 'pen-arq-1')
        antes = json.loads(self.ls(p, KEY))
        p.evaluate('() => { window.__FAKE_FB__.opts.denyData = true; }')
        p.check('#sy-beta')
        self.esperar_estado(p, 'error')
        self.assertIn('reglas', p.inner_text('#sy-detalle'))
        self.assertEqual(json.loads(self.ls(p, KEY))['subjects'], antes['subjects'])
        self.assertEqual(p.errores, [])

    # ---------- primer inicio de sesión en otro dispositivo ----------
    def test_dispositivo_nuevo_recupera_todo_sin_repetir_el_asistente(self):
        a, uid = self.configurar_dispositivo_a()
        self.js(a, 'const m = S.subjects[0]; m.grades[1] = 91;')
        self.sincronizar(a)
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wz', state='detached', timeout=20000)
        b.wait_for_function('() => location.hash === "#inicio"')
        self.assertTrue(b.evaluate('() => window.__rec.length > 0'), 'se mostró «Recuperando tu información...»')
        self.assertIn('Recuperando tu información...', b.evaluate('() => window.__rec[0]'))
        self.assertEqual(b.locator('#rec').count(), 0)
        sb = self.S(b)
        sa = self.S(a)
        self.assertEqual(sb['settings']['ob'], 1)
        self.assertEqual(sb['settings']['lib'], {'c': 'car-arq', 'p': 'pen-arq-1'})
        self.assertEqual(sb['settings']['career'], sa['settings']['career'])
        self.assertEqual(sb['pensum']['lib'], sa['pensum']['lib'])
        self.assertEqual(sorted(sb['pensum']['passed']), sorted(sa['pensum']['passed']))
        self.assertEqual(sb['subjects'][0]['grades'], sa['subjects'][0]['grades'])
        self.assertEqual(sb['subjects'][0]['grades'][1], 91)
        self.assertEqual(len(sb['periods']), len(sa['periods']))
        self.assertEqual(len(sb['activities']), len(sa['activities']))
        self.assertEqual(sb['settings']['name'], 'Ana Prueba')
        self.assertTrue(json.loads(self.ls(b, BETA))[uid], 'la cuenta ya sincroniza: este dispositivo también')
        # recargar: no vuelve el asistente y sigue sincronizando
        b.reload(wait_until='load')
        b.wait_for_function('() => window.UniTrackCloud && window.UniTrackCloud.sesion.instantanea().estado === "listo"', timeout=30000)
        self.assertEqual(b.locator('#wz').count(), 0)
        self.assertEqual(b.errores, [])

    def test_cuenta_con_carrera_pero_sin_sincronizar_se_recupera_sin_asistente(self):
        a = self.abrir(SEED)
        self.cuenta(a)
        self.elegir_pensum(a, 'pen-arq-1')
        a.wait_for_function('() => !!window.UniTrackCloud.sesion.instantanea().perfil.preferences.carreraId')
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wz', state='detached', timeout=20000)
        sb = self.S(b)
        self.assertEqual(sb['settings']['lib'], {'c': 'car-arq', 'p': 'pen-arq-1'})
        self.assertEqual(sb['pensum']['lib'], {'c': 'car-arq', 'p': 'pen-arq-1'})
        self.assertEqual(b.evaluate('() => location.hash'), '#inicio')
        self.assertEqual(sb['subjects'], [], 'sin sincronización de datos, solo se recupera la carrera y el pensum')

    def test_cuenta_nueva_sin_configurar_si_muestra_el_asistente(self):
        a = self.abrir(SEED)
        self.cuenta(a)
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wzQ', timeout=20000)   # sigue con la carrera, como siempre
        self.assertEqual(b.locator('#rec').count(), 0)

    def test_si_la_cuenta_ya_era_conocida_al_abrir_no_se_muestra_el_asistente(self):
        a, uid = self.configurar_dispositivo_a()
        # los datos locales del navegador se perdieron pero la sesión (y la pista de la cuenta) siguen
        b = self.abrir(None, nube=self.nube_de(a), extra={base.CUENTA: self.ls(a, base.CUENTA)}, hash_='?welcome#inicio', esperar_nube=False)
        b.evaluate("() => { window.__wz = false; new MutationObserver(() => { if (document.getElementById('wz')) window.__wz = true; }).observe(document.body, { childList: true }); }")
        b.wait_for_function('() => (JSON.parse(localStorage.getItem("%s") || "{}").subjects || []).length === 1' % KEY, timeout=30000)
        self.assertFalse(b.evaluate('() => window.__wz'), 'el asistente nunca apareció')
        self.assertEqual(self.S(b)['pensum']['lib'], {'c': 'car-arq', 'p': 'pen-arq-1'})
        self.assertEqual(self.S(b)['settings']['ob'], 1)
        self.assertEqual(b.locator('#wz').count(), 0)
    # ---------- historial por carrera y pensum ----------
    def test_arquitectura_medicina_arquitectura_conserva_todo_entre_dispositivos(self):
        a, uid = self.configurar_dispositivo_a()
        arq = self.aprobadas(a)
        self.assertEqual(len(arq), 2)
        # B se une a la cuenta
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wz', state='detached', timeout=20000)
        self.assertEqual(self.aprobadas(b), arq)
        # A cambia a Medicina y aprueba 3 materias
        self.elegir_pensum(a, 'pen-med-1')
        self.assertEqual(self.S(a)['pensum']['lib'], {'c': 'car-med', 'p': 'pen-med-1'})
        self.assertEqual(self.aprobadas(a), [], 'Medicina empieza en blanco')
        med = sorted(self.aprobar(a, 3))
        self.sincronizar(a)
        self.assertIn('prog-car-med__pen-med-1', self.docs(a, uid, 'pensumProgress'))
        self.assertIn('prog-car-arq__pen-arq-1', self.docs(a, uid, 'pensumProgress'))
        # B recibe el cambio: Medicina activa, y el avance de Arquitectura sigue guardado
        self.pasar_nube(a, b)
        self.ir_cuenta(b)
        self.sincronizar(b)
        sb = self.S(b)
        self.assertEqual(sb['settings']['lib'], {'c': 'car-med', 'p': 'pen-med-1'})
        self.assertEqual(self.aprobadas(b), med)
        self.assertEqual(self.avance(b, 'car-arq|pen-arq-1'), arq)
        self.assertEqual(self.avance(b, 'car-med|pen-med-1'), med)
        self.assertGreaterEqual(len(sb['pensumHist']), 1, 'el historial de pensums también viaja')
        # B vuelve a Arquitectura: recupera exactamente lo suyo
        self.elegir_pensum(b, 'pen-arq-1')
        self.assertEqual(self.aprobadas(b), arq)
        self.sincronizar(b)
        self.pasar_nube(b, a)
        self.sincronizar(a)
        sa = self.S(a)
        self.assertEqual(sa['settings']['lib'], {'c': 'car-arq', 'p': 'pen-arq-1'})
        self.assertEqual(self.aprobadas(a), arq)
        self.assertEqual(self.avance(a, 'car-med|pen-med-1'), med, 'cambiar de carrera nunca borró el avance de Medicina')
        self.assertEqual(self.estado_sync(a), 'sincronizado')
        self.assertEqual(a.errores, [])
        self.assertEqual(b.errores, [])

    # ---------- modificar desde ambos dispositivos + conflictos ----------
    def test_cambios_en_ambos_dispositivos_se_unen_y_lo_que_choca_se_pregunta(self):
        a, uid = self.configurar_dispositivo_a()
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wz', state='detached', timeout=20000)
        self.ir_cuenta(b)
        b.wait_for_selector('#sy-chip')
        # los dos cambian cosas distintas y UNA misma nota
        self.js(a, 'S.subjects[0].grades[1] = 70; S.activities.push({ id: "tA", periodId: "p1", subjectId: "s1", name: "Solo en A", date: "2027-03-02", type: "tarea", done: false });')
        self.js(b, 'S.subjects[0].grades[1] = 55; S.subjects[0].grades[2] = 95; S.activities.push({ id: "tB", periodId: "p1", subjectId: "s1", name: "Solo en B", date: "2027-03-03", type: "tarea", done: false });')
        self.sincronizar(a)
        self.pasar_nube(a, b)
        self.sincronizar(b)
        # B: lo que no choca se unió; la nota en disputa NO se eligió en silencio
        self.esperar_estado(b, 'decision')
        sb = self.S(b)
        self.assertEqual({x['id'] for x in sb['activities']}, {'a1', 'tA', 'tB'})
        self.assertEqual(sb['subjects'][0]['grades'][1], 55, 'mientras no decida, B conserva lo suyo')
        self.assertEqual(self.docs(b, uid, 'grades')['s1']['data']['grades'][1], 70, 'la nube no se pisó')
        self.assertTrue(b.is_visible('#sy-revisar'))
        # ventana «Revisar y decidir»
        b.click('#sy-revisar')
        b.wait_for_selector('#dSync[open]')
        texto = b.inner_text('#dSync')
        self.assertIn('Diseño I', texto)
        self.assertIn('55', texto)
        self.assertIn('70', texto)
        self.assertTrue(b.locator('#sy-aplicar').is_disabled(), 'no se puede aplicar sin elegir')
        b.click('#sy-todo-nube')
        b.click('#sy-aplicar')
        b.wait_for_selector('#dSync', state='hidden')
        self.esperar_estado(b, 'sincronizado')
        self.assertEqual(self.S(b)['subjects'][0]['grades'], [80, 70, 95, None])
        self.pasar_nube(b, a)
        self.sincronizar(a)
        self.assertEqual(self.S(a)['subjects'][0]['grades'], [80, 70, 95, None])
        self.assertEqual({x['id'] for x in self.S(a)['activities']}, {'a1', 'tA', 'tB'})
        self.assertEqual(a.errores, [])
        self.assertEqual(b.errores, [])

    def test_conflicto_elegir_este_dispositivo(self):
        a, uid = self.configurar_dispositivo_a()
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wz', state='detached', timeout=20000)
        self.ir_cuenta(b)
        self.js(a, 'S.subjects[0].att["2027-01-19"] = "p";')
        self.js(b, 'S.subjects[0].att["2027-01-19"] = "a";')
        self.sincronizar(a)
        self.pasar_nube(a, b)
        self.sincronizar(b)
        self.esperar_estado(b, 'decision')
        b.click('#sy-revisar')
        b.wait_for_selector('#dSync[open]')
        b.click('#sy-todo-local')
        b.click('#sy-aplicar')
        b.wait_for_selector('#dSync', state='hidden')
        self.esperar_estado(b, 'sincronizado')
        self.pasar_nube(b, a)
        self.sincronizar(a)
        self.assertEqual(self.S(a)['subjects'][0]['att']['2027-01-19'], 'a')
        self.assertEqual(self.S(b)['subjects'][0]['att']['2027-01-19'], 'a')

    def test_decidir_despues_no_pierde_nada(self):
        a, uid = self.configurar_dispositivo_a()
        b = self.dispositivo_b(a)
        self.entrar_en_bienvenida(b)
        b.wait_for_selector('#wz', state='detached', timeout=20000)
        self.ir_cuenta(b)
        self.js(a, 'S.subjects[0].grades[1] = 70;')
        self.js(b, 'S.subjects[0].grades[1] = 55;')
        self.sincronizar(a)
        self.pasar_nube(a, b)
        self.sincronizar(b)
        self.esperar_estado(b, 'decision')
        b.click('#sy-revisar')
        b.wait_for_selector('#dSync[open]')
        b.click('#sy-despues')
        b.wait_for_selector('#dSync', state='hidden')
        b.reload(wait_until='load')
        b.wait_for_function('() => window.UniTrackCloud && window.UniTrackCloud.sesion.instantanea().estado === "listo"', timeout=30000)
        self.ir_cuenta(b)
        b.wait_for_selector('#sy-chip')
        self.esperar_estado(b, 'decision')   # la decisión sigue esperando tras recargar
        self.assertEqual(self.S(b)['subjects'][0]['grades'][1], 55)
        self.assertEqual(self.docs(b, uid, 'grades')['s1']['data']['grades'][1], 70)

    # ---------- dispositivo con datos propios ----------
    def test_un_dispositivo_con_datos_propios_ofrece_unir_y_no_pierde_nada(self):
        a, uid = self.configurar_dispositivo_a()
        nube = self.nube_de(a)
        nube.pop('fake:session', None)
        propio = json.loads(json.dumps(SEED))
        propio['subjects'] = [dict(base.MATERIA, id='s9', name='Materia solo de este dispositivo', code='XXX-900')]
        propio['activities'] = []
        c = self.abrir(propio, nube=nube)
        self.ir_cuenta(c)
        c.click('#cuentaNube [data-cu=entrar]')
        c.wait_for_selector('#dCuenta[open] #cu-correo')
        c.fill('#cu-correo', 'ana@example.com'); c.fill('#cu-clave', base.CLAVE)
        c.click('#dCuenta form button[type=submit]')
        c.wait_for_selector('#dMsg[open]', timeout=15000)
        self.assertIn('Unir los datos de este dispositivo', c.inner_text('#mTitle'))
        self.assertEqual(len(self.S(c)['subjects']), 1, 'todavía no se unió nada')
        c.click('#mFoot button:has-text("Unir mis datos")')
        c.wait_for_function('() => (JSON.parse(localStorage.getItem("%s")).subjects || []).length === 2' % KEY, timeout=20000)
        nombres = {s['name'] for s in self.S(c)['subjects']}
        self.assertEqual(nombres, {'Diseño I', 'Materia solo de este dispositivo'})
        self.assertIn('s9', self.docs(c, uid, 'subjects'))
        self.assertIn('Antes de activar la sincronización', [x['label'] for x in json.loads(self.ls(c, BKEY))])
        self.pasar_nube(c, a)
        self.sincronizar(a)
        self.assertEqual({s['name'] for s in self.S(a)['subjects']}, nombres)

    def test_no_sincronizar_aqui_se_respeta_y_no_vuelve_a_preguntar(self):
        a, uid = self.configurar_dispositivo_a()
        nube = self.nube_de(a)
        nube.pop('fake:session', None)
        propio = json.loads(json.dumps(SEED))
        propio['subjects'] = [dict(base.MATERIA, id='s9', name='Materia propia', code='XXX-900')]
        c = self.abrir(propio, nube=nube)
        self.ir_cuenta(c)
        c.click('#cuentaNube [data-cu=entrar]')
        c.fill('#cu-correo', 'ana@example.com'); c.fill('#cu-clave', base.CLAVE)
        c.click('#dCuenta form button[type=submit]')
        c.wait_for_selector('#dMsg[open]', timeout=15000)
        c.click('#mFoot button:has-text("No sincronizar aquí")')
        c.reload(wait_until='load')
        c.wait_for_function('() => window.UniTrackCloud && window.UniTrackCloud.sesion.instantanea().estado === "listo"', timeout=30000)
        c.wait_for_timeout(800)
        self.assertEqual(c.locator('#dMsg[open]').count(), 0)
        self.assertNotIn('s9', self.docs(c, uid, 'subjects'))
        self.assertEqual(len(self.S(c)['subjects']), 1)

    # ---------- conexión ----------
    def test_sin_conexion_los_cambios_se_guardan_y_se_envian_al_volver(self):
        a, uid = self.configurar_dispositivo_a()
        a.context.set_offline(True)
        a.wait_for_function('() => !navigator.onLine')
        self.js(a, 'S.activities.push({ id: "off1", periodId: "p1", subjectId: "s1", name: "Hecha sin red", date: "2027-03-10", type: "tarea", done: false });')
        self.esperar_estado(a, 'sin-conexion')
        self.assertNotIn('off1', self.docs(a, uid, 'tasks'))
        self.assertEqual(len([x for x in self.S(a)['activities'] if x['id'] == 'off1']), 1)
        a.context.set_offline(False)
        a.wait_for_function('() => navigator.onLine')
        self.esperar_estado(a, 'sincronizado', timeout=20000)
        self.assertIn('off1', self.docs(a, uid, 'tasks'))
        self.assertEqual(sorted(self.docs(a, uid, 'tasks')), ['a1', 'acad-ac1', 'acad-ac2', 'off1'], 'sin duplicados')

    def test_si_la_nube_falla_se_reintenta_y_se_recupera(self):
        a, uid = self.configurar_dispositivo_a()
        a.evaluate('() => { window.__FAKE_FB__.opts.offline = true; }')
        self.js(a, 'S.activities.push({ id: "f1", periodId: "p1", subjectId: "s1", name: "Con fallo", date: "2027-03-11", type: "tarea", done: false });')
        self.esperar_estado(a, 'error', timeout=20000)
        self.assertEqual(len(self.S(a)['activities']), 2, 'nada se perdió')
        a.evaluate('() => { window.__FAKE_FB__.opts.offline = false; }')
        a.click('#sy-ahora')
        self.esperar_estado(a, 'sincronizado', timeout=20000)
        self.assertIn('f1', self.docs(a, uid, 'tasks'))

    # ---------- cuentas distintas ----------
    def test_los_datos_de_cuentas_distintas_nunca_se_mezclan(self):
        a, uid1 = self.configurar_dispositivo_a()
        antes = self.fs(a)
        nube = self.nube_de(a)
        nube.pop('fake:session', None)
        c = self.abrir(None, nube=nube, hash_='?welcome#inicio')
        c.click('#wz [data-wz=signup]')
        self.llenar_registro(c, 'Beto Prueba', 'beto@example.com')
        c.wait_for_selector('#wzQ', timeout=20000)
        self.assertEqual(self.S(c)['subjects'], [])
        self.assertEqual(self.S(c)['progreso'], {})
        uid2 = self.fake(c, 'F.auth.currentUser.uid')
        self.assertNotEqual(uid1, uid2)
        self.elegir_carrera_en_asistente(c, 'Arquitectura')
        self.terminar_asistente(c)
        self.ir_cuenta(c)
        c.wait_for_selector('#sy-seccion')
        self.assertFalse(c.is_checked('#sy-beta'))
        c.check('#sy-beta')
        self.esperar_estado(c, 'sincronizado')
        fs = self.fs(c)
        for ruta, doc in antes.items():
            if ruta.startswith('users/%s/' % uid1) and '/userTools/' not in ruta and ruta.count('/') > 2:
                self.assertEqual(fs.get(ruta), doc, 'lo de la cuenta 1 no se tocó: ' + ruta)
        self.assertEqual(self.docs(c, uid2, 'subjects'), {}, 'la cuenta 2 no recibió las materias de la cuenta 1')
        self.assertEqual(c.errores, [])

    # ---------- diseño ----------
    def test_la_tarjeta_y_la_ventana_caben_en_un_celular(self):
        a = self.abrir(SEED, viewport={'width': 375, 'height': 800})
        self.cuenta(a)
        self.activar(a)
        ancho = a.evaluate('() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]')
        self.assertLessEqual(ancho[0], ancho[1] + 1)
        caja = a.locator('#sy-seccion').bounding_box()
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
