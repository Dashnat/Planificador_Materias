// Fase 0 · motor de sincronización contra una nube FALSA: escenarios de punta a punta y convergencia de varios dispositivos.
import test from 'node:test';
import assert from 'node:assert/strict';
import { planificarRonda } from '../../../js/unitrack/motor.js';
import { claveConflicto } from '../../../js/unitrack/fusion.js';
import { textoEstable } from '../../../js/unitrack/data-model.js';
import { calcularPendientes } from '../../../js/unitrack/cola.js';
import { avanzar, copia, crearDispositivo, crearNubeFalsa, estadoRico, proyeccion } from './sync-apoyo.mjs';

const vacio = () => ({ ...estadoRico(), periods: [], subjects: [], activities: [], acad: [], pensum: null, pensumHist: [], progreso: {}, progresoMig: { v: 1, at: 0, claves: [] }, trash: [], currentPeriodId: '', study: { log: [], goalH: 0, f: 25, s: 5, l: 15, cyc: 4 }, comp: {} });
const sub = (id, extra = {}) => ({ id, periodId: 'per1', name: 'Materia ' + id, code: id.toUpperCase(), sessions: [], grades: [null, null, null, null], lit: '', att: {}, attH: {}, attLim: 0, ...extra });

test('primera vinculación: sube todo lo local, guarda la sombra y repetir da «nada que hacer» (idempotente)', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  const r1 = await A.sync();
  assert.equal(r1.ok, true); assert.ok(r1.subidos >= 18); assert.equal(r1.bajados, 0);
  const escrituras = nube.escrituras;
  const r2 = await A.sync();
  assert.equal(r2.ok, true); assert.equal(r2.subidos + r2.bajados + r2.borradosLocales + r2.borradosRemotos, 0);
  assert.equal(nube.escrituras, escrituras, 'repetir no escribe nada ni duplica');
  assert.equal(nube.vivos().length, A.registros().size);
});

test('dispositivo NUEVO con datos vacíos: recupera todo de la nube y no sube nada ni la pisa', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  await A.sync();
  const antes = nube.escrituras;
  const B = crearDispositivo(nube, 'd-b', vacio());
  const r = await B.sync();
  assert.equal(r.ok, true); assert.equal(r.subidos, 0); assert.equal(nube.escrituras, antes);
  assert.equal(proyeccion(B.S), proyeccion(A.S));
  assert.equal(B.S.subjects.length, 2); assert.equal(Object.keys(B.S.progreso).length, 2); assert.equal(B.S.pensumHist.length, 1);
  assert.deepEqual(B.respaldos, ['Antes de sincronizar'], 'antes de tocar datos locales se pide la copia de seguridad');
  assert.equal(B.S.settings.name, 'Ana Prueba', 'la identidad local no se toca');
});

test('un dispositivo que perdió casi todo lo que recordaba NO lo borra de la nube: pide decisión y por defecto no escribe nada; «restaurar» lo trae de vuelta', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  await A.sync();
  const antes = nube.vivos().length, escrituras = nube.escrituras;
  A.S = vacio(); A.S.updatedAt = avanzar();
  const r = await A.sync();
  assert.equal(r.ok, false); assert.equal(r.requiereConfirmacion, true); assert.equal(r.plan.sugerencia, 'restaurar');
  assert.equal(nube.escrituras, escrituras, 'mientras no se decide, la nube queda intacta');
  const r2 = await A.sync({ restaurar: true });
  assert.equal(r2.ok, true);
  assert.ok(r2.plan.avisos.some(a => a.startsWith('restaurado')));
  assert.equal(nube.vivos().length, antes);
  assert.ok(nube.escrituras - escrituras <= 4, 'solo pudieron subirse los ajustes por defecto que el dispositivo reiniciado sí cambió (userTools), nunca datos académicos');
  assert.ok(![...nube.docs.keys()].some(r => !r.startsWith('userTools/') && nube.docs.get(r).rev > 1), 'ningún registro académico fue reescrito');
  assert.equal(A.S.subjects.length, 2);
  assert.equal([...nube.docs.values()].filter(d => d.borrado).length, 0, 'no se escribió ninguna lápida');
});

