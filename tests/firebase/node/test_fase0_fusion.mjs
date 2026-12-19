// Fase 0 · fusión de tres vías por campo: cambios que no chocan se unen; los que chocan se resuelven solos o se PREGUNTAN según el riesgo.
import test from 'node:test';
import assert from 'node:assert/strict';
import { fusionarRegistro, resolverConflictos, claveConflicto, politicaDe } from '../../../js/unitrack/fusion.js';
import { textoEstable } from '../../../js/unitrack/data-model.js';

const F = (coleccion, id, base, local, remoto, o = {}) => fusionarRegistro({ base, local, remoto }, { coleccion, id, ...o });
const mismo = (a, b) => assert.equal(textoEstable(a), textoEstable(b));

test('política: notas, asistencia, materias, períodos y avance se preguntan; tareas y ajustes se resuelven solos', () => {
  for (const c of ['grades', 'attendance', 'subjects', 'schedules', 'academicPeriods', 'pensumProgress']) assert.equal(politicaDe(c, 'x'), 'preguntar', c);
  for (const c of ['tasks', 'userTools']) assert.equal(politicaDe(c, 'x'), 'automatica', c);
  assert.equal(politicaDe('pensumProgress', 'hist-1'), 'automatica');
  assert.equal(politicaDe('desconocida', 'x'), 'preguntar');
});

test('solo un lado cambió: se toma ese cambio, sin conflictos', () => {
  const b = { name: 'A', room: '1' };
  let r = F('subjects', 's', b, { name: 'B', room: '1' }, b);
  mismo(r.valor, { name: 'B', room: '1' }); assert.equal(r.conflictos.length, 0); assert.equal(r.cambiaRemoto, true); assert.equal(r.cambiaLocal, false);
  r = F('subjects', 's', b, b, { name: 'A', room: '2' });
  mismo(r.valor, { name: 'A', room: '2' }); assert.equal(r.cambiaLocal, true); assert.equal(r.cambiaRemoto, false);
});

test('campos distintos se unen aunque los dos lados cambiaran el registro', () => {
  const r = F('subjects', 's', { name: 'A', room: '1', prof: 'x' }, { name: 'B', room: '1', prof: 'x' }, { name: 'A', room: '2', prof: 'x' });
  mismo(r.valor, { name: 'B', room: '2', prof: 'x' });
  assert.equal(r.conflictos.length, 0); assert.equal(r.cambiaLocal && r.cambiaRemoto, true);
});

test('el mismo cambio en los dos lados no es conflicto', () => {
  const r = F('grades', 's1', { grades: [null, null, null, null] }, { grades: [80, null, null, null] }, { grades: [80, null, null, null] });
  assert.equal(r.conflictos.length, 0); assert.equal(r.cambiaLocal || r.cambiaRemoto, false);
});

test('NOTAS: casillas distintas se unen; la MISMA casilla con valores distintos se PREGUNTA y nada se pierde mientras tanto', () => {
  const b = { grades: [null, null, null, null], lit: '' };
  let r = F('grades', 's1', b, { grades: [80, null, null, null], lit: '' }, { grades: [null, 90, null, null], lit: '' });
  mismo(r.valor.grades, [80, 90, null, null]); assert.equal(r.pendientes.length, 0);
  r = F('grades', 's1', b, { grades: [80, null, null, null], lit: '' }, { grades: [75, null, null, null], lit: '' });
  assert.equal(r.pendientes.length, 1);
  assert.deepEqual(r.pendientes[0].ruta, ['grades', 0]);
  assert.equal(r.pendientes[0].local, 80); assert.equal(r.pendientes[0].remoto, 75);
  assert.equal(r.valor.grades[0], 80, 'provisional: lo de este dispositivo no se pierde');
  const dec = { [claveConflicto(r.pendientes[0])]: 'remoto' };
  mismo(resolverConflictos(r.valor, r.conflictos, dec).grades, [75, null, null, null]);
  mismo(resolverConflictos(r.valor, r.conflictos, { [claveConflicto(r.pendientes[0])]: 'local' }).grades, [80, null, null, null]);
});

