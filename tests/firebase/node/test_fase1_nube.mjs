// Fase 1 · el motor v2 contra la «nube» de Firestore (nube-firestore.js) sobre el Firebase FALSO (que ejecuta las reglas reales con el intérprete propio).
// ⚠ Simulado: no habla con Firebase real. Las mismas operaciones contra el EMULADOR OFICIAL están en tests/firebase/rules/sync.emulador.test.mjs.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as fakeFs from '../fake_sdk/firebase-firestore.js';
import { S as FB, reiniciar, cargar, guardar } from '../fake_sdk/fake-state.js';
import { crearNubeFirestore } from '../../../js/unitrack/nube-firestore.js';
import { claveConflicto } from '../../../js/unitrack/fusion.js';
import { avanzar, copia, crearDispositivo, estadoRico, proyeccion } from './sync-apoyo.mjs';

const fbDe = uid => ({ auth: { currentUser: { uid } }, db: fakeFs.getFirestore(), mods: { fs: fakeFs } });
function entorno(uid = 'u1') {
  reiniciar();
  FB.current = uid;
  const nube = crearNubeFirestore({ fb: fbDe(uid), uid });
  nube.contador = { escrituras: 0 };
  const original = nube.escribir.bind(nube);
  nube.escribir = async (...a) => { const r = await original(...a); if (r.ok) nube.contador.escrituras++; return r; };
  return { nube };
}
const vacio = () => ({ ...estadoRico(), periods: [], subjects: [], activities: [], acad: [], pensum: null, pensumHist: [], progreso: {}, progresoMig: { v: 1, at: 0, claves: [] }, trash: [], currentPeriodId: '', study: { log: [], goalH: 0, f: 25, s: 5, l: 15, cyc: 4 }, comp: {},
  settings: { name: '', university: '', career: '', lib: { c: '', p: '' }, defaultPeriodId: '', weekStart: 1, hour12: true, idx: null, idxCr: 0 } });
const decidirTodo = (informe, lado) => Object.fromEntries(informe.decisiones.map(d => [d.ruta, Object.fromEntries(d.pendientes.map(c => [claveConflicto(c), lado]))]));

/* Lo que hace la app al cambiar de carrera: guarda el avance de la activa, archiva el pensum y carga el de la nueva (o uno en blanco). */
function cambiarCarrera(S, c, p, nombre, codigos) {
  const k = x => x.lib.c + '|' + x.lib.p;
  if (S.pensum) {
    S.progreso[k(S.pensum)] = { c: S.pensum.lib.c, p: S.pensum.lib.p, at: avanzar(), name: S.pensum.name, origen: '', passed: S.pensum.passed.slice(), plan: S.pensum.plan.slice(), conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null };
    S.pensumHist.push({ id: 'ph' + avanzar(), at: avanzar(), reason: 'cambio de carrera', name: S.pensum.name, cr: 0, passed: S.pensum.passed.length, total: S.pensum.subjects.length, snap: copia(S.pensum) });
  }
  const guardado = S.progreso[c + '|' + p];
  S.pensum = { name: nombre, lib: { c, p }, subjects: codigos.map(code => ({ code, name: code, cr: 3 })), passed: guardado ? guardado.passed.slice() : [], plan: guardado ? guardado.plan.slice() : [], conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null };
  S.settings.lib = { c, p }; S.settings.career = nombre;
}

