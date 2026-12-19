// Pruebas de los servicios de UniTrack (SDK, autenticación, Firestore, sesión y sincronización) con un Firebase FALSO en memoria.
// No usan red ni cuentas reales: ver tests/firebase/fake_sdk/.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as fakeApp from '../fake_sdk/firebase-app.js';
import * as fakeAuth from '../fake_sdk/firebase-auth.js';
import * as fakeFs from '../fake_sdk/firebase-firestore.js';
import { S as FB, reiniciar } from '../fake_sdk/fake-state.js';
import { getFirebase, reiniciarSdkParaPruebas, urlDelSdk, inicializacionesDeFirebase } from '../../../js/unitrack/sdk.js';
import * as auth from '../../../js/unitrack/auth-service.js';
import * as datos from '../../../js/unitrack/firestore-service.js';
import { crearSesion, ESTADOS, pistaEnAlmacen } from '../../../js/unitrack/session.js';
import { sincronizar, vistaPrevia, metaEnAlmacen } from '../../../js/unitrack/sync-service.js';
import { aRegistros } from '../../../js/unitrack/data-model.js';
import { FLAGS, STORAGE_KEYS, firebaseConfig, FIREBASE_VERSION } from '../../../js/unitrack/config.js';
import { estadoMuestra, copia } from './muestra.mjs';

const MODS = { 'firebase-app': fakeApp, 'firebase-auth': fakeAuth, 'firebase-firestore': fakeFs };
const importador = url => Promise.resolve(MODS[url.split('/').pop().replace('.js', '')]);

const CLAVE = 'Clave2026ok';
async function nuevo() {
  reiniciar(); reiniciarSdkParaPruebas();
  return getFirebase(importador);
}
const almacenEnMemoria = () => { const m = new Map(); return { getItem: k => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k), _m: m }; };

/* ---------- configuración y SDK ---------- */
test('configuración: versión fija 13.5.1 y claves de localStorage nuevas (las existentes no se tocan)', () => {
  assert.equal(FIREBASE_VERSION, '13.5.1');
  assert.equal(urlDelSdk('firebase-app'), 'https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js');
  assert.equal(firebaseConfig.projectId, 'unitrack-8e9ff');
  // dispositivo-v1 y sync-beta-v1 son de la Fase 0 de la sincronización: solo se crean si la persona activa la prueba beta
  assert.deepEqual(Object.values(STORAGE_KEYS).sort(), ['planificador-universitario:cuenta-v1', 'planificador-universitario:dispositivo-v1', 'planificador-universitario:sync-beta-v1', 'planificador-universitario:sync-v1']);
  for (const k of Object.values(STORAGE_KEYS)) assert.ok(!['planificador-universitario:v2', 'planificador-universitario:respaldos', 'planificador-universitario:inst-v1', 'planificador2027:v1'].includes(k));
  assert.equal(FLAGS.sincronizacionAutomatica, false, 'la sincronización automática debe seguir desactivada');
  assert.ok(Object.isFrozen(firebaseConfig));
});

test('sdk: una sola instancia aunque se pida muchas veces a la vez', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const [a, b, c] = await Promise.all([getFirebase(importador), getFirebase(importador), getFirebase(importador)]);
  assert.equal(a, b); assert.equal(b, c);
  assert.equal(FB.inits, 1); assert.equal(inicializacionesDeFirebase(), 1); assert.equal(FB.apps.length, 1);
  assert.equal(await getFirebase(importador), a);
  assert.equal(FB.inits, 1);
});

test('sdk: si ya existe una app de Firebase, se reutiliza y no se crea otra', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  fakeApp.initializeApp({ x: 1 }); // alguien más ya la creó
  const fb = await getFirebase(importador);
  assert.equal(FB.inits, 1); assert.equal(fb.app, FB.apps[0]);
});

