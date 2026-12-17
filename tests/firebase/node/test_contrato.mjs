// Contrato entre lo que genera UniTrack y lo que exige firestore.rules.
// El Firestore falso ejecuta el TEXTO REAL de firestore.rules con el intérprete (no el emulador oficial): si el cliente enviara algo que las
// reglas rechazan, estas pruebas lo mostrarían (FB.denegados). Cubre las operaciones legítimas de la app, no solo los casos de seguridad.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as fakeApp from '../fake_sdk/firebase-app.js';
import * as fakeAuth from '../fake_sdk/firebase-auth.js';
import * as fakeFs from '../fake_sdk/firebase-firestore.js';
import { S as FB, reiniciar } from '../fake_sdk/fake-state.js';
import { getFirebase, reiniciarSdkParaPruebas } from '../../../js/unitrack/sdk.js';
import * as auth from '../../../js/unitrack/auth-service.js';
import * as datos from '../../../js/unitrack/firestore-service.js';
import { sincronizar } from '../../../js/unitrack/sync-service.js';
import { aRegistros } from '../../../js/unitrack/data-model.js';
import { estadoMuestra, copia } from './muestra.mjs';

const MODS = { 'firebase-app': fakeApp, 'firebase-auth': fakeAuth, 'firebase-firestore': fakeFs };
const importador = url => Promise.resolve(MODS[url.split('/').pop().replace('.js', '')]);
const CLAVE = 'Clave2026ok';
const REGLAS = readFileSync(new URL('../../../firestore.rules', import.meta.url), 'utf8');

async function conCuenta() {
  reiniciar(); reiniciarSdkParaPruebas();
  const fb = await getFirebase(importador);
  const u = await auth.registrar(fb, { nombre: 'Ana Prueba', correo: 'Ana@Example.com', clave: CLAVE, confirmar: CLAVE, acepta: true });
  return { fb, uid: u.uid, usuario: u };
}
function dispositivo(estado) {
  let Sx = copia(estado); const meta = { m: null };
  return { get S() { return Sx; }, meta, ctx: { leerEstado: () => Sx, aplicarEstado: x => { Sx = { ...x, updatedAt: (Sx.updatedAt || 0) + 1 }; }, respaldar: () => {}, leerMeta: () => meta.m, guardarMeta: m => { meta.m = m; }, ahora: () => 12345 } };
}
const vacio = () => ({ v: 2, settings: {}, periods: [], subjects: [], activities: [], acad: [], pensum: null, pensumHist: [], trash: [], currentPeriodId: '', updatedAt: 0, study: {}, comp: {} });

/* Estado «máximo»: todas las clases de registros que sincroniza UniTrack, con ids reales de la app (uuid, acad-, hist-). */
function estadoMaximo() {
  const e = estadoMuestra();
  e.periods.push({ id: '0b9c1a6e-4f2d-4c3a-9d1e-5a7b8c9d0e1f', name: '2027-1', start: '2027-01-10', end: '2027-04-30' });
  e.pensumHist.push({ id: 'hist-ya-con-prefijo', at: 5, name: 'Otro', snap: { subjects: [{ code: 'X', name: 'Y' }] } });
  e.acad.push({ id: 'k3f9z2-a1b2c3', name: 'Otra', date: '2026-12-01', kind: 'acad' });
  e.settings.theme = 'oscuro'; e.study.log.push({ date: '2026-10-01', min: 30, sub: 's1' });
  return e;
}

