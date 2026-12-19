// Fase 0 · modelo de datos v2: ida y vuelta sin pérdida, avance independiente por carrera|pensum, identidad fuera de «settings», límites.
import test from 'node:test';
import assert from 'node:assert/strict';
import { aRegistros, aEstado, diagnostico, validarRegistro, idProgreso, bytesDe, tieneListasAnidadas, IDENTIDAD } from '../../../js/unitrack/modelo.js';
import { textoEstable } from '../../../js/unitrack/data-model.js';
import { copia, estadoRico } from './sync-apoyo.mjs';

const mismo = (a, b) => assert.equal(textoEstable(a), textoEstable(b));

test('ida y vuelta: aEstado(aRegistros(S)) conserva TODO lo sincronizable', () => {
  const S = estadoRico();
  const { registros, omitidos } = aRegistros(S);
  assert.deepEqual(omitidos, []);
  const R = aEstado(registros, S);
  for (const k of ['settings', 'periods', 'subjects', 'activities', 'acad', 'pensum', 'pensumHist', 'progreso', 'progresoMig', 'study', 'comp', 'currentPeriodId', 'trash']) mismo(R[k], S[k]);
});

test('registros esperados: una entrada por registro y avance independiente por cada carrera|pensum', () => {
  const { registros } = aRegistros(estadoRico());
  const rutas = [...registros.keys()].sort();
  for (const r of ['academicPeriods/per1', 'subjects/s1', 'schedules/s1', 'grades/s1', 'attendance/s1', 'tasks/a1', 'tasks/acad-c1', 'pensumProgress/current', 'pensumProgress/hist-ph1',
    'pensumProgress/' + idProgreso('arq', 'pen-arq-1'), 'pensumProgress/' + idProgreso('med', 'pen-med-1'), 'userTools/settings', 'userTools/study', 'userTools/study-2026-09', 'userTools/study-2026-10', 'userTools/planner', 'userTools/view', 'userTools/progmig']) assert.ok(rutas.includes(r), r);
  assert.equal(registros.get('pensumProgress/prog-arq__pen-arq-1').passed.length, 1);
  assert.equal(registros.get('pensumProgress/prog-med__pen-med-1').passed.length, 2);
  assert.ok(!rutas.some(r => /trash/.test(r)));
});

test('cambiar de carrera NUNCA borra el avance de otra: editar una no toca los registros de las demás', () => {
  const S = estadoRico();
  const antes = aRegistros(S).registros;
  S.progreso['med|pen-med-1'].passed.push('MED-103');
  const despues = aRegistros(S).registros;
  assert.deepEqual(despues.get('pensumProgress/prog-arq__pen-arq-1'), antes.get('pensumProgress/prog-arq__pen-arq-1'));
  assert.notDeepEqual(despues.get('pensumProgress/prog-med__pen-med-1'), antes.get('pensumProgress/prog-med__pen-med-1'));
  // quitar la carrera ACTIVA (S.pensum = null) no borra ningún avance guardado
  S.pensum = null;
  const sin = aRegistros(S).registros;
  assert.ok(sin.has('pensumProgress/prog-arq__pen-arq-1') && sin.has('pensumProgress/prog-med__pen-med-1'));
});

test('la identidad (nombre, carrera, lib, ob, cuenta local) no viaja en userTools/settings y se conserva al aplicar', () => {
  const S = estadoRico();
  const { registros } = aRegistros(S);
  const ajustes = registros.get('userTools/settings');
  for (const k of IDENTIDAD) assert.ok(!(k in ajustes), k);
  assert.equal(ajustes.weekStart, 1);
  // un ajuste que llega de la nube cambia el dispositivo, pero la identidad local queda intacta
  registros.set('userTools/settings', { ...ajustes, weekStart: 0, name: 'Intruso', career: 'Otra' });
  const R = aEstado(registros, S);
  assert.equal(R.settings.weekStart, 0);
  assert.equal(R.settings.name, 'Ana Prueba');
  assert.equal(R.settings.career, 'Arquitectura');
  assert.deepEqual(R.settings.account, S.settings.account);
});

