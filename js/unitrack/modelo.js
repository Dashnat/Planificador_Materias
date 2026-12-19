/* UniTrack · modelo de datos v2 de la sincronización (módulo puro: sin Firebase, sin DOM, sin red).
 *
 * Traduce el estado local `S` (localStorage «planificador-universitario:v2», que NO cambia) a registros independientes y de vuelta.
 * Es la evolución de data-model.js (v1), que sigue intacto porque lo usa la sincronización manual (apagada). Reutiliza de él la huella,
 * el orden estable y los ids seguros; lo nuevo respecto a v1 es lo que v1 dejaba fuera o demasiado grande:
 *
 *   users/{uid}/academicPeriods/{id}            ← S.periods[]                                   (igual que v1)
 *   users/{uid}/subjects|schedules|grades|attendance/{id} ← S.subjects[] partida                 (igual que v1)
 *   users/{uid}/tasks/{id}                      ← S.activities[] («{id}») y S.acad[] («acad-{id}») (igual que v1)
 *   users/{uid}/pensumProgress/current          ← S.pensum (pensum cargado y su avance)         (igual que v1)
 *   users/{uid}/pensumProgress/prog-{c}__{p}    ← S.progreso[«c|p»]  NUEVO: avance independiente de CADA carrera|pensum utilizada
 *   users/{uid}/pensumProgress/hist-{id}        ← S.pensumHist[]  (historial permanente; se guarda completo, nunca se resume)
 *   users/{uid}/userTools/settings              ← S.settings SIN la identidad (nombre, carrera, lib, ob…: eso vive en el perfil central)
 *   users/{uid}/userTools/academic              ← universidad, carrera y pensum activos (S.settings.university/uni/career/lib)  NUEVO (Fase 1)
 *   users/{uid}/userTools/study                 ← configuración de estudio; study-AAAA-MM ← registros de ese mes (documentos acotados)
 *   users/{uid}/userTools/planner               ← S.comp
 *   users/{uid}/userTools/view                  ← período seleccionado (S.currentPeriodId)  NUEVO
 *   users/{uid}/userTools/progmig               ← S.progresoMig  NUEVO
 *
 * No se sincronizan: la papelera (S.trash), S.updatedAt ni S.settings.account (son del dispositivo / de la cuenta).
 * Nada de esto envía datos: Fase 0 solo define la forma y comprueba que ida y vuelta no pierde nada.
 */
import { USER_COLLECTIONS as C } from './config.js';
import { idSeguro, huella, ordenarComoBase, partirRuta, ruta, textoEstable } from './data-model.js';

export const MODELO_VERSION = 2;
export const MAX_BYTES_REGISTRO = 900000; // Firestore admite ~1 MiB por documento: se deja margen para el sobre

/* Campos de S.settings que son de la IDENTIDAD de la cuenta: viven en el perfil central (users/{uid}), no en userTools/settings. */
export const IDENTIDAD = Object.freeze(['name', 'career', 'lib', 'university', 'uni', 'ob', 'account']);
/* De esa identidad, lo ACADÉMICO (universidad, carrera y pensum activos) sí viaja a la cuenta en su propio registro `userTools/academic`
 * (Fase 1): así un dispositivo nuevo sabe en qué carrera está la persona sin volver a preguntarlo. El nombre, la marca de «asistente
 * terminado» (ob) y la cuenta local son del dispositivo / del perfil y nunca se sincronizan aquí. */
export const ACADEMICO = Object.freeze(['career', 'lib', 'university', 'uni']);
const CAMPOS_ESTUDIO_REGISTRO = 'log';

const copia = v => JSON.parse(JSON.stringify(v));
const esObjeto = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const RE_FECHA = /^\d{4}-\d{2}-\d{2}$/;

export const idProgreso = (c, p) => 'prog-' + c + '__' + p;
export const claveProgreso = (c, p) => c + '|' + p;
export const idMesEstudio = mes => 'study-' + mes;

export function bytesDe(v) {
  const s = JSON.stringify(v === undefined ? null : v);
  return typeof TextEncoder === 'function' ? new TextEncoder().encode(s).length : s.length;
}

/* Firestore no admite listas dentro de listas ni valores indefinidos. */
export function tieneListasAnidadas(v, enLista = false) {
  if (Array.isArray(v)) return enLista || v.some(x => tieneListasAnidadas(x, true));
  if (esObjeto(v)) return Object.values(v).some(x => tieneListasAnidadas(x, false));
  return false;
}

/* ---------- estado local → registros ---------- */

