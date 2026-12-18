import { S, cargar, guardar, error } from './fake-state.js';
import { crearEvaluador, aValoresDeRegla, Ts } from './evaluador-reglas.js';

/* Firestore FALSO en memoria. El control de acceso NO está escrito a mano: se ejecuta el texto real de firestore.rules con el intérprete de
 * evaluador-reglas.js (que no es el emulador oficial; ver su cabecera). Cada operación se evalúa con request.auth, request.time, resource y
 * request.resource.data, igual que haría Firebase, y un lote se rechaza completo si alguna escritura no está permitida. */

async function textoDeLasReglas() {
  if (globalThis.location && globalThis.location.origin && globalThis.location.origin !== 'null') {
    const r = await fetch(globalThis.location.origin + '/firestore.rules'); // la página de prueba sirve la raíz del repositorio
    if (!r.ok) throw new Error('no se pudo leer firestore.rules');
    return r.text();
  }
  const fs = await import('node:fs');
  return fs.readFileSync(new URL('../../../firestore.rules', import.meta.url), 'utf8');
}
const EVALUADOR_POR_DEFECTO = crearEvaluador(await textoDeLasReglas());

const MARCA = { __serverTimestamp: true };
const esMarca = v => v === MARCA;
let reloj = 0;

export const getFirestore = () => S.db || (S.db = { fake: true });
export const serverTimestamp = () => MARCA;
export const doc = (db, ...seg) => ({ tipo: 'doc', ruta: seg.join('/'), id: seg[seg.length - 1] });
export const collection = (db, ...seg) => ({ tipo: 'col', ruta: seg.join('/') });

const almacen = () => cargar('fs', {});
const ahoraNuevo = () => Date.now() + (++reloj);

const aGuardable = (v, ms) => {
  if (esMarca(v)) return { __ms: ms };
  if (v instanceof Date) return { __ms: v.getTime() };
  if (Array.isArray(v)) return v.map(x => aGuardable(x, ms));
  if (v && typeof v === 'object') { const o = {}; for (const k of Object.keys(v)) o[k] = aGuardable(v[k], ms); return o; }
  return v;
};
const esGuardadoTs = v => v && typeof v === 'object' && Object.keys(v).length === 1 && typeof v.__ms === 'number';
const aLeible = v => {
  if (Array.isArray(v)) return v.map(aLeible);
  if (v && typeof v === 'object') {
    if (esGuardadoTs(v)) return { toMillis: () => v.__ms, __ms: v.__ms };
    const o = {}; for (const k of Object.keys(v)) o[k] = aLeible(v[k]); return o;
  }
  return v;
};
const aRegla = v => {
  if (Array.isArray(v)) return v.map(aRegla);
  if (v && typeof v === 'object') {
    if (v instanceof Ts) return v;
    if (esGuardadoTs(v)) return new Ts(v.__ms);
    const o = {}; for (const k of Object.keys(v)) o[k] = aRegla(v[k]); return o;
  }
  return v;
};

function emailDe(uid) {
  const u = cargar('users', {})[uid];
  return u ? u.email : undefined;
}

/* Pide permiso a las reglas. Lanza permission-denied (o unavailable si se simula la falta de conexión). */
function decidir(op, ruta, { existente = null, nuevo, ahora } = {}) {
  if (S.opts.offline) throw error('unavailable');
  if (S.opts.denyFirestore) throw error('permission-denied'); // simula las reglas actuales del proyecto: niegan todo
  const auth = S.current ? { uid: S.current, token: { email: emailDe(S.current) } } : null;
  if (auth && auth.token.email === undefined) delete auth.token.email;
  S.log.push({ op, ruta, uid: S.current || null });
  const r = (S.evaluador || EVALUADOR_POR_DEFECTO).evaluar({
    op, ruta: ruta.split('/'), auth,
    existente: existente === null ? null : aRegla(existente),
    nuevo: nuevo === undefined ? undefined : aRegla(aValoresDeRegla(nuevo, ahora, esMarca)),
    ahora,
  });
  if (!r.permitido) { (S.denegados || (S.denegados = [])).push({ op, ruta, detalle: r.detalle }); throw error('permission-denied'); }
}

export async function getDoc(ref) {
  let d = almacen()[ref.ruta];
  decidir('get', ref.ruta, { existente: d === undefined ? null : d, ahora: ahoraNuevo() });
  if (S.opts.ocultarLecturas > 0 && d !== undefined) { S.opts.ocultarLecturas--; d = undefined; } // simula una lectura anterior a la escritura de otro dispositivo
  return { id: ref.id, exists: () => d !== undefined, data: () => (d === undefined ? undefined : aLeible(d)) };
}

export async function setDoc(ref, datos) {
  const fs = almacen(), antes = fs[ref.ruta], ms = ahoraNuevo();
  decidir(antes === undefined ? 'create' : 'update', ref.ruta, { existente: antes === undefined ? null : antes, nuevo: datos, ahora: ms });
  fs[ref.ruta] = aGuardable(datos, ms); guardar('fs', fs);
}

export async function updateDoc(ref, cambios) {
  const fs = almacen(), antes = fs[ref.ruta], ms = ahoraNuevo();
  const guardable = aGuardable(cambios, ms);
  decidir('update', ref.ruta, { existente: antes === undefined ? null : antes, nuevo: { ...(antes || {}), ...guardable }, ahora: ms });
  if (antes === undefined) throw error('not-found');
  fs[ref.ruta] = { ...antes, ...guardable }; guardar('fs', fs);
}

export async function deleteDoc(ref) {
  const fs = almacen(), antes = fs[ref.ruta];
  decidir('delete', ref.ruta, { existente: antes === undefined ? null : antes, ahora: ahoraNuevo() });
  delete fs[ref.ruta]; guardar('fs', fs);
}

export async function getDocs(col) {
  decidir('list', col.ruta, { ahora: ahoraNuevo() });
  const fs = almacen();
  const n = col.ruta.split('/').length;
  const docs = Object.keys(fs).filter(r => r.startsWith(col.ruta + '/') && r.split('/').length === n + 1).map(r => ({ id: r.split('/').pop(), data: () => aLeible(fs[r]) }));
  return { size: docs.length, forEach: cb => docs.forEach(cb) };
}

export function writeBatch() {
  const ops = [];
  return {
    set(ref, datos) { ops.push({ ref, datos }); },
    delete(ref) { ops.push({ ref, borrar: true }); },
    async commit() {
      if (S.opts.failBatchAfter >= 0 && S.batchesOk >= S.opts.failBatchAfter) throw error('unavailable');
      if (ops.length > 500) throw error('invalid-argument');
      const fs = almacen(), ms = ahoraNuevo();
      const nuevo = { ...fs };
      for (const o of ops) {   // todas las escrituras del lote comparten request.time; si una se rechaza, no se escribe ninguna
        const antes = nuevo[o.ref.ruta];
        if (o.borrar) {
          decidir('delete', o.ref.ruta, { existente: antes === undefined ? null : antes, ahora: ms });
          delete nuevo[o.ref.ruta];
          continue;
        }
        decidir(antes === undefined ? 'create' : 'update', o.ref.ruta, { existente: antes === undefined ? null : antes, nuevo: o.datos, ahora: ms });
        nuevo[o.ref.ruta] = aGuardable(o.datos, ms);
      }
      guardar('fs', nuevo); S.batchesOk++;
    },
  };
}
