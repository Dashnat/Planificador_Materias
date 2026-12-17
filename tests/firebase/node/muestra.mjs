// Estado de ejemplo con la misma forma que el estado S de la app (ver blank()/normalize() en index.html).
export function estadoMuestra() {
  return {
    v: 2,
    settings: { name: 'Ana Prueba', university: 'UNPHU', career: 'Arquitectura', defaultPeriodId: 'per1', weekStart: 1, hour12: true, idx: null, idxCr: 0, account: { id: 'loc1', email: 'ana@example.com', createdAt: 1700000000000 } },
    periods: [{ id: 'per1', name: '2026-3', start: '2026-09-01', end: '2026-12-15' }],
    subjects: [
      { id: 's1', periodId: 'per1', name: 'Diseño I', code: 'ARQ-101', section: '01', prof: 'Prof. A', room: 'A-1', credits: 4, color: '#1d5fd6', mode: 'presencial',
        sessions: [{ id: 'h1', day: 1, start: 480, end: 600, room: 'A-1' }], grades: [80, null, null, null], lit: '', att: { '2026-09-02': 'p', '2026-09-09': 'a' }, attH: {}, attLim: 25 },
      { id: 's2', periodId: 'per1', name: 'Historia', code: 'ARQ-102', section: '02', prof: '', room: '', credits: 3, color: '#0f9d94', mode: 'virtual',
        sessions: [], grades: [null, null, null, null], lit: '', att: {}, attH: {}, attLim: 0 },
    ],
    activities: [{ id: 'a1', periodId: 'per1', subjectId: 's1', name: 'Entrega 1', date: '2026-10-05', type: 'tarea', done: false }],
    acad: [{ id: 'c1', name: 'Parcial personal', date: '2026-11-01' }],
    pensum: { name: 'Pensum de prueba', subjects: [{ code: 'ARQ-101', name: 'Diseño I', cr: 4, ht: 2, hp: 4 }] },
    pensumHist: [{ id: 'ph1', at: 1700000000001, name: 'Anterior' }],
    trash: [{ id: 'x1', kind: 'subject', at: 1 }],
    currentPeriodId: 'per1',
    updatedAt: 1700000005000,
    study: { log: [{ id: 'l1', at: 1, min: 25 }], goalH: 10, f: 25, s: 5, l: 15, cyc: 4 },
    comp: { subs: [], f: { avoid: [], from: 0, to: 0, keep: 1, term: 0, base: 0, extra: 5 } },
  };
}

export const copia = v => JSON.parse(JSON.stringify(v));
