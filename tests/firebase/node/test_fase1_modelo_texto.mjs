// Fase 1 · piezas puras: registro académico (carrera/universidad), pensum activo, avance por carrera, textos de las decisiones.
import test from 'node:test';
import assert from 'node:assert/strict';
import { aEstado, aRegistros } from '../../../js/unitrack/modelo.js';
import { claveConflicto, fusionarRegistro, politicaDe } from '../../../js/unitrack/fusion.js';
import { describirDecision, valorTexto } from '../../../js/unitrack/conflictos-texto.js';
import { sincronizacionDelPerfil } from '../../../js/unitrack/sincronizador.js';
import { estadoRico } from './sync-apoyo.mjs';

test('userTools/academic lleva carrera, pensum activo y universidad, y vuelve intacto a otro dispositivo', () => {
  const S = estadoRico();
  const { registros } = aRegistros(S);
  const ac = registros.get('userTools/academic');
  assert.ok(ac, 'existe el registro académico');
  assert.deepEqual(ac.lib, S.settings.lib); assert.equal(ac.career, S.settings.career);
  assert.equal('name' in ac, false, 'el nombre vive en el perfil, no aquí'); assert.equal('ob' in ac, false);
  const base = { ...estadoRico(), settings: { name: 'Local', university: '', career: '', lib: { c: '', p: '' }, ob: 1, account: { email: 'x@y.z' } } };
  const E = aEstado(registros, base);
  assert.deepEqual(E.settings.lib, S.settings.lib); assert.equal(E.settings.career, S.settings.career);
  assert.equal(E.settings.name, 'Local', 'name/ob/account no se pisan'); assert.equal(E.settings.ob, 1);
  assert.deepEqual(E.settings.account, { email: 'x@y.z' });
});

test('un dispositivo en blanco no genera registro académico (no pisa la carrera de la cuenta con vacíos)', () => {
  const S = { ...estadoRico(), settings: { name: '', university: '', career: '', lib: { c: '', p: '' }, weekStart: 1, hour12: true } };
  assert.equal(aRegistros(S).registros.has('userTools/academic'), false);
});

test('política: la carrera activa se pregunta; nunca gana otro dispositivo en silencio', () => {
  assert.equal(politicaDe('userTools', 'academic'), 'preguntar');
  const r = fusionarRegistro({ base: { lib: { c: 'arq', p: 'p1' }, career: 'Arq' }, local: { lib: { c: 'med', p: 'p1' }, career: 'Med' }, remoto: { lib: { c: 'ing', p: 'p1' }, career: 'Ing' } }, { coleccion: 'userTools', id: 'academic' });
  assert.ok(r.pendientes.length >= 1);
});

test('el pensum activo distinto en dos dispositivos es UNA decisión del registro completo; el mismo pensum se fusiona sin preguntar', () => {
  const arq = { name: 'Arq', lib: { c: 'arq', p: 'p1' }, passed: ['A'], plan: [], conv: [], fail: [] };
  const med = { name: 'Med', lib: { c: 'med', p: 'p1' }, passed: ['M'], plan: [], conv: [], fail: [] };
  const r = fusionarRegistro({ base: arq, local: arq, remoto: med }, { coleccion: 'pensumProgress', id: 'current' });
  assert.equal(r.pendientes.length, 1); assert.equal(r.pendientes[0].tipo, 'pensum-activo');
  assert.deepEqual(r.valor.lib, arq.lib, 'mientras tanto se conserva el de este dispositivo');
  const mismo = fusionarRegistro({ base: arq, local: { ...arq, passed: ['A', 'B'] }, remoto: { ...arq, passed: ['A', 'C'] } }, { coleccion: 'pensumProgress', id: 'current' });
  assert.equal(mismo.pendientes.length, 0);
  assert.deepEqual(mismo.valor.passed.slice().sort(), ['A', 'B', 'C']);
});