/* ---------- la nube de Firestore ---------- */
test('escribir: «comparar y cambiar» con revisiones; una revisión vieja da conflicto y no pisa; la lápida sube de revisión', async () => {
  const { nube } = entorno();
  let r = await nube.escribir('subjects/s1', { name: 'A' }, 0, { dispositivo: 'd-a' });
  assert.deepEqual([r.ok, r.rev], [true, 1]);
  r = await nube.escribir('subjects/s1', { name: 'B' }, 1, { dispositivo: 'd-b' });
  assert.deepEqual([r.ok, r.rev], [true, 2]);
  r = await nube.escribir('subjects/s1', { name: 'C' }, 1, { dispositivo: 'd-c' }); // otro dispositivo ya escribió la 2
  assert.deepEqual([r.ok, r.conflictoRev], [false, true]);
  const { cambios } = await nube.leerCambios(0);
  assert.equal(cambios.get('subjects/s1').datos.name, 'B', 'lo del dispositivo atrasado no pisó nada');
  assert.equal(cambios.get('subjects/s1').dispositivo, 'd-b');
  r = await nube.escribir('subjects/s1', null, 2, { dispositivo: 'd-a' });
  assert.equal(r.rev, 3);
  const e = (await nube.leerRutas(['subjects/s1'])).get('subjects/s1');
  assert.deepEqual([e.borrado, e.datos, e.rev], [true, null, 3]);
});

test('un documento que no existe es null (nunca «borrado»); crear sobre algo que otro creó es conflicto', async () => {
  const { nube } = entorno();
  assert.equal((await nube.leerRutas(['grades/zz'])).get('grades/zz'), null);
  await nube.escribir('grades/g1', { grades: [1], lit: '' }, 0, { dispositivo: 'd-a' });
  const r = await nube.escribir('grades/g1', { grades: [2], lit: '' }, 0, { dispositivo: 'd-b' }); // d-b creía que no existía
  assert.equal(r.conflictoRev, true);
});

test('un permiso real denegado NO se confunde con un conflicto: el error se propaga', async () => {
  const { nube } = entorno();
  FB.opts.denyFirestore = true; // reglas «niegan todo», como hoy en el proyecto
  await assert.rejects(nube.escribir('subjects/s1', { name: 'A' }, 0, { dispositivo: 'd-a' }), e => e.code === 'permission-denied');
  await assert.rejects(nube.leerCambios(0), e => e.code === 'permission-denied');
});

test('sin conexión: se lanza un error de red, no un conflicto', async () => {
  const { nube } = entorno();
  FB.opts.offline = true;
  await assert.rejects(nube.escribir('subjects/s1', { name: 'A' }, 0, { dispositivo: 'd-a' }), e => e.code === 'unavailable');
  await assert.rejects(nube.leerCambios(0), e => e.code === 'unavailable');
});

test('leerCambios(marca) pide solo lo escrito desde esa hora del servidor', async () => {
  const { nube } = entorno();
  guardar('fs', { 'users/u1/subjects/viejo': { id: 'viejo', schemaVersion: 1, updatedAt: { __ms: 1000 }, deleted: false, data: { name: 'Viejo' }, rev: 1, device: 'd-x' } });
  await nube.escribir('subjects/nuevo', { name: 'Nuevo' }, 0, { dispositivo: 'd-a' });
  const todo = await nube.leerCambios(0);
  assert.ok(todo.cambios.has('subjects/viejo') && todo.cambios.has('subjects/nuevo'));
  const inc = await nube.leerCambios(todo.marca);
  assert.ok(inc.cambios.has('subjects/nuevo') && !inc.cambios.has('subjects/viejo'), 'solo lo reciente');
  assert.ok(inc.marca >= todo.marca, 'la marca nunca retrocede');
  const nada = await nube.leerCambios(inc.marca + 1e9);
  assert.equal(nada.cambios.size, 0); assert.equal(nada.marca, inc.marca + 1e9);
});

test('un registro no guardable (listas dentro de listas, ~1 MB) se rechaza ANTES de enviarlo y no se escribe nada', async () => {
  const { nube } = entorno();
  await assert.rejects(nube.escribir('subjects/s1', { name: 'A', matriz: [[1, 2]] }, 0, {}), e => e.code === 'invalid-argument');
  await assert.rejects(nube.escribir('subjects/s1', { name: 'x'.repeat(950000) }, 0, {}), e => e.code === 'invalid-argument');
  assert.equal((await nube.leerCambios(0)).cambios.size, 0);
});

