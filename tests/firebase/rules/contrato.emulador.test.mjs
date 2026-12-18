// Contrato de UniTrack con el EMULADOR OFICIAL de Firestore y el SDK REAL (firebase 13.5.1, el mismo que carga la app).
// A diferencia de firestore.rules.test.mjs (que lanza operaciones sueltas), aquí se usan los módulos reales de UniTrack
// (js/unitrack/firestore-service.js, sync-service.js, data-model.js) contra las reglas reales: lo que la app escribe de verdad debe ser aceptado.
// La autenticación se simula con los contextos del emulador (uid + correo en el token); el servicio real de Authentication no interviene.
import test, { before, after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { initializeTestEnvironment, assertFails } from '@firebase/rules-unit-testing';
import * as FS from 'firebase/firestore';
import * as datos from '../../../js/unitrack/firestore-service.js';
import { sincronizar } from '../../../js/unitrack/sync-service.js';
import { aRegistros } from '../../../js/unitrack/data-model.js';
import { estadoMuestra, copia } from '../node/muestra.mjs';

FS.setLogLevel('error');
let env;
const REGLAS = process.env.UNITRACK_REGLAS_ALTERNATIVAS || new URL('../../../firestore.rules', import.meta.url); // la variable solo sirve para las pruebas de mutación
// Proyecto distinto del de firestore.rules.test.mjs: node --test puede correr los archivos en paralelo y clearFirestore() borra todo un proyecto.
before(async () => { env = await initializeTestEnvironment({ projectId: 'demo-unitrack-contrato', firestore: { rules: readFileSync(REGLAS, 'utf8'), host: '127.0.0.1', port: 8080 } }); });
after(async () => { if (env) await env.cleanup(); });
beforeEach(async () => { await env.clearFirestore(); });

/* El «fb» que usa UniTrack: sesión activa + base de datos + módulos del SDK. */
const sesion = (uid, email) => ({ auth: { currentUser: { uid, email, displayName: 'Ana Prueba' } }, db: env.authenticatedContext(uid, { email }).firestore(), mods: { fs: FS } });
const dispositivo = estado => {
  let Sx = copia(estado); const meta = { m: null };
  return { get S() { return Sx; }, ctx: { leerEstado: () => Sx, aplicarEstado: x => { Sx = { ...x, updatedAt: (Sx.updatedAt || 0) + 1 }; }, respaldar: () => {}, leerMeta: () => meta.m, guardarMeta: m => { meta.m = m; }, ahora: () => 12345 } };
};
const vacio = () => ({ v: 2, settings: {}, periods: [], subjects: [], activities: [], acad: [], pensum: null, pensumHist: [], trash: [], currentPeriodId: '', updatedAt: 0, study: {}, comp: {} });
function estadoMaximo() {
  const e = estadoMuestra();
  e.periods.push({ id: '0b9c1a6e-4f2d-4c3a-9d1e-5a7b8c9d0e1f', name: '2027-1', start: '2027-01-10', end: '2027-04-30' });
  e.pensumHist.push({ id: 'hist-ya-con-prefijo', at: 5, name: 'Otro', snap: { subjects: [{ code: 'X', name: 'Y' }] } });
  e.acad.push({ id: 'k3f9z2-a1b2c3', name: 'Otra', date: '2026-12-01' });
  e.settings.theme = 'oscuro'; e.study.log.push({ date: '2026-10-01', min: 30, sub: 's1' });
  return e;
}

test('perfil: UniTrack lo crea (correo de la cuenta con mayúsculas), lo relee y lo actualiza', async () => {
  const fb = sesion('ana', 'Ana@Example.com');
  const r = await datos.asegurarPerfil(fb, fb.auth.currentUser, { career: 'Arquitectura' });
  assert.equal(r.creado, true, JSON.stringify(r.error)); assert.equal(r.pendiente, false);
  const p = await datos.leerPerfil(fb, 'ana');
  assert.equal(p.email, 'ana@example.com'); assert.equal(p.career, 'Arquitectura');
  await datos.actualizarPerfil(fb, 'ana', { career: 'Medicina', displayName: 'Ana M.' });
  assert.equal((await datos.leerPerfil(fb, 'ana')).career, 'Medicina');
  assert.equal((await datos.asegurarPerfil(fb, fb.auth.currentUser, {})).creado, false);
});

test('perfil: si otro dispositivo lo creó a la vez, se usa el existente (sin quedar pendiente)', async () => {
  const fb = sesion('ana', 'ana@example.com');
  await datos.crearPerfil(fb, fb.auth.currentUser, { career: 'Arquitectura' });
  // este dispositivo intenta crearlo de nuevo (su lectura previa no lo veía): las reglas lo rechazan como reemplazo
  await assert.rejects(datos.crearPerfil(fb, fb.auth.currentUser, { career: 'Otra' }), e => e.code === 'permission-denied');
  const r = await datos.asegurarPerfil(fb, fb.auth.currentUser, {});
  assert.equal(r.pendiente, false); assert.equal(r.perfil.career, 'Arquitectura');
});

test('registros: escribirRegistros con ids reales de la app y las 8 colecciones es aceptado, y se lee de vuelta', async () => {
  const fb = sesion('ana', 'ana@example.com');
  const regs = aRegistros(estadoMaximo()).registros;
  const ops = [...regs].map(([ruta, d]) => { const [coleccion, ...resto] = ruta.split('/'); return { coleccion, id: resto.join('/'), data: d }; });
  assert.ok(ops.length >= 10);
  const r = await datos.escribirRegistros(fb, 'ana', ops);
  assert.equal(r.hechos.length, ops.length, JSON.stringify(r.rechazados)); assert.deepEqual(r.rechazados, []);
  const todo = await datos.leerTodo(fb, 'ana');
  assert.equal(todo.length, ops.length);
  assert.ok(todo.every(x => x.updatedAt > 0 && x.deleted === false), 'la hora del servidor se asigna en todos');
});

test('registros: borrado lógico (tombstone) y reescritura son aceptados', async () => {
  const fb = sesion('ana', 'ana@example.com');
  await datos.escribirRegistros(fb, 'ana', [{ coleccion: 'subjects', id: 's1', data: { name: 'A' } }]);
  await datos.escribirRegistros(fb, 'ana', [{ coleccion: 'subjects', id: 's1', data: { name: 'B' } }]);
  await datos.escribirRegistros(fb, 'ana', [{ coleccion: 'subjects', id: 's1', data: {}, borrado: true }]);
  const [x] = await datos.leerColeccion(fb, 'ana', 'subjects');
  assert.equal(x.deleted, true); assert.deepEqual(x.data, {});
});

test('registros: uno no guardable se aísla y el resto llega al emulador; uno de más de 900 KB también', async () => {
  const fb = sesion('ana', 'ana@example.com');
  const r = await datos.escribirRegistros(fb, 'ana', [
    { coleccion: 'subjects', id: 'ok', data: { n: 1 } },
    { coleccion: 'subjects', id: 'malo', data: { m: [[1], [2]] } },
    { coleccion: 'tasks', id: 'enorme', data: { t: 'x'.repeat(950000) } },
  ]);
  assert.deepEqual(r.hechos, ['subjects/ok']); assert.deepEqual(r.rechazados.map(x => x.ruta).sort(), ['subjects/malo', 'tasks/enorme']);
});

test('sincronización completa entre dos dispositivos con el SDK real y las reglas reales', async () => {
  const fb = sesion('ana', 'ana@example.com');
  const A = dispositivo(estadoMaximo()), B = dispositivo(vacio());
  const ra = await sincronizar(fb, 'ana', A.ctx, { estrategia: 'fusionar' });
  assert.equal(ra.ok, true, JSON.stringify(ra.error)); assert.deepEqual(ra.informe.rechazados, []);
  const rb = await sincronizar(fb, 'ana', B.ctx, { estrategia: 'fusionar' });
  assert.equal(rb.ok, true, JSON.stringify(rb.error));
  assert.deepEqual(B.S.subjects.map(s => s.id).sort(), ['s1', 's2']);
  B.S.subjects[0].name = 'Editada'; B.S.subjects = B.S.subjects.filter(s => s.id !== 's2'); B.S.activities = []; B.S.updatedAt += 10;
  assert.equal((await sincronizar(fb, 'ana', B.ctx, {})).ok, true);
  assert.equal((await sincronizar(fb, 'ana', A.ctx, {})).ok, true);
  assert.equal(A.S.subjects.some(s => s.id === 's2'), false); assert.equal(A.S.subjects.find(s => s.id === 's1').name, 'Editada');
});

test('Mi cuenta: carrera y pensum en preferences y cambio de nombre son aceptados por las reglas reales', async () => {
  const fb = sesion('ana', 'ana@example.com');
  await datos.asegurarPerfil(fb, fb.auth.currentUser, { displayName: 'Ana Prueba', career: 'Arquitectura', preferences: { universidad: 'UNPHU', carreraId: 'arq', pensumId: 'arq-2018' } });
  await datos.actualizarPerfil(fb, 'ana', { career: 'Ingeniería Civil', preferences: { universidad: 'UNPHU', carreraId: 'ing-civil', pensumId: 'ing-civil-2020' } });
  await datos.actualizarPerfil(fb, 'ana', { displayName: 'Ana María Prueba' });
  const p = await datos.leerPerfil(fb, 'ana');
  assert.equal(p.displayName, 'Ana María Prueba'); assert.equal(p.career, 'Ingeniería Civil');
  assert.deepEqual({ ...p.preferences }, { universidad: 'UNPHU', carreraId: 'ing-civil', pensumId: 'ing-civil-2020' });
  await assert.rejects(datos.actualizarPerfil(fb, 'ana', { email: 'otro@example.com' }), e => e.code === 'invalid-argument');
});

test('eliminar cuenta: eliminarDatosDeUsuario borra las 8 colecciones y el perfil de Ana, verifica, y no toca a Beto', async () => {
  const fa = sesion('ana', 'ana@example.com'), fbeto = sesion('beto', 'beto@example.com');
  for (const f of [fa, fbeto]) await datos.asegurarPerfil(f, f.auth.currentUser, {});
  const regs = aRegistros(estadoMaximo()).registros;
  const ops = [...regs].map(([ruta, d]) => { const [coleccion, ...resto] = ruta.split('/'); return { coleccion, id: resto.join('/'), data: d }; });
  assert.deepEqual((await datos.escribirRegistros(fa, 'ana', ops)).rechazados, []);
  await datos.escribirRegistros(fbeto, 'beto', [{ coleccion: 'subjects', id: 's1', data: { name: 'De Beto' } }]);
  const r = await datos.eliminarDatosDeUsuario(fa, 'ana');
  assert.equal(r.documentos, ops.length + 1);
  assert.equal(await datos.leerPerfil(fa, 'ana'), null);
  assert.deepEqual(await datos.leerTodo(fa, 'ana'), []);
  assert.equal((await datos.leerColeccion(fbeto, 'beto', 'subjects')).length, 1, 'lo de Beto sigue ahí');
  assert.ok(await datos.leerPerfil(fbeto, 'beto'));
  // Beto no puede borrar lo de Ana (lo comprueba el cliente antes de llegar a las reglas)
  await assert.rejects(datos.eliminarDatosDeUsuario(fbeto, 'ana'), e => e.code === 'permission-denied');
});

test('aislamiento: Beto no puede leer, listar ni escribir lo que UniTrack guardó para Ana', async () => {
  const fa = sesion('ana', 'ana@example.com');
  await datos.asegurarPerfil(fa, fa.auth.currentUser, {});
  await datos.escribirRegistros(fa, 'ana', [{ coleccion: 'subjects', id: 's1', data: { name: 'Privada' } }]);
  const beto = env.authenticatedContext('beto', { email: 'beto@example.com' }).firestore();
  await assertFails(FS.getDoc(FS.doc(beto, 'users/ana')));
  await assertFails(FS.getDoc(FS.doc(beto, 'users/ana/subjects/s1')));
  await assertFails(FS.getDocs(FS.collection(beto, 'users/ana/subjects')));
  await assertFails(FS.setDoc(FS.doc(beto, 'users/ana/subjects/s2'), { id: 's2', schemaVersion: 1, updatedAt: FS.serverTimestamp(), deleted: false, data: {} }));
  await assertFails(FS.deleteDoc(FS.doc(beto, 'users/ana/subjects/s1')));
  // el servicio de UniTrack tampoco deja a Beto pedir datos de Ana (comprobación en el cliente, antes de llegar a las reglas)
  await assert.rejects(datos.leerColeccion(sesion('beto', 'beto@example.com'), 'ana', 'subjects'), e => e.code === 'permission-denied');
});

test('datos institucionales: UniTrack los lee con sesión pero no tiene forma de escribirlos; las reglas lo impiden', async () => {
  await env.withSecurityRulesDisabled(async c => { await FS.setDoc(FS.doc(c.firestore(), 'institutionalCalendar/2026'), { titulo: 'Calendario' }); });
  const fb = sesion('ana', 'ana@example.com');
  const l = await datos.leerInstitucional(fb, 'institutionalCalendar');
  assert.deepEqual(l.map(x => x.id), ['2026']);
  await assertFails(FS.setDoc(FS.doc(fb.db, 'institutionalCalendar/2026'), { titulo: 'Hackeado' }));
  await assertFails(FS.deleteDoc(FS.doc(fb.db, 'institutionalCalendar/2026')));
  const sin = env.unauthenticatedContext().firestore();
  await assertFails(FS.getDocs(FS.collection(sin, 'institutionalCalendar')));
});
