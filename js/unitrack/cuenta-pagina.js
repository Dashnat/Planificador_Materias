/* UniTrack · parte de «Mi cuenta» que depende de la nube: acceso, seguridad y administración de la cuenta.
 *
 * La página «Mi cuenta» (index.html) muestra siempre el perfil local (nombre, foto, carrera, pensum). Este módulo pinta, dentro de ella:
 *   - sin sesión: una invitación OPCIONAL a crear una cuenta o iniciar sesión (sin prometer sincronización que no existe);
 *   - con sesión: «Seguridad» (estado de la sesión, cambiar contraseña, recuperarla) y «Administrar cuenta» (cerrar sesión, que NO borra nada,
 *     y eliminar la cuenta, una acción aparte con advertencias y confirmación).
 * Las contraseñas se leen del campo, se envían a Firebase Authentication y el campo se vacía: UniTrack nunca las guarda.
 */
import { LIMITES } from './config.js';
import { mensajeDeError } from './auth-errors.js';
import { fortalezaDeClave, validarCambioClave, validarEliminacion } from './validators.js';
import { ESTADOS } from './session.js';
import { avisoGeneral, campo, h, medidorDeFuerza, mostrarErrores, ponerAviso } from './dom.js';

export function crearPaginaCuenta({ sesion, puente, ui }) {
  let host = null;
  let firma = '';
  let panel = '';          // '', 'clave' o 'eliminar': qué panel está abierto
  let ocupado = false;
  let mensajeFinal = null; // {texto, tipo}: «cuenta eliminada»; se conserva hasta que se muestra en el bloque sin sesión (aunque haya repintados antes)
  let mensajeClave = null; // {texto, tipo}: «contraseña actualizada»; se muestra una sola vez en «Seguridad»

  const firmaDe = s => [s.estado, s.usuario && s.usuario.uid, s.usuario && s.usuario.displayName, s.perfilPendiente, s.servicioListo].join('|');

  async function conCarga(boton, textoCargando, aviso, accion) {
    if (ocupado) return;
    ocupado = true;
    const original = boton.textContent;
    boton.disabled = true; boton.setAttribute('aria-busy', 'true'); boton.textContent = textoCargando;
    ponerAviso(aviso, '', 'err');
    try { await accion(); }
    catch (e) { ponerAviso(aviso, e && e.code === 'validacion' ? e.message : mensajeDeError(e), 'err'); }
    finally {
      ocupado = false;
      if (boton.isConnected) { boton.disabled = false; boton.removeAttribute('aria-busy'); boton.textContent = original; }
    }
  }

  const boton = (texto, clase, onclick, extra) => h('button', { type: 'button', class: 'btn ' + (clase || ''), text: texto, onclick, ...(extra || {}) });

  /* ---------- sin sesión ---------- */
  function bloqueSinSesion() {
    const m = mensajeFinal; // se queda visible (también si la página se repinta) hasta que la persona empiece otra acción
    return h('section', { class: 'card cu-pg', 'aria-labelledby': 'cu-h-acceso' },
      h('h2', { id: 'cu-h-acceso', text: 'Cuenta UniTrack' }),
      h('p', { class: 'd', text: 'Opcional. UniTrack funciona igual sin cuenta.' }),
      m ? h('p', { class: 'cu-aviso ' + (m.tipo === 'ok' ? 'cu-ok' : 'err'), id: 'cu-mensaje-final', role: m.tipo === 'ok' ? 'status' : 'alert', text: m.texto }) : null,
      h('p', { class: 'cu-estado', role: 'status' }, h('b', { text: 'Sin cuenta' }), h('br'), 'Tus datos están guardados solo en este dispositivo.'),
      h('ul', { class: 'cu-lista' },
        h('li', { text: 'Si creas una cuenta usaremos tu nombre y tu carrera actuales: no se borra ni se cambia nada de lo que ya tienes.' }),
        h('li', { text: 'Crear una cuenta no sube ni sincroniza tus datos. Tus materias, notas y horario siguen solo en este dispositivo.' })),
      h('div', { class: 'bar', style: 'margin:12px 0 0' }, boton('Crear cuenta', 'pri', () => { mensajeFinal = null; ui.abrir('registro'); }, { 'data-cu': 'registro' }), boton('Iniciar sesión', '', () => { mensajeFinal = null; ui.abrir('entrar'); }, { 'data-cu': 'entrar' })));
  }

  function bloqueSinServicio() {
    return h('section', { class: 'card cu-pg', 'aria-labelledby': 'cu-h-acceso' },
      h('h2', { id: 'cu-h-acceso', text: 'Cuenta UniTrack' }),
      h('p', { class: 'cu-estado', role: 'status' }, h('b', { text: 'Cuenta no disponible ahora' }), h('br'), 'No se pudo conectar tu cuenta (¿sin conexión?). UniTrack sigue funcionando en este dispositivo con todos tus datos.'),
      h('div', { class: 'bar', style: 'margin:12px 0 0' }, boton('Reintentar', '', () => ui.accion('reintentar'), { 'data-cu': 'reintentar' })));
  }

  /* ---------- seguridad ---------- */
  function formClave() {
    const c = {
      actual: campo({ id: 'actual', prefijo: 'cp-', etiqueta: 'Contraseña actual', tipo: 'password', autocompletar: 'current-password', max: LIMITES.claveMax, alternar: true }),
      nueva: campo({ id: 'nueva', prefijo: 'cp-', etiqueta: 'Contraseña nueva', tipo: 'password', autocompletar: 'new-password', max: LIMITES.claveMax, ayuda: ' mínimo ' + LIMITES.claveMin + ' caracteres, con letras y números', alternar: true }),
      confirmar: campo({ id: 'confirmar', prefijo: 'cp-', etiqueta: 'Repite la contraseña nueva', tipo: 'password', autocompletar: 'new-password', max: LIMITES.claveMax, alternar: true }),
    };
    const fuerza = medidorDeFuerza();
    c.nueva.input.addEventListener('input', () => fuerza.setAttribute('data-n', String(fortalezaDeClave(c.nueva.input.value))));
    const aviso = avisoGeneral('cp-general');
    const guardar = h('button', { type: 'submit', class: 'btn pri', text: 'Guardar contraseña' });
    return h('form', { class: 'cu-form cu-panel', id: 'cp-form', novalidate: true, 'aria-label': 'Cambiar contraseña', onsubmit: ev => {
      ev.preventDefault();
      const v = validarCambioClave({ actual: c.actual.input.value, nueva: c.nueva.input.value, confirmar: c.confirmar.input.value });
      mostrarErrores(c, v.errores);
      if (!v.ok) return;
      conCarga(guardar, 'Guardando…', aviso, async () => {
        const datos = { actual: v.valores.actual, nueva: v.valores.nueva, confirmar: v.valores.nueva };
        try { await sesion.cambiarClave(datos); }
        catch (e) {
          if (e && e.code === 'clave-incorrecta') { mostrarErrores(c, { actual: e.message }); return; }
          throw e;
        }
        c.actual.input.value = ''; c.nueva.input.value = ''; c.confirmar.input.value = '';
        panel = '';
        mensajeClave = { texto: 'Contraseña actualizada. La próxima vez inicia sesión con la nueva.', tipo: 'ok' };
        puente.toast('Contraseña actualizada.');
        pintarAhora();
      });
    } },
      h('p', { class: 'hint', text: 'Por seguridad te pedimos tu contraseña actual. Si no la recuerdas, usa «Enviar enlace para restablecerla».' }),
      c.actual.fila, c.nueva.fila, fuerza, c.confirmar.fila, aviso,
      h('div', { class: 'cu-acciones' }, guardar, h('button', { type: 'button', class: 'btn', text: 'Cancelar', onclick: () => { panel = ''; pintarAhora(); } })));
  }

  function bloqueSeguridad(s) {
    if (mensajeFinal && mensajeFinal.uid !== s.usuario.uid) mensajeFinal = null; // otra cuenta inició sesión: el aviso ya no corresponde
    const estadoTxt = s.estado === ESTADOS.CARGANDO ? 'Conectando tu cuenta…' : s.perfilPendiente ? 'Sesión activa (perfil pendiente en la nube)' : 'Sesión activa';
    const aviso = h('p', { class: 'cu-aviso', role: 'status', hidden: true });
    if (mensajeClave) ponerAviso(aviso, mensajeClave.texto, mensajeClave.tipo);
    mensajeClave = null;
    const rec = boton('Enviar enlace para restablecerla', '', () => conCarga(rec, 'Enviando…', aviso, async () => {
      await sesion.recuperarPropia();
      ponerAviso(aviso, 'Te enviamos un mensaje a ' + s.usuario.email + ' para elegir una contraseña nueva. Revisa también la carpeta de correo no deseado.', 'ok');
    }), { id: 'cp-recuperar' });
    return h('section', { class: 'card cu-pg', 'aria-labelledby': 'cu-h-seg' },
      h('h2', { id: 'cu-h-seg', text: 'Seguridad' }),
      h('p', { class: 'd', text: 'Tu contraseña la guarda Firebase Authentication; UniTrack nunca la guarda ni la ve.' }),
      h('dl', { class: 'info' }, h('dt', { text: 'Estado de la sesión' }), h('dd', { id: 'cu-estado-sesion', text: estadoTxt }), h('dt', { text: 'Correo de acceso' }), h('dd', { text: s.usuario.email }), h('dt', { text: 'Inicio de sesión' }), h('dd', { text: 'Correo y contraseña' })),
      s.aviso ? h('p', { class: 'cu-aviso', role: 'status', text: s.aviso }) : null,
      aviso,
      panel === 'clave' ? formClave() : h('div', { class: 'bar', style: 'margin:12px 0 0' }, boton('Cambiar contraseña', '', () => { panel = 'clave'; mensajeFinal = null; pintarAhora(); }, { id: 'cp-abrir', 'aria-expanded': 'false' }), rec));
  }

  /* ---------- administrar la cuenta ---------- */
  function formEliminar(s) {
    const clave = campo({ id: 'clave', prefijo: 'ce-', etiqueta: 'Tu contraseña', tipo: 'password', autocompletar: 'current-password', max: LIMITES.claveMax, alternar: true });
    const confirma = h('input', { type: 'checkbox', id: 'ce-confirma', name: 'confirma', 'aria-describedby': 'ce-confirma-e' });
    const errConfirma = h('p', { class: 'err cu-err', id: 'ce-confirma-e', role: 'alert', hidden: true });
    const aviso = avisoGeneral('ce-general');
    const eliminar = h('button', { type: 'submit', class: 'btn danger', text: 'Sí, eliminar mi cuenta' });
    const uidActual = s.usuario.uid;
    return h('form', { class: 'cu-form cu-panel cu-peligro', id: 'ce-form', novalidate: true, 'aria-label': 'Eliminar cuenta', onsubmit: ev => {
      ev.preventDefault();
      const v = validarEliminacion({ clave: clave.input.value, confirma: confirma.checked });
      mostrarErrores({ clave, confirma: { error: errConfirma, input: confirma } }, v.errores);
      if (!v.ok) return;
      conCarga(eliminar, 'Eliminando…', aviso, async () => {
        try { await sesion.eliminarCuenta({ clave: v.valores.clave }); }
        catch (e) {
          if (e && e.code === 'clave-incorrecta') { mostrarErrores({ clave }, { clave: e.message }); return; }
          throw e;
        }
        clave.input.value = '';
        panel = '';
        mensajeFinal = { texto: 'Tu cuenta se eliminó. Tus datos de este dispositivo (materias, notas, horario…) siguen intactos y puedes seguir usando UniTrack sin cuenta.', tipo: 'ok', uid: uidActual };
        if (puente.alCuentaEliminada) puente.alCuentaEliminada();
        puente.toast('Cuenta eliminada. Tus datos locales siguen en este dispositivo.');
        pintarAhora();
      });
    } },
      h('p', { class: 'cu-aviso err', role: 'note', text: 'Esta acción no se puede deshacer.' }),
      h('p', { text: 'Se eliminará de forma permanente:' }),
      h('ul', { class: 'cu-lista' }, h('li', { text: 'tu cuenta de acceso (' + s.usuario.email + '): ya no podrás iniciar sesión con ella;' }), h('li', { text: 'tu perfil y cualquier información tuya guardada en la nube.' })),
      h('p', { text: 'NO se elimina lo que tienes en este dispositivo (materias, notas, horario, tareas, pensum, respaldos): seguirá aquí y podrás usarlo sin cuenta. Si quieres borrarlo, usa «Borrar todos los datos» en Configuración.' }),
      h('p', { class: 'hint', text: 'Si no se puede borrar toda tu información de la nube, la cuenta NO se elimina y te lo diremos; nunca se deja a medias sin avisar.' }),
      clave.fila,
      h('div', { class: 'cu-campo' }, h('label', { class: 'chk', for: 'ce-confirma' }, confirma, h('span', { text: 'Entiendo que se eliminará mi cuenta de UniTrack y que no se puede deshacer.' })), errConfirma),
      aviso,
      h('div', { class: 'cu-acciones' }, eliminar, h('button', { type: 'button', class: 'btn', text: 'Cancelar', onclick: () => { panel = ''; pintarAhora(); } })));
  }

  function bloqueAdministrar(s) {
    const aviso = h('p', { class: 'cu-aviso err', role: 'alert', hidden: true });
    const salir = boton('Cerrar sesión', '', () => conCarga(salir, 'Cerrando…', aviso, async () => {
      await sesion.salir();
      puente.toast('Sesión cerrada. Tus datos siguen en este dispositivo.');
      if (puente.alCerrarSesion) puente.alCerrarSesion();
    }), { id: 'cp-salir' });
    return h('section', { class: 'card cu-pg', 'aria-labelledby': 'cu-h-adm' },
      h('h2', { id: 'cu-h-adm', text: 'Administrar cuenta' }),
      h('div', { class: 'cu-bloque' },
        h('h3', { text: 'Cerrar sesión' }),
        h('p', { class: 'hint', text: 'Termina tu sesión en este dispositivo. Tu cuenta sigue existiendo y tus datos locales no se tocan: puedes volver a entrar cuando quieras.' }),
        salir, aviso),
      h('div', { class: 'cu-bloque cu-zona-peligro' },
        h('h3', { text: 'Eliminar cuenta' }),
        panel === 'eliminar' ? formEliminar(s) : [
          h('p', { class: 'hint', text: 'Es distinto de cerrar sesión: elimina tu cuenta de UniTrack y su información en la nube. No borra los datos de este dispositivo.' }),
          boton('Eliminar mi cuenta…', 'danger', () => { panel = 'eliminar'; mensajeFinal = null; pintarAhora(); }, { id: 'ce-abrir' })]));
  }

  /* ---------- pintado ---------- */
  function contenido(s) {
    // «cuenta eliminada» solo se muestra al quedar sin sesión; durante el instante en que la sesión aún no se ha cerrado se conserva
    if (s.usuario && (s.estado === ESTADOS.LISTO || s.estado === ESTADOS.CARGANDO)) return [bloqueSeguridad(s), bloqueAdministrar(s)];
    if (s.estado === ESTADOS.SIN_SERVICIO) return [bloqueSinServicio()];
    return [bloqueSinSesion()];
  }

  function pintarAhora() {
    if (!host || !host.isConnected) return;
    const s = sesion.instantanea();
    firma = firmaDe(s);
    host.replaceChildren(...contenido(s));
    if (panel) { const f = host.querySelector('form input'); if (f) f.focus(); }
  }

  /* Pinta el bloque dentro de `el` (index.html lo llama cada vez que dibuja «Mi cuenta»). */
  function pintar(el) {
    if (el) host = el;
    panel = '';
    pintarAhora();
  }

  /* Las sesiones cambian solas (entrar, salir, cargar el perfil): se repinta solo si algo visible cambió y no hay una operación en curso. */
  sesion.suscribir(s => { if (host && host.isConnected && !ocupado && firmaDe(s) !== firma) { pintarAhora(); } });

  return { pintar };
}
