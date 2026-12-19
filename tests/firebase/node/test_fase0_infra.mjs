// Fase 0 · infraestructura: sombra (almacén aislado por cuenta), identificador de dispositivo, interruptor beta, cola de cambios y estado visible.
import test from 'node:test';
import assert from 'node:assert/strict';
import { crearBackendMemoria, crearSombra, metaVaciaSombra } from '../../../js/unitrack/sombra.js';
import { idDispositivo, betaActiva, ponerBeta } from '../../../js/unitrack/dispositivo.js';
import { calcularPendientes, actualizarTocados, esperaDeReintento, registrarError, limpiarErrores, puedeReintentar } from '../../../js/unitrack/cola.js';
import { calcularEstado, crearAlmacenEstado, ESTADOS_SYNC } from '../../../js/unitrack/estado-sync.js';
import { huella } from '../../../js/unitrack/data-model.js';
import { STORAGE_KEYS } from '../../../js/unitrack/config.js';

const almacen = () => { const m = new Map(); return { getItem: k => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k), _m: m }; };

/* ---------- sombra ---------- */
test('sombra: guarda, recarga y quita registros; las lápidas conservan la revisión', async () => {
  const s = crearSombra({ uid: 'u1', backend: crearBackendMemoria() });
  await s.guardar(new Map([['subjects/a', { datos: { n: 1 }, rev: 3 }], ['subjects/b', { datos: null, rev: 2, borrado: true }]]), { ...metaVaciaSombra(), marca: 7 });
  let c = await s.cargar();
  assert.equal(c.registros.size, 2); assert.equal(c.meta.marca, 7);
  assert.equal(c.registros.get('subjects/a').huella, huella({ n: 1 }));
  assert.equal(c.registros.get('subjects/b').borrado, true); assert.equal(c.registros.get('subjects/b').rev, 2);
  await s.guardar(new Map([['subjects/a', null]]));
  c = await s.cargar();
  assert.deepEqual([...c.registros.keys()], ['subjects/b']);
});

test('sombra: cada cuenta tiene la suya; vaciar una no toca la otra', async () => {
  const b = crearBackendMemoria();
  const a = crearSombra({ uid: 'u1', backend: b }), o = crearSombra({ uid: 'u2', backend: b });
  await a.guardar(new Map([['tasks/1', { datos: { x: 1 }, rev: 1 }]]), { ...metaVaciaSombra(), marca: 1 });
  await o.guardar(new Map([['tasks/1', { datos: { x: 2 }, rev: 1 }]]), { ...metaVaciaSombra(), marca: 9 });
  assert.equal((await a.cargar()).registros.get('tasks/1').datos.x, 1);
  assert.equal((await o.cargar()).registros.get('tasks/1').datos.x, 2);
  await a.vaciar();
  assert.equal((await a.cargar()).registros.size, 0); assert.equal((await a.cargar()).meta.marca, 0);
  assert.equal((await o.cargar()).registros.size, 1); assert.equal((await o.cargar()).meta.marca, 9);
  assert.throws(() => crearSombra({ uid: '', backend: b }));
});

test('sombra: un lote inválido no aplica NADA (atómico) y lo guardado no comparte memoria con quien lo guardó', async () => {
  const b = crearBackendMemoria();
  await b.lote([{ op: 'put', clave: 'k', valor: { a: 1 } }]);
  await assert.rejects(() => b.lote([{ op: 'put', clave: 'x', valor: 1 }, { op: 'raro', clave: 'y' }]));
  assert.equal(await b.leer('x'), undefined);
  const dato = { n: { m: 1 } };
  const s = crearSombra({ uid: 'u1', backend: b });
  await s.guardar(new Map([['tasks/z', { datos: dato, rev: 1 }]]));
  dato.n.m = 99;
  assert.equal((await s.cargar()).registros.get('tasks/z').datos.n.m, 1);
});

