// Apoyo de las pruebas de la Fase 0: un estado S rico (con avance por carrera, historial, estudio…), una nube FALSA en memoria con revisiones
// («comparar y cambiar») y dispositivos simulados que ejecutan el motor real. Nada de esto usa red ni Firebase.
import { crearSombra, crearBackendMemoria } from '../../../js/unitrack/sombra.js';
import { adaptadorLocal, crearMotor } from '../../../js/unitrack/motor.js';
import { aEstado, aRegistros } from '../../../js/unitrack/modelo.js';
import { textoEstable } from '../../../js/unitrack/data-model.js';

export const copia = v => JSON.parse(JSON.stringify(v));

export function estadoRico() {
  const prog = (c, p, passed, plan, extra = {}) => ({ c, p, at: 1700000000000, name: 'Pensum ' + c, origen: '', passed, plan, conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null, ...extra });
  return {
    v: 2,
    settings: { name: 'Ana Prueba', university: 'UNPHU', career: 'Arquitectura', lib: { c: 'arq', p: 'pen-arq-1' }, ob: 1, tutVisto: 1, defaultPeriodId: 'per1', weekStart: 1, hour12: true, idx: null, idxCr: 0, passMin: 70, account: { id: 'loc1', email: 'ana@example.com', createdAt: 1700000000000 } },
    periods: [{ id: 'per1', name: '2026-3', start: '2026-09-01', end: '2026-12-15' }, { id: 'per0', name: '2026-2', start: '2026-05-01', end: '2026-08-15' }],
    subjects: [
      { id: 's1', periodId: 'per1', name: 'Diseño I', code: 'ARQ-101', section: '01', prof: 'Prof. A', room: 'A-1', credits: 4, color: '#1d5fd6', mode: 'presencial',
        sessions: [{ id: 'h1', day: 1, start: 480, end: 600, room: 'A-1' }, { id: 'h2', day: 3, start: 480, end: 600, room: 'A-1' }], grades: [80, null, null, null], lit: '', att: { '2026-09-02': 'p', '2026-09-09': 'a' }, attH: {}, attLim: 25 },
      { id: 's2', periodId: 'per1', name: 'Historia', code: 'ARQ-102', section: '02', prof: '', room: '', credits: 3, color: '#0f9d94', mode: 'virtual',
        sessions: [], grades: [null, null, null, null], lit: '', att: {}, attH: {}, attLim: 0 },
    ],
    activities: [{ id: 'a1', periodId: 'per1', subjectId: 's1', name: 'Entrega 1', date: '2026-10-05', type: 'tarea', done: false }, { id: 'a2', periodId: 'per1', subjectId: 's2', name: 'Lectura', date: '2026-10-07', type: 'tarea', done: true }],
    acad: [{ id: 'c1', name: 'Parcial personal', date: '2026-11-01' }],
    pensum: { name: 'Arquitectura', lib: { c: 'arq', p: 'pen-arq-1' }, subjects: [{ code: 'ARQ-101', name: 'Diseño I', cr: 4 }, { code: 'ARQ-102', name: 'Historia', cr: 3 }], passed: ['ARQ-101'], plan: ['ARQ-102'], conv: [], fail: [], lit: {}, off: {}, eq: {}, meta: null },
    pensumHist: [{ id: 'ph1', at: 1700000000001, reason: 'cambio', name: 'Anterior', cr: 7, passed: 1, total: 2, snap: { name: 'Anterior', subjects: [{ code: 'X-1', name: 'X', cr: 3 }], passed: [] } }],
    progreso: {
      'arq|pen-arq-1': prog('arq', 'pen-arq-1', ['ARQ-101'], ['ARQ-102']),
      'med|pen-med-1': prog('med', 'pen-med-1', ['MED-101', 'MED-102'], []),
    },
    progresoMig: { v: 1, at: 1700000000002, claves: ['med|pen-med-1'] },
    trash: [{ id: 'x1', kind: 'subject', at: 1 }],
    currentPeriodId: 'per1',
    updatedAt: 1700000005000,
    study: { log: [{ date: '2026-09-01', min: 25, sub: '' }, { date: '2026-09-02', min: 50, sub: 's1' }, { date: '2026-10-03', min: 25, sub: '' }], goalH: 10, f: 25, s: 5, l: 15, cyc: 4 },
    comp: { subs: [], f: { avoid: [], from: 0, to: 0, keep: 1, term: 0, base: 0, extra: 5 } },
  };
}

