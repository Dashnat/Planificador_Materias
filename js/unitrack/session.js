/* UniTrack · gestión de sesión (estados de la cuenta).
 *
 * La app SIEMPRE funciona sin cuenta (todo vive en este dispositivo). Los estados son:
 *   local         no hay sesión (o se cerró): la app usa solo el almacenamiento local, como siempre.
 *   cargando      hay sesión y se está cargando el perfil de la nube.
 *   listo         hay sesión y el perfil está disponible (o la cuenta funciona aunque el perfil quedó pendiente).
 *   sin-servicio  había una sesión guardada pero no se pudo cargar el servicio (sin conexión/bloqueado): se sigue en modo local.
 *
 * Protección de secciones privadas: lo que necesita sesión (la nube) pasa por requerirSesion(), que lanza un error si no la hay. La barrera
 * real de los datos son las reglas de Firestore; esta es solo la primera línea.
 * La sesión la guarda y renueva Firebase Authentication; aquí solo se guarda una PISTA (uid, correo, nombre) para saber si conviene cargar
 * Firebase al abrir la app. Nunca se guardan contraseñas ni tokens.
 */
import { STORAGE_KEYS } from './config.js';
import { CloudError, aCloudError } from './auth-errors.js';
import * as auth from './auth-service.js';
import * as datos from './firestore-service.js';

export const ESTADOS = Object.freeze({ LOCAL: 'local', CARGANDO: 'cargando', LISTO: 'listo', SIN_SERVICIO: 'sin-servicio' });

export function pistaEnAlmacen(almacen) {
  return {
    leer() {
      try {
        const p = JSON.parse(almacen.getItem(STORAGE_KEYS.cuenta) || 'null');
        return p && typeof p.uid === 'string' && p.uid ? { uid: p.uid.slice(0, 128), email: String(p.email || '').slice(0, 120), displayName: String(p.displayName || '').slice(0, 60), at: +p.at || 0 } : null;
      } catch (e) { return null; }
    },
    guardar(u) {
      try { almacen.setItem(STORAGE_KEYS.cuenta, JSON.stringify({ uid: u.uid, email: u.email, displayName: u.displayName, at: Date.now() })); } catch (e) { /* no crítico */ }
    },
    borrar() { try { almacen.removeItem(STORAGE_KEYS.cuenta); } catch (e) { /* no crítico */ } },
  };
}

/* deps: {cargarFirebase(), almacen, puente:{semillaPerfil()}, servicios?:{auth,datos}} */
export function crearSesion(deps) {
  const A = (deps.servicios && deps.servicios.auth) || auth;
  const D = (deps.servicios && deps.servicios.datos) || datos;
  const pista = pistaEnAlmacen(deps.almacen);
  const oyentes = new Set();
  let fb = null, desuscribir = null, conectando = null, secuencia = 0, nombrePendiente = '';
  let st = { estado: ESTADOS.LOCAL, usuario: null, perfil: null, perfilPendiente: false, aviso: '', error: null, servicioListo: false };

  const poner = cambios => {
    st = { ...st, ...cambios };
    const copia = instantanea();
    oyentes.forEach(f => { try { f(copia); } catch (e) { /* un oyente no rompe a los demás */ } });
  };
  const instantanea = () => ({ ...st, usuario: st.usuario ? { ...st.usuario } : null });

  async function alCambiarUsuario(u) {
    const mia = ++secuencia;
    if (!u) {
      pista.borrar();
      poner({ estado: ESTADOS.LOCAL, usuario: null, perfil: null, perfilPendiente: false, aviso: '', error: null });
      return;
    }
    pista.guardar(u);
    poner({ estado: ESTADOS.CARGANDO, usuario: u, perfil: null, perfilPendiente: false, aviso: '', error: null });
    const semilla = { displayName: nombrePendiente || u.displayName, ...(deps.puente && deps.puente.semillaPerfil ? deps.puente.semillaPerfil() : {}) };
    const r = await D.asegurarPerfil(fb, u, semilla);
    if (mia !== secuencia) return; // llegó otro cambio de sesión mientras tanto
    nombrePendiente = '';
    if (r.pendiente) {
      poner({ estado: ESTADOS.LISTO, perfilPendiente: true, perfil: null, aviso: 'Tu cuenta está activa, pero tu perfil todavía no se pudo guardar en la nube: ' + (r.error ? r.error.message : ''), error: null });
    } else {
      poner({ estado: ESTADOS.LISTO, perfil: r.perfil, perfilPendiente: false, aviso: '', error: null });
    }
  }

  /* Carga Firebase (una sola vez) y empieza a vigilar la sesión. Si falla, la app sigue en modo local. */
  function conectar() {
    if (conectando) return conectando;
    conectando = (async () => {
      try {
        fb = await deps.cargarFirebase();
      } catch (e) {
        conectando = null;
        const err = aCloudError(e);
        poner({ servicioListo: false, error: err, estado: pista.leer() ? ESTADOS.SIN_SERVICIO : ESTADOS.LOCAL, aviso: pista.leer() ? 'No se pudo conectar tu cuenta. Sigues en modo local: tus datos están a salvo en este dispositivo.' : '' });
        throw err;
      }
      poner({ servicioListo: true, error: null });
      await new Promise(res => {
        let primera = true;
        desuscribir = A.observarSesion(fb, u => { alCambiarUsuario(u).catch(() => {}); if (primera) { primera = false; res(); } }, err => poner({ error: err }));
      });
      return instantanea();
    })();
    return conectando;
  }

  /* Al abrir la app: solo se carga Firebase si ya había una sesión (quien nunca usó cuenta no hace ninguna petición). */
  async function iniciar() {
    if (!pista.leer()) return instantanea();
    try { await conectar(); } catch (e) { /* queda en sin-servicio */ }
    return instantanea();
  }

  const requerirSesion = () => {
    if (st.estado === ESTADOS.LOCAL || !st.usuario || !fb) throw new CloudError('unauthenticated', 'Inicia sesión para usar la nube.');
    return { fb, uid: st.usuario.uid };
  };

  return {
    iniciar, conectar, requerirSesion,
    instantanea, estado: () => st.estado,
    suscribir(f) { oyentes.add(f); return () => oyentes.delete(f); },
    async registrar(d) { await conectar(); nombrePendiente = String((d && d.nombre) || '').trim().slice(0, 60); try { return await A.registrar(fb, d); } catch (e) { nombrePendiente = ''; throw e; } },
    async entrar(d) { await conectar(); return A.iniciarSesion(fb, d); },
    async recuperar(d) { await conectar(); return A.recuperarContrasena(fb, d); },
    async salir() { if (!fb) { pista.borrar(); poner({ estado: ESTADOS.LOCAL, usuario: null, perfil: null }); return; } await A.cerrarSesion(fb); },
    firebase: () => fb,
    destruir() { if (desuscribir) desuscribir(); desuscribir = null; oyentes.clear(); },
  };
}
