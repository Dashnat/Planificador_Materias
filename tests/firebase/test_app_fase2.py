"""Segunda fase de cuentas y pensums (app REAL + Firebase FALSO, sin red): selector único de carrera, «Cambiar contraseña» unificado, confirmación de
cierre de sesión, AVANCE POR CARRERA Y VERSIÓN DE PENSUM (con migración), Recursos UNPHU solo de consulta, limpieza de avisos internos y tarjetas
del pensum. Reutiliza la infraestructura de test_app_cuenta.py (servidor local, Playwright, SDK falso). Nada de esto toca Firebase real."""
import copy
import json
import re
import unittest

from tests.importer.harness import INDEX
from tests.importer.test_app_real import BKEY, KEY, SEED

import tests.firebase.test_app_cuenta as base

SEED_BASE = base.SEED_CON_DATOS
CLAVE = base.CLAVE
NUEVA = base.NUEVA


def biblioteca():
    """La biblioteca institucional tal como está en index.html (fuente de los valores esperados; no se copia ningún dato)."""
    with open(INDEX, encoding='utf-8') as f:
        h = f.read()
    i = h.index('const LIB_DATA=')
    j = h.index('\n', i)
    return json.loads(h[i + len('const LIB_DATA='):j].strip().rstrip(';'))


LIB = biblioteca()
CARRERAS = {c['id']: c['name'] for c in LIB['careers']}
PENSUMS = {p['id']: p for p in LIB['pensums']}


def pensum_de(cid):
    return next(p for p in LIB['pensums'] if p['careerId'] == cid)


def codigos(cid):
    return [a[0] for a in pensum_de(cid)['s']]


def etiqueta_esperada(p):
    m = re.search(r'(?:^|\D)(20\d{2}(?:-\d{1,2})?)(?!\d)', p['label'])
    return 'Pensum ' + m.group(1) if m else 'Pensum sin año'


def con_segunda_version_de_arquitectura(html):
    """Añade «Archivo 2026-1» a Arquitectura (la app real solo trae una versión por carrera) para probar versiones distintas de una misma carrera."""
    i = html.index('const LIB_DATA=')
    j = html.index('\n', i)
    datos = json.loads(html[i + len('const LIB_DATA='):j].strip().rstrip(';'))
    p1 = next(p for p in datos['pensums'] if p['id'] == 'pen-arq-1')
    p2 = copy.deepcopy(p1)
    p2.update(id='pen-arq-2', label='Archivo 2026-1', file='arquitectura_2026-1.pdf')
    p2['s'] = p2['s'][:-3] + [['ARQ-999', 'Taller nuevo', 3, 2, 2, [], [], 0, 12]]
    datos['pensums'].append(p2)
    return html[:i] + 'const LIB_DATA=' + json.dumps(datos, ensure_ascii=False, separators=(',', ':')) + ';' + html[j:]


@unittest.skipUnless(base.sync_playwright, 'Playwright no está disponible')
class Fase2(base.AppCuenta):
    # esta clase hereda la infraestructura, NO las pruebas de la primera fase (esas ya corren en test_app_cuenta.py)
    pass


for _n in [n for n in dir(base.AppCuenta) if n.startswith('test_')]:
    setattr(Fase2, _n, None)


class _Ayudas:
    """Ayudas comunes de la fase 2."""

    def aplicar(self, p, cid, pid=None, equivalencias=False):
        """Elige carrera y pensum en Mi cuenta y aplica el cambio. Devuelve el texto del diálogo de confirmación (o '' si no hubo)."""
        self.ir_cuenta(p)
        self.elegir_carrera(p, cid=cid)
        if pid:
            p.select_option('#acP', value=pid)
        elif not p.input_value('#acP'):
            ultimo = p.evaluate('() => [...document.querySelectorAll("#acP option")].filter(o => o.value).pop().value')
            p.select_option('#acP', value=ultimo)
        destino = p.input_value('#acP')
        p.click('#acGo')
        texto = ''
        if p.query_selector('#dMsg[open]'):
            texto = p.inner_text('#mBody')
            if equivalencias and p.query_selector('#eqOk'):
                p.check('#eqOk')
            p.click('#mFoot button:has-text("Cambiar pensum")')
        p.wait_for_function('([k, pid]) => { const d = JSON.parse(localStorage.getItem(k)); return d.settings.lib && d.settings.lib.p === pid; }', arg=[KEY, destino], timeout=8000)
        return texto

    def marcar(self, p, passed=(), plan=(), conv=(), fail=(), lit=None, off=None):
        """Deja el avance escrito en el almacenamiento (el mismo formato que escribe la app al marcar materias) y recarga la página."""
        e = self.estado(p)
        P = e['pensum']
        P['passed'], P['plan'], P['conv'], P['fail'] = list(passed), list(plan), list(conv), list(fail)
        P['lit'], P['off'] = dict(lit or {}), dict(off or {})
        p.evaluate('([k, v]) => localStorage.setItem(k, v)', [KEY, json.dumps(e)])
        self.recargar(p)

    def recargar(self, p):
        p.reload(wait_until='load')
        p.wait_for_function('window.UniTrackCloud!==undefined', timeout=30000)
        p.wait_for_timeout(150)

    def avance(self, p):
        P = self.estado(p)['pensum']
        return {k: P.get(k) for k in ('passed', 'plan', 'conv', 'fail', 'lit', 'off')}

    def avance_guardado(self, p, clave):
        e = self.estado(p)['progreso'][clave]
        return {k: e[k] for k in ('passed', 'plan', 'conv', 'fail', 'lit', 'off')}

    def avance_de_arq(self):
        c = codigos('car-arq')
        return dict(passed=c[0:6], plan=c[8:10], conv=[c[1]], fail=[c[12]], lit={c[0]: 'A'}, off={c[14]: 2})

    def vacio(self):
        return dict(passed=[], plan=[], conv=[], fail=[], lit={}, off={})

    def arrancar(self, **kw):
        kw.setdefault('seed', SEED_BASE)
        return self.abrir(**kw)