test('una materia creada en A aparece en B tras sincronizar; sus notas y asistencia viajan por campo', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync(); await B.sync();
  A.editar(S => S.subjects.push(sub('s9', { grades: [90, null, null, null], att: { '2026-10-01': 'p' }, attLim: 20 })));
  await A.sync(); await B.sync();
  const s = B.S.subjects.find(x => x.id === 's9');
  assert.ok(s); assert.deepEqual(s.grades, [90, null, null, null]); assert.deepEqual(s.att, { '2026-10-01': 'p' }); assert.equal(s.attLim, 20);
  B.editar(S => { S.subjects.find(x => x.id === 's9').grades[1] = 85; });
  await B.sync(); await A.sync();
  assert.deepEqual(A.S.subjects.find(x => x.id === 's9').grades, [90, 85, null, null]);
});

test('borrar en A llega a B como lápida; editar gana a borrar en las dos direcciones', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync(); await B.sync();
  A.editar(S => { S.activities = S.activities.filter(a => a.id !== 'a2'); });
  await A.sync(); await B.sync();
  assert.ok(!B.S.activities.some(a => a.id === 'a2'));
  // A borra a1 mientras B lo edita: se conserva la edición
  A.editar(S => { S.activities = S.activities.filter(a => a.id !== 'a1'); });
  B.editar(S => { S.activities.find(a => a.id === 'a1').name = 'Entrega 1 (editada)'; });
  await A.sync(); const r = await B.sync(); await A.sync();
  assert.ok(r.informativos.some(i => i.tipo === 'borrado-remoto-contra-edicion'));
  assert.equal(A.S.activities.find(a => a.id === 'a1').name, 'Entrega 1 (editada)');
  assert.equal(proyeccion(A.S), proyeccion(B.S));
});

test('conflicto en NOTAS: no se envía ni se pisa nada hasta que la persona decide; luego converge', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync(); await B.sync();
  A.editar(S => { S.subjects[0].grades[0] = 95; });
  B.editar(S => { S.subjects[0].grades[0] = 60; });
  await A.sync();
  const escrituras = nube.escrituras;
  const r = await B.sync();
  assert.equal(r.decisiones.length, 1); assert.equal(r.decisiones[0].ruta, 'grades/s1');
  assert.equal(nube.escrituras, escrituras, 'con decisión pendiente no se escribe en la nube');
  assert.equal(B.S.subjects[0].grades[0], 60, 'lo de este dispositivo sigue intacto');
  assert.equal(nube.docs.get('grades/s1').datos.grades[0], 95);
  const d = r.decisiones[0];
  const r2 = await B.sync({ resoluciones: { [d.ruta]: { [claveConflicto(d.pendientes[0])]: 'local' } } });
  assert.equal(r2.decisiones.length, 0);
  await A.sync();
  assert.equal(A.S.subjects[0].grades[0], 60); assert.equal(B.S.subjects[0].grades[0], 60);
  assert.equal(proyeccion(A.S), proyeccion(B.S));
});

test('la decisión «quedarme con la nube» aplica el valor remoto localmente sin escribir en la nube', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync(); await B.sync();
  A.editar(S => { S.subjects[0].att['2026-09-02'] = 'j'; });
  B.editar(S => { S.subjects[0].att['2026-09-02'] = 'a'; });
  await A.sync();
  const r = await B.sync();
  assert.equal(r.decisiones.length, 1);
  const d = r.decisiones[0], antes = nube.escrituras;
  await B.sync({ resoluciones: { [d.ruta]: { [claveConflicto(d.pendientes[0])]: 'remoto' } } });
  assert.equal(B.S.subjects[0].att['2026-09-02'], 'j'); assert.equal(nube.escrituras, antes);
});

test('SIN CONEXIÓN: nada se pierde, los cambios quedan como cola derivada y se envían al volver, sin duplicados', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  await A.sync();
  nube.caida = true;
  A.editar(S => { S.subjects.push(sub('n1')); S.activities.push({ id: 'n2', name: 'Offline', date: '2026-11-01', done: false }); });
  A.editar(S => { S.subjects[0].grades[2] = 77; });
  const r = await A.sync();
  assert.equal(r.ok, false);
  const { registros } = await A.sombra.cargar();
  const pend = calcularPendientes(A.registros(), registros);
  assert.equal(pend.total, 3); // subjects/n1 (crear), tasks/n2 (crear) y grades/s1 (editar)
  nube.caida = false;
  const r2 = await A.sync();
  assert.equal(r2.ok, true); assert.equal(r2.subidos, 3);
  const r3 = await A.sync();
  assert.equal(r3.subidos + r3.bajados, 0);
  assert.equal(nube.vivos().length, A.registros().size);
});

