/* UniTrack · acceso a Cloud Firestore (perfil y registros de sincronización).
 *
 * Reglas de este módulo (las reglas de firestore.rules las repiten en el servidor, que es lo que de verdad protege):
 *  - Todo documento privado vive bajo users/{uid}/…, y {uid} tiene que ser el de la sesión activa: aquí se comprueba antes de pedir nada.
 *  - Los datos institucionales (institutionalCalendar, academicPrograms, pensums, publishedResources) solo se LEEN; este módulo no escribe ahí.
 *  - Cada registro sincronizado va en un «sobre» {id, schemaVersion, updatedAt (hora del servidor), deleted, data}: un borrado es un sobre con
 *    deleted=true (así los demás dispositivos se enteran) y las generaciones nunca dependen de relojes del cliente.
 *  - Ninguna función borra ni cambia datos locales.
 */
import { INSTITUTIONAL_COLLECTIONS, SCHEMA_VERSION, USER_COLLECTIONS } from './config.js';
import { CloudError, aCloudError, mensajeDeError } from './auth-errors.js';
import { validarFoto } from './foto.js';

const RE_ID = /^[A-Za-z0-9_-]{1,80}$/;
const COLECCIONES_PRIVADAS = new Set(Object.values(USER_COLLECTIONS));
const TAM_LOTE = 400; // Firestore admite 500 operaciones por lote
const MAX_BYTES_DATOS = 900000; // un documento de Firestore admite 1 MiB: se deja margen para el sobre
const bytesDe = v => { try { return new TextEncoder().encode(JSON.stringify(v)).length; } catch (e) { return Infinity; } };

export const idValido = id => typeof id === 'string' && RE_ID.test(id);

function uidActivo(fb, uid) {
  const u = fb && fb.auth && fb.auth.currentUser;
  if (!u || !u.uid) throw new CloudError('unauthenticated', 'Inicia sesión para usar la nube.');
  if (uid !== undefined && uid !== u.uid) throw new CloudError('permission-denied', 'No se puede acceder a datos de otra cuenta.');
  return u.uid;
}

function coleccionPrivada(nombre) {
  if (!COLECCIONES_PRIVADAS.has(nombre)) throw new CloudError('invalid-argument', 'Colección desconocida: ' + String(nombre).slice(0, 40));
  return nombre;
}

/* Valor apto para Firestore: sin undefined, sin NaN/Infinity, sin matrices dentro de matrices (Firestore no las admite). */
export function limpiarParaFirestore(v, profundidad = 0) {
  if (profundidad > 40) throw new CloudError('invalid-argument', 'Los datos tienen demasiados niveles.');
  if (v === undefined || v === null) return null;
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  if (typeof v === 'string' || typeof v === 'boolean') return v;
  if (Array.isArray(v)) {
    return v.map(x => {
      if (Array.isArray(x)) throw new CloudError('invalid-argument', 'Firestore no admite listas dentro de listas.');
      return limpiarParaFirestore(x, profundidad + 1);
    });
  }
  if (typeof v === 'object') {
    const o = {};
    for (const k of Object.keys(v)) {
      if (v[k] === undefined || typeof v[k] === 'function') continue;
      if (!k || k.includes('/') || k === '.' || k === '..' || /^__.*__$/.test(k)) throw new CloudError('invalid-argument', 'Nombre de campo no permitido: ' + String(k).slice(0, 30));
      o[k] = limpiarParaFirestore(v[k], profundidad + 1);
    }
    return o;
  }
  return null;
}

export function crearSobre(fb, id, data, borrado) {
  if (!idValido(id)) throw new CloudError('invalid-argument', 'Identificador no válido.');
  return {
    id,
    schemaVersion: SCHEMA_VERSION,
    updatedAt: fb.mods.fs.serverTimestamp(),
    deleted: !!borrado,
    data: borrado ? {} : limpiarParaFirestore(data),
  };
}

const aMillis = t => (t && typeof t.toMillis === 'function' ? t.toMillis() : typeof t === 'number' ? t : 0);

/* ---------- perfil: users/{uid} ---------- */

export async function leerPerfil(fb, uid) {
  const id = uidActivo(fb, uid);
  const F = fb.mods.fs;
  try {
    const s = await F.getDoc(F.doc(fb.db, 'users', id));
    return s.exists() ? s.data() : null;
  } catch (e) { throw aCloudError(e); }
}

export async function crearPerfil(fb, usuario, semilla) {
  const id = uidActivo(fb, usuario && usuario.uid);
  const F = fb.mods.fs;
  const sem = semilla || {};
  const perfil = {
    schemaVersion: SCHEMA_VERSION,
    displayName: String((usuario && usuario.displayName) || sem.displayName || '').slice(0, 60),
    email: String((usuario && usuario.email) || '').toLowerCase().slice(0, 120),
    career: String(sem.career || '').slice(0, 120),
    createdAt: F.serverTimestamp(),
    updatedAt: F.serverTimestamp(),
    preferences: limpiarParaFirestore(sem.preferences || {}),
    onboarding: { completed: false },
  };
  try { await F.setDoc(F.doc(fb.db, 'users', id), perfil); } catch (e) { throw aCloudError(e); }
  return perfil;
}

