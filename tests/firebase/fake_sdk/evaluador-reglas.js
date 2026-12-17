/* Intérprete MÍNIMO del lenguaje de reglas de Cloud Firestore, para probar firestore.rules sin emulador.
 *
 * ⚠ NO es el emulador oficial ni el motor real de Firebase. Lee el texto REAL de firestore.rules y lo ejecuta con la semántica documentada de
 * los operadores y métodos que esas reglas usan (match anidados, comodines {x} y {x=**}, funciones, &&, ||, !, ==, !=, comparaciones, in, is,
 * keys().hasOnly/hasAll/hasAny, size(), matches(), lower(), request.auth/time/resource, resource). Lo que no soporta lo declara con un error
 * («no soportado») en vez de adivinar. Sirve para detectar errores de lógica de las reglas y de compatibilidad con los datos que escribe el
 * cliente; NO sustituye la prueba en el emulador (tests/firebase/rules/) ni el Simulador de reglas de Firebase Console.
 *
 * Semántica de errores (como en Firebase): un error al evaluar una condición hace que ESA condición no permita nada; con && y || un operando
 * decisivo (false en &&, true en ||) gana aunque el otro falle.
 */

export class Ts { constructor(ms) { this.ms = ms; } }
class RSet { constructor(items) { this.items = items.slice(); } }
class ReglaError extends Error {}
const fallo = m => { throw new ReglaError(m); };

const esMapa = v => v !== null && typeof v === 'object' && !Array.isArray(v) && !(v instanceof Ts) && !(v instanceof RSet);

function igual(a, b) {
  if (a instanceof Ts || b instanceof Ts) return a instanceof Ts && b instanceof Ts && a.ms === b.ms;
  if (Array.isArray(a) || Array.isArray(b)) return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((x, i) => igual(x, b[i]));
  if (esMapa(a) || esMapa(b)) {
    if (!(esMapa(a) && esMapa(b))) return false;
    const ka = Object.keys(a), kb = Object.keys(b);
    return ka.length === kb.length && ka.every(k => Object.prototype.hasOwnProperty.call(b, k) && igual(a[k], b[k]));
  }
  return a === b;
}

/* ---------- léxico ---------- */
function tokenizar(src) {
  const t = [];
  let i = 0;
  while (i < src.length) {
    const c = src[i];
    if (/\s/.test(c)) { i++; continue; }
    if (c === '/' && src[i + 1] === '/') { while (i < src.length && src[i] !== '\n') i++; continue; }
    if (/[0-9]/.test(c)) { let j = i; while (/[0-9]/.test(src[j] || '')) j++; if (src[j] === '.' && /[0-9]/.test(src[j + 1] || '')) { j++; while (/[0-9]/.test(src[j] || '')) j++; } t.push({ k: 'num', v: Number(src.slice(i, j)) }); i = j; continue; }
    if (/[A-Za-z_]/.test(c)) { let j = i; while (/[A-Za-z0-9_]/.test(src[j] || '')) j++; t.push({ k: 'id', v: src.slice(i, j) }); i = j; continue; }
    if (c === "'" || c === '"') {
      let j = i + 1, s = '';
      while (j < src.length && src[j] !== c) { if (src[j] === '\\') { j++; s += src[j]; } else s += src[j]; j++; }
      if (src[j] !== c) fallo('cadena sin cerrar');
      t.push({ k: 'str', v: s }); i = j + 1; continue;
    }
    const dos = src.slice(i, i + 2);
    if (['==', '!=', '<=', '>=', '&&', '||'].includes(dos)) { t.push({ k: 'op', v: dos }); i += 2; continue; }
    if ('()[]{},.:;?!<>+-*/%='.includes(c)) { t.push({ k: 'op', v: c }); i++; continue; }
    fallo('carácter no reconocido: ' + c);
  }
  return t;
}

/* ---------- sintaxis ---------- */
class Parser {
  constructor(tokens) { this.t = tokens; this.p = 0; }
  peek(o = 0) { return this.t[this.p + o]; }
  es(v, o = 0) { const x = this.peek(o); return !!x && x.v === v && x.k !== 'str'; }
  sig() { return this.t[this.p++]; }
  esperar(v) { if (!this.es(v)) fallo('se esperaba «' + v + '» y llegó «' + (this.peek() ? this.peek().v : 'fin') + '»'); return this.sig(); }
  ident() { const x = this.sig(); if (!x || x.k !== 'id') fallo('se esperaba un identificador'); return x.v; }

