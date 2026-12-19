/* UniTrack · fusión de TRES vías por campo (módulo puro: sin red, sin DOM, sin almacenamiento).
 *
 * Dados tres valores de un mismo registro —la versión que ambos dispositivos tenían la última vez que se pusieron de acuerdo (base, B), la de
 * este dispositivo (L) y la de la nube (R)— devuelve el registro fusionado campo por campo, no «gana el último» en bloque:
 *
 *   · un lado cambió y el otro no            → se toma el cambio;
 *   · los dos cambiaron lo mismo             → sin conflicto;
 *   · cambiaron campos distintos             → se unen los dos cambios;
 *   · listas con identificador (sesiones…)   → se fusionan por identificador (alta en un lado = alta; baja en un lado sin cambios en el otro = baja);
 *   · conjuntos de códigos (aprobadas, en plan…) → unión de altas y bajas respecto a la base;
 *   · listas por posición (las 4 notas)      → se fusionan casilla por casilla;
 *   · borrar contra editar                   → gana la edición (se informa, no se pierde nada);
 *   · MISMO campo con valores distintos      → conflicto. Según la colección se resuelve solo (gana el cambio más reciente y la copia perdedora
 *     queda en la lista) o se deja PENDIENTE para preguntar: notas, asistencia, materias, períodos y avance académico se preguntan siempre.
 *
 * La fusión es simétrica: fusionar(B, L, R) y fusionar(B, R, L) dan el mismo registro (el orden de las listas es estable), de modo que
 * dos dispositivos que fusionan por su cuenta llegan al mismo resultado.
 */
import { textoEstable } from './data-model.js';

/* Qué colecciones se preguntan ante un conflicto real. Cualquier colección desconocida se pregunta (lo más seguro). */
export const POLITICA = Object.freeze({
  academicPeriods: 'preguntar',
  subjects: 'preguntar',
  schedules: 'preguntar',
  grades: 'preguntar',
  attendance: 'preguntar',
  pensumProgress: 'preguntar',
  tasks: 'automatica',
  userTools: 'automatica',
});
export function politicaDe(coleccion, id) {
  if (coleccion === 'pensumProgress' && /^hist-/.test(String(id || ''))) return 'automatica'; // el historial es inmutable: no hay conflictos reales
  if (coleccion === 'userTools' && id === 'academic') return 'preguntar'; // universidad/carrera/pensum activos: se pregunta (nada se pierde: cada carrera conserva su avance)
  return POLITICA[coleccion] || 'preguntar';
}

/* Nombres de campo cuyo valor es un conjunto de códigos de materia y los que no pueden coincidir (un código tiene un solo estado). */
export const CONJUNTOS = Object.freeze(['passed', 'plan', 'conv', 'fail']);
export const POSICIONALES = Object.freeze(['grades']);
export const MULTICONJUNTOS = Object.freeze(['log']);

const esObj = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const eq = (a, b) => (a === undefined || b === undefined ? a === b : textoEstable(a) === textoEstable(b));
const copia = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

/* Campo que identifica a los elementos de una lista de objetos: «id» o «code», único y presente en todos; null si no hay. */
function campoClave(listas) {
  const presentes = listas.filter(Array.isArray);
  for (const campo of ['id', 'code']) {
    const ok = presentes.every(a => {
      const vistos = new Set();
      return a.every(x => {
        if (!esObj(x) || typeof x[campo] !== 'string' || !x[campo] || vistos.has(x[campo])) return false;
        vistos.add(x[campo]);
        return true;
      });
    });
    if (ok && presentes.some(a => a.length)) return campo;
  }
  return null;
}

function ordenar(claves, claveBase) {
  const enBase = new Map(claveBase.map((k, i) => [k, i]));
  return [...claves].sort((a, b) => {
    const ia = enBase.has(a) ? enBase.get(a) : Infinity, ib = enBase.has(b) ? enBase.get(b) : Infinity;
    if (ia !== ib) return ia < ib ? -1 : 1;
    return cmp(a, b);
  });
}