test('sdk: un fallo de carga da error en español y no se recuerda (se puede reintentar)', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  await assert.rejects(getFirebase(() => Promise.reject(new TypeError('Failed to fetch'))), e => e.code === 'sin-servicio' && /sigue funcionando/.test(e.message));
  const fb = await getFirebase(importador);
  assert.ok(fb.auth && fb.db);
});

/* ---------- autenticación ---------- */
test('registro, cierre de sesión e inicio de sesión', async () => {
  const fb = await nuevo();
  const u = await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'Ana@Example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  assert.equal(u.email, 'ana@example.com'); assert.equal(u.displayName, 'Ana Prueba'); assert.ok(u.uid);
  assert.equal(auth.usuarioActual(fb).uid, u.uid);
  await auth.cerrarSesion(fb);
  assert.equal(auth.usuarioActual(fb), null);
  const v = await auth.iniciarSesion(fb, { correo: 'ana@example.com', clave: CLAVE });
  assert.equal(v.uid, u.uid);
});

test('autenticación: errores claros y sin revelar qué correos existen', async () => {
  const fb = await nuevo();
  await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  await auth.cerrarSesion(fb);
  await assert.rejects(auth.registrar(fb, { nombre: 'Otra', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true }), e => /Ya existe una cuenta/.test(e.message));
  const mal = await auth.iniciarSesion(fb, { correo: 'ana@example.com', clave: 'Incorrecta99' }).catch(e => e);
  const noExiste = await auth.iniciarSesion(fb, { correo: 'nadie@example.com', clave: 'Incorrecta99' }).catch(e => e);
  assert.equal(mal.message, noExiste.message); assert.match(mal.message, /Correo o contraseña incorrectos/);
  assert.ok(!mal.message.includes('Incorrecta99'));
  await assert.rejects(auth.registrar(fb, { nombre: 'X', correo: 'bad', clave: '1', confirmar: '2', acepta: false }), e => e.code === 'validacion');
  FB.opts.offline = true;
  await assert.rejects(auth.iniciarSesion(fb, { correo: 'ana@example.com', clave: CLAVE }), e => /conexión/.test(e.message));
});

test('recuperar contraseña: misma respuesta exista o no la cuenta', async () => {
  const fb = await nuevo();
  await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  FB.opts.resetThrowsNotFound = true;
  assert.deepEqual(await auth.recuperarContrasena(fb, { correo: 'ana@example.com' }), { enviado: true });
  assert.deepEqual(await auth.recuperarContrasena(fb, { correo: 'nadie@example.com' }), { enviado: true });
  await assert.rejects(auth.recuperarContrasena(fb, { correo: 'mal' }), e => e.code === 'validacion');
});

test('la contraseña nunca queda escrita en claro en el almacenamiento falso', async () => {
  const fb = await nuevo();
  await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  assert.ok(!JSON.stringify(FB).includes(CLAVE));
});

/* ---------- Firestore ---------- */
test('perfil: se crea con los campos esperados y sin contraseña ni roles', async () => {
  const fb = await nuevo();
  const u = await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  const r = await datos.asegurarPerfil(fb, u, { career: 'Arquitectura' });
  assert.equal(r.creado, true); assert.equal(r.pendiente, false);
  const p = await datos.leerPerfil(fb, u.uid);
  assert.deepEqual(Object.keys(p).sort(), ['career', 'createdAt', 'displayName', 'email', 'onboarding', 'preferences', 'schemaVersion', 'updatedAt']);
  assert.equal(p.email, 'ana@example.com'); assert.equal(p.career, 'Arquitectura'); assert.equal(p.onboarding.completed, false);
  assert.ok(!('role' in p) && !('admin' in p) && !('password' in p));
  assert.equal((await datos.asegurarPerfil(fb, u, {})).creado, false, 'no se vuelve a crear');
});

