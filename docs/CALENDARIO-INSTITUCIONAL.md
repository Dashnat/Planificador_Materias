# Calendario institucional y calendario personal (Fase 1)

Rama: `feature/separacion-calendario-institucional` (parte de `fix/estabilizacion-inicial`, plan-v48). Esta fase **no** publica, **no** despliega y **no** hace merge.

La app es un proyecto independiente: no es un sistema oficial de la UNPHU. Las fechas institucionales sirven de apoyo y siempre se invita a verificarlas en https://unphu.edu.do/admisiones/calendario.

## 1. Cómo quedaron separadas las dos fuentes

| | Calendario personal | Calendario institucional |
|---|---|---|
| Dónde vive | `S.acad` (clave `planificador-universitario:v2`) | `INST` (en memoria) + copia en la clave **`planificador-universitario:inst-v1`** |
| Quién lo escribe | La persona: formulario, importar PDF, importar texto, copia desde la biblioteca | Solo el proveedor `INST.refresh()` al recibir un JSON válido |
| Editable / borrable | Sí | **No.** Al tocar un evento se abre un detalle de solo lectura |
| Respaldo JSON y copias automáticas | Incluido | **Nunca incluido** (`exportObj()` y `makeBackup()` leen solo `S`) |
| Etiqueta en pantalla | «Personal» (en la cuadrícula, `P`) | «UNPHU» (en la cuadrícula, `U`; borde punteado) |

Nada se mezcla al guardar. La vista del Calendario académico une las dos fuentes **solo al dibujar** (`acOn()`, `acBtn()`, `acItem()`); el cálculo de días sin clases también las consulta por separado (`noClass()`).

### Qué contiene el almacenamiento personal
`S.acad` es una lista de `{id, title, type, date, endDate, note}`. No cambió. `type` es uno de los tipos de `ACT` (inicio, fin, acumulado, evaluacion, pago, inscripcion, feriado, clases, retiro, graduacion, otro). Los datos que ya existían se interpretan como **registros personales heredados**: conservan id, fechas, títulos, tipos y notas, y no ganan ningún campo (no se marcan como oficiales ni verificados). También viven ahí las copias de la biblioteca (`LIB_DATA.calendars`) que la persona haya agregado.

Se agregaron dos preferencias de pantalla en `settings`: `acSrc` (fuente visible: vacío = todas, `unphu` o `personal`) y `acHideInst` (categorías UNPHU ocultas). Son preferencias de vista, igual que `acHide` que ya existía.

### Migración
No hace falta. No se cambió el esquema (`v: 2`) ni se reescribe ningún registro. Se verificó con datos generados por la app plan-v48 real (123 fechas): mismos ids, mismo orden, mismas fechas, títulos, tipos y notas después de abrir, editar, importar y restaurar.

## 2. Proveedor institucional (`INST`)

Código: sección «Calendario institucional UNPHU» de `index.html` (justo antes de `noClass`).

- **Dirección configurable.** Constante `INST_URL_DEFAULT` (hoy vacía) o `window.PLANIFICADOR_CONFIG.calendarioInstitucionalUrl`. Solo se acepta `https://` (y `http://localhost` para desarrollo).
- **Sin dirección → `not_configured`.** No hay petición de red, no se crea caché y no se muestra ninguna fecha oficial. La pantalla lo dice y enlaza el calendario oficial. No se simula ninguna conexión.
- **Estados:** `not_configured`, `idle` (configurado, aún sin cargar), `loading`, `ok` (recién descargado), `cached` (usa la última copia válida; hubo un fallo o aún no se reintenta), `error` (sin copia válida y sin poder cargar).
- **Cuándo consulta:** una vez al abrir la app (~0,7 s), al volver la conexión (`online`) y con el botón «Actualizar / Reintentar».
- **Actualización silenciosa.** La consulta automática nunca muestra avisos: ni toast, ni cuadro de diálogo, ni `Notification` (la app no usa la API de notificaciones ni pide permiso). Si no cambió nada, no se redibuja nada; si hubo cambios, la vista se actualiza sola; si falla, se conserva la copia y no se avisa. El resumen «Cambios: N nuevas, N modificadas, N eliminadas» solo aparece, dentro de la nota del calendario, cuando la persona pulsa «Actualizar». El código del proveedor no llama a `toast`, `msg` ni `alert`.
- **Sin conexión.** La copia guardada se lee de forma síncrona al arrancar (antes de dibujar), así que los eventos se ven desde el primer cuadro, con cualquier filtro de fuente (incluido «UNPHU»), y no desaparecen cuando el intento de red falla. Si el filtro guardado era «UNPHU» o «Personal» pero ya no hay datos institucionales, el filtro se ignora para no esconder las fechas personales.
- **Petición:** `fetch(url, {cache:'no-store', credentials:'omit', headers:{Accept:'application/json'}})`, tiempo máximo 10 s, tamaño máximo 2 MB, máximo 5000 eventos. El servicio debe permitir CORS (`Access-Control-Allow-Origin`).
- **Service worker:** `sw.js` (plan-v49) deja pasar sin cachear toda petición con `Accept: application/json`, así el JSON nunca queda en la caché del SW y siempre llega fresco de la red. La copia offline es la de la app (clave aparte).
- **Conservar la última versión válida.** Ante cualquier fallo (sin conexión, tiempo agotado, HTTP ≠ 200, JSON roto, esquema inválido, `generatedAt` ausente o inválido, lista vacía, versión más antigua que la guardada, misma fecha con contenido distinto) la copia actual no se toca.
- **Control de versiones.** Cada JSON trae `version` y `generatedAt` (obligatorio, ver sección 3). La comparación con la copia guardada se hace con el instante real en milisegundos (número), nunca con texto, y la cadena original se conserva solo para mostrarla:
  1. Fecha **anterior** a la guardada → se rechaza (`stale`).
  2. Fecha **igual** y contenido **idéntico** (mismo `version`, origen y eventos, sin importar el orden) → se acepta como la misma versión: sin cambios, sin error.
  3. Fecha **igual** y contenido **distinto** → se rechaza (`inconsistent`): una misma generación no puede tener dos contenidos.
  4. Fecha **posterior** → se acepta si pasa el resto de validaciones.

  Una respuesta rechazada nunca reemplaza ni borra la copia guardada. Al aceptar una nueva se calcula `diff` por `id`: `nuevos`, `modificados`, `eliminados`, y la pantalla los resume.
