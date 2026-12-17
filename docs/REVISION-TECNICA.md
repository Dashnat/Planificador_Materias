# Revisión técnica integral de UniTrack (16 dic 2026)

Rama: `feature/fuente-central-calendario`. Alcance: comparar la versión HTML de referencia con el repositorio, verificar la conexión con el calendario institucional y el sistema de publicación, revisar interfaz y funciones, corregir lo justificado y probarlo.

## 1. Comparación con el HTML de referencia

El archivo recibido (`Planificador universitario.html`, 852 771 bytes, en `Escritorio\Proyecto Planificador de Materias`) resultó ser **idéntico byte a byte al `index.html` del commit `0255bc4`** («Fase 1: generatedAt obligatorio…»), es decir, una versión anterior del propio repositorio. No existía un archivo llamado `Planificador universitario(1).html`; el propietario confirmó después que este es el HTML de referencia que quiso adjuntar (coincide con la descripción: `INST_URL_DEFAULT` vacío). La copia de `Descargas` (250 KB, 14 dic) es todavía más antigua y no trae calendario institucional.

Diferencias entre ese HTML y el `index.html` actual (todas a favor del repositorio):

| Área | HTML de referencia | Repositorio |
|---|---|---|
| Dirección del calendario institucional | `INST_URL_DEFAULT=''` (no conectado) | `…/calendario-publicado/latest.json`, sustituible con `PLANIFICADOR_CONFIG` |
| Categorías institucionales | 13 categorías de un diseño anterior | Los seis apartados oficiales + «Otras» (con nombre original) |
| Filtros del calendario | Por categoría antigua | Filtros por apartado oficial, con recuentos, y «Otras» |
| Importador de fechas (`parseCal`) | Versión previa, con errores de año/rango | Estable (rangos, años, validación) |
| Lectura de la publicación | Un intento, sin reintento | Un reintento a los 2 s solo ante tiempo agotado o 5xx; 404 = «sin publicar» |

**No se integró nada del HTML de referencia**: no contiene ninguna función que el repositorio no tenga. Tampoco se eliminó nada del repositorio.

Lo que sí faltaba en **ambas** versiones: la identidad UniTrack (el título, la marca de la barra lateral, la bienvenida y el manifiesto seguían diciendo «Planificador universitario») y un aviso de que la aplicación no es oficial de la UNPHU.

## 2. Verificación de la conexión con el calendario institucional

- **Dónde se define la dirección:** una sola vez, `INST_URL_DEFAULT` en `index.html`; no hay direcciones antiguas ni duplicadas (se buscó Firebase, `web.app`, otras URL). Se puede sustituir con `window.PLANIFICADOR_CONFIG.calendarioInstitucionalUrl` (cadena vacía = no conectado). Solo se aceptan `https://` (y `http://localhost` en desarrollo).
- **Dirección actual:** `https://raw.githubusercontent.com/Dashnat/Planificador_Universitario/calendario-publicado/latest.json`, que sigue siendo la adecuada según la arquitectura (rama huérfana + flujo de Actions).
- **Estado real:** la rama `calendario-publicado` **todavía no existe** en GitHub (`git ls-remote` solo muestra `main`, `fix/estabilizacion-inicial`, `feature/separacion-calendario-institucional` y `feature/fuente-central-calendario`). La dirección responde 404 y la app lo trata como «todavía no se ha publicado»: no muestra fechas oficiales, no inventa eventos y conserva la copia que ya tuviera. **La conexión real está pendiente de la primera publicación.** No se simuló ninguna conexión.
- **Garantías comprobadas por pruebas automáticas** (con un servidor simulado con las cabeceras de GitHub): validación del contrato `unphu-calendar/1`, caché en `planificador-universitario:inst-v1`, un error de conexión no borra la copia, 18 respuestas malas rechazadas conservando la última válida, frecuencia de consulta, separación de los datos personales (clave, exportación, respaldos), eventos pendientes que no suspenden clases, solo los validados con `affectsClasses: true` afectan los días sin clase, categorías desconocidas en «Otras», filtros y búsquedas, recuperación al reabrir o volver la conexión.
- **No comprobado en un entorno real:** CORS de `raw.githubusercontent.com` (las pruebas lo simulan; Playwright añade la cabecera a toda respuesta simulada) y la lectura desde una publicación real.

