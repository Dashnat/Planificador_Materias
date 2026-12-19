/* UniTrack · cola de cambios pendientes (módulo puro).
 *
 * La cola NO es una lista aparte que haya que mantener sincronizada con los 38 puntos donde la app modifica datos: se DERIVA comparando el
 * estado local (registros) con la sombra (lo último acordado con la nube). Así sobrevive a recargas, a cierres bruscos y a errores, y no
 * puede quedar «desfasada»: lo pendiente es exactamente lo que difiere.
 *
 *   crear  = existe aquí y la sombra no lo conoce (o solo tiene su lápida)
 *   editar = existe en los dos y su contenido difiere
 *   borrar = la sombra lo tiene vivo y aquí ya no existe
 */
import { huella } from './data-model.js';

export function calcularPendientes(local, sombra) {
  const ops = [];
  const vivos = [...sombra.entries()].filter(([, e]) => e && !e.borrado);
  local.forEach((datos, ruta) => {
    const e = sombra.get(ruta);
    if (!e || e.borrado) ops.push({ ruta, tipo: 'crear', huella: huella(datos) });
    else { const h = huella(datos); if (h !== e.huella) ops.push({ ruta, tipo: 'editar', huella: h }); }
  });
  vivos.forEach(([ruta]) => { if (!local.has(ruta)) ops.push({ ruta, tipo: 'borrar', huella: '' }); });
  ops.sort((a, b) => (a.ruta < b.ruta ? -1 : a.ruta > b.ruta ? 1 : 0));
  return {
    ops,
    total: ops.length,
    borrados: ops.filter(o => o.tipo === 'borrar').length,
    /* Aquí no queda NADA pero la sombra recuerda datos: no se interpreta como «el usuario borró todo», sino como un dispositivo vacío o dañado. */
    localVacio: local.size === 0 && vivos.length > 0,
    sombraVivos: vivos.length,
  };
}

/* Anota CUÁNDO se detectó por primera vez cada cambio pendiente (sirve para desempatar conflictos automáticos) y olvida lo que ya no está pendiente. */
export function actualizarTocados(tocados, ops, ahora) {
  const nuevo = {};
  ops.forEach(o => { nuevo[o.ruta] = tocados && tocados[o.ruta] ? tocados[o.ruta] : ahora; });
  return nuevo;
}

/* Espera antes de reintentar un registro que falló: 2 s, 4 s, 8 s… hasta 5 minutos. */
export function esperaDeReintento(intentos) {
  const n = Math.max(1, Math.min(+intentos || 1, 12));
  return Math.min(2000 * Math.pow(2, n - 1), 5 * 60 * 1000);
}

export function registrarError(errores, ruta, mensaje, ahora) {
  const prev = (errores && errores[ruta]) || { intentos: 0 };
  return { ...(errores || {}), [ruta]: { mensaje: String(mensaje || 'error').slice(0, 200), intentos: prev.intentos + 1, ultimo: ahora, hasta: ahora + esperaDeReintento(prev.intentos + 1) } };
}

export function limpiarErrores(errores, rutas) {
  const o = { ...(errores || {}) };
  rutas.forEach(r => { delete o[r]; });
  return o;
}

/* ¿Toca reintentar este registro ya? */
export const puedeReintentar = (errores, ruta, ahora) => { const e = errores && errores[ruta]; return !e || ahora >= (e.hasta || 0); };
