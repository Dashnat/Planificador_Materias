// Pruebas del intérprete de reglas (tests/firebase/fake_sdk/evaluador-reglas.js) con reglas pequeñas y conocidas.
// Si el intérprete se equivocara, las pruebas de firestore.rules que dependen de él darían falsa seguridad: por eso se prueba aparte.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { crearEvaluador, analizarReglas, Ts } from '../fake_sdk/evaluador-reglas.js';

const envolver = cuerpo => `rules_version = '2';\nservice cloud.firestore {\n match /databases/{database}/documents {\n${cuerpo}\n }\n}`;
const ev = (reglas, datos) => crearEvaluador(envolver(reglas)).evaluar(datos);
const ok = (reglas, datos) => assert.equal(ev(reglas, datos).permitido, true, JSON.stringify(ev(reglas, datos).detalle));
const no = (reglas, datos) => assert.equal(ev(reglas, datos).permitido, false);
const ana = { uid: 'ana', token: { email: 'Ana@X.com' } };

test('el archivo real firestore.rules se analiza sin errores', () => {
  const a = analizarReglas(readFileSync(new URL('../../../firestore.rules', import.meta.url), 'utf8'));
  assert.equal(a.version, '2');
  assert.equal(a.matches.length, 1);
});

test('por defecto todo está denegado y «if true» permite', () => {
  no('', { op: 'get', ruta: ['a', 'b'] });
  ok('match /a/{x} { allow get: if true; }', { op: 'get', ruta: ['a', 'b'] });
  no('match /a/{x} { allow get: if true; }', { op: 'get', ruta: ['z', 'b'] });
  no('match /a/{x} { allow get: if true; }', { op: 'create', ruta: ['a', 'b'], nuevo: {} });
});

test('métodos: read = get+list, write = create+update+delete', () => {
  const r = 'match /a/{x} { allow read: if true; allow write: if false; }';
  ok(r, { op: 'get', ruta: ['a', '1'] }); ok(r, { op: 'list', ruta: ['a'] });
  no(r, { op: 'create', ruta: ['a', '1'], nuevo: {} }); no(r, { op: 'delete', ruta: ['a', '1'] });
});

test('comodines: {x} una sola parte, {x=**} recursivo, y se enlazan a variables', () => {
  const r = 'match /u/{uid} { allow get: if uid == "ana"; match /s/{id} { allow get: if uid == "ana" && id == "k"; } } match /r/{p=**} { allow get: if p == "a/b/c"; }';
  ok(r, { op: 'get', ruta: ['u', 'ana'] }); no(r, { op: 'get', ruta: ['u', 'beto'] });
  ok(r, { op: 'get', ruta: ['u', 'ana', 's', 'k'] }); no(r, { op: 'get', ruta: ['u', 'ana', 's', 'otro'] });
  ok(r, { op: 'get', ruta: ['r', 'a', 'b', 'c'] }); no(r, { op: 'get', ruta: ['r', 'a', 'b'] });
  no(r, { op: 'get', ruta: ['u', 'ana', 'x', 'k', 'z'] });
});

test('list se evalúa sobre la colección (documento ficticio)', () => {
  const r = 'match /u/{uid} { allow list: if false; match /s/{id} { allow list: if uid == request.auth.uid; } }';
  no(r, { op: 'list', ruta: ['u'], auth: ana });
  ok(r, { op: 'list', ruta: ['u', 'ana', 's'], auth: ana });
  no(r, { op: 'list', ruta: ['u', 'beto', 's'], auth: ana });
});

test('las reglas se combinan con O: basta una que permita', () => {
  ok('match /a/{x} { allow get: if false; } match /{d=**} { allow get: if true; }', { op: 'get', ruta: ['a', '1'] });
});

test('operadores lógicos, comparaciones, in, is y precedencia', () => {
  const t = c => ok(`match /a/{x} { allow get: if ${c}; }`, { op: 'get', ruta: ['a', '1'] });
  const f = c => no(`match /a/{x} { allow get: if ${c}; }`, { op: 'get', ruta: ['a', '1'] });
  t('1 + 2 * 3 == 7'); t('!(1 > 2) && (2 >= 2 || false)'); t("'a' in ['a', 'b']"); f("'c' in ['a', 'b']");
  t('1 is int'); f('1.5 is int'); t('1.5 is float'); t("'x' is string"); f('1 is string'); t('[1] is list'); t('true is bool'); t('null == null');
  t("'abc'.size() == 3"); t("'Ab'.lower() == 'ab'"); t("'a-b_1'.matches('^[A-Za-z0-9_-]{1,5}$')"); f("'a/b'.matches('^[A-Za-z0-9_-]{1,5}$')"); f("'abcdefg'.matches('^[a-z]{1,5}$')");
  t('true ? true : false'); f('false ? true : false'); t('1 < 2 == true');
});

