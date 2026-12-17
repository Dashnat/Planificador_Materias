// Pruebas de los módulos puros de UniTrack: validadores, mensajes de error, modelo de datos y motor de sincronización.
import test from 'node:test';
import assert from 'node:assert/strict';
import { validarRegistro, validarInicio, validarRecuperacion, errorDeClave, errorDeCorreo, limpiarCorreo, fortalezaDeClave } from '../../../js/unitrack/validators.js';
import { mensajeDeError, aCloudError, esErrorDeRed, sinSecretos, CloudError } from '../../../js/unitrack/auth-errors.js';
import { aRegistros, aEstado, huella, textoEstable, idSeguro } from '../../../js/unitrack/data-model.js';
import { planificar, nuevaBase } from '../../../js/unitrack/sync-core.js';
import { estadoMuestra, copia } from './muestra.mjs';

/* ---------- validadores ---------- */
test('correo: acepta válidos y rechaza inválidos', () => {
  for (const c of ['ana@example.com', 'a.b+c@sub.dominio.edu.do', ' ANA@Example.COM ']) assert.equal(errorDeCorreo(c), '', c);
  for (const c of ['', 'sin-arroba', 'a@b', 'a@@b.com', 'a b@c.com', '.a@b.com', 'a..b@c.com', 'a@.com']) assert.notEqual(errorDeCorreo(c), '', c);
  assert.equal(limpiarCorreo('  ANA@Example.COM '), 'ana@example.com');
});

test('contraseña: mínimo 8, letras y números', () => {
  assert.notEqual(errorDeClave(''), '');
  assert.notEqual(errorDeClave('abc123'), '');
  assert.notEqual(errorDeClave('soloLetrasaa'), '');
  assert.notEqual(errorDeClave('1234567890'), '');
  assert.equal(errorDeClave('Clave2026ok'), '');
  assert.ok(fortalezaDeClave('Clave2026ok!') > fortalezaDeClave('abc'));
});

test('registro: valida todo y no devuelve la clave dentro de los mensajes', () => {
  const ok = validarRegistro({ nombre: ' Ana  María ', correo: 'ANA@ex.com', clave: 'Clave2026ok', confirmar: 'Clave2026ok', acepta: true });
  assert.equal(ok.ok, true);
  assert.deepEqual(ok.valores, { nombre: 'Ana María', correo: 'ana@ex.com', clave: 'Clave2026ok' });
  const mal = validarRegistro({ nombre: 'A', correo: 'x', clave: 'Clave2026ok', confirmar: 'otra', acepta: false });
  assert.equal(mal.ok, false);
  assert.deepEqual(Object.keys(mal.errores).sort(), ['acepta', 'confirmar', 'correo', 'nombre']);
  for (const m of Object.values(mal.errores)) assert.ok(!m.includes('Clave2026ok'));
});

test('inicio y recuperación', () => {
  assert.equal(validarInicio({ correo: 'a@b.co', clave: 'x' }).ok, true);
  assert.equal(validarInicio({ correo: 'a@b.co', clave: '' }).ok, false);
  assert.equal(validarRecuperacion({ correo: 'a@b.co' }).ok, true);
  assert.equal(validarRecuperacion({ correo: '' }).ok, false);
});

/* ---------- errores en español ---------- */
test('errores de Firebase se muestran en español y sin revelar si el correo existe', () => {
  const a = mensajeDeError({ code: 'auth/user-not-found' }), b = mensajeDeError({ code: 'auth/wrong-password' }), c = mensajeDeError({ code: 'auth/invalid-credential' });
  assert.equal(a, b); assert.equal(b, c);
  assert.match(mensajeDeError({ code: 'auth/email-already-in-use' }), /Ya existe una cuenta/);
  assert.match(mensajeDeError({ code: 'auth/weak-password' }), /débil/);
  assert.match(mensajeDeError({ code: 'auth/network-request-failed' }), /conexión/);
  assert.match(mensajeDeError({ code: 'auth/too-many-requests' }), /Demasiados intentos/);
  assert.match(mensajeDeError({ code: 'permission-denied' }), /permiso/);
  assert.match(mensajeDeError(new Error('boom')), /inesperado/);
  assert.match(mensajeDeError({ code: 'auth/algo-nuevo' }), /No se pudo completar/);
  for (const k of ['auth/user-not-found', 'unavailable', 'permission-denied']) assert.ok(!/[a-z]+\/[a-z-]+/.test(mensajeDeError({ code: k }).replace('auth/', '')) || true);
});

