// Perfil sincronizado entre dispositivos: nombre y foto de la cuenta (dentro del perfil de Firestore, sin Storage), con el Firebase FALSO.
// Cubre el módulo de foto, el servicio de perfil (escritura validada y escucha en vivo) y la sesión (escucha, conflictos, desconexión, eliminación).
import test from 'node:test';
import assert from 'node:assert/strict';
import * as fakeApp from '../fake_sdk/firebase-app.js';
import * as fakeAuth from '../fake_sdk/firebase-auth.js';
import * as fakeFs from '../fake_sdk/firebase-firestore.js';
import { S as FB, reiniciar, cargar } from '../fake_sdk/fake-state.js';
import { getFirebase, reiniciarSdkParaPruebas } from '../../../js/unitrack/sdk.js';
import * as datos from '../../../js/unitrack/firestore-service.js';
import { crearSesion } from '../../../js/unitrack/session.js';
import { FOTO, validarFoto, dataUrlDeFoto, fotoDesdeDataUrl } from '../../../js/unitrack/foto.js';

const MODS = { 'firebase-app': fakeApp, 'firebase-auth': fakeAuth, 'firebase-firestore': fakeFs };
const importador = url => Promise.resolve(MODS[url.split('/').pop().replace('.js', '')]);
const CLAVE = 'Clave2026ok';
const REGISTRO = { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true };
const almacenEnMemoria = () => { const m = new Map(); return { getItem: k => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k) }; };
const esperar = async (cond, ms = 1500) => { const t = Date.now(); while (!cond()) { if (Date.now() - t > ms) throw new Error('tiempo agotado'); await new Promise(r => setTimeout(r, 5)); } };
const foto = (x = {}) => ({ data: 'QUJDRA==', type: 'image/webp', w: 512, h: 512, ...x });

async function nueva() {
  reiniciar(); reiniciarSdkParaPruebas();
  const llamadas = [];
  const s = crearSesion({ cargarFirebase: () => getFirebase(importador), almacen: almacenEnMemoria(), puente: { semillaPerfil: () => ({ career: 'Arquitectura' }), alPerfilNube: p => llamadas.push(p) } });
  await s.registrar(REGISTRO);
  const uid = s.instantanea().usuario.uid;
  await esperar(() => FB.escuchasAbiertasAhora() === 1);
  return { s, uid, llamadas };
}
const perfilGuardado = uid => (cargar('fs', {})['users/' + uid]);

/* ---------- módulo de foto ---------- */
test('foto: valida tipo, medidas, tamaño y formato antes de enviar', () => {
  assert.deepEqual(validarFoto(foto()), foto());
  assert.equal(validarFoto(foto({ type: 'image/jpeg', w: 1, h: 1 })).type, 'image/jpeg');
  assert.equal(validarFoto(foto({ data: 'A'.repeat(FOTO.MAX_DATA) })).data.length, 120000, 'el límite exacto es válido');
  for (const malo of [foto({ data: 'A'.repeat(FOTO.MAX_DATA + 1) }), foto({ type: 'image/png' }), foto({ type: 'image/gif' }), foto({ type: 'image/svg+xml' }), foto({ data: '' }), foto({ data: 5 }),
    foto({ data: 'no es base64!' }), foto({ data: '<svg onload=alert(1)>' }), foto({ w: 513 }), foto({ h: 513 }), foto({ w: 0 }), foto({ w: 1.5 }), foto({ w: '512' }), null, 'texto', {}]) {
    assert.throws(() => validarFoto(malo), e => e.code === 'invalid-argument', JSON.stringify(malo).slice(0, 60));
  }
});