test('corte a mitad de camino (la nube se escribió pero no se guardó la sombra): la siguiente ronda NO duplica ni vuelve a escribir', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  await A.sync();
  A.editar(S => S.subjects.push(sub('c1')));
  const guardar = A.sombra.guardar.bind(A.sombra);
  A.sombra.guardar = async () => { throw new Error('se cortó la luz'); };
  await assert.rejects(() => A.sync(), /se cortó/);
  const escrituras = nube.escrituras;
  A.sombra.guardar = guardar;
  const r = await A.sync();
  assert.equal(r.ok, true); assert.equal(nube.escrituras, escrituras, 'idéntico en los dos lados: solo se adopta');
  assert.equal(r.subidos, 0);
  assert.equal(nube.vivos().length, A.registros().size);
});

test('otro dispositivo escribe justo antes de mi escritura («comparar y cambiar»): se vuelve a fusionar y no se pisa su cambio', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync(); await B.sync();
  A.editar(S => { S.subjects[0].room = 'Sala nueva'; });
  const escribir = nube.escribir.bind(nube);
  let una = true;
  nube.escribir = async (ruta, datos, rev, extra) => {
    if (una && ruta === 'subjects/s1') { una = false; const cur = nube.docs.get(ruta); await escribir(ruta, { ...cur.datos, prof: 'Prof. B' }, cur.rev, { dispositivo: 'd-b' }); }
    return escribir(ruta, datos, rev, extra);
  };
  const r = await A.sync();
  assert.equal(r.ok, true); assert.ok(r.rondas >= 2);
  nube.escribir = escribir;
  const final = nube.docs.get('subjects/s1').datos;
  assert.equal(final.room, 'Sala nueva'); assert.equal(final.prof, 'Prof. B');
  await B.sync();
  assert.equal(proyeccion(A.S), proyeccion(B.S));
});

test('fallo en un registro: los demás se envían, el error queda anotado con espera y se reintenta después', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  await A.sync();
  A.editar(S => { S.subjects.push(sub('f1'), sub('f2')); });
  nube.fallarEn = r => r === 'subjects/f1';
  const r = await A.sync();
  assert.equal(r.ok, true); assert.equal(r.errores.length, 1); assert.equal(r.errores[0].ruta, 'subjects/f1');
  assert.ok(nube.docs.has('subjects/f2') && !nube.docs.has('subjects/f1'));
  const { meta } = await A.sombra.cargar();
  assert.equal(meta.errores['subjects/f1'].intentos, 1);
  nube.fallarEn = null;
  const r2 = await A.sync(); // todavía dentro de la espera: no reintenta
  assert.equal(nube.docs.has('subjects/f1'), false); assert.equal(r2.errores.length, 0);
});

test('borrado masivo sospechoso: exige confirmación y no escribe nada hasta tenerla', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  A.editar(S => { for (let i = 0; i < 20; i++) S.activities.push({ id: 'm' + i, name: 'T' + i, date: '2026-10-01', done: false }); });
  await A.sync();
  const antes = nube.escrituras;
  A.editar(S => { S.activities = S.activities.filter(a => a.id === 'a1'); S.subjects = S.subjects.slice(0, 1); }); // quedan pocos registros pero no vacío
  const r = await A.sync();
  assert.equal(r.ok, false); assert.equal(r.requiereConfirmacion, true); assert.match(r.motivo, /restaurarlos|borrarlos/);
  assert.equal(nube.escrituras, antes);
  const r2 = await A.sync({ confirmado: true });
  assert.equal(r2.ok, true); assert.ok(r2.borradosRemotos >= 19);
});

