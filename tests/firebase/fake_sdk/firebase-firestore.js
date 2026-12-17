import { S, cargar, guardar, error } from './fake-state.js';

const INSTITUCIONALES = ['institutionalCalendar', 'academicPrograms', 'pensums', 'publishedResources'];
const MARCA = { __serverTimestamp: true };
let reloj = 0;

export const getFirestore = () => S.db || (S.db = { fake: true });
export const serverTimestamp = () => MARCA;
export const doc = (db, ...seg) => ({ tipo: 'doc', ruta: seg.join('/'), id: seg[seg.length - 1] });
export const collection = (db, ...seg) => ({ tipo: 'col', ruta: seg.join('/') });

const almacen = () => cargar('fs', {});

/* Misma idea que firestore.rules: solo lo propio (users/<uid>/…) y, en lectura, lo institucional. */
function permitir(ruta, op) {
  if (S.opts.offline) throw error('unavailable');
  if (S.opts.denyFirestore) throw error('permission-denied');
  const uid = S.current;
  if (!uid) throw error('permission-denied');
  const p = ruta.split('/');
  S.log.push({ op, ruta, uid });
  if (p[0] === 'users') {
    if (p[1] !== uid) throw error('permission-denied');
    if (p.length === 2 && op === 'list') throw error('permission-denied');
    return;
  }
  if (INSTITUCIONALES.includes(p[0]) && op !== 'write') return;
  throw error('permission-denied');
}

const aGuardable = (v, ms) => {
  if (v === MARCA) return { __ms: ms };
  if (Array.isArray(v)) return v.map(x => aGuardable(x, ms));
  if (v && typeof v === 'object') { const o = {}; for (const k of Object.keys(v)) o[k] = aGuardable(v[k], ms); return o; }
  return v;
};
const aLeible = v => {
  if (Array.isArray(v)) return v.map(aLeible);
  if (v && typeof v === 'object') {
    if (Object.keys(v).length === 1 && typeof v.__ms === 'number') return { toMillis: () => v.__ms, __ms: v.__ms };
    const o = {}; for (const k of Object.keys(v)) o[k] = aLeible(v[k]); return o;
  }
  return v;
};

export async function getDoc(ref) {
  permitir(ref.ruta, 'read');
  const d = almacen()[ref.ruta];
  return { id: ref.id, exists: () => d !== undefined, data: () => (d === undefined ? undefined : aLeible(d)) };
}

export async function setDoc(ref, datos) {
  permitir(ref.ruta, 'write');
  const fs = almacen(); fs[ref.ruta] = aGuardable(datos, Date.now() + (++reloj)); guardar('fs', fs);
}

export async function updateDoc(ref, cambios) {
  permitir(ref.ruta, 'write');
  const fs = almacen();
  if (!fs[ref.ruta]) throw error('not-found');
  fs[ref.ruta] = { ...fs[ref.ruta], ...aGuardable(cambios, Date.now() + (++reloj)) }; guardar('fs', fs);
}

export async function deleteDoc(ref) {
  permitir(ref.ruta, 'write');
  const fs = almacen(); delete fs[ref.ruta]; guardar('fs', fs);
}

export async function getDocs(col) {
  permitir(col.ruta, 'list');
  const fs = almacen();
  const docs = Object.keys(fs).filter(r => r.startsWith(col.ruta + '/') && r.split('/').length === col.ruta.split('/').length + 1).map(r => ({ id: r.split('/').pop(), data: () => aLeible(fs[r]) }));
  return { size: docs.length, forEach: cb => docs.forEach(cb) };
}

export function writeBatch() {
  const ops = [];
  return {
    set(ref, datos) { ops.push({ ref, datos }); },
    async commit() {
      if (S.opts.failBatchAfter >= 0 && S.batchesOk >= S.opts.failBatchAfter) throw error('unavailable');
      if (ops.length > 500) throw error('invalid-argument');
      ops.forEach(o => permitir(o.ref.ruta, 'write'));
      const fs = almacen(); const ms = Date.now() + (++reloj);
      ops.forEach(o => { fs[o.ref.ruta] = aGuardable(o.datos, ms); });
      guardar('fs', fs); S.batchesOk++;
    },
  };
}
