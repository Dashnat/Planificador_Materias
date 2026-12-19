/* UniTrack · textos para las decisiones de sincronización (módulo puro: sin DOM, sin red).
 *
 * El motor (motor.js) entrega cada decisión pendiente con la ruta del registro y la lista de conflictos de la fusión. Aquí se traducen a
 * frases que entiende un estudiante: «Notas de Cálculo I · Nota 2: este dispositivo 85, tu cuenta 90». Nada de esto decide nada: solo describe.
 */
import { claveConflicto } from './fusion.js';

const ETIQUETA_CAMPO = {
  name: 'Nombre', code: 'Código', section: 'Sección', prof: 'Profesor', room: 'Aula', credits: 'Créditos', cr: 'Créditos', mode: 'Modalidad', color: 'Color',
  periodId: 'Período', start: 'Inicio', end: 'Fin', year: 'Año', type: 'Tipo', desc: 'Descripción', lit: 'Literal', attLim: 'Límite de faltas',
  day: 'Día', date: 'Fecha', done: 'Hecha', career: 'Carrera', university: 'Universidad', uni: 'Universidad', lib: 'Carrera y pensum', c: 'Carrera', p: 'Pensum',
  grades: 'Notas', att: 'Asistencia', attH: 'Horas de asistencia', sessions: 'Horario', passed: 'Aprobadas', plan: 'En plan', conv: 'Convalidadas', fail: 'Reprobadas', off: 'Oferta por semestre', eq: 'Equivalencias aceptadas', meta: 'Datos del pensum',
  min: 'Minutos', goalH: 'Meta de horas', hour12: 'Formato de hora', weekStart: 'Inicio de semana', theme: 'Tema',
};
const NOMBRE_ESTADO = { passed: 'aprobada', plan: 'en plan', conv: 'convalidada', fail: 'reprobada' };
const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];

const esObj = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const recorta = (t, n = 70) => (t.length > n ? t.slice(0, n - 1) + '…' : t);

export function valorTexto(v) {
  if (v === undefined || v === null || v === '') return '(vacío)';
  if (typeof v === 'boolean') return v ? 'sí' : 'no';
  if (typeof v === 'number' || typeof v === 'string') return recorta(String(v));
  if (Array.isArray(v)) return v.length ? recorta(v.map(x => (esObj(x) ? (x.name || x.code || x.id || '…') : String(x))).join(', ')) : '(vacío)';
  if (esObj(v)) {
    if (typeof v.name === 'string' && v.name) return recorta(v.name);
    return recorta(Object.entries(v).slice(0, 4).map(([k, x]) => (ETIQUETA_CAMPO[k] || k) + ': ' + (esObj(x) || Array.isArray(x) ? '…' : String(x))).join(' · '));
  }
  return recorta(String(v));
}

function etiquetaDeRuta(ruta) {
  const partes = [];
  (Array.isArray(ruta) ? ruta : []).forEach(seg => {
    if (typeof seg === 'number') partes.push('casilla ' + (seg + 1));
    else if (esObj(seg)) partes.push(String(seg.v));
    else partes.push(ETIQUETA_CAMPO[seg] || String(seg));
  });
  return partes;
}

/* d: una decisión del motor ({ruta, coleccion, id, local, remoto, conflictos, pendientes}). contexto: {nombreMateria(id)} (opcional). */
export function describirDecision(d, contexto = {}) {
  const datos = d.local || d.remoto || {};
  const materia = id => (contexto.nombreMateria && contexto.nombreMateria(id)) || (datos.name && d.coleccion === 'subjects' ? datos.name : '') || 'una materia';
  let titulo;
  switch (d.coleccion) {
    case 'subjects': titulo = 'Materia «' + materia(d.id) + '»'; break;
    case 'grades': titulo = 'Notas de «' + materia(d.id) + '»'; break;
    case 'attendance': titulo = 'Asistencia de «' + materia(d.id) + '»'; break;
    case 'schedules': titulo = 'Horario de «' + materia(d.id) + '»'; break;
    case 'academicPeriods': titulo = 'Período académico «' + (datos.name || 'sin nombre') + '»'; break;
    case 'tasks': titulo = 'Tarea o fecha «' + ((datos.item && datos.item.name) || 'sin nombre') + '»'; break;
    case 'pensumProgress':
      titulo = d.id === 'current' ? 'Pensum activo' : /^prog-/.test(d.id) ? 'Avance de la carrera «' + (datos.name || d.id.slice(5).replace('__', ' · ')) + '»' : 'Historial de pensums';
      break;
    case 'userTools': titulo = d.id === 'academic' ? 'Carrera y universidad activas' : d.id === 'settings' ? 'Ajustes' : d.id === 'planner' ? 'Comparador de horarios' : d.id.startsWith('study') ? 'Registro de estudio' : 'Preferencias'; break;
    default: titulo = 'Registro «' + d.ruta + '»';
  }
  const items = (d.conflictos || []).filter(c => c.pendiente).map(c => {
    const clave = claveConflicto(c);
    if (c.tipo === 'estado-codigo') {
      const nom = lista => (lista && lista.length ? lista.map(k => NOMBRE_ESTADO[k] || k).join(' y ') : 'sin estado');
      return { clave, etiqueta: 'Estado de la materia ' + c.ruta[1], local: nom(c.local && c.local.en), remoto: nom(c.remoto && c.remoto.en) };
    }
    if (c.tipo === 'pensum-activo') {
      const n = x => (x ? (x.name || (x.lib ? x.lib.c + ' · ' + x.lib.p : 'pensum')) : '(ninguno)');
      return { clave, etiqueta: 'Pensum que queda activo', local: n(c.local), remoto: n(c.remoto) };
    }
    let etiqueta = etiquetaDeRuta(c.ruta).join(' · ') || 'Contenido';
    if (d.coleccion === 'grades' && Array.isArray(c.ruta) && c.ruta[0] === 'grades' && typeof c.ruta[1] === 'number') etiqueta = 'Nota ' + (c.ruta[1] + 1);
    else if (d.coleccion === 'grades' && Array.isArray(c.ruta) && c.ruta[0] === 'lit') etiqueta = 'Literal de la materia';
    else if (d.coleccion === 'attendance' && Array.isArray(c.ruta) && c.ruta[0] === 'att') etiqueta = 'Asistencia del ' + String(c.ruta[1] || '');
    if (Array.isArray(c.ruta) && c.ruta[0] === 'sessions' && esObj(c.ruta[1])) etiqueta = 'Horario';
    const fmt = v => {
      if (Array.isArray(c.ruta) && c.ruta.includes('day') && typeof v === 'number') return DIAS[v] || String(v);
      return valorTexto(v);
    };
    return { clave, etiqueta, local: fmt(c.local), remoto: fmt(c.remoto) };
  });
  return { ruta: d.ruta, titulo, items };
}

/* Todas las decisiones, listas para pintar. */
export const describirDecisiones = (lista, contexto) => (lista || []).map(d => describirDecision(d, contexto));
