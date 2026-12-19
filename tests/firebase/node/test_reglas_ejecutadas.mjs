// firestore.rules EJECUTADAS con el intérprete propio (tests/firebase/fake_sdk/evaluador-reglas.js) sobre la lista común de casos
// (tests/firebase/rules/casos.mjs). ⚠ No es el emulador oficial: es una verificación local de la lógica de las reglas; la prueba de referencia
// sigue siendo el emulador (tests/firebase/rules/) y el Simulador de reglas de Firebase Console.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { crearEvaluador, Ts } from '../fake_sdk/evaluador-reglas.js';
import { CASOS, ACTORES, COLECCIONES, INSTITUCIONALES } from '../rules/casos.mjs';

const TEXTO = readFileSync(new URL('../../../firestore.rules', import.meta.url), 'utf8');
const AHORA = 5000, ANTES = 1000;

const conv = (v, t) => {
  if (v === '@ts') return new Ts(t);
  if (v === '@fecha0') return new Ts(0);
  if (Array.isArray(v)) return v.map(x => conv(x, t));
  if (v && typeof v === 'object') { const o = {}; for (const k of Object.keys(v)) o[k] = conv(v[k], t); return o; }
  return v;
};

function ejecutar(ev, caso) {
  const almacen = new Map();
  for (const s of caso.siembra || []) almacen.set(s.ruta, conv(s.datos, ANTES));
  const actor = ACTORES[caso.quien];
  const auth = actor ? { uid: actor.uid, token: actor.email === undefined ? {} : { email: actor.email } } : null;
  const existente = caso.op === 'list' ? null : (almacen.has(caso.ruta) ? almacen.get(caso.ruta) : null);
  let op = caso.op, nuevo;
  if (op === 'set') { op = existente ? 'update' : 'create'; nuevo = conv(caso.datos, AHORA); }
  else if (op === 'create') nuevo = conv(caso.datos, AHORA);
  else if (op === 'update') nuevo = { ...existente, ...conv(caso.cambios, AHORA) };
  return ev.evaluar({ op, ruta: caso.ruta.split('/'), auth, existente, nuevo, ahora: AHORA });
}

const EV = crearEvaluador(TEXTO);

test('la lista de casos es amplia y tiene casos de aceptación y de rechazo', () => {
  assert.ok(CASOS.length >= 300, 'casos: ' + CASOS.length);
  assert.ok(CASOS.filter(c => c.ok).length >= 80 && CASOS.filter(c => !c.ok).length >= 200);
  const nombres = CASOS.map(c => c.n + '|' + c.quien + '|' + c.op + '|' + c.ruta);
  assert.equal(new Set(nombres).size, nombres.length, 'hay casos duplicados');
  for (const col of COLECCIONES) assert.ok(CASOS.some(c => c.ruta.includes('/' + col + '/') && c.ok), col);
  for (const col of INSTITUCIONALES) assert.ok(CASOS.some(c => c.ruta.startsWith(col + '/') && c.ok), col);
});

test('TODOS los casos de seguridad dan el resultado esperado con las reglas reales', () => {
  const malos = [];
  for (const caso of CASOS) {
    const r = ejecutar(EV, caso);
    if (r.permitido !== caso.ok) malos.push(`${caso.ok ? 'debía PERMITIR' : 'debía DENEGAR'}: ${caso.n} [${caso.quien} ${caso.op} ${caso.ruta}] → ${r.detalle.join(' / ')}`);
  }
  assert.deepEqual(malos, [], '\n' + malos.join('\n'));
});

/* Las pruebas deben ser sensibles: si se debilita una regla, alguna tiene que fallar. */
const MUTACIONES = [
  ['el dueño ya no se comprueba en los registros', t => t.replace('allow get, list: if isOwner(uid) && collAllowed();', 'allow get, list: if signedIn() && collAllowed();')],
  ['escritura de registros abierta a cualquiera con sesión', t => t.replace(/allow create: if isOwner\(uid\)\n\s+&& collAllowed\(\)/, 'allow create: if signedIn()\n          && collAllowed()')],
  ['la actualización de registros abierta a cualquiera con sesión', t => t.replace(/allow update: if isOwner\(uid\)\n\s+&& collAllowed\(\)/, 'allow update: if signedIn()\n          && collAllowed()')],
  ['«comparar y cambiar» deja de comprobarse al actualizar', t => t.replace('&& revUpdate(request.resource.data, resource.data)', '')],
  ['la revisión inicial deja de comprobarse al crear', t => t.replace('&& revCreate(request.resource.data)', '')],
  ['se acepta cualquier id', t => t.replace('&& idValid(docId)', '')],
  ['se acepta cualquier colección', t => t.replace('function collAllowed() {\n          return coll in', 'function collAllowed() {\n          return true || coll in')],
  ['el sobre ya no es validado', t => t.replace('envelopeValid(request.resource.data, docId)', 'true')],
  ['el perfil admite cualquier campo', t => t.replace(/&& profileKeysAllowed\(request\.resource\.data\)/g, '')],
  ['el correo del perfil ya no se comprueba', t => t.replace('&& emailMatchesToken(d)', '')],
  ['updatedAt ya no debe ser la hora del servidor', t => t.replace(/d\.updatedAt == request\.time/g, 'true')],
  ['createdAt ya puede cambiar', t => t.replace('&& request.resource.data.createdAt == resource.data.createdAt', '')],
  ['cualquiera con sesión lee perfiles', t => t.replace('allow get: if isOwner(uid);', 'allow get: if signedIn();')],
  ['se pueden listar perfiles', t => t.replace('allow list: if false;\n\n      allow create', 'allow list: if signedIn();\n\n      allow create')],
  ['los datos institucionales se pueden escribir', t => t.replace('match /pensums/{docId=**} {\n      allow get, list: if signedIn();\n      allow create, update, delete: if false;', 'match /pensums/{docId=**} {\n      allow get, list: if signedIn();\n      allow create, update, delete: if signedIn();')],
  ['los datos institucionales se leen sin sesión', t => t.replace('match /institutionalCalendar/{docId=**} {\n      allow get, list: if signedIn();', 'match /institutionalCalendar/{docId=**} {\n      allow get, list: if true;')],
  ['la regla final deja de negar', t => t.replace('allow read, write: if false;', 'allow read, write: if request.auth != null;')],
  ['isOwner siempre verdadero', t => t.replace('return signedIn() && request.auth.uid == uid;', 'return true;')],
  ['cualquiera borra perfiles', t => t.replace('allow delete: if isOwner(uid);\n\n      // ----------', 'allow delete: if signedIn();\n\n      // ----------')],
];

for (const [nombre, mutar] of MUTACIONES) {
  test(`sensibilidad: con la regla debilitada («${nombre}») alguna prueba falla`, () => {
    const mutado = mutar(TEXTO);
    assert.notEqual(mutado, TEXTO, 'la mutación no cambió el texto: el patrón ya no coincide con firestore.rules');
    const ev = crearEvaluador(mutado);
    const fallos = CASOS.filter(c => ejecutar(ev, c).permitido !== c.ok);
    assert.ok(fallos.length > 0, 'ninguna prueba detectó el debilitamiento');
  });
}