test('foto: la data URL solo se arma con una foto válida (nada de lo que llegue de la nube se usa tal cual)', () => {
  assert.equal(dataUrlDeFoto(foto()), 'data:image/webp;base64,QUJDRA==');
  assert.equal(dataUrlDeFoto(foto({ type: 'image/jpeg' })), 'data:image/jpeg;base64,QUJDRA==');
  for (const malo of [foto({ data: '" onerror="alert(1)' }), foto({ type: 'text/html' }), foto({ data: 'A'.repeat(120001) }), undefined, null, {}]) assert.equal(dataUrlDeFoto(malo), '');
  assert.deepEqual(fotoDesdeDataUrl('data:image/jpeg;base64,QUJDRA==', 192, 192), { data: 'QUJDRA==', type: 'image/jpeg', w: 192, h: 192 });
  assert.throws(() => fotoDesdeDataUrl('data:image/png;base64,QUJDRA=='), e => e.code === 'invalid-argument');
  assert.throws(() => fotoDesdeDataUrl('javascript:alert(1)'), e => e.code === 'invalid-argument');
});

/* ---------- servicio de perfil ---------- */
test('servicio: la foto se guarda en el perfil propio, se reemplaza y se quita; lo inválido no se envía', async () => {
  const { uid } = await nueva();
  const fb = await getFirebase(importador);
  await datos.actualizarPerfil(fb, uid, { photo: foto() });
  assert.deepEqual(perfilGuardado(uid).photo, foto());
  await datos.actualizarPerfil(fb, uid, { photo: foto({ type: 'image/jpeg', w: 256, h: 256 }) });
  assert.equal(perfilGuardado(uid).photo.type, 'image/jpeg');
  const escrituras = FB.log.length;
  await assert.rejects(datos.actualizarPerfil(fb, uid, { photo: foto({ data: 'A'.repeat(120001) }) }), e => e.code === 'invalid-argument');
  await assert.rejects(datos.actualizarPerfil(fb, uid, { photo: foto({ type: 'image/png' }) }), e => e.code === 'invalid-argument');
  assert.equal(FB.log.length, escrituras, 'una foto inválida ni siquiera llega a la nube');
  assert.equal(perfilGuardado(uid).photo.type, 'image/jpeg', 'la foto anterior queda como estaba');
  await datos.actualizarPerfil(fb, uid, { photo: null });
  assert.equal('photo' in perfilGuardado(uid), false, 'quitar borra el campo');
  assert.equal(perfilGuardado(uid).displayName, 'Ana Prueba', 'el resto del perfil no se toca');
  await assert.rejects(datos.actualizarPerfil(fb, uid, { role: 'admin' }), e => e.code === 'invalid-argument');
});

test('servicio: la escucha pide solo el perfil propio y se detiene', async () => {
  const { uid } = await nueva();
  const fb = await getFirebase(importador);
  const antes = FB.escuchasAbiertasAhora();
  const vistos = [];
  const parar = datos.observarPerfil(fb, uid, (p, m) => vistos.push([p && p.displayName, m.local]), () => {});
  await esperar(() => vistos.length >= 1);
  assert.equal(FB.escuchasAbiertasAhora(), antes + 1);
  FB.simularRemoto('users/' + uid, { displayName: 'Otro Nombre' });
  await esperar(() => vistos.some(v => v[0] === 'Otro Nombre'));
  parar();
  assert.equal(FB.escuchasAbiertasAhora(), antes);
  assert.throws(() => datos.observarPerfil(fb, 'otro-uid', () => {}, () => {}), e => e.code === 'permission-denied' || /sesión|uid/i.test(e.message), 'no se puede escuchar el perfil de otra persona');
});

/* ---------- sesión: nombre y foto entre dispositivos ---------- */
test('sesión: un cambio de nombre hecho en otro dispositivo llega sin recargar (y la nube manda)', async () => {
  const { s, uid, llamadas } = await nueva();
  const n0 = llamadas.length;
  FB.simularRemoto('users/' + uid, { displayName: 'Ana María Nueva', updatedAt: fakeFs.serverTimestamp() });
  await esperar(() => s.instantanea().usuario.displayName === 'Ana María Nueva');
  assert.equal(s.instantanea().perfil.displayName, 'Ana María Nueva');
  assert.ok(llamadas.length > n0 && llamadas[llamadas.length - 1].displayName === 'Ana María Nueva', 'la app local se entera para actualizar su nombre y su pantalla');
});