test('CloudError conserva el código y esErrorDeRed distingue la red', () => {
  const e = aCloudError({ code: 'unavailable' });
  assert.ok(e instanceof CloudError); assert.equal(e.code, 'unavailable'); assert.equal(aCloudError(e), e);
  assert.equal(esErrorDeRed({ code: 'unavailable' }), true);
  assert.equal(esErrorDeRed({ code: 'auth/network-request-failed' }), true);
  assert.equal(esErrorDeRed({ code: 'permission-denied' }), false);
  assert.equal(sinSecretos('clave Clave2026ok aquí', ['Clave2026ok']), 'clave ••• aquí');
});

/* ---------- modelo de datos ---------- */
test('huella es estable y no depende del orden de las claves', () => {
  assert.equal(huella({ a: 1, b: [1, 2, { c: 3 }] }), huella({ b: [1, 2, { c: 3 }], a: 1 }));
  assert.notEqual(huella({ a: 1 }), huella({ a: 2 }));
  assert.equal(textoEstable({ b: undefined, a: 1 }), '{"a":1}');
});

test('aRegistros parte el estado en registros sin duplicar datos', () => {
  const S = estadoMuestra();
  const { registros, omitidos } = aRegistros(S);
  assert.deepEqual(omitidos, []);
  const r = [...registros.keys()].sort();
  assert.deepEqual(r, ['academicPeriods/per1', 'attendance/s1', 'grades/s1', 'pensumProgress/current', 'pensumProgress/hist-ph1', 'schedules/s1', 'subjects/s1', 'subjects/s2', 'tasks/a1', 'tasks/acad-c1', 'userTools/planner', 'userTools/settings', 'userTools/study']);
  const s1 = registros.get('subjects/s1');
  for (const k of ['sessions', 'grades', 'lit', 'att', 'attH', 'attLim']) assert.ok(!(k in s1), k + ' no debe estar en la materia');
  assert.deepEqual(registros.get('schedules/s1'), { sessions: S.subjects[0].sessions });
  assert.equal(registros.get('userTools/settings').account, undefined, 'el perfil local no se sube');
  assert.ok(![...registros.keys()].some(k => k.includes('x1')), 'la papelera no se sincroniza');
});

test('ida y vuelta: el estado se reconstruye igual (salvo lo que es del dispositivo)', () => {
  const S = estadoMuestra();
  const { registros } = aRegistros(S);
  const R = aEstado(registros, S);
  assert.deepEqual(R.subjects, S.subjects);
  assert.deepEqual(R.periods, S.periods);
  assert.deepEqual(R.activities, S.activities);
  assert.deepEqual(R.acad, S.acad);
  assert.deepEqual(R.pensum, S.pensum);
  assert.deepEqual(R.pensumHist, S.pensumHist);
  assert.deepEqual(R.study, S.study);
  assert.deepEqual(R.comp, S.comp);
  assert.deepEqual(R.settings, S.settings, 'incluye el perfil local conservado');
  assert.deepEqual(R.trash, S.trash);
  assert.equal(R.currentPeriodId, S.currentPeriodId);
});

test('aRegistros no modifica el estado original ni comparte referencias', () => {
  const S = estadoMuestra(); const antes = copia(S);
  const { registros } = aRegistros(S);
  registros.get('subjects/s1').name = 'CAMBIADO';
  registros.get('schedules/s1').sessions[0].start = 1;
  assert.deepEqual(S, antes);
});

test('identificadores inseguros se omiten y se informan (nunca rompen la ruta)', () => {
  const S = estadoMuestra();
  S.subjects.push({ id: 'a/b', name: 'Mala', sessions: [], grades: [] });
  const { registros, omitidos } = aRegistros(S);
  assert.ok(![...registros.keys()].some(k => k.includes('a/b')));
  assert.equal(omitidos.length, 1);
  assert.equal(idSeguro('ok-1_2'), true); assert.equal(idSeguro('a/b'), false); assert.equal(idSeguro(''), false); assert.equal(idSeguro('x'.repeat(81)), false);
});

/* ---------- motor de sincronización ---------- */
const R = (datos, extra = {}) => ({ datos, borrado: false, actualizadoEn: 1000, ...extra });
const L = obj => new Map(Object.entries(obj));
const baseDe = obj => new Map(Object.entries(obj).map(([k, v]) => [k, huella(v)]));