test('aislamiento por cuenta: otra cuenta nunca ve ni escribe en la mía, ni siquiera creando la nube con su uid', async () => {
  const { nube } = entorno('u1');
  await nube.escribir('subjects/s1', { name: 'De Ana' }, 0, { dispositivo: 'd-a' });
  assert.throws(() => crearNubeFirestore({ fb: fbDe('u1'), uid: 'u2' }), e => e.code === 'permission-denied');
  FB.current = 'u2';
  const n2 = crearNubeFirestore({ fb: fbDe('u2'), uid: 'u2' });
  assert.equal((await n2.leerCambios(0)).cambios.size, 0, 'u2 no ve nada de u1');
  await n2.escribir('subjects/s1', { name: 'De Beto' }, 0, { dispositivo: 'd-b' });
  FB.current = 'u1';
  assert.equal((await nube.leerRutas(['subjects/s1'])).get('subjects/s1').datos.name, 'De Ana', 'lo de u2 no pisó lo de u1');
  // el uid de la ruta lo fija la sesión, no el argumento: con la sesión de u1, un acceso al árbol de u2 lo niegan las reglas
  const intruso = { ...fbDe('u1') };
  const F = fakeFs;
  await assert.rejects(F.setDoc(F.doc(intruso.db, 'users', 'u2', 'subjects', 's1'), { id: 's1', schemaVersion: 1, updatedAt: F.serverTimestamp(), deleted: false, data: {}, rev: 2, device: 'x' }), e => e.code === 'permission-denied');
});

/* ---------- el motor con la nube de Firestore ---------- */
test('dispositivo A configura y B (vacío) inicia sesión: recupera TODO sin preguntar ni escribir, incluida la carrera activa', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a');
  const r1 = await A.sync();
  assert.equal(r1.ok, true, JSON.stringify(r1.errores)); assert.ok(r1.subidos >= 19);
  const antes = nube.contador.escrituras;
  const B = crearDispositivo(nube, 'd-b', vacio());
  const r = await B.sync({ nubePrimero: true });
  assert.equal(r.ok, true, JSON.stringify(r.errores)); assert.equal(r.decisiones.length, 0); assert.equal(r.subidos, 0);
  assert.equal(nube.contador.escrituras, antes, 'recuperar no escribe nada en la cuenta');
  assert.equal(proyeccion(B.S), proyeccion(A.S));
  assert.deepEqual(B.S.settings.lib, { c: 'arq', p: 'pen-arq-1' }); assert.equal(B.S.settings.career, 'Arquitectura'); assert.equal(B.S.settings.university, 'UNPHU');
  assert.equal(B.S.subjects.length, 2); assert.equal(Object.keys(B.S.progreso).length, 2); assert.equal(B.S.pensumHist.length, 1); assert.equal(B.S.pensum.lib.c, 'arq');
  assert.deepEqual(B.respaldos, ['Antes de sincronizar']);
  assert.equal(B.S.settings.name, '', 'el nombre viene del perfil, no de los datos sincronizados');
});

test('«no interpretar datos ausentes como eliminaciones»: una nube vacía y un dispositivo vacío no borran nada; un dispositivo con datos los sube', async () => {
  const { nube } = entorno();
  const V = crearDispositivo(nube, 'd-v', vacio());
  const r = await V.sync({ nubePrimero: true });
  assert.equal(r.ok, true); assert.equal(r.borradosLocales + r.borradosRemotos, 0);
  const A = crearDispositivo(nube, 'd-a');
  await A.sync();
  assert.equal(nube.contador.escrituras > 5, true);
  const todas = (await nube.leerCambios(0)).cambios;
  assert.ok([...todas.values()].every(e => !e.borrado), 'ninguna lápida: nada se tomó por borrado');
});

