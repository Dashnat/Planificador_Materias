/* UniTrack · errores de Firebase explicados en español (módulo puro: no importa Firebase).
 *
 * Seguridad: al iniciar sesión, «correo inexistente» y «clave incorrecta» se muestran con el mismo mensaje para no revelar qué correos
 * tienen cuenta. Al recuperar la clave siempre se responde lo mismo, exista o no la cuenta.
 */

export class CloudError extends Error {
  constructor(code, mensaje, causa) {
    super(mensaje);
    this.name = 'CloudError';
    this.code = code;
    if (causa !== undefined) this.causa = causa;
  }
}

const AUTH = {
  'auth/invalid-email': 'Ese correo no tiene un formato válido.',
  'auth/missing-email': 'Escribe tu correo.',
  'auth/missing-password': 'Escribe tu contraseña.',
  'auth/user-disabled': 'Esta cuenta está deshabilitada. Si crees que es un error, escribe a quien administra UniTrack.',
  'auth/user-not-found': 'Correo o contraseña incorrectos.',
  'auth/wrong-password': 'Correo o contraseña incorrectos.',
  'auth/invalid-credential': 'Correo o contraseña incorrectos.',
  'auth/invalid-login-credentials': 'Correo o contraseña incorrectos.',
  'auth/email-already-in-use': 'Ya existe una cuenta con ese correo. Inicia sesión o recupera tu contraseña.',
  'auth/weak-password': 'La contraseña es demasiado débil. Usa al menos 8 caracteres, con letras y números.',
  'auth/too-many-requests': 'Demasiados intentos. Espera unos minutos antes de volver a intentarlo.',
  'auth/network-request-failed': 'No hay conexión con el servidor. Revisa tu internet e inténtalo de nuevo. Tus datos en este dispositivo no se tocan.',
  'auth/operation-not-allowed': 'El acceso con correo y contraseña no está habilitado todavía en este proyecto.',
  'auth/requires-recent-login': 'Por seguridad necesitamos confirmar que eres tú. Cierra sesión, vuelve a iniciar sesión con tu contraseña e inténtalo de nuevo.',
  'auth/internal-error': 'Ocurrió un error interno del servicio de cuentas. Inténtalo de nuevo en unos minutos.',
  'auth/invalid-api-key': 'La configuración de la cuenta no es válida. Avisa a quien administra UniTrack.',
  'auth/app-deleted': 'El servicio de cuentas no está disponible.',
  'auth/unauthorized-domain': 'Este sitio todavía no está autorizado para iniciar sesión. Avisa a quien administra UniTrack.',
  'auth/timeout': 'El servidor tardó demasiado en responder. Inténtalo de nuevo.',
  'auth/user-token-expired': 'Tu sesión expiró. Inicia sesión de nuevo.',
  'auth/quota-exceeded': 'Se alcanzó el límite del servicio por hoy. Inténtalo más tarde.',
};

const FIRESTORE = {
  'permission-denied': 'No tienes permiso para guardar o leer esto en la nube (puede que las reglas de seguridad aún no estén activadas).',
  'unauthenticated': 'Tu sesión no es válida. Inicia sesión de nuevo.',
  'unavailable': 'No hay conexión con la nube en este momento. Tus datos siguen guardados en este dispositivo.',
  'deadline-exceeded': 'La nube tardó demasiado en responder. Tus datos siguen guardados en este dispositivo.',
  'resource-exhausted': 'Se alcanzó el límite gratuito de la nube por hoy. Tus datos siguen guardados en este dispositivo.',
  'not-found': 'No se encontró lo que se buscaba en la nube.',
  'already-exists': 'Eso ya existe en la nube.',
  'failed-precondition': 'La nube no pudo completar la operación todavía (falta una configuración).',
  'aborted': 'La operación se interrumpió. Inténtalo de nuevo.',
  'cancelled': 'La operación se canceló.',
  'invalid-argument': 'Los datos no tienen el formato esperado.',
  'data-loss': 'La nube reportó un problema con los datos. No se cambió nada en este dispositivo.',
  'internal': 'Error interno de la nube. Inténtalo de nuevo más tarde.',
};

const GENERICO = 'Ocurrió un problema inesperado. Inténtalo de nuevo; tus datos en este dispositivo no se tocan.';

/* Código de Firebase («auth/…» o el de Firestore, con o sin el prefijo «firestore/»). */
export function codigoDe(err) {
  if (!err) return '';
  let c = typeof err === 'string' ? err : err.code || '';
  if (typeof c !== 'string') return '';
  return c.replace(/^firestore\//, '').slice(0, 80);
}

export function mensajeDeError(err) {
  const c = codigoDe(err);
  if (AUTH[c]) return AUTH[c];
  if (FIRESTORE[c]) return FIRESTORE[c];
  if (err && err.name === 'CloudError' && err.message) return err.message;
  if (c.startsWith('auth/')) return 'No se pudo completar la operación de la cuenta (' + c.slice(5, 60) + ').';
  return GENERICO;
}

/* Convierte cualquier error de Firebase en un CloudError con mensaje en español (conserva el código). */
export function aCloudError(err) {
  if (err instanceof CloudError) return err;
  return new CloudError(codigoDe(err) || 'desconocido', mensajeDeError(err), err);
}

/* Errores de conexión/servidor: no son culpa del usuario ni de los datos; nunca justifican borrar nada local. */
export function esErrorDeRed(err) {
  const c = codigoDe(err);
  return c === 'auth/network-request-failed' || c === 'unavailable' || c === 'deadline-exceeded' || c === 'auth/timeout' || c === 'sin-servicio';
}

/* La contraseña nunca debe aparecer en un mensaje de error. */
export function sinSecretos(texto, secretos) {
  let t = String(texto);
  for (const s of secretos || []) if (s && String(s).length >= 4) t = t.split(String(s)).join('•••');
  return t;
}