/* Devuelve {registros: Map<ruta, datos>, omitidos: [{ruta, motivo}]}. Es una función pura: no modifica S. */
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
    if (!esObjeto(s)) return;
    if (!idSeguro(s.id)) { omitidos.push({ ruta: 'subjects/' + String(s.id).slice(0, 40), motivo: 'identificador no válido' }); return; }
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

  // pensum cargado (estado vivo) + avance independiente por carrera|pensum + historial permanente
  if (esObjeto(S.pensum) && Array.isArray(S.pensum.subjects) && S.pensum.subjects.length) poner(C.pensumProgress, 'current', S.pensum);
  if (esObjeto(S.progreso)) {
    Object.keys(S.progreso).forEach(k => {
      const e = S.progreso[k];
      if (!esObjeto(e) || typeof e.c !== 'string' || typeof e.p !== 'string' || claveProgreso(e.c, e.p) !== k) {
        omitidos.push({ ruta: 'pensumProgress/prog-' + String(k).slice(0, 40), motivo: 'avance por carrera con clave no válida' });
        return;
      }
      poner(C.pensumProgress, idProgreso(e.c, e.p), e);
    });
  }
  (S.pensumHist || []).forEach(h => { if (esObjeto(h) && h.id) poner(C.pensumProgress, 'hist-' + h.id, h); });

  if (esObjeto(S.settings)) {
    const resto = {};
    Object.keys(S.settings).forEach(k => { if (!IDENTIDAD.includes(k)) resto[k] = S.settings[k]; });
    poner(C.userTools, 'settings', resto);
    // configuración académica activa (solo si hay algo: un dispositivo recién abierto, sin carrera, no escribe un registro vacío)
    const ac = {};
    ACADEMICO.forEach(k => {
      const v = S.settings[k];
      if (v === undefined || v === null || v === '') return;
      if (k === 'lib' && !(esObjeto(v) && (v.c || v.p))) return;
      ac[k] = v;
    });
    if (Object.keys(ac).length) poner(C.userTools, 'academic', ac);
  }
  if (esObjeto(S.study)) {
    const { [CAMPOS_ESTUDIO_REGISTRO]: log, ...config } = S.study;
    poner(C.userTools, 'study', config);
    const meses = new Map();
    (Array.isArray(log) ? log : []).forEach(e => {
      if (!esObjeto(e)) { omitidos.push({ ruta: 'userTools/study-?', motivo: 'registro de estudio no válido' }); return; }
      const mes = typeof e.date === 'string' && RE_FECHA.test(e.date) ? e.date.slice(0, 7) : '0000-00'; // sin fecha válida: cubo aparte, nunca se pierde
      if (!meses.has(mes)) meses.set(mes, []);
      meses.get(mes).push(e);
    });
    meses.forEach((lista, mes) => poner(C.userTools, idMesEstudio(mes), { log: lista }));
  }
  if (esObjeto(S.comp)) poner(C.userTools, 'planner', S.comp);
  if (typeof S.currentPeriodId === 'string' && S.currentPeriodId) poner(C.userTools, 'view', { currentPeriodId: S.currentPeriodId });
  if (esObjeto(S.progresoMig)) poner(C.userTools, 'progmig', S.progresoMig);
  return { registros, omitidos };
}

/* ---------- registros → estado local ---------- */

/* Reconstruye un objeto con la forma de S (sin normalizar: quien lo aplica lo pasa por migrate/normalize de la app).
 * `base` aporta lo que NO se sincroniza (papelera, identidad, hora) y los valores por defecto cuando falta un registro. */