  parseArchivo() {
    this.esperar('rules_version'); this.esperar('='); const v = this.sig(); this.esperar(';');
    if (!v || v.k !== 'str') fallo('rules_version inválido');
    this.esperar('service'); this.esperar('cloud'); this.esperar('.'); this.esperar('firestore');
    this.esperar('{');
    const b = this.parseBloque();
    this.esperar('}');
    if (this.p !== this.t.length) fallo('texto sobrante tras el servicio');
    return { version: v.v, ...b };
  }

  parseBloque() {
    const matches = [], funciones = [], allows = [];
    while (this.peek() && !this.es('}')) {
      const x = this.peek();
      if (x.k === 'id' && x.v === 'match') matches.push(this.parseMatch());
      else if (x.k === 'id' && x.v === 'function') funciones.push(this.parseFuncion());
      else if (x.k === 'id' && x.v === 'allow') allows.push(this.parseAllow());
      else fallo('instrucción no reconocida: ' + x.v);
    }
    return { matches, funciones, allows };
  }

  parseMatch() {
    this.esperar('match');
    const segs = [];
    while (this.es('/')) {
      this.sig();
      if (this.es('{')) {
        this.sig(); const n = this.ident(); let rest = false;
        if (this.es('=')) { this.sig(); this.esperar('*'); this.esperar('*'); rest = true; }
        this.esperar('}');
        segs.push(rest ? { rest: n } : { var: n });
      } else segs.push({ lit: this.ident() });
    }
    if (!segs.length) fallo('match sin ruta');
    this.esperar('{');
    const b = this.parseBloque();
    this.esperar('}');
    return { segs, ...b };
  }

  parseFuncion() {
    this.esperar('function'); const nombre = this.ident(); this.esperar('(');
    const params = [];
    while (!this.es(')')) { params.push(this.ident()); if (this.es(',')) this.sig(); }
    this.esperar(')'); this.esperar('{');
    if (!this.es('return')) fallo('solo se admiten funciones con «return» (no «let»)');
    this.sig();
    const cuerpo = this.parseExpr();
    this.esperar(';'); this.esperar('}');
    return { nombre, params, cuerpo };
  }

  parseAllow() {
    this.esperar('allow');
    const metodos = [this.ident()];
    while (this.es(',')) { this.sig(); metodos.push(this.ident()); }
    for (const m of metodos) if (!['get', 'list', 'read', 'create', 'update', 'delete', 'write'].includes(m)) fallo('método de regla desconocido: ' + m);
    let cond = { t: 'lit', v: true };
    if (this.es(':')) { this.sig(); this.esperar('if'); cond = this.parseExpr(); }
    this.esperar(';');
    return { metodos, cond };
  }