/* Nube falsa con revisiones: escribir(ruta, datos, revEsperada) solo funciona si la revisión actual es la esperada (como una transacción). */
export function crearNubeFalsa() {
  const docs = new Map();
  let seq = 0;
  const nube = {
    docs, lecturas: 0, escrituras: 0, caida: false, fallarEn: null,
    entrada: (d, ruta) => ({ datos: copia(d.datos), rev: d.rev, borrado: d.borrado, actualizadoEn: d.actualizadoEn, dispositivo: d.dispositivo, ruta }),
    async leerCambios(marca) {
      if (nube.caida) throw new Error('sin conexión');
      nube.lecturas++;
      const cambios = new Map();
      docs.forEach((d, ruta) => { if (d.seq > marca) cambios.set(ruta, nube.entrada(d, ruta)); });
      return { cambios, marca: seq };
    },
    async leerRutas(rutas) {
      if (nube.caida) throw new Error('sin conexión');
      return new Map(rutas.map(r => [r, docs.has(r) ? nube.entrada(docs.get(r), r) : null]));
    },
    async escribir(ruta, datos, revEsperada, extra = {}) {
      if (nube.caida) throw new Error('sin conexión');
      if (nube.fallarEn && nube.fallarEn(ruta)) throw new Error('error simulado en ' + ruta);
      const cur = docs.get(ruta);
      if ((cur ? cur.rev : 0) !== (revEsperada || 0)) return { ok: false, conflictoRev: true };
      seq++;
      nube.escrituras++;
      docs.set(ruta, { datos: datos === null ? null : copia(datos), rev: (cur ? cur.rev : 0) + 1, borrado: datos === null, actualizadoEn: seq, dispositivo: extra.dispositivo || '', seq });
      return { ok: true, rev: (cur ? cur.rev : 0) + 1, actualizadoEn: seq };
    },
    /* Escribe «como otro dispositivo» sin pasar por el motor (para armar escenarios). */
    async ponerDirecto(ruta, datos) { const cur = docs.get(ruta); return nube.escribir(ruta, datos, cur ? cur.rev : 0, { dispositivo: 'x' }); },
    vivos() { return [...docs.entries()].filter(([, d]) => !d.borrado).map(([r, d]) => [r, d.datos]); },
  };
  return nube;
}

let reloj = 1700000010000;
export const avanzar = () => ++reloj;

/* Dispositivo simulado: tiene su propio S, su sombra y su motor; comparte la nube. */
export function crearDispositivo(nube, id, S0, opciones = {}) {
  const dispo = { id, S: copia(S0 || estadoRico()), respaldos: [], backend: crearBackendMemoria() };
  dispo.sombra = crearSombra({ uid: 'u1', backend: dispo.backend });
  dispo.local = adaptadorLocal({ leerEstado: () => dispo.S, aplicarEstado: async x => { dispo.S = copia(x); } });
  dispo.motor = crearMotor({ sombra: dispo.sombra, nube, local: dispo.local, dispositivo: id, ahora: avanzar, respaldar: async e => { dispo.respaldos.push(e); }, ...opciones });
  dispo.editar = fn => { fn(dispo.S); dispo.S.updatedAt = avanzar(); };
  dispo.sync = o => dispo.motor.sincronizar(o);
  dispo.registros = () => aRegistros(dispo.S).registros;
  return dispo;
}

/* Parte sincronizable de un S, en forma canónica (para comparar dos dispositivos). */
export function proyeccion(S) {
  const { registros } = aRegistros(S);
  return textoEstable([...registros.entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1)));
}
export { aEstado, aRegistros };
