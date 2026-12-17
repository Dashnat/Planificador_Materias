/* UniTrack · carga e inicialización de Firebase (SDK modular por CDN, versión fija).
 *
 * - Se carga SOLO cuando hace falta (la persona abre la cuenta o ya había iniciado sesión antes): quien no usa cuenta no hace ninguna
 *   petición a Google.
 * - Una sola instancia por página: aunque este módulo se importe dos veces, la aplicación de Firebase se crea una vez
 *   (getApps/getApp + una ranura en globalThis).
 * - Si no se puede cargar (sin conexión, bloqueado), se lanza un CloudError y la app sigue en modo local, sin tocar nada.
 */
import { FIREBASE_CDN, firebaseConfig } from './config.js';
import { CloudError } from './auth-errors.js';

const RANURA = '__UNITRACK_FIREBASE__';
const G = globalThis;

function ranura() {
  return G[RANURA] || (G[RANURA] = { promesa: null, fb: null, inicializaciones: 0 });
}

export function urlDelSdk(nombre) {
  return FIREBASE_CDN + '/' + nombre + '.js';
}

/* importador: se puede sustituir en pruebas; por defecto es el import() del navegador. */
export async function getFirebase(importador) {
  const r = ranura();
  if (r.fb) return r.fb;
  if (r.promesa) return r.promesa;
  const imp = importador || (url => import(url));
  r.promesa = (async () => {
    try {
      const [appM, authM, fsM] = await Promise.all([imp(urlDelSdk('firebase-app')), imp(urlDelSdk('firebase-auth')), imp(urlDelSdk('firebase-firestore'))]);
      let app;
      if (appM.getApps().length) app = appM.getApp();
      else { r.inicializaciones++; app = appM.initializeApp(firebaseConfig); }
      r.fb = Object.freeze({ app, auth: authM.getAuth(app), db: fsM.getFirestore(app), mods: Object.freeze({ app: appM, auth: authM, fs: fsM }) });
      return r.fb;
    } catch (e) {
      r.promesa = null; // un fallo no se recuerda: se puede reintentar al volver la conexión
      throw new CloudError('sin-servicio', 'No se pudo cargar el servicio de cuentas (¿sin conexión o bloqueado?). UniTrack sigue funcionando en este dispositivo.', e);
    }
  })();
  return r.promesa;
}

export function inicializacionesDeFirebase() {
  return ranura().inicializaciones;
}

/* Solo para pruebas. */
export function reiniciarSdkParaPruebas() {
  delete G[RANURA];
}
