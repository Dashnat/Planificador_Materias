// Pruebas de firestore.rules con el EMULADOR de Firestore.
// ⚠ NO EJECUTADAS todavía: el emulador necesita Java 11 o superior y el equipo donde se escribieron solo tiene Java 8.
//   Están listas para correrse (ver README.md). Hasta entonces, las reglas solo tienen las comprobaciones estáticas de
//   tests/firebase/test_reglas_estaticas.py y la prueba manual en el «Simulador de reglas» de Firebase Console.
import test, { before, after, beforeEach } from 'node:test';
import { readFileSync } from 'node:fs';
import { initializeTestEnvironment, assertFails, assertSucceeds } from '@firebase/rules-unit-testing';
import { doc, getDoc, setDoc, updateDoc, deleteDoc, getDocs, collection, serverTimestamp, setLogLevel } from 'firebase/firestore';

setLogLevel('error');
let env;
before(async () => {
  env = await initializeTestEnvironment({ projectId: 'demo-unitrack', firestore: { rules: readFileSync(new URL('../../../firestore.rules', import.meta.url), 'utf8'), host: '127.0.0.1', port: 8080 } });
});
after(async () => { await env.cleanup(); });
beforeEach(async () => { await env.clearFirestore(); });

const ana = () => env.authenticatedContext('ana', { email: 'Ana@Example.com' }).firestore();
const beto = () => env.authenticatedContext('beto', { email: 'beto@example.com' }).firestore();
const anonimo = () => env.unauthenticatedContext().firestore();

const perfil = (extra = {}) => ({ schemaVersion: 1, displayName: 'Ana', email: 'ana@example.com', career: 'Arquitectura', createdAt: serverTimestamp(), updatedAt: serverTimestamp(), preferences: {}, onboarding: { completed: false }, ...extra });
const sobre = (id, data = { n: 1 }, extra = {}) => ({ id, schemaVersion: 1, updatedAt: serverTimestamp(), deleted: false, data, ...extra });

test('perfil: el dueño lo crea y lo lee; otro usuario o anónimo no', async () => {
  await assertSucceeds(setDoc(doc(ana(), 'users/ana'), perfil()));
  await assertSucceeds(getDoc(doc(ana(), 'users/ana')));
  await assertFails(getDoc(doc(beto(), 'users/ana')));
  await assertFails(getDoc(doc(anonimo(), 'users/ana')));
  await assertFails(setDoc(doc(beto(), 'users/ana'), perfil()));
});

test('perfil: no se pueden listar perfiles', async () => {
  await assertFails(getDocs(collection(ana(), 'users')));
});

test('perfil: no se pueden agregar roles ni campos desconocidos', async () => {
  await assertFails(setDoc(doc(ana(), 'users/ana'), perfil({ role: 'admin' })));
  await assertFails(setDoc(doc(ana(), 'users/ana'), perfil({ isAdmin: true })));
  await assertFails(setDoc(doc(ana(), 'users/ana'), perfil({ extra: 1 })));
});

test('perfil: el correo debe ser el de la cuenta; createdAt no cambia', async () => {
  await assertFails(setDoc(doc(ana(), 'users/ana'), perfil({ email: 'otro@example.com' })));
  await assertSucceeds(setDoc(doc(ana(), 'users/ana'), perfil()));
  await assertFails(updateDoc(doc(ana(), 'users/ana'), { role: 'admin', updatedAt: serverTimestamp() }));
  await assertFails(updateDoc(doc(ana(), 'users/ana'), { createdAt: new Date(0), updatedAt: serverTimestamp() }));
  await assertSucceeds(updateDoc(doc(ana(), 'users/ana'), { career: 'Medicina', updatedAt: serverTimestamp() }));
});

test('registros: el dueño lee y escribe sus colecciones con sobre válido', async () => {
  for (const c of ['subjects', 'schedules', 'tasks', 'grades', 'attendance', 'academicPeriods', 'pensumProgress', 'userTools']) {
    await assertSucceeds(setDoc(doc(ana(), `users/ana/${c}/x1`), sobre('x1')));
    await assertSucceeds(getDoc(doc(ana(), `users/ana/${c}/x1`)));
  }
  await assertSucceeds(getDocs(collection(ana(), 'users/ana/subjects')));
  await assertSucceeds(deleteDoc(doc(ana(), 'users/ana/subjects/x1')));
});

test('registros: aislamiento entre usuarios y anónimos', async () => {
  await assertSucceeds(setDoc(doc(ana(), 'users/ana/subjects/s1'), sobre('s1')));
  await assertFails(getDoc(doc(beto(), 'users/ana/subjects/s1')));
  await assertFails(getDocs(collection(beto(), 'users/ana/subjects')));
  await assertFails(setDoc(doc(beto(), 'users/ana/subjects/s2'), sobre('s2')));
  await assertFails(deleteDoc(doc(beto(), 'users/ana/subjects/s1')));
  await assertFails(getDoc(doc(anonimo(), 'users/ana/subjects/s1')));
});

test('registros: sobre inválido, colecciones desconocidas e ids raros se rechazan', async () => {
  await assertFails(setDoc(doc(ana(), 'users/ana/subjects/s1'), sobre('otro')));                   // id distinto del documento
  await assertFails(setDoc(doc(ana(), 'users/ana/subjects/s1'), sobre('s1', { n: 1 }, { role: 'admin' })));
  await assertFails(setDoc(doc(ana(), 'users/ana/subjects/s1'), sobre('s1', 'no-es-mapa')));
  await assertFails(setDoc(doc(ana(), 'users/ana/subjects/s1'), sobre('s1', { n: 1 }, { updatedAt: new Date(0) })));
  await assertFails(setDoc(doc(ana(), 'users/ana/admins/s1'), sobre('s1')));
  await assertFails(setDoc(doc(ana(), 'users/ana/subjects/' + 'x'.repeat(81)), sobre('x'.repeat(81))));
});

test('instituciones: lectura con sesión; ninguna escritura desde el cliente', async () => {
  await env.withSecurityRulesDisabled(async ctx => { await setDoc(doc(ctx.firestore(), 'institutionalCalendar/2026'), { ok: true }); });
  await assertSucceeds(getDoc(doc(ana(), 'institutionalCalendar/2026')));
  await assertFails(getDoc(doc(anonimo(), 'institutionalCalendar/2026')));
  await assertFails(setDoc(doc(ana(), 'institutionalCalendar/2026'), { ok: false }));
  await assertFails(setDoc(doc(ana(), 'pensums/p1'), { ok: false }));
  await assertFails(deleteDoc(doc(ana(), 'publishedResources/r1')));
});

test('todo lo demás está denegado', async () => {
  await assertFails(setDoc(doc(ana(), 'admins/ana'), { admin: true }));
  await assertFails(getDoc(doc(ana(), 'cualquierCosa/x')));
});
