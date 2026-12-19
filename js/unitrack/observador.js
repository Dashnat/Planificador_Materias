/* UniTrack · observador de la sincronización (FASE 0: solo observa, NO envía nada).
 *
 * Cuando una persona activa la prueba beta en su cuenta (apagada por defecto, por cuenta y por dispositivo), este módulo:
 *   1. crea la «sombra» de control en IndexedDB con una instantánea de lo que hay HOY en el dispositivo;
 *   2. tras cada cambio de los datos (la app llama a cambioLocal() desde persist(), con una espera de ~0,6 s) calcula la cola derivada:
 *      qué registros cambiaron desde esa instantánea;
 *   3. publica el estado visible (observación local, N cambios registrados, sin conexión, error).
 * No importa Firebase ni toca la red, no modifica los datos de la persona y no migra nada. Si IndexedDB no está disponible usa memoria y
 * lo indica (estado «error» con explicación); si algo falla, la app sigue igual que sin la prueba.
 * Las fases siguientes reutilizan la misma sombra para el motor real (motor.js), descartando la instantánea de la Fase 0.
 */
import { aRegistros, diagnostico } from './modelo.js';
import { calcularPendientes } from './cola.js';
import { crearBackendIndexedDB, crearBackendMemoria, crearSombra, metaVaciaSombra } from './sombra.js';
import { betaActiva, idDispositivo, ponerBeta } from './dispositivo.js';
import { crearAlmacenEstado } from './estado-sync.js';
import { huella } from './data-model.js';

export function crearObservador({ sesion, puente, almacen = globalThis.localStorage, indexedDB = globalThis.indexedDB, ventana = globalThis.window, ahora = () => Date.now(), retardo = 600 }) {
  const estado = crearAlmacenEstado({ activo: false, soloObservacion: true, enLinea: !ventana || ventana.navigator.onLine !== false });
  let uid = null, sombra = null, registros = new Map(), timer = null, generacion = 0, ultimo = null, arrancando = null;

  const seguro = f => { try { return f(); } catch (e) { return undefined; } };
  const localActual = () => aRegistros(puente.leerEstado()).registros;

  function evaluar() {
    if (!uid || !sombra) return null;
    const p = seguro(() => calcularPendientes(localActual(), registros));
    if (!p) { estado.poner({ errores: 1 }); return null; }
    ultimo = p;
    estado.poner({ pendientes: p.total, errores: 0 });
    return p;
  }

  async function arrancar(nuevoUid) {
    detener();
    const mia = ++generacion;
    uid = nuevoUid;
    estado.poner({ activo: true, soloObservacion: true, pendientes: 0, errores: 0, decisiones: 0, limitado: false });
    let backend = null;
    try { backend = indexedDB ? crearBackendIndexedDB(indexedDB) : null; } catch (e) { backend = null; }
    if (!backend) { backend = crearBackendMemoria(); estado.poner({ limitado: true }); }
    let s = crearSombra({ uid: nuevoUid, backend });
    let cargado;
    try { cargado = await s.cargar(); }
    catch (e) { backend = crearBackendMemoria(); s = crearSombra({ uid: nuevoUid, backend }); cargado = await s.cargar(); estado.poner({ limitado: true }); }
    if (mia !== generacion) return;
    sombra = s;
    registros = cargado.registros;
    if (!cargado.meta.creada) { // primera vez: instantánea de lo que hay hoy (no es una sincronización: no hay nube de por medio)
      const cambios = new Map();
      localActual().forEach((datos, ruta) => cambios.set(ruta, { datos, rev: 0 }));
      try { await s.guardar(cambios, { ...metaVaciaSombra(), fase0: true, creada: ahora(), dispositivo: idDispositivo(almacen) }); }
      catch (e) { estado.poner({ limitado: true }); }
      if (mia !== generacion) return;
      registros = new Map([...cambios].map(([r, v]) => [r, { datos: v.datos, rev: 0, borrado: false, huella: huella(v.datos) }]));
    }
    evaluar();
  }

  function detener() {
    generacion++;
    clearTimeout(timer); timer = null;
    uid = null; sombra = null; registros = new Map(); ultimo = null;
    estado.poner({ activo: false, pendientes: 0, errores: 0, decisiones: 0, limitado: false });
  }

  if (ventana && ventana.addEventListener) {
    ventana.addEventListener('online', () => estado.poner({ enLinea: true }));
    ventana.addEventListener('offline', () => estado.poner({ enLinea: false }));
  }

  /* La sesión cambió: si esta cuenta tiene la prueba activada se arranca; si no hay sesión se detiene (la sombra se conserva). */
  function alCambiarSesion(s) {
    const u = s && s.usuario && s.estado === 'listo' ? s.usuario.uid : null;
    if (!u) { if (uid && !(s && s.usuario)) detener(); return; }
    if (u !== uid && betaActiva(u, almacen)) { arrancando = arrancar(u).catch(() => estado.poner({ errores: 1 })); }
    else if (u !== uid) { if (uid) detener(); }
  }
  seguro(() => { sesion.suscribir(alCambiarSesion); alCambiarSesion(sesion.instantanea()); });

  return {
    estado,
    activa: u => !!u && uid === u,
    habilitada: u => betaActiva(u, almacen),
    cambioLocal() { if (!uid) return; clearTimeout(timer); timer = setTimeout(evaluar, retardo); },
    evaluarAhora: evaluar,
    async activar(u) {
      if (!ponerBeta(u, true, almacen)) throw new Error('No se pudo guardar la preferencia en este navegador.');
      await arrancar(u);
    },
    async desactivar(u) {
      const s = sombra;
      ponerBeta(u, false, almacen);
      detener();
      try { if (s) await s.vaciar(); } catch (e) { /* la copia de control es desechable */ }
    },
    diagnostico: () => seguro(() => diagnostico(puente.leerEstado())),
    pendientes: () => ultimo,
    esperarArranque: () => arrancando || Promise.resolve(),
  };
}
