/* UniTrack · motor de sincronización (módulo puro: decide qué hacer, no toca ni la red ni el almacenamiento).
 *
 * Es una fusión de TRES vías por registro: lo que hay en este dispositivo (L), lo que hay en la nube (R) y la versión que ambos tenían la
 * última vez que se pusieron de acuerdo (B, solo una huella). Con eso se distingue «cambió aquí», «cambió allá» y «cambió en los dos».
 *
 * Garantías (cada una tiene su prueba):
 *  - Una nube vacía o que no responde NUNCA borra datos locales: un registro ausente en la nube se vuelve a subir; solo un borrado
 *    explícito (registro con deleted=true) de otro dispositivo borra algo aquí.
 *  - Editar gana a borrar: si un lado borró y el otro cambió el registro, se conserva el cambio.
 *  - Si los dos lados cambiaron lo mismo, no hay conflicto; si cambiaron distinto, gana el más reciente y la copia perdedora se devuelve
 *    en `conflictos` para guardarla (respaldo) antes de aplicar nada.
 *  - Sin identificador no hay duplicados: la identidad de un registro es su id; los que parecen iguales con otro id solo se avisan.
 *  - Las operaciones destructivas masivas (muchos borrados locales, o elegir «la nube manda»/«este dispositivo manda») exigen confirmación.
 *  - El plan es una función pura: mismo estado → mismo plan; planificar dos veces seguidas tras aplicar da «nada que hacer».
 */
import { claveNatural, huella, partirRuta } from './data-model.js';

export const ESTRATEGIAS = Object.freeze(['fusionar', 'dispositivo', 'nube']);

/* local:  Map<ruta, datos>
 * remoto: Map<ruta, {datos, borrado, actualizadoEn(ms)}>
 * base:   Map<ruta, huella> | null  (null = primera vez que esta cuenta se vincula con este dispositivo)
 * opciones: {estrategia, localActualizadoEn(ms)} */
