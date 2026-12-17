/* UniTrack · pantallas de la cuenta: bienvenida, inicio de sesión, registro, recuperación, sesión activa y tarjeta de Configuración.
 *
 * Usa los componentes y colores que ya tiene la app (.btn, .card, <dialog>, variables CSS); solo añade clases «cu-» para lo nuevo.
 * Todo texto de personas o del servidor se inserta con textContent (nunca como HTML). La contraseña no se guarda en ningún sitio: se lee del
 * campo, se envía a Firebase Authentication y el campo se vacía.
 */
import { LIMITES } from './config.js';
import { mensajeDeError } from './auth-errors.js';
import { fortalezaDeClave, validarInicio, validarRecuperacion, validarRegistro } from './validators.js';
import { ESTADOS } from './session.js';

function h(tag, props, ...hijos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  hijos.flat().forEach(c => { if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c))); });
  return el;
}

const TITULOS = { bienvenida: 'Bienvenido a UniTrack', entrar: 'Iniciar sesión', registro: 'Crear cuenta', recuperar: 'Recuperar contraseña', cuenta: 'Tu cuenta' };

export function crearInterfaz({ sesion, puente }) {
  const dlg = () => document.getElementById('dCuenta');
  let vista = 'bienvenida';
  let ocupado = false;
  let tarjeta = null;
  let mensajeOk = '';

  /* ---------- piezas ---------- */
  function campo({ id, etiqueta, tipo = 'text', autocompletar, max, ayuda, requerido = true, alternar }) {
    const input = h('input', { id: 'cu-' + id, name: id, type: tipo, autocomplete: autocompletar, maxlength: max, required: requerido, 'aria-describedby': 'cu-' + id + '-e', spellcheck: tipo === 'email' || tipo === 'password' ? 'false' : null, autocapitalize: tipo === 'email' ? 'off' : null, inputmode: tipo === 'email' ? 'email' : null });
    const error = h('p', { class: 'err cu-err', id: 'cu-' + id + '-e', role: 'alert', hidden: true });
    const fila = h('div', { class: 'cu-campo' }, h('label', { for: 'cu-' + id }, etiqueta, ayuda ? h('small', { class: 'muted', text: ayuda }) : null), input);
    if (alternar) {
      const ojo = h('button', { type: 'button', class: 'btn sm cu-ojo', 'aria-pressed': 'false', 'aria-label': 'Mostrar contraseña', text: 'Mostrar', onclick: () => {
        const ver = input.type === 'password';
        input.type = ver ? 'text' : 'password';
        ojo.setAttribute('aria-pressed', String(ver));
        ojo.setAttribute('aria-label', ver ? 'Ocultar contraseña' : 'Mostrar contraseña');
        ojo.textContent = ver ? 'Ocultar' : 'Mostrar';
      } });
      fila.append(ojo);
      fila.classList.add('cu-conojo');
    }
    fila.append(error);
    return { fila, input, error };
  }

  const mostrarErrores = (campos, errores) => {
    let primero = null;
    for (const [k, c] of Object.entries(campos)) {
      const msg = errores[k] || '';
      c.error.textContent = msg;
      c.error.hidden = !msg;
      if (c.input) c.input.setAttribute('aria-invalid', msg ? 'true' : 'false');
      if (msg && !primero && c.input) primero = c.input;
    }
    if (primero) primero.focus();
  };

  const avisoGeneral = () => h('p', { class: 'cu-aviso err', id: 'cu-general', role: 'alert', hidden: true });
  const ponerAviso = (el, msg, tipo) => { el.textContent = msg || ''; el.hidden = !msg; el.className = 'cu-aviso ' + (tipo === 'ok' ? 'cu-ok' : 'err'); el.setAttribute('role', tipo === 'ok' ? 'status' : 'alert'); };

  /* Ejecuta una acción con indicador de carga y sin envíos dobles. */
  async function conCarga(boton, textoCargando, aviso, accion) {
    if (ocupado) return;
    ocupado = true;
    const original = boton.textContent;
    boton.disabled = true; boton.setAttribute('aria-busy', 'true'); boton.textContent = textoCargando;
    dlg().querySelectorAll('input,button.cu-sec').forEach(x => { x.dataset.estabaDeshabilitado = x.disabled ? '1' : ''; x.disabled = true; });
    ponerAviso(aviso, '', 'err');
    try { await accion(); }
    catch (e) { ponerAviso(aviso, e && e.code === 'validacion' ? e.message : mensajeDeError(e), 'err'); }
    finally {
      ocupado = false;
      if (boton.isConnected) {
        boton.disabled = false; boton.removeAttribute('aria-busy'); boton.textContent = original;
        dlg().querySelectorAll('input,button.cu-sec').forEach(x => { x.disabled = x.dataset.estabaDeshabilitado === '1'; });
      }
    }
  }

  const enlace = (texto, destino) => h('button', { type: 'button', class: 'cu-enlace cu-sec', text: texto, onclick: () => { mensajeOk = ''; ir(destino); } });
  const nota = () => h('p', { class: 'hint cu-nota' }, 'UniTrack es una herramienta independiente de estudiantes: no es una aplicación oficial de la UNPHU. ', h('b', { text: 'No uses aquí tu clave de UNPHUSIST ni de UNPHU Virtual' }), '; esta cuenta es solo de UniTrack.');

  /* ---------- vistas ---------- */
  function vBienvenida() {
    return [
      h('div', { class: 'cu-marca' }, h('div', { class: 'cu-logo', 'aria-hidden': 'true', text: 'U' }), h('div', {}, h('b', { text: 'UniTrack' }), h('small', { class: 'muted', text: 'Tu vida universitaria, bajo control.' }))),
      h('p', { text: 'Con una cuenta UniTrack podrás, más adelante, guardar tu información en la nube y usarla desde distintos dispositivos.' }),
      h('ul', { class: 'cu-lista' }, h('li', { text: 'Hoy tus datos siguen guardados en este dispositivo, como siempre.' }), h('li', { text: 'La sincronización con la nube se activará más adelante, con tu permiso.' }), h('li', { text: 'Puedes seguir usando UniTrack sin cuenta.' })),
      h('div', { class: 'cu-acciones' }, h('button', { type: 'button', class: 'btn pri cu-sec', text: 'Crear cuenta', onclick: () => ir('registro') }), h('button', { type: 'button', class: 'btn cu-sec', text: 'Iniciar sesión', onclick: () => ir('entrar') }), h('button', { type: 'button', class: 'btn cu-sec', text: 'Continuar sin cuenta', onclick: () => dlg().close() })),
      nota(),
    ];
  }

  function vEntrar() {
    const c = { correo: campo({ id: 'correo', etiqueta: 'Correo', tipo: 'email', autocompletar: 'email', max: LIMITES.correoMax }), clave: campo({ id: 'clave', etiqueta: 'Contraseña', tipo: 'password', autocompletar: 'current-password', max: LIMITES.claveMax, alternar: true }) };
    const aviso = avisoGeneral();
    const ok = mensajeOk ? h('p', { class: 'cu-aviso cu-ok', role: 'status', text: mensajeOk }) : null;
    const boton = h('button', { type: 'submit', class: 'btn pri', text: 'Iniciar sesión' });
    const form = h('form', { novalidate: true, class: 'cu-form', onsubmit: ev => {
      ev.preventDefault();
      const v = validarInicio({ correo: c.correo.input.value, clave: c.clave.input.value });
      mostrarErrores(c, v.errores);
      if (!v.ok) return;
      conCarga(boton, 'Entrando…', aviso, async () => {
        const clave = v.valores.clave;
        c.clave.input.value = '';
        await sesion.entrar({ correo: v.valores.correo, clave });
        mensajeOk = 'Sesión iniciada.'; ir('cuenta');
      });
    } }, ok, c.correo.fila, c.clave.fila, aviso, h('div', { class: 'cu-acciones' }, boton), h('div', { class: 'cu-enlaces' }, enlace('¿Olvidaste tu contraseña?', 'recuperar'), enlace('Crear cuenta', 'registro'), enlace('Volver', 'bienvenida')));
    return [form, nota()];
  }

  function vRegistro() {
    const c = {
      nombre: campo({ id: 'nombre', etiqueta: 'Nombre', autocompletar: 'name', max: LIMITES.nombreMax }),
      correo: campo({ id: 'correo', etiqueta: 'Correo', tipo: 'email', autocompletar: 'email', max: LIMITES.correoMax }),
      clave: campo({ id: 'clave', etiqueta: 'Contraseña', tipo: 'password', autocompletar: 'new-password', max: LIMITES.claveMax, ayuda: ' mínimo ' + LIMITES.claveMin + ' caracteres, con letras y números', alternar: true }),
      confirmar: campo({ id: 'confirmar', etiqueta: 'Repite la contraseña', tipo: 'password', autocompletar: 'new-password', max: LIMITES.claveMax }),
    };
    const fuerza = h('div', { class: 'cu-fuerza', 'data-n': '0', 'aria-hidden': 'true' }, h('i'), h('i'), h('i'), h('i'));
    c.clave.input.addEventListener('input', () => fuerza.setAttribute('data-n', String(fortalezaDeClave(c.clave.input.value))));
    const acepta = h('input', { type: 'checkbox', id: 'cu-acepta', name: 'acepta', 'aria-describedby': 'cu-acepta-e' });
    const errAcepta = h('p', { class: 'err cu-err', id: 'cu-acepta-e', role: 'alert', hidden: true });
    const aviso = avisoGeneral();
    const boton = h('button', { type: 'submit', class: 'btn pri', text: 'Crear cuenta' });
    const form = h('form', { novalidate: true, class: 'cu-form', onsubmit: ev => {
      ev.preventDefault();
      const v = validarRegistro({ nombre: c.nombre.input.value, correo: c.correo.input.value, clave: c.clave.input.value, confirmar: c.confirmar.input.value, acepta: acepta.checked });
      mostrarErrores({ ...c, acepta: { error: errAcepta, input: acepta } }, v.errores);
      if (!v.ok) return;
      conCarga(boton, 'Creando tu cuenta…', aviso, async () => {
        const clave = v.valores.clave;
        c.clave.input.value = ''; c.confirmar.input.value = ''; fuerza.setAttribute('data-n', '0');
        await sesion.registrar({ nombre: v.valores.nombre, correo: v.valores.correo, clave, confirmar: clave, acepta: true });
        mensajeOk = 'Cuenta creada. ¡Bienvenido a UniTrack!'; ir('cuenta');
      });
    } },
      c.nombre.fila, c.correo.fila, c.clave.fila, fuerza, c.confirmar.fila,
      h('div', { class: 'cu-campo' }, h('label', { class: 'chk', for: 'cu-acepta' }, acepta, h('span', { text: 'Entiendo que UniTrack es independiente de la UNPHU y que no debo usar aquí mis credenciales de UNPHUSIST o UNPHU Virtual.' })), errAcepta),
      aviso, h('div', { class: 'cu-acciones' }, boton), h('div', { class: 'cu-enlaces' }, enlace('Ya tengo cuenta', 'entrar'), enlace('Volver', 'bienvenida')));
    return [form];
  }

  function vRecuperar() {
    const c = { correo: campo({ id: 'correo', etiqueta: 'Correo de tu cuenta', tipo: 'email', autocompletar: 'email', max: LIMITES.correoMax }) };
    const aviso = avisoGeneral();
    const boton = h('button', { type: 'submit', class: 'btn pri', text: 'Enviar enlace' });
    const form = h('form', { novalidate: true, class: 'cu-form', onsubmit: ev => {
      ev.preventDefault();
      const v = validarRecuperacion({ correo: c.correo.input.value });
      mostrarErrores(c, v.errores);
      if (!v.ok) return;
      conCarga(boton, 'Enviando…', aviso, async () => {
        await sesion.recuperar({ correo: v.valores.correo });
        // misma respuesta exista o no la cuenta: no se revela qué correos están registrados
        ponerAviso(aviso, 'Si existe una cuenta con ese correo, te enviamos un mensaje para crear una contraseña nueva. Revisa también la carpeta de correo no deseado.', 'ok');
      });
    } }, h('p', { class: 'hint', text: 'Escribe el correo de tu cuenta UniTrack y te enviaremos un enlace para elegir una contraseña nueva.' }), c.correo.fila, aviso, h('div', { class: 'cu-acciones' }, boton), h('div', { class: 'cu-enlaces' }, enlace('Volver a iniciar sesión', 'entrar')));
    return [form];
  }

  function vCuenta() {
    const s = sesion.instantanea();
    if (!s.usuario) return [h('p', { class: 'cu-aviso cu-ok', role: 'status', text: 'Conectando tu cuenta…' })]; // el aviso de sesión llega un instante después de entrar
    const aviso = h('p', { class: 'cu-aviso err', role: 'alert', hidden: true });
    const salir = h('button', { type: 'button', class: 'btn danger', text: 'Cerrar sesión', onclick: () => conCarga(salir, 'Cerrando…', aviso, async () => { await sesion.salir(); mensajeOk = ''; puente.toast('Sesión cerrada. Tus datos siguen en este dispositivo.'); ir('bienvenida'); }) });
    return [
      mensajeOk ? h('p', { class: 'cu-aviso cu-ok', role: 'status', text: mensajeOk }) : null,
      h('dl', { class: 'info' }, h('dt', { text: 'Nombre' }), h('dd', { text: s.usuario.displayName || '—' }), h('dt', { text: 'Correo' }), h('dd', { text: s.usuario.email }), h('dt', { text: 'Estado' }), h('dd', { text: s.estado === ESTADOS.CARGANDO ? 'Cargando tu perfil…' : s.perfilPendiente ? 'Sesión activa (perfil pendiente en la nube)' : 'Sesión activa' })),
      s.aviso ? h('p', { class: 'cu-aviso', role: 'status', text: s.aviso }) : null,
      h('p', { class: 'hint', text: 'La sincronización de tus materias, horarios, tareas y notas con la nube todavía no está activada. Por ahora todo sigue guardado solo en este dispositivo y puedes exportarlo y respaldarlo como siempre.' }),
      aviso, h('div', { class: 'cu-acciones' }, salir),
    ];
  }

  const VISTAS = { bienvenida: vBienvenida, entrar: vEntrar, registro: vRegistro, recuperar: vRecuperar, cuenta: vCuenta };

  /* ---------- diálogo ---------- */
  function pintarDialogo() {
    const d = dlg();
    if (!d) return;
    const v = VISTAS[vista] ? vista : 'bienvenida';
    const cuerpo = h('div', { class: 'dlg-b cu-cuerpo' }, ...VISTAS[v]());
    d.replaceChildren(h('div', { class: 'dlg cu-dlg' }, h('div', { class: 'dlg-h' }, h('h2', { id: 'cu-titulo', text: TITULOS[v] }), h('button', { type: 'button', class: 'x', 'aria-label': 'Cerrar', text: '×', onclick: () => d.close() })), cuerpo));
    d.setAttribute('aria-labelledby', 'cu-titulo');
    const primero = cuerpo.querySelector('input:not([type=checkbox])') || cuerpo.querySelector('button');
    if (primero && d.open) primero.focus();
  }

  function ir(v) { vista = v; pintarDialogo(); }

  function abrir(v) {
    const d = dlg();
    if (!d) return;
    const s = sesion.instantanea();
    vista = v && VISTAS[v] ? v : (s.usuario ? 'cuenta' : 'bienvenida');
    if (s.usuario && (vista === 'entrar' || vista === 'registro' || vista === 'bienvenida')) vista = 'cuenta';
    pintarDialogo();
    if (!d.open) d.showModal();
    // se prepara la conexión sin bloquear la pantalla (el SDK se descarga solo si hace falta)
    sesion.conectar().catch(() => {});
  }

  /* ---------- tarjeta de Configuración ---------- */
  function pintarTarjeta(el) {
    if (el) tarjeta = el;
    if (!tarjeta || !tarjeta.isConnected) return;
    const s = sesion.instantanea();
    const estado = s.estado;
    let titulo, texto, botones;
    if (estado === ESTADOS.LISTO || estado === ESTADOS.CARGANDO) {
      titulo = estado === ESTADOS.CARGANDO ? 'Conectando tu cuenta…' : 'Sesión iniciada';
      texto = (s.usuario.displayName ? s.usuario.displayName + ' · ' : '') + s.usuario.email;
      botones = [h('button', { type: 'button', class: 'btn', 'data-cu': 'abrir', text: 'Administrar cuenta' }), h('button', { type: 'button', class: 'btn danger', 'data-cu': 'salir', text: 'Cerrar sesión' })];
    } else if (estado === ESTADOS.SIN_SERVICIO) {
      titulo = 'Cuenta no disponible ahora';
      texto = 'No se pudo conectar tu cuenta (¿sin conexión?). UniTrack sigue funcionando en este dispositivo con todos tus datos.';
      botones = [h('button', { type: 'button', class: 'btn', 'data-cu': 'reintentar', text: 'Reintentar' })];
    } else {
      titulo = 'Sin sesión';
      texto = 'Tus datos están guardados solo en este dispositivo. Crea una cuenta para prepararte a usarlos desde varios dispositivos; la sincronización se activará más adelante.';
      botones = [h('button', { type: 'button', class: 'btn pri', 'data-cu': 'registro', text: 'Crear cuenta' }), h('button', { type: 'button', class: 'btn', 'data-cu': 'entrar', text: 'Iniciar sesión' })];
    }
    const titulo2 = tarjeta.querySelector('h2') || h('h2', { text: 'Cuenta UniTrack' }); // se conserva el h2 (la pantalla de Configuración le agrega su icono)
    tarjeta.replaceChildren(titulo2, h('p', { class: 'd', text: 'Opcional. UniTrack funciona igual sin cuenta.' }), h('p', { class: 'cu-estado', role: 'status' }, h('b', { text: titulo }), h('br'), texto), h('div', { class: 'bar', style: 'margin:0' }, ...botones));
  }

  sesion.suscribir(() => {
    pintarTarjeta();
    const d = dlg();
    if (d && d.open && !ocupado && (vista === 'cuenta' || vista === 'bienvenida')) pintarDialogo();
  });

  /* Acciones de los botones con data-cu (los delega index.html). */
  async function accion(nombre) {
    if (nombre === 'abrir') return abrir();
    if (nombre === 'registro' || nombre === 'entrar' || nombre === 'recuperar') return abrir(nombre);
    if (nombre === 'reintentar') { try { await sesion.conectar(); } catch (e) { puente.toast(mensajeDeError(e)); } return; }
    if (nombre === 'salir') { try { await sesion.salir(); puente.toast('Sesión cerrada. Tus datos siguen en este dispositivo.'); } catch (e) { puente.toast(mensajeDeError(e)); } }
  }

  return { abrir, accion, pintarTarjeta, irA: ir };
}
