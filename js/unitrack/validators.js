/* UniTrack · validación de formularios de cuenta (módulo puro).
 * Cada función devuelve {ok, errores:{campo:mensaje}, valores} con los valores ya limpios. Nunca guarda ni devuelve la contraseña
 * en un mensaje. La validación del servidor (Firebase y las reglas de Firestore) sigue siendo la que manda. */
import { LIMITES } from './config.js';

const RE_CORREO = /^[^\s@<>()[\]\\,;:"]+@[^\s@<>()[\]\\,;:"]+\.[^\s@<>()[\]\\,;:"]{2,}$/;

export function limpiarCorreo(v) {
  return String(v == null ? '' : v).trim().toLowerCase();
}

export function errorDeCorreo(v) {
  const c = limpiarCorreo(v);
  if (!c) return 'Escribe tu correo.';
  if (c.length > LIMITES.correoMax) return 'El correo es demasiado largo.';
  if (!RE_CORREO.test(c) || c.includes('..') || c.startsWith('.') || /\.@|@\./.test(c)) return 'Ese correo no parece válido.';
  return '';
}

export function errorDeClave(v) {
  const c = String(v == null ? '' : v);
  if (!c) return 'Escribe una contraseña.';
  if (c.length < LIMITES.claveMin) return 'La contraseña debe tener al menos ' + LIMITES.claveMin + ' caracteres.';
  if (c.length > LIMITES.claveMax) return 'La contraseña es demasiado larga.';
  if (!/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/.test(c) || !/\d/.test(c)) return 'Usa letras y números en la contraseña.';
  if (/^\s|\s$/.test(c)) return 'La contraseña no puede empezar ni terminar con espacios.';
  return '';
}

export function limpiarNombre(v) {
  return String(v == null ? '' : v).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim();
}

export function errorDeNombre(v) {
  const n = limpiarNombre(v);
  if (n.length < LIMITES.nombreMin) return 'Escribe tu nombre (al menos ' + LIMITES.nombreMin + ' letras).';
  if (n.length > LIMITES.nombreMax) return 'El nombre es demasiado largo (máximo ' + LIMITES.nombreMax + ').';
  return '';
}

function resultado(errores, valores) {
  return { ok: Object.keys(errores).length === 0, errores, valores };
}

export function validarRegistro({ nombre, correo, clave, confirmar, acepta } = {}) {
  const e = {};
  const en = errorDeNombre(nombre); if (en) e.nombre = en;
  const ec = errorDeCorreo(correo); if (ec) e.correo = ec;
  const ek = errorDeClave(clave); if (ek) e.clave = ek;
  if (!ek && String(clave) !== String(confirmar == null ? '' : confirmar)) e.confirmar = 'Las contraseñas no coinciden.';
  if (acepta !== true) e.acepta = 'Confirma que entiendes cómo funciona la cuenta.';
  return resultado(e, { nombre: limpiarNombre(nombre), correo: limpiarCorreo(correo), clave: String(clave == null ? '' : clave) });
}

export function validarInicio({ correo, clave } = {}) {
  const e = {};
  const ec = errorDeCorreo(correo); if (ec) e.correo = ec;
  if (!String(clave == null ? '' : clave)) e.clave = 'Escribe tu contraseña.';
  return resultado(e, { correo: limpiarCorreo(correo), clave: String(clave == null ? '' : clave) });
}

export function validarRecuperacion({ correo } = {}) {
  const e = {};
  const ec = errorDeCorreo(correo); if (ec) e.correo = ec;
  return resultado(e, { correo: limpiarCorreo(correo) });
}

export function validarNombre({ nombre } = {}) {
  const e = {};
  const en = errorDeNombre(nombre); if (en) e.nombre = en;
  return resultado(e, { nombre: limpiarNombre(nombre) });
}

/* Cambio de contraseña estando con sesión: se pide la actual (Firebase la vuelve a comprobar) y la nueva dos veces. */
export function validarCambioClave({ actual, nueva, confirmar } = {}) {
  const e = {};
  if (!String(actual == null ? '' : actual)) e.actual = 'Escribe tu contraseña actual.';
  const ek = errorDeClave(nueva);
  if (ek) e.nueva = ek;
  else if (String(nueva) === String(actual == null ? '' : actual)) e.nueva = 'La contraseña nueva debe ser distinta de la actual.';
  if (!ek && String(nueva) !== String(confirmar == null ? '' : confirmar)) e.confirmar = 'Las contraseñas no coinciden.';
  return resultado(e, { actual: String(actual == null ? '' : actual), nueva: String(nueva == null ? '' : nueva) });
}

/* Eliminar la cuenta: contraseña actual y confirmación explícita. */
export function validarEliminacion({ clave, confirma } = {}) {
  const e = {};
  if (!String(clave == null ? '' : clave)) e.clave = 'Escribe tu contraseña para confirmar.';
  if (confirma !== true) e.confirma = 'Marca la casilla para confirmar que entiendes que no se puede deshacer.';
  return resultado(e, { clave: String(clave == null ? '' : clave) });
}

/* Fortaleza orientativa (0–4) para la barra del formulario; no sustituye la validación. */
export function fortalezaDeClave(v) {
  const c = String(v == null ? '' : v);
  let p = 0;
  if (c.length >= LIMITES.claveMin) p++;
  if (c.length >= 12) p++;
  if (/[a-záéíóúüñ]/.test(c) && /[A-ZÁÉÍÓÚÜÑ]/.test(c)) p++;
  if (/\d/.test(c) && /[^A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ]/.test(c)) p++;
  return p;
}
