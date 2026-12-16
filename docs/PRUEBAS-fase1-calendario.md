# Pruebas de la Fase 1: calendario institucional y personal

Resultados **reales** de las ejecuciones hechas sobre esta rama (Chromium con Playwright, sobre `index.html` = `v3.html`, `sw.js` = `plan-v49`). Lo que no se pudo comprobar está al final.

Los scripts están en `docs/pruebas-fase1/` (usan rutas del espacio de trabajo donde se corrieron: hay que ajustarlas para repetirlos).

## Cómo se hicieron

- **Datos plan-v48 reales.** `gen_v48.py` abre la copia de la app **anterior a estos cambios** (plan-v48), crea los datos con su propia interfaz (período, materias, actividades, copia del calendario de la biblioteca, importación de texto) y exporta el respaldo con su botón. Resultado: 123 fechas personales, 1 período, 2 materias, 4 actividades, más 3 registros heredados «difíciles» (feriado con nota con comillas y HTML, receso tipo «otro» con rango, evaluación del mes actual). Esos datos y ese respaldo son los que se cargan en la versión nueva.
- **Fuente institucional simulada.** `test_fase1.py` intercepta una dirección falsa (`https://calendario.test/unphu.json`) y responde JSON válido, roto, HTML, 404, 500, conexión abortada y respuesta lenta. Los eventos de prueba se llaman «… de prueba»; **no son fechas de la UNPHU** y no están en la app. No hay ninguna conexión real.
- `test_fase1_sw.py` sirve la app por `http://localhost` con service worker real y un JSON local.

## Los 26 escenarios (`test_fase1.py`: 212 comprobaciones, 0 fallos)

| # | Escenario | Resultado |
|---|---|---|
| 1 | Instalación nueva sin datos | OK: sin errores, estado vacío igual que antes, sin filtros nuevos |
| 2 | Abrir con datos plan-v48 | OK: períodos, materias, actividades y `v: 2` idénticos |
| 3 | Migración de todos los eventos de `S.acad` | OK: 123 de 123, mismos ids/orden/fechas/títulos/tipos/notas; sin campos nuevos |
| 4 | Crear fecha personal | OK |
| 5 | Editar fecha personal (y un registro heredado) | OK, conserva el id |
| 6 | Eliminar fecha personal | OK, las demás intactas |
| 7 | Importar PDF manual | OK: +32 fechas y 1 período; reimportar fechas que ya existen da «Guardar 0 fechas» |
| 8 | Importar texto manual | OK: +2 |
| 9 | Ver evento institucional | OK: detalle de solo lectura con categoría, sección, período, fechas, validación, enlaces (solo los que existen) |
| 10 | Intentar editar uno institucional | OK: no se abre el formulario, ni desde la lista ni desde la cuadrícula |
| 11 | Intentar eliminar uno institucional | OK: sin botón; `S.acad` idéntico; nada institucional en los datos personales |
| 12 | Ambos calendarios juntos | OK: etiquetas U/P en cuadrícula y UNPHU/Personal en lista |
| 13 | Filtro por fuente y por categoría | OK; el filtro por tipo personal sigue funcionando |
| 14 | Categorías desconocidas | OK: grupo «Otras» con nombre original; también las 13 categorías oficiales y «sin categoría» |
| 15 | Evento institucional que suspende clases | OK: `noClass`, rango, Inicio (Hoy), nota del día en el calendario personal |
| 16 | Pago institucional que no suspende | OK (también categoría desconocida, graduación, admisión y evento sin validar) |
| 17 | Feriados y vacaciones personales | OK: feriado heredado, «otro» con «Receso/Vacaciones», actividades personales; el horario semanal sigue siendo plantilla |
| 18 | Asistencia en días sin clases | OK: el feriado institucional y los personales no cuentan; un pago institucional sí es día de clases |
| 19 | Exportar datos personales | OK: incluye las 123 fechas, no incluye nada institucional, mismas claves que el respaldo plan-v48 |
| 20 | Restaurar respaldos antiguos | OK: respaldo plan-v48 (reemplazar y combinar sin duplicar) y un respaldo más viejo; la caché institucional no cambia |
| 21 | Sin dirección configurada | OK: `not_configured`, cero peticiones, sin caché, aviso con enlace oficial |
| 22 | Fuente inválida | OK: esquema desconocido, sin lista, lista vacía, sin versión, todos inválidos, no-JSON, HTML; eventos parcialmente inválidos (se aceptan los válidos y se cuentan omitidos/duplicados); URL `javascript:`/`http:` descartadas |
| 23 | Fuente no disponible | OK: conexión abortada, 500, 404 y tiempo agotado (10 s); la app sigue con sus fechas personales |
| 24 | Última copia sin conexión | OK: con servidor caído y con el navegador sin internet; la copia no se modifica; ante datos inválidos/vacíos/más antiguos/HTML/500 conserva la versión válida; caché dañada se ignora |
| 25 | Biblioteca institucional | OK: sigue ahí, dice «copia personal», agrega 117 fechas, no duplica, se ven como Personal |