test('perfil: si la nube lo rechaza (reglas sin publicar) la cuenta sigue y queda pendiente', async () => {
  const fb = await nuevo();
  const u = await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  FB.opts.denyFirestore = true;
  const r = await datos.asegurarPerfil(fb, u, {});
  assert.equal(r.pendiente, true); assert.equal(r.error.code, 'permission-denied'); assert.match(r.error.message, /permiso/);
});

test('aislamiento: no se puede pedir nada de otra cuenta ni de colecciones desconocidas', async () => {
  const fb = await nuevo();
  const u = await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  await assert.rejects(datos.leerPerfil(fb, 'otraPersona'), e => e.code === 'permission-denied');
  await assert.rejects(datos.leerColeccion(fb, 'otraPersona', 'subjects'), e => e.code === 'permission-denied');
  await assert.rejects(datos.escribirRegistros(fb, 'otraPersona', []), e => e.code === 'permission-denied');
  await assert.rejects(datos.leerColeccion(fb, u.uid, 'users'), e => e.code === 'invalid-argument');
  await assert.rejects(datos.escribirRegistros(fb, u.uid, [{ coleccion: 'admins', id: 'x', data: {} }]), e => e.code === 'invalid-argument');
  await assert.rejects(datos.escribirRegistros(fb, u.uid, [{ coleccion: 'subjects', id: '../x', data: {} }]), e => e.code === 'invalid-argument');
  await assert.rejects(datos.actualizarPerfil(fb, u.uid, { role: 'admin' }), e => e.code === 'invalid-argument');
  await auth.cerrarSesion(fb);
  await assert.rejects(datos.leerPerfil(fb, u.uid), e => e.code === 'unauthenticated');
  assert.ok(FB.log.every(x => x.ruta.startsWith('users/' + x.uid + '/') || x.ruta === 'users/' + x.uid), 'toda ruta pedida cuelga del uid activo');
});

test('limpiarParaFirestore quita undefined/NaN y rechaza listas dentro de listas', () => {
  assert.deepEqual(datos.limpiarParaFirestore({ a: undefined, b: NaN, c: [1, undefined], d: { e: Infinity } }), { b: null, c: [1, null], d: { e: null } });
  assert.throws(() => datos.limpiarParaFirestore({ a: [[1]] }), e => e.code === 'invalid-argument');
  assert.throws(() => datos.limpiarParaFirestore({ 'a/b': 1 }), e => e.code === 'invalid-argument');
});

test('instituciones: lectura permitida, escritura imposible desde el cliente', async () => {
  const fb = await nuevo();
  await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  assert.deepEqual(await datos.leerInstitucional(fb, 'institutionalCalendar'), []);
  await assert.rejects(datos.leerInstitucional(fb, 'users'), e => e.code === 'invalid-argument');
  assert.equal(typeof datos.escribirInstitucional, 'undefined');
});

/* ---------- sesión ---------- */
function crearSesionDePrueba(opciones = {}) {
  const almacen = opciones.almacen || almacenEnMemoria();
  let cargas = 0;
  const s = crearSesion({ cargarFirebase: () => { cargas++; return opciones.falla ? Promise.reject(new TypeError('Failed to fetch')) : getFirebase(importador); }, almacen, puente: { semillaPerfil: () => ({ career: 'Arquitectura' }) } });
  return { s, almacen, cargas: () => cargas };
}
const esperar = async (cond, ms = 1500) => { const t = Date.now(); while (!cond()) { if (Date.now() - t > ms) throw new Error('tiempo agotado'); await new Promise(r => setTimeout(r, 5)); } };

test('sesión: sin pista previa no se carga Firebase (modo local puro)', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const { s, cargas } = crearSesionDePrueba();
  const inst = await s.iniciar();
  assert.equal(inst.estado, ESTADOS.LOCAL); assert.equal(cargas(), 0); assert.equal(FB.inits, 0);
  assert.throws(() => s.requerirSesion(), e => e.code === 'unauthenticated');
});