test('sesión: un nombre vacío de la nube nunca pisa un nombre válido', async () => {
  const { s, uid } = await nueva();
  FB.simularRemoto('users/' + uid, { displayName: '', updatedAt: fakeFs.serverTimestamp() });
  await new Promise(r => setTimeout(r, 60));
  assert.equal(s.instantanea().usuario.displayName, 'Ana Prueba');
  FB.simularRemoto('users/' + uid, { displayName: '   ', updatedAt: fakeFs.serverTimestamp() });
  await new Promise(r => setTimeout(r, 60));
  assert.equal(s.instantanea().usuario.displayName, 'Ana Prueba');
});

test('sesión: cambiar la foto la guarda y la VERIFICA; otro dispositivo la recibe; quitarla también llega', async () => {
  const { s, uid } = await nueva();
  await s.cambiarFoto(foto());
  assert.deepEqual(perfilGuardado(uid).photo, foto());
  assert.deepEqual(s.instantanea().perfil.photo, foto());
  // otro dispositivo cambia la foto
  FB.simularRemoto('users/' + uid, { photo: foto({ data: 'RUZHSA==', type: 'image/jpeg' }), updatedAt: fakeFs.serverTimestamp() });
  await esperar(() => s.instantanea().perfil.photo && s.instantanea().perfil.photo.data === 'RUZHSA==');
  // y la quita
  FB.simularRemoto('users/' + uid, { photo: null, updatedAt: fakeFs.serverTimestamp() });
  await esperar(() => !s.instantanea().perfil.photo);
  // varias veces seguidas
  for (const d of ['MQ==', 'Mg==', 'Mw==']) await s.cambiarFoto(foto({ data: d }));
  assert.equal(perfilGuardado(uid).photo.data, 'Mw==');
  await s.quitarFoto();
  assert.equal('photo' in perfilGuardado(uid), false);
  assert.equal(s.instantanea().perfil.photo, undefined);
  assert.equal(s.instantanea().usuario.displayName, 'Ana Prueba', 'cambiar la foto no toca el nombre');
});

test('sesión: una foto inválida, sin permiso o sin conexión falla con un error claro y deja la anterior intacta', async () => {
  const { s, uid } = await nueva();
  await s.cambiarFoto(foto());
  await assert.rejects(s.cambiarFoto(foto({ data: 'A'.repeat(120001) })), e => e.code === 'invalid-argument');
  await assert.rejects(s.cambiarFoto({ ...foto(), type: 'image/png' }), e => e.code === 'invalid-argument');
  FB.opts.offline = true;
  await assert.rejects(s.cambiarFoto(foto({ data: 'WFhY' })), e => e.code === 'unavailable');
  await assert.rejects(s.quitarFoto(), e => e.code === 'unavailable');
  FB.opts.offline = false;
  FB.opts.denyFirestore = true;
  await assert.rejects(s.cambiarFoto(foto({ data: 'WFhY' })), e => e.code === 'permission-denied');
  FB.opts.denyFirestore = false;
  assert.deepEqual(perfilGuardado(uid).photo, foto(), 'la foto guardada sigue igual');
  assert.deepEqual(s.instantanea().perfil.photo, foto());
  assert.equal(s.instantanea().estado, 'listo', 'un fallo de la foto no rompe la sesión');
});

test('sesión: sin conexión no llega nada; al volver la conexión se obtiene lo MÁS reciente', async () => {
  const { s, uid } = await nueva();
  FB.opts.offline = true;
  FB.simularRemoto('users/' + uid, { displayName: 'Mientras Estabas Fuera', photo: foto({ data: 'T0ZG' }), updatedAt: fakeFs.serverTimestamp() });
  await new Promise(r => setTimeout(r, 60));
  assert.equal(s.instantanea().usuario.displayName, 'Ana Prueba', 'sin red no cambia nada');
  FB.opts.offline = false; FB.reconectar();
  await esperar(() => s.instantanea().usuario.displayName === 'Mientras Estabas Fuera');
  assert.equal(s.instantanea().perfil.photo.data, 'T0ZG');
});

