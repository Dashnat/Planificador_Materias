/* UniTrack · modelo de datos de la nube y su traducción desde/hacia el estado local `S` (módulo puro: sin Firebase, sin DOM).
 *
 * El estado local de la app (S, en localStorage «planificador-universitario:v2») NO cambia. Para sincronizar se «parte» en registros
 * independientes, cada uno con un identificador estable (los mismos ids que ya existen en la app), de modo que dos dispositivos solo
 * chocan si tocaron el MISMO registro:
 *
 *   users/{uid}                          perfil (lo maneja firestore-service, no la sincronización de registros)
 *   users/{uid}/academicPeriods/{id}     ← S.periods[]
 *   users/{uid}/subjects/{id}            ← S.subjects[] sin horario, notas ni asistencia
 *   users/{uid}/schedules/{id}           ← sesiones (horario) de esa materia; mismo id que la materia
 *   users/{uid}/grades/{id}              ← notas y literal de esa materia
 *   users/{uid}/attendance/{id}          ← asistencia de esa materia
 *   users/{uid}/tasks/{id}               ← S.activities[] (kind:'activity') y S.acad[] (kind:'acad', id «acad-…»)
 *   users/{uid}/pensumProgress/current   ← S.pensum (pensum cargado y su progreso); hist-{id} ← S.pensumHist[]
 *   users/{uid}/userTools/{settings|study|planner} ← S.settings (sin el perfil local), S.study, S.comp
 *
 * No se sincronizan: la papelera (S.trash), el período seleccionado en pantalla (S.currentPeriodId) ni el correo del perfil local
 * (S.settings.account): son del dispositivo. Nada de esto se duplica: cada dato vive en un solo registro.
 */
import { USER_COLLECTIONS as C } from './config.js';

const RE_ID = /^[A-Za-z0-9_-]{1,80}$/;
export const idSeguro = id => typeof id === 'string' && RE_ID.test(id);

const copia = v => JSON.parse(JSON.stringify(v));
const esObjeto = v => v && typeof v === 'object' && !Array.isArray(v);

/* JSON con las claves ordenadas: misma estructura → mismo texto. */
export function textoEstable(v) {
  if (v === null || typeof v !== 'object') return JSON.stringify(v === undefined ? null : v);
  if (Array.isArray(v)) return '[' + v.map(textoEstable).join(',') + ']';
  return '{' + Object.keys(v).filter(k => v[k] !== undefined).sort().map(k => JSON.stringify(k) + ':' + textoEstable(v[k])).join(',') + '}';
}

/* Huella de 53 bits (cyrb53) del contenido: sirve para detectar cambios, no es criptográfica. */
export function huella(v) {
  const s = textoEstable(v);
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < s.length; i++) {
    const ch = s.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}

export const ruta = (coleccion, id) => coleccion + '/' + id;
export const partirRuta = r => { const i = r.indexOf('/'); return { coleccion: r.slice(0, i), id: r.slice(i + 1) }; };

/* ---------- estado local → registros ---------- */

/* Devuelve {registros: Map<ruta, datos>, omitidos: [{ruta,motivo}]}. */
export function aRegistros(S) {
  const registros = new Map();
  const omitidos = [];
  const poner = (coleccion, id, datos) => {
    if (!idSeguro(id)) { omitidos.push({ ruta: coleccion + '/' + String(id).slice(0, 40), motivo: 'identificador no válido' }); return false; }
    registros.set(ruta(coleccion, id), copia(datos));
    return true;
  };
  if (!esObjeto(S)) return { registros, omitidos };

  (S.periods || []).forEach(p => { if (esObjeto(p)) poner(C.academicPeriods, p.id, p); });

  (S.subjects || []).forEach(s => {
    if (!esObjeto(s) || !idSeguro(s.id)) { if (esObjeto(s)) omitidos.push({ ruta: 'subjects/' + String(s.id).slice(0, 40), motivo: 'identificador no válido' }); return; }
    const { sessions, grades, lit, att, attH, attLim, ...nucleo } = s;
    poner(C.subjects, s.id, nucleo);
    if (Array.isArray(sessions) && sessions.length) poner(C.schedules, s.id, { sessions });
    const hayNotas = Array.isArray(grades) && grades.some(x => x !== null && x !== undefined && x !== '');
    if (hayNotas || lit) poner(C.grades, s.id, { grades: Array.isArray(grades) ? grades : [], lit: lit || '' });
    const hayAsist = (esObjeto(att) && Object.keys(att).length) || (+attLim > 0);
    if (hayAsist) poner(C.attendance, s.id, { att: esObjeto(att) ? att : {}, attH: esObjeto(attH) ? attH : {}, attLim: +attLim || 0 });
  });

  (S.activities || []).forEach(a => { if (esObjeto(a)) poner(C.tasks, a.id, { kind: 'activity', item: a }); });
  (S.acad || []).forEach(a => { if (esObjeto(a) && a.id) poner(C.tasks, 'acad-' + a.id, { kind: 'acad', item: a }); });

  if (esObjeto(S.pensum) && Array.isArray(S.pensum.subjects) && S.pensum.subjects.length) poner(C.pensumProgress, 'current', S.pensum);
  (S.pensumHist || []).forEach(h => { if (esObjeto(h) && h.id) poner(C.pensumProgress, 'hist-' + h.id, h); });

  if (esObjeto(S.settings)) { const { account, ...resto } = S.settings; poner(C.userTools, 'settings', resto); }
  if (esObjeto(S.study)) poner(C.userTools, 'study', S.study);
  if (esObjeto(S.comp)) poner(C.userTools, 'planner', S.comp);
  return { registros, omitidos };
}