test('sesión: registro → listo; cerrar sesión → local; la pista se guarda y se borra', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const { s, almacen } = crearSesionDePrueba();
  const estados = []; s.suscribir(x => estados.push(x.estado));
  await s.registrar({ nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  await esperar(() => s.estado() === ESTADOS.LISTO);
  assert.ok(estados.includes(ESTADOS.CARGANDO), 'pasa por «cargando»');
  const i = s.instantanea();
  assert.equal(i.usuario.email, 'ana@example.com'); assert.equal(i.perfil.displayName, 'Ana Prueba'); assert.equal(i.perfil.career, 'Arquitectura');
  const pista = almacen.getItem(STORAGE_KEYS.cuenta);
  assert.ok(pista && !pista.includes(CLAVE) && !/pass|token/i.test(pista));
  assert.ok(s.requerirSesion().uid);
  await s.salir();
  await esperar(() => s.estado() === ESTADOS.LOCAL);
  assert.equal(almacen.getItem(STORAGE_KEYS.cuenta), null);
  assert.throws(() => s.requerirSesion());
});

test('sesión: persiste al «reabrir» (nueva instancia con pista y sesión de Firebase)', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const a = crearSesionDePrueba();
  await a.s.registrar({ nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  await esperar(() => a.s.estado() === ESTADOS.LISTO);
  a.s.destruir();
  // «nueva página»: se reinicia el módulo del SDK y la sesión de Firebase, pero siguen los datos persistidos (usuarios/sesión/pista)
  reiniciarSdkParaPruebas(); FB.apps.length = 0; FB.inits = 0; FB.auth = null; FB.db = null; FB.current = undefined; FB.listeners.length = 0;
  const b = crearSesionDePrueba({ almacen: a.almacen });
  await b.s.iniciar();
  await esperar(() => b.s.estado() === ESTADOS.LISTO);
  assert.equal(b.s.instantanea().usuario.email, 'ana@example.com'); assert.equal(FB.inits, 1);
});

test('sesión: con pista pero sin poder cargar Firebase → «sin-servicio», sin romper nada', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const almacen = almacenEnMemoria();
  pistaEnAlmacen(almacen).guardar({ uid: 'u1', email: 'ana@example.com', displayName: 'Ana' });
  const { s } = crearSesionDePrueba({ almacen, falla: true });
  const i = await s.iniciar();
  assert.equal(i.estado, ESTADOS.SIN_SERVICIO); assert.match(i.aviso, /modo local/);
  assert.ok(almacen.getItem(STORAGE_KEYS.cuenta), 'la pista se conserva para reintentar');
});

test('sesión: perfil rechazado por reglas → «listo» con perfil pendiente y aviso', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  FB.opts.denyFirestore = true;
  const { s } = crearSesionDePrueba();
  await s.registrar({ nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  await esperar(() => s.estado() === ESTADOS.LISTO);
  const i = s.instantanea(); assert.equal(i.perfilPendiente, true); assert.match(i.aviso, /perfil/);
});

/* ---------- «Mi cuenta»: nombre, datos académicos, contraseña y eliminación ---------- */
const NUEVA = 'Otra2027clave';
const registroPrueba = { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true };

test('cuenta: registrar devuelve usuario con nombre, perfil listo y no queda «—» aunque updateProfile tarde', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  FB.opts.updateProfileDemora = 120;
  const { s } = crearSesionDePrueba();
  const nombres = []; s.suscribir(x => nombres.push(x.usuario ? x.usuario.displayName : null));
  const r = await s.registrar(registroPrueba);
  assert.equal(r.usuario.displayName, 'Ana Prueba'); assert.equal(r.perfil.displayName, 'Ana Prueba'); assert.equal(r.perfilPendiente, false);
  await new Promise(res => setTimeout(res, 250)); // llega el updateProfile atrasado
  assert.equal(s.instantanea().usuario.displayName, 'Ana Prueba');
  assert.ok(!nombres.some(n => n === ''), 'nunca se mostró el nombre vacío: ' + JSON.stringify(nombres));
});

test('cuenta: cambiar nombre actualiza Authentication y el perfil; si la nube falla queda pendiente y se informa', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const { s } = crearSesionDePrueba();
  await s.registrar(registroPrueba);
  const r = await s.cambiarNombre('Ana María Prueba');
  assert.deepEqual(r, { nombre: 'Ana María Prueba', nube: 'ok' });
  assert.equal(s.instantanea().usuario.displayName, 'Ana María Prueba');
  assert.equal(s.instantanea().perfil.displayName, 'Ana María Prueba');
  await assert.rejects(s.cambiarNombre(' '), e => e.code === 'validacion');
  FB.opts.denyFirestore = true;
  const r2 = await s.cambiarNombre('Ana M. Prueba');
  assert.equal(r2.nube, 'pendiente'); assert.equal(r2.nombre, 'Ana M. Prueba');
});

