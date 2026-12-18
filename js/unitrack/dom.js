/* UniTrack · piezas de interfaz compartidas por las pantallas de la cuenta (diálogo de acceso y página «Mi cuenta»).
 *
 * Todo texto de personas o del servidor se inserta con textContent (nunca como HTML). Los campos de contraseña llevan el botón
 * «Mostrar/Ocultar» DENTRO de un contenedor flexible junto al campo (no flotando encima con posición absoluta): así el botón nunca tapa el texto
 * ni se sale del campo, sea cual sea el tamaño de la pantalla, de la letra o de la etiqueta.
 */

export function h(tag, props, ...hijos) {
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

/* Un campo con etiqueta, control y mensaje de error. `prefijo` evita ids repetidos entre pantallas (diálogo y página). */
export function campo({ id, etiqueta, tipo = 'text', autocompletar, max, ayuda, requerido = true, alternar, prefijo = 'cu-', valor }) {
  const base = prefijo + id;
  const input = h('input', { id: base, name: id, type: tipo, autocomplete: autocompletar, maxlength: max, required: requerido, 'aria-describedby': base + '-e', spellcheck: tipo === 'email' || tipo === 'password' ? 'false' : null, autocapitalize: tipo === 'email' ? 'off' : null, inputmode: tipo === 'email' ? 'email' : null });
  if (valor) input.value = valor;
  const error = h('p', { class: 'err cu-err', id: base + '-e', role: 'alert', hidden: true });
  const ctl = h('div', { class: 'cu-ctl' }, input);
  const fila = h('div', { class: 'cu-campo' }, h('label', { for: base }, etiqueta, ayuda ? h('small', { class: 'muted', text: ayuda }) : null), ctl);
  if (alternar) {
    const ojo = h('button', { type: 'button', class: 'cu-ojo', 'aria-pressed': 'false', 'aria-label': 'Mostrar contraseña', 'aria-controls': base, text: 'Mostrar', onclick: () => {
      const ver = input.type === 'password';
      input.type = ver ? 'text' : 'password';
      ojo.setAttribute('aria-pressed', String(ver));
      ojo.setAttribute('aria-label', ver ? 'Ocultar contraseña' : 'Mostrar contraseña');
      ojo.textContent = ver ? 'Ocultar' : 'Mostrar';
    } });
    ctl.append(ojo);
    fila.classList.add('cu-conojo');
  }
  fila.append(error);
  return { fila, input, error };
}

export function mostrarErrores(campos, errores) {
  let primero = null;
  for (const [k, c] of Object.entries(campos)) {
    const msg = errores[k] || '';
    c.error.textContent = msg;
    c.error.hidden = !msg;
    if (c.input) c.input.setAttribute('aria-invalid', msg ? 'true' : 'false');
    if (msg && !primero && c.input) primero = c.input;
  }
  if (primero) primero.focus();
}

export function ponerAviso(el, msg, tipo) {
  el.textContent = msg || '';
  el.hidden = !msg;
  el.className = 'cu-aviso ' + (tipo === 'ok' ? 'cu-ok' : 'err');
  el.setAttribute('role', tipo === 'ok' ? 'status' : 'alert');
}

export const avisoGeneral = id => h('p', { class: 'cu-aviso err', id: id || 'cu-general', role: 'alert', hidden: true });

/* Medidor de fuerza de la contraseña (4 barras). */
export function medidorDeFuerza() {
  return h('div', { class: 'cu-fuerza', 'data-n': '0', 'aria-hidden': 'true' }, h('i'), h('i'), h('i'), h('i'));
}