## 3. Sistema de publicación centralizada

Revisado en la etapa anterior y sin cambios en esta (ver `docs/CALENDARIO-FUENTE-CENTRAL.md`): `publication.py`, `snapshot.py`, `run.py`, `gitpub.py`, el flujo y `requirements.txt`. Siguen aplicándose: fuente exclusiva, solo Santo Domingo, eventos `pending` con `affectsClasses: false`, indicador verde como procedencia, exclusión de POMA/PACE si falla, conservación de la última versión válida, sin cambios no hay generación nueva, restauración como generación nueva, sin evasión de Cloudflare, permisos mínimos. **El flujo no se ha ejecutado nunca en GitHub**: no se puede afirmar que funcione automáticamente hasta completar la activación de la §9.7 de ese documento.

## 4. Mejoras implementadas en esta revisión

1. **Identidad UniTrack.** Título de la pestaña («UniTrack · Planificador universitario»), marca de la barra lateral, lema «Tu vida universitaria, bajo control.» (barra lateral cuando no hay carrera elegida, y bienvenida), título al usar el temporizador de estudio, `apple-mobile-web-app-title` y manifiesto (`name`, `short_name`, `description`). **No cambiaron** las claves de almacenamiento (`planificador-universitario:v2`, `:respaldos`, `:inst-v1`), el contrato, los nombres de archivo de exportación, `sw.js` ni el nombre del repositorio.
2. **Aviso de herramienta independiente.** En «Recursos UNPHU» y en «Configuración»: UniTrack no es una aplicación oficial de la UNPHU ni está afiliada; para trámites, notas oficiales y pagos se usan los portales de la universidad.
3. **Botones táctiles.** En pantallas táctiles, los botones pequeños (`.btn.sm`, flechas de navegación del calendario) pasan a 40 px de alto y los enlaces de texto a 36 px. En escritorio no cambia nada.
4. **Pruebas nuevas de la aplicación real** (`tests/app/test_app_funciones.py`, 15 pruebas): identidad, aviso, manifiesto, claves intactas, choques de horario (incluida la clase contigua que no es choque), notas (suma, letra, índice ponderado por créditos, retirada excluida, nota que falta, valores fuera de rango), asistencia (horas de falta contra el límite, advertencia, límite, superado, tardanza y justificada sin falta, límite automático de 3 h por crédito), aviso de conflictos en Inicio, pensums de la biblioteca como pendientes de revisión, ninguna sección desborda a 375 px ni en escritorio, sin errores de JavaScript, botones táctiles. Se comprobó con mutaciones (6 mutantes: 5 detectados; el sexto es una guarda defensiva contra duplicar el aviso cuyo efecto no se pudo observar con las pruebas).

## 5. Hallazgos que no requirieron cambios

- Sin errores de JavaScript ni de consola en las 12 secciones, a 375 px y en escritorio; sin desbordes horizontales; sin identificadores duplicados; sin imágenes sin `alt`; todos los controles interactivos visibles tienen nombre accesible (los 300+ «sin nombre» que informó una primera medición automática eran falsos positivos: controles dentro de `<details>` cerrados).
- Se conservan: Inicio, Mi calendario, Mi horario, Períodos, Materias, Notas, Asistencia, Mi pensum, Mis tareas, Estudio, Recursos UNPHU y Configuración. No se guardan credenciales de UNPHUSIST ni de UNPHU Virtual y no se automatiza el acceso; los enlaces siguen siendo accesos externos.

## 6. Pendiente / límites

- Primera ejecución real del flujo de GitHub Actions y primera publicación en `calendario-publicado` (acciones del propietario, §9.7 de `CALENDARIO-FUENTE-CENTRAL.md`).
- Cloudflare frente a los servidores de GitHub, CORS real y lectura real desde `raw.githubusercontent.com`.
- Los objetivos táctiles de los marcadores de eventos de la vista mensual en móvil (barras de 6 px) se mantienen: tocar el día abre su detalle; cambiarlos exigiría rediseñar la vista.
- Los scripts de pruebas de la estabilización de diciembre (`docs/pruebas-fase1/`) siguen fuera de la suite porque dependen de rutas locales; las funciones que cubrían (notas, asistencia, horario, pensum) ahora tienen pruebas dentro de la suite.
