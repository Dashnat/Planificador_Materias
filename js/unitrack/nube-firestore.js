/* UniTrack · la «nube» del motor de sincronización v2, sobre Cloud Firestore (Fase 1).
 *
 * Implementa la interfaz abstracta que usa motor.js:
 *   leerCambios(marca)                       → {cambios: Map<ruta, entrada>, marca}     (marca 0 = todo; si no, solo lo escrito desde esa hora del servidor)
 *   leerRutas(rutas)                         → Map<ruta, entrada|null>                   (lectura directa: null = no existe)
 *   escribir(ruta, datos|null, revEsperada)  → {ok:true, rev} | {ok:false, conflictoRev:true}   (datos null = lápida)
 *   observar(marca, dispositivo, alCambio, alError) → función que detiene la escucha (despierta al motor cuando OTRO dispositivo escribe)
 * entrada = {datos, rev, borrado, actualizadoEn, dispositivo}
 *
 * Reglas que cumple (las repiten firestore.rules en el servidor, que es lo que de verdad protege):
 *  - todo vive bajo users/{uid}/<colección>/{id}; {uid} es el de la sesión activa (si no coincide, se lanza un error antes de pedir nada);
 *  - cada registro va en un «sobre» {id, schemaVersion, updatedAt (hora del SERVIDOR), deleted, data, rev, device};
 *  - «comparar y cambiar»: se escribe la revisión SIGUIENTE a la esperada. Si otro dispositivo escribió antes, las reglas rechazan la escritura
 *    (permission-denied); aquí se vuelve a leer el registro para distinguir eso de un permiso real: si la revisión cambió se devuelve
 *    conflictoRev (el motor vuelve a leer y a fusionar), y si no, el error se propaga tal cual;
 *  - borrar = escribir una lápida (deleted:true). Un documento ausente NUNCA se interpreta como borrado;
 *  - nada se borra de la nube (solo «Eliminar cuenta» lo hace, en firestore-service.js) y nunca se tocan datos locales;
 *  - las operaciones tienen tiempo límite: sin conexión el SDK deja las escrituras en espera indefinida y la interfaz no debe quedarse colgada.
 */
import { SCHEMA_VERSION, USER_COLLECTIONS } from './config.js';
import { CloudError, aCloudError } from './auth-errors.js';
import { limpiarParaFirestore } from './firestore-service.js';
import { validarRegistro } from './modelo.js';
import { partirRuta } from './data-model.js';

export const MARGEN_MARCA_MS = 5000;   // al pedir «lo nuevo» se retrocede un poco: repetir un registro no daña (se compara por revisión)
export const LIMITE_OPERACION_MS = 20000;

const conLimite = (promesa, ms = LIMITE_OPERACION_MS) => new Promise((res, rej) => {
  const t = setTimeout(() => rej(new CloudError('unavailable', 'La nube no respondió a tiempo. Se reintentará.')), ms);
  Promise.resolve(promesa).then(v => { clearTimeout(t); res(v); }, e => { clearTimeout(t); rej(e); });
});
const aMillis = t => (t && typeof t.toMillis === 'function' ? t.toMillis() : typeof t === 'number' ? t : 0);
const revDe = x => (x && Number.isInteger(x.rev) && x.rev >= 0 ? x.rev : 0);