test('lo que no se puede sincronizar (id no válido) se avisa y NO se pierde al aplicar', () => {
  const S = estadoRico();
  S.subjects.push({ id: 'id raro/ñ', periodId: 'per1', name: 'Rara', sessions: [], grades: [null, null, null, null], att: {}, attH: {}, attLim: 0 });
  S.activities.push({ name: 'Sin id', date: '2026-10-10' });
  S.progreso['x|y z'] = { c: 'x', p: 'y z', passed: [], plan: [], conv: [], fail: [] };
  const { registros, omitidos } = aRegistros(S);
  assert.ok(omitidos.length >= 3);
  const R = aEstado(registros, S);
  assert.ok(R.subjects.some(s => s.id === 'id raro/ñ'));
  assert.ok(R.activities.some(a => a.name === 'Sin id'));
  assert.ok(R.progreso['x|y z']);
});

test('registro de estudio: se reparte por mes y vuelve completo, incluso sin fecha', () => {
  const S = estadoRico();
  S.study.log.push({ min: 10, sub: '' }, { date: '2025-12-31', min: 5, sub: '' });
  const { registros } = aRegistros(S);
  assert.ok(registros.has('userTools/study-0000-00') && registros.has('userTools/study-2025-12'));
  assert.ok(!('log' in registros.get('userTools/study')));
  const R = aEstado(registros, S);
  assert.equal(R.study.log.length, S.study.log.length);
  assert.equal(textoEstable([...R.study.log].sort((a, b) => textoEstable(a) < textoEstable(b) ? -1 : 1)), textoEstable([...S.study.log].sort((a, b) => textoEstable(a) < textoEstable(b) ? -1 : 1)));
});

test('dos pasadas dan lo mismo (idempotencia) y aRegistros no modifica S', () => {
  const S = estadoRico(), foto = textoEstable(S);
  const a = aRegistros(S).registros, b = aRegistros(aEstado(a, S)).registros;
  assert.equal(textoEstable([...a.entries()]), textoEstable([...b.entries()]));
  assert.equal(textoEstable(S), foto);
});

test('nube vacía: aEstado sobre registros vacíos NO inventa ni borra de forma silenciosa lo sincronizable de otros módulos', () => {
  const S = estadoRico();
  const R = aEstado(new Map(), S);
  assert.deepEqual(R.periods, []); // sin registros no hay períodos: por eso el motor nunca aplica «ausente = borrado»
  assert.equal(R.settings.name, 'Ana Prueba');
  assert.deepEqual(R.trash, S.trash);
});

test('validación de registros: tamaño, listas anidadas, ids y colecciones', () => {
  assert.equal(validarRegistro('subjects', 's1', { a: 1 }).ok, true);
  assert.equal(validarRegistro('subjects', 'no válido', { a: 1 }).ok, false);
  assert.equal(validarRegistro('otra', 's1', { a: 1 }).ok, false);
  assert.equal(validarRegistro('subjects', 's1', [1]).ok, false);
  assert.equal(validarRegistro('subjects', 's1', { m: [[1]] }).ok, false);
  assert.equal(tieneListasAnidadas({ a: [{ b: [1] }] }), false);
  assert.equal(tieneListasAnidadas({ a: [[1]] }), true);
  assert.equal(validarRegistro('subjects', 's1', { texto: 'x'.repeat(950000) }).ok, false);
  assert.ok(bytesDe({ a: 'ñ' }) > JSON.stringify({ a: 'ñ' }).length - 1);
});

test('diagnóstico: cuenta por colección, detecta el registro mayor y no envía nada', () => {
  const d = diagnostico(estadoRico());
  assert.ok(d.total >= 18);
  assert.equal(d.porColeccion.subjects, 2);
  assert.equal(d.invalidos.length, 0);
  assert.ok(d.mayor.bytes > 0);
  assert.equal(typeof d.huella, 'string');
});

test('un estudiante de 5 años cabe: ~1500 tareas + 120 materias → documentos pequeños, ninguno cerca del tope', () => {
  const S = estadoRico();
  for (let i = 0; i < 1500; i++) S.activities.push({ id: 'a' + (i + 10), periodId: 'per1', subjectId: 's1', name: 'Tarea ' + i, date: '2026-10-05', type: 'tarea', done: i % 3 === 0 });
  for (let i = 0; i < 120; i++) { const att = {}; for (let d = 0; d < 60; d++) att['2026-09-' + String(d % 28 + 1).padStart(2, '0') + '-' + d] = 'p'; S.subjects.push({ id: 'm' + i, periodId: 'per0', name: 'Materia ' + i, sessions: [], grades: [90, 80, 70, 60], att, attH: {}, attLim: 20 }); }
  const d = diagnostico(S);
  assert.ok(d.total > 1700);
  assert.ok(d.mayor.bytes < 100000, 'mayor documento: ' + d.mayor.bytes);
  assert.equal(d.invalidos.length, 0);
});
