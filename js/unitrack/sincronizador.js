/* UniTrack · sincronizador (Fase 1): une el motor v2 (motor.js), la nube de Firestore (nube-firestore.js), la copia sombra (sombra.js) y la app.
 *
 * Es el reemplazo del «observador» de la Fase 0: con la prueba beta activada en una cuenta, los datos de la persona se sincronizan de verdad entre
 * sus dispositivos. Sigue siendo OPCIONAL y por cuenta: nada se sincroniza si la persona no activa el interruptor (FLAGS.sincronizacionAutomatica
 * —el interruptor GLOBAL— sigue apagado) y la app funciona igual sin cuenta, sin conexión o con la nube caída.
 *
 * Qué garantiza (la lógica fina vive en motor.js y fusion.js y está probada allí):
 *   · antes de activar y antes de tocar datos locales se crea una copia de seguridad (la misma de «Respaldos»);
 *   · lo que falta en la nube nunca se toma por «borrado»; un dispositivo vacío trae la información de la cuenta en lugar de pisarla;
 *   · si dos dispositivos cambiaron lo mismo de forma distinta (notas, asistencia, materias, avance…), NO se elige en silencio: queda una DECISIÓN
 *     para la persona y, mientras tanto, ese registro no se envía ni se cambia;
 *   · todo se aísla por uid (la sombra, el interruptor y la nube) y las lecturas/escrituras fallidas se reintentan con espera creciente;
 *   · sin conexión no se pierde nada: lo pendiente se calcula siempre por diferencia con la sombra (sobrevive a recargas y cierres bruscos).
 *
 * Puente con la app (todos opcionales salvo leerEstado/aplicarEstado/makeBackup):
 *   leerEstadoSync()    → S con el avance de la carrera activa al día (si falta, se usa leerEstado)
 *   aplicarSync(x)      → aplica EXACTAMENTE un estado ya fusionado (si falta, se usa aplicarEstado)
 *   dispositivoVacio()  → true si este dispositivo no tiene nada de la persona (solo valores por defecto)
 *   recuperarBasico(p)  → pone carrera/pensum desde el perfil de la nube en un dispositivo vacío (cuentas sin sincronización de datos)
 *   toast(msg)
 */
import { aRegistros, diagnostico } from './modelo.js';
import { calcularPendientes } from './cola.js';
import { crearBackendIndexedDB, crearBackendMemoria, crearSombra } from './sombra.js';
import { betaActiva, idDispositivo, ponerBeta } from './dispositivo.js';
import { crearAlmacenEstado } from './estado-sync.js';
import { adaptadorLocal, crearMotor } from './motor.js';
import { crearNubeFirestore } from './nube-firestore.js';
import { aCloudError } from './auth-errors.js';
import { describirDecisiones } from './conflictos-texto.js';

const MAX_PASADAS = 3;                       // pasadas seguidas por una sola petición (cambios hechos mientras se sincronizaba)
const ESPERA_MAX_REINTENTO_MS = 5 * 60 * 1000;

/* Lo que dice el perfil de la nube sobre la sincronización de ESTA cuenta: true / false / undefined (no se sabe). */
export function sincronizacionDelPerfil(perfil) {
  const s = perfil && perfil.preferences && typeof perfil.preferences === 'object' ? perfil.preferences.sincronizacion : null;
  return s && typeof s === 'object' && typeof s.activa === 'boolean' ? s.activa : undefined;
}

function mensajeDeFallo(errores) {
  const e = (errores || []).find(x => x && x.codigo === 'permission-denied') || (errores || [])[0];
  if (!e) return '';
  if (e.codigo === 'permission-denied') return 'La nube todavía no permite guardar ni leer tus datos (las reglas de seguridad de Firestore aún no están publicadas). Todo sigue guardado en este dispositivo y se reintentará.';
  if (e.codigo === 'unavailable' || e.codigo === 'sin-servicio') return 'No hay conexión con la nube en este momento. Tus datos siguen guardados en este dispositivo y se enviarán al volver.';
  return String(e.mensaje || 'No se pudo sincronizar.').slice(0, 220) + ' Tus datos siguen a salvo en este dispositivo; se reintentará.';
}