/* ---------- dispositivo y beta ---------- */
test('identificador de dispositivo: aleatorio, estable, sin datos personales y se regenera si está dañado', () => {
  const a = almacen();
  const id = idDispositivo(a);
  assert.match(id, /^d-[a-z0-9]{16}$/);
  assert.equal(idDispositivo(a), id);
  a.setItem(STORAGE_KEYS.dispositivo, '{no json');
  const otro = idDispositivo(a);
  assert.match(otro, /^d-[a-z0-9]{16}$/); assert.notEqual(otro, id);
  assert.ok(!a.getItem(STORAGE_KEYS.dispositivo).includes('@'));
  assert.notEqual(idDispositivo(almacen()), id);
  assert.match(idDispositivo(null), /^d-/);
});

test('interruptor beta: apagado por defecto, por cuenta, y no afecta a otras cuentas', () => {
  const a = almacen();
  assert.equal(betaActiva('u1', a), false); assert.equal(betaActiva('', a), false); assert.equal(betaActiva(undefined, a), false);
  assert.equal(ponerBeta('u1', true, a), true);
  assert.equal(betaActiva('u1', a), true); assert.equal(betaActiva('u2', a), false);
  ponerBeta('u1', false, a);
  assert.equal(betaActiva('u1', a), false);
  assert.equal(ponerBeta('', true, a), false);
  a.setItem(STORAGE_KEYS.syncBeta, 'basura'); assert.equal(betaActiva('u1', a), false);
  a.setItem(STORAGE_KEYS.syncBeta, '[1]'); assert.equal(betaActiva('u1', a), false);
});

test('claves de almacenamiento: las existentes no cambian y las nuevas son distintas', () => {
  assert.equal(STORAGE_KEYS.cuenta, 'planificador-universitario:cuenta-v1');
  assert.equal(STORAGE_KEYS.sync, 'planificador-universitario:sync-v1');
  assert.equal(new Set(Object.values(STORAGE_KEYS)).size, Object.values(STORAGE_KEYS).length);
});

/* ---------- cola ---------- */
const ent = (datos, rev = 1, borrado = false) => ({ datos, rev, borrado, huella: borrado ? '' : huella(datos) });
test('cola: crear, editar y borrar se derivan de comparar con la sombra (sin mantener una lista aparte)', () => {
  const sombra = new Map([['subjects/a', ent({ n: 1 })], ['subjects/b', ent({ n: 1 })], ['subjects/c', ent({ n: 1 })], ['subjects/d', ent(null, 2, true)]]);
  const local = new Map([['subjects/a', { n: 1 }], ['subjects/b', { n: 2 }], ['subjects/e', { n: 1 }], ['subjects/d', { n: 5 }]]);
  const p = calcularPendientes(local, sombra);
  assert.deepEqual(p.ops.map(o => o.ruta + ':' + o.tipo), ['subjects/b:editar', 'subjects/c:borrar', 'subjects/d:crear', 'subjects/e:crear']);
  assert.equal(p.total, 4); assert.equal(p.borrados, 1);
});

test('cola: sin cambios no hay nada pendiente; es la misma tras recargar (determinista)', () => {
  const sombra = new Map([['subjects/a', ent({ n: 1 })]]), local = new Map([['subjects/a', { n: 1 }]]);
  assert.equal(calcularPendientes(local, sombra).total, 0);
  const a = calcularPendientes(new Map([['subjects/z', { n: 1 }], ['subjects/y', { n: 1 }]]), new Map());
  const b = calcularPendientes(new Map([['subjects/y', { n: 1 }], ['subjects/z', { n: 1 }]]), new Map());
  assert.deepEqual(a.ops, b.ops);
});

test('cola: «localVacio» avisa cuando aquí no queda nada pero la sombra recuerda datos', () => {
  const p = calcularPendientes(new Map(), new Map([['subjects/a', ent({ n: 1 })]]));
  assert.equal(p.localVacio, true); assert.equal(p.borrados, 1);
  assert.equal(calcularPendientes(new Map(), new Map()).localVacio, false);
});