function fusionarConjunto(b, l, r) {
  const B = new Set(b), L = new Set(l), R = new Set(r);
  const sale = new Set();
  [...L, ...R, ...B].forEach(x => {
    const enL = L.has(x), enR = R.has(x), enB = B.has(x);
    if ((enL && enR) || (enL && !enB) || (enR && !enB)) sale.add(x);
  });
  return ordenar(sale, b);
}

/* Listas de elementos sin identificador que solo se añaden (registro de estudio): se fusionan como multiconjunto, así dos sesiones de estudio
 * idénticas (misma fecha y minutos) NO se confunden con un duplicado y ninguna se pierde: copias finales = copias(L) + copias(R) − copias(B). */
function fusionarMulticonjunto(b, l, r) {
  const cuenta = a => { const m = new Map(); a.forEach(x => { const t = textoEstable(x); m.set(t, (m.get(t) || 0) + 1); }); return m; };
  const cb = cuenta(b), cl = cuenta(l), cr = cuenta(r);
  const porTexto = new Map();
  [...b, ...l, ...r].forEach(x => { const t = textoEstable(x); if (!porTexto.has(t)) porTexto.set(t, x); });
  const textos = ordenar(new Set([...cb.keys(), ...cl.keys(), ...cr.keys()]), [...new Set(b.map(textoEstable))]);
  const out = [];
  textos.forEach(t => { const n = Math.max(0, (cl.get(t) || 0) + (cr.get(t) || 0) - (cb.get(t) || 0)); for (let i = 0; i < n; i++) out.push(porTexto.get(t)); });
  return out;
}

function conflicto(b, l, r, camino, ctx) {
  // borrar contra editar: gana la edición y se avisa (no hay que decidir nada: no se pierde información)
  if (l === undefined || r === undefined) {
    const gana = l === undefined ? 'remoto' : 'local';
    ctx.conflictos.push({ ruta: camino, tipo: 'borrado-contra-edicion', base: copia(b), local: copia(l), remoto: copia(r), ganador: gana, pendiente: false });
    return gana === 'remoto' ? r : l;
  }
  if (ctx.politica === 'preguntar') {
    ctx.conflictos.push({ ruta: camino, tipo: 'valor', base: copia(b), local: copia(l), remoto: copia(r), ganador: null, pendiente: true });
    return l; // provisional: nunca se pierde lo de este dispositivo mientras nadie decide
  }
  const gana = ctx.ganaLocal ? 'local' : 'remoto';
  ctx.conflictos.push({ ruta: camino, tipo: 'valor', base: copia(b), local: copia(l), remoto: copia(r), ganador: gana, pendiente: false });
  return gana === 'local' ? l : r;
}

function fusionarPorClave(campo, b, l, r, camino, ctx) {
  const mapa = a => new Map((Array.isArray(a) ? a : []).map(x => [x[campo], x]));
  const mb = mapa(b), ml = mapa(l), mr = mapa(r);
  const claves = ordenar(new Set([...ml.keys(), ...mr.keys(), ...mb.keys()]), [...mb.keys()]);
  const out = [];
  for (const k of claves) {
    const enB = mb.has(k), enL = ml.has(k), enR = mr.has(k);
    const seg = camino.concat([{ por: campo, v: k }]);
    if (enL && enR) { const v = fusionarValor(mb.get(k), ml.get(k), mr.get(k), seg, ctx); if (v !== undefined) out.push(v); }
    else if (enL) {
      if (enB && eq(ml.get(k), mb.get(k))) continue; // la nube lo quitó y aquí no cambió: se quita
      if (enB) ctx.conflictos.push({ ruta: seg, tipo: 'borrado-contra-edicion', base: copia(mb.get(k)), local: copia(ml.get(k)), remoto: undefined, ganador: 'local', pendiente: false });
      out.push(ml.get(k));
    } else if (enR) {
      if (enB && eq(mr.get(k), mb.get(k))) continue; // aquí se quitó y en la nube no cambió: se quita
      if (enB) ctx.conflictos.push({ ruta: seg, tipo: 'borrado-contra-edicion', base: copia(mb.get(k)), local: undefined, remoto: copia(mr.get(k)), ganador: 'remoto', pendiente: false });
      out.push(mr.get(k));
    }
  }
  return out;
}

