/* UniTrack · motor de sincronización v2 (planificación pura + ejecución contra una «nube» abstracta).
 *
 * Fase 0: el motor está construido y probado contra una nube FALSA en memoria. No se conecta a Firebase ni se usa con datos reales; nada lo
 * invoca en la app. Las fases siguientes le darán una nube real (Firestore) módulo por módulo.
 *
 * Para cada registro se comparan tres versiones: L (este dispositivo), S (la «sombra»: lo último acordado con la nube) y R (la nube).
 *   · «L cambió» = su huella difiere de la de S;  «R cambió» = su revisión (rev) difiere de la de S.
 *   · solo cambió L → subir; solo cambió R → bajar; los dos → fusión por campo (fusion.js): se unen los cambios que no chocan y los que
 *     chocan se resuelven solos (colecciones de bajo riesgo) o quedan como DECISIÓN pendiente (notas, asistencia, materias, períodos, avance).
 *   · que algo falte en la nube NUNCA significa «borrado»: solo una lápida explícita (borrado:true) borra aquí. Editar gana a borrar.
 *   · un dispositivo que perdió casi todo lo que recordaba NO propaga eso como borrado: pide decisión y «restaurar» lo trae de la nube.
 *   · escribir en la nube es «comparar y cambiar» (se envía la revisión que se espera): si otro dispositivo escribió antes, se vuelve a fusionar.
 *   · todo es idempotente: repetir una ronda tras un corte da el mismo resultado y nunca duplica.
 */
import { huella, partirRuta } from './data-model.js';
import { aEstado, aRegistros } from './modelo.js';
import { claveConflicto, fusionarRegistro, iguales, politicaDe, resolverConflictos } from './fusion.js';
import { actualizarTocados, calcularPendientes, limpiarErrores, puedeReintentar, registrarError } from './cola.js';

export const MAX_RONDAS = 5;
export const UMBRAL_BORRADO_MASIVO = 5;

const copia = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));

/* ---------- planificación (pura) ---------- */
/* entrada: {local: Map<ruta,datos>, sombra: Map<ruta,{datos,rev,huella,borrado}>, cambiosRemotos: Map<ruta, entrada|null>, primera, tocados,
 *           ahora, dispositivo, resoluciones, confirmado, permitirBorradoMasivo, errores}
 * entrada remota: {datos, rev, borrado, actualizadoEn, dispositivo}; null = confirmado ausente en la nube. */