  parseExpr() { return this.parseTernario(); }
  parseTernario() {
    const c = this.parseO();
    if (this.es('?')) { this.sig(); const a = this.parseTernario(); this.esperar(':'); const b = this.parseTernario(); return { t: 'cond', c, a, b }; }
    return c;
  }
  parseO() { let l = this.parseY(); while (this.es('||')) { this.sig(); l = { t: 'bin', op: '||', l, r: this.parseY() }; } return l; }
  parseY() { let l = this.parseIgual(); while (this.es('&&')) { this.sig(); l = { t: 'bin', op: '&&', l, r: this.parseIgual() }; } return l; }
  parseIgual() { let l = this.parseRel(); while (this.es('==') || this.es('!=')) { const op = this.sig().v; l = { t: 'bin', op, l, r: this.parseRel() }; } return l; }
  parseRel() {
    let l = this.parseSuma();
    for (;;) {
      const x = this.peek();
      if (x && x.k === 'op' && ['<', '<=', '>', '>='].includes(x.v)) { this.sig(); l = { t: 'bin', op: x.v, l, r: this.parseSuma() }; }
      else if (x && x.k === 'id' && x.v === 'in') { this.sig(); l = { t: 'bin', op: 'in', l, r: this.parseSuma() }; }
      else if (x && x.k === 'id' && x.v === 'is') { this.sig(); l = { t: 'is', e: l, ty: this.ident() }; }
      else return l;
    }
  }
  parseSuma() { let l = this.parseMul(); while (this.es('+') || this.es('-')) { const op = this.sig().v; l = { t: 'bin', op, l, r: this.parseMul() }; } return l; }
  parseMul() { let l = this.parseUnario(); while (this.es('*') || this.es('/') || this.es('%')) { const op = this.sig().v; l = { t: 'bin', op, l, r: this.parseUnario() }; } return l; }
  parseUnario() {
    if (this.es('!')) { this.sig(); return { t: 'un', op: '!', e: this.parseUnario() }; }
    if (this.es('-')) { this.sig(); return { t: 'un', op: '-', e: this.parseUnario() }; }
    return this.parsePostfijo();
  }
  parsePostfijo() {
    let e = this.parsePrimario();
    for (;;) {
      if (this.es('.')) { this.sig(); e = { t: 'mem', e, n: this.ident() }; }
      else if (this.es('[')) { this.sig(); const i = this.parseExpr(); this.esperar(']'); e = { t: 'idx', e, i }; }
      else if (this.es('(')) {
        this.sig(); const args = [];
        while (!this.es(')')) { args.push(this.parseExpr()); if (this.es(',')) this.sig(); else break; }
        this.esperar(')'); e = { t: 'call', f: e, args };
      } else return e;
    }
  }
  parsePrimario() {
    const x = this.sig();
    if (!x) fallo('expresión incompleta');
    if (x.k === 'num' || x.k === 'str') return { t: 'lit', v: x.v };
    if (x.k === 'id') {
      if (x.v === 'true') return { t: 'lit', v: true };
      if (x.v === 'false') return { t: 'lit', v: false };
      if (x.v === 'null') return { t: 'lit', v: null };
      return { t: 'id', n: x.v };
    }
    if (x.v === '(') { const e = this.parseExpr(); this.esperar(')'); return e; }
    if (x.v === '[') {
      const el = [];
      while (!this.es(']')) { el.push(this.parseExpr()); if (this.es(',')) this.sig(); else break; }
      this.esperar(']'); return { t: 'list', el };
    }
    fallo('símbolo inesperado: ' + x.v);
  }
}

export function analizarReglas(texto) { return new Parser(tokenizar(texto)).parseArchivo(); }

/* ---------- evaluación ---------- */
function bool(v) { if (typeof v !== 'boolean') fallo('se esperaba un booleano'); return v; }

function comparar(op, a, b) {
  let x, y;
  if (typeof a === 'number' && typeof b === 'number') { x = a; y = b; }
  else if (typeof a === 'string' && typeof b === 'string') { x = a; y = b; }
  else if (a instanceof Ts && b instanceof Ts) { x = a.ms; y = b.ms; }
  else fallo('comparación entre tipos distintos');
  return op === '<' ? x < y : op === '<=' ? x <= y : op === '>' ? x > y : x >= y;
}

function tipoEs(v, ty) {
  switch (ty) {
    case 'string': return typeof v === 'string';
    case 'bool': return typeof v === 'boolean';
    case 'int': return typeof v === 'number' && Number.isInteger(v);
    case 'float': return typeof v === 'number' && !Number.isInteger(v);
    case 'number': return typeof v === 'number';
    case 'map': return esMapa(v);
    case 'list': return Array.isArray(v);
    case 'timestamp': return v instanceof Ts;
    case 'null': return v === null;
    default: return fallo('tipo no soportado: ' + ty);
  }
}

function metodo(v, n, a) {
  if (esMapa(v)) {
    if (n === 'keys') return new RSet(Object.keys(v));
    if (n === 'size') return Object.keys(v).length;
  } else if (v instanceof RSet) {
    const lista = x => { if (x instanceof RSet) return x.items; if (Array.isArray(x)) return x; return fallo('se esperaba una lista'); };
    if (n === 'hasOnly') return v.items.every(x => lista(a[0]).some(y => igual(x, y)));
    if (n === 'hasAll') return lista(a[0]).every(y => v.items.some(x => igual(x, y)));
    if (n === 'hasAny') return lista(a[0]).some(y => v.items.some(x => igual(x, y)));
    if (n === 'size') return v.items.length;
  } else if (typeof v === 'string') {
    if (n === 'size') return v.length;
    if (n === 'lower') return v.toLowerCase();
    if (n === 'upper') return v.toUpperCase();
    if (n === 'matches') { if (typeof a[0] !== 'string') fallo('matches necesita texto'); return new RegExp('^(?:' + a[0] + ')$').test(v); }
  } else if (Array.isArray(v)) {
    if (n === 'size') return v.length;
    if (n === 'hasAll') return a[0].every(y => v.some(x => igual(x, y)));
    if (n === 'hasAny') return a[0].some(y => v.some(x => igual(x, y)));
    if (n === 'hasOnly') return v.every(x => a[0].some(y => igual(x, y)));
  } else if (v instanceof Ts) {
    if (n === 'toMillis') return v.ms;
  }
  return fallo('método no soportado: ' + n);
}