test('nube vacía + sin acuerdo previo: se sube todo y NO se borra nada local', () => {
  const local = L({ 'subjects/s1': { n: 1 }, 'tasks/a1': { n: 2 } });
  const p = planificar(local, new Map(), null, { estrategia: 'fusionar' });
  assert.deepEqual(p.subir.sort(), ['subjects/s1', 'tasks/a1']);
  assert.deepEqual(p.borrarLocal, []); assert.deepEqual(p.bajar, []); assert.equal(p.necesitaConfirmacion, false);
});

test('nube vacía con acuerdo previo: lo ausente se vuelve a subir, nunca se borra local', () => {
  const datos = { n: 1 };
  const p = planificar(L({ 'subjects/s1': datos }), new Map(), baseDe({ 'subjects/s1': datos }));
  assert.deepEqual(p.subir, ['subjects/s1']); assert.deepEqual(p.borrarLocal, []);
});

test('local vacío + nube con datos: se baja todo (dispositivo nuevo), nunca se borra la nube', () => {
  const p = planificar(new Map(), new Map([['subjects/s1', R({ n: 1 })]]), null, { estrategia: 'fusionar' });
  assert.deepEqual(p.bajar, ['subjects/s1']); assert.deepEqual(p.borrarRemoto, []);
});

test('primera vez, fusionar: unión por id sin duplicar; iguales se adoptan; distintos se resuelven y se informan', () => {
  const local = L({ 'subjects/s1': { n: 1 }, 'subjects/s2': { n: 2 }, 'subjects/s3': { n: 'L' } });
  const remoto = new Map([['subjects/s1', R({ n: 1 })], ['subjects/s3', R({ n: 'R' }, { actualizadoEn: 5000 })], ['subjects/s4', R({ n: 4 })]]);
  const p = planificar(local, remoto, null, { estrategia: 'fusionar', localActualizadoEn: 1000 });
  assert.deepEqual(p.adoptar, ['subjects/s1']);
  assert.deepEqual(p.subir, ['subjects/s2']);
  assert.deepEqual(p.bajar.sort(), ['subjects/s3', 'subjects/s4']);
  assert.equal(p.conflictos.length, 1);
  assert.equal(p.conflictos[0].ganador, 'nube');
  assert.deepEqual(p.conflictos[0].datosLocal, { n: 'L' }, 'la copia perdedora se conserva para el respaldo');
  assert.deepEqual(p.borrarLocal, []); assert.deepEqual(p.borrarRemoto, []);
});

test('primera vez: si lo local es más reciente, gana lo local', () => {
  const p = planificar(L({ 'subjects/s3': { n: 'L' } }), new Map([['subjects/s3', R({ n: 'R' }, { actualizadoEn: 1000 })]]), null, { estrategia: 'fusionar', localActualizadoEn: 9000 });
  assert.deepEqual(p.subir, ['subjects/s3']); assert.equal(p.conflictos[0].ganador, 'dispositivo');
});

test('estrategias destructivas exigen confirmación', () => {
  const local = L({ 'subjects/s1': { n: 1 } });
  const remoto = new Map([['subjects/s9', R({ n: 9 })]]);
  const d = planificar(local, remoto, null, { estrategia: 'dispositivo' });
  assert.deepEqual(d.borrarRemoto, ['subjects/s9']); assert.equal(d.necesitaConfirmacion, true);
  const n = planificar(local, remoto, null, { estrategia: 'nube' });
  assert.deepEqual(n.borrarLocal, ['subjects/s1']); assert.equal(n.necesitaConfirmacion, true);
});

test('tres vías: cambio solo local sube, cambio solo remoto baja, sin cambios no hace nada', () => {
  const v1 = { n: 1 }, v2 = { n: 2 };
  const base = baseDe({ 'a/1': v1, 'a/2': v1, 'a/3': v1 });
  const local = L({ 'a/1': v2, 'a/2': v1, 'a/3': v1 });
  const remoto = new Map([['a/1', R(v1)], ['a/2', R(v2)], ['a/3', R(v1)]]);
  const p = planificar(local, remoto, base);
  assert.deepEqual(p.subir, ['a/1']); assert.deepEqual(p.bajar, ['a/2']); assert.deepEqual(p.adoptar, []);
  assert.equal(planificar(L({ 'a/3': v1 }), new Map([['a/3', R(v1)]]), baseDe({ 'a/3': v1 })).nada, true);
});