export function planificar(local, remoto, base, opciones = {}) {
  const estrategia = ESTRATEGIAS.includes(opciones.estrategia) ? opciones.estrategia : 'fusionar';
  const tLocal = +opciones.localActualizadoEn || 0;
  const primera = base === null || base === undefined;
  const B = primera ? new Map() : base;

  const plan = { primeraVez: primera, estrategia, subir: [], bajar: [], borrarLocal: [], borrarRemoto: [], adoptar: [], conflictos: [], avisos: [], duplicadosPosibles: [], necesitaConfirmacion: false, motivoConfirmacion: '' };
  const rutas = new Set([...local.keys(), ...remoto.keys(), ...(primera ? [] : B.keys())]);
  const hL = new Map(), hR = new Map();
  for (const r of rutas) {
    if (local.has(r)) hL.set(r, huella(local.get(r)));
    const x = remoto.get(r);
    if (x && !x.borrado) hR.set(r, huella(x.datos));
  }

  for (const r of [...rutas].sort()) {
    const tengoL = local.has(r), x = remoto.get(r);
    const vivoR = !!x && !x.borrado, lapidaR = !!x && !!x.borrado;
    const l = tengoL ? hL.get(r) : '', rr = vivoR ? hR.get(r) : '';

    if (primera) {
      if (estrategia === 'dispositivo') {
        if (tengoL) { if (vivoR && l === rr) plan.adoptar.push(r); else plan.subir.push(r); }
        else if (vivoR) plan.borrarRemoto.push(r);
      } else if (estrategia === 'nube') {
        if (vivoR) { if (tengoL && l === rr) plan.adoptar.push(r); else plan.bajar.push(r); }
        else if (tengoL) plan.borrarLocal.push(r);
      } else { // fusionar: la unión de los dos lados, sin borrar nada
        if (tengoL && !vivoR) plan.subir.push(r);
        else if (!tengoL && vivoR) plan.bajar.push(r);
        else if (tengoL && vivoR) {
          if (l === rr) plan.adoptar.push(r);
          else resolverConflicto(plan, r, local.get(r), x, tLocal);
        }
      }
      continue;
    }

    const b = B.has(r) ? B.get(r) : '';
    const cL = l !== b;
    let cR;
    if (vivoR) cR = rr !== b;
    else if (lapidaR) cR = b !== '';
    else cR = false; // ausente en la nube: no se interpreta como borrado

    if (!cL && !cR) { if (tengoL && !x) { plan.subir.push(r); plan.avisos.push('repara:' + r); } continue; }
    if (cL && !cR) {
      if (tengoL) plan.subir.push(r);
      else if (vivoR) plan.borrarRemoto.push(r);
      else plan.adoptar.push(r);
      continue;
    }
    if (!cL && cR) {
      if (vivoR) plan.bajar.push(r);
      else if (tengoL) plan.borrarLocal.push(r);
      else plan.adoptar.push(r);
      continue;
    }
    // cambió en los dos lados
    if (tengoL && vivoR) {
      if (l === rr) plan.adoptar.push(r);
      else resolverConflicto(plan, r, local.get(r), x, tLocal);
    } else if (tengoL && lapidaR) {
      plan.subir.push(r); // editar gana a borrar
      plan.conflictos.push({ ruta: r, tipo: 'borrado-remoto-contra-edicion', ganador: 'dispositivo', datosLocal: local.get(r), datosNube: null });
    } else if (!tengoL && vivoR) {
      plan.bajar.push(r); // editar gana a borrar
      plan.conflictos.push({ ruta: r, tipo: 'borrado-local-contra-edicion', ganador: 'nube', datosLocal: null, datosNube: x.datos });
    } else plan.adoptar.push(r);
  }

  // posibles duplicados (mismo significado, distinto id): solo se avisan, nunca se fusionan solos
  const soloL = [...plan.subir], soloR = [...plan.bajar];
  const claves = new Map();
  soloR.forEach(r => { const { coleccion } = partirRuta(r); const k = claveNatural(coleccion, remoto.get(r).datos); if (k) claves.set(coleccion + '|' + k, r); });
  soloL.forEach(r => {
    const { coleccion } = partirRuta(r);
    if (!local.has(r)) return;
    const k = claveNatural(coleccion, local.get(r));
    if (k && claves.has(coleccion + '|' + k) && claves.get(coleccion + '|' + k) !== r) plan.duplicadosPosibles.push({ local: r, nube: claves.get(coleccion + '|' + k) });
  });

  // confirmaciones obligatorias
  const totalLocal = local.size;
  if (estrategia === 'dispositivo' && plan.borrarRemoto.length) { plan.necesitaConfirmacion = true; plan.motivoConfirmacion = 'Los datos de este dispositivo reemplazarán lo que hay en la nube (' + plan.borrarRemoto.length + ' registro(s) de la nube se marcarán como borrados).'; }
  else if (estrategia === 'nube' && plan.borrarLocal.length) { plan.necesitaConfirmacion = true; plan.motivoConfirmacion = 'La nube reemplazará lo de este dispositivo (' + plan.borrarLocal.length + ' registro(s) locales se quitarán; se guarda antes una copia de seguridad).'; }
  else if (plan.borrarLocal.length > Math.max(5, totalLocal / 2)) { plan.necesitaConfirmacion = true; plan.motivoConfirmacion = 'La nube pide quitar ' + plan.borrarLocal.length + ' de ' + totalLocal + ' registros de este dispositivo. Parece un error: confirma antes de aplicar.'; }

  plan.resumen = { subir: plan.subir.length, bajar: plan.bajar.length, borrarLocal: plan.borrarLocal.length, borrarRemoto: plan.borrarRemoto.length, adoptar: plan.adoptar.length, conflictos: plan.conflictos.length, duplicadosPosibles: plan.duplicadosPosibles.length };
  plan.nada = !plan.subir.length && !plan.bajar.length && !plan.borrarLocal.length && !plan.borrarRemoto.length;
  return plan;
}

function resolverConflicto(plan, r, datosLocal, x, tLocal) {
  // gana el más reciente; con empate o sin hora fiable, gana la nube (la copia de este dispositivo se conserva en el respaldo)
  const gana = tLocal > (x.actualizadoEn || 0) ? 'dispositivo' : 'nube';
  (gana === 'dispositivo' ? plan.subir : plan.bajar).push(r);
  plan.conflictos.push({ ruta: r, tipo: 'edicion-en-ambos', ganador: gana, datosLocal, datosNube: x.datos });
}

/* Base nueva tras aplicar el plan. `hechos`: rutas subidas con éxito. Los bajados/adoptados/borrados locales ya están aplicados;
 * `localTrasAplicar`: los registros locales después de aplicar lo bajado (Map ruta → datos). */
export function nuevaBase(plan, local, remoto, baseAnterior, hechos, localTrasAplicar) {
  const base = new Map(baseAnterior || []);
  const ok = new Set(hechos || []);
  const poner = (r, h) => { if (h) base.set(r, h); else base.delete(r); };
  plan.adoptar.forEach(r => poner(r, local.has(r) ? huella(local.get(r)) : remoto.get(r) && !remoto.get(r).borrado ? huella(remoto.get(r).datos) : ''));
  // Lo bajado se acuerda con la forma que quedó en este dispositivo (la app normaliza los datos al aplicarlos), no con la de la nube.
  plan.bajar.forEach(r => poner(r, huella(localTrasAplicar && localTrasAplicar.has(r) ? localTrasAplicar.get(r) : remoto.get(r).datos)));
  plan.borrarLocal.forEach(r => poner(r, ''));
  plan.subir.forEach(r => { if (ok.has(r)) poner(r, huella(local.has(r) ? local.get(r) : remoto.get(r).datos)); });
  plan.borrarRemoto.forEach(r => { if (ok.has(r)) poner(r, ''); });
  return base;
}