function ev(n, ctx) {
  switch (n.t) {
    case 'lit': return n.v;
    case 'id': if (Object.prototype.hasOwnProperty.call(ctx.vars, n.n)) return ctx.vars[n.n]; return fallo('variable no definida: ' + n.n);
    case 'list': return n.el.map(e => ev(e, ctx));
    case 'cond': return bool(ev(n.c, ctx)) ? ev(n.a, ctx) : ev(n.b, ctx);
    case 'un': { const v = ev(n.e, ctx); if (n.op === '!') return !bool(v); if (typeof v !== 'number') fallo('número esperado'); return -v; }
    case 'is': return tipoEs(ev(n.e, ctx), n.ty);
    case 'mem': {
      const o = ev(n.e, ctx);
      if (esMapa(o) && Object.prototype.hasOwnProperty.call(o, n.n)) return o[n.n];
      return fallo('campo inexistente: ' + n.n);
    }
    case 'idx': {
      const o = ev(n.e, ctx), i = ev(n.i, ctx);
      if (esMapa(o) && typeof i === 'string' && Object.prototype.hasOwnProperty.call(o, i)) return o[i];
      if (Array.isArray(o) && Number.isInteger(i) && i >= 0 && i < o.length) return o[i];
      return fallo('índice inválido');
    }
    case 'call': {
      if (n.f.t === 'mem') return metodo(ev(n.f.e, ctx), n.f.n, n.args.map(a => ev(a, ctx)));
      if (n.f.t === 'id') {
        const fn = ctx.fns[n.f.n];
        if (!fn) return fallo('función no soportada o no definida: ' + n.f.n);
        if (fn.params.length !== n.args.length) fallo('número de argumentos incorrecto en ' + fn.nombre);
        if (ctx.prof > 20) fallo('recursión excesiva');
        const vars = {};
        for (const g of ['request', 'resource', 'database']) if (g in ctx.vars) vars[g] = ctx.vars[g];
        for (const v of fn.visibles) if (v in ctx.vars) vars[v] = ctx.vars[v]; // alcance léxico: solo los comodines del match donde se definió
        fn.params.forEach((p, i) => { vars[p] = ev(n.args[i], ctx); });
        return ev(fn.cuerpo, { vars, fns: ctx.fns, prof: ctx.prof + 1 });
      }
      return fallo('llamada no soportada');
    }
    case 'bin': return binario(n, ctx);
    default: return fallo('nodo desconocido');
  }
}

function binario(n, ctx) {
  if (n.op === '&&' || n.op === '||') {
    const dec = n.op === '||'; // valor decisivo
    let a, b, ea, eb;
    try { a = bool(ev(n.l, ctx)); } catch (e) { ea = e; }
    if (!ea && a === dec) return dec;
    try { b = bool(ev(n.r, ctx)); } catch (e) { eb = e; }
    if (!eb && b === dec) return dec;
    if (ea || eb) throw ea || eb;
    return !dec;
  }
  const l = ev(n.l, ctx), r = ev(n.r, ctx);
  switch (n.op) {
    case '==': return igual(l, r);
    case '!=': return !igual(l, r);
    case '<': case '<=': case '>': case '>=': return comparar(n.op, l, r);
    case 'in':
      if (Array.isArray(r)) return r.some(x => igual(x, l));
      if (r instanceof RSet) return r.items.some(x => igual(x, l));
      if (esMapa(r)) { if (typeof l !== 'string') fallo('clave de mapa inválida'); return Object.prototype.hasOwnProperty.call(r, l); }
      return fallo('«in» necesita lista, conjunto o mapa');
    case '+': if (typeof l === 'number' && typeof r === 'number') return l + r; if (typeof l === 'string' && typeof r === 'string') return l + r; return fallo('suma inválida');
    case '-': case '*': case '/': case '%': {
      if (typeof l !== 'number' || typeof r !== 'number') fallo('aritmética con no números');
      return n.op === '-' ? l - r : n.op === '*' ? l * r : n.op === '/' ? l / r : l % r;
    }
    default: return fallo('operador no soportado: ' + n.op);
  }
}