test('cola: marcas de tiempo, errores con espera creciente y reintento', () => {
  const t = actualizarTocados({ 'a/1': 100 }, [{ ruta: 'a/1' }, { ruta: 'a/2' }], 500);
  assert.deepEqual(t, { 'a/1': 100, 'a/2': 500 });
  assert.deepEqual(actualizarTocados(t, [], 600), {});
  assert.equal(esperaDeReintento(1), 2000); assert.equal(esperaDeReintento(2), 4000); assert.equal(esperaDeReintento(99), 5 * 60 * 1000);
  let e = registrarError({}, 'a/1', 'x'.repeat(500), 1000);
  assert.equal(e['a/1'].intentos, 1); assert.equal(e['a/1'].mensaje.length, 200); assert.equal(puedeReintentar(e, 'a/1', 1500), false); assert.equal(puedeReintentar(e, 'a/1', 3001), true);
  e = registrarError(e, 'a/1', 'otra', 5000);
  assert.equal(e['a/1'].intentos, 2);
  assert.deepEqual(limpiarErrores(e, ['a/1']), {});
  assert.equal(puedeReintentar({}, 'zzz', 0), true);
});

/* ---------- estado visible ---------- */
test('estado: prioridad decisión > error > sin conexión > sincronizando > pendiente > sincronizado', () => {
  const base = { activo: true, enLinea: true };
  assert.equal(calcularEstado({ activo: false }).estado, ESTADOS_SYNC.DESACTIVADO);
  assert.equal(calcularEstado(base).estado, ESTADOS_SYNC.SINCRONIZADO);
  assert.equal(calcularEstado({ ...base, pendientes: 3 }).estado, ESTADOS_SYNC.PENDIENTE);
  assert.equal(calcularEstado({ ...base, pendientes: 3, sincronizando: true }).estado, ESTADOS_SYNC.SINCRONIZANDO);
  assert.equal(calcularEstado({ ...base, enLinea: false, pendientes: 3, sincronizando: true }).estado, ESTADOS_SYNC.SIN_CONEXION);
  assert.equal(calcularEstado({ ...base, enLinea: false, errores: 1 }).estado, ESTADOS_SYNC.ERROR);
  assert.equal(calcularEstado({ ...base, errores: 1, decisiones: 1 }).estado, ESTADOS_SYNC.DECISION);
  assert.equal(calcularEstado({ ...base, limitado: true }).estado, ESTADOS_SYNC.ERROR);
});

test('estado: los textos son claros, en singular/plural y mencionan que no se pierde nada', () => {
  const e1 = calcularEstado({ activo: true, enLinea: false, pendientes: 1 }), e2 = calcularEstado({ activo: true, enLinea: false, pendientes: 4 });
  assert.match(e1.detalle, /1 cambio queda guardado/); assert.match(e2.detalle, /4 cambios quedan guardados/);
  assert.equal(calcularEstado({ activo: true, enLinea: true }).etiqueta, 'Sincronizado');
  assert.match(calcularEstado({ activo: true, decisiones: 2 }).detalle, /No se pierde nada/);
  assert.match(calcularEstado({ activo: true, errores: 2 }).detalle, /a salvo/);
});

test('estado en Fase 0 (solo observación): nunca dice «Sincronizado» porque no se envía nada', () => {
  for (const pendientes of [0, 1, 5]) {
    const e = calcularEstado({ activo: true, soloObservacion: true, enLinea: true, pendientes });
    assert.equal(e.estado, ESTADOS_SYNC.OBSERVACION);
    assert.match(e.detalle, /no se envía nada/i);
  }
  assert.equal(calcularEstado({ activo: true, soloObservacion: true, limitado: true }).estado, ESTADOS_SYNC.ERROR);
});

test('almacén de estado: avisa solo cuando cambia lo visible y un oyente roto no afecta a los demás', () => {
  const a = crearAlmacenEstado({ activo: true, soloObservacion: true });
  const vistos = [];
  a.suscribir(() => { throw new Error('roto'); });
  const baja = a.suscribir(s => vistos.push(s.pendientes));
  a.poner({ pendientes: 1 }); a.poner({ pendientes: 1 }); a.poner({ pendientes: 2 });
  assert.deepEqual(vistos, [1, 2]);
  baja(); a.poner({ pendientes: 3 });
  assert.deepEqual(vistos, [1, 2]);
  assert.equal(a.actual().pendientes, 3);
});