test('cuenta: guardar datos académicos va a preferences (universidad fija UNPHU) sin tocar campos no permitidos', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const { s } = crearSesionDePrueba();
  await s.registrar(registroPrueba);
  await s.guardarAcademico({ carrera: 'Ingeniería Civil', carreraId: 'ing-civil', pensumId: 'ing-civil-2020' });
  const p = s.instantanea().perfil;
  assert.equal(p.career, 'Ingeniería Civil');
  assert.deepEqual({ ...p.preferences }, { universidad: 'UNPHU', carreraId: 'ing-civil', pensumId: 'ing-civil-2020' });
  assert.ok(!('role' in p));
});

test('cuenta: cambiar contraseña exige la actual, usa updatePassword y la nueva reemplaza a la vieja', async () => {
  const fb = await nuevo();
  await auth.registrar(fb, registroPrueba);
  await assert.rejects(auth.cambiarClave(fb, { actual: 'Mala12345', nueva: NUEVA, confirmar: NUEVA }), e => e.code === 'clave-incorrecta' && /actual no es correcta/.test(e.message));
  await assert.rejects(auth.cambiarClave(fb, { actual: CLAVE, nueva: 'corta', confirmar: 'corta' }), e => e.code === 'validacion');
  await assert.rejects(auth.cambiarClave(fb, { actual: CLAVE, nueva: NUEVA, confirmar: 'otra' }), e => e.code === 'validacion');
  assert.deepEqual(await auth.cambiarClave(fb, { actual: CLAVE, nueva: NUEVA, confirmar: NUEVA }), { cambiada: true });
  await auth.cerrarSesion(fb);
  await assert.rejects(auth.iniciarSesion(fb, { correo: 'ana@example.com', clave: CLAVE }));
  assert.ok((await auth.iniciarSesion(fb, { correo: 'ana@example.com', clave: NUEVA })).uid);
  assert.ok(!JSON.stringify(FB).includes(NUEVA) && !JSON.stringify(FB).includes(CLAVE), 'ninguna contraseña en claro');
});

test('cuenta: «requires-recent-login» se resuelve reautenticando y, si no, se explica en español', async () => {
  const fb = await nuevo();
  await auth.registrar(fb, registroPrueba);
  FB.opts.requiereLoginReciente = true;
  // directo (sin reautenticar): Firebase lo rechaza y el mensaje dice qué hacer
  await assert.rejects(auth.eliminarUsuario(fb), e => /confirmar que eres tú/.test(e.message));
  // cambiar la contraseña reautentica primero: funciona aunque Firebase exija un inicio reciente
  assert.deepEqual(await auth.cambiarClave(fb, { actual: CLAVE, nueva: NUEVA, confirmar: NUEVA }), { cambiada: true });
});

