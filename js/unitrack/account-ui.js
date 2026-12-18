/* UniTrack · diálogo de acceso: iniciar sesión, crear cuenta y recuperar la contraseña.
 *
 * Qué NO hace este archivo (a propósito): ya no muestra la «sesión activa» ni administra la cuenta. Eso vive en la página «Mi cuenta»
 * (index.html + cuenta-pagina.js), de modo que el estudiante tiene UN solo lugar para su perfil y su cuenta.
 *
 * Usa los componentes y colores de la app (.btn, <dialog>, variables CSS); solo añade clases «cu-». La contraseña no se guarda en ningún
 * sitio: se lee del campo, se envía a Firebase Authentication y el campo se vacía.
 *
 * Al terminar bien un registro o un inicio de sesión se avisa a la app con puente.alAutenticar(info) para que continúe (pedir carrera y
 * pensum, o seguir donde estaba). El nombre y el correo que la persona escribió o que ya tiene la cuenta se pasan en `info`: la app no vuelve a
 * pedirlos.
 */
import { LIMITES } from './config.js';
import { mensajeDeError } from './auth-errors.js';
import { fortalezaDeClave, validarInicio, validarRecuperacion, validarRegistro } from './validators.js';
import { avisoGeneral, campo, h, medidorDeFuerza, mostrarErrores, ponerAviso } from './dom.js';

const TITULOS = { entrar: 'Iniciar sesión', registro: 'Crear cuenta', recuperar: 'Recuperar contraseña' };