test('ASISTENCIA: fechas distintas se unen; la misma fecha con otro estado se PREGUNTA', () => {
  const b = { att: { '2026-09-02': 'p' }, attH: {}, attLim: 25 };
  let r = F('attendance', 's1', b, { ...b, att: { '2026-09-02': 'p', '2026-09-09': 'a' } }, { ...b, att: { '2026-09-02': 'p', '2026-09-16': 'j' } });
  mismo(r.valor.att, { '2026-09-02': 'p', '2026-09-09': 'a', '2026-09-16': 'j' }); assert.equal(r.pendientes.length, 0);
  r = F('attendance', 's1', b, { ...b, att: { '2026-09-02': 'a' } }, { ...b, att: { '2026-09-02': 'j' } });
  assert.equal(r.pendientes.length, 1); assert.deepEqual(r.pendientes[0].ruta, ['att', '2026-09-02']);
  assert.equal(r.valor.att['2026-09-02'], 'a');
});

test('ASISTENCIA: quitar una marca en un lado y no tocarla en el otro la quita; borrar contra editar conserva la edición', () => {
  const b = { att: { d1: 'p', d2: 'a' }, attH: {}, attLim: 0 };
  let r = F('attendance', 's1', b, { ...b, att: { d1: 'p' } }, b);
  mismo(r.valor.att, { d1: 'p' });
  r = F('attendance', 's1', b, { ...b, att: { d1: 'p' } }, { ...b, att: { d1: 'p', d2: 'j' } });
  mismo(r.valor.att, { d1: 'p', d2: 'j' });
  assert.equal(r.conflictos.length, 1); assert.equal(r.conflictos[0].tipo, 'borrado-contra-edicion'); assert.equal(r.conflictos[0].pendiente, false);
});

test('HORARIO: sesiones se fusionan por id (alta, baja y edición independientes)', () => {
  const s = (id, day, room = 'A') => ({ id, day, start: 480, end: 600, room });
  const b = { sessions: [s('h1', 1), s('h2', 3)] };
  const r = F('schedules', 's1', b, { sessions: [s('h1', 1), s('h2', 3), s('h3', 5)] }, { sessions: [s('h1', 1, 'B'), s('h2', 3)] });
  mismo(r.valor.sessions.map(x => [x.id, x.room]), [['h1', 'B'], ['h2', 'A'], ['h3', 'A']]);
  assert.equal(r.conflictos.length, 0);
  const r2 = F('schedules', 's1', b, { sessions: [s('h1', 1)] }, b); // se quitó h2 aquí
  mismo(r2.valor.sessions.map(x => x.id), ['h1']);
});

test('MATERIAS: el mismo campo editado de dos formas se PREGUNTA (nombre, profesor…)', () => {
  const r = F('subjects', 's1', { name: 'Diseño I', prof: 'A' }, { name: 'Diseño 1', prof: 'A' }, { name: 'Taller I', prof: 'B' });
  assert.equal(r.pendientes.length, 1); assert.deepEqual(r.pendientes[0].ruta, ['name']);
  assert.equal(r.valor.prof, 'B', 'el campo que no chocó se toma de la nube');
});

test('AVANCE ACADÉMICO: los conjuntos de códigos se fusionan por altas y bajas respecto a la base', () => {
  const b = { passed: ['A', 'B'], plan: ['C'], conv: [], fail: [] };
  const r = F('pensumProgress', 'prog-arq__p1', b, { ...b, passed: ['A', 'B', 'C'], plan: [] }, { ...b, passed: ['A', 'B', 'D'], plan: ['C'] });
  mismo(r.valor.passed, ['A', 'B', 'C', 'D']); mismo(r.valor.plan, []);
  assert.equal(r.pendientes.length, 0);
  const q = F('pensumProgress', 'prog-arq__p1', b, { ...b, passed: ['A'] }, { ...b, passed: ['A', 'B', 'D'] });
  mismo(q.valor.passed, ['A', 'D']); // B se quitó en un lado y no cambió en el otro
});