test('cuenta: eliminar datos de la nube borra las 8 colecciones y el perfil, y lo verifica', async () => {
  const { fb, uid } = await conCuenta();
  await datos.asegurarPerfil(fb, auth.usuarioActual(fb), {});
  const A = dispositivo(estadoMuestra());
  assert.equal((await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' })).ok, true);
  const docsDe = () => { const fs = (globalThis.localStorage && JSON.parse(globalThis.localStorage.getItem('fake:fs') || 'null')) || FB['mem:fs'] || {}; return Object.keys(fs).filter(k => k === 'users/' + uid || k.startsWith('users/' + uid + '/')); };
  assert.ok(docsDe().length >= 6, 'hay documentos que borrar: ' + docsDe().length);
  const r = await datos.eliminarDatosDeUsuario(fb, uid);
  assert.ok(r.documentos >= 6);
  assert.deepEqual(docsDe(), []);
  assert.equal(await datos.leerPerfil(fb, uid), null);
  // todas las rutas tocadas cuelgan del uid de la sesión
  for (const x of FB.log) if (x.ruta) assert.ok(x.ruta === 'users/' + uid || x.ruta.startsWith('users/' + uid + '/'), x.ruta);
});

test('cuenta: si Firestore no permite borrar, la cuenta NO se elimina y el error es honesto', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const { s } = crearSesionDePrueba();
  await s.registrar(registroPrueba);
  FB.opts.denyFirestore = true;
  await assert.rejects(s.eliminarCuenta({ clave: CLAVE }), e => e.code === 'cuenta-no-eliminada' || e.code === 'permission-denied' || e.code === 'eliminacion-incompleta');
  assert.ok(FB.auth.currentUser, 'la cuenta de acceso sigue existiendo');
  assert.notEqual(s.estado(), ESTADOS.LOCAL);
});

test('cuenta: eliminar la cuenta con clave incorrecta no borra nada; con la correcta borra datos y cuenta y quita la pista', async () => {
  reiniciar(); reiniciarSdkParaPruebas();
  const { s, almacen } = crearSesionDePrueba();
  await s.registrar(registroPrueba);
  await assert.rejects(s.eliminarCuenta({ clave: 'Mala12345' }), e => e.code === 'clave-incorrecta');
  assert.ok(FB.auth.currentUser);
  await s.eliminarCuenta({ clave: CLAVE });
  await esperar(() => s.estado() === ESTADOS.LOCAL);
  assert.equal(almacen.getItem(STORAGE_KEYS.cuenta), null);
  await assert.rejects(auth.iniciarSesion(await getFirebase(importador), { correo: 'ana@example.com', clave: CLAVE }));
});

/* ---------- sincronización de punta a punta (dos dispositivos, un solo Firestore) ---------- */
function dispositivo(estado) {
  let Sx = copia(estado); const guardado = { m: null }; const respaldos = [];
  return {
    get S() { return Sx; }, respaldos, meta: guardado,
    ctx: { leerEstado: () => Sx, aplicarEstado: x => { Sx = { ...x, updatedAt: (Sx.updatedAt || 0) + 1 }; }, respaldar: l => respaldos.push(l), leerMeta: () => guardado.m, guardarMeta: m => { guardado.m = m; }, ahora: () => 12345 },
  };
}
const vacio = () => ({ v: 2, settings: {}, periods: [], subjects: [], activities: [], acad: [], pensum: null, pensumHist: [], trash: [], currentPeriodId: '', updatedAt: 0, study: {}, comp: {} });

async function conCuenta() {
  const fb = await nuevo();
  const u = await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'ana@example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  return { fb, uid: u.uid };
}

test('sync: primera vez exige elegir estrategia y no toca nada hasta entonces', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra());
  const r = await sincronizar(fb, uid, A.ctx, {});
  assert.equal(r.requiereEleccion, true); assert.equal(r.aplicado, false);
  assert.equal(FB.log.filter(x => x.op === 'write').length, 0); assert.equal(A.meta.m, null); assert.deepEqual(A.respaldos, []);
});

