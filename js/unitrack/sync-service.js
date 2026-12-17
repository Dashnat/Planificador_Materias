/* UniTrack · orquestación de la sincronización (une el motor puro, Firestore y el estado de la app).
 *
 * ESTADO: preparada y probada con una nube simulada, pero NO se ejecuta sola ni se ofrece todavía en la pantalla (FLAGS.sincronizacionAutomatica
 * es false y las reglas de Firestore aún no están publicadas). No se migra ningún dato de nadie hasta que se decida.
 *
 * Orden de seguridad de cada sincronización:
 *   1. Se LEE toda la nube. Si algo falla (sin conexión, sin permiso…) se termina aquí: no se tocó nada, ni local ni remoto.
 *   2. Se calcula el plan (sync-core). Si pide una operación destructiva y no está confirmada, se devuelve sin aplicar.
 *   3. Antes de cambiar el estado local se crea una copia de seguridad (la misma que usa la app).
 *   4. Se aplica lo que baja a este dispositivo y, después, se sube lo de este dispositivo en lotes.
 *   5. Solo lo realmente confirmado entra en el registro de acuerdos; si un lote falla, lo demás se reintenta en la próxima.
 * Si la app cambia mientras se sincroniza (la persona sigue editando), se cancela antes de aplicar nada.
 *
 * `ctx` (lo da la app): leerEstado(), aplicarEstado(estadoCrudo), respaldar(etiqueta), leerMeta(), guardarMeta(m), ahora().
 */
import { STORAGE_KEYS } from './config.js';
import { CloudError, aCloudError } from './auth-errors.js';
import { aEstado, aRegistros, partirRuta } from './data-model.js';
import { escribirRegistros, leerTodo } from './firestore-service.js';
import { nuevaBase, planificar } from './sync-core.js';

export function metaVacia() { return { v: 1, uid: '', lastSyncAt: 0, base: {} }; }

/* Registro de acuerdos guardado en localStorage (clave nueva; solo huellas, ningún dato del estudiante). */
export function metaEnAlmacen(almacen) {
  return {
    leer() {
      try { const m = JSON.parse(almacen.getItem(STORAGE_KEYS.sync) || 'null'); return m && m.v === 1 && typeof m.uid === 'string' && m.base && typeof m.base === 'object' ? m : null; } catch (e) { return null; }
    },
    guardar(m) { try { almacen.setItem(STORAGE_KEYS.sync, JSON.stringify(m)); return true; } catch (e) { return false; } },
    borrar() { try { almacen.removeItem(STORAGE_KEYS.sync); } catch (e) { /* nada */ } },
  };
}

function mapaRemoto(lista) {
  const m = new Map();
  lista.forEach(x => m.set(x.coleccion + '/' + x.id, { datos: x.data, borrado: !!x.deleted, actualizadoEn: x.updatedAt || 0 }));
  return m;
}

/* Calcula el plan sin aplicar nada (sirve para mostrar «qué pasaría»). */
export async function vistaPrevia(fb, uid, ctx, opciones = {}) {
  const S = ctx.leerEstado();
  const remoto = mapaRemoto(await leerTodo(fb, uid));
  const { registros: local, omitidos } = aRegistros(S);
  const meta = ctx.leerMeta();
  const base = meta && meta.uid === uid ? new Map(Object.entries(meta.base)) : null; // otra cuenta (o ninguna): primera vez
  const plan = planificar(local, remoto, base, { estrategia: opciones.estrategia, localActualizadoEn: +S.updatedAt || 0 });
  return { plan, local, remoto, base, omitidos, actualizadoEn: +S.updatedAt || 0 };
}

export async function sincronizar(fb, uid, ctx, opciones = {}) {
  let vp;
  try { vp = await vistaPrevia(fb, uid, ctx, opciones); } catch (e) { return { ok: false, aplicado: false, error: aCloudError(e) }; }
  const { plan, local, remoto, base, omitidos } = vp;

  if (plan.primeraVez && !opciones.estrategia) return { ok: false, aplicado: false, requiereEleccion: true, plan, omitidos };
  if (plan.necesitaConfirmacion && !opciones.confirmado) return { ok: false, aplicado: false, requiereConfirmacion: true, plan, omitidos };
  if (opciones.soloVer) return { ok: true, aplicado: false, plan, omitidos };

  const subidas = [
    ...plan.subir.map(r => ({ r, ...partirRuta(r) })).map(x => ({ coleccion: x.coleccion, id: x.id, data: local.get(x.r), borrado: false })),
    ...plan.borrarRemoto.map(r => ({ r, ...partirRuta(r) })).map(x => ({ coleccion: x.coleccion, id: x.id, data: {}, borrado: true })),
  ];

  // 3-4a. lo que baja a este dispositivo
  if (plan.bajar.length || plan.borrarLocal.length) {
    const S = ctx.leerEstado();
    if ((+S.updatedAt || 0) !== vp.actualizadoEn) return { ok: false, aplicado: false, cambioDuranteSync: true, error: new CloudError('aborted', 'Tus datos cambiaron mientras se sincronizaba. No se aplicó nada; inténtalo de nuevo.') };
    ctx.respaldar('Antes de sincronizar con la nube');
    const finales = new Map(local);
    plan.bajar.forEach(r => finales.set(r, remoto.get(r).datos));
    plan.borrarLocal.forEach(r => finales.delete(r));
    ctx.aplicarEstado(aEstado(finales, S));
  }

  const trasAplicar = (plan.bajar.length || plan.borrarLocal.length) ? aRegistros(ctx.leerEstado()).registros : null;

  // 4b. lo que sube
  let hechos = [], rechazados = [];
  let errorSubida = null;
  if (subidas.length) {
    try { const r = await escribirRegistros(fb, uid, subidas); hechos = r.hechos; rechazados = r.rechazados; }
    catch (e) { errorSubida = aCloudError(e); hechos = e.hechos || []; rechazados = e.rechazados || []; }
  }

  // 5. acuerdos: solo lo confirmado
  const nueva = nuevaBase(plan, local, remoto, base, hechos, trasAplicar);
  ctx.guardarMeta({ v: 1, uid, lastSyncAt: errorSubida ? (ctx.leerMeta() && ctx.leerMeta().lastSyncAt) || 0 : ctx.ahora(), base: Object.fromEntries(nueva) });

  const informe = {
    subidos: hechos.filter(r => plan.subir.includes(r)).length,
    bajados: plan.bajar.length,
    borradosLocal: plan.borrarLocal.length,
    borradosRemoto: hechos.filter(r => plan.borrarRemoto.includes(r)).length,
    conflictos: plan.conflictos,
    duplicadosPosibles: plan.duplicadosPosibles,
    omitidos,
    rechazados, // registros que no se pudieron guardar en la nube (datos no válidos o demasiado grandes): se reintentan y se vuelven a informar
  };
  if (errorSubida) return { ok: false, aplicado: true, parcial: true, error: errorSubida, informe, plan };
  return { ok: true, aplicado: !plan.nada, informe, plan };
}
