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

/* deps: {cargarFirebase(), almacen, puente:{semillaPerfil()}, servicios?:{auth,datos}}
 * El nombre visible de la persona nunca queda vacío por una carrera entre eventos de Firebase (ver conNombre). */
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

  /* El nombre de la persona llega por varios caminos y no siempre a la vez: Firebase avisa de la sesión nueva ANTES de terminar de guardar el
   * nombre (updateProfile), así que ese primer aviso puede traer el nombre vacío. Para que nunca se muestre «—» se usa el primero que exista:
   * el del propio aviso, el que la persona acaba de escribir al registrarse o el último que se conoció de esa misma cuenta. */
  function conNombre(u) {
    if (u.displayName) return u;
    const previo = pista.leer();
    const nombre = nombrePendiente || (previo && previo.uid === u.uid ? previo.displayName : '') || (st.usuario && st.usuario.uid === u.uid ? st.usuario.displayName : '');
    return nombre ? { ...u, displayName: nombre } : u;
  }

  async function alCambiarUsuario(u) {
    const mia = ++secuencia;
    if (!u) {
      pista.borrar();
      poner({ estado: ESTADOS.LOCAL, usuario: null, perfil: null, perfilPendiente: false, aviso: '', error: null });
      return;
    }
    u = conNombre(u);
    pista.guardar(u);
    poner({ estado: ESTADOS.CARGANDO, usuario: u, perfil: null, perfilPendiente: false, aviso: '', error: null });
    const local = deps.puente && deps.puente.semillaPerfil ? deps.puente.semillaPerfil() : {};
    const semilla = { ...local, displayName: u.displayName || local.displayName || '' };
    const r = await D.asegurarPerfil(fb, u, semilla);
    if (mia !== secuencia) return; // llegó otro cambio de sesión mientras tanto
    nombrePendiente = '';
    // si el aviso de Firebase no traía el nombre pero el perfil de la nube sí, se usa ese
    const nombre = u.displayName || (r.perfil && r.perfil.displayName) || '';
    const usuario = nombre && nombre !== u.displayName ? { ...u, displayName: nombre } : u;
    if (usuario !== u) pista.guardar(usuario);
    if (r.pendiente) {
      poner({ estado: ESTADOS.LISTO, usuario, perfilPendiente: true, perfil: null, aviso: 'Tu cuenta está activa, pero tu perfil todavía no se pudo guardar en la nube: ' + (r.error ? r.error.message : ''), error: null });
    } else {
      poner({ estado: ESTADOS.LISTO, usuario, perfil: r.perfil, perfilPendiente: false, aviso: '', error: null });
    }
  }

  /* Espera (hasta `ms`) a que la sesión recién iniciada termine de cargar su perfil, para que la pantalla muestre el nombre de inmediato. */
  function esperarListo(ms = 4000) {
    return new Promise(res => {
      if (st.estado === ESTADOS.LISTO && st.usuario) return res(instantanea());
      let off = () => {};
      const t = setTimeout(() => { off(); res(instantanea()); }, ms);
      off = suscribirInterno(s => { if (s.estado === ESTADOS.LISTO && s.usuario) { clearTimeout(t); off(); res(s); } });
    });
  }
  function suscribirInterno(f) { oyentes.add(f); return () => oyentes.delete(f); }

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
    /* Crea la cuenta y espera a que la sesión quede lista con el nombre ya puesto (sin recargar la página). Devuelve el usuario y su perfil. */
    async registrar(d) {
      await conectar();
      nombrePendiente = String((d && d.nombre) || '').trim().replace(/\s+/g, ' ').slice(0, 60);
      try {
        const r = await A.registrar(fb, d);
        if (st.usuario && st.usuario.uid === r.uid && !st.usuario.displayName) { const usuario = { ...st.usuario, displayName: r.displayName }; pista.guardar(usuario); poner({ usuario }); }
        const s = await esperarListo();
        return { usuario: s.usuario || r, perfil: s.perfil, perfilPendiente: s.perfilPendiente };
      } catch (e) { nombrePendiente = ''; throw e; }
    },
    async entrar(d) {
      await conectar();
      await A.iniciarSesion(fb, d);
      const s = await esperarListo();
      return { usuario: s.usuario, perfil: s.perfil, perfilPendiente: s.perfilPendiente };
    },
    async recuperar(d) { await conectar(); return A.recuperarContrasena(fb, d); },
    async salir() { if (!fb) { pista.borrar(); poner({ estado: ESTADOS.LOCAL, usuario: null, perfil: null }); return; } await A.cerrarSesion(fb); },

    /* ----- administración de la cuenta (solo con sesión) ----- */
    /* Cambia el nombre en Firebase Authentication y en el perfil de la nube. Si el perfil de la nube no se puede actualizar (reglas aún sin
     * publicar, sin conexión) el nombre de la cuenta SÍ queda cambiado y se avisa de que el perfil quedó pendiente. */
    async cambiarNombre(nombre) {
      const { fb: f, uid } = requerirSesion();
      const r = await A.actualizarNombre(f, nombre);
      const usuario = { ...st.usuario, displayName: r.displayName };
      pista.guardar(usuario);
      poner({ usuario });
      try {
        await D.actualizarPerfil(f, uid, { displayName: r.displayName });
        if (st.perfil) poner({ perfil: { ...st.perfil, displayName: r.displayName } });
        return { nombre: r.displayName, nube: 'ok' };
      } catch (e) {
        return { nombre: r.displayName, nube: 'pendiente', aviso: aCloudError(e).message };
      }
    },
    /* Guarda carrera, pensum y universidad en el perfil de la nube (los campos extra van dentro de «preferences»: las reglas ya los admiten). */
    async guardarAcademico(a) {
      const { fb: f, uid } = requerirSesion();
      const previas = (st.perfil && st.perfil.preferences && typeof st.perfil.preferences === 'object') ? st.perfil.preferences : {};
      const preferences = { ...previas, universidad: 'UNPHU', carreraId: String((a && a.carreraId) || ''), pensumId: String((a && a.pensumId) || '') };
      const career = String((a && a.carrera) || '').slice(0, 120);
      await D.actualizarPerfil(f, uid, { career, preferences });
      if (st.perfil) poner({ perfil: { ...st.perfil, career, preferences } });
      return { ok: true };
    },
    async cambiarClave(d) { const { fb: f } = requerirSesion(); return A.cambiarClave(f, d); },
    async recuperarPropia() { const { fb: f } = requerirSesion(); return A.recuperarContrasena(f, { correo: st.usuario.email }); },
    /* Elimina la cuenta de verdad o NO la elimina y lo dice: 1) reautentica, 2) borra y verifica la información de la nube, 3) elimina el acceso.
     * Si falla el paso 2, la cuenta queda intacta. Si falla el paso 3 después de borrar la nube, se informa exactamente eso. Los datos locales
     * (materias, notas, horario…) NUNCA se tocan. */
    async eliminarCuenta({ clave } = {}) {
      const { fb: f, uid } = requerirSesion();
      await A.reautenticar(f, clave);
      let borrado;
      try { borrado = await D.eliminarDatosDeUsuario(f, uid); }
      catch (e) {
        const err = aCloudError(e);
        const parcial = err.borrados ? ' Se alcanzaron a borrar ' + err.borrados + ' registros de la nube, pero no todos.' : '';
        throw new CloudError('eliminacion-incompleta', 'No se pudo borrar toda tu información de la nube, así que tu cuenta NO se eliminó. ' + err.message + parcial + ' Puedes intentarlo de nuevo más tarde.', err);
      }
      try { await A.eliminarUsuario(f); }
      catch (e) {
        throw new CloudError('cuenta-no-eliminada', 'Tu información de la nube sí se borró, pero no se pudo eliminar tu cuenta de acceso: ' + aCloudError(e).message + ' Tu cuenta sigue existiendo; vuelve a intentarlo.', e);
      }
      try { deps.almacen.removeItem(STORAGE_KEYS.sync); } catch (e) { /* no crítico */ }
      pista.borrar();
      poner({ estado: ESTADOS.LOCAL, usuario: null, perfil: null, perfilPendiente: false, aviso: '', error: null });
      return { eliminada: true, documentos: borrado.documentos };
    },
    esperarListo,
    firebase: () => fb,
    destruir() { if (desuscribir) desuscribir(); desuscribir = null; oyentes.clear(); },
  };
}
