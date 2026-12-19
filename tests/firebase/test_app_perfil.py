"""Perfil sincronizado entre dispositivos (app REAL + Firebase FALSO, sin red): nombre y foto de la cuenta. La foto vive dentro del perfil de Firestore
(sin Storage ni plan de pago). Cada «dispositivo» es un contexto de navegador propio; el cambio de OTRO dispositivo se simula con
__FAKE_FB__.simularRemoto (escribe en la nube falsa y avisa a los oyentes), y las reglas que se aplican son las reales de firestore.rules.
Reutiliza la infraestructura de test_app_cuenta.py. Nada de esto toca Firebase real."""
import base64
import json
import os
import struct
import unittest
import zlib

from tests.importer.test_app_real import KEY

import tests.firebase.test_app_cuenta as base

SEED = base.SEED_CON_DATOS
FOTO = base.FOTO
CLAVE = base.CLAVE


def png(w, h, ruido=False):
    """PNG válido (RGB). Con `ruido` es incompresible: sirve para comprobar que una foto grande se reduce hasta caber."""
    def trozo(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    if ruido:
        filas = b''.join(b'\x00' + os.urandom(w * 3) for _ in range(h))
    else:
        filas = b''.join(b'\x00' + bytes(v for x in range(w) for v in (x * 255 // w, y * 255 // h, 128)) for y in range(h))
    return b'\x89PNG\r\n\x1a\n' + trozo(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + trozo(b'IDAT', zlib.compress(filas, 6)) + trozo(b'IEND', b'')


def archivo(nombre, tipo, datos):
    return {'name': nombre, 'mimeType': tipo, 'buffer': datos}


@unittest.skipUnless(base.sync_playwright, 'Playwright no está disponible')
class PerfilBase(base.AppCuenta):
    pass


for _n in [n for n in dir(base.AppCuenta) if n.startswith('test_')]:
    setattr(PerfilBase, _n, None)


class PerfilNube(PerfilBase):
    # ---------- ayudas ----------
    def cuenta(self, p):
        self.registrar(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        self.assertEqual(p.locator('#ctaFotoBox').count(), 1)
        return self.uid(p)

    def uid(self, p):
        return self.fake(p, 'F.auth.currentUser.uid')

    def segundo_dispositivo(self, p1, viewport=None, seed=None):
        """Otro navegador con la copia de la nube falsa de p1 (la misma cuenta), que inicia sesión."""
        p2 = self.abrir(seed if seed is not None else SEED, nube=self.nube_de(p1), viewport=viewport)
        self.entrar(p2)
        p2.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        return p2

    def perfil(self, p):
        return self.perfil_nube(p)

    def subir(self, p, f, guardar=True):
        p.set_input_files('#ctaFile', f)
        if guardar:
            p.wait_for_selector('#dMsg[open] .foto-prev', timeout=10000)
            p.click('#mFoot button:has-text("Guardar en mi cuenta")')
            p.wait_for_selector('#ctaMsg:not([hidden]):has-text("Foto actualizada en tu cuenta")', timeout=10000)

    def src_avatar(self, p):
        return p.evaluate("() => { const i = document.querySelector('#ctaHead img.av-img'); return i ? i.getAttribute('src') : null; }")

    def remoto(self, p, cambios):
        p.evaluate('([ruta, c]) => { const f = window.__FAKE_FB__; f.simularRemoto(ruta, c); }', ['users/' + self.uid(p), cambios])

    # ---------- nombre ----------
    def test_nombre_cambiado_en_la_computadora_aparece_en_el_celular(self):
        p1 = self.abrir(SEED)
        self.cuenta(p1)
        p1.fill('#ctaNombre', 'Ana María Torres')
        p1.click('#ctaNG')
        p1.wait_for_selector('#ctaMsg:not([hidden]):has-text("Nombre actualizado")', timeout=10000)
        self.assertEqual(self.perfil(p1)['displayName'], 'Ana María Torres')
        # el celular tenía un nombre viejo guardado
        viejo = dict(SEED, settings=dict(SEED['settings'], name='Nombre Antiguo'))
        p2 = self.segundo_dispositivo(p1, viewport={'width': 375, 'height': 800}, seed=viejo)
        p2.wait_for_function('() => document.getElementById("ctaN") && document.getElementById("ctaN").textContent === "Ana María Torres"', timeout=10000)
        self.assertEqual(p2.input_value('#ctaNombre'), 'Ana María Torres')
        self.assertEqual(self.estado(p2)['settings']['name'], 'Ana María Torres', 'el perfil local se actualiza con el central')
        self.assertEqual(self.estado(p2)['subjects'][0]['name'], 'Diseño I', 'los datos académicos locales no se tocan')
        self.assertEqual(p1.errores + p2.errores, [])

    def test_cambio_de_nombre_en_otra_sesion_llega_en_vivo_sin_pisar_lo_que_escribo(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.remoto(p, {'displayName': 'Nombre Remoto'})
        p.wait_for_function('() => document.getElementById("ctaN").textContent === "Nombre Remoto"', timeout=10000)
        self.assertEqual(p.input_value('#ctaNombre'), 'Nombre Remoto')
        self.assertEqual(self.estado(p)['settings']['name'], 'Nombre Remoto')
        # si estoy escribiendo, no me borran el borrador
        p.click('#ctaNombre'); p.fill('#ctaNombre', 'Borrador a medias')
        self.remoto(p, {'displayName': 'Otro Remoto'})
        p.wait_for_function('() => document.getElementById("ctaN").textContent === "Otro Remoto"', timeout=10000)
        self.assertEqual(p.input_value('#ctaNombre'), 'Borrador a medias')
        self.assertEqual(p.errores, [])

    def test_un_nombre_vacio_remoto_no_pisa_el_nombre(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        nombre = self.estado(p)['settings']['name']
        self.remoto(p, {'displayName': ''})
        p.wait_for_timeout(300)
        self.assertEqual(self.estado(p)['settings']['name'], nombre)
        self.assertNotEqual(p.inner_text('#ctaN').strip(), '')

    # ---------- foto ----------
    def test_foto_subida_en_la_computadora_se_ve_en_el_celular(self):
        p1 = self.abrir(SEED)
        self.cuenta(p1)
        self.assertIn('aparece en todos tus dispositivos', p1.inner_text('#ctaFotoBox'))
        self.subir(p1, archivo('yo.png', 'image/png', png(800, 600)))
        src = self.src_avatar(p1)
        self.assertRegex(src or '', r'^data:image/(webp|jpeg);base64,')
        ph = self.perfil(p1)['photo']
        self.assertLessEqual(ph['w'], 512); self.assertLessEqual(ph['h'], 512)
        self.assertLessEqual(len(ph['data']), 120000)
        self.assertIn(ph['type'], ('image/webp', 'image/jpeg'))
        self.assertEqual(src, 'data:%s;base64,%s' % (ph['type'], ph['data']))
        self.assertIsNone(self.ls(p1, FOTO), 'la foto de la cuenta no se mezcla con la foto local del dispositivo')
        p2 = self.segundo_dispositivo(p1, viewport={'width': 375, 'height': 800})
        p2.wait_for_selector('#ctaHead img.av-img', timeout=10000)
        self.assertEqual(self.src_avatar(p2), src, 'el celular muestra exactamente la misma foto')
        self.assertEqual(p1.errores + p2.errores, [])

    def test_foto_grande_y_con_mucho_detalle_se_reduce_hasta_caber(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.subir(p, archivo('grande.png', 'image/png', png(1100, 1100, ruido=True)))
        ph = self.perfil(p)['photo']
        self.assertLessEqual(len(ph['data']), 120000)
        self.assertLessEqual(ph['w'], 512)
        self.assertEqual(ph['w'], ph['h'])
        self.assertEqual(p.errores, [])

    def test_archivos_no_compatibles_se_rechazan_sin_tocar_la_cuenta(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        antes = self.perfil(p).get('photo')
        for nombre, tipo, datos in (('a.gif', 'image/gif', b'GIF89a'), ('a.txt', 'text/plain', b'hola'), ('a.svg', 'image/svg+xml', b'<svg xmlns="http://www.w3.org/2000/svg"/>')):
            p.set_input_files('#ctaFile', archivo(nombre, tipo, datos))
            p.wait_for_selector('#ctaMsg:not([hidden]):has-text("JPG, PNG o WebP")', timeout=10000)
            self.assertEqual(p.locator('#dMsg[open]').count(), 0, 'no hay vista previa de un archivo no compatible')
        # imagen dañada con tipo válido
        p.set_input_files('#ctaFile', archivo('rota.png', 'image/png', b'no es una imagen'))
        p.wait_for_selector('#ctaMsg:not([hidden]):has-text("No se pudo leer")', timeout=10000)
        self.assertEqual(self.perfil(p).get('photo'), antes)
        self.assertEqual(p.locator('#ctaFotoBox[aria-busy=true]').count(), 0, 'el estado de carga se libera tras el error')

    def test_cancelar_la_vista_previa_no_guarda_nada(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        p.set_input_files('#ctaFile', archivo('yo.png', 'image/png', png(300, 300)))
        p.wait_for_selector('#dMsg[open] .foto-prev', timeout=10000)
        p.click('#mFoot button:has-text("Cancelar")')
        p.wait_for_timeout(200)
        self.assertIsNone(self.perfil(p).get('photo'))
        self.assertEqual(p.locator('#ctaHead img.av-img').count(), 0)

    def test_cambiar_varias_veces_y_quitar_la_foto(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        vistas = []
        for w, h in ((300, 300), (640, 480), (500, 700)):
            self.subir(p, archivo('f.png', 'image/png', png(w, h)))
            vistas.append(self.perfil(p)['photo']['data'])
            p.wait_for_selector('#ctaFotoQ')
        self.assertEqual(len(set(vistas)), 3, 'cada cambio reemplaza la foto anterior')
        self.assertEqual(self.perfil(p)['photo']['data'], vistas[-1])
        p.click('#ctaFotoQ')
        p.wait_for_selector('#dMsg[open]')
        self.assertIn('todos tus dispositivos', p.inner_text('#mBody'))
        p.click('#mFoot button:has-text("Cancelar")')
        self.assertEqual(self.perfil(p)['photo']['data'], vistas[-1], 'cancelar no quita nada')
        p.click('#ctaFotoQ')
        p.click('#mFoot button:has-text("Quitar foto")')
        p.wait_for_selector('#ctaMsg:not([hidden]):has-text("Foto quitada de tu cuenta")', timeout=10000)
        self.assertNotIn('photo', self.perfil(p))
        self.assertEqual(p.locator('#ctaHead img.av-img').count(), 0)
        self.assertEqual(p.locator('#ctaHead .av-ini').count(), 1, 'vuelven las iniciales')
        self.assertEqual(p.errores, [])

    def test_cambios_de_foto_de_otra_sesion_llegan_en_vivo(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.remoto(p, {'photo': {'data': 'QUJDRA==', 'type': 'image/jpeg', 'w': 4, 'h': 4}})
        p.wait_for_selector('#ctaHead img.av-img', timeout=10000)
        self.assertEqual(self.src_avatar(p), 'data:image/jpeg;base64,QUJDRA==')
        p.wait_for_selector('#ctaFotoQ')
        self.remoto(p, {'photo': None})
        p.wait_for_selector('#ctaHead .av-ini', timeout=10000)
        self.assertEqual(p.locator('#ctaFotoQ').count(), 0)

    def test_una_foto_ajena_o_manipulada_en_la_nube_no_se_usa(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.remoto(p, {'photo': {'data': '" onerror="alert(1)', 'type': 'image/jpeg', 'w': 4, 'h': 4}})
        p.wait_for_timeout(400)
        self.assertEqual(p.locator('#ctaHead img.av-img').count(), 0, 'no se pinta algo que no tiene la forma exacta de una foto')
        self.assertEqual(p.errores, [])

    def test_sin_conexion_la_foto_falla_con_aviso_y_al_volver_se_recupera_lo_ultimo(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.subir(p, archivo('yo.png', 'image/png', png(300, 300)))
        antes = self.perfil(p)['photo']['data']
        p.evaluate('() => { window.__FAKE_FB__.opts.offline = true; }')
        p.set_input_files('#ctaFile', archivo('otra.png', 'image/png', png(400, 300)))
        p.wait_for_selector('#dMsg[open] .foto-prev', timeout=10000)
        p.click('#mFoot button:has-text("Guardar en mi cuenta")')
        p.wait_for_selector('#ctaMsg:not([hidden]):has-text("conexión")', timeout=10000)
        self.assertEqual(self.perfil(p)['photo']['data'], antes, 'la foto anterior sigue igual')
        self.assertEqual(p.locator('#ctaFotoBox[aria-busy=true]').count(), 0)
        # otro dispositivo cambia el nombre mientras no hay red; al volver se obtiene lo más reciente
        self.remoto(p, {'displayName': 'Cambiado Mientras Tanto'})
        p.wait_for_timeout(200)
        self.assertNotEqual(p.inner_text('#ctaN').strip(), 'Cambiado Mientras Tanto')
        p.evaluate('() => { const f = window.__FAKE_FB__; f.opts.offline = false; f.reconectar(); }')
        p.wait_for_function('() => document.getElementById("ctaN").textContent === "Cambiado Mientras Tanto"', timeout=10000)
        self.assertEqual(p.errores, [])

    # ---------- sin cuenta / fallos de la nube ----------
    def test_sin_cuenta_la_foto_sigue_siendo_local_y_no_hay_peticiones_a_la_nube(self):
        p = self.abrir(SEED, esperar_nube=False)
        self.ir_cuenta(p)
        self.assertIn('solo en este dispositivo', p.inner_text('#ctaFotoBox'))
        p.set_input_files('#ctaFile', archivo('yo.png', 'image/png', png(400, 400)))
        p.wait_for_function('(k) => !!localStorage.getItem(k)', arg=FOTO, timeout=10000)
        self.assertRegex(self.ls(p, FOTO), r'^data:image/jpeg;base64,')
        self.assertEqual(p.locator('#dMsg[open]').count(), 0, 'sin cuenta no hay paso de vista previa ni subida')
        self.assertEqual(p.sdk_pedido, [], 'sin cuenta no se pide nada de Firebase')
        self.assertEqual([k for k in self.claves(p) if k.startswith('fake:')], [])
        p.click('#ctaFotoQ')
        p.wait_for_function('(k) => !localStorage.getItem(k)', arg=FOTO, timeout=10000)

    def test_la_foto_de_este_dispositivo_se_puede_usar_en_la_cuenta_sin_subirse_sola(self):
        p = self.abrir(SEED, extra={FOTO: 'data:image/jpeg;base64,QUJDRA=='})
        self.cuenta(p)
        self.assertIsNone(self.perfil(p).get('photo'), 'la foto local NO se sube sola')
        p.wait_for_selector('#ctaFotoUsar', timeout=10000)
        p.click('#ctaFotoUsar')
        p.wait_for_selector('#dMsg[open] .foto-prev', timeout=10000)
        p.click('#mFoot button:has-text("Guardar en mi cuenta")')
        p.wait_for_selector('#ctaMsg:not([hidden]):has-text("Foto actualizada en tu cuenta")', timeout=10000)
        self.assertEqual(self.perfil(p)['photo'], {'data': 'QUJDRA==', 'type': 'image/jpeg', 'w': 192, 'h': 192})
        self.assertEqual(self.ls(p, FOTO), 'data:image/jpeg;base64,QUJDRA==', 'la foto local sigue ahí')

    def test_cerrar_sesion_no_deja_la_foto_de_la_cuenta_en_el_dispositivo(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        self.subir(p, archivo('yo.png', 'image/png', png(300, 300)))
        dato = self.perfil(p)['photo']['data']
        for k in self.claves(p):
            if not k.startswith('fake:'):
                self.assertNotIn(dato[:60], self.ls(p, k) or '', 'la foto de la cuenta no se copia a %s' % k)
        self.cerrar_sesion(p)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "local"', timeout=10000)
        self.assertEqual(p.locator('#ctaHead img.av-img').count(), 0, 'tras cerrar sesión no se ve la foto de la cuenta')
        self.assertEqual(self.estado(p)['subjects'][0]['name'], 'Diseño I', 'los datos locales siguen')

    def test_si_la_nube_falla_el_resto_de_unitrack_funciona_y_la_foto_queda_local(self):
        p = self.abrir(SEED)
        self.ir_cuenta(p)
        p.click('#cuentaNube [data-cu=registro]')  # el SDK falso se carga al abrir el diálogo
        p.wait_for_function('window.__FAKE_FB__ && window.__FAKE_FB__.opts')
        p.evaluate('() => { window.__FAKE_FB__.opts.denyFirestore = true; }')  # como hoy: reglas del proyecto sin publicar
        self.llenar_registro(p)
        p.wait_for_selector('#cp-form', timeout=15000)
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "listo"')
        self.assertTrue(p.evaluate('() => window.UniTrackCloud.sesion.instantanea().perfilPendiente'))
        self.assertIn('solo en este dispositivo', p.inner_text('#ctaFotoBox'))
        p.set_input_files('#ctaFile', archivo('yo.png', 'image/png', png(300, 300)))
        p.wait_for_function('(k) => !!localStorage.getItem(k)', arg=FOTO, timeout=10000)
        for ruta in ('#inicio', '#materias', '#pensum', '#configuracion', '#cuenta'):
            p.evaluate('(h) => { location.hash = h; }', ruta)
            p.wait_for_timeout(150)
        self.assertEqual(self.estado(p)['subjects'][0]['name'], 'Diseño I')
        self.assertEqual(p.errores, [])

    def test_eliminar_la_cuenta_borra_el_perfil_con_su_foto(self):
        p = self.abrir(SEED)
        uid = self.cuenta(p)
        self.subir(p, archivo('yo.png', 'image/png', png(300, 300)))
        self.assertIn('photo', self.perfil(p))
        p.click('#ce-abrir')
        p.fill('#ce-clave', CLAVE); p.check('#ce-confirma')
        p.click('#ce-form button[type=submit]')
        p.wait_for_function('() => window.UniTrackCloud.sesion.instantanea().estado === "local"', timeout=10000)
        fs = json.loads(self.ls(p, 'fake:fs') or '{}')
        self.assertEqual([k for k in fs if k.startswith('users/' + uid)], [], 'no queda el perfil ni, por tanto, la foto')
        self.assertEqual(p.evaluate('() => window.__FAKE_FB__.escuchasAbiertasAhora()'), 0, 'la escucha en vivo se detiene')
        self.assertEqual(self.estado(p)['subjects'][0]['name'], 'Diseño I', 'los datos locales no se borran')

    def test_una_sola_escucha_por_sesion_aunque_se_navegue(self):
        p = self.abrir(SEED)
        self.cuenta(p)
        for ruta in ('#inicio', '#cuenta', '#materias', '#cuenta', '#configuracion', '#cuenta'):
            p.evaluate('(h) => { location.hash = h; }', ruta)
            p.wait_for_timeout(120)
        self.assertEqual(p.evaluate('() => window.__FAKE_FB__.escuchasAbiertasAhora()'), 1)

    def test_la_interfaz_de_la_foto_es_accesible_y_cabe_en_movil(self):
        p = self.abrir(SEED, viewport={'width': 375, 'height': 800})
        self.cuenta(p)
        self.assertEqual(p.get_attribute('#ctaFotoBox .cta-fila', 'role'), 'group')
        self.assertEqual(p.get_attribute('#ctaFile', 'accept'), 'image/jpeg,image/png,image/webp')
        self.assertEqual(p.get_attribute('#ctaMsg', 'role'), 'status')
        p.set_input_files('#ctaFile', archivo('yo.png', 'image/png', png(300, 300)))
        p.wait_for_selector('#dMsg[open] .foto-prev', timeout=10000)
        self.assertEqual(p.get_attribute('.foto-prev', 'alt'), 'Vista previa de tu nueva foto de perfil')
        caja = p.locator('#dMsg').bounding_box()
        self.assertLessEqual(caja['x'] + caja['width'], 375)
        self.assertTrue(p.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'))


if __name__ == '__main__':
    unittest.main()