test('contrato: las colecciones que genera data-model están todas permitidas por firestore.rules (y no hay otras)', () => {
  const m = REGLAS.match(/function collAllowed\(\)[\s\S]*?return coll in \[([^\]]+)\]/);
  assert.ok(m, 'no se encontró collAllowed() en firestore.rules');
  const enReglas = m[1].split(',').map(s => s.trim().replace(/['"]/g, '')).sort();
  const usadas = new Set([...aRegistros(estadoMaximo()).registros.keys()].map(r => r.split('/')[0]));
  assert.ok(usadas.size >= 6, 'la muestra máxima debería tocar casi todas las colecciones: ' + [...usadas]);
  for (const c of usadas) assert.ok(enReglas.includes(c), `data-model genera la colección «${c}» que las reglas no permiten`);
  assert.deepEqual(enReglas, ['academicPeriods', 'attendance', 'grades', 'pensumProgress', 'schedules', 'subjects', 'tasks', 'userTools']);
});

test('contrato: una sincronización completa (alta, edición, borrado lógico, otro dispositivo) no recibe NINGÚN rechazo de las reglas', async () => {
  const { fb, uid } = await conCuenta();
  const A = dispositivo(estadoMaximo()), B = dispositivo(vacio());
  const r1 = await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(r1.ok, true, JSON.stringify(r1.error));
  assert.deepEqual(r1.informe.rechazados, [], 'ningún registro de la muestra debe ser rechazado por el cliente');
  assert.equal((await sincronizar(fb, uid, B.ctx, { estrategia: 'fusionar' })).ok, true);
  // edición en B, borrado lógico en B de una materia y de una actividad, y vuelta a A
  B.S.subjects[0].name = 'Editada'; B.S.subjects = B.S.subjects.filter(s => s.id !== 's2'); B.S.activities = []; B.S.updatedAt += 10;
  assert.equal((await sincronizar(fb, uid, B.ctx, {})).ok, true);
  assert.equal((await sincronizar(fb, uid, A.ctx, {})).ok, true);
  assert.equal(A.S.subjects.some(s => s.id === 's2'), false);
  assert.deepEqual(FB.denegados || [], [], 'las reglas rechazaron operaciones legítimas: ' + JSON.stringify(FB.denegados));
  assert.ok(FB.log.length > 20);
  assert.ok(FB.log.every(x => x.ruta === 'users/' + uid || x.ruta.startsWith('users/' + uid + '/')));
});

test('contrato: perfil con correo en mayúsculas en la cuenta, actualización y relectura pasan por las reglas', async () => {
  const { fb, usuario } = await conCuenta();
  const r = await datos.asegurarPerfil(fb, usuario, { career: 'Arquitectura' });
  assert.equal(r.creado, true, JSON.stringify(r.error));
  await datos.actualizarPerfil(fb, usuario.uid, { career: 'Medicina', displayName: 'Ana M.' });
  const p = await datos.leerPerfil(fb, usuario.uid);
  assert.equal(p.career, 'Medicina'); assert.equal(p.email, 'ana@example.com');
  assert.deepEqual(FB.denegados || [], []);
});

test('perfil: si otro dispositivo lo creó justo antes, se usa el existente y NO queda «pendiente»', async () => {
  const { fb, usuario } = await conCuenta();
  assert.equal((await datos.asegurarPerfil(fb, usuario, { career: 'Arquitectura' })).creado, true);
  FB.opts.ocultarLecturas = 1;               // este dispositivo todavía «no ve» el perfil que ya existe
  const r = await datos.asegurarPerfil(fb, usuario, { career: 'Otra' });
  assert.equal(r.pendiente, false, JSON.stringify(r.error)); assert.equal(r.creado, false);
  assert.equal(r.perfil.career, 'Arquitectura', 'se conserva el perfil original, no se sobrescribe');
});

test('registros: uno con datos imposibles de guardar se aísla y el resto se escribe (no aborta toda la sincronización)', async () => {
  const { fb, uid } = await conCuenta();
  const r = await datos.escribirRegistros(fb, uid, [
    { coleccion: 'subjects', id: 'ok1', data: { name: 'A' } },
    { coleccion: 'subjects', id: 'malo', data: { matriz: [[1, 2], [3]] } },          // lista dentro de lista: Firestore no la admite
    { coleccion: 'subjects', id: 'malo2', data: { 'a/b': 1 } },                       // nombre de campo no válido
    { coleccion: 'tasks', id: 'ok2', data: { name: 'B' } },
  ]);
  assert.deepEqual(r.hechos.sort(), ['subjects/ok1', 'tasks/ok2']);
  assert.deepEqual(r.rechazados.map(x => x.ruta).sort(), ['subjects/malo', 'subjects/malo2']);
  assert.ok(r.rechazados.every(x => typeof x.motivo === 'string' && x.motivo.length > 3));
});

test('registros: un documento de más de ~900 KB se rechaza solo a él (límite de 1 MiB de Firestore)', async () => {
  const { fb, uid } = await conCuenta();
  const grande = { texto: 'x'.repeat(950000) }, justo = { texto: 'x'.repeat(850000) };
  const r = await datos.escribirRegistros(fb, uid, [{ coleccion: 'subjects', id: 'g', data: grande }, { coleccion: 'subjects', id: 'j', data: justo }, { coleccion: 'subjects', id: 'p', data: { a: 1 } }]);
  assert.deepEqual(r.hechos.sort(), ['subjects/j', 'subjects/p']);
  assert.deepEqual(r.rechazados.map(x => x.ruta), ['subjects/g']);
  assert.match(r.rechazados[0].motivo, /grande|1 MB/i);
});

test('sync: un registro no guardable en la nube se informa, no impide sincronizar el resto y no se pierde en local', async () => {
  const { fb, uid } = await conCuenta();
  const e = estadoMuestra(); e.subjects[1].lit = 'ok'; e.subjects[1].matriz = [[1], [2]];   // lista dentro de lista en una materia
  const A = dispositivo(e);
  const r = await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(r.ok, true);
  assert.ok(r.informe.rechazados.length >= 1, 'debería informar el registro rechazado');
  assert.ok(r.informe.subidos >= 8, 'el resto sí se sube');
  assert.equal(A.S.subjects.length, 2, 'nada se borra en local');
  // al siguiente intento el registro vuelve a estar pendiente (no se dio por acordado)
  const r2 = await sincronizar(fb, uid, A.ctx, {});
  assert.ok(r2.informe.rechazados.length >= 1);
});

test('reglas sin publicar: nada se escribe y el cliente lo informa (deny-all)', async () => {
  const { fb, uid } = await conCuenta();
  FB.opts.denyFirestore = true;
  const A = dispositivo(estadoMuestra());
  const r = await sincronizar(fb, uid, A.ctx, { estrategia: 'fusionar' });
  assert.equal(r.ok, false); assert.equal(r.error.code, 'permission-denied');
  assert.equal(A.S.subjects.length, 2);
});