function fusionarValor(b, l, r, camino, ctx) {
  if (eq(l, r)) return l;
  if (eq(l, b)) return r;
  if (eq(r, b)) return l;
  // «at» (cuándo se guardó/aceptó algo) en el avance académico es solo una hora: nunca es un conflicto, gana la más reciente
  if (ctx.maxAt && camino.length && camino[camino.length - 1] === 'at' && typeof l === 'number' && typeof r === 'number') return Math.max(l, r);
  // los dos lados cambiaron y de forma distinta
  if (esObj(l) && esObj(r)) {
    const bo = esObj(b) ? b : {};
    const out = {};
    for (const k of [...new Set([...Object.keys(l), ...Object.keys(r), ...Object.keys(bo)])].sort()) {
      const v = fusionarValor(bo[k], l[k], r[k], camino.concat([k]), ctx);
      if (v !== undefined) out[k] = v;
    }
    return out;
  }
  if (Array.isArray(l) && Array.isArray(r)) {
    const nombre = camino.length ? camino[camino.length - 1] : '';
    const ba = Array.isArray(b) ? b : [];
    if (typeof nombre === 'string' && CONJUNTOS.includes(nombre) && [ba, l, r].every(a => a.every(x => typeof x === 'string'))) return fusionarConjunto(ba, l, r);
    if (typeof nombre === 'string' && MULTICONJUNTOS.includes(nombre) && !campoClave([b === undefined ? [] : b, l, r])) return fusionarMulticonjunto(ba, l, r);
    if (typeof nombre === 'string' && POSICIONALES.includes(nombre)) {
      const n = Math.max(ba.length, l.length, r.length), out = [];
      for (let i = 0; i < n; i++) { const v = fusionarValor(ba[i], l[i], r[i], camino.concat([i]), ctx); out.push(v === undefined ? null : v); }
      return out;
    }
    const campo = campoClave([b === undefined ? [] : b, l, r]);
    if (campo) return fusionarPorClave(campo, ba, l, r, camino, ctx);
  }
  return conflicto(b, l, r, camino, ctx);
}

/* ---------- código con un solo estado (avance académico) ---------- */
function estadosDe(valor, codigo) {
  return CONJUNTOS.filter(k => esObj(valor) && Array.isArray(valor[k]) && valor[k].includes(codigo));
}
function exclusividad(base, local, remoto, valor, ctx) {
  if (!esObj(valor)) return valor;
  const codigos = new Set();
  CONJUNTOS.forEach(k => (Array.isArray(valor[k]) ? valor[k] : []).forEach(c => { if (typeof c === 'string') codigos.add(c); }));
  const out = copia(valor);
  [...codigos].sort().forEach(c => {
    const en = estadosDe(out, c);
    if (en.length < 2) return;
    const la = estadosDe(local, c), ra = estadosDe(remoto, c);
    if (eq(la, ra)) return; // ya venía así en los dos lados: no lo causó la fusión
    ctx.conflictos.push({ ruta: ['estado', c], tipo: 'estado-codigo', base: { en: estadosDe(base, c) }, local: { en: la }, remoto: { en: ra }, ganador: null, pendiente: ctx.politica === 'preguntar', ...(ctx.politica === 'preguntar' ? {} : { ganador: ctx.ganaLocal ? 'local' : 'remoto' }) });
    const eleg = ctx.politica === 'preguntar' ? (la.length ? la : ra) : (ctx.ganaLocal ? la : ra);
    CONJUNTOS.forEach(k => { if (Array.isArray(out[k])) out[k] = out[k].filter(x => x !== c); });
    eleg.forEach(k => { if (!Array.isArray(out[k])) out[k] = []; out[k] = ordenar(new Set([...out[k], c]), out[k]); });
  });
  return out;
}

/* ---------- API ---------- */

/* Fusiona un registro. Parámetros: {base, local, remoto} (undefined = no existe), {coleccion, id, tLocal, tRemoto, dispLocal, dispRemoto}.
 * Devuelve {valor, conflictos[], pendientes[], cambiaLocal, cambiaRemoto}. `valor` es lo que quedaría tras aplicar la fusión; mientras haya
 * conflictos pendientes contiene PROVISIONALMENTE la versión de este dispositivo en esos campos (no se envía nada hasta que se decida). */