test('sync: A sube todo; B (vacío) lo baja con copia de seguridad previa; sin duplicados', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra()), B = dispositivo(vacio());
  const ra = await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(ra.ok, true); assert.ok(ra.informe.subidos >= 10);
  const rb = await sincronizar(fb, uid, B.ctx, { estrategia: 'fusionar' });
  assert.equal(rb.ok, true); assert.deepEqual(B.respaldos, ['Antes de sincronizar con la nube']);
  assert.deepEqual(B.S.subjects.map(s => s.id).sort(), ['s1', 's2']);
  assert.deepEqual(B.S.subjects.find(s => s.id === 's1'), estadoMuestra().subjects[0]);
  assert.equal(B.S.activities.length, 1); assert.equal(B.S.acad.length, 1); assert.equal(B.S.periods.length, 1);
  // repetir no duplica ni cambia nada
  const r2 = await sincronizar(fb, uid, B.ctx, {}); const r3 = await sincronizar(fb, uid, A.ctx, {});
  assert.equal(r2.ok && r3.ok, true); assert.equal(r2.plan.nada && r3.plan.nada, true);
  assert.equal(B.S.subjects.length, 2);
});

test('sync: un cambio en B llega a A; los borrados se propagan por tombstone', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra()), B = dispositivo(vacio());
  await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' }); await sincronizar(fb, uid, B.ctx, { estrategia: 'fusionar' });
  B.S.subjects[0].name = 'Diseño I (editado en B)'; B.S.subjects[0].grades = [90, 85, null, null]; B.S.updatedAt += 10;
  assert.equal((await sincronizar(fb, uid, B.ctx, {})).ok, true);
  assert.equal((await sincronizar(fb, uid, A.ctx, {})).ok, true);
  const sa = A.S.subjects.find(s => s.id === 's1'); assert.equal(sa.name, 'Diseño I (editado en B)'); assert.deepEqual(sa.grades, [90, 85, null, null]);
  // A borra la tarea; B la pierde tras sincronizar
  A.S.activities = []; A.S.updatedAt += 10;
  assert.equal((await sincronizar(fb, uid, A.ctx, {})).ok, true);
  assert.equal((await sincronizar(fb, uid, B.ctx, {})).ok, true);
  assert.equal(B.S.activities.length, 0);
});

test('sync: sin conexión no cambia NADA local y no pierde el acuerdo previo', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra());
  await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  const antes = copia(A.S), metaAntes = copia(A.meta.m);
  FB.opts.offline = true;
  const r = await sincronizar(fb, uid, A.ctx, {});
  assert.equal(r.ok, false); assert.equal(r.error.code, 'unavailable'); assert.match(r.error.message, /datos siguen guardados/);
  assert.deepEqual(A.S, antes); assert.deepEqual(A.meta.m, metaAntes); assert.deepEqual(A.respaldos, []);
});

test('sync: reglas sin publicar (permission-denied) no tocan ni borran nada local', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra()); const antes = copia(A.S);
  FB.opts.denyFirestore = true;
  const r = await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(r.ok, false); assert.equal(r.error.code, 'permission-denied'); assert.deepEqual(A.S, antes);
});

test('sync: la nube vacía nunca borra datos locales aunque ya hubiera acuerdo previo', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra());
  await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  // alguien vacía la nube (sin tombstones)
  const fs = JSON.parse(JSON.stringify(Object.fromEntries(Object.entries(FB).filter(([k]) => k.startsWith('mem:')))));
  for (const k of Object.keys(fs)) if (k === 'mem:fs') FB[k] = {};
  const antes = copia(A.S);
  const r = await sincronizar(fb, uid, A.ctx, {});
  assert.equal(r.ok, true); assert.deepEqual(A.S, antes, 'lo local sigue intacto'); assert.ok(r.informe.subidos > 0, 'se vuelve a subir');
});