test('AVANCE ACADÉMICO: un código no puede estar en dos estados; si cada dispositivo lo puso en uno distinto se PREGUNTA', () => {
  const b = { passed: [], plan: ['X'], conv: [], fail: [] };
  const r = F('pensumProgress', 'prog-arq__p1', b, { ...b, passed: ['X'], plan: [] }, { ...b, plan: [], fail: ['X'] });
  assert.equal(r.pendientes.length, 1); assert.equal(r.pendientes[0].tipo, 'estado-codigo');
  assert.ok(!(r.valor.passed.includes('X') && r.valor.fail.includes('X')));
  const dec = resolverConflictos(r.valor, r.conflictos, { [claveConflicto(r.pendientes[0])]: 'remoto' });
  mismo([dec.passed, dec.fail, dec.plan], [[], ['X'], []]);
});

test('AVANCE ACADÉMICO: equivalencias y letras (mapas) se fusionan por clave', () => {
  const b = { passed: [], plan: [], conv: [], fail: [], lit: { A: 'A' }, eq: { ARQ1: { c: 'x', p: 'y', n: 'n', at: 1 } } };
  const r = F('pensumProgress', 'prog-arq__p1', b, { ...b, lit: { A: 'A', B: 'B' } }, { ...b, eq: { ARQ1: b.eq.ARQ1, ARQ2: { c: 'x', p: 'y', n: 'm', at: 2 } } });
  mismo(Object.keys(r.valor.lit).sort(), ['A', 'B']); mismo(Object.keys(r.valor.eq).sort(), ['ARQ1', 'ARQ2']); assert.equal(r.pendientes.length, 0);
});

test('PENSUM CARGADO: sus materias se fusionan por código', () => {
  const m = (code, cr) => ({ code, name: code, cr });
  const b = { name: 'P', subjects: [m('A', 3), m('B', 3)], passed: [], plan: [], conv: [], fail: [] };
  const r = F('pensumProgress', 'current', b, { ...b, subjects: [m('A', 3), m('B', 3), m('C', 4)] }, { ...b, subjects: [m('A', 4), m('B', 3)] });
  mismo(r.valor.subjects.map(x => [x.code, x.cr]), [['A', 4], ['B', 3], ['C', 4]]);
});

test('TAREAS (automática): conflicto del mismo campo → gana el cambio más reciente y la copia perdedora queda registrada', () => {
  const b = { kind: 'activity', item: { id: 'a1', name: 'Entrega', done: false, date: '2026-10-05' } };
  const l = { kind: 'activity', item: { ...b.item, done: true } }, r2 = { kind: 'activity', item: { ...b.item, done: false, date: '2026-10-09' } };
  let r = F('tasks', 'a1', b, l, r2, { tLocal: 200, tRemoto: 100 });
  assert.equal(r.item === undefined, true);
  mismo(r.valor.item, { id: 'a1', name: 'Entrega', done: true, date: '2026-10-09' }); // la fecha (otro campo) se une; done lo decide el más reciente
  assert.equal(r.pendientes.length, 0);
  const c = r.conflictos.find(x => x.ruta.join('.') === 'item.done');
  assert.equal(c, undefined, 'done solo cambió en un lado: no es conflicto');
  const l2 = { kind: 'activity', item: { ...b.item, name: 'Entrega A' } }, r3 = { kind: 'activity', item: { ...b.item, name: 'Entrega B' } };
  r = F('tasks', 'a1', b, l2, r3, { tLocal: 100, tRemoto: 200 });
  assert.equal(r.valor.item.name, 'Entrega B'); assert.equal(r.conflictos[0].ganador, 'remoto'); assert.equal(r.conflictos[0].local, 'Entrega A');
  r = F('tasks', 'a1', b, l2, r3, { tLocal: 300, tRemoto: 200 });
  assert.equal(r.valor.item.name, 'Entrega A');
});

