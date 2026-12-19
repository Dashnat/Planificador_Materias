/* UniTrack · foto de perfil de la cuenta.
 *
 * La foto de una cuenta vive DENTRO del perfil de Firestore (users/{uid}.photo), sin Firebase Storage y sin plan de pago:
 *   photo = { data: <base64 sin prefijo>, type: 'image/webp' | 'image/jpeg', w: 1..512, h: 1..512 }
 * Los mismos límites los exige firestore.rules (data ≤ 120 000 caracteres); aquí se comprueban ANTES de enviar y al mostrar.
 * Este módulo no habla con la red: valida, comprime en el navegador y convierte a data URL.
 */
import { CloudError } from './auth-errors.js';

export const FOTO = Object.freeze({
  MAX_LADO: 512,
  MAX_DATA: 120000,          // el límite duro de firestore.rules
  OBJETIVO_DATA: 110000,     // con un margen: la compresión busca quedar por debajo de esto
  MAX_ORIGEN: 12 * 1024 * 1024,
  TIPOS: Object.freeze(['image/webp', 'image/jpeg']),
  ORIGENES: Object.freeze(['image/jpeg', 'image/png', 'image/webp']),
});

const RE_BASE64 = /^[A-Za-z0-9+/]+={0,2}$/;
const esEntero = (n, max) => Number.isInteger(n) && n >= 1 && n <= max;

/* Devuelve la foto normalizada o lanza un CloudError('invalid-argument') con un mensaje claro para la persona. */
export function validarFoto(p) {
  const malo = t => { throw new CloudError('invalid-argument', t); };
  if (!p || typeof p !== 'object') malo('No se pudo preparar la foto.');
  if (!FOTO.TIPOS.includes(p.type)) malo('La foto debe ser WebP o JPEG.');
  if (typeof p.data !== 'string' || !p.data) malo('La foto está vacía.');
  if (p.data.length > FOTO.MAX_DATA) malo('La foto pesa demasiado para guardarla en tu cuenta. Prueba con otra imagen.');
  if (!RE_BASE64.test(p.data)) malo('La foto no tiene un formato válido.');
  if (!esEntero(p.w, FOTO.MAX_LADO) || !esEntero(p.h, FOTO.MAX_LADO)) malo('Las medidas de la foto no son válidas (máximo ' + FOTO.MAX_LADO + ' × ' + FOTO.MAX_LADO + ').');
  return { data: p.data, type: p.type, w: p.w, h: p.h };
}

/* data URL segura para usar en <img src>, o '' si lo que llegó de la nube no tiene la forma exacta esperada. Nunca se confía en el contenido. */
export function dataUrlDeFoto(p) {
  try { const f = validarFoto(p); return 'data:' + f.type + ';base64,' + f.data; } catch (e) { return ''; }
}

/* Convierte un data URL (p. ej. la foto local de 192 px) al formato de la nube. */
export function fotoDesdeDataUrl(url, w, h) {
  const m = /^data:(image\/(?:jpeg|webp));base64,([A-Za-z0-9+/]+={0,2})$/.exec(String(url || ''));
  if (!m) throw new CloudError('invalid-argument', 'La foto no tiene un formato válido.');
  return validarFoto({ type: m[1], data: m[2], w: w || 192, h: h || 192 });
}

function cargarImagen(doc, archivo) {
  return new Promise((res, rej) => {
    const url = (doc.defaultView || globalThis).URL.createObjectURL(archivo);
    const im = new (doc.defaultView || globalThis).Image();
    const libera = () => { try { (doc.defaultView || globalThis).URL.revokeObjectURL(url); } catch (e) { /* no crítico */ } };
    im.onload = () => { libera(); res(im); };
    im.onerror = () => { libera(); rej(new CloudError('invalid-argument', 'No se pudo leer la imagen.')); };
    im.src = url;
  });
}

/* Valida el archivo y lo comprime: recorte cuadrado centrado, como máximo 512 × 512, WebP (o JPEG si el navegador no lo admite), y se baja la
 * calidad y el tamaño hasta que cabe. Devuelve { data, type, w, h, dataUrl } listo para mostrar la vista previa y para guardar. */
export async function comprimirImagen(archivo, doc = globalThis.document) {
  if (!archivo || !FOTO.ORIGENES.includes(archivo.type)) throw new CloudError('invalid-argument', 'Elige una imagen JPG, PNG o WebP.');
  if (archivo.size > FOTO.MAX_ORIGEN) throw new CloudError('invalid-argument', 'La imagen pesa demasiado (máximo 12 MB).');
  const im = await cargarImagen(doc, archivo);
  const lado = Math.min(im.width, im.height);
  if (!lado) throw new CloudError('invalid-argument', 'No se pudo leer la imagen.');
  const sx = (im.width - lado) / 2, sy = (im.height - lado) / 2;
  const dibujar = L => {
    const c = doc.createElement('canvas'); c.width = c.height = L;
    const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, L, L); x.drawImage(im, sx, sy, lado, lado, 0, 0, L, L);
    return c;
  };
  for (const L0 of [FOTO.MAX_LADO, 384, 256, 192]) {
    const L = Math.min(L0, lado);
    const c = dibujar(L);
    for (const q of [0.85, 0.72, 0.6, 0.45]) {
      let url = c.toDataURL('image/webp', q);
      if (!url.startsWith('data:image/webp')) url = c.toDataURL('image/jpeg', q); // el navegador no escribe WebP
      const m = /^data:(image\/(?:jpeg|webp));base64,(.+)$/.exec(url);
      if (m && m[2].length <= FOTO.OBJETIVO_DATA) {
        const f = validarFoto({ type: m[1], data: m[2], w: L, h: L });
        return { ...f, dataUrl: url };
      }
    }
  }
  throw new CloudError('invalid-argument', 'No se pudo reducir la imagen lo suficiente. Prueba con otra.');
}