class Progreso(_Ayudas, Fase2):
    """El avance de cada carrera y de cada versión de pensum es independiente y se recupera EXACTAMENTE."""

    def _ciclo(self, destino):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        arq = self.avance_de_arq()
        self.marcar(p, **arq)
        self.assertEqual(self.avance(p), arq)
        self.aplicar(p, destino)
        self.assertEqual(self.estado(p)['settings']['lib']['c'], destino)
        self.assertEqual(self.avance(p), self.vacio(), 'una carrera nueva empieza en blanco: no hereda nada sola')
        self.assertEqual(self.avance_guardado(p, 'car-arq|pen-arq-1'), arq, 'el avance de Arquitectura queda guardado aparte')
        # algo propio en la otra carrera
        otro = codigos(destino)
        self.marcar(p, passed=otro[0:3], plan=[otro[5]])
        texto = self.aplicar(p, 'car-arq')
        self.assertIn('ya tenías avance guardado', texto, 'el diálogo avisa que se recupera lo guardado')
        self.assertEqual(self.avance(p), arq, 'vuelve EXACTAMENTE el avance de Arquitectura (aprobadas, plan, convalidadas, reprobadas, letras y semestre)')
        self.assertEqual(self.avance_guardado(p, '%s|%s' % (destino, pensum_de(destino)['id'])), dict(self.vacio(), passed=otro[0:3], plan=[otro[5]]))
        # recarga y cierre/reapertura
        self.recargar(p)
        self.assertEqual(self.avance(p), arq)
        p2 = p.context.new_page()
        p2.errores = []
        p2.on('pageerror', lambda e: p2.errores.append(str(e)))
        p.close()
        p2.goto(self.base + '#cuenta', wait_until='load')
        p2.wait_for_function('window.UniTrackCloud!==undefined', timeout=30000)
        self.assertEqual(self.avance(p2), arq, 'tras cerrar y reabrir UniTrack el avance sigue igual')
        # y la otra carrera también se recupera tal cual
        self.aplicar(p2, destino)
        self.assertEqual(self.avance(p2), dict(self.vacio(), passed=otro[0:3], plan=[otro[5]]))
        self.assertEqual(p2.errores, [])

    def test_a_arquitectura_medicina_arquitectura(self):
        self._ciclo('car-med')

    def test_b_arquitectura_ingenieria_civil_arquitectura(self):
        self._ciclo('car-civ')

    def test_c_versiones_del_pensum_son_independientes(self):
        p = self.arrancar(transformar_html=con_segunda_version_de_arquitectura)
        self.aplicar(p, 'car-arq', 'pen-arq-1')
        a24 = self.avance_de_arq()
        self.marcar(p, **a24)
        etiquetas = p.evaluate('() => [...document.querySelectorAll("#acP option")].filter(o => o.value).map(o => o.textContent)')
        self.assertEqual(etiquetas, ['Pensum 2024-1', 'Pensum 2026-1'])
        self.aplicar(p, 'car-arq', 'pen-arq-2')
        self.assertEqual(self.estado(p)['settings']['lib'], {'c': 'car-arq', 'p': 'pen-arq-2'})
        self.assertEqual(self.avance(p), self.vacio(), '2026-1 empieza en blanco aunque sea la misma carrera')
        c26 = [a[0] for a in PENSUMS['pen-arq-1']['s']][20:24]
        self.marcar(p, passed=c26)
        texto = self.aplicar(p, 'car-arq', 'pen-arq-1')
        self.assertIn('ya tenías avance guardado', texto)
        self.assertEqual(self.avance(p), a24, 'al volver a 2024-1 se recupera exactamente su avance')
        self.aplicar(p, 'car-arq', 'pen-arq-2')
        self.assertEqual(self.avance(p)['passed'], c26, 'y 2026-1 conserva el suyo')
        self.assertEqual(set(self.estado(p)['progreso']), {'car-arq|pen-arq-1', 'car-arq|pen-arq-2'})
        self.assertEqual(p.errores, [])

    def test_d_equivalencias_son_opcionales_y_no_borran_el_original(self):
        c_arq, c_med = codigos('car-arq'), set(codigos('car-med'))
        comunes = [c for c in c_arq if c in c_med]
        self.assertGreaterEqual(len(comunes), 3)
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        arq = dict(self.vacio(), passed=comunes[:3] + [c for c in c_arq if c not in c_med][:2])
        self.marcar(p, **arq)
        # sin aceptar la propuesta: Medicina empieza en blanco
        texto = self.aplicar(p, 'car-med')
        self.assertIn('Es opcional', texto)
        self.assertEqual(self.avance(p), self.vacio())
        self.aplicar(p, 'car-arq')
        self.assertEqual(self.avance(p), arq)
        # aceptándola: se reconocen SOLO las comunes, como convalidadas, y se anota de dónde vienen
        self.aplicar(p, 'car-med', equivalencias=True)
        e = self.estado(p)['pensum']
        self.assertEqual(sorted(e['passed']), sorted(comunes[:3]))
        self.assertEqual(sorted(e['conv']), sorted(comunes[:3]))
        self.assertEqual({k: v['c'] for k, v in e['eq'].items()}, {c: 'car-arq' for c in comunes[:3]}, 'el origen de cada equivalencia queda registrado')
        self.assertEqual(self.avance_guardado(p, 'car-arq|pen-arq-1'), arq, 'el historial original de Arquitectura no se modifica')
        p.evaluate("() => { location.hash = '#pensum'; }")
        p.wait_for_selector('#v-pensum .penm')
        self.assertIn('convalidadas a partir de tu avance en', p.inner_text('#v-pensum .penm').replace('\n', ' ') + ' ' + p.evaluate('() => document.querySelector("#v-pensum .penm").textContent'))
        # volver a Arquitectura: exactamente lo de antes, sin nada de Medicina
        self.aplicar(p, 'car-arq')
        self.assertEqual(self.avance(p), arq)
        self.assertEqual(p.errores, [])

    def test_e_usuario_sin_cuenta_firebase_no_toca_la_nube(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        self.marcar(p, **self.avance_de_arq())
        self.aplicar(p, 'car-med')
        self.aplicar(p, 'car-arq')
        self.assertEqual(p.sdk_pedido, [], 'sin cuenta no se pide el SDK de Firebase')
        self.assertIsNone(self.fake(p, 'F'))
        externas = [u for u in p.peticiones if not u.startswith('http://127.0.0.1') and 'fonts.' not in u]
        self.assertEqual(externas, [])
        self.assertEqual(self.claves(p) - base.CLAVES_DE_LA_APP, set())

    def test_f_usuario_con_cuenta_conserva_el_avance_y_no_sube_nada(self):
        p = self.arrancar()
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        self.aplicar(p, 'car-arq')
        arq = self.avance_de_arq()
        self.marcar(p, **arq)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        self.aplicar(p, 'car-med')
        self.aplicar(p, 'car-arq')
        self.assertEqual(self.avance(p), arq)
        fs = self.ls(p, 'fake:fs') or ''
        self.assertNotIn('progreso', fs, 'el avance por carrera es local: no se sube a Firestore')
        for c in arq['passed']:
            self.assertNotIn('"%s"' % c, fs, 'ninguna materia marcada viaja a la nube')
        perfil = self.perfil_nube(p)
        self.assertEqual(perfil['preferences']['carreraId'], 'car-arq', 'el perfil de la nube solo guarda la carrera y el pensum elegidos')
        self.assertEqual(self.fake(p, 'F.batchesOk'), 0, 'no hay sincronización automática')
        self.assertEqual(p.errores, [])

    def test_g_h_recarga_y_reapertura_con_cuenta(self):
        p = self.arrancar()
        self.registrar(p)
        self.aplicar(p, 'car-arq')
        arq = self.avance_de_arq()
        self.marcar(p, **arq)
        self.aplicar(p, 'car-civ')
        self.recargar(p)
        self.assertEqual(self.estado(p)['settings']['lib']['c'], 'car-civ')
        self.aplicar(p, 'car-arq')
        self.recargar(p)
        self.assertEqual(self.avance(p), arq)

    def test_i_migracion_desde_el_modelo_anterior_sin_perdida(self):
        # estado del modelo anterior: un pensum «vivo» (Arquitectura) y, en el historial, el de Medicina que se había dejado al cambiar
        q = self.arrancar()
        self.aplicar(q, 'car-arq')
        arq = self.avance_de_arq()
        self.marcar(q, **arq)
        arq_pensum = self.estado(q)['pensum']
        self.aplicar(q, 'car-med')
        med = codigos('car-med')
        self.marcar(q, passed=med[0:4], plan=[med[6]])
        med_pensum = self.estado(q)['pensum']
        viejo = self.estado(q)
        for k in ('progreso', 'progresoMig'):
            viejo.pop(k, None)
        viejo['pensum'] = arq_pensum
        viejo['settings']['lib'] = {'c': 'car-arq', 'p': 'pen-arq-1'}
        viejo['settings']['career'] = CARRERAS['car-arq']
        viejo['pensumHist'] = [{'id': 'h-med', 'at': 1000, 'reason': 'Cambio de pensum', 'name': med_pensum['name'], 'career': CARRERAS['car-med'], 'cr': 0, 'passed': 4,
                                'total': len(med_pensum['subjects']), 'snap': med_pensum}]
        antes = copy.deepcopy(viejo)
        p = self.abrir(seed=viejo)
        e = self.estado(p)
        self.assertEqual(set(e['progreso']), {'car-arq|pen-arq-1', 'car-med|pen-med-1'}, 'se crea el primer historial de cada combinación ya usada')
        self.assertEqual(e['progreso']['car-arq|pen-arq-1']['passed'], arq['passed'])
        self.assertEqual(e['progreso']['car-med|pen-med-1']['passed'], med[0:4], 'se rescata el avance de Medicina que estaba solo en el historial')
        self.assertEqual({e['progreso'][k]['origen'] for k in e['progreso']}, {'actual', 'historial'})
        # los datos originales siguen intactos
        for k in ('passed', 'plan', 'conv', 'fail', 'lit', 'off'):
            self.assertEqual(e['pensum'][k], antes['pensum'][k], k)
        self.assertEqual(e['pensumHist'][0]['snap']['passed'], med[0:4])
        self.assertEqual(len(e['pensumHist']), 1)
        self.assertEqual([m['id'] for m in e['subjects']], ['s1'])
        # copia de seguridad previa con los datos TAL COMO estaban (sin el avance por carrera)
        copias = json.loads(self.ls(p, BKEY) or '[]')
        previa = [c for c in copias if 'historial de avance por carrera' in c['label']]
        self.assertEqual(len(previa), 1)
        self.assertNotIn('progresoMig', json.loads(previa[0]['data'])['data'])
        # idempotente: recargar no duplica ni crea otra copia ni cambia nada
        antes_prog = json.dumps(e['progreso'], sort_keys=True)
        self.recargar(p)
        self.assertEqual(json.dumps(self.estado(p)['progreso'], sort_keys=True), antes_prog)
        self.assertEqual(len([c for c in json.loads(self.ls(p, BKEY) or '[]') if 'historial de avance por carrera' in c['label']]), 1)
        # y ahora pasar a Medicina recupera el avance que antes se perdía
        self.aplicar(p, 'car-med')
        self.assertEqual(self.avance(p)['passed'], med[0:4])
        self.aplicar(p, 'car-arq')
        self.assertEqual(self.avance(p), arq)
        self.assertEqual(p.errores, [])

    def test_i_migracion_se_puede_revertir(self):
        q = self.arrancar()
        self.aplicar(q, 'car-arq')
        self.marcar(q, **self.avance_de_arq())
        viejo = self.estado(q)
        for k in ('progreso', 'progresoMig'):
            viejo.pop(k, None)
        p = self.abrir(seed=viejo)
        self.assertEqual(set(self.estado(p)['progreso']), {'car-arq|pen-arq-1'})
        pensum_antes = self.estado(p)['pensum']
        p.click('#ctaProg summary')
        p.click('#ctaProgRev')
        p.wait_for_selector('#dMsg[open]')
        self.assertIn('no cambian', p.inner_text('#mBody'))
        p.click('#mFoot button:has-text("Deshacer migración")')
        p.wait_for_function('([k]) => Object.keys(JSON.parse(localStorage.getItem(k)).progreso).length === 0', arg=[KEY])
        e = self.estado(p)
        self.assertTrue(e['progresoMig']['revertida'])
        self.assertEqual(e['pensum'], pensum_antes, 'el pensum y su avance no se tocan')
        self.recargar(p)
        self.assertEqual(self.estado(p)['progreso'], {}, 'una migración revertida no se vuelve a hacer sola')
        # seguir usando la app: cambiar de carrera vuelve a guardar el avance
        self.aplicar(p, 'car-med')
        self.assertIn('car-arq|pen-arq-1', self.estado(p)['progreso'])

    def test_datos_de_progreso_corruptos_se_descartan_sin_romper_la_app(self):
        q = self.arrancar()
        self.aplicar(q, 'car-arq')
        e = self.estado(q)
        e['progreso'] = {'car-arq|pen-arq-1': {'c': 'car-arq', 'p': 'pen-arq-1', 'passed': 'no soy lista', 'at': 'x', 'lit': {'a': 'Z'}}, 'otra|clave': 5, 'mala': {'c': 1}, 'x|y': {'c': 'a', 'p': 'b'}}
        e['progresoMig'] = {'v': 1, 'at': 1, 'claves': 'no'}
        p = self.abrir(seed=e)
        prog = self.estado(p)['progreso']
        self.assertEqual(set(prog), {'car-arq|pen-arq-1'}, 'solo sobrevive lo que tiene forma válida')
        self.assertEqual(prog['car-arq|pen-arq-1']['passed'], [])
        self.assertEqual(prog['car-arq|pen-arq-1']['lit'], {})
        self.assertEqual(p.errores, [])

    def test_los_historiales_viejos_y_el_respaldo_siguen_funcionando(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        self.marcar(p, **self.avance_de_arq())
        self.aplicar(p, 'car-med')
        e = self.estado(p)
        self.assertTrue(e['pensumHist'], 'el historial de pensums de siempre se sigue llenando')
        self.assertTrue(any('pensum' in c['label'].lower() for c in json.loads(self.ls(p, BKEY) or '[]')))
        p.evaluate("() => { location.hash = '#pensum'; }")
        p.wait_for_selector('#v-pensum .penh')
        p.click('#v-pensum .penh summary')
        p.click('#v-pensum [data-phr]')
        p.wait_for_selector('#dMsg[open]')
        p.click('#mFoot button:has-text("Restaurar")')
        p.wait_for_function('([k]) => JSON.parse(localStorage.getItem(k)).settings.lib.c === "car-arq"', arg=[KEY])
        self.assertEqual(self.avance(p)['passed'], self.avance_de_arq()['passed'])
        self.assertEqual(p.errores, [])

    def test_exportar_e_importar_conserva_el_avance_por_carrera(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        arq = self.avance_de_arq()
        self.marcar(p, **arq)
        self.aplicar(p, 'car-med')
        exp = p.evaluate('() => JSON.stringify(window.UniTrackBridge.getExport())')
        datos = json.loads(exp)['data']
        self.assertEqual(set(datos['progreso']), {'car-arq|pen-arq-1', 'car-med|pen-med-1'})
        self.assertEqual(datos['progreso']['car-arq|pen-arq-1']['passed'], arq['passed'])
        self.assertNotIn('data:image', exp)


class Selector(_Ayudas, Fase2):
    """Un único componente: desplegable con búsqueda integrada."""

    def test_un_solo_control_y_se_alimenta_de_la_biblioteca(self):
        p = self.arrancar()
        self.assertEqual(p.locator('#acQ').count(), 0, 'ya no hay un buscador suelto')
        self.assertFalse(p.is_visible('#acCbQ'), 'cerrado, la búsqueda no se ve')
        self.assertEqual(p.get_attribute('#acCbBtn', 'aria-expanded'), 'false')
        self.assertEqual(p.get_attribute('#acCbBtn', 'aria-haspopup'), 'listbox')
        p.click('#acCbBtn')
        self.assertEqual(p.get_attribute('#acCbBtn', 'aria-expanded'), 'true')
        self.assertEqual(p.evaluate('() => document.activeElement.id'), 'acCbQ', 'el foco pasa al campo de búsqueda integrado')
        ops = p.evaluate("() => [...document.querySelectorAll('#acCbList [role=option]')].map(o => o.dataset.v)")
        self.assertEqual(sorted(ops), sorted(CARRERAS), 'muestra TODAS las carreras de la biblioteca institucional')
        self.assertGreaterEqual(p.locator('#acCbList .cb-g').count(), 2, 'agrupadas por facultad')
        self.assertEqual(p.errores, [])

    def test_filtra_mientras_se_escribe_resalta_y_avisa_si_no_hay_resultados(self):
        p = self.arrancar()
        p.click('#acCbBtn')
        p.fill('#acCbQ', 'ingenieria civil')  # sin tilde: igual encuentra «Ingeniería Civil»
        nombres = p.evaluate("() => [...document.querySelectorAll('#acCbList [role=option]')].map(o => o.innerText.trim())")
        self.assertEqual(nombres, ['Ingeniería Civil'])
        self.assertEqual(p.inner_text('#acCbList mark'), 'Ingeniería Civil')
        p.fill('#acCbQ', 'ingenier')
        self.assertGreater(p.locator('#acCbList [role=option]').count(), 1)
        p.fill('#acCbQ', 'zzzz')
        self.assertEqual(p.locator('#acCbList [role=option]').count(), 0)
        self.assertTrue(p.is_visible('#acCbVac'))
        self.assertIn('No encontramos carreras', p.inner_text('#acCbVac'))
        p.fill('#acCbQ', '')
        self.assertEqual(p.locator('#acCbList [role=option]').count(), len(CARRERAS))
        self.assertFalse(p.is_visible('#acCbVac'))

    def test_teclado_y_accesibilidad(self):
        p = self.arrancar()
        p.focus('#acCbBtn')
        p.keyboard.press('ArrowDown')
        self.assertEqual(p.get_attribute('#acCbBtn', 'aria-expanded'), 'true')
        self.assertEqual(p.get_attribute('#acCbQ', 'role'), 'combobox')
        activo = p.get_attribute('#acCbQ', 'aria-activedescendant')
        self.assertTrue(activo and p.locator('#' + activo).count() == 1, 'la opción activa se anuncia con aria-activedescendant')
        p.keyboard.press('ArrowDown')
        p.keyboard.press('ArrowDown')
        esperado = p.evaluate("() => document.querySelectorAll('#acCbList [role=option]')[2].dataset.v")
        p.keyboard.press('Enter')
        self.assertEqual(p.input_value('#acC'), esperado, 'Enter elige la opción activa')
        self.assertFalse(p.is_visible('#acCbPop'))
        self.assertEqual(p.evaluate('() => document.activeElement.id'), 'acCbBtn', 'el foco vuelve al campo')
        self.assertEqual(p.inner_text('#acCbV'), CARRERAS[esperado])
        # Escape cierra sin cambiar
        p.keyboard.press('Enter')
        p.wait_for_selector('#acCbPop', state='visible')
        p.keyboard.press('ArrowDown')
        p.keyboard.press('Escape')
        self.assertFalse(p.is_visible('#acCbPop'))
        self.assertEqual(p.input_value('#acC'), esperado)
        # Home/End y filtrado + Enter
        p.keyboard.press('ArrowDown')
        p.keyboard.type('derecho')
        p.keyboard.press('Enter')
        self.assertEqual(p.input_value('#acC'), 'car-der')
        # clic fuera cierra
        p.click('#acCbBtn')
        self.assertTrue(p.is_visible('#acCbPop'))
        p.click('#ctaN')
        self.assertFalse(p.is_visible('#acCbPop'))
        self.assertEqual(p.get_attribute('#acCbBtn', 'aria-labelledby'), 'acCl acCbV')

    def test_elegir_carrera_deja_elegida_la_unica_version_y_muestra_tarjetas(self):
        p = self.arrancar()
        self.elegir_carrera(p, cid='car-arq')
        self.assertEqual(p.input_value('#acP'), 'pen-arq-1')
        self.assertEqual(p.locator('#acInfo .pst').count(), 3)
        esperado = pensum_de('car-arq')
        cr = sum(a[2] for a in esperado['s'])
        per = len({a[8] for a in esperado['s']})
        numeros = p.evaluate("() => [...document.querySelectorAll('#acInfo .pst')].map(c => [c.querySelector('.pst-n').textContent, c.querySelector('.pst-l').textContent])")
        self.assertEqual(numeros, [[str(len(esperado['s'])), 'Materias'], [str(per), 'Períodos'], [str(cr), 'Créditos']])

    def test_en_movil_el_desplegable_cabe_y_se_desplaza(self):
        p = self.arrancar(viewport={'width': 375, 'height': 740})
        p.click('#acCbBtn')
        caja = p.query_selector('#acCbPop').bounding_box()
        self.assertGreaterEqual(caja['x'], 0)
        self.assertLessEqual(caja['x'] + caja['width'], 376)
        lista = p.evaluate("() => { const l = document.getElementById('acCbList'); return [l.scrollHeight, l.clientHeight, getComputedStyle(l).overflowY]; }")
        self.assertGreater(lista[0], lista[1], 'con muchas carreras la lista se desplaza')
        self.assertEqual(lista[2], 'auto')
        alto = p.evaluate("() => document.querySelector('#acCbList [role=option]').getBoundingClientRect().height")
        self.assertGreaterEqual(alto, 38, 'opciones tocables')
        self.assertLessEqual(p.evaluate('() => document.documentElement.scrollWidth'), 375)


class Contrasena(_Ayudas, Fase2):
    def test_un_solo_apartado_cambiar_contrasena(self):
        p = self.arrancar()
        self.registrar(p)
        self.assertEqual(p.locator('#cp-titulo').count(), 1)
        self.assertEqual(p.inner_text('#cp-titulo'), 'Cambiar contraseña')
        texto = p.inner_text('#v-cuenta')
        self.assertNotIn('Enviar enlace para restablecerla', texto, 'ya no hay dos acciones sueltas')
        self.assertEqual(p.locator('#cp-form input[type=password]').count(), 3)
        etiquetas = p.evaluate("() => [...document.querySelectorAll('#cp-form label')].map(l => l.textContent.replace(/\\s+/g, ' ').trim())")
        self.assertTrue(etiquetas[0].startswith('Contraseña actual'))
        self.assertTrue(etiquetas[1].startswith('Nueva contraseña'))
        self.assertTrue(etiquetas[2].startswith('Repetir nueva contraseña'))
        self.assertEqual(p.inner_text('#cp-guardar'), 'Guardar nueva contraseña')
        self.assertEqual(p.inner_text('#cp-olvido-abrir'), '¿Olvidaste tu contraseña?')
        # el enlace secundario está DEBAJO del formulario y dentro del mismo apartado
        y = p.evaluate("() => [document.getElementById('cp-form').getBoundingClientRect().bottom, document.getElementById('cp-olvido-abrir').getBoundingClientRect().top]")
        self.assertLessEqual(y[0], y[1])
        self.assertEqual(p.evaluate("() => document.getElementById('cp-olvido-abrir').closest('section').id || document.getElementById('cp-olvido-abrir').closest('section').getAttribute('aria-labelledby')"), 'cu-h-seg')

    def test_contrasena_debil_y_reautenticacion(self):
        p = self.arrancar()
        self.registrar(p)
        p.fill('#cp-actual', CLAVE); p.fill('#cp-nueva', 'abc'); p.fill('#cp-confirmar', 'abc')
        p.click('#cp-guardar')
        self.assertTrue(p.is_visible('#cp-nueva-e'), 'la contraseña débil se rechaza antes de llamar a Firebase')
        self.assertEqual(self.fake(p, 'F.reautenticadoEn'), 0)
        # Firebase exige reautenticar: se hace con la contraseña actual y el cambio sigue
        self.fake(p, 'F.opts.requiereLoginReciente = true')
        p.fill('#cp-nueva', NUEVA); p.fill('#cp-confirmar', NUEVA)
        p.click('#cp-guardar')
        p.wait_for_selector('#v-cuenta :text("Contraseña actualizada")', timeout=10000)
        self.assertGreater(self.fake(p, 'F.reautenticadoEn'), 0)
        for k in self.claves(p):
            v = self.ls(p, k) or ''
            self.assertNotIn(CLAVE, v, k); self.assertNotIn(NUEVA, v, k)
        self.assertEqual(p.errores, [])

    def test_olvide_mi_contrasena_confirma_el_correo_y_envia_el_enlace_oficial(self):
        p = self.arrancar()
        self.registrar(p, correo='ana@example.com')
        p.click('#cp-olvido-abrir')
        p.wait_for_selector('#cp-olvido')
        self.assertEqual(p.get_attribute('#cp-olvido-abrir', 'aria-expanded'), 'true')
        self.assertEqual(p.inner_text('#cp-olvido-correo'), 'ana@example.com')
        self.assertEqual(p.locator('#cp-olvido input').count(), 0, 'no pide contraseña')
        p.click('#cp-olvido-cancelar')
        self.assertEqual(p.locator('#cp-olvido').count(), 0)
        self.assertEqual(self.fake(p, 'F.resets.length'), 0, 'cancelar no envía nada')
        p.click('#cp-olvido-abrir')
        p.click('#cp-recuperar')
        p.wait_for_selector('#v-cuenta :text("Te enviamos un enlace")', timeout=10000)
        resets = self.fake(p, 'F.resets')
        self.assertEqual([r['email'] for r in resets], ['ana@example.com'])
        self.assertIn('correo no deseado', p.inner_text('#v-cuenta'))
        self.assertEqual(p.errores, [])

    def test_recuperar_desde_el_acceso_no_revela_si_el_correo_existe(self):
        p = self.arrancar()
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=entrar]')
        p.wait_for_selector('#dCuenta[open] #cu-correo')
        p.click('#dCuenta .cu-enlace:has-text("¿Olvidaste tu contraseña?")')
        p.fill('#cu-correo', 'noexiste@example.com')
        p.click('#dCuenta form button[type=submit]')
        p.wait_for_selector('#dCuenta :text("Si existe una cuenta")', timeout=10000)
        t = p.inner_text('#dCuenta').lower()
        self.assertNotIn('no existe', t)
        self.assertNotIn('no está registrado', t)


class CierreDeSesion(_Ayudas, Fase2):
    def test_cerrar_sesion_pide_confirmacion(self):
        p = self.arrancar()
        self.registrar(p)
        antes = self.estado(p)
        p.click('#cp-salir')
        p.wait_for_selector('#dMsg[open]')
        self.assertEqual(p.inner_text('#mTitle'), '¿Quieres cerrar tu sesión?')
        self.assertEqual(p.inner_text('#mBody'), 'Se cerrará tu sesión actual de UniTrack. Tu cuenta seguirá existiendo y podrás volver a entrar cuando quieras.')
        self.assertEqual(p.evaluate("() => [...document.querySelectorAll('#mFoot button')].map(b => b.textContent)"), ['Volver', 'Cerrar sesión'])
        self.assertIsNotNone(self.fake(p, 'F.auth.currentUser'), 'el botón no cierra la sesión por sí solo')
        # Volver no modifica nada
        p.click('#mFoot button:has-text("Volver")')
        self.assertFalse(p.query_selector('#dMsg[open]'))
        self.assertIsNotNone(self.fake(p, 'F.auth.currentUser'))
        self.assertTrue(p.is_visible('#cp-salir'))
        # Escape tampoco
        p.click('#cp-salir')
        p.wait_for_selector('#dMsg[open]')
        p.keyboard.press('Escape')
        self.assertIsNotNone(self.fake(p, 'F.auth.currentUser'))
        # confirmar: se cierra la sesión, los datos locales y la cuenta siguen
        p.click('#cp-salir')
        p.wait_for_selector('#dMsg[open]')
        p.click('#mFoot button:has-text("Cerrar sesión")')
        p.wait_for_selector('#cuentaNube [data-cu=entrar]', timeout=10000)
        self.assertIsNone(self.fake(p, 'F.auth.currentUser'))
        self.assertTrue(p.is_visible('#cuentaNube [data-cu=registro]'), 'muestra la pantalla de acceso')
        despues = self.estado(p)
        for k in ('subjects', 'activities', 'periods', 'pensum'):
            self.assertEqual(despues[k], antes[k], k)
        self.assertEqual(despues['settings']['name'], antes['settings']['name'], 'el perfil local sigue')
        usuarios = json.loads(self.ls(p, 'fake:users') or '{}') if self.ls(p, 'fake:users') else None
        self.entrar(p)  # la cuenta sigue existiendo
        self.assertEqual(p.errores, [])


class Recursos(_Ayudas, Fase2):
    def _abrir_carrera(self, p, texto):
        p.evaluate("() => { location.hash = '#ayuda'; }")
        p.wait_for_selector('#hQ')
        p.fill('#hQ', texto)
        p.wait_for_selector('#v-ayuda .libv', timeout=5000)

    def test_recursos_solo_consulta_y_no_cambia_nada(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        self.marcar(p, **self.avance_de_arq())
        antes = self.estado(p)
        self._abrir_carrera(p, 'Doctor en Medicina')
        html = p.inner_html('#v-ayuda')
        self.assertEqual(p.locator('#v-ayuda [data-lu]').count(), 0)
        self.assertNotIn('Usar como mi pensum', html)
        self.assertNotIn('Es el tuyo', p.inner_text('#v-ayuda'), 'Medicina no es la carrera activa')
        # consulta completa: facultad, versión, tarjetas, períodos, materias, créditos y requisitos
        self.assertEqual(p.locator('#v-ayuda .libv .pst').count(), 3 * p.locator('#v-ayuda .libv').count(), 'tres tarjetas por cada versión de pensum')
        self.assertGreaterEqual(p.locator('#v-ayuda .libv details.libper').count(), 1)
        p.click('#v-ayuda .libv details.libper summary')
        t = p.inner_text('#v-ayuda .libv')
        self.assertIn('cr.', t)
        self.assertIn('Pensum 2024-1', t)
        self.assertIn('Mi cuenta', p.inner_text('#v-ayuda'))
        self.assertEqual(p.get_attribute('#v-ayuda a[href="#cuenta"]', 'href'), '#cuenta')
        # mirar la biblioteca no toca el perfil ni el avance
        despues = self.estado(p)
        for k in ('settings', 'pensum', 'progreso', 'pensumHist', 'subjects'):
            self.assertEqual(despues[k], antes[k], k)
        self.assertEqual(p.errores, [])

    def test_recursos_marca_la_carrera_activa_sin_ofrecer_cambiarla(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        self._abrir_carrera(p, 'Arquitectura y Urbanismo')
        self.assertIn('Es el tuyo', p.inner_text('#v-ayuda'))
        self.assertEqual(p.locator('#v-ayuda .libv button.pri').count(), 0)

    def test_pensum_sin_pensum_envia_a_mi_cuenta(self):
        p = self.arrancar(hash_='#pensum')
        p.wait_for_selector('#penIrCuenta')
        self.assertEqual(p.locator('#v-pensum #acC').count(), 0, 'el selector académico vive solo en Mi cuenta')
        p.click('#penIrCuenta')
        p.wait_for_selector('#ctaHead')
        self.assertEqual(p.locator('#acCbBtn').count(), 1)

    def test_el_selector_academico_existe_solo_en_mi_cuenta(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        for ruta in ('inicio', 'calendario', 'horario', 'periodos', 'materias', 'notas', 'asistencia', 'pensum', 'actividades', 'estudio', 'ayuda', 'configuracion'):
            p.evaluate("(r) => { location.hash = '#' + r; }", ruta)
            p.wait_for_selector('#v-' + ruta)
            self.assertEqual(p.locator('#acGo').count(), 0, ruta)
            self.assertEqual(p.locator('#acCbBtn').count(), 0, ruta)


class PresentacionDePensums(_Ayudas, Fase2):
    PROHIBIDO = ('pendiente de revisión', 'pendientes de revisión', 'Pendiente de revisión', 'Extraído', 'extraído', 'extraída', 'de un PDF', 'no está verificado', 'Compáralo', 'Confirma el pensum',
                 'Confirma siempre', 'Confirma tu versión', 'documentos oficiales')

    def test_etiquetas_claras_para_todas_las_carreras(self):
        p = self.arrancar()
        for cid, nombre in CARRERAS.items():
            self.elegir_carrera(p, cid=cid)
            sel = p.evaluate("() => { const s = document.getElementById('acP'); return [...s.options].filter(o => o.value).map(o => [o.value, o.textContent]); }")
            self.assertEqual(len(sel), 1, nombre)
            self.assertEqual(sel[0][1], etiqueta_esperada(PENSUMS[sel[0][0]]), nombre)
            self.assertNotIn('pendiente', sel[0][1].lower())
        # nunca se inventa un año
        sin_anio = [c for c, n in CARRERAS.items() if etiqueta_esperada(pensum_de(c)) == 'Pensum sin año']
        self.assertTrue(sin_anio)
        self.elegir_carrera(p, cid=sin_anio[0])
        self.assertEqual(p.evaluate("() => document.getElementById('acP').selectedOptions[0].textContent"), 'Pensum sin año')

    def test_ningun_aviso_interno_en_la_interfaz_del_estudiante(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        for ruta in ('cuenta', 'pensum', 'ayuda'):
            p.evaluate("(r) => { location.hash = '#' + r; }", ruta)
            p.wait_for_selector('#v-' + ruta)
            if ruta == 'pensum':
                p.click('#v-pensum details.penm summary')
            if ruta == 'ayuda':
                p.fill('#hQ', 'Arquitectura y Urbanismo')
                p.wait_for_selector('#v-ayuda .libv')
            t = p.inner_text('#v-' + ruta) + ' ' + p.evaluate("(r) => document.getElementById('v-' + r).textContent", ruta)
            for frag in self.PROHIBIDO:
                self.assertNotIn(frag, t, '%s contiene «%s»' % (ruta, frag))
            # la palabra «pendiente» no aparece en lo que describe pensums (en otras partes de la app, p. ej. «tareas pendientes», es otra cosa)
            zonas = {'cuenta': '#acInfo, #acP', 'pensum': '#v-pensum .penm', 'ayuda': '#v-ayuda .libv'}
            for z in p.query_selector_all(zonas[ruta]):
                self.assertNotIn('pendiente', (z.inner_text() + ' ' + (z.text_content() or '')).lower(), ruta)
        # el asistente de bienvenida tampoco
        q = self.abrir(None, hash_='?welcome#inicio')
        q.wait_for_selector('#wz [data-wz=local]')
        q.click('#wz [data-wz=local]')
        q.fill('#wzName', 'Ana') if q.query_selector('#wzName') else None
        for _ in range(3):
            siguiente = q.query_selector('#wz [data-wz=next]')
            if siguiente and siguiente.is_enabled():
                siguiente.click()
        if q.query_selector('#wzQ'):
            q.fill('#wzQ', 'Arquitectura')
            q.click('#wz [data-wz=car]')
            q.click('#wz [data-wz=next]')
        if q.query_selector('#wz [data-wz=pen]'):
            t = q.inner_text('#wz')
            for frag in self.PROHIBIDO:
                self.assertNotIn(frag, t, 'asistente: ' + frag)

    def test_los_metadatos_internos_de_revision_se_conservan(self):
        p = self.arrancar()
        info = p.evaluate('() => window.__libReport')
        self.assertEqual(info['pending'], info['pensums'], 'ningún pensum se declara verificado sin comprobarlo')
        self.assertEqual(info['errors'], [])
        # el pensum personal conserva su origen y su estado de revisión
        self.aplicar(p, 'car-arq')
        meta = self.estado(p)['pensum']['meta']
        self.assertEqual((meta['src'], meta['review']), ('biblioteca', 'pendiente'))
        for p_ in LIB['pensums']:
            self.assertTrue(p_['status'] and p_['file'] and p_['label'], 'los datos de la biblioteca (estado, archivo, observaciones) siguen completos: ' + p_['id'])
        self.assertEqual({p_['status'] for p_ in LIB['pensums']}, {'extraido'})

    def test_tarjetas_de_estadisticas_en_escritorio_y_movil(self):
        for vp, columnas in (({'width': 1100, 'height': 800}, 3), ({'width': 360, 'height': 740}, 3)):
            p = self.arrancar(viewport=vp)
            self.aplicar(p, 'car-arq')
            p.wait_for_selector('#acInfo .pst')
            cajas = p.evaluate("() => [...document.querySelectorAll('#acInfo .pst')].map(c => { const r = c.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")
            self.assertEqual(len(cajas), columnas)
            self.assertEqual(len({round(c[1]) for c in cajas}), 1, 'las tres tarjetas van alineadas en horizontal')
            self.assertLessEqual(max(c[2] for c in cajas), vp['width'])
            self.assertEqual(p.locator('#acInfo .pst svg').count(), 3, 'icono discreto en cada tarjeta')
            tam = p.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#acInfo .pst-n')).fontSize)")
            self.assertGreaterEqual(tam, 22, 'números grandes')
            self.assertLessEqual(p.evaluate('() => document.documentElement.scrollWidth'), vp['width'])
            self.assertNotIn('materias ·', p.inner_text('#acInfo'), 'ya no es una línea pequeña')

    def test_creditos_manuales_solo_si_el_pensum_no_los_trae(self):
        p = self.arrancar()
        self.assertEqual(p.locator('[data-num=totCr]').count(), 1, 'sin pensum: se pueden introducir a mano')
        self.aplicar(p, 'car-arq')
        self.assertEqual(p.locator('[data-num=totCr]').count(), 0, 'el pensum ya trae los créditos: no se duplica')
        # un pensum propio sin créditos (p. ej. PDF) los vuelve a pedir
        e = self.estado(p)
        for s in e['pensum']['subjects']:
            s['cr'] = 0
        e['pensum']['lib'] = None
        p.evaluate('([k, v]) => localStorage.setItem(k, v)', [KEY, json.dumps(e)])
        self.recargar(p)
        self.assertEqual(p.locator('[data-num=totCr]').count(), 1)


class Compatibilidad(_Ayudas, Fase2):
    def test_todas_las_secciones_cargan_sin_errores_con_avance_por_carrera(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        self.marcar(p, **self.avance_de_arq())
        self.aplicar(p, 'car-civ')
        for ruta in ('inicio', 'calendario', 'horario', 'periodos', 'materias', 'notas', 'asistencia', 'pensum', 'actividades', 'estudio', 'ayuda', 'cuenta', 'configuracion'):
            p.evaluate("(r) => { location.hash = '#' + r; }", ruta)
            p.wait_for_selector('#v-' + ruta)
            p.wait_for_timeout(120)
        self.assertEqual(p.errores, [])
        # las claves de almacenamiento no cambiaron
        self.assertEqual(self.claves(p) - base.CLAVES_DE_LA_APP, set())

    def test_el_avance_se_calcula_con_el_pensum_activo(self):
        p = self.arrancar()
        self.aplicar(p, 'car-arq')
        c = codigos('car-arq')
        self.marcar(p, passed=c[0:5])
        p.evaluate("() => { location.hash = '#pensum'; }")
        p.wait_for_selector('#v-pensum')
        t1 = p.inner_text('#v-pensum')
        self.aplicar(p, 'car-med')
        p.evaluate("() => { location.hash = '#pensum'; }")
        p.wait_for_selector('#v-pensum')
        t2 = p.inner_text('#v-pensum')
        self.assertNotEqual(t1, t2)
        self.aplicar(p, 'car-arq')
        p.evaluate("() => { location.hash = '#pensum'; }")
        p.wait_for_selector('#v-pensum')
        self.assertEqual(p.inner_text('#v-pensum').split('Historial de pensums')[0], t1.split('Historial de pensums')[0], 'al volver a la carrera, el avance mostrado es exactamente el de antes')


AVISO_NO = 'Debes marcar esta opción si deseas reconocer las materias coincidentes como convalidadas en tu nueva carrera. Si no la marcas, las equivalencias no se aplicarán.'
AVISO_SI = '¡Perfecto! Se reconocerán las materias coincidentes como convalidadas en tu nueva carrera.'
NOTA_SPAM = 'Importante: después de solicitar el enlace de recuperación, revisa también tu carpeta de spam o correo no deseado. En ocasiones, los mensajes automáticos de Firebase pueden llegar allí.'


class MejorasDeUso(_Ayudas, Fase2):
    """Casilla de equivalencias bien visible y nota sobre la carpeta de spam."""

    def _abrir_dialogo(self, p):
        """Arquitectura con materias que también existen en Medicina → diálogo de cambio con propuesta de equivalencias."""
        c_arq, c_med = codigos('car-arq'), set(codigos('car-med'))
        comunes = [c for c in c_arq if c in c_med][:3]
        arq = dict(self.vacio(), passed=comunes + [c for c in c_arq if c not in c_med][:2])
        self.aplicar(p, 'car-arq')
        self.marcar(p, **arq)
        self.ir_cuenta(p)
        self.elegir_carrera(p, cid='car-med')
        p.click('#acGo')
        p.wait_for_selector('#dMsg[open] #eqOk')
        return arq, comunes

    def test_la_casilla_es_grande_esta_desmarcada_y_el_aviso_esta_en_rojo(self):
        p = self.arrancar()
        arq, comunes = self._abrir_dialogo(p)
        self.assertFalse(p.is_checked('#eqOk'), 'nace desmarcada')
        caja = p.locator('#eqOk').bounding_box()
        fila = p.locator('label.eqf').bounding_box()
        self.assertGreaterEqual(caja['width'], 24)
        self.assertGreaterEqual(caja['height'], 24)
        self.assertGreaterEqual(fila['height'], 56, 'la fila entera es un objetivo táctil amplio')
        self.assertEqual(p.inner_text('#eqMsg').strip(), AVISO_NO)
        self.assertIn('eqm-no', p.get_attribute('#eqMsg', 'class'))
        self.assertEqual(p.evaluate('() => getComputedStyle(document.getElementById("eqMsg")).color'), p.evaluate('() => { const t = document.createElement("i"); t.style.color = "var(--red)"; document.body.append(t); const c = getComputedStyle(t).color; t.remove(); return c; }'), 'el aviso usa el rojo de la interfaz')
        # accesibilidad: el texto está asociado a la casilla y el aviso la describe
        self.assertEqual(p.get_attribute('label.eqf', 'for'), 'eqOk')
        self.assertEqual(p.get_attribute('#eqOk', 'aria-describedby'), 'eqMsg')
        self.assertEqual(p.get_attribute('#eqMsg', 'aria-live'), 'polite')
        self.assertEqual(p.locator('#eqOk').evaluate('e => e.labels.length'), 1)
        self.assertEqual(p.errores, [])

    def test_clic_en_cualquier_parte_de_la_fila_marca_y_desmarca_sin_dobles_cambios(self):
        p = self.arrancar()
        self._abrir_dialogo(p)
        p.evaluate('() => { window.__cambios = 0; document.getElementById("eqOk").addEventListener("change", () => window.__cambios++); }')
        fila = p.locator('label.eqf').bounding_box()
        # clic en el texto
        p.click('.eqt')
        self.assertTrue(p.is_checked('#eqOk'))
        self.assertEqual(p.inner_text('#eqMsg').strip(), AVISO_SI)
        self.assertIn('eqm-si', p.get_attribute('#eqMsg', 'class'))
        self.assertNotIn('eqm-no', p.get_attribute('#eqMsg', 'class'))
        # clic en el borde de la fila (lejos de la casilla y del texto)
        p.mouse.click(fila['x'] + fila['width'] - 6, fila['y'] + fila['height'] - 6)
        self.assertFalse(p.is_checked('#eqOk'))
        self.assertEqual(p.inner_text('#eqMsg').strip(), AVISO_NO)
        # clic en la casilla misma
        p.click('#eqOk')
        self.assertTrue(p.is_checked('#eqOk'))
        self.assertEqual(p.inner_text('#eqMsg').strip(), AVISO_SI)
        p.click('#eqOk')
        self.assertFalse(p.is_checked('#eqOk'))
        self.assertEqual(p.evaluate('() => window.__cambios'), 4, 'cada clic produce exactamente un cambio')
        # teclado: Espacio con el foco en la casilla
        p.focus('#eqOk')
        p.keyboard.press('Space')
        self.assertTrue(p.is_checked('#eqOk'))
        self.assertEqual(p.evaluate('() => window.__cambios'), 5)
        self.assertEqual(p.errores, [])

    def test_aceptar_aplica_las_equivalencias_una_sola_vez_y_el_original_no_cambia(self):
        p = self.arrancar()
        arq, comunes = self._abrir_dialogo(p)
        p.click('.eqt')
        p.click('#mFoot button:has-text("Cambiar pensum")')
        p.wait_for_function('([k]) => { const d = JSON.parse(localStorage.getItem(k)); return d.settings.lib && d.settings.lib.c === "car-med"; }', arg=[KEY], timeout=8000)
        e = self.estado(p)['pensum']
        self.assertEqual(sorted(e['passed']), sorted(comunes))
        self.assertEqual(sorted(e['conv']), sorted(comunes), 'no se duplican')
        self.assertEqual(len(e['passed']), len(set(e['passed'])))
        self.assertEqual(sorted(e['eq']), sorted(comunes))
        self.assertEqual(self.avance_guardado(p, 'car-arq|pen-arq-1'), arq, 'el progreso original de Arquitectura sigue intacto')
        # volver a Arquitectura y a Medicina no duplica nada
        self.aplicar(p, 'car-arq')
        self.assertEqual(self.avance(p), arq)
        self.aplicar(p, 'car-med')
        e2 = self.estado(p)['pensum']
        self.assertEqual(sorted(e2['passed']), sorted(comunes))
        self.assertEqual(len(e2['conv']), len(comunes))
        self.assertEqual(p.errores, [])

    def test_no_aceptar_tambien_cambia_de_carrera_y_conserva_todo(self):
        p = self.arrancar()
        arq, comunes = self._abrir_dialogo(p)
        self.assertFalse(p.is_checked('#eqOk'))
        p.click('#mFoot button:has-text("Cambiar pensum")')
        p.wait_for_function('([k]) => { const d = JSON.parse(localStorage.getItem(k)); return d.settings.lib && d.settings.lib.c === "car-med"; }', arg=[KEY], timeout=8000)
        self.assertEqual(self.avance(p), self.vacio(), 'sin marcar, no se aplica ninguna equivalencia')
        self.assertEqual(self.estado(p)['pensum'].get('eq') or {}, {})
        self.assertEqual(self.avance_guardado(p, 'car-arq|pen-arq-1'), arq)
        # la copia de seguridad previa al cambio existe
        respaldos = json.loads(self.ls(p, 'planificador-universitario:respaldos') or '[]')
        self.assertTrue(any(arq['passed'][0] in json.dumps(r) for r in respaldos), 'hay una copia de seguridad con el avance de antes del cambio')
        self.assertEqual(p.errores, [])

    def test_cancelar_no_cambia_nada(self):
        p = self.arrancar()
        arq, comunes = self._abrir_dialogo(p)
        p.click('.eqt')
        p.click('#mFoot button:has-text("Cancelar")')
        self.assertEqual(self.estado(p)['settings']['lib']['c'], 'car-arq')
        self.assertEqual(self.avance(p), arq)
        self.assertEqual(self.estado(p)['pensum'].get('eq') or {}, {})

    def test_la_casilla_es_comoda_en_movil(self):
        p = self.arrancar(viewport={'width': 375, 'height': 800})
        self._abrir_dialogo(p)
        caja = p.locator('label.eqf').bounding_box()
        self.assertLessEqual(caja['x'] + caja['width'], 375)
        self.assertGreaterEqual(caja['height'], 56)
        self.assertGreaterEqual(p.locator('#eqOk').bounding_box()['width'], 24)
        p.click('label.eqf')
        self.assertTrue(p.is_checked('#eqOk'))
        self.assertEqual(p.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'), True)

    def test_la_nota_sobre_spam_esta_junto_a_olvidaste_tu_contrasena_y_no_afecta_al_envio(self):
        p = self.arrancar()
        self.registrar(p, correo='ana@example.com')
        nota = p.locator('#cp-olvido-nota')
        self.assertEqual(nota.count(), 1)
        self.assertEqual(' '.join(nota.inner_text().split()).replace('i ', '', 1), NOTA_SPAM)
        self.assertTrue(p.evaluate('() => { const a = document.getElementById("cp-olvido-abrir"), n = document.getElementById("cp-olvido-nota"); return a.parentElement.nextElementSibling === n; }'), 'la nota va inmediatamente debajo de la opción')
        self.assertEqual(self.fake(p, 'F.resets.length'), 0, 'mostrar la nota no envía nada')
        # no compite con el botón principal: más pequeña y de color atenuado
        tam = p.evaluate('() => [parseFloat(getComputedStyle(document.getElementById("cp-olvido-nota")).fontSize), parseFloat(getComputedStyle(document.getElementById("cp-guardar")).fontSize)]')
        self.assertLess(tam[0], tam[1])
        p.click('#cp-olvido-abrir')
        p.click('#cp-recuperar')
        p.wait_for_selector('#v-cuenta :text("Te enviamos un enlace")', timeout=10000)
        self.assertEqual([r['email'] for r in self.fake(p, 'F.resets')], ['ana@example.com'], 'sigue enviando un único correo')
        self.assertEqual(p.locator('#cp-olvido-nota').count(), 1)
        self.assertEqual(p.errores, [])

    def test_la_nota_sobre_spam_se_ve_bien_en_movil(self):
        p = self.arrancar(viewport={'width': 375, 'height': 800})
        self.registrar(p, correo='ana@example.com')
        p.locator('#cp-olvido-nota').scroll_into_view_if_needed()
        caja = p.locator('#cp-olvido-nota').bounding_box()
        self.assertGreaterEqual(caja['x'], 0)
        self.assertLessEqual(caja['x'] + caja['width'], 375)
        self.assertTrue(p.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'))


if __name__ == '__main__':
    unittest.main()