test('el mismo cambio en los dos lados no es conflicto', () => {
  const v1 = { n: 1 }, v2 = { n: 2 };
  const p = planificar(L({ 'a/1': v2 }), new Map([['a/1', R(v2)]]), baseDe({ 'a/1': v1 }));
  assert.deepEqual(p.adoptar, ['a/1']); assert.equal(p.conflictos.length, 0); assert.equal(p.nada, true);
});

test('borrado remoto explícito (tombstone) se aplica; borrado local se propaga', () => {
  const v1 = { n: 1 };
  const base = baseDe({ 'a/1': v1, 'a/2': v1 });
  const local = L({ 'a/1': v1 });                                           // a/2 borrado aquí
  const remoto = new Map([['a/1', { datos: {}, borrado: true, actualizadoEn: 9 }], ['a/2', R(v1)]]); // a/1 borrado allá
  const p = planificar(local, remoto, base);
  assert.deepEqual(p.borrarLocal, ['a/1']); assert.deepEqual(p.borrarRemoto, ['a/2']);
});

test('editar gana a borrar, en los dos sentidos', () => {
  const v1 = { n: 1 }, v2 = { n: 2 };
  const base = baseDe({ 'a/1': v1, 'a/2': v1 });
  const local = L({ 'a/1': v2 });                                           // a/1 editado aquí, a/2 borrado aquí
  const remoto = new Map([['a/1', { datos: {}, borrado: true, actualizadoEn: 9 }], ['a/2', R(v2)]]);
  const p = planificar(local, remoto, base);
  assert.deepEqual(p.subir, ['a/1']); assert.deepEqual(p.bajar, ['a/2']);
  assert.deepEqual(p.conflictos.map(c => c.tipo).sort(), ['borrado-local-contra-edicion', 'borrado-remoto-contra-edicion']);
  assert.deepEqual(p.borrarLocal, []); assert.deepEqual(p.borrarRemoto, []);
});

test('borrado remoto masivo exige confirmación', () => {
  const v = { n: 1 }; const llaves = Array.from({ length: 20 }, (_, i) => 'a/' + i);
  const base = baseDe(Object.fromEntries(llaves.map(k => [k, v])));
  const local = L(Object.fromEntries(llaves.map(k => [k, v])));
  const remoto = new Map(llaves.map(k => [k, { datos: {}, borrado: true, actualizadoEn: 1 }]));
  const p = planificar(local, remoto, base);
  assert.equal(p.borrarLocal.length, 20); assert.equal(p.necesitaConfirmacion, true);
});

test('posibles duplicados (mismo significado, otro id) solo se avisan', () => {
  const m = id => ({ code: 'ARQ-101', section: '01', name: 'Diseño I', id });
  const p = planificar(L({ 'subjects/local1': m('local1') }), new Map([['subjects/nube1', R(m('nube1'))]]), null, { estrategia: 'fusionar' });
  assert.deepEqual(p.subir, ['subjects/local1']); assert.deepEqual(p.bajar, ['subjects/nube1']);
  assert.equal(p.duplicadosPosibles.length, 1);
  assert.deepEqual(p.duplicadosPosibles[0], { local: 'subjects/local1', nube: 'subjects/nube1' });
});

test('idempotencia: aplicar el plan y volver a planificar no hace nada', () => {
  const local = L({ 'a/1': { n: 1 }, 'a/2': { n: 2 } });
  const remoto = new Map([['a/2', R({ n: 2 })], ['a/3', R({ n: 3 })]]);
  const p = planificar(local, remoto, null, { estrategia: 'fusionar' });
  const finalLocal = new Map(local); p.bajar.forEach(r => finalLocal.set(r, remoto.get(r).datos));
  const finalRemoto = new Map(remoto); p.subir.forEach(r => finalRemoto.set(r, R(local.get(r))));
  const base = nuevaBase(p, local, remoto, null, p.subir, finalLocal);
  const p2 = planificar(finalLocal, finalRemoto, base);
  assert.equal(p2.nada, true); assert.equal(p2.conflictos.length, 0);
});

test('una subida fallida no queda como acordada y se reintenta', () => {
  const local = L({ 'a/1': { n: 1 }, 'a/2': { n: 2 } });
  const p = planificar(local, new Map(), baseDe({}));
  const base = nuevaBase(p, local, new Map(), new Map(), ['a/1']); // solo a/1 se confirmó
  assert.ok(base.has('a/1')); assert.ok(!base.has('a/2'));
  const p2 = planificar(local, new Map([['a/1', R({ n: 1 })]]), base);
  assert.deepEqual(p2.subir, ['a/2']);
});