test('Arquitectura → Medicina → Arquitectura: cada carrera conserva su avance, entre dispositivos', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a');
  await A.sync();
  const B = crearDispositivo(nube, 'd-b', vacio());
  await B.sync({ nubePrimero: true });
  // A estudió Arquitectura (ARQ-101 aprobada, ARQ-102 en plan) y cambia a Medicina
  A.editar(S => cambiarCarrera(S, 'med', 'pen-med-1', 'Medicina', ['MED-101', 'MED-102', 'MED-103']));
  assert.deepEqual(A.S.progreso['med|pen-med-1'].passed, ['MED-101', 'MED-102'], 'Medicina recupera su avance guardado');
  A.editar(S => { S.pensum.passed.push('MED-103'); });
  const r = await A.sync(); assert.equal(r.ok, true, JSON.stringify(r.errores));
  const rb = await B.sync(); assert.equal(rb.ok, true); assert.equal(rb.decisiones.length, 0);
  assert.deepEqual(B.S.settings.lib, { c: 'med', p: 'pen-med-1' });
  assert.equal(B.S.pensum.lib.c, 'med');
  assert.deepEqual(B.S.progreso['arq|pen-arq-1'].passed, ['ARQ-101'], 'en B sigue guardado el avance de Arquitectura');
  assert.equal(B.S.pensumHist.length, 2, 'las versiones anteriores llegan a B');
  // B vuelve a Arquitectura: recupera exactamente lo que tenía
  B.editar(S => { S.progreso['med|pen-med-1'] = { ...S.progreso['med|pen-med-1'], passed: S.pensum.passed.slice(), at: avanzar() }; cambiarCarrera(S, 'arq', 'pen-arq-1', 'Arquitectura', ['ARQ-101', 'ARQ-102']); });
  assert.deepEqual(B.S.pensum.passed, ['ARQ-101']); assert.deepEqual(B.S.pensum.plan, ['ARQ-102']);
  await B.sync(); await A.sync();
  assert.equal(proyeccion(A.S), proyeccion(B.S));
  assert.deepEqual(A.S.settings.lib, { c: 'arq', p: 'pen-arq-1' });
  assert.deepEqual(A.S.progreso['med|pen-med-1'].passed, ['MED-101', 'MED-102', 'MED-103'], 'cambiar de carrera nunca borró el avance de Medicina');
});

test('cambios en AMBOS dispositivos: lo que no choca se une; lo que choca (la misma nota) NO se elige en silencio, queda como decisión y no se escribe', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a'); await A.sync();
  const B = crearDispositivo(nube, 'd-b', vacio()); await B.sync({ nubePrimero: true });
  A.editar(S => { S.subjects[0].grades[1] = 70; S.activities.push({ id: 'aA', periodId: 'per1', subjectId: 's1', name: 'Solo en A', date: '2026-11-02', type: 'tarea', done: false }); });
  B.editar(S => { S.subjects[0].grades[2] = 95; S.subjects[0].grades[1] = 55; S.activities.push({ id: 'aB', periodId: 'per1', subjectId: 's1', name: 'Solo en B', date: '2026-11-03', type: 'tarea', done: false }); });
  await A.sync();
  const antes = nube.contador.escrituras;
  const rb = await B.sync();
  assert.equal(rb.ok, true);
  assert.equal(rb.decisiones.length, 1, 'solo choca la nota 2 de la misma materia');
  assert.equal(rb.decisiones[0].ruta, 'grades/s1');
  assert.deepEqual(rb.decisiones[0].pendientes.map(c => [c.local, c.remoto]), [[55, 70]]);
  assert.ok(B.S.activities.some(a => a.id === 'aA') && B.S.activities.some(a => a.id === 'aB'), 'las tareas distintas se unieron sin preguntar');
  assert.equal(B.S.subjects[0].grades[1], 55, 'mientras nadie decide, B conserva lo suyo');
  assert.equal((await nube.leerRutas(['grades/s1'])).get('grades/s1').datos.grades[1], 70, 'la nube no cambió: no se pisó nada en silencio');
  assert.ok(nube.contador.escrituras - antes <= 2, 'solo se enviaron las tareas de B (no las notas en disputa)');
  // la persona elige «la nube» (70) para esa nota
  const rr = await B.sync({ resoluciones: decidirTodo(rb, 'remoto') });
  assert.equal(rr.ok, true); assert.equal(rr.decisiones.length, 0);
  assert.deepEqual(B.S.subjects[0].grades, [80, 70, 95, null], 'se unió la casilla 3 de B y se tomó la 2 de la nube');
  await A.sync();
  assert.equal(proyeccion(A.S), proyeccion(B.S), 'los dos dispositivos terminan idénticos');
  assert.deepEqual(A.S.subjects[0].grades, [80, 70, 95, null]);
});