Extras: control de versiones (nuevos / modificados / eliminados), resumen de cambios en pantalla, escape de HTML/`<script>` en títulos y categorías.

## Ajustes de cierre y `generatedAt` (`test_fase1_ajustes.py`: 94 comprobaciones, 0 fallos)

1. **Sin conexión + filtro UNPHU:** con la copia guardada y el navegador sin internet (recargando, y abriendo la app desde cero sin red) los 7 eventos se ven antes y después del intento de red, con los tres filtros de fuente; el detalle abre; siguen suspendiendo clases; la copia guardada no cambia; no aparecen avisos. Un filtro «UNPHU» guardado sin datos institucionales (sin fuente o con la fuente caída) ya no esconde las fechas personales.
2. **Coincidencias:** marca en ambos lados con mayúsculas/tildes/espacios distintos; sin marca si cambia la fecha o el título; ambos registros intactos (comparación byte a byte de `S.acad`); aviso en el detalle institucional y en el formulario personal; desaparece al editar el título; también con una fecha de la biblioteca importada con plan-v48.
3. **Colores:** 14 filtros con color distinto (mínimo ΔE 28,3); admisiones/graduaciones/pagos/vacaciones ≥ 39,5; la etiqueta coincide con el filtro y con la cuadrícula; contraste de texto ≥ 4,5; nombre original conservado («Graduaciones Extraordinarias» usa el color de Graduaciones); «Otras» en gris; colores personales sin cambio.
4. **Silencio:** con un espía sobre toast, diálogos y `Notification`, la actualización automática con cambios (1 nuevo, 1 modificado, 1 eliminado), sin cambios, con fallo de red y la del arranque generan 0 avisos; sin cambios no se redibuja la vista; el resumen de cambios solo aparece tras pulsar «Actualizar».

Esta prueba detectó y se corrigieron dos errores propios: el punto de color del filtro «Otras» salía sin color, y el filtro «UNPHU» guardado podía esconder lo personal cuando desaparecían los datos institucionales.

## Corrección final: `generatedAt` obligatorio (escenario 26 de `test_fase1.py` y apartado 5 de `test_fase1_ajustes.py`)

Se añadieron 61 + 42 comprobaciones; no se quitó ni se debilitó ninguna existente.