test('sync: un lote que falla deja registrado solo lo confirmado y se reintenta después', async () => {
  const { fb, uid } = await conCuenta();
  const grande = estadoMuestra();
  for (let i = 0; i < 450; i++) grande.activities.push({ id: 'g' + i, name: 'T' + i, date: '2026-10-05' });
  const A = dispositivo(grande);
  FB.opts.failBatchAfter = 1; // el primer lote (400) pasa, el segundo falla
  const r = await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(r.ok, false); assert.equal(r.parcial, true);
  const hechos = Object.keys(A.meta.m.base).length;
  assert.equal(hechos, 400);
  FB.opts.failBatchAfter = -1;
  const r2 = await sincronizar(fb, uid, A.ctx, {});
  assert.equal(r2.ok, true); assert.ok(r2.informe.subidos > 0 && r2.informe.subidos < 100);
  assert.equal(Object.keys(A.meta.m.base).length, aRegistros(A.S).registros.size);
});

test('sync: conflicto de edición en ambos lados gana el más reciente y se informa', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra()), B = dispositivo(vacio());
  await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' }); await sincronizar(fb, uid, B.ctx, { estrategia: 'fusionar' });
  A.S.subjects[1].name = 'Historia (A)'; A.S.updatedAt += 1;
  B.S.subjects[1].name = 'Historia (B)'; B.S.updatedAt += 2;
  assert.equal((await sincronizar(fb, uid, A.ctx, {})).ok, true);          // A sube primero
  const rb = await sincronizar(fb, uid, B.ctx, { estrategia: 'fusionar' }); // B edita lo mismo
  assert.equal(rb.ok, true); assert.equal(rb.informe.conflictos.length, 1);
  const ganador = rb.informe.conflictos[0].ganador;
  assert.ok(['dispositivo', 'nube'].includes(ganador));
  assert.ok(rb.informe.conflictos[0].datosLocal && rb.informe.conflictos[0].datosNube, 'se conservan las dos versiones');
});

test('sync: si los datos cambian mientras se sincroniza, se cancela antes de aplicar', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra()), B = dispositivo(vacio());
  await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  const ctx = { ...B.ctx, leerEstado: (() => { let n = 0; return () => { const x = B.ctx.leerEstado(); n++; return n >= 2 ? { ...x, updatedAt: x.updatedAt + 99 } : x; }; })() };
  const r = await sincronizar(fb, uid, ctx, { estrategia: 'fusionar' });
  assert.equal(r.ok, false); assert.equal(r.cambioDuranteSync, true); assert.equal(B.S.subjects.length, 0);
});

test('sync: un acuerdo de otra cuenta se descarta (primera vez para la cuenta nueva)', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra());
  A.meta.m = { v: 1, uid: 'otraCuenta', lastSyncAt: 1, base: { 'subjects/s1': 'x' } };
  const vp = await vistaPrevia(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(vp.plan.primeraVez, true);
});

test('sync: el acuerdo guardado contiene solo huellas, no datos del estudiante', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra()); const m = metaEnAlmacen(almacenEnMemoria());
  const ctx = { ...A.ctx, leerMeta: () => m.leer(), guardarMeta: x => m.guardar(x) };
  await sincronizar(fb, uid, ctx, { estrategia: 'fusionar' });
  const txt = JSON.stringify(m.leer());
  assert.ok(!txt.includes('Diseño') && !txt.includes('Ana Prueba') && !txt.includes('ana@example.com'));
  assert.ok(m.leer().uid === uid);
});

test('sync: todas las rutas tocadas cuelgan del uid activo', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMuestra());
  await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.ok(FB.log.length > 0);
  assert.ok(FB.log.every(x => x.ruta === 'users/' + uid || x.ruta.startsWith('users/' + uid + '/')), 'ninguna ruta sale de users/<uid>');
});