export function planificarRonda(e) {
  const local = e.local, sombra = e.sombra, cambios = e.cambiosRemotos || new Map();
  const tocados = e.tocados || {}, ahora = +e.ahora || 0, errores = e.errores || {};
  const plan = { primera: !!e.primera, acciones: [], decisiones: [], informativos: [], avisos: [], omitidos: [], necesitaConfirmacion: false, motivo: '', resumen: {}, nada: true };
  const accion = a => plan.acciones.push(a);

  const rutas = [...new Set([...local.keys(), ...sombra.keys(), ...cambios.keys()])].sort();
  for (const ruta of rutas) {
    const { coleccion, id } = partirRuta(ruta);
    const L = local.has(ruta) ? local.get(ruta) : undefined;
    const S = sombra.get(ruta);
    const remotoCambiado = cambios.has(ruta);
    let R;
    if (remotoCambiado) R = cambios.get(ruta) || undefined;
    else R = S ? { datos: S.datos, rev: S.rev, borrado: !!S.borrado } : undefined;

    const vivoS = !!S && !S.borrado;
    const hL = L !== undefined ? huella(L) : '';
    const cL = hL !== (vivoS ? S.huella : '');
    const vivoR = !!R && !R.borrado, lapidaR = !!R && !!R.borrado;
    let cR;
    if (vivoR) cR = !S || S.rev !== R.rev || S.borrado === true;
    else if (lapidaR) cR = vivoS;
    else cR = false; // ausente en la nube: no se interpreta como borrado
    const revR = R ? R.rev : 0;

    if (!cL && !cR) {
      if (L !== undefined && !R && S && !S.borrado) { accion({ ruta, tipo: 'subir', datos: L, revEsperada: 0 }); plan.avisos.push('repara:' + ruta); }
      continue;
    }
    if (!puedeReintentar(errores, ruta, ahora) && cL && !cR) continue; // falló hace poco: se espera antes de reintentar

    if (cL && !cR) {
      if (L !== undefined) accion({ ruta, tipo: 'subir', datos: L, revEsperada: revR });
      else if (vivoR) accion({ ruta, tipo: 'borrar-remoto', revEsperada: revR });
      else accion({ ruta, tipo: 'adoptar', borrado: true, rev: revR });
      continue;
    }
    if (!cL && cR) {
      if (vivoR) accion({ ruta, tipo: 'bajar', datos: R.datos, rev: R.rev });
      else if (L !== undefined) accion({ ruta, tipo: 'borrar-local', rev: revR });
      else accion({ ruta, tipo: 'adoptar', borrado: true, rev: revR });
      continue;
    }
    // cambió en los dos lados
    if (L !== undefined && vivoR) {
      if (huella(R.datos) === hL) { accion({ ruta, tipo: 'adoptar', datos: L, rev: R.rev }); continue; }
      // Dispositivo recién abierto (sin materias, períodos ni carrera): lo que hay aquí son solo valores por defecto. La cuenta manda y no se pregunta.
      if (e.primera && e.nubePrimero) { accion({ ruta, tipo: 'bajar', datos: R.datos, rev: R.rev, recuperado: true }); continue; }
      // Sin base (primera vinculación) no se sabe cuándo se tocó lo local: la cuenta es la fuente central y NO se pisa con valores por defecto.
      const opciones = { coleccion, id, tLocal: tocados[ruta] || (e.primera ? 0 : ahora), tRemoto: R.actualizadoEn, dispLocal: e.dispositivo, dispRemoto: R.dispositivo };
      const fr = fusionarRegistro({ base: vivoS ? S.datos : undefined, local: L, remoto: R.datos }, opciones);
      let valor = fr.valor, pend = fr.pendientes;
      const res = e.resoluciones && e.resoluciones[ruta];
      if (pend.length && res) {
        valor = resolverConflictos(valor, fr.conflictos, res);
        pend = pend.filter(c => res[claveConflicto(c)] !== 'local' && res[claveConflicto(c)] !== 'remoto');
      }
      fr.conflictos.filter(c => !c.pendiente).forEach(c => plan.informativos.push({ ruta, ...c }));
      if (pend.length) { plan.decisiones.push({ ruta, coleccion, id, base: vivoS ? copia(S.datos) : undefined, local: copia(L), remoto: copia(R.datos), provisional: copia(valor), conflictos: fr.conflictos.filter(c => c.pendiente || (e.resoluciones && e.resoluciones[ruta] && e.resoluciones[ruta][claveConflicto(c)])), pendientes: pend, revRemota: R.rev }); continue; }
      const igualR = iguales(valor, R.datos), igualL = iguales(valor, L);
      if (igualR) accion({ ruta, tipo: 'adoptar', datos: valor, rev: R.rev, aplicarLocal: igualL ? undefined : valor });
      else accion({ ruta, tipo: 'subir', datos: valor, revEsperada: R.rev, aplicarLocal: igualL ? undefined : valor, fusionado: true });
    } else if (L !== undefined && lapidaR) {
      accion({ ruta, tipo: 'subir', datos: L, revEsperada: R.rev }); // editar gana a borrar
      plan.informativos.push({ ruta, tipo: 'borrado-remoto-contra-edicion', ganador: 'local', local: copia(L), remoto: undefined, pendiente: false });
    } else if (L === undefined && vivoR) {
      accion({ ruta, tipo: 'bajar', datos: R.datos, rev: R.rev }); // editar gana a borrar
      plan.informativos.push({ ruta, tipo: 'borrado-local-contra-edicion', ganador: 'remoto', local: undefined, remoto: copia(R.datos), pendiente: false });
    } else accion({ ruta, tipo: 'adoptar', borrado: true, rev: revR });
  }

  // ---- protección contra borrados masivos y dispositivos vacíos ----
  const vivosSombra = [...sombra.values()].filter(x => x && !x.borrado).length;
  const borrarRemoto = plan.acciones.filter(a => a.tipo === 'borrar-remoto');
  const borrarLocal = plan.acciones.filter(a => a.tipo === 'borrar-local');
  if (borrarRemoto.length > Math.max(UMBRAL_BORRADO_MASIVO, vivosSombra / 2)) {
    // Este dispositivo perdió la mayor parte de lo que recordaba (datos borrados, navegador restaurado…): NO se propaga como borrado.
    // Se pide una decisión; «restaurar» trae todo de vuelta desde la nube y no escribe nada en ella.
    if (e.restaurar) {
      borrarRemoto.forEach(a => {
        const S = sombra.get(a.ruta);
        plan.acciones[plan.acciones.indexOf(a)] = { ruta: a.ruta, tipo: 'bajar', datos: S.datos, rev: S.rev, restaurado: true };
      });
      plan.avisos.push('restaurado:' + borrarRemoto.length);
    } else if (!e.permitirBorradoMasivo) {
      plan.necesitaConfirmacion = true;
      plan.sugerencia = 'restaurar';
      plan.motivo = 'Este dispositivo ya no tiene ' + borrarRemoto.length + ' de ' + vivosSombra + ' registros que sí están en tu cuenta. Puedes restaurarlos desde la nube (recomendado) o borrarlos también de la nube.';
    }
  }
  if (borrarLocal.length > Math.max(UMBRAL_BORRADO_MASIVO, local.size / 2) && !e.permitirBorradoMasivo) {
    plan.necesitaConfirmacion = true;
    plan.motivo = 'La nube pide quitar ' + borrarLocal.length + ' de ' + local.size + ' registros de este dispositivo. Parece un error: confirma antes de aplicar.';
  }

  const cuenta = t => plan.acciones.filter(a => a.tipo === t).length;
  plan.resumen = { subir: cuenta('subir'), bajar: cuenta('bajar'), borrarRemoto: cuenta('borrar-remoto'), borrarLocal: cuenta('borrar-local'), adoptar: cuenta('adoptar'), decisiones: plan.decisiones.length, informativos: plan.informativos.length };
  plan.nada = !plan.acciones.some(a => a.tipo !== 'adoptar') && !plan.decisiones.length;
  return plan;
}

