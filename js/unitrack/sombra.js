/* UniTrack · copia «sombra»: la última versión de cada registro en la que este dispositivo y la nube estuvieron de acuerdo.
 *
 * Es la BASE de la fusión de tres vías: sin ella solo se sabe que dos versiones difieren, no quién cambió qué. Vive en IndexedDB (no en
 * localStorage, que ya guarda los datos y los respaldos y tiene un tope de ~5 MB) y es una copia de LECTURA para el motor: la fuente de verdad
 * de la persona sigue siendo `planificador-universitario:v2`. Si se pierde, no se pierde ningún dato: la próxima sincronización vuelve a
 * fusionar de cero (primera vez) sin borrar nada.
 *
 * Entrada de un registro: {datos, rev, huella, borrado}. `borrado:true` es una lápida (se recuerda la revisión para no resucitar registros).
 * Metadatos por usuario (uid): {fase0, marca, tocados{ruta:ms}, errores{ruta:{mensaje,intentos,ultimo}}, creada, version}.
 * Todo está aislado por uid: otra cuenta en el mismo navegador jamás ve la sombra de la primera.
 */
import { huella } from './data-model.js';

export const SOMBRA_VERSION = 1;
export const NOMBRE_BD = 'unitrack-sync';

/* ---------- almacenes clave→valor ---------- */

export function crearBackendMemoria() {
  const m = new Map();
  const copia = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  return {
    tipo: 'memoria',
    async leer(k) { return copia(m.get(k)); },
    async entradas(prefijo) { return [...m.entries()].filter(([k]) => k.startsWith(prefijo)).map(([k, v]) => [k, copia(v)]); },
    async lote(ops) { // atómico: se valida todo antes de aplicar nada
      ops.forEach(o => { if (!o || typeof o.clave !== 'string' || (o.op !== 'put' && o.op !== 'del')) throw new Error('operación no válida'); });
      ops.forEach(o => { if (o.op === 'put') m.set(o.clave, copia(o.valor)); else m.delete(o.clave); });
    },
    _tamano: () => m.size,
  };
}

/* IndexedDB: un solo almacén «kv». Cada lote es UNA transacción (todo o nada). */
export function crearBackendIndexedDB(idb, nombre = NOMBRE_BD) {
  if (!idb || typeof idb.open !== 'function') throw new Error('IndexedDB no disponible');
  let abierta = null;
  const abrir = () => abierta || (abierta = new Promise((ok, mal) => {
    const rq = idb.open(nombre, 1);
    rq.onupgradeneeded = () => { if (!rq.result.objectStoreNames.contains('kv')) rq.result.createObjectStore('kv'); };
    rq.onsuccess = () => ok(rq.result);
    rq.onerror = () => { abierta = null; mal(rq.error || new Error('no se pudo abrir IndexedDB')); };
    rq.onblocked = () => { abierta = null; mal(new Error('IndexedDB bloqueada')); };
  }));
  const tx = async modo => (await abrir()).transaction('kv', modo);
  const esperar = t => new Promise((ok, mal) => { t.oncomplete = () => ok(); t.onerror = () => mal(t.error); t.onabort = () => mal(t.error || new Error('transacción cancelada')); });
  return {
    tipo: 'indexeddb',
    async leer(k) { const t = await tx('readonly'); const r = t.objectStore('kv').get(k); await esperar(t); return r.result; },
    async entradas(prefijo) {
      const t = await tx('readonly');
      const salida = [];
      const rq = t.objectStore('kv').openCursor(IDBKeyRange.bound(prefijo, prefijo + '\uffff'));
      rq.onsuccess = () => { const c = rq.result; if (c) { salida.push([c.key, c.value]); c.continue(); } };
      await esperar(t);
      return salida;
    },
    async lote(ops) {
      const t = await tx('readwrite');
      const s = t.objectStore('kv');
      ops.forEach(o => { if (o.op === 'put') s.put(o.valor, o.clave); else s.delete(o.clave); });
      await esperar(t);
    },
    cerrar() { if (abierta) abierta.then(d => d.close()).catch(() => {}); abierta = null; },
  };
}

/* ---------- sombra de un usuario ---------- */

export const metaVaciaSombra = () => ({ version: SOMBRA_VERSION, fase0: false, marca: 0, tocados: {}, errores: {}, creada: 0 });

export function crearSombra({ uid, backend }) {
  if (typeof uid !== 'string' || !uid) throw new Error('la sombra necesita el uid de la cuenta');
  if (!backend) throw new Error('la sombra necesita un almacén');
  const pReg = 's|' + uid + '|', kMeta = 'm|' + uid;
  return {
    uid,
    tipo: backend.tipo,
    /* {registros: Map<ruta, entrada>, meta} */
    async cargar() {
      const filas = await backend.entradas(pReg);
      const registros = new Map(filas.map(([k, v]) => [k.slice(pReg.length), v]));
      const meta = Object.assign(metaVaciaSombra(), (await backend.leer(kMeta)) || {});
      return { registros, meta };
    },
    /* cambios: Map<ruta, entrada|null> (null = quitar). Un solo lote atómico, junto con los metadatos si se dan. */
    async guardar(cambios, meta) {
      const ops = [];
      (cambios || new Map()).forEach((e, ruta) => {
        if (e === null || e === undefined) ops.push({ op: 'del', clave: pReg + ruta });
        else ops.push({ op: 'put', clave: pReg + ruta, valor: { datos: e.datos === undefined ? null : e.datos, rev: +e.rev || 0, huella: e.borrado ? '' : (e.huella || huella(e.datos)), borrado: !!e.borrado } });
      });
      if (meta) ops.push({ op: 'put', clave: kMeta, valor: meta });
      if (ops.length) await backend.lote(ops);
    },
    async guardarMeta(meta) { await backend.lote([{ op: 'put', clave: kMeta, valor: meta }]); },
    /* Quita la sombra de ESTA cuenta (no toca datos del estudiante ni la de otras cuentas). */
    async vaciar() {
      const filas = await backend.entradas(pReg);
      const ops = filas.map(([k]) => ({ op: 'del', clave: k }));
      ops.push({ op: 'del', clave: kMeta });
      await backend.lote(ops);
    },
  };
}