- **A. Validación del campo** (25 valores inválidos y 3 válidos, probados con `__inst.validate`): se rechazan ausente, `null`, vacío, solo fecha, fecha y hora con espacio, sin zona, `dd/mm/aaaa`, 30 de febrero, 29 de febrero de año no bisiesto, hora 25, hora 24:00, minuto 60, segundo 60, mes 13, `+00:00`, `z` minúscula, milisegundos de 2 dígitos, espacios al inicio o al final, texto que `Date.parse` acepta (`Dec 16 2026 20:31:37 GMT`), texto libre, número, booleano, objeto y lista. Se aceptan UTC con y sin milisegundos y el 29 de febrero bisiesto. Además, 8 documentos completos con 7 eventos válidos y un `generatedAt` inválido se rechazan enteros (estado `error`, sin caché creada, `S.acad` idéntico).
- **B. Protección de la copia guardada** (copia válida del 2026-12-10T10:00:00Z): con respuestas de `generatedAt` ausente / `null` / solo fecha / imposible / hora 25 / sin zona (`invalid`), fecha anterior por un día y por 1 ms (`stale`), misma fecha con un evento cambiado, con otra `version` y con un evento menos (`inconsistent`) la copia guardada queda byte a byte igual (11 casos). Misma fecha e igual contenido, incluso escrita con `.000`, se acepta como la misma versión (sin cambios, sin error). Una fecha posterior con contenido nuevo se acepta y actualiza la copia; después la respuesta antigua original ya no puede reemplazarla. Comparación numérica real: `10:00:00.500Z` es posterior a `10:00:00Z` (se acepta) y `10:00:00Z` es anterior a `10:00:00.500Z` (se rechaza), aunque como texto darían el resultado contrario.
- **C. Sin conexión:** la copia válida se muestra al abrir sin internet (7 eventos desde el primer cuadro, y tras el intento de red fallido) y no se modifica. Copias guardadas **sin** `generatedAt` (formato anterior), con `null`, vacío, `ayer`, fecha imposible, sin zona o con espacios no se cargan (estado `error`, 0 eventos, aviso de que no se pudo cargar); tampoco se reparan ni se les inventa fecha: el texto guardado queda intacto. Una respuesta válida del servidor reemplaza una copia vieja inválida.
- **D. Integridad personal:** `S.acad` idéntico (comparación exacta) tras errores de validación, respuestas antiguas, inconsistentes, actualizaciones válidas, fallos de red y copias inválidas; el respaldo personal exportado y el historial de respaldos no contienen `unphu-calendar`, `generatedAt` ni eventos institucionales; la caché institucional sigue en otra clave.
- **E. Regresión:** `test_fase1` completo (separación de fuentes, eventos institucionales de solo lectura, coincidencias, categorías y colores, filtros, días sin clase, actualización silenciosa, caché y sin conexión, exportar/restaurar respaldos), `test_fase1_ajustes` y las 32 pruebas de la batería: mismos conteos, 0 fallos.

## Otras pruebas de esta fase

| Prueba | Resultado |
|---|---|
| `test_fase1_sw.py` (SW real, 6 comprobaciones) | OK: el JSON no entra en la caché del SW, un cambio llega en la siguiente carga, con el servidor caído se usa la copia de la app |
| `test_fase1_vis.py`: 390/768/1024/1440 px con eventos UNPHU | Sin desborde horizontal ni elementos desbordados, sin errores de JS |
| `test_resp` 390/768/1024/1440 | OK |
| `test_pwa` (3 corridas) | 8/8 cada una |
| `test_offline` | OK |
| `chk.py` | `[]` sin errores de página |

## Regresión (misma batería que plan-v48; mismos conteos)

test_wz 16 · test_wzt 16 · test_hist 7 · test_hist2 11 · test_hist3 6 · test_est 7 · test_idx 13 · test_p4 15 · test_lib 25 · test_lib2 7 · test_sync 7 · test_att 19 · test_v3 65 · test_v3b 40 · test_pen 28 · test_pen2 52 · test_acc 7 · test_feat 16 · test_r2 49 · test_cmp 22 · test_demo 18 · test_demo2 20 · test_theme 18 · test_mob2 12 · test_cr 17 · test_ac 12 · test_scroll 4 · test_scroll2 4 · test_pdf_local 29 · test_tour 39 · test_ui 34 · test_unphu 10. **0 fallos en todas.**

Esta batería completa se volvió a correr sobre el código final (después de los ajustes de cierre), junto con `test_fase1` (212/0), `test_fase1_ajustes` (94/0), `test_fase1_sw` (6/6), `test_fase1_vis` (4 anchos sin desborde), `test_resp`, `test_pwa` (8/8, 1 corrida tras la corrección final), `test_offline` (OK) y `chk.py` (`[]`). Tras la corrección final de `generatedAt` se volvió a correr toda la lista con los mismos conteos y 0 fallos.

Cambio en un test existente: `test_pwa.py` buscaba el texto fijo `plan-v48` para simular un despliegue; ahora toma el número de versión de `sw.js` (la versión pasó a `plan-v49`). No se debilitó ninguna comprobación.

## Qué NO se verificó

- No hay endpoint real: todo el flujo de red se probó con un servidor simulado. No se comprobó CORS de un servicio real.
- No se probó dentro del sandbox de Claude (artefacto publicado): no se publicó nada.
- No se probó la app instalada en un teléfono ni el aviso visual «Hay una versión nueva» tras desplegar.
- No se probó el modo oscuro de las nuevas etiquetas con captura (solo usan colores ya existentes).
- Una caída real de la nube al escribir (cuota/almacenamiento) no se reprodujo en esta fase.