export function aEstado(registros, base) {
  const B = esObjeto(base) ? base : {};
  const get = (c, id) => registros.get(ruta(c, id));
  const de = c => [...registros.keys()].filter(r => r.startsWith(c + '/')).map(r => ({ id: partirRuta(r).id, d: registros.get(r) }));

  const periods = ordenarComoBase(de(C.academicPeriods).map(x => ({ ...copia(x.d), id: x.id })), B.periods, p => String(p.start || ''));
  const subjects = ordenarComoBase(de(C.subjects).map(x => {
    const s = { ...copia(x.d), id: x.id };
    const h = get(C.schedules, x.id), n = get(C.grades, x.id), a = get(C.attendance, x.id);
    s.sessions = h && Array.isArray(h.sessions) ? copia(h.sessions) : [];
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

  const pp = de(C.pensumProgress);
  const hist = ordenarComoBase(pp.filter(x => x.id.startsWith('hist-')).map(x => copia(x.d)), B.pensumHist, h => String(h.at || 0).padStart(15, '0'));
  const progreso = {};
  pp.filter(x => x.id.startsWith('prog-') && esObjeto(x.d) && typeof x.d.c === 'string' && typeof x.d.p === 'string').forEach(x => { progreso[claveProgreso(x.d.c, x.d.p)] = copia(x.d); });
  const cur = get(C.pensumProgress, 'current');

  // la identidad (nombre, carrera, lib, ob, cuenta local) NO viene de userTools/settings: se conserva la del dispositivo
  const settings = {};
  const sc = get(C.userTools, 'settings');
  const origen = sc ? copia(sc) : copia(B.settings || {});
  Object.keys(origen).forEach(k => { if (!IDENTIDAD.includes(k)) settings[k] = origen[k]; });
  const academico = get(C.userTools, 'academic');
  IDENTIDAD.forEach(k => {
    if (ACADEMICO.includes(k) && esObjeto(academico) && academico[k] !== undefined) settings[k] = copia(academico[k]); // lo académico viene de la cuenta
    else if (B.settings && B.settings[k] !== undefined) settings[k] = copia(B.settings[k]);
  });

  const cfg = get(C.userTools, 'study');
  const log = de(C.userTools).filter(x => /^study-\d{4}-\d{2}$/.test(x.id)).sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    .flatMap(x => (esObjeto(x.d) && Array.isArray(x.d.log) ? copia(x.d.log) : []));
  const study = { ...(cfg ? copia(cfg) : copia(B.study || {})) };
  delete study.log;
  study.log = log.length || cfg ? log : copia((B.study && B.study.log) || []);

  const vista = get(C.userTools, 'view');
  const mig = get(C.userTools, 'progmig');
  /* Lo que aRegistros() omitió por no poder sincronizarse (id no válido, avance con clave rara) se CONSERVA tal cual: nunca se pierde. */
  const omitidosDe = (lista, idDe) => (Array.isArray(lista) ? lista : []).filter(x => esObjeto(x) && !idSeguro(idDe(x))).map(copia);
  const conservar = (nuevo, anteriores, idDe) => nuevo.concat(omitidosDe(anteriores, idDe));
  const progresoFinal = { ...progreso };
  if (esObjeto(B.progreso)) Object.keys(B.progreso).forEach(k => {
    const e = B.progreso[k];
    if (!esObjeto(e) || typeof e.c !== 'string' || typeof e.p !== 'string' || claveProgreso(e.c, e.p) !== k || !idSeguro(idProgreso(e.c, e.p))) progresoFinal[k] = copia(e);
  });
  return {
    v: 2,
    settings,
    study,
    comp: get(C.userTools, 'planner') ? copia(get(C.userTools, 'planner')) : copia(B.comp || {}),
    periods: conservar(periods, B.periods, x => x.id),
    subjects: conservar(subjects, B.subjects, x => x.id),
    activities: conservar(activities, B.activities, x => x.id),
    acad: conservar(acad, B.acad, x => (x.id ? 'acad-' + x.id : '')),
    pensum: cur ? copia(cur) : null,
    pensumHist: conservar(hist, B.pensumHist, x => (x.id ? 'hist-' + x.id : '')),
    progreso: progresoFinal,
    progresoMig: mig ? copia(mig) : copia(B.progresoMig || { v: 1, at: 0, claves: [] }),
    trash: copia(B.trash || []),
    currentPeriodId: vista && typeof vista.currentPeriodId === 'string' ? vista.currentPeriodId : (B.currentPeriodId || ''),
    updatedAt: +B.updatedAt || 0,
  };
}

/* ---------- comprobación de un registro antes de enviarlo ---------- */
export function validarRegistro(coleccion, id, datos) {
  if (!Object.values(C).includes(coleccion)) return { ok: false, motivo: 'colección desconocida' };
  if (!idSeguro(id)) return { ok: false, motivo: 'identificador no válido' };
  if (!esObjeto(datos)) return { ok: false, motivo: 'el registro debe ser un objeto' };
  if (tieneListasAnidadas(datos)) return { ok: false, motivo: 'contiene listas dentro de listas (no admitido por Firestore)' };
  if (bytesDe(datos) > MAX_BYTES_REGISTRO) return { ok: false, motivo: 'demasiado grande para un documento (máximo ~900 KB)' };
  return { ok: true, motivo: '' };
}

/* Resumen del estado local: cuántos registros de cada colección, el mayor y qué se omitiría. Sirve de diagnóstico y no envía nada. */
export function diagnostico(S) {
  const { registros, omitidos } = aRegistros(S);
  const porColeccion = {};
  let mayor = { ruta: '', bytes: 0 };
  const invalidos = [];
  registros.forEach((d, r) => {
    const { coleccion, id } = partirRuta(r);
    const b = bytesDe(d);
    porColeccion[coleccion] = (porColeccion[coleccion] || 0) + 1;
    if (b > mayor.bytes) mayor = { ruta: r, bytes: b };
    const v = validarRegistro(coleccion, id, d);
    if (!v.ok) invalidos.push({ ruta: r, motivo: v.motivo });
  });
  return { total: registros.size, porColeccion, mayor, omitidos, invalidos, huella: huella(Object.fromEntries([...registros.entries()].sort())) };
}

export { textoEstable };
