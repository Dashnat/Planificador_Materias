/* Ejecuta la parseCal REAL de index.html (sin copiarla ni reescribirla) sobre una lista de casos.
 *
 *   node parsecal_harness.js <ruta a index.html> <casos.json>   ->   JSON por la salida estándar
 *
 * Extrae del HTML, tal cual están, las cuatro utilidades de fechas (pad, mk, ds, pd) y el bloque
 * «lectura de texto del calendario» (MES, MRX, SEP, noAcc, classify, helpers de rango y parseCal).
 * Si algún marcador desaparece, falla en voz alta: así una refactorización de index.html no deja
 * las pruebas verificando código viejo.
 */
const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');

function linea(re) {
  const m = re.exec(html);
  if (!m) throw new Error('No se encontró en index.html: ' + re);
  return m[0];
}
const a = html.indexOf('/* --- lectura de texto del calendario --- */');
const b = html.indexOf('/* --- importar --- */');
if (a < 0 || b < 0 || b < a) throw new Error('No se encontraron los marcadores del lector de texto del calendario.');

const fuente = [
  linea(/^const pad=.*$/m), linea(/^const mk=.*$/m), linea(/^const ds=.*$/m), linea(/^const pd=.*$/m),
  html.slice(a, b),
  'return parseCal;'
].join('\n');
const parseCal = new Function(fuente)();

const casos = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const salida = casos.map(c => {
  const r = parseCal(c.text, c.year);
  return { items: Array.from(r), rejected: r.rejected === undefined ? null : Array.from(r.rejected),
    review: r.review === undefined ? null : Array.from(r.review) };
});
process.stdout.write(JSON.stringify(salida));