test('keys(): hasOnly / hasAll / hasAny sobre mapas', () => {
  const r = c => `match /a/{x} { allow create: if ${c}; }`;
  const d = { op: 'create', ruta: ['a', '1'], nuevo: { a: 1, b: 2 } };
  ok(r("request.resource.data.keys().hasOnly(['a', 'b', 'c'])"), d); no(r("request.resource.data.keys().hasOnly(['a'])"), d);
  ok(r("request.resource.data.keys().hasAll(['a', 'b'])"), d); no(r("request.resource.data.keys().hasAll(['a', 'z'])"), d);
  ok(r("request.resource.data.keys().hasAny(['z', 'b'])"), d); no(r("request.resource.data.keys().hasAny(['z'])"), d);
  ok(r("'a' in request.resource.data"), d); no(r("'z' in request.resource.data"), d); ok(r('request.resource.data.size() == 2'), d);
});

test('errores: un campo inexistente o un tipo incorrecto deniega esa condición; && y || se comportan como en Firebase', () => {
  const r = c => `match /a/{x} { allow get: if ${c}; }`;
  const d = { op: 'get', ruta: ['a', '1'], auth: null };
  no(r('request.auth.uid == "ana"'), d);                 // auth es null → error → denegado
  no(r('request.resource.data.a == 1'), d);              // no hay request.resource en un get
  no(r('1 < "a"'), d);                                   // tipos distintos
  no(r('"a" || false'), d);                              // no booleano
  ok(r('request.auth != null || true'), d);              // true decide aunque la otra mitad falle
  ok(r('true || request.auth.uid == "x"'), d);
  ok(r('request.auth.uid == "x" || true'), d);
  no(r('false && request.auth.uid == "x" || false'), d);
  no(r('request.auth.uid == "x" && true'), d);
  no(r("exists('x')"), d);                               // función integrada no soportada → denegado, no adivinado
});

test('funciones: argumentos, alcance léxico (no ven comodines de un match interior) y recursión acotada', () => {
  const r = 'function dueno(u) { return request.auth != null && request.auth.uid == u; } function malo() { return uid == "ana"; } match /u/{uid} { allow get: if dueno(uid); allow list: if malo(); }';
  ok(r, { op: 'get', ruta: ['u', 'ana'], auth: ana }); no(r, { op: 'get', ruta: ['u', 'ana'], auth: { uid: 'x', token: {} } });
  no(r, { op: 'list', ruta: ['u'], auth: ana });         // «malo» (definida arriba) no puede ver `uid`
  const r2 = 'match /u/{uid} { function bien() { return uid == "ana"; } allow get: if bien(); }';
  ok(r2, { op: 'get', ruta: ['u', 'ana'] });
  no('function r() { return r(); } match /a/{x} { allow get: if r(); }', { op: 'get', ruta: ['a', '1'] });
});

test('timestamps: request.time, serverTimestamp (Ts) y comparaciones', () => {
  const r = 'match /a/{x} { allow create: if request.resource.data.t == request.time; allow update: if request.resource.data.t > resource.data.t; }';
  ok(r, { op: 'create', ruta: ['a', '1'], nuevo: { t: new Ts(500) }, ahora: 500 });
  no(r, { op: 'create', ruta: ['a', '1'], nuevo: { t: new Ts(499) }, ahora: 500 });
  no(r, { op: 'create', ruta: ['a', '1'], nuevo: { t: 500 }, ahora: 500 });
  ok(r, { op: 'update', ruta: ['a', '1'], existente: { t: new Ts(1) }, nuevo: { t: new Ts(2) } });
  no(r, { op: 'update', ruta: ['a', '1'], existente: { t: new Ts(2) }, nuevo: { t: new Ts(2) } });
});

test('resource es null al crear: leer resource.data deniega', () => {
  no('match /a/{x} { allow create: if resource.data.a == 1; }', { op: 'create', ruta: ['a', '1'], nuevo: { a: 1 }, existente: null });
  ok('match /a/{x} { allow update: if resource.data.a == 1; }', { op: 'update', ruta: ['a', '1'], nuevo: { a: 2 }, existente: { a: 1 } });
});

test('errores de sintaxis se reportan (no se ignoran)', () => {
  assert.throws(() => analizarReglas('rules_version = "2"; service cloud.firestore { match /a/{x} { allow get: if ; } }'));
  assert.throws(() => analizarReglas('rules_version = "2"; service cloud.firestore { match /a/{x} { function f() { let y = 1; return y; } } }'));
  assert.throws(() => analizarReglas('rules_version = "2"; service cloud.firestore { match /a/{x} { allow tomar: if true; } }'));
  assert.throws(() => analizarReglas('service cloud.firestore { }'));
});