test('desempate sin horas fiables: igual para los dos dispositivos (simétrico) por el identificador del dispositivo', () => {
  const b = { kind: 'activity', item: { id: 'a1', name: 'N' } };
  const A = { kind: 'activity', item: { id: 'a1', name: 'de-A' } }, B = { kind: 'activity', item: { id: 'a1', name: 'de-B' } };
  const enA = F('tasks', 'a1', b, A, B, { tLocal: 5, tRemoto: 5, dispLocal: 'd-a', dispRemoto: 'd-b' });
  const enB = F('tasks', 'a1', b, B, A, { tLocal: 5, tRemoto: 5, dispLocal: 'd-b', dispRemoto: 'd-a' });
  mismo(enA.valor, enB.valor);
});

test('SIMETRÍA: fusionar(B,L,R) y fusionar(B,R,L) dan el mismo registro cuando no hay conflictos', () => {
  const b = { sessions: [{ id: 'h1', day: 1 }, { id: 'h2', day: 2 }], passed: ['A'], plan: ['B'], conv: [], fail: [], att: { d1: 'p' }, grades: [1, null, null, null], log: [{ d: 1 }] };
  const l = { sessions: [{ id: 'h1', day: 1 }, { id: 'h3', day: 3 }], passed: ['A', 'C'], plan: [], conv: [], fail: [], att: { d1: 'p', d2: 'a' }, grades: [1, 2, null, null], log: [{ d: 1 }, { d: 2 }] };
  const r = { sessions: [{ id: 'h2', day: 2 }, { id: 'h1', day: 1 }, { id: 'h4', day: 4 }], passed: ['A', 'D'], plan: ['B'], conv: [], fail: [], att: { d1: 'p', d3: 'j' }, grades: [1, null, 3, null], log: [{ d: 1 }, { d: 3 }] };
  const x = F('subjects', 'x', b, l, r), y = F('subjects', 'x', b, r, l);
  mismo(x.valor, y.valor);
});

test('registro de estudio (multiconjunto): se suman las sesiones nuevas de cada lado y las idénticas NO se confunden con duplicados', () => {
  const e = (date, min) => ({ date, min, sub: '' });
  const b = { log: [e('2026-09-01', 25)] };
  const r = F('userTools', 'study-2026-09', b, { log: [e('2026-09-01', 25), e('2026-09-02', 25)] }, { log: [e('2026-09-01', 25), e('2026-09-02', 25), e('2026-09-03', 50)] });
  assert.equal(r.valor.log.length, 4, 'las dos sesiones idénticas del 2 de septiembre son dos sesiones (una en cada dispositivo)');
  assert.equal(r.pendientes.length, 0);
});

test('primera vez (sin base): las listas se unen y los campos distintos con política «preguntar» se preguntan', () => {
  let r = F('attendance', 's1', undefined, { att: { d1: 'p' }, attH: {}, attLim: 0 }, { att: { d2: 'a' }, attH: {}, attLim: 0 });
  mismo(r.valor.att, { d1: 'p', d2: 'a' }); assert.equal(r.pendientes.length, 0);
  r = F('subjects', 's1', undefined, { name: 'A' }, { name: 'B' });
  assert.equal(r.pendientes.length, 1);
  r = F('pensumProgress', 'prog-a__b', undefined, { passed: ['A'], plan: [], conv: [], fail: [] }, { passed: ['B'], plan: [], conv: [], fail: [] });
  mismo(r.valor.passed, ['A', 'B']);
});

test('resolverConflictos: ignora lo no decidido y no modifica el valor original', () => {
  const r = F('subjects', 's1', { name: 'A', prof: 'P' }, { name: 'X', prof: 'Q' }, { name: 'Y', prof: 'R' });
  assert.equal(r.pendientes.length, 2);
  const copiaValor = JSON.stringify(r.valor);
  const parcial = resolverConflictos(r.valor, r.conflictos, { [claveConflicto(r.pendientes[0])]: 'remoto' });
  assert.equal(JSON.stringify(r.valor), copiaValor);
  assert.equal(parcial.name, 'Y'); assert.equal(parcial.prof, 'Q');
});