test('AVANCE POR CARRERA: Arquitectura → Medicina → Arquitectura recupera exactamente el avance anterior, en cualquier dispositivo', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync();
  const arq = copia(A.S.progreso['arq|pen-arq-1']);
  A.editar(S => { S.pensum = { name: 'Medicina', lib: { c: 'med', p: 'pen-med-1' }, subjects: [{ code: 'MED-101', name: 'Anatomía', cr: 5 }], passed: ['MED-101', 'MED-102'], plan: [], conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null }; });
  await A.sync();
  A.editar(S => { S.pensum = { name: 'Arquitectura', lib: { c: 'arq', p: 'pen-arq-1' }, subjects: [{ code: 'ARQ-101', name: 'Diseño I', cr: 4 }], passed: arq.passed.slice(), plan: arq.plan.slice(), conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null }; });
  await A.sync(); await B.sync();
  assert.deepEqual(B.S.progreso['arq|pen-arq-1'], arq);
  assert.equal(B.S.progreso['med|pen-med-1'].passed.length, 2);
  assert.equal(B.S.pensumHist.length, 1);
});

test('dos dispositivos marcan materias aprobadas distintas en la MISMA carrera: se unen sin preguntar', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a'), B = crearDispositivo(nube, 'd-b', vacio());
  await A.sync(); await B.sync();
  A.editar(S => { S.progreso['arq|pen-arq-1'].passed.push('ARQ-102'); S.progreso['arq|pen-arq-1'].plan = []; });
  B.editar(S => { S.progreso['arq|pen-arq-1'].passed.push('ARQ-103'); });
  await A.sync(); const r = await B.sync(); await A.sync();
  assert.equal(r.decisiones.length, 0);
  assert.deepEqual(A.S.progreso['arq|pen-arq-1'].passed.slice().sort(), ['ARQ-101', 'ARQ-102', 'ARQ-103']);
  assert.equal(proyeccion(A.S), proyeccion(B.S));
});

test('primera vinculación con datos distintos en cada lado: unión sin borrar nada y los choques se preguntan', async () => {
  const nube = crearNubeFalsa(), A = crearDispositivo(nube, 'd-a');
  await A.sync();
  const B = crearDispositivo(nube, 'd-b', { ...vacio(), subjects: [sub('s1', { name: 'Diseño uno (otro nombre)' }), sub('b1')], activities: [{ id: 'b2', name: 'Solo en B', date: '2026-10-02', done: false }] });
  const r = await B.sync();
  assert.equal(r.decisiones.length, 1); assert.equal(r.decisiones[0].ruta, 'subjects/s1');
  assert.ok(nube.docs.has('subjects/b1') && nube.docs.has('tasks/b2'), 'lo exclusivo de B se sube');
  assert.ok(B.S.activities.some(a => a.id === 'a1'), 'lo exclusivo de la nube se baja');
  assert.equal(B.S.subjects.find(s => s.id === 's1').name, 'Diseño uno (otro nombre)', 'mientras no decide, lo local no se toca');
});

test('planificarRonda es pura: mismo estado → mismo plan, y no modifica sus entradas', () => {
  const local = new Map([['subjects/a', { n: 1 }]]), sombra = new Map(), cambios = new Map([['subjects/b', { datos: { n: 2 }, rev: 1, borrado: false, actualizadoEn: 1 }]]);
  const f = JSON.stringify([[...local], [...cambios]]);
  const p1 = planificarRonda({ local, sombra, cambiosRemotos: cambios, primera: true }), p2 = planificarRonda({ local, sombra, cambiosRemotos: cambios, primera: true });
  assert.equal(JSON.stringify(p1), JSON.stringify(p2));
  assert.equal(JSON.stringify([[...local], [...cambios]]), f);
  assert.equal(p1.resumen.subir, 1); assert.equal(p1.resumen.bajar, 1);
});

/* ---------- convergencia (fuzz con semillas fijas) ---------- */
function prng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

