/* UniTrack · punto de entrada de la nube (cuentas de Firebase).
 *
 * index.html carga este módulo solo en http(s) (GitHub Pages o servidor local), nunca desde file:// ni dentro de Claude. Si algo falla, la app
 * sigue en modo local, igual que antes. Recibe un «puente» (window.UniTrackBridge) que la app define con lo mínimo que necesita saber la nube:
 *   getExport()      → copia del estado de la app (misma forma que el JSON de «Exportar»)
 *   leerEstado()     → estado actual S (solo lectura)
 *   aplicarEstado(x) → pasa un estado por migrate/normalize y lo guarda con las funciones de la app
 *   makeBackup(txt)  → crea una copia de seguridad local (la misma de Respaldos)
 *   semillaPerfil()  → {displayName, career, preferences} del perfil local, para sugerir el perfil de la nube
 *   perfil()         → {name, email, carreraId, carrera, pensumId} del perfil local (para prellenar formularios)
 *   alAutenticar(i)  → se llama al terminar un registro o un inicio de sesión (la app sigue con carrera/pensum o con lo que estaba haciendo)
 *   alPerfilNube(p)  → llegó el perfil de la nube (al iniciar sesión o porque otro dispositivo lo cambió): la app actualiza nombre y pantalla
 *   alCerrarSesion() / alCuentaEliminada() / irAMiCuenta() → la app actualiza su pantalla
 *   toast(msg)       → aviso en pantalla
 */
import { FLAGS, STORAGE_KEYS } from './config.js';
import { getFirebase } from './sdk.js';
import { crearSesion } from './session.js';
import { crearInterfaz } from './account-ui.js';
import { crearPaginaCuenta } from './cuenta-pagina.js';
import { metaEnAlmacen, metaVacia, sincronizar, vistaPrevia } from './sync-service.js';
import { FOTO, comprimirImagen, dataUrlDeFoto, fotoDesdeDataUrl, validarFoto } from './foto.js';
import { crearSincronizador } from './sincronizador.js';
import { crearDecisionesUI } from './decisiones-ui.js';

export function crearContextoSync(puente, almacen) {
  const meta = metaEnAlmacen(almacen);
  return {
    leerEstado: () => puente.leerEstado(),
    aplicarEstado: x => puente.aplicarEstado(x),
    respaldar: etiqueta => puente.makeBackup(etiqueta),
    leerMeta: () => meta.leer() || metaVacia(),
    guardarMeta: m => meta.guardar(m),
    ahora: () => Date.now(),
  };
}

export function start(puente, opciones = {}) {
  const almacen = opciones.almacen || globalThis.localStorage;
  const sesion = crearSesion({ cargarFirebase: () => getFirebase(opciones.importador), almacen, puente });
  const ui = crearInterfaz({ sesion, puente });
  /* Fase 1 de la sincronización: OPCIONAL, por cuenta y apagada por defecto (interruptor «prueba beta» en Mi cuenta). Con ella activa, los datos de la
     persona se sincronizan entre sus dispositivos con el motor de la Fase 0 (fusión de tres vías, decisiones ante conflictos, copias de seguridad). */
  const sincronizador = crearSincronizador({
    sesion, puente, almacen, indexedDB: opciones.indexedDB === undefined ? globalThis.indexedDB : opciones.indexedDB,
    ...(opciones.sincronizador || {}),
    alOfrecer: uid => { if (puente.ofrecerUnion) puente.ofrecerUnion(uid); },
  });
  const decisiones = crearDecisionesUI({ sincronizador, puente });
  const pagina = crearPaginaCuenta({ sesion, puente, ui, sync: sincronizador, decisiones });
  const ctx = crearContextoSync(puente, almacen);

  const api = {
    sesion, ui,
    /* Foto de perfil de la cuenta: validación, compresión en el navegador y conversión a data URL (sin red). */
    foto: Object.freeze({ LIMITES: FOTO, comprimirImagen, dataUrlDeFoto, fotoDesdeDataUrl, validarFoto }),
    abrir: v => ui.abrir(v),
    accion: n => ui.accion(n),
    /* Pinta en `el` la parte de «Mi cuenta» que depende de la nube (acceso, seguridad, administración). */
    pintarCuenta: el => pagina.pintar(el),
    /* La sincronización de datos está preparada pero no se ofrece ni se ejecuta sola mientras FLAGS.sincronizacionAutomatica sea false. */
    sincronizacion: {
      habilitada: () => FLAGS.sincronizacionAutomatica === true,
      vistaPrevia: o => { const { fb, uid } = sesion.requerirSesion(); return vistaPrevia(fb, uid, ctx, o); },
      ejecutar: o => { const { fb, uid } = sesion.requerirSesion(); return sincronizar(fb, uid, ctx, o); },
    },
    /* La app avisa (desde persist()) de que sus datos cambiaron; solo hace algo si la prueba beta está activa en esta cuenta. */
    cambioLocal: () => sincronizador.cambioLocal(),
    sincronizacionBeta: sincronizador,
    /* Primer inicio de sesión en un dispositivo: recupera lo de la cuenta (ver sincronizador.js). */
    recuperarCuenta: () => sincronizador.recuperarCuenta(),
    abrirDecisiones: () => decisiones.abrir(),
    claves: STORAGE_KEYS,
  };
  sesion.iniciar().catch(() => {});
  return api;
}
