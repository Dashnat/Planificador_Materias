# Pruebas de la rama fix/estabilizacion-inicial (plan-v48)

Resultados reales de las pruebas automáticas (Playwright + Chromium, 16 dic 2026). Los scripts no están en el repositorio; dependen de rutas locales.

## Correcciones
1. **Días sin clase.** `noClass()` cubre actividades personales de feriado o vacaciones y fechas académicas importadas de tipo `feriado`, `vacaciones` u `otro` con «vacaciones/receso/asueto» en el título. Se aplica a asistencia, Inicio, calendario, próximas clases y recordatorios. El horario semanal es una plantilla sin fechas y no se ve afectado.
2. **Índice académico.** `blank()` ahora incluye `idx:null` e `idxCr:0`. Antes, con `localStorage` vacío, esos campos no existían: `effBase()` recibía `undefined` (que no es `null`) y el campo «Mi índice» quedaba con `value="undefined"`. «Borrar todos los datos» también los reinicia; antes conservaba el índice manual anterior.
3. **Historial de pensums.** Ninguna ruta descarta versiones por cantidad (se quitaron `slice(-20)` y `slice(-500)`). Estrategia en la sección siguiente.
4. **Biblioteca.** `LIB.validate()` revisa LIB_DATA sin eliminar nada. Los 25 pensums siguen «extraído, pendiente de revisión» y la interfaz no los presenta como oficiales verificados.
5. **PDF.js local.** Se precachea en el service worker; la red solo es respaldo.
6. **Sincronización.** Sin «cuenta» ni «sincronización activa»; fuera de Claude solo se habla de guardado en el dispositivo.
7. **Service worker.** Archivos obligatorios y opcionales separados, `cache: 'reload'` al instalar, solo se guardan respuestas correctas, navegaciones revalidadas y aviso de versión nueva.
8. **Almacenamiento lleno.** Cuando el navegador rechaza el guardado, ahora queda un aviso permanente en la barra lateral (antes solo un toast que el mensaje de éxito siguiente tapaba).

## Estrategia de conservación del historial de pensums
**Principio: nunca se borra una versión sin que el usuario lo decida. El historial no tiene tope de cantidad; su único límite real es el almacenamiento del navegador.** No se describe como «ilimitado» porque `localStorage` suele permitir unos 5 MB en total.

- **Por qué se quitó el tope de 500.** Una versión pesa entre 11 KB y 19 KB (medido sobre los 25 pensums de la biblioteca). 500 versiones serían 5 a 9 MB, más que la cuota del navegador, así que el tope no protegía el almacenamiento y solo habría descartado en silencio las versiones más antiguas al cargar.
- **Uso real.** Una versión nueva se archiva solo cuando el estudiante cambia de carrera, importa un pensum, lo quita, restaura otro, reemplaza datos o los borra. Unas decenas de versiones ocupan menos de 1 MB.
- **Qué pasa si crece.** Con más de 1 MB, la tarjeta «Historial de pensums» muestra el tamaño y recuerda que nada se borra solo y que conviene exportar un respaldo JSON (el JSON incluye el historial). Si el navegador se llena, `persist()` muestra un aviso permanente. Los datos siguen en memoria mientras la pestaña esté abierta.
- **Unión en vez de reemplazo.** «Reemplazar todo», la copia en la nube y «Borrar todos los datos» unen o conservan el historial por `id`.
- **Alternativas descartadas.** Un tope por cantidad (pérdida silenciosa), comprimir versiones antiguas (perdería los PDF importados, que no se pueden regenerar) y borrar automáticamente por antigüedad (el usuario no lo pidió).
- **Pendiente, sin implementar.** Una acción explícita «Quitar versiones antiguas» con confirmación y respaldo previo, si algún día el historial llega a ser un problema. No se añadió porque sería una funcionalidad nueva.

## Resultados
| Prueba | Resultado |
|---|---|
| Índice: instalación nueva y tras borrar todo (estado guardado, campo, `effBase`/honores sin NaN, índice manual, recarga) | 13 ok |
| Historial: más de 500 versiones, aviso de más de 1 MB, almacenamiento lleno | 6 ok |
| Historial: cambiar carrera, PDF, quitar, restaurar, borrar todo, importar | 11 ok |
| Historial básico | 7 ok |
| Días sin clase (asistencia, Inicio, calendario) | 7 ok |
| Validación de LIB_DATA: 25 pensums, 1823 materias, 0 errores, 151 referencias dudosas conservadas | 7 ok |
| Etiquetas de la biblioteca | 25 ok |
| Sincronización (sin Claude, conexión fallida, copia conectada) | 7 ok |
| PWA: instalación, offline, actualización, archivo opcional ausente (5 ejecuciones seguidas) | 8 ok cada vez |
| PDF local sin CDN | 29 ok |
| Funciones nuevas, exportar/importar JSON, migración | 15 ok |
| 390, 768, 1024 y 1440 px (12 secciones): desborde y errores | todo ok |
| Tutorial completo | 39/39 |
| Resto de la batería (asistente, pensum, comparador, demo, tema, móvil, scroll, interfaz) | 0 fallos |

Notas sobre las pruebas:
- Antes de corregir, la prueba de índice falló en tres puntos: campos ausentes en instalación nueva, índice manual conservado tras borrar todo y el campo «Mi índice» vacío pero con `undefined`.
- La prueba de PWA era intermitente (2 de 3 ejecuciones) porque esperaba un tiempo fijo a que se instalara el service worker nuevo; ahora espera hasta 10 s. No era un fallo de la app.
- La prueba de biblioteca ahora exige la etiqueta «pendiente de revisión», porque la decisión anterior de no mostrarla fue reemplazada.

## No verificado
- El aviso «Hay una versión nueva» no se comprobó visualmente.
- Un fallo real de escritura en la copia de la nube (solo se probó la conexión fallida).
- La app instalada en un celular y el artefacto publicado.
- Los PDFs usados son de prueba; no equivalen a documentos oficiales de UNPHU.