/* ---------- coincidencia de rutas ---------- */
function casar(patron, ruta) {
  const b = {};
  let i = 0;
  for (let k = 0; k < patron.length; k++) {
    const s = patron[k];
    if (s.rest) { if (ruta.length - i < 1) return null; b[s.rest] = ruta.slice(i).join('/'); return k === patron.length - 1 ? b : null; }
    if (i >= ruta.length) return null;
    if (s.lit !== undefined) { if (ruta[i] !== s.lit) return null; }
    else b[s.var] = ruta[i];
    i++;
  }
  return i === ruta.length ? b : null;
}

const METODOS = { get: ['get'], list: ['list'], read: ['get', 'list'], create: ['create'], update: ['update'], delete: ['delete'], write: ['create', 'update', 'delete'] };
export const COMODIN_DOC = '\u0000doc'; // documento ficticio para evaluar consultas (list) sobre una colección

/* Devuelve un evaluador: evaluar({op, ruta:[...], auth, existente, nuevo, ahora}) → {permitido, detalle}.
 *  op: get | list | create | update | delete.  ruta: segmentos del documento (en un list, los de la colección).
 *  auth: null o {uid, token:{email,...}}.  existente: datos del documento antes (null si no existe).  nuevo: datos que quedarían (create/update).
 *  Los timestamps van como Ts. ahora: milisegundos de request.time. */
export function crearEvaluador(texto) {
  const arbol = analizarReglas(texto);
  return {
    arbol,
    evaluar({ op, ruta, auth = null, existente = null, nuevo, ahora = 0 }) {
      const doc = op === 'list' ? [...ruta, COMODIN_DOC] : ruta;
      const completa = ['databases', '(default)', 'documents', ...doc];
      const request = { auth, time: new Ts(ahora), method: op, path: '/' + completa.join('/') };
      if (nuevo !== undefined && nuevo !== null) request.resource = { data: nuevo };
      const resource = existente === null ? null : { data: existente, id: ruta[ruta.length - 1] };
      const detalle = [];
      let permitido = false;

      const visitar = (nodo, prefijo, fnsPadre, visiblesPadre) => {
        for (const m of nodo.matches) {
          const patron = [...prefijo, ...m.segs];
          const visibles = [...visiblesPadre, ...m.segs.map(s => s.var || s.rest).filter(Boolean)];
          const fns = { ...fnsPadre };
          for (const f of m.funciones) fns[f.nombre] = { ...f, visibles };
          const b = casar(patron, completa);
          if (b) {
            for (const a of m.allows) {
              if (!a.metodos.some(x => METODOS[x].includes(op))) continue;
              const vars = { ...b, request, resource, database: b.database };
              let r;
              try { r = bool(ev(a.cond, { vars, fns, prof: 0 })); } catch (e) { if (!(e instanceof ReglaError)) throw e; r = false; detalle.push('error: ' + e.message); continue; }
              detalle.push((r ? 'permite' : 'no permite') + ' [' + a.metodos.join(',') + '] en /' + patron.map(s => s.lit || '{' + (s.var || s.rest) + '}').join('/'));
              if (r) permitido = true;
            }
          }
          visitar(m, patron, fns, visibles);
        }
      };
      const raiz = { matches: arbol.matches };
      const fnsRaiz = {};
      for (const f of arbol.funciones) fnsRaiz[f.nombre] = { ...f, visibles: [] };
      visitar(raiz, [], fnsRaiz, []);
      return { permitido, detalle };
    },
  };
}

/* Convierte datos del cliente a valores de reglas: serverTimestamp (marca) y Date/Timestamp → Ts. */
export function aValoresDeRegla(v, ahora, esMarca) {
  if (esMarca(v)) return new Ts(ahora);
  if (v instanceof Date) return new Ts(v.getTime());
  if (Array.isArray(v)) return v.map(x => aValoresDeRegla(x, ahora, esMarca));
  if (v && typeof v === 'object') {
    if (v instanceof Ts) return v;
    if (typeof v.toMillis === 'function') return new Ts(v.toMillis());
    const o = {};
    for (const k of Object.keys(v)) o[k] = aValoresDeRegla(v[k], ahora, esMarca);
    return o;
  }
  return v;
}
