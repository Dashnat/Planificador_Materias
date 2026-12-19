/* UniTrack · ventana «Revisar y decidir» de la sincronización.
 *
 * Cuando dos dispositivos cambiaron lo MISMO de forma distinta (una nota, la asistencia de un día, la carrera que queda activa…), la sincronización no
 * elige por ti: deja el cambio en pausa (ese registro no se envía ni se cambia) y aquí se te muestra qué dice cada lado. Hasta que decidas no se pierde
 * nada. También se pide confirmación aquí cuando un dispositivo parece haber perdido casi todos sus datos (para no vaciar tu cuenta por error).
 *
 * Todo texto viene de conflictos-texto.js y se inserta con textContent (nunca como HTML).
 */
import { h } from './dom.js';

export function crearDecisionesUI({ sincronizador, puente }) {
  let dlg = null;

  const cerrar = () => { if (dlg && dlg.open) dlg.close(); };
  const asegurarDialogo = () => {
    if (dlg && dlg.isConnected) return dlg;
    dlg = h('dialog', { id: 'dSync', class: 'sy-dlg', 'aria-labelledby': 'sy-dlg-t' });
    document.body.append(dlg);
    return dlg;
  };

  function vistaConfirmacion(conf) {
    const restaurar = conf.sugerencia !== 'borrar';
    const aviso = h('p', { class: 'cu-aviso err', id: 'sy-dlg-aviso', role: 'alert', hidden: true });
    const aplicar = async modo => {
      try { await sincronizador.confirmarBorradoMasivo(modo); cerrar(); puente.toast(modo === 'borrar' ? 'Listo: se aplicó lo de este dispositivo.' : 'Listo: se restauró lo de tu cuenta.'); }
      catch (e) { aviso.hidden = false; aviso.textContent = (e && e.message) || 'No se pudo aplicar.'; }
    };
    return [
      h('h2', { id: 'sy-dlg-t', text: 'Este dispositivo tiene muchos menos datos que tu cuenta' }),
      h('p', { text: conf.motivo || 'Parece que a este dispositivo le faltan casi todos los datos que tienes en tu cuenta (¿se borraron los datos del navegador?). Por seguridad no se borra nada de tu cuenta sin que lo confirmes.' }),
      h('p', { class: 'hint', text: 'Lo recomendable es restaurar desde tu cuenta: recuperas tus materias, notas, horario y avance en este dispositivo.' }),
      aviso,
      h('div', { class: 'cu-acciones' },
        h('button', { type: 'button', class: 'btn ' + (restaurar ? 'pri' : ''), id: 'sy-restaurar', text: 'Restaurar desde mi cuenta', onclick: () => aplicar('restaurar') }),
        h('button', { type: 'button', class: 'btn danger', id: 'sy-borrar', text: 'Conservar este dispositivo y quitar esos datos de mi cuenta', onclick: () => aplicar('borrar') }),
        h('button', { type: 'button', class: 'btn', text: 'Decidir después', onclick: cerrar })),
    ];
  }

  function vistaDecisiones(lista) {
    const elecciones = new Map();    // `${i}|${j}` → 'local' | 'remoto'
    let total = 0;
    const aviso = h('p', { class: 'cu-aviso err', id: 'sy-dlg-aviso', role: 'alert', hidden: true });
    const aplicar = h('button', { type: 'button', class: 'btn pri', id: 'sy-aplicar', text: 'Aplicar mi elección', disabled: true });
    const refrescar = () => { aplicar.disabled = elecciones.size < total; };
    const radios = [];
    const bloques = lista.map((d, i) => {
      const items = d.items.map((it, j) => {
        total++;
        const nombre = 'sy-d' + i + '-' + j, clave = i + '|' + j;
        const op = (lado, rotulo, valor) => {
          const r = h('input', { type: 'radio', name: nombre, value: lado, id: nombre + '-' + lado });
          r.addEventListener('change', () => { elecciones.set(clave, lado); refrescar(); });
          radios.push({ r, clave, lado });
          return h('label', { class: 'sy-op', for: nombre + '-' + lado }, r, h('span', {}, h('b', { text: rotulo }), h('br'), h('span', { class: 'sy-val', text: valor })));
        };
        return h('fieldset', { class: 'sy-conf' }, h('legend', { text: it.etiqueta }), op('local', 'Este dispositivo', it.local), op('remoto', 'Tu cuenta (otro dispositivo)', it.remoto));
      });
      return h('section', { class: 'sy-bloque' }, h('h3', { text: d.titulo }), items);
    });
    const todo = lado => () => { radios.forEach(x => { if (x.lado === lado) { x.r.checked = true; elecciones.set(x.clave, lado); } }); refrescar(); };
    aplicar.addEventListener('click', async () => {
      const resoluciones = {};
      lista.forEach((d, i) => d.items.forEach((it, j) => { const lado = elecciones.get(i + '|' + j); if (!lado) return; (resoluciones[d.ruta] = resoluciones[d.ruta] || {})[it.clave] = lado; }));
      aplicar.disabled = true; aplicar.setAttribute('aria-busy', 'true'); aviso.hidden = true;
      try {
        const inf = await sincronizador.resolver(resoluciones);
        cerrar();
        const quedan = sincronizador.decisiones().length;
        puente.toast(quedan ? 'Elección aplicada. Aún queda algo por decidir.' : (inf && inf.ok === false ? 'Elección guardada; se enviará al volver la conexión.' : 'Listo: tus dispositivos quedaron de acuerdo.'));
      } catch (e) { aviso.hidden = false; aviso.textContent = (e && e.message) || 'No se pudo aplicar.'; aplicar.disabled = false; }
      finally { aplicar.removeAttribute('aria-busy'); }
    });
    return [
      h('h2', { id: 'sy-dlg-t', text: 'Elige qué conservar' }),
      h('p', { text: 'Cambiaste lo mismo de forma distinta en dos dispositivos. No se pierde nada hasta que elijas: mientras tanto cada dispositivo conserva lo suyo.' }),
      h('div', { class: 'sy-atajos' },
        h('button', { type: 'button', class: 'btn sm', id: 'sy-todo-nube', text: 'Elegir todo lo de mi cuenta', onclick: todo('remoto') }),
        h('button', { type: 'button', class: 'btn sm', id: 'sy-todo-local', text: 'Elegir todo lo de este dispositivo', onclick: todo('local') })),
      h('div', { class: 'sy-lista' }, bloques),
      aviso,
      h('div', { class: 'cu-acciones' }, aplicar, h('button', { type: 'button', class: 'btn', id: 'sy-despues', text: 'Decidir después', onclick: cerrar })),
    ];
  }

  function abrir() {
    const conf = sincronizador.confirmacion();
    const lista = sincronizador.decisionesTexto().filter(d => d.items.length);
    if (!conf && !lista.length) { puente.toast('No hay nada pendiente de decidir.'); return false; }
    const d = asegurarDialogo();
    d.replaceChildren(...(conf ? vistaConfirmacion(conf) : vistaDecisiones(lista)));
    if (!d.open) d.showModal();
    return true;
  }

  return { abrir, cerrar };
}
