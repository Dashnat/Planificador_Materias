// Pruebas de firestore.rules con el EMULADOR OFICIAL de Firestore (firebase-tools 15.40 + @firebase/rules-unit-testing 6.0 + SDK 13.5.1).
// Ejecutadas con Java 21 (Temurin): 409 pruebas OK entre este archivo y contrato.emulador.test.mjs (ver README.md y docs/FIREBASE-UNITRACK.md §8).
// La MISMA lista de casos (casos.mjs) también corre en la suite normal con un intérprete propio (tests/firebase/node/test_reglas_ejecutadas.mjs);
// si ambos discrepan, manda el emulador. Se ejecutan contra el emulador local (proyecto demo-unitrack): nunca contra Firebase real.
import test, { before, after, beforeEach } from 'node:test';
import { readFileSync } from 'node:fs';
import { initializeTestEnvironment, assertFails, assertSucceeds } from '@firebase/rules-unit-testing';
import { doc, getDoc, setDoc, updateDoc, deleteDoc, getDocs, collection, serverTimestamp, Timestamp, setLogLevel } from 'firebase/firestore';
import { CASOS, ACTORES } from './casos.mjs';

setLogLevel('error');
let env;
before(async () => {
  env = await initializeTestEnvironment({ projectId: 'demo-unitrack', firestore: { rules: readFileSync(process.env.UNITRACK_REGLAS_ALTERNATIVAS || new URL('../../../firestore.rules', import.meta.url), 'utf8'), host: '127.0.0.1', port: 8080 } });
});
after(async () => { if (env) await env.cleanup(); });
beforeEach(async () => { await env.clearFirestore(); });

/* '@ts' → serverTimestamp() (lo que usa UniTrack) · '@fecha0' → una hora puesta por el cliente · en los datos sembrados, '@ts' es una hora fija. */
const conv = (v, sembrando) => {
  if (v === '@ts') return sembrando ? Timestamp.fromMillis(1000) : serverTimestamp();
  if (v === '@fecha0') return Timestamp.fromMillis(0);
  if (Array.isArray(v)) return v.map(x => conv(x, sembrando));
  if (v && typeof v === 'object') { const o = {}; for (const k of Object.keys(v)) o[k] = conv(v[k], sembrando); return o; }
  return v;
};
const baseDe = quien => {
  const a = ACTORES[quien];
  if (!a) return env.unauthenticatedContext().firestore();
  return env.authenticatedContext(a.uid, a.email === undefined ? {} : { email: a.email }).firestore();
};

for (const caso of CASOS) {
  test(`${caso.ok ? 'permite' : 'DENIEGA'} · ${caso.n} [${caso.quien} ${caso.op} ${caso.ruta.length > 60 ? caso.ruta.slice(0, 60) + '…' : caso.ruta}]`, async () => {
    await env.withSecurityRulesDisabled(async ctx => {
      for (const s of caso.siembra || []) await setDoc(doc(ctx.firestore(), s.ruta), conv(s.datos, true));
    });
    const db = baseDe(caso.quien);
    const accion = () => {
      switch (caso.op) {
        case 'get': return getDoc(doc(db, caso.ruta));
        case 'list': return getDocs(collection(db, caso.ruta));
        case 'create': case 'set': return setDoc(doc(db, caso.ruta), conv(caso.datos, false));
        case 'update': return updateDoc(doc(db, caso.ruta), conv(caso.cambios, false));
        case 'delete': return deleteDoc(doc(db, caso.ruta));
        default: throw new Error('operación desconocida: ' + caso.op);
      }
    };
    await (caso.ok ? assertSucceeds(accion()) : assertFails(accion()));
  });
}
