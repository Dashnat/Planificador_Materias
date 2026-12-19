/* UniTrack · estado visible de la sincronización (módulo puro + un pequeño almacén de estado con suscriptores).
 *
 * Estados: sincronizado, sincronizando, pendiente (hay cambios sin enviar), sin-conexion, error, decision (hay algo que la persona debe
 * resolver), observacion (FASE 0: se registran los cambios en este dispositivo pero NO se envía nada) y desactivado.
 * Prioridad cuando se dan varios a la vez: decision > error > sin-conexion > sincronizando > pendiente > sincronizado.
 */
export const ESTADOS_SYNC = Object.freeze({
  DESACTIVADO: 'desactivado',
  OBSERVACION: 'observacion',
  SINCRONIZADO: 'sincronizado',
  SINCRONIZANDO: 'sincronizando',
  PENDIENTE: 'pendiente',
  SIN_CONEXION: 'sin-conexion',
  ERROR: 'error',
  DECISION: 'decision',
});

const plural = (n, uno, varios) => n + ' ' + (n === 1 ? uno : varios);

/* entrada: {activo, soloObservacion, enLinea, sincronizando, pendientes, errores, decisiones, limitado} */
export function calcularEstado(e = {}) {
  const pendientes = Math.max(0, +e.pendientes || 0), errores = Math.max(0, +e.errores || 0), decisiones = Math.max(0, +e.decisiones || 0);
  const base = { pendientes, errores, decisiones };
  if (!e.activo) return { estado: ESTADOS_SYNC.DESACTIVADO, etiqueta: 'Desactivada', detalle: 'La sincronización de datos está apagada en este dispositivo.', ...base };
  if (decisiones > 0) return { estado: ESTADOS_SYNC.DECISION, etiqueta: 'Necesita tu decisión', detalle: plural(decisiones, 'cambio necesita', 'cambios necesitan') + ' que elijas qué versión conservar. No se pierde nada mientras tanto.', ...base };
  if (errores > 0 || e.limitado) return { estado: ESTADOS_SYNC.ERROR, etiqueta: 'Error', detalle: e.mensajeError ? e.mensajeError : e.limitado ? 'Este navegador no permite guardar la copia de control (¿modo privado?). Tus datos siguen intactos.' : plural(errores, 'cambio no se pudo', 'cambios no se pudieron') + ' enviar. Se reintentará solo; tus datos están a salvo en este dispositivo.', ...base };
  if (e.soloObservacion) {
    return { estado: ESTADOS_SYNC.OBSERVACION, etiqueta: 'Observación local', detalle: pendientes ? plural(pendientes, 'cambio registrado', 'cambios registrados') + ' en este dispositivo. Todavía no se envía nada a la nube.' : 'Sin cambios nuevos. Todavía no se envía nada a la nube.', ...base };
  }
  if (e.enLinea === false) return { estado: ESTADOS_SYNC.SIN_CONEXION, etiqueta: 'Sin conexión', detalle: pendientes ? plural(pendientes, 'cambio queda', 'cambios quedan') + ' guardados aquí y se enviarán al volver la conexión.' : 'Puedes seguir usando UniTrack; se sincronizará al volver la conexión.', ...base };
  if (e.sincronizando) return { estado: ESTADOS_SYNC.SINCRONIZANDO, etiqueta: 'Sincronizando…', detalle: 'Enviando y recibiendo cambios.', ...base };
  if (pendientes > 0) return { estado: ESTADOS_SYNC.PENDIENTE, etiqueta: 'Pendiente', detalle: plural(pendientes, 'cambio pendiente', 'cambios pendientes') + ' de enviar.', ...base };
  return { estado: ESTADOS_SYNC.SINCRONIZADO, etiqueta: 'Sincronizado', detalle: 'Todo está al día en tus dispositivos.', ...base };
}

/* Almacén mínimo: guarda la última entrada y avisa a quien se suscribe SOLO cuando el estado visible cambió. */
export function crearAlmacenEstado(inicial = {}) {
  let entrada = { activo: false, enLinea: true, ...inicial };
  let actual = calcularEstado(entrada);
  const oyentes = new Set();
  const firma = s => [s.estado, s.pendientes, s.errores, s.decisiones, s.detalle].join('|');
  return {
    actual: () => actual,
    entrada: () => ({ ...entrada }),
    poner(parcial) {
      entrada = { ...entrada, ...parcial };
      const nuevo = calcularEstado(entrada);
      const cambio = firma(nuevo) !== firma(actual);
      actual = nuevo;
      if (cambio) [...oyentes].forEach(f => { try { f(actual); } catch (e) { /* un oyente roto no frena a los demás */ } });
      return actual;
    },
    suscribir(f) { oyentes.add(f); return () => oyentes.delete(f); },
  };
}