test('el mismo conflicto con la otra elección («este dispositivo»): gana lo de B y A lo recibe', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a'); await A.sync();
  const B = crearDispositivo(nube, 'd-b', vacio()); await B.sync({ nubePrimero: true });
  A.editar(S => { S.subjects[1].att = { '2026-10-01': 'p' }; });
  B.editar(S => { S.subjects[1].att = { '2026-10-01': 'a' }; });
  await A.sync();
  const rb = await B.sync();
  assert.equal(rb.decisiones.length, 1); assert.equal(rb.decisiones[0].ruta, 'attendance/s2');
  const rr = await B.sync({ resoluciones: decidirTodo(rb, 'local') });
  assert.equal(rr.decisiones.length, 0);
  await A.sync();
  assert.equal(A.S.subjects[1].att['2026-10-01'], 'a'); assert.equal(B.S.subjects[1].att['2026-10-01'], 'a');
});

test('dos dispositivos cambian de carrera a la vez: se pregunta cuál queda activa y el avance de NINGUNA se pierde', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a'); await A.sync();
  const B = crearDispositivo(nube, 'd-b', vacio()); await B.sync({ nubePrimero: true });
  A.editar(S => cambiarCarrera(S, 'med', 'pen-med-1', 'Medicina', ['MED-101', 'MED-102', 'MED-103']));
  // B sigue en Arquitectura y aprueba otra materia (la app mantiene el avance de la carrera activa al día en S.progreso)
  B.editar(S => { S.pensum.passed.push('ARQ-102'); S.pensum.plan = []; S.progreso['arq|pen-arq-1'] = { ...S.progreso['arq|pen-arq-1'], passed: ['ARQ-101', 'ARQ-102'], plan: [], at: avanzar() }; });
  await A.sync();
  const rb = await B.sync();
  assert.equal(rb.ok, true);
  const d = rb.decisiones.find(x => x.ruta === 'pensumProgress/current');
  assert.ok(d, 'se pregunta cuál pensum queda activo'); assert.equal(d.pendientes[0].tipo, 'pensum-activo');
  assert.ok(B.S.progreso['arq|pen-arq-1'].passed.includes('ARQ-102'), 'el avance nuevo de B en Arquitectura está a salvo');
  // la persona deja activa Medicina (la de A); el avance de Arquitectura de B se une con el que A guardó
  const rr = await B.sync({ resoluciones: decidirTodo(rb, 'remoto') });
  assert.equal(rr.decisiones.length, 0, JSON.stringify(rr.decisiones.map(x => x.ruta)));
  assert.equal(B.S.pensum.lib.c, 'med'); assert.deepEqual(B.S.settings.lib, { c: 'med', p: 'pen-med-1' });
  assert.deepEqual(B.S.progreso['arq|pen-arq-1'].passed.slice().sort(), ['ARQ-101', 'ARQ-102'], 'Arquitectura conserva lo aprobado en B y lo de A');
  await A.sync();
  assert.equal(proyeccion(A.S), proyeccion(B.S));
});

test('sin conexión: nada se pierde, lo pendiente se conserva y se envía al volver; sin duplicar', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a'); await A.sync();
  A.editar(S => { S.subjects[0].grades[3] = 88; S.activities.push({ id: 'off1', periodId: 'per1', subjectId: 's1', name: 'Hecha sin red', date: '2026-11-10', type: 'tarea', done: false }); });
  FB.opts.offline = true;
  const r = await A.sync();
  assert.equal(r.ok, false); assert.ok(r.errores.length >= 1);
  assert.equal(A.S.subjects[0].grades[3], 88, 'los datos locales siguen intactos');
  FB.opts.offline = false;
  const antes = nube.contador.escrituras;
  const r2 = await A.sync();
  assert.equal(r2.ok, true); assert.equal(r2.subidos, 2);
  const r3 = await A.sync();
  assert.equal(r3.subidos + r3.bajados, 0); assert.equal(nube.contador.escrituras, antes + 2, 'repetir no duplica');
  const B = crearDispositivo(nube, 'd-b', vacio()); await B.sync({ nubePrimero: true });
  assert.equal(B.S.subjects[0].grades[3], 88); assert.equal(B.S.activities.filter(a => a.id === 'off1').length, 1);
});