test('el avance guardado por carrera: la marca «at» nunca es un conflicto (gana la más reciente) y las materias se unen', () => {
  const e = (at, passed) => ({ c: 'arq', p: 'p1', at, name: 'Arq', origen: '', passed, plan: [], conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null });
  const r = fusionarRegistro({ base: e(10, ['A']), local: e(30, ['A', 'B']), remoto: e(20, ['A', 'C']) }, { coleccion: 'pensumProgress', id: 'prog-arq__p1' });
  assert.equal(r.pendientes.length, 0, JSON.stringify(r.pendientes));
  assert.equal(r.valor.at, 30); assert.deepEqual(r.valor.passed.slice().sort(), ['A', 'B', 'C']);
});

test('nota distinta en la misma casilla = conflicto pendiente, nota en casillas distintas = se unen', () => {
  const g = grades => ({ grades, lit: '' });
  const choque = fusionarRegistro({ base: g([80, null, null, null]), local: g([80, 55, null, null]), remoto: g([80, 70, null, null]) }, { coleccion: 'grades', id: 's1' });
  assert.equal(choque.pendientes.length, 1);
  const union = fusionarRegistro({ base: g([80, null, null, null]), local: g([80, 55, null, null]), remoto: g([80, null, 95, null]) }, { coleccion: 'grades', id: 's1' });
  assert.equal(union.pendientes.length, 0); assert.deepEqual(union.valor.grades, [80, 55, 95, null]);
});

test('textos de las decisiones: en español, con el nombre de la materia y los dos valores', () => {
  const r = fusionarRegistro({ base: { grades: [80, null, null, null], lit: '' }, local: { grades: [80, 55, null, null], lit: '' }, remoto: { grades: [80, 70, null, null], lit: '' } }, { coleccion: 'grades', id: 's1' });
  const t = describirDecision({ ruta: 'grades/s1', coleccion: 'grades', id: 's1', local: { grades: [80, 55, null, null] }, remoto: { grades: [80, 70, null, null] }, conflictos: r.conflictos, pendientes: r.pendientes }, { nombreMateria: id => id === 's1' ? 'Cálculo I' : '' });
  assert.equal(t.titulo, 'Notas de «Cálculo I»');
  assert.equal(t.items.length, 1);
  assert.deepEqual([t.items[0].local, t.items[0].remoto], ['55', '70']);
  assert.equal(t.items[0].clave, claveConflicto(r.pendientes[0]));
  const p = fusionarRegistro({ base: { name: 'A', lib: { c: 'arq', p: 'p' } }, local: { name: 'Arquitectura', lib: { c: 'arq', p: 'p' } }, remoto: { name: 'Medicina', lib: { c: 'med', p: 'p' } } }, { coleccion: 'pensumProgress', id: 'current' });
  const tp = describirDecision({ ruta: 'pensumProgress/current', coleccion: 'pensumProgress', id: 'current', conflictos: p.conflictos, pendientes: p.pendientes, local: {}, remoto: {} });
  assert.equal(tp.titulo, 'Pensum activo');
  assert.deepEqual([tp.items[0].local, tp.items[0].remoto], ['Arquitectura', 'Medicina']);
  assert.equal(valorTexto(null), '(vacío)'); assert.equal(valorTexto(true), 'sí'); assert.ok(valorTexto('x'.repeat(200)).length <= 70);
});

test('interruptor de la cuenta en el perfil: true / false / desconocido', () => {
  assert.equal(sincronizacionDelPerfil({ preferences: { sincronizacion: { activa: true, desde: 1 } } }), true);
  assert.equal(sincronizacionDelPerfil({ preferences: { sincronizacion: { activa: false } } }), false);
  assert.equal(sincronizacionDelPerfil({ preferences: {} }), undefined);
  assert.equal(sincronizacionDelPerfil(null), undefined);
  assert.equal(sincronizacionDelPerfil({ preferences: { sincronizacion: { activa: 'sí' } } }), undefined);
});