export function crearInterfaz({ sesion, puente }) {
  const dlg = () => document.getElementById('dCuenta');
  let vista = 'entrar';
  let ocupado = false;
  let mensajeOk = '';

  /* Ejecuta una acción con indicador de carga y sin envíos dobles. */
  async function conCarga(boton, textoCargando, aviso, accion) {
    if (ocupado) return;
    ocupado = true;
    const original = boton.textContent;
    boton.disabled = true; boton.setAttribute('aria-busy', 'true'); boton.textContent = textoCargando;
    dlg().querySelectorAll('input,button.cu-sec,button.cu-ojo').forEach(x => { x.dataset.estabaDeshabilitado = x.disabled ? '1' : ''; x.disabled = true; });
    ponerAviso(aviso, '', 'err');
    try { await accion(); }
    catch (e) { ponerAviso(aviso, e && e.code === 'validacion' ? e.message : mensajeDeError(e), 'err'); }
    finally {
      ocupado = false;
      if (boton.isConnected) {
        boton.disabled = false; boton.removeAttribute('aria-busy'); boton.textContent = original;
        dlg().querySelectorAll('input,button.cu-sec,button.cu-ojo').forEach(x => { x.disabled = x.dataset.estabaDeshabilitado === '1'; });
      }
    }
  }

  const enlace = (texto, destino) => h('button', { type: 'button', class: 'cu-enlace cu-sec', text: texto, onclick: () => { mensajeOk = ''; ir(destino); } });
  const cerrar = () => { const d = dlg(); if (d && d.open) d.close(); };
  const nota = () => h('p', { class: 'hint cu-nota' }, 'UniTrack es una herramienta independiente de estudiantes: no es una aplicación oficial de la UNPHU. ', h('b', { text: 'No uses aquí tu clave de UNPHUSIST ni de UNPHU Virtual' }), '; esta cuenta es solo de UniTrack.');

  /* ---------- vistas ---------- */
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
        const r = await sesion.entrar({ correo: v.valores.correo, clave });
        cerrar();
        if (puente.alAutenticar) puente.alAutenticar({ tipo: 'entrada', nombre: (r.usuario && r.usuario.displayName) || '', email: (r.usuario && r.usuario.email) || v.valores.correo, uid: r.usuario && r.usuario.uid, perfil: r.perfil || null });
      });
    } }, ok, h('p', { class: 'hint', text: 'Entra con el correo y la contraseña de tu cuenta UniTrack.' }), c.correo.fila, c.clave.fila, aviso, h('div', { class: 'cu-acciones' }, boton), h('div', { class: 'cu-enlaces' }, enlace('¿Olvidaste tu contraseña?', 'recuperar'), enlace('Crear cuenta', 'registro'), h('button', { type: 'button', class: 'cu-enlace cu-sec', text: 'Cancelar', onclick: cerrar })));
    return [form, nota()];
  }

  function vRegistro() {
    const previo = puente.perfil ? puente.perfil() : {};
    const c = {
      nombre: campo({ id: 'nombre', etiqueta: 'Nombre completo', autocompletar: 'name', max: LIMITES.nombreMax, valor: previo.name || '' }),
      correo: campo({ id: 'correo', etiqueta: 'Correo', tipo: 'email', autocompletar: 'email', max: LIMITES.correoMax, valor: previo.email || '' }),
      clave: campo({ id: 'clave', etiqueta: 'Contraseña', tipo: 'password', autocompletar: 'new-password', max: LIMITES.claveMax, ayuda: ' mínimo ' + LIMITES.claveMin + ' caracteres, con letras y números', alternar: true }),
      confirmar: campo({ id: 'confirmar', etiqueta: 'Repite la contraseña', tipo: 'password', autocompletar: 'new-password', max: LIMITES.claveMax, alternar: true }),
    };
    const fuerza = medidorDeFuerza();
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
        const r = await sesion.registrar({ nombre: v.valores.nombre, correo: v.valores.correo, clave, confirmar: clave, acepta: true });
        cerrar();
        // el nombre y el correo que la persona escribió se usan tal cual: la app no los vuelve a pedir
        if (puente.alAutenticar) puente.alAutenticar({ tipo: 'registro', nombre: v.valores.nombre, email: v.valores.correo, uid: r.usuario && r.usuario.uid, perfil: r.perfil || null });
      });
    } },
      h('p', { class: 'hint', text: 'Crea tu cuenta con tu nombre y tu correo. Después te preguntaremos tu carrera y tu pensum.' }),
      c.nombre.fila, c.correo.fila, c.clave.fila, fuerza, c.confirmar.fila,
      h('div', { class: 'cu-campo' }, h('label', { class: 'chk', for: 'cu-acepta' }, acepta, h('span', { text: 'Entiendo que UniTrack es independiente de la UNPHU y que no debo usar aquí mis credenciales de UNPHUSIST o UNPHU Virtual.' })), errAcepta),
      aviso, h('div', { class: 'cu-acciones' }, boton), h('div', { class: 'cu-enlaces' }, enlace('Ya tengo cuenta', 'entrar'), h('button', { type: 'button', class: 'cu-enlace cu-sec', text: 'Cancelar', onclick: cerrar })));
    return [form, nota()];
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

  const VISTAS = { entrar: vEntrar, registro: vRegistro, recuperar: vRecuperar };

  /* ---------- diálogo ---------- */
  function pintarDialogo() {
    const d = dlg();
    if (!d) return;
    const v = VISTAS[vista] ? vista : 'entrar';
    const cuerpo = h('div', { class: 'dlg-b cu-cuerpo' }, ...VISTAS[v]());
    d.replaceChildren(h('div', { class: 'dlg cu-dlg' }, h('div', { class: 'dlg-h' }, h('h2', { id: 'cu-titulo', text: TITULOS[v] }), h('button', { type: 'button', class: 'x', 'aria-label': 'Cerrar', text: '×', onclick: () => d.close() })), cuerpo));
    d.setAttribute('aria-labelledby', 'cu-titulo');
    const primero = cuerpo.querySelector('input:not([type=checkbox])') || cuerpo.querySelector('button');
    if (primero && d.open) primero.focus();
  }

  function ir(v) { vista = v; pintarDialogo(); }

  /* Abre el diálogo en «entrar», «registro» o «recuperar». Quien ya tiene sesión va directo a «Mi cuenta». */
  function abrir(v) {
    const d = dlg();
    if (!d) return;
    const s = sesion.instantanea();
    if (s.usuario && (!v || v === 'entrar' || v === 'registro')) { if (puente.irAMiCuenta) puente.irAMiCuenta(); return; }
    vista = v && VISTAS[v] ? v : 'entrar';
    mensajeOk = '';
    pintarDialogo();
    if (!d.open) d.showModal();
    // se prepara la conexión sin bloquear la pantalla (el SDK se descarga solo si hace falta)
    sesion.conectar().catch(() => {});
  }

  /* Acciones de los botones con data-cu (las delega index.html). */
  async function accion(nombre) {
    if (nombre === 'abrir') return abrir();
    if (nombre === 'registro' || nombre === 'entrar' || nombre === 'recuperar') return abrir(nombre);
    if (nombre === 'reintentar') { try { await sesion.conectar(); } catch (e) { puente.toast(mensajeDeError(e)); } return; }
    if (nombre === 'salir') { try { await sesion.salir(); puente.toast('Sesión cerrada. Tus datos siguen en este dispositivo.'); } catch (e) { puente.toast(mensajeDeError(e)); } }
  }

  return { abrir, accion, irA: ir };
}