/* Lee el perfil y lo crea si no existe. Si la nube lo rechaza (reglas aún sin publicar, sin conexión…) NO falla la sesión:
 * devuelve {pendiente:true, error} y la cuenta sigue funcionando; se reintenta en el próximo inicio. */
export async function asegurarPerfil(fb, usuario, semilla) {
  try {
    const existente = await leerPerfil(fb, usuario.uid);
    if (existente) return { perfil: existente, creado: false, pendiente: false };
    const nuevo = await crearPerfil(fb, usuario, semilla);
    return { perfil: nuevo, creado: true, pendiente: false };
  } catch (e) {
    const error = aCloudError(e);
    if (error.code === 'permission-denied') {
      // Si otro dispositivo creó el perfil justo antes, nuestra escritura se toma como un reemplazo y las reglas la rechazan (createdAt no cambia):
      // en ese caso el perfil ya existe y basta con leerlo.
      try { const p = await leerPerfil(fb, usuario.uid); if (p) return { perfil: p, creado: false, pendiente: false }; } catch (e2) { /* sigue pendiente */ }
    }
    return { perfil: null, creado: false, pendiente: true, error };
  }
}

export async function actualizarPerfil(fb, uid, cambios) {
  const id = uidActivo(fb, uid);
  const F = fb.mods.fs;
  const permitidos = ['displayName', 'career', 'preferences', 'onboarding', 'photo'];
  const c = {};
  for (const k of Object.keys(cambios || {})) {
    if (!permitidos.includes(k)) throw new CloudError('invalid-argument', 'Campo de perfil no permitido: ' + String(k).slice(0, 30));
    // photo: null quita la foto (se borra el campo); cualquier otro valor se valida de nuevo antes de enviarlo
    c[k] = k === 'photo' && cambios[k] === null ? F.deleteField() : k === 'photo' ? validarFoto(cambios[k]) : limpiarParaFirestore(cambios[k]);
  }
  c.updatedAt = F.serverTimestamp();
  try { await F.updateDoc(F.doc(fb.db, 'users', id), c); } catch (e) { throw aCloudError(e); }
}

/* Escucha el perfil en vivo con UN solo oyente (onSnapshot): el nombre y la foto de otro dispositivo llegan sin recargar y, tras una
 * desconexión, Firestore entrega solo lo que cambió al volver la red. `alDato(perfil, meta)` recibe el perfil (null si no existe) y
 * `meta = {local, desdeCache}`; `alError(CloudError)` solo se llama si la escucha termina (p. ej. permission-denied). Devuelve la función
 * que detiene la escucha. */
export function observarPerfil(fb, uid, alDato, alError) {
  const id = uidActivo(fb, uid);
  const F = fb.mods.fs;
  return F.onSnapshot(F.doc(fb.db, 'users', id),
    s => {
      const m = s.metadata || {};
      try { alDato(s.exists() ? s.data() : null, { local: !!m.hasPendingWrites, desdeCache: !!m.fromCache }); } catch (e) { /* un fallo del consumidor no corta la escucha */ }
    },
    e => { try { if (alError) alError(aCloudError(e)); } catch (e2) { /* nada */ } });
}

/* ---------- eliminación de la información de una cuenta ---------- */

/* Borra TODO lo que UniTrack guardó de esa cuenta en Firestore: los registros de las colecciones privadas y, al final, el perfil users/{uid}.
 * Después lo VERIFICA volviendo a leer: si queda algo (o no se puede comprobar) lanza un error y NO da el borrado por hecho. Nunca toca datos
 * locales ni documentos institucionales. Las reglas permiten a la persona borrar solo lo suyo. */