- **Duplicados.** Se omiten los `id` repetidos y los eventos idénticos (mismo título, fechas y categoría) con otro id; se cuentan en `report().duplicados`.
- **Caché separada y a prueba de daños.** Clave `planificador-universitario:inst-v1` = `{v, url, fetchedAt, payload}`. Al leerla se vuelve a validar con las mismas reglas estrictas (incluido `generatedAt`); si está dañada, es de otra dirección o no cumple el contrato se ignora: no se carga, no se le inventa una fecha ni se usa la fecha actual para «recuperarla», y no se presenta como versión institucional verificada. Tampoco se borra: la reemplaza la primera respuesta válida del servidor.
- **Depuración:** `window.__inst.report()` → `{estado, url, version, eventos, diff, error, omitidos, duplicados, actualizado, intentado}`; `window.__noClass(fecha)`.

## 3. Esquema del JSON (`unphu-calendar/1`)

```json
{
  "schema": "unphu-calendar/1",
  "version": "2027.1",
  "generatedAt": "2026-12-10T10:00:00Z",
  "source": { "name": "…", "url": "https://…", "pdfUrl": "https://…" },
  "events": [
    {
      "id": "cal-2027-0001",
      "title": "Título original tal como aparece en el documento",
      "category": "Categoría original (texto libre)",
      "section": "Sección del documento",
      "period": "Enero-Abril 2027",
      "start": "2027-01-12",
      "end": "2027-01-15",
      "year": 2027,
      "sourceUrl": "https://…",
      "pdfUrl": "https://…",
      "extractedAt": "2026-12-10",
      "publishedAt": "2026-12-01",
      "status": "validated",
      "affectsClasses": true
    }
  ]
}
```

Obligatorios: `schema`, `version`, `generatedAt`, `events` (no vacía) y en cada evento `id` (`[A-Za-z0-9_.:-]`, ≤ 80), `title` (≤ 200), `start` (`AAAA-MM-DD` real). Todo lo demás es opcional.

**`generatedAt` (obligatorio, estricto).** Debe existir, ser texto no vacío y tener exactamente la forma ISO 8601 en UTC `AAAA-MM-DDTHH:mm:ssZ`, con milisegundos opcionales de 3 dígitos `AAAA-MM-DDTHH:mm:ss.sssZ`. Ejemplos válidos: `2026-12-16T20:31:37Z`, `2026-12-16T20:31:37.250Z`. Además de la forma se comprueba que fecha y hora existan de verdad (día real del calendario incluido el 29 de febrero bisiesto; hora 00–23, minuto y segundo 00–59); no se usa `Date.parse()`, que acepta textos ambiguos. Se rechazan, entre otros: campo ausente, `null`, texto vacío, `2026-12-16`, `2026-12-16 20:31:37`, `2026-12-16T20:31:37` (sin zona), `+00:00` en lugar de `Z`, `16/12/2026`, `2026-02-30T20:31:37Z`, `2026-12-16T25:30:00Z`, `24:00:00`, espacios sobrantes y valores que no son texto.

*Por qué es obligatorio:* es lo único que permite saber si una respuesta es más antigua que la copia guardada. Si fuera opcional, un servidor o caché intermedio con una respuesta vieja **sin** esa fecha saltaría la comprobación y pisaría una copia reciente. Un `generatedAt` inválido rechaza **todo** el documento (no se aceptan eventos sueltos). No hay migración de esquema: sigue siendo `unphu-calendar/1`.

Reglas de validación por evento (si falla, se omite **ese** evento y se cuenta; si todos fallan se rechaza el archivo):
- `end` ≥ `start` (si es igual se ignora).
- `affectsClasses`, si viene, debe ser booleano; ausente = `false`.
- `status`: solo `validated` cuenta como validado; cualquier otro valor = sin validar.
- Las URL deben empezar por `https://`; si no, se descartan (no se inventan enlaces). `pdfUrl` solo existe si viene en los metadatos.
- Los textos se limpian de caracteres de control y se escapan al mostrarlos (probado con HTML/`<script>` en título y categoría).