export function fusionarRegistro(datos, opciones = {}) {
  const { base, local, remoto } = datos;
  const coleccion = opciones.coleccion || '', id = opciones.id || '';
  const tL = +opciones.tLocal || 0, tR = +opciones.tRemoto || 0;
  const dL = String(opciones.dispLocal || ''), dR = String(opciones.dispRemoto || '');
  const ctx = {
    politica: opciones.politica || politicaDe(coleccion, id),
    ganaLocal: tL > tR || (tL === tR && dL > dR),
    conflictos: [],
    maxAt: coleccion === 'pensumProgress',
  };
  // El pensum ACTIVO («current») de dos dispositivos es de carreras/pensums distintos: mezclarlos materia por materia daría un pensum que no
  // existe. Se pregunta cuál queda activo; el avance de cada carrera|pensum vive en su propio registro (prog-…) y no se pierde con ninguna elección.
  if (coleccion === 'pensumProgress' && id === 'current' && esObj(local) && esObj(remoto) && !eq(local.lib === undefined ? null : local.lib, remoto.lib === undefined ? null : remoto.lib)) {
    const c = { ruta: [], tipo: 'pensum-activo', base: copia(base), local: copia(local), remoto: copia(remoto), ganador: null, pendiente: true };
    return { valor: copia(local), conflictos: [c], pendientes: [c], cambiaLocal: false, cambiaRemoto: true };
  }
  let valor = fusionarValor(copia(base), copia(local), copia(remoto), [], ctx);
  if (coleccion === 'pensumProgress' && /^(prog-|current$)/.test(id)) valor = exclusividad(base, local, remoto, valor, ctx);
  const pendientes = ctx.conflictos.filter(c => c.pendiente);
  return { valor, conflictos: ctx.conflictos, pendientes, cambiaLocal: !eq(valor, local), cambiaRemoto: !eq(valor, remoto) };
}

export const claveConflicto = c => JSON.stringify(c.ruta);

function poner(raiz, ruta, nuevo) {
  if (!ruta.length) return nuevo;
  const salida = copia(raiz);
  let cur = salida;
  for (let i = 0; i < ruta.length; i++) {
    const seg = ruta[i], ultimo = i === ruta.length - 1;
    if (Array.isArray(cur)) {
      const idx = typeof seg === 'object' ? cur.findIndex(x => esObj(x) && x[seg.por] === seg.v) : seg;
      if (ultimo) {
        if (nuevo === undefined) { if (typeof seg === 'object') { if (idx >= 0) cur.splice(idx, 1); } else cur[idx] = null; }
        else if (idx >= 0) cur[idx] = copia(nuevo); else cur.push(copia(nuevo));
        break;
      }
      cur = cur[idx];
    } else {
      if (ultimo) { if (nuevo === undefined) delete cur[seg]; else cur[seg] = copia(nuevo); break; }
      if (cur[seg] === undefined || cur[seg] === null) cur[seg] = typeof ruta[i + 1] === 'number' ? [] : {};
      cur = cur[seg];
    }
  }
  return salida;
}

/* Aplica las decisiones de la persona a un valor provisional. `decisiones`: {[claveConflicto]: 'local'|'remoto'}. Lo no decidido queda como está. */
export function resolverConflictos(valor, conflictos, decisiones) {
  let v = copia(valor);
  for (const c of conflictos) {
    const lado = decisiones[claveConflicto(c)];
    if (lado !== 'local' && lado !== 'remoto') continue;
    if (c.tipo === 'estado-codigo') {
      const codigo = c.ruta[1];
      CONJUNTOS.forEach(k => { if (esObj(v) && Array.isArray(v[k])) v[k] = v[k].filter(x => x !== codigo); });
      (c[lado].en || []).forEach(k => { if (!Array.isArray(v[k])) v[k] = []; v[k] = ordenar(new Set([...v[k], codigo]), v[k]); });
    } else v = poner(v, c.ruta, c[lado]);
  }
  return v;
}

export { eq as iguales };