export async function eliminarDatosDeUsuario(fb, uid) {
  const id = uidActivo(fb, uid);
  const F = fb.mods.fs;
  const colecciones = Object.values(USER_COLLECTIONS);
  const pendientes = [];
  for (const c of colecciones) {
    try {
      const s = await F.getDocs(F.collection(fb.db, 'users', id, c));
      s.forEach(d => pendientes.push([c, d.id]));
    } catch (e) { throw aCloudError(e); }
  }
  let borrados = 0;
  for (let i = 0; i < pendientes.length; i += TAM_LOTE) {
    const trozo = pendientes.slice(i, i + TAM_LOTE);
    const lote = F.writeBatch(fb.db);
    trozo.forEach(([c, d]) => lote.delete(F.doc(fb.db, 'users', id, c, d)));
    try { await lote.commit(); borrados += trozo.length; } catch (e) { const err = aCloudError(e); err.borrados = borrados; throw err; }
  }
  try { await F.deleteDoc(F.doc(fb.db, 'users', id)); } catch (e) { const err = aCloudError(e); err.borrados = borrados; throw err; }
  // verificación: nada debe quedar
  for (const c of colecciones) {
    let quedan;
    try { const s = await F.getDocs(F.collection(fb.db, 'users', id, c)); quedan = s.size; } catch (e) { throw aCloudError(e); }
    if (quedan > 0) throw new CloudError('eliminacion-incompleta', 'Quedaron ' + quedan + ' registros en «' + c + '» después de borrar.');
  }
  try {
    const p = await F.getDoc(F.doc(fb.db, 'users', id));
    if (p.exists()) throw new CloudError('eliminacion-incompleta', 'El perfil de la cuenta sigue en la nube después de borrarlo.');
  } catch (e) { throw aCloudError(e); }
  return { documentos: borrados + 1 };
}

/* ---------- registros sincronizados: users/{uid}/<colección>/{id} ---------- */

export async function leerColeccion(fb, uid, coleccion) {
  const id = uidActivo(fb, uid);
  coleccionPrivada(coleccion);
  const F = fb.mods.fs;
  try {
    const s = await F.getDocs(F.collection(fb.db, 'users', id, coleccion));
    const salida = [];
    s.forEach(d => {
      const x = d.data() || {};
      salida.push({ coleccion, id: d.id, deleted: !!x.deleted, data: x.data && typeof x.data === 'object' ? x.data : {}, updatedAt: aMillis(x.updatedAt), schemaVersion: x.schemaVersion });
    });
    return salida;
  } catch (e) { throw aCloudError(e); }
}

/* Lee todas las colecciones privadas. Si alguna falla se lanza el error: nunca se devuelve una nube «vacía» por un fallo de lectura. */
export async function leerTodo(fb, uid) {
  const out = [];
  for (const c of Object.values(USER_COLLECTIONS)) out.push(...(await leerColeccion(fb, uid, c)));
  return out;
}

/* Escribe registros (sobres) en lotes. ops: [{coleccion, id, data, borrado}].
 * - Un registro cuyos DATOS no se pueden guardar (listas dentro de listas, nombres de campo no válidos, más de ~1 MB) se RECHAZA solo a él:
 *   se informa en `rechazados` y el resto se escribe con normalidad (un dato raro no debe impedir guardar todo lo demás).
 * - Un error de programación (colección desconocida, id con formato no válido) sí lanza: nunca debe llegar aquí.
 * - Si un lote falla, el error lleva en .hechos las rutas ya confirmadas (lotes anteriores) y en .rechazados las rechazadas, para que la
 *   sincronización solo marque como acordadas las confirmadas. */
export async function escribirRegistros(fb, uid, ops) {
  const id = uidActivo(fb, uid);
  const F = fb.mods.fs;
  const preparadas = [], rechazados = [];
  for (const o of ops) {
    coleccionPrivada(o.coleccion);
    if (!idValido(o.id)) throw new CloudError('invalid-argument', 'Identificador no válido.');
    const ruta = o.coleccion + '/' + o.id;
    try {
      const sobre = crearSobre(fb, o.id, o.data, o.borrado);
      if (bytesDe(sobre.data) > MAX_BYTES_DATOS) throw new CloudError('invalid-argument', 'El registro es demasiado grande para la nube (máximo cercano a 1 MB).');
      preparadas.push({ o, ruta, sobre });
    } catch (e) {
      rechazados.push({ ruta, motivo: (e && e.name === 'CloudError' && e.message) ? e.message : mensajeDeError(e) });
    }
  }
  const hechos = [];
  for (let i = 0; i < preparadas.length; i += TAM_LOTE) {
    const trozo = preparadas.slice(i, i + TAM_LOTE);
    const lote = F.writeBatch(fb.db);
    trozo.forEach(p => lote.set(F.doc(fb.db, 'users', id, p.o.coleccion, p.o.id), p.sobre));
    try {
      await lote.commit();
      hechos.push(...trozo.map(p => p.ruta));
    } catch (e) {
      const err = aCloudError(e);
      err.hechos = hechos;
      err.rechazados = rechazados;
      throw err;
    }
  }
  return { hechos, rechazados };
}

/* ---------- datos institucionales (solo lectura) ---------- */
export async function leerInstitucional(fb, coleccion) {
  if (!INSTITUTIONAL_COLLECTIONS.includes(coleccion)) throw new CloudError('invalid-argument', 'Colección institucional desconocida.');
  uidActivo(fb);
  const F = fb.mods.fs;
  try {
    const s = await F.getDocs(F.collection(fb.db, coleccion));
    const salida = [];
    s.forEach(d => salida.push({ id: d.id, ...d.data() }));
    return salida;
  } catch (e) { throw aCloudError(e); }
}