test('un dispositivo que perdió casi todo (datos borrados) NO lo borra de la cuenta: pide decisión y la nube queda intacta', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a'); await A.sync();
  const escrituras = nube.contador.escrituras;
  A.S = vacio(); A.S.updatedAt = avanzar();
  const r = await A.sync();
  assert.equal(r.requiereConfirmacion, true); assert.equal(r.plan.sugerencia, 'restaurar');
  assert.equal(nube.contador.escrituras, escrituras);
  const r2 = await A.sync({ restaurar: true });
  assert.equal(r2.ok, true); assert.equal(A.S.subjects.length, 2); assert.equal(A.S.settings.lib.c, 'arq');
});

test('un registro imposible de guardar no impide sincronizar lo demás y se informa', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a');
  A.editar(S => { S.comp = { f: { avoid: [[1, 2], [3]] } }; }); // listas dentro de listas: Firestore no las admite
  const r = await A.sync();
  assert.equal(r.ok, true);
  assert.ok(r.errores.some(e => e.ruta === 'userTools/planner' && e.codigo === 'invalid-argument'), JSON.stringify(r.errores));
  assert.ok(r.subidos >= 15, 'el resto sí se subió');
  assert.equal(A.S.comp.f.avoid.length, 2, 'lo local no se tocó');
});

test('carrera de escrituras: si el otro dispositivo escribe justo antes, se vuelve a leer y a fusionar (nadie pisa a nadie)', async () => {
  const { nube } = entorno();
  const A = crearDispositivo(nube, 'd-a'); await A.sync();
  const B = crearDispositivo(nube, 'd-b', vacio()); await B.sync({ nubePrimero: true });
  A.editar(S => { S.settings.weekStart = 0; });
  B.editar(S => { S.settings.hour12 = false; });
  // B escribe justo mientras A tiene su lectura: simulamos intercalando una escritura directa antes de que A envíe
  const original = nube.escribir;
  let primera = true;
  nube.escribir = async (ruta, datos, rev, extra) => {
    if (primera && ruta === 'userTools/settings') { primera = false; nube.escribir = original; await B.sync(); }
    return original(ruta, datos, rev, extra);
  };
  const r = await A.sync();
  assert.equal(r.ok, true, JSON.stringify(r.errores));
  await B.sync();
  assert.equal(proyeccion(A.S), proyeccion(B.S));
  assert.equal(A.S.settings.weekStart, 0); assert.equal(A.S.settings.hour12, false, 'se unieron los dos ajustes');
});

test('cuentas distintas nunca se mezclan en el motor: la sombra y la nube de cada uid son independientes', async () => {
  reiniciar();
  FB.current = 'u1';
  const n1 = crearNubeFirestore({ fb: fbDe('u1'), uid: 'u1' });
  const A = crearDispositivo(n1, 'd-a'); await A.sync();
  FB.current = 'u2';
  const n2 = crearNubeFirestore({ fb: fbDe('u2'), uid: 'u2' });
  const C = crearDispositivo(n2, 'd-c', vacio());
  const r = await C.sync({ nubePrimero: true });
  assert.equal(r.ok, true); assert.equal(C.S.subjects.length, 0, 'u2 no recibe nada de u1');
  assert.equal(C.S.settings.lib.c, '');
  const docs = Object.keys(cargar('fs', {}));
  assert.ok(docs.some(d => d.startsWith('users/u1/')) && docs.filter(d => d.startsWith('users/u2/')).every(d => d.startsWith('users/u2/userTools/')), 'u2 solo tiene sus ajustes por defecto');
});