/* ---------- registros → estado local ---------- */

export function ordenarComoBase(items, baseItems, clave) {
  const orden = new Map((baseItems || []).map((x, i) => [x && x.id, i]));
  return items.map((x, i) => ({ x, i })).sort((a, b) => {
    const ia = orden.has(a.x.id) ? orden.get(a.x.id) : Infinity, ib = orden.has(b.x.id) ? orden.get(b.x.id) : Infinity;
    if (ia !== ib) return ia < ib ? -1 : 1;
    const ka = clave ? clave(a.x) : '', kb = clave ? clave(b.x) : '';
    return ka < kb ? -1 : ka > kb ? 1 : a.i - b.i;
  }).map(o => o.x);
}

/* Reconstruye un objeto con la forma de S (sin normalizar: quien lo aplica lo pasa por migrate/normalize de la app).
 * `base` aporta lo que no se sincroniza (papelera, período en pantalla, perfil local). */
export function aEstado(registros, base) {
  const B = esObjeto(base) ? base : {};
  const get = (c, id) => registros.get(ruta(c, id));
  const de = c => [...registros.keys()].filter(r => r.startsWith(c + '/')).map(r => ({ id: partirRuta(r).id, d: registros.get(r) }));

  const periods = ordenarComoBase(de(C.academicPeriods).map(x => ({ ...copia(x.d), id: x.id })), B.periods, p => String(p.start || ''));
  const subjects = ordenarComoBase(de(C.subjects).map(x => {
    const s = { ...copia(x.d), id: x.id };
    const h = get(C.schedules, x.id), n = get(C.grades, x.id), a = get(C.attendance, x.id);
    s.sessions = h && Array.isArray(h.sessions) ? copia(h.sessions) : [];
    // Sin registro de notas/asistencia = materia sin notas ni asistencia (valores vacíos, como los que crea la app).
    s.grades = n && Array.isArray(n.grades) ? copia(n.grades) : [null, null, null, null];
    s.lit = n ? n.lit || '' : '';
    s.att = a && esObjeto(a.att) ? copia(a.att) : {};
    s.attH = a && esObjeto(a.attH) ? copia(a.attH) : {};
    s.attLim = a ? +a.attLim || 0 : 0;
    return s;
  }), B.subjects, s => String(s.name || ''));

  const tareas = de(C.tasks).map(x => x.d).filter(esObjeto);
  const activities = ordenarComoBase(tareas.filter(t => t.kind === 'activity' && esObjeto(t.item)).map(t => copia(t.item)), B.activities, a => String(a.date || ''));
  const acad = ordenarComoBase(tareas.filter(t => t.kind === 'acad' && esObjeto(t.item)).map(t => copia(t.item)), B.acad, a => String(a.date || ''));

  const hist = ordenarComoBase(de(C.pensumProgress).filter(x => x.id.startsWith('hist-')).map(x => copia(x.d)), B.pensumHist, h => String(h.at || 0).padStart(15, '0'));
  const cur = get(C.pensumProgress, 'current');

  const estado = {
    v: 2,
    settings: { ...(get(C.userTools, 'settings') ? copia(get(C.userTools, 'settings')) : copia(B.settings || {})) },
    study: get(C.userTools, 'study') ? copia(get(C.userTools, 'study')) : copia(B.study || {}),
    comp: get(C.userTools, 'planner') ? copia(get(C.userTools, 'planner')) : copia(B.comp || {}),
    periods, subjects, activities, acad,
    pensum: cur ? copia(cur) : null,
    pensumHist: hist,
    trash: copia(B.trash || []),
    currentPeriodId: B.currentPeriodId || '',
    updatedAt: +B.updatedAt || 0,
  };
  // El perfil local (nombre/correo guardados solo en este dispositivo) se conserva tal cual.
  if (B.settings && B.settings.account !== undefined) estado.settings.account = copia(B.settings.account);
  else delete estado.settings.account;
  return estado;
}

/* ---------- datos con el mismo significado y distinto id (posibles duplicados) ---------- */
const minus = s => String(s == null ? '' : s).trim().toLowerCase().replace(/\s+/g, ' ');
const CLAVES_NATURALES = {
  [C.academicPeriods]: d => [d.name, d.start, d.end].map(minus).join('|'),
  [C.subjects]: d => [d.code, d.section || d.sec, d.name].map(minus).join('|'),
  [C.tasks]: d => d && d.item ? [d.kind, d.item.name || d.item.title, d.item.date, d.item.start, d.item.cat || d.item.type].map(minus).join('|') : '',
};

export function claveNatural(coleccion, datos) {
  const f = CLAVES_NATURALES[coleccion];
  if (!f || !esObjeto(datos)) return '';
  const k = f(datos);
  return k.replace(/\|/g, '') ? k : '';
}