function operar(D, rnd, n) {
  const pick = a => a[Math.floor(rnd() * a.length)];
  const S = D.S, k = Math.floor(rnd() * 12);
  const subs = S.subjects;
  if (k === 0) S.subjects.push(sub('x' + D.id + n));
  else if (k === 1 && subs.length) pick(subs).grades[Math.floor(rnd() * 4)] = Math.floor(rnd() * 100);
  else if (k === 2 && subs.length) pick(subs).att['2026-10-' + String(1 + Math.floor(rnd() * 20)).padStart(2, '0')] = pick(['p', 'a', 't', 'j']);
  else if (k === 3 && subs.length) pick(subs).name = 'Nombre ' + Math.floor(rnd() * 5);
  else if (k === 4) S.activities.push({ id: 'y' + D.id + n, name: 'T' + n, date: '2026-10-' + String(1 + Math.floor(rnd() * 28)).padStart(2, '0'), done: false });
  else if (k === 5 && S.activities.length) pick(S.activities).done = rnd() < 0.5;
  else if (k === 6 && S.activities.length) { const a = pick(S.activities); S.activities = S.activities.filter(x => x !== a); }
  else if (k === 7 && subs.length) { const s = pick(subs); S.subjects = S.subjects.filter(x => x !== s); }
  else if (k === 8) { const p = S.progreso['arq|pen-arq-1'] || (S.progreso['arq|pen-arq-1'] = { c: 'arq', p: 'pen-arq-1', at: 1, name: 'Arq', origen: '', passed: [], plan: [], conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null }); const c = 'C' + Math.floor(rnd() * 6); const dest = pick(['passed', 'plan', 'conv', 'fail']); ['passed', 'plan', 'conv', 'fail'].forEach(x => { p[x] = p[x].filter(y => y !== c); }); p[dest].push(c); }
  else if (k === 9) S.study.log.push({ date: '2026-10-' + String(1 + Math.floor(rnd() * 10)).padStart(2, '0'), min: 25, sub: '' });
  else if (k === 10 && subs.length) { const s = pick(subs); s.sessions = rnd() < 0.5 ? s.sessions.concat([{ id: 'h' + D.id + n, day: 1, start: 480, end: 540, room: 'A' }]) : s.sessions.slice(1); }
  else if (k === 11) S.settings.weekStart = rnd() < 0.5 ? 0 : 1;
  S.updatedAt = avanzar();
}

async function ronda(D, rnd, modo) {
  let r = await D.sync();
  for (let i = 0; i < 4 && r.decisiones && r.decisiones.length; i++) {
    const resoluciones = {};
    r.decisiones.forEach(d => { resoluciones[d.ruta] = {}; d.pendientes.forEach(c => { resoluciones[d.ruta][claveConflicto(c)] = modo === 'remoto' ? 'remoto' : (rnd() < 0.5 ? 'local' : 'remoto'); }); });
    r = await D.sync({ resoluciones, confirmado: true });
  }
  if (r.requiereConfirmacion) r = await D.sync({ confirmado: true });
  return r;
}

// FUZZ_N=300 node --test … ejecuta 300 semillas más (prueba de esfuerzo opcional); por defecto, 10 fijas.
const SEMILLAS = process.env.FUZZ_N ? Array.from({ length: +process.env.FUZZ_N }, (_, i) => 1000 + i) : [1, 2, 3, 7, 11, 42, 99, 123, 2026, 31337];
for (const semilla of SEMILLAS) {
  test('CONVERGENCIA (semilla ' + semilla + '): 3 dispositivos con cambios aleatorios, sin conexión intermitente, terminan idénticos y la nube coincide', async () => {
    const rnd = prng(semilla), nube = crearNubeFalsa();
    const base = estadoRico();
    const D = [crearDispositivo(nube, 'd-a', base), crearDispositivo(nube, 'd-b', vacio()), crearDispositivo(nube, 'd-c', vacio())];
    await ronda(D[0], rnd, 'azar'); await ronda(D[1], rnd, 'azar'); await ronda(D[2], rnd, 'azar');
    for (let paso = 0; paso < 60; paso++) {
      const d = D[Math.floor(rnd() * 3)];
      if (rnd() < 0.55) operar(d, rnd, paso);
      else { nube.caida = rnd() < 0.15; await ronda(d, rnd, 'azar'); nube.caida = false; }
    }
    nube.caida = false;
    for (let i = 0; i < 6; i++) for (const d of D) await ronda(d, rnd, 'remoto');
    const p = D.map(d => proyeccion(d.S));
    assert.equal(p[0], p[1]); assert.equal(p[1], p[2]);
    const enNube = textoEstable([...nube.vivos()].sort((a, b) => (a[0] < b[0] ? -1 : 1)));
    assert.equal(enNube, textoEstable([...D[0].registros().entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1))));
    for (const d of D) { const r = await d.sync(); assert.equal(r.subidos + r.bajados + r.borradosLocales + r.borradosRemotos, 0, 'estable: otra ronda no cambia nada'); }
  });
}