export function crearSincronizador({ sesion, puente, almacen = globalThis.localStorage, indexedDB = globalThis.indexedDB, ventana = globalThis.window, ahora = () => Date.now(),
  retardo = 1500, intervalo = 5 * 60 * 1000, crearNube = o => crearNubeFirestore(o), alOfrecer = null, esperaReintento = n => Math.min(5000 * Math.pow(2, Math.max(0, n - 1)), ESPERA_MAX_REINTENTO_MS) }) {
  const estado = crearAlmacenEstado({ activo: false, soloObservacion: false, enLinea: !ventana || !ventana.navigator || ventana.navigator.onLine !== false });
  let uid = null, sombra = null, motor = null, nube = null, backend = null, pararEscucha = null;
  let registrosSombra = new Map(), generacion = 0, corriendo = null, sucio = false, pendienteOpc = null, timer = null, reintento = null, intentos = 0;
  let decisiones = [], confirmacion = null, ultimoInforme = null, ultimoPend = null, recuperando = false, activando = false, arrancando = null, ofrecido = '', flagPrevio;

  const seguro = f => { try { return f(); } catch (e) { return undefined; } };
  const leer = () => (puente.leerEstadoSync ? puente.leerEstadoSync() : puente.leerEstado());
  const aplicar = x => (puente.aplicarSync ? puente.aplicarSync(x) : puente.aplicarEstado(x));
  const enLinea = () => !ventana || !ventana.navigator || ventana.navigator.onLine !== false;
  const localRegs = () => aRegistros(leer()).registros;

  async function refrescarPendientes() {
    if (!sombra) return null;
    try {
      const { registros } = await sombra.cargar();
      registrosSombra = registros;
      ultimoPend = calcularPendientes(localRegs(), registrosSombra);
      estado.poner({ pendientes: ultimoPend.total });
    } catch (e) { estado.poner({ errores: 1 }); }
    return ultimoPend;
  }

  /* ---------- una pasada del motor ---------- */
  async function una(opc, mia) {
    if (!enLinea()) { estado.poner({ enLinea: false, sincronizando: false }); return { ok: false, sinConexion: true, errores: [], decisiones }; }
    estado.poner({ enLinea: true, sincronizando: true, mensajeError: '' });
    let informe;
    try {
      const { meta } = await sombra.cargar();
      const primera = !meta.vinculada;
      informe = await motor.sincronizar({ ...opc, nubePrimero: primera && !!seguro(() => puente.dispositivoVacio && puente.dispositivoVacio()) });
    } catch (e) {
      const err = aCloudError(e);
      informe = { ok: false, errores: [{ ruta: '', mensaje: err.message, codigo: err.code }], decisiones: [], informativos: [] };
    }
    if (mia !== generacion) return informe;
    await refrescarPendientes();
    ultimoInforme = informe;
    const antes = decisiones.length + (confirmacion ? 1 : 0);
    decisiones = informe.decisiones || [];
    confirmacion = informe.requiereConfirmacion ? { motivo: informe.motivo, sugerencia: informe.plan && informe.plan.sugerencia } : null;
    const errores = informe.errores || [];
    const fallo = !informe.ok && !informe.requiereConfirmacion;
    const total = decisiones.length + (confirmacion ? 1 : 0);
    estado.poner({ sincronizando: false, decisiones: total, errores: fallo ? Math.max(1, errores.length) : errores.length, mensajeError: errores.length ? mensajeDeFallo(errores) : (fallo ? 'No se pudo sincronizar. Se reintentará.' : '') });
    if (total > 0 && antes === 0) seguro(() => puente.toast && puente.toast('Hay cambios distintos en tus dispositivos. Revísalos en Mi cuenta para elegir qué conservar.'));
    // reintento con espera creciente si algo falló (no si solo hay decisiones pendientes)
    clearTimeout(reintento); reintento = null;
    if (errores.length || fallo) {
      intentos++;
      const noTransitorio = errores.some(x => x && x.codigo === 'permission-denied');
      reintento = setTimeout(() => { if (mia === generacion) sincronizarAhora(); }, noTransitorio ? ESPERA_MAX_REINTENTO_MS : esperaReintento(intentos));
    } else intentos = 0;
    return informe;
  }

  function sincronizarAhora(opc = {}) {
    if (!uid || !motor) return Promise.resolve(null);
    if (corriendo) { sucio = true; if (opc && Object.keys(opc).length) pendienteOpc = { ...(pendienteOpc || {}), ...opc }; return corriendo; }
    const mia = generacion;
    corriendo = (async () => {
      let o = opc, informe = null, pasadas = 0;
      try {
        do {
          sucio = false; pasadas++;
          informe = await una(o, mia);
          o = pendienteOpc || {}; pendienteOpc = null;
          if (mia !== generacion) break;
        } while (sucio && pasadas < MAX_PASADAS && enLinea());
        if (sucio && mia === generacion) programar(retardo); // quedaron cambios para después
      } finally { corriendo = null; }
      return informe;
    })();
    return corriendo;
  }

  function programar(ms) {
    clearTimeout(timer);
    timer = setTimeout(async () => { timer = null; if (!uid) return; await refrescarPendientes(); sincronizarAhora(); }, ms);
  }

  /* ---------- escucha en vivo: cambios de OTROS dispositivos ---------- */
  async function iniciarEscucha(mia) {
    if (pararEscucha || !nube || typeof nube.observar !== 'function') return;
    try {
      const { meta } = await sombra.cargar();
      if (mia !== generacion || !meta.vinculada) return;
      pararEscucha = nube.observar(meta.marca, idDispositivo(almacen), () => { if (mia === generacion) programar(300); }, () => { /* la escucha terminó: el latido y «online» siguen sincronizando */ });
    } catch (e) { pararEscucha = null; }
  }

  /* ---------- arranque y parada ---------- */
  function detener() {
    generacion++;
    clearTimeout(timer); timer = null; clearTimeout(reintento); reintento = null;
    if (pararEscucha) { seguro(pararEscucha); pararEscucha = null; }
    uid = null; sombra = null; motor = null; nube = null; registrosSombra = new Map(); decisiones = []; confirmacion = null; ultimoInforme = null; ultimoPend = null; intentos = 0;
    estado.poner({ activo: false, sincronizando: false, pendientes: 0, errores: 0, decisiones: 0, limitado: false, mensajeError: '' });
  }

  async function arrancar(nuevoUid) {
    detener();
    const mia = ++generacion;
    uid = nuevoUid;
    estado.poner({ activo: true, soloObservacion: false, pendientes: 0, errores: 0, decisiones: 0, limitado: false, mensajeError: '', sincronizando: true });
    try {
      const { fb } = sesion.requerirSesion();
      backend = null;
      try { backend = indexedDB ? crearBackendIndexedDB(indexedDB) : null; } catch (e) { backend = null; }
      if (!backend) backend = crearBackendMemoria(); // sin IndexedDB (modo privado): la copia de control vive solo en esta sesión; cada sesión nueva vuelve a vincular con cuidado
      let s = crearSombra({ uid: nuevoUid, backend });
      let cargado;
      try { cargado = await s.cargar(); }
      catch (e) { backend = crearBackendMemoria(); s = crearSombra({ uid: nuevoUid, backend }); cargado = await s.cargar(); }
      // La instantánea de la Fase 0 (o cualquier sombra de una vinculación que no llegó a terminar) NO es un acuerdo con la nube: se descarta y se
      // vuelve a empezar por la primera vinculación, que fusiona con cuidado. Descartarla no toca ningún dato de la persona.
      if (!cargado.meta.vinculada && (cargado.meta.fase0 || cargado.registros.size)) { await s.vaciar(); }
      if (mia !== generacion) return null;
      sombra = s;
      nube = crearNube({ fb, uid: nuevoUid });
      motor = crearMotor({
        sombra, nube, dispositivo: idDispositivo(almacen), ahora,
        local: adaptadorLocal({ leerEstado: leer, aplicarEstado: aplicar }),
        respaldar: etiqueta => puente.makeBackup(etiqueta),
      });
      await refrescarPendientes();
    } catch (e) {
      const err = aCloudError(e);
      if (mia === generacion) estado.poner({ sincronizando: false, errores: 1, mensajeError: err.message });
      return { ok: false, errores: [{ ruta: '', mensaje: err.message, codigo: err.code }], decisiones: [] };
    }
    const informe = await sincronizarAhora();
    if (mia === generacion) iniciarEscucha(mia);
    return informe;
  }

  /* ---------- eventos del navegador ---------- */
  if (ventana && ventana.addEventListener) {
    ventana.addEventListener('online', () => { estado.poner({ enLinea: true }); if (uid) sincronizarAhora(); });
    ventana.addEventListener('offline', () => estado.poner({ enLinea: false }));
    if (ventana.document && ventana.document.addEventListener) ventana.document.addEventListener('visibilitychange', () => { if (!ventana.document.hidden && uid) programar(200); });
  }
  if (intervalo > 0 && ventana && typeof ventana.setInterval === 'function') ventana.setInterval(() => { if (uid && !(ventana.document && ventana.document.hidden)) sincronizarAhora(); }, intervalo);

  /* ---------- sesión ---------- */
  function alCambiarSesion(s) {
    const u = s && s.usuario && s.estado === 'listo' ? s.usuario.uid : null;
    if (!u) { if (uid && !(s && s.usuario)) detener(); if (!(s && s.usuario)) { flagPrevio = undefined; ofrecido = ''; } return; }
    const flag = sincronizacionDelPerfil(s.perfil);
    const previo = flagPrevio; flagPrevio = flag === undefined ? previo : flag;
    if (u !== uid) {
      if (recuperando || activando) return;          // recuperarCuenta() / activar() se ocupan de esta sesión
      if (betaActiva(u, almacen)) { arrancando = arrancar(u).catch(() => estado.poner({ errores: 1 })); }
      else {
        if (uid) detener();
        // la cuenta tiene la sincronización activada desde otro dispositivo, pero aquí aún no se unió: se ofrece (nunca se une sola)
        if (flag === true && alOfrecer && ofrecido !== u) { ofrecido = u; seguro(() => alOfrecer(u)); }
      }
    } else if (previo === true && flag === false && betaActiva(u, almacen)) { // otro dispositivo la apagó (lo vimos pasar de activa a apagada): aquí también se detiene
      ponerBeta(u, false, almacen); detener();
      seguro(() => puente.toast && puente.toast('La sincronización se apagó desde otro dispositivo. Tus datos siguen aquí.'));
    }
  }
  seguro(() => { sesion.suscribir(alCambiarSesion); alCambiarSesion(sesion.instantanea()); });

  async function guardarInterruptorEnNube(valor) {
    try { if (typeof sesion.guardarSincronizacion === 'function') await sesion.guardarSincronizacion(valor); return true; }
    catch (e) { return false; }
  }

  /* ---------- API ---------- */
  return {
    estado,
    activa: u => !!u && uid === u,
    habilitada: u => betaActiva(u, almacen),
    cambioLocal() {
      if (!uid || !motor) return;
      if (corriendo) { sucio = true; return; }
      programar(retardo);
    },
    sincronizarAhora,
    async activar(u) {
      if (typeof u !== 'string' || !u) throw new Error('Inicia sesión para activar la sincronización.');
      try { if (puente.makeBackup) await puente.makeBackup('Antes de activar la sincronización'); }
      catch (e) { throw new Error('No se pudo crear la copia de seguridad previa, así que no se activó la sincronización. Tus datos no se tocaron.'); }
      if (!ponerBeta(u, true, almacen)) throw new Error('No se pudo guardar la preferencia en este navegador.');
      activando = true;
      try { await guardarInterruptorEnNube(true); arrancando = arrancar(u); return await arrancando; }
      finally { activando = false; }
    },
    async desactivar(u) {
      ponerBeta(u, false, almacen);
      await guardarInterruptorEnNube(false);
      detener();           // los datos locales y lo ya guardado en la nube no se tocan; la sombra se conserva como base para cuando se vuelva a activar
    },
    /* Fin de la cuenta (eliminada): se borra la copia de control de este dispositivo y el interruptor. */
    async olvidar(u) {
      ponerBeta(u, false, almacen);
      if (uid === u) detener();
      try { const b = backend || (indexedDB ? seguro(() => crearBackendIndexedDB(indexedDB)) : null) || crearBackendMemoria(); await crearSombra({ uid: u, backend: b }).vaciar(); } catch (e) { /* la copia de control es desechable */ }
    },
    /* Decisiones pendientes, ya traducidas a texto, y cómo resolverlas. */
    decisiones: () => decisiones.slice(),
    decisionesTexto: () => describirDecisiones(decisiones, { nombreMateria: id => { const S = seguro(() => puente.leerEstado()); const m = S && (S.subjects || []).find(x => x.id === id); return m ? m.name : ''; } }),
    confirmacion: () => (confirmacion ? { ...confirmacion } : null),
    /* resoluciones: {[ruta]: {[claveConflicto]: 'local'|'remoto'}} */
    resolver: resoluciones => sincronizarAhora({ resoluciones }),
    confirmarBorradoMasivo: modo => sincronizarAhora(modo === 'borrar' ? { confirmado: true } : { restaurar: true }),
    /* Recuperar la información de la cuenta en este dispositivo (primer inicio de sesión). */
    async recuperarCuenta() {
      recuperando = true;
      try {
        const s = await sesion.esperarListo(10000);
        if (!s.usuario) return { estado: 'sin-sesion' };
        if (s.estado !== 'listo' || s.perfilPendiente) return { estado: 'error', mensaje: s.aviso || 'No se pudo leer tu perfil de la nube. Revisa tu conexión e inténtalo de nuevo.' };
        const u = s.usuario.uid, flag = sincronizacionDelPerfil(s.perfil);
        if (flag === true || (flag !== false && betaActiva(u, almacen))) {
          ponerBeta(u, true, almacen);
          const informe = await arrancar(u);
          if (!informe) return { estado: 'error', mensaje: 'No se pudo iniciar la sincronización.' };
          if (!informe.ok && !informe.requiereConfirmacion) return { estado: 'error', mensaje: mensajeDeFallo(informe.errores) || 'No se pudo recuperar tu información.' };
          if (decisiones.length || confirmacion) return { estado: 'decisiones', decisiones: decisiones.length };
          return { estado: seguro(() => puente.dispositivoVacio && puente.dispositivoVacio()) ? 'sin-configurar' : 'recuperado' };
        }
        const aplicada = !!seguro(() => puente.recuperarBasico && s.perfil && puente.recuperarBasico(s.perfil));
        return { estado: aplicada ? 'recuperado-basico' : 'sin-configurar' };
      } catch (e) {
        return { estado: 'error', mensaje: aCloudError(e).message };
      } finally { recuperando = false; }
    },
    diagnostico: () => seguro(() => diagnostico(leer())),
    pendientes: () => ultimoPend,
    informe: () => ultimoInforme,
    esperarArranque: () => arrancando || Promise.resolve(),
    async esperarReposo() { if (arrancando) await arrancando.catch(() => {}); while (corriendo) await corriendo; },
    evaluarAhora: refrescarPendientes,
  };
}
