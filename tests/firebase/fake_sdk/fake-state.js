/* SDK de Firebase FALSO para pruebas (no es Firebase: no habla con ningún servidor).
 * Imita lo justo de firebase-app / firebase-auth / firebase-firestore para probar el código de UniTrack sin red ni cuenta real:
 *  - usuarios y sesión persisten en localStorage del navegador de prueba (clave «fake:*»), como la persistencia real;
 *  - Firestore vive en memoria (y en «fake:fs»), y aplica la misma regla de acceso que firestore.rules: solo users/<mi uid>/… y
 *    lectura de las colecciones institucionales; todo lo demás da permission-denied;
 *  - registra cada ruta pedida en __FAKE_FB__.log para comprobar que nada sale de users/<uid>.
 * Las contraseñas solo se guardan como huella (así se puede comprobar que ninguna contraseña queda escrita en claro).
 */
const G = globalThis;

export const S = G.__FAKE_FB__ || (G.__FAKE_FB__ = {
  apps: [], inits: 0, log: [], current: undefined, listeners: [], auth: null, db: null, resets: [], batchesOk: 0,
  opts: { denyFirestore: false, denyData: false, offline: false, failBatchAfter: -1, resetThrowsNotFound: false, updateProfileDemora: 0, requiereLoginReciente: false, deleteUserFalla: false },
  reautenticadoEn: 0,
});

const almacen = () => { try { return G.localStorage || null; } catch (e) { return null; } };

export function cargar(clave, def) {
  const l = almacen();
  if (!l) return S['mem:' + clave] !== undefined ? S['mem:' + clave] : def;
  try { const v = JSON.parse(l.getItem('fake:' + clave) || 'null'); return v === null ? def : v; } catch (e) { return def; }
}
export function guardar(clave, val) {
  const l = almacen();
  if (!l) { S['mem:' + clave] = val; return; }
  l.setItem('fake:' + clave, JSON.stringify(val));
}

export function huella(txt) {
  let h = 5381;
  for (let i = 0; i < txt.length; i++) h = ((h << 5) + h + txt.charCodeAt(i)) | 0;
  return 'h' + (h >>> 0).toString(36);
}

export function error(code) {
  const e = new Error('Firebase: Error (' + code + ').');
  e.code = code;
  return e;
}

export function reiniciar() {
  S.apps.length = 0; S.inits = 0; S.log.length = 0; S.current = undefined; S.listeners.length = 0; S.auth = null; S.db = null; S.resets.length = 0; S.batchesOk = 0;
  Object.assign(S.opts, { denyFirestore: false, denyData: false, offline: false, failBatchAfter: -1, resetThrowsNotFound: false, updateProfileDemora: 0, requiereLoginReciente: false, deleteUserFalla: false });
  S.reautenticadoEn = 0;
  if (typeof S.alReiniciar === 'function') S.alReiniciar(); // el Firestore falso cierra sus escuchas abiertas
  const l = almacen();
  if (l) for (const k of Object.keys(l)) if (k.startsWith('fake:')) l.removeItem(k);
  for (const k of Object.keys(S)) if (k.startsWith('mem:')) delete S[k];
}