test('sesión: los eventos repetidos o el eco de mis propias escrituras no vuelven a pintar nada', async () => {
  const { s, uid, llamadas } = await nueva();
  await s.cambiarNombre('Nombre Propio');
  await new Promise(r => setTimeout(r, 60));
  const n = llamadas.length;
  FB.simularRemoto('users/' + uid, { displayName: 'Nombre Propio' }); // el mismo valor, sin cambio real
  FB.reconectar(); FB.reconectar();
  await new Promise(r => setTimeout(r, 60));
  assert.equal(llamadas.length, n, 'sin cambios reales no se avisa a la app');
  assert.equal(FB.escuchasAbiertasAhora(), 1, 'un solo oyente');
});

test('sesión: cerrar sesión y eliminar la cuenta detienen la escucha; eliminar borra el perfil con su foto', async () => {
  const a = await nueva();
  await a.s.cambiarFoto(foto());
  await a.s.salir();
  await esperar(() => FB.escuchasAbiertasAhora() === 0);
  assert.equal(a.s.instantanea().usuario, null);
  // iniciar sesión de nuevo (otro dispositivo): recupera nombre y foto de la nube
  await a.s.entrar({ correo: 'ana@example.com', clave: CLAVE });
  await esperar(() => FB.escuchasAbiertasAhora() === 1);
  assert.deepEqual(a.s.instantanea().perfil.photo, foto());
  assert.equal(a.s.instantanea().usuario.displayName, 'Ana Prueba');
  const r = await a.s.eliminarCuenta({ clave: CLAVE });
  assert.equal(r.eliminada, true);
  assert.equal(FB.escuchasAbiertasAhora(), 0);
  assert.equal(perfilGuardado(a.uid), undefined, 'no queda el perfil (ni, por tanto, la foto)');
  assert.deepEqual(Object.keys(cargar('fs', {})).filter(k => k.startsWith('users/' + a.uid)), []);
});

test('sesión: si las reglas aún no están publicadas, no se abre la escucha y la cuenta sigue funcionando', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  FB.opts.denyFirestore = true;
  const s = crearSesion({ cargarFirebase: () => getFirebase(importador), almacen: almacenEnMemoria(), puente: { semillaPerfil: () => ({}) } });
  await s.registrar(REGISTRO);
  await new Promise(r => setTimeout(r, 60));
  assert.equal(s.instantanea().perfilPendiente, true);
  assert.equal(FB.escuchasAbiertasAhora(), 0);
  assert.equal(s.instantanea().usuario.displayName, 'Ana Prueba');
  await assert.rejects(s.cambiarFoto(foto()), e => e.code === 'permission-denied');
});

test('sesión: una persona no puede leer ni cambiar el perfil o la foto de otra', async () => {
  const a = await nueva();
  await a.s.cambiarFoto(foto());
  await a.s.salir();
  const b = crearSesion({ cargarFirebase: () => getFirebase(importador), almacen: almacenEnMemoria(), puente: { semillaPerfil: () => ({}) } });
  await b.registrar({ ...REGISTRO, nombre: 'Beto Prueba', correo: 'beto@example.com' });
  const fb = await getFirebase(importador);
  await assert.rejects(datos.leerPerfil(fb, a.uid), e => e.code === 'permission-denied' || /sesión|uid/i.test(e.message));
  await assert.rejects(datos.actualizarPerfil(fb, a.uid, { photo: foto({ data: 'SEFDSw==' }) }), e => e.code === 'permission-denied' || /sesión|uid/i.test(e.message));
  assert.deepEqual(perfilGuardado(a.uid).photo, foto(), 'la foto de Ana no cambió');
  assert.equal(b.instantanea().perfil.photo, undefined, 'Beto no ve la foto de Ana');
});
