# Pruebas de la rama fix/estabilizacion-inicial (plan-v47)

Resultados reales de las pruebas automáticas (Playwright + Chromium, 16 dic 2026). Los scripts no están en el repositorio; dependen de rutas locales.

## Correcciones de esta ronda
1. `noClass()` cubre feriados y vacaciones: actividades personales (`feriado`/`vacaciones`) y fechas académicas importadas de tipo `feriado`, `vacaciones` o `otro` con «vacaciones/receso/asueto» en el título.
2. Historial de pensums sin recortes: se quitó el límite de 20 versiones. «Reemplazar todo» (importar JSON), la copia en la nube y «Borrar todos los datos» archivan el pensum actual y conservan el historial.
3. `LIB.validate()` revisa LIB_DATA sin eliminar nada. Los 25 pensums siguen en estado «extraído, pendiente de revisión» y la interfaz ya no los presenta como oficiales verificados.
4. PDF.js local (`pdf.min.js`, `pdf.worker.min.js`) se precachea en el service worker. La red solo se usa como respaldo si falta el archivo local.
5. Textos de sincronización: sin «cuenta» ni «sincronización activa». Fuera de Claude solo se habla de guardado en el dispositivo.
6. Service worker: los archivos obligatorios y los opcionales se separan; todos se piden con `cache: 'reload'`; solo se guardan respuestas correctas; las navegaciones revalidan con el servidor; se avisa cuando hay una versión nueva.

## Resultados
| Prueba | Resultado |
|---|---|
| Días sin clase (asistencia, Inicio, calendario) | 7 ok |
| Historial de pensums (cambiar carrera, PDF, quitar, restaurar, >20 versiones, borrar todo, importar) | 11 ok |
| Validación de LIB_DATA | 7 ok: 25 pensums, 1823 materias, 0 errores estructurales, 151 referencias dudosas conservadas |
| Mensajes de sincronización (sin Claude, conexión fallida, copia conectada) | 7 ok |
| PWA: instalación, offline, actualización, archivo opcional ausente | 8 ok |
| PDF local sin CDN | 29 ok |
| Funciones nuevas, exportar/importar JSON, migración | 15 ok |
| Desborde y errores a 390, 768, 1024 y 1440 px (12 secciones) | todo ok |
| Tutorial completo | 39/39 |
| Resto de la batería (asistente, pensum, comparador, demo, tema, móvil, scroll, interfaz) | todo ok, 0 fallos |

## No verificado
- El aviso «Hay una versión nueva» no se comprobó visualmente.
- No se provocó un fallo de escritura en la copia en la nube; solo un fallo de conexión.
- La app instalada en un celular y el artefacto publicado no se probaron.
- Los PDFs usados son de prueba; no equivalen a validar documentos oficiales de UNPHU.
- El horario semanal es una plantilla sin fechas, así que los feriados no se aplican allí. Sí se aplican en Inicio, Calendario, próximas clases, recordatorios y asistencia.