export function crearNubeFirestore({ fb, uid, tiempoLimite = LIMITE_OPERACION_MS }) {
  const actual = fb && fb.auth && fb.auth.currentUser;
  if (!actual || !actual.uid) throw new CloudError('unauthenticated', 'Inicia sesión para usar la nube.');
  if (actual.uid !== uid) throw new CloudError('permission-denied', 'No se puede acceder a datos de otra cuenta.');
  const F = fb.mods.fs;
  const colecciones = Object.values(USER_COLLECTIONS);
  const limite = p => conLimite(p, tiempoLimite);
  const refColeccion = c => F.collection(fb.db, 'users', uid, c);
  const refDe = ruta => { const { coleccion, id } = partirRuta(ruta); if (!colecciones.includes(coleccion)) throw new CloudError('invalid-argument', 'Colección desconocida.'); return F.doc(fb.db, 'users', uid, coleccion, id); };

  const entradaDe = x => {
    const d = x || {};
    return { datos: d.deleted ? null : (d.data && typeof d.data === 'object' ? d.data : {}), rev: revDe(d), borrado: !!d.deleted, actualizadoEn: aMillis(d.updatedAt), dispositivo: typeof d.device === 'string' ? d.device : '' };
  };

  return {
    uid,
    async leerCambios(marca) {
      const desde = +marca > 0 ? Math.max(0, +marca - MARGEN_MARCA_MS) : 0;
      let max = +marca > 0 ? +marca : 0;
      const cambios = new Map();
      try {
        const lotes = await Promise.all(colecciones.map(async c => {
          const col = refColeccion(c);
          const q = desde > 0 ? F.query(col, F.where('updatedAt', '>=', F.Timestamp.fromMillis(desde))) : col;
          const s = await limite(F.getDocs(q));
          const filas = [];
          s.forEach(d => filas.push([c + '/' + d.id, d.data() || {}]));
          return filas;
        }));
        lotes.forEach(filas => filas.forEach(([ruta, d]) => { cambios.set(ruta, entradaDe(d)); max = Math.max(max, aMillis(d.updatedAt)); }));
      } catch (e) { throw aCloudError(e); }
      return { cambios, marca: max };
    },

    async leerRutas(rutas) {
      const salida = new Map();
      try {
        await Promise.all([...new Set(rutas)].map(async r => {
          const s = await limite(F.getDoc(refDe(r)));
          salida.set(r, s.exists() ? entradaDe(s.data()) : null);
        }));
      } catch (e) { throw aCloudError(e); }
      return salida;
    },

    async escribir(ruta, datos, revEsperada, extra = {}) {
      const { coleccion, id } = partirRuta(ruta);
      const esperada = Math.max(0, Math.floor(+revEsperada || 0));
      if (datos !== null) {
        const v = validarRegistro(coleccion, id, datos);
        if (!v.ok) throw new CloudError('invalid-argument', 'No se puede guardar «' + ruta + '» en la nube: ' + v.motivo + '.');
      }
      const ref = refDe(ruta);
      const sobre = {
        id, schemaVersion: SCHEMA_VERSION, updatedAt: F.serverTimestamp(), deleted: datos === null,
        data: datos === null ? {} : limpiarParaFirestore(datos), rev: esperada + 1,
        device: String(extra.dispositivo || 'desconocido').slice(0, 40) || 'desconocido',
      };
      try {
        await limite(F.setDoc(ref, sobre));
        return { ok: true, rev: sobre.rev, actualizadoEn: Date.now() };
      } catch (e) {
        const err = aCloudError(e);
        if (err.code !== 'permission-denied') throw err;
        // ¿otro dispositivo escribió antes (la revisión cambió) o es un permiso real?
        let s;
        try { s = await limite(F.getDoc(ref)); } catch (e2) { throw err; }
        const hay = s.exists();
        const revActual = hay ? revDe(s.data()) : 0;
        if (revActual !== esperada) return { ok: false, conflictoRev: true };
        throw err;
      }
    },

    /* Escucha en vivo UNA consulta por colección («lo escrito desde `marca`»): Firestore entrega solo lo que cambia, y tras una desconexión,
     * solo lo que cambió mientras tanto. Los avisos de las escrituras de este mismo dispositivo se ignoran. */
    observar(marca, dispositivo, alCambio, alError) {
      const desde = +marca > 0 ? F.Timestamp.fromMillis(Math.max(0, +marca - MARGEN_MARCA_MS)) : null;
      const paradas = [];
      try {
        colecciones.forEach(c => {
          const col = refColeccion(c);
          const q = desde ? F.query(col, F.where('updatedAt', '>=', desde)) : col;
          paradas.push(F.onSnapshot(q, snap => {
            const m = snap.metadata || {};
            if (m.hasPendingWrites) return;
            let cambios = [];
            try { cambios = typeof snap.docChanges === 'function' ? snap.docChanges() : []; } catch (e) { cambios = []; }
            const ajeno = cambios.some(ch => ch.type !== 'removed' && (((ch.doc && ch.doc.data()) || {}).device !== dispositivo));
            if (ajeno) { try { alCambio(); } catch (e) { /* un fallo del consumidor no corta la escucha */ } }
          }, e => { try { if (alError) alError(aCloudError(e)); } catch (e2) { /* nada */ } }));
        });
      } catch (e) { paradas.forEach(f => { try { f(); } catch (e2) { /* nada */ } }); throw aCloudError(e); }
      return () => paradas.forEach(f => { try { f(); } catch (e) { /* nada */ } });
    },
  };
}