/* ---------- ejecución ---------- */
/* nube (abstracta):
 *   leerCambios(marca) → {cambios: Map<ruta, entrada>, marca}     (marca 0 = todo)
 *   leerRutas(rutas)   → Map<ruta, entrada|null>
 *   escribir(ruta, datos|null, revEsperada, {dispositivo}) → {ok:true, rev, actualizadoEn} | {ok:false, conflictoRev:true}
 * local (abstracto):
 *   leer() → Map<ruta,datos>;  aplicar(Map<ruta, datos|null>);  version?() → algo que cambia si el usuario editó mientras se sincroniza
 * sombra: crearSombra(...);  respaldar?(etiqueta): copia de seguridad antes de tocar datos locales (si falla, no se toca nada). */
export function crearMotor({ sombra, nube, local, dispositivo, ahora = () => Date.now(), respaldar }) {
  async function sincronizar(opciones = {}) {
    const informe = { ok: true, rondas: 0, subidos: 0, bajados: 0, borradosRemotos: 0, borradosLocales: 0, adoptados: 0, decisiones: [], informativos: [], errores: [], requiereConfirmacion: false, motivo: '', plan: null };
    const forzadas = new Set();
    for (let ronda = 0; ronda < MAX_RONDAS; ronda++) {
      informe.rondas = ronda + 1;
      const versionAntes = typeof local.version === 'function' ? local.version() : null;
      const L = await local.leer();
      const { registros: S, meta } = await sombra.cargar();
      const primera = !meta.vinculada;
      let leidos;
      try {
        leidos = await nube.leerCambios(primera ? 0 : meta.marca);
        const extra = new Set([...forzadas, ...(meta.decisiones || [])]);
        if (extra.size) (await nube.leerRutas([...extra])).forEach((v, k) => leidos.cambios.set(k, v));
      } catch (err) {
        informe.ok = false; informe.errores.push({ ruta: '', mensaje: String(err && err.message || err).slice(0, 200), codigo: String(err && err.code || '') });
        return informe;
      }
      const t = ahora();
      const plan = planificarRonda({ local: L, sombra: S, cambiosRemotos: leidos.cambios, primera, tocados: meta.tocados, ahora: t, dispositivo, resoluciones: opciones.resoluciones, permitirBorradoMasivo: !!opciones.confirmado, restaurar: !!opciones.restaurar, nubePrimero: !!opciones.nubePrimero, errores: meta.errores });
      informe.plan = plan;
      if (plan.necesitaConfirmacion && !opciones.confirmado) { informe.ok = false; informe.requiereConfirmacion = true; informe.motivo = plan.motivo; return informe; }

      // 1) copia de seguridad y cambios locales
      const aLocal = new Map();
      plan.acciones.forEach(a => {
        if (a.tipo === 'bajar') aLocal.set(a.ruta, a.datos);
        else if (a.tipo === 'borrar-local') aLocal.set(a.ruta, null);
        else if ((a.tipo === 'subir' || a.tipo === 'adoptar') && a.aplicarLocal !== undefined) aLocal.set(a.ruta, a.aplicarLocal);
      });
      if (aLocal.size) {
        if (typeof local.version === 'function' && local.version() !== versionAntes) continue; // la persona editó mientras tanto: se vuelve a planificar
        if (respaldar) { try { await respaldar('Antes de sincronizar'); } catch (err) { informe.ok = false; informe.errores.push({ ruta: '', mensaje: 'no se pudo crear la copia de seguridad: ' + String(err && err.message || err).slice(0, 120) }); return informe; } }
        await local.aplicar(aLocal);
      }
      const Lnuevo = aLocal.size ? await local.leer() : L;

      // 2) escribir en la nube (comparar y cambiar)
      const cambiosSombra = new Map();
      let errores = meta.errores || {};
      let hayConflictoRev = false;
      const subidos = [];
      for (const a of plan.acciones) {
        if (a.tipo === 'adoptar') {
          cambiosSombra.set(a.ruta, a.borrado ? { datos: null, rev: a.rev, borrado: true } : { datos: a.datos, rev: a.rev });
          informe.adoptados++;
        } else if (a.tipo === 'bajar') {
          cambiosSombra.set(a.ruta, { datos: Lnuevo.has(a.ruta) ? Lnuevo.get(a.ruta) : a.datos, rev: a.rev });
          informe.bajados++;
        } else if (a.tipo === 'borrar-local') {
          cambiosSombra.set(a.ruta, { datos: null, rev: a.rev, borrado: true });
          informe.borradosLocales++;
        } else if (a.tipo === 'subir' || a.tipo === 'borrar-remoto') {
          const datos = a.tipo === 'subir' ? a.datos : null;
          let r;
          try { r = await nube.escribir(a.ruta, datos, a.revEsperada, { dispositivo }); }
          catch (err) { errores = registrarError(errores, a.ruta, err && err.message || err, t); informe.errores.push({ ruta: a.ruta, mensaje: String(err && err.message || err).slice(0, 200), codigo: String(err && err.code || '') }); continue; }
          if (!r || !r.ok) { hayConflictoRev = true; forzadas.add(a.ruta); continue; }
          cambiosSombra.set(a.ruta, a.tipo === 'subir' ? { datos: a.datos, rev: r.rev } : { datos: null, rev: r.rev, borrado: true });
          subidos.push(a.ruta);
          if (a.tipo === 'subir') informe.subidos++; else informe.borradosRemotos++;
        }
      }
      errores = limpiarErrores(errores, subidos);

      // 3) guardar la sombra y los metadatos de una sola vez
      const sombraNueva = new Map(S);
      cambiosSombra.forEach((v, k) => sombraNueva.set(k, { ...v, huella: v.borrado ? '' : huella(v.datos) }));
      const pend = calcularPendientes(Lnuevo, sombraNueva);
      const nuevaMeta = { ...meta, vinculada: true, fase0: false, marca: leidos.marca, errores, decisiones: plan.decisiones.map(d => d.ruta), tocados: actualizarTocados(meta.tocados, pend.ops, t) };
      await sombra.guardar(cambiosSombra, nuevaMeta);

      informe.decisiones = plan.decisiones;
      informe.informativos.push(...plan.informativos);
      if (!hayConflictoRev) return informe;
    }
    informe.ok = false;
    informe.errores.push({ ruta: '', mensaje: 'la nube cambió demasiadas veces durante la sincronización; se reintentará' });
    return informe;
  }
  return { sincronizar };
}

/* ---------- adaptador con el estado local S de la app ---------- */
/* leerEstado(): S actual (solo lectura);  aplicarEstado(S2): guarda un estado nuevo (la app lo pasa por migrate/normalize);  version(): opcional. */
export function adaptadorLocal({ leerEstado, aplicarEstado, version }) {
  return {
    async leer() { return aRegistros(leerEstado()).registros; },
    async aplicar(cambios) {
      const S = leerEstado();
      const { registros } = aRegistros(S);
      cambios.forEach((d, r) => { if (d === null) registros.delete(r); else registros.set(r, copia(d)); });
      await aplicarEstado(aEstado(registros, S));
    },
    version: version || (() => { const S = leerEstado(); return S && S.updatedAt; }),
  };
}

export { politicaDe };