**Lo que suspende clases.** Solo un evento con `status: "validated"` **y** `affectsClasses: true`. Pagos, admisiones, matriculación, graduaciones y demás categorías no suspenden clases a menos que la fuente lo marque expresamente.

## 4. Categorías

Se conserva siempre el título y la categoría **originales**. Además, cada evento se agrupa en una clave normalizada para filtrar:

Cada categoría oficial tiene **su propio color** (filtro, etiqueta, cuadrícula), con distancia de color mínima ≈ 28 (ΔE) entre las 14, y ≈ 39 entre admisiones, graduaciones, pagos y vacaciones. El texto de la etiqueta cambia a blanco u oscuro para mantener contraste ≥ 4.5. Los colores de los tipos personales no cambian.

| Categoría | Color | Categoría | Color |
|---|---|---|---|
| Admisiones | `#1d5fd6` | Retiro de asignaturas | `#a61e1e` |
| Acogida | `#5f27ce` | Actas de notas | `#78bf23` |
| Reingreso y cambio de carrera | `#1ec962` | Evaluaciones | `#f06418` |
| Validación de carga horaria | `#a12855` | Pagos | `#d9a400` |
| Matriculación | `#779227` | Vacaciones | `#0ca678` |
| Docencia | `#2199cb` | Graduaciones | `#9c36b5` |
| UNPHU Virtual | `#a26836` | Otras (cualquier categoría desconocida) | `#868e96` |

Admisiones · Acogida · Reingreso y cambio de carrera · Validación de carga horaria · Matriculación · Docencia · UNPHU Virtual · Retiro de asignaturas · Actas de notas · Evaluaciones · Pagos · Vacaciones · Graduaciones (incluye «Graduaciones Extraordinarias» u otras variantes, que mantienen su nombre original).

Cualquier otra categoría —o un evento sin categoría— va al grupo **«Otras»**, que nunca se oculta por defecto y muestra el nombre original en cada evento. **Para agregar una categoría nueva no hay que cambiar el esquema:** basta enviarla como texto en `category`. Si se quiere un filtro propio, se agrega una línea a `INST_CATS` (clave, nombre, patrón, color) en `index.html`.

## 5. Cómo conectar una fuente central más adelante

El proveedor solo necesita **una URL estable que devuelva el JSON de arriba**. Sirve cualquiera de estas, sin reescribir la app:
1. Un archivo público (GitHub Pages / Firebase Hosting) con el JSON.
2. Una Firebase Function HTTP que lea Firestore y devuelva el mismo JSON (con CORS).
3. Un proceso aparte que extraiga el PDF oficial, lo revise y publique el JSON (esa extracción automática **no** está implementada aquí).

Pasos: publicar el JSON → poner la URL en `INST_URL_DEFAULT` → publicar la app. Sin cuentas, sin backend en la app y sin cambiar el calendario personal.

## 5b. Posibles coincidencias (sin fusionar)

Si un evento institucional tiene el **mismo título** (sin distinguir mayúsculas, tildes ni puntuación) y la **misma fecha de inicio** que una fecha personal, ambos muestran una marca discreta «Posible coincidencia» (texto pequeño, borde punteado, con una explicación al pasar el cursor); en la cuadrícula la fecha lleva un subrayado fino. El detalle institucional y el formulario de la fecha personal lo explican. **No se elimina, modifica ni fusiona nada**; ambos registros se conservan. Si la persona cambia el título o la fecha de su evento, la marca desaparece. Sin datos institucionales no hay marcas.

## 6. `LIB_DATA.calendars`

Se conserva intacto (1 calendario: «Calendario académico 2027», 117 fechas, estado `extraido` = pendiente de revisión). No se presenta como fuente en tiempo real. El botón ahora dice **«Agregar una copia personal a mi calendario académico»** y aclara que no es una sincronización: las fechas pasan a `S.acad`, se pueden editar o borrar y no se actualizan solas. Importar de nuevo no duplica (se compara título + fecha).

## 7. Qué quedó pendiente

- No existe todavía una fuente central ni el proceso que extrae/valida el PDF oficial. La página https://unphu.edu.do/admisiones/calendario no ofrece un PDF enlazado que se pueda usar como `pdfUrl`, así que no se puso ninguno.
- Si alguien ya importó el calendario oficial a su calendario personal y más tarde se conecta la fuente central, verá la fecha dos veces (una «Personal», una «UNPHU»). No se deduplica a propósito para no tocar datos personales; se puede ofrecer como mejora.
- El tutorial del calendario no menciona los filtros de fuente (solo aparecen cuando hay datos UNPHU).
- Hallazgo previo (no se tocó): el importador de texto lee «del 29 de marzo al 4 de abril de 2027» como 2026-03-29 → 2027-04-04 (un año sin clases). Con el año escrito en ambas fechas funciona. Conviene corregirlo en una fase aparte.
