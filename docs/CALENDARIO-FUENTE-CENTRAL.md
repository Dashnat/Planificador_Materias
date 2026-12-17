# Fuente central del calendario institucional (Fase 2)

Rama: `feature/fuente-central-calendario` (parte de `0255bc4`). Esta fase **no** modifica `main`, **no** despliega, **no** conecta Firebase, **no** toca `S.acad`, **no** cambia el contrato `unphu-calendar/1` y **no** muestra notificaciones. Las secciones 0–8 describen el extractor (Fase 2); la sección 9 en adelante, la **publicación centralizada y su actualización diaria**, que se agregó después y sí conecta la app (`index.html`, solo la parte institucional: dirección estable y frecuencia de consulta).

## 0. Alcance de esta primera versión

**Solo cubre la vista de Santo Domingo** de la página oficial. La vista de La Vega **no** forma parte de esta versión: no se captura, no se procesa, no se exige y su ausencia no bloquea ninguna actualización. (Cloudflare responde con un desafío a la URL `?campus=la-vega` y también al pulsar la pestaña «La Vega»; se probó por URL, dos veces, y por pestaña, una, y no se intenta de nuevo.) Cualquier URL con parámetros —incluido `?campus=la-vega`— es rechazada por la protección de URL de la captura.

Los datos embebidos de la página traen también las convocatorias POMA/PACE de La Vega; **no se incorporan**. Si más adelante se amplía el alcance, será una decisión aparte.

## 1. Fuente única

Solo se usa lo que muestra la página oficial en el momento de cada extracción:

**https://unphu.edu.do/admisiones/calendario**

No se comparan PDFs, no se buscan versiones históricas y no se consultan otros portales para completar fechas. (Los dos PDF de `tests/fixtures/calendar/*.pdf` quedaron como evidencia de una comprobación previa; esta fase no los usa.)

La página tiene dos capas, ambas parte de la misma dirección:

| Capa | Qué es | Para qué se usa |
|---|---|---|
| **Tablas visibles** (DOM) | Las seis secciones (Admisiones, Matriculación, Académico, Pruebas, Graduaciones, Pagos). Las «pestañas» son anclas de desplazamiento: las seis secciones ya están en el DOM. | Fuente de todos los eventos, **excepto** POMA/PACE. |
| **Datos embebidos** (payload RSC de Next.js dentro del HTML) | Registros con `label`, `category`, `date`, `endDate`, `campus`, `featured`, `createdAt`, `updatedAt`, `id`. | Fuente de **POMA/PACE de Santo Domingo** (la tabla solo resume) y cotejo de que cada fecha visible tiene su registro. |

## 2. Cómo ejecutar (desde la raíz del repositorio)

```powershell
# Construir desde una instantánea ya guardada (sin red)
python -m tools.calendar.run --snapshot tests/fixtures/calendar/web-2026-12-16-santo-domingo --out data/calendar

# Capturar la página oficial ahora (Playwright + Edge o Chrome con ventana) y construir.
# Una sola navegación, a la URL de Santo Domingo sin parámetros (ver snapshot.py)
python -m tools.calendar.run --live --out data/calendar

# Pruebas (sin red)
python -m unittest discover -s tests/calendar -t . -v
```

Códigos de salida: `0` publicado o sin cambios · `2` bloqueado por la compuerta · `3` abortado (captura o estructura). Requiere Python 3.11, y para `--live` el paquete `playwright`. Las pruebas de contrato usan Node (extraen `instValidate` de `index.html` sin modificarlo).

**Cloudflare.** La página responde 403 con un desafío a los navegadores sin ventana; con ventana carga normal. La captura usa ventana y **nunca intenta saltar un desafío o CAPTCHA**: si aparece, aborta (`CaptureError`).

**Captura segura.** `capture()` no sobrescribe: si la carpeta ya contiene archivos de una captura, falla antes de abrir el navegador. Escribe con modo exclusivo, y `meta.json` va de último (sin él no hay instantánea utilizable). Tras el `goto` comprueba la URL final y toda la cadena de redirecciones: HTTPS, dominio exactamente `unphu.edu.do`, ruta exactamente `/admisiones/calendario`, sin parámetros ni fragmento.

## 3. Salidas (`data/calendar/`)

| Archivo | Contenido |
|---|---|
| `latest.json` | **Última versión válida** (contrato `unphu-calendar/1`, sin campos nuevos). Solo se reemplaza de forma atómica y tras guardar la anterior en `history/`. |
| `latest.evidence.json` | Archivo lateral de procedencia: por evento, de dónde salió; URL, fecha de captura, navegador, hashes de la instantánea, alcance (`scope`) e incidencias. |
| `history/` | Versiones anteriores, nunca sobrescritas. |
| `candidates/<fecha>/` | `candidate.json`, `candidate.evidence.json`, `review.md` (o `abort.json`) de cada corrida, publicada o no. |
| `snapshots/<fecha>/` | Instantánea capturada con `--live` (HTML servido + DOM renderizado + `meta.json`). |
| `decisions.json` | Aprobaciones manuales (ver §6). |

### Procedencia por evento (archivo lateral)

- **Eventos de tabla:** vista, pestaña, fila, columna/período, `indicadorVerde` (`inicio`, `final`, `encabezado`: si la página pinta en verde `#439441` las celdas de fecha y el encabezado de ese período), `recintoEnDatos` (los recintos que declaran los datos embebidos para esa fila y fecha; `[null]` = la página no declara recinto) y `alcance`.
- **POMA/PACE:** `recordId` del registro embebido, `campus`, `program`, `createdAt`, `updatedAt`, `featured` e `indicadorVerde` de la celda de la tabla visible que muestra esa misma fecha (`null` si la tabla no la muestra).

## 4. Reglas del contenido

- Se extraen **todas las categorías** de la vista de Santo Domingo. Los eventos que la página no asocia a un recinto se incluyen tal cual; **no se les inventa recinto** (ni en el título ni en el contrato).
- Todos los eventos salen con `affectsClasses: false` y `status: pending`. Un evento pasa a `validated` **solo** si lo apruebas en `decisions.json`; POMA/PACE nunca.
- `category` conserva la pestaña original de la página («Académico», «Pruebas»…). El subgrupo informativo (Acogida, Docencia, Vacaciones…) va en `section` (reglas en `tools/calendar/category_map.json`). El filtro de la app reconoce los seis apartados por el nombre completo de `category` (`INST_CATS` e `instCat` en `index.html`); `section` solo se usa si `category` viene vacía, y un subgrupo nunca cambia el apartado.
- `period` es el encabezado que muestra la página («Enero-Abril»), sin inferir año; `year` sale de la fecha de inicio.
- Un evento de una sola fecha (inicio = final) se publica sin `end`.
- Se excluye por regla el registro de prueba «example message» y queda en el reporte.
- `ids` estables: `web-<sección>-<hash>` para tablas, `poma-<id del registro embebido>` para POMA/PACE.

## 5. POMA/PACE

La tabla visible de Pruebas muestra solo 2 filas POMA/PACE de Santo Domingo; las convocatorias completas están en los datos embebidos de la misma página. Cada registro de Santo Domingo es un evento (programa, fecha). **Solo se publican si pasan las comprobaciones**; si falla cualquiera, POMA/PACE se excluye de esa actualización, se documenta la incidencia y **no se bloquean las demás categorías**:

1. Hay datos embebidos legibles con registros POMA/PACE de Santo Domingo.
2. Cada registro es válido y su `campus`/categoría/programa son coherentes con su título (un registro cuyo recinto y título discrepan, o sin recinto ni título reconocible, excluye POMA/PACE).
3. Todas las fechas caen en el mismo año que muestra la página.
4. Cada fecha POMA/PACE visible en una tabla existe en los datos embebidos.
5. No hay convocatorias repetidas (programa, fecha).
6. No hay menos convocatorias por programa que en la última versión publicada (solo se comparan las de Santo Domingo).

Los registros de otros recintos se ignoran por completo (ni se validan ni cuentan). La página no declara un total de convocatorias, así que **no se puede demostrar completitud absoluta**: solo se detecta lo detectable (1–6).

## 6. Compuerta de publicación

La completitud se evalúa **solo sobre la vista de Santo Domingo**.

| Situación | Efecto |
|---|---|
| Error de captura, descarga, lectura o cambio de estructura (sección/columna que falta o sobra, vista de Santo Domingo ausente) | **Aborta** (`3`); `latest.json` intacto. |
| Contradicción de fechas para una misma actividad dentro de la página; fin anterior al inicio; celda incompleta o ilegible; fecha visible sin registro embebido; la página no muestra Santo Domingo seleccionado; pérdida de más del 20 % de los eventos de la versión anterior; instantánea marcada como sintética | **Bloquea** (`2`): no se publica; el candidato y `review.md` quedan en `candidates/`. |
| Fallo de POMA/PACE (§5) | Se excluye POMA/PACE y se publica el resto. |
| Candidato más antiguo que `latest.json`, o misma `generatedAt` con contenido distinto, o incumple el contrato | Bloquea. |
| Mismo contenido que `latest.json` | `unchanged`: no se escribe nada. |
| Evento completo y sin contradicción | Se publica `pending` / `affectsClasses: false`. |
| Falta la vista de La Vega o cualquier otra | **No hace nada**: no es requisito. Si una instantánea trae otras vistas, se ignoran. |

`decisions.json`: `{"validate": [{"id": "web-…", "by": "quién", "at": "AAAA-MM-DD", "note": "…"}]}`. Sin `by` y `at` se ignora. Las decisiones no pueden desbloquear una versión bloqueada ni validar POMA/PACE.

## 7. Fixtures

| Carpeta | Qué es |
|---|---|
| `tests/fixtures/calendar/web-2026-12-16-santo-domingo/` | **Captura REAL y completa** de la vista de Santo Domingo (2026-12-16 22:46:07Z, HTTP 200, Edge 159.0.4402.55): `santo-domingo.raw.html`, `santo-domingo.dom.html` y `meta.json` con URL, fecha, estado, navegador y SHA-256. |
| `tests/fixtures/calendar/web-2026-12-16/` | Primera captura real, **parcial** (solo las dos capas de Santo Domingo, sin `meta.json`). Se conserva como evidencia; una prueba confirma que su contenido (tablas y 142 registros embebidos) coincide con el de la completa. Los bytes difieren entre las dos capturas (no se analizó por qué; el contenido es el mismo). |
| `tests/fixtures/calendar/web-sintetica-2026-12-16/` | **Datos artificiales** para probar fallos controlados (`meta.synthetic = true`, `LEEME-SINTETICO.txt`). `build()` los marca `instantanea_sintetica` y **no los publica** salvo en pruebas. Trae también archivos de La Vega de un diseño anterior; se ignoran. |

## 8. Qué no está verificado

- **Alcance por recinto:** la mayoría de los eventos que muestra la vista de Santo Domingo no declara recinto en los datos embebidos; se publican tal cual, sin asumir si aplican o no a otros recintos.
- **Completitud de POMA/PACE:** ver §5.
- **Formato de los datos embebidos:** es interno de Next.js y puede cambiar sin aviso; en ese caso POMA/PACE se excluye y se registra.
- **Cloudflare:** la captura automática depende de que el navegador con ventana no reciba el desafío; puede fallar sin que sea un error del extractor (aborta y conserva la última versión).
- Las tablas no declaran el año de cada columna; se toma de las fechas.
- Un cambio legítimo grande (más del 20 % de eventos retirados) bloquea hasta revisión manual.
- «Indicador verde»: se conserva lo que la página pinta (`#439441`), pero no se interpreta su significado (en la captura coincide con la columna Enero-Abril).

## 9. Publicación centralizada y actualización automática

```
GitHub Actions (1 vez al día, o a mano)
  └─ tools.calendar.run --live ──► página oficial (solo Santo Domingo), UNA navegación
        └─ build + compuerta ──► candidato validado
              └─ publication.publish_generation ──► generación nueva e inmutable
                    └─ rama «calendario-publicado»  ──►  latest.json (URL estable)  ◄── UniTrack
```

No hay un segundo extractor: es el mismo `tools/calendar/` de las secciones anteriores, con un modo nuevo (`--publish`).

### 9.1 Dónde se publica (y por qué)

| Opción | Veredicto |
|---|---|
| **Rama huérfana `calendario-publicado` del mismo repositorio + `raw.githubusercontent.com`** (elegida) | No depende de que GitHub Pages esté activado (no se puede comprobar desde aquí y la app puede estar publicada de otra forma). El flujo solo necesita `contents: write`. Cada publicación es un commit: queda la historia completa y nada se pierde. Es un archivo estático con `Access-Control-Allow-Origin: *`. Contras: la CDN de GitHub guarda cada archivo ~5 min (`max-age=300`), el tipo de contenido es `text/plain` (la app lee el texto y lo analiza, funciona) y, si el repositorio se hiciera privado, la URL dejaría de ser pública. |
| GitHub Pages | Pide activar Pages, `pages: write` y `id-token: write`, y cada despliegue **reemplaza** todo el sitio: la inmutabilidad dependería de conservar copias aparte. Es una buena opción más adelante (la estructura de `publicacion/` sirve tal cual); no se asume. |
| Commits en `main` | Descartado: ensucia la rama principal con datos y exige permisos de escritura sobre ella. |
| Adjuntos de un *release* | Descartado: sin CORS asegurado y sin dirección estable que apunte siempre a la última. |
| Firebase / servidor propio | Fuera de alcance de esta etapa. |

**Dirección estable que usa UniTrack:**

`https://raw.githubusercontent.com/Dashnat/Planificador_Universitario/calendario-publicado/latest.json`

Está en `INST_URL_DEFAULT` (`index.html`). Se puede sustituir sin tocar el código con `window.PLANIFICADOR_CONFIG = {calendarioInstitucionalUrl: '…'}`; una cadena vacía desconecta el calendario. **Hasta que el flujo se ejecute por primera vez la rama no existe y la dirección responde 404**: la app lo trata como «todavía no se ha publicado», muestra un aviso discreto y no pierde nada (ver §9.7).

### 9.2 Estructura de una publicación (la rama `calendario-publicado`)

```
current.json                 ← el puntero: la ÚNICA fuente de verdad de qué generación está vigente
latest.json                  ← copia byte a byte de generations/<id>/calendar.json (la URL estable que lee la app)
generations/<id>/
    calendar.json            ← contrato unphu-calendar/1, sin campos nuevos
    evidence.json            ← procedencia por evento (unphu-calendar-evidence/1)
    manifest.json            ← unphu-calendar-manifest/1: huellas, versión de contrato, fecha, procedencia, validación
LEEME.txt  .gitignore  .nojekyll
.lock/  .staging/            ← trabajo interno; nunca se versiona
```

- **Identificador de generación:** `<generatedAt compacto>-<8 primeros caracteres del SHA-256 de calendar.json>`, p. ej. `20261216T225030Z-6c12809b`. Depende del contenido: el mismo contenido da el mismo id.
- **Manifiesto:** `generation`, `previous`, `createdAt`, `contract` (`schema`, `version`, `generatedAt`), `files` (SHA-256 y tamaño de `calendar.json` y `evidence.json`), `counts` (eventos totales y por categoría), `provenance` (URL oficial, alcance `santo-domingo`, fecha de captura, navegador, datos de la ejecución de GitHub: repositorio, flujo, id de ejecución, evento, commit — solo variables conocidas, nunca el entorno completo — e `interpretacion` de la vigencia: ninguna) y `validation` (`status`, lista de comprobaciones, incidencias por gravedad, `pomaIncluded`/`pomaExcluded`).
- **Vigencia:** el indicador verde de la página (`indicadorVerde`) se conserva **por evento** en `evidence.json`, y el manifiesto cuenta cuántos eventos lo traen. No se interpreta ni se deduce que un evento «esté vigente» por tener fecha pasada.
- **Inmutables:** una generación publicada no se modifica ni se sobrescribe (los archivos se dejan de solo lectura; si el directorio ya existe con otro contenido se aborta con `ImmutableError`; si existe idéntico se reutiliza). El flujo vuelve a comprobarlo con `git diff` antes de subir.

### 9.3 Cómo se publica una generación (atómico)

`publication.publish_generation()`, bajo un bloqueo exclusivo (`.lock/`, con recuperación de bloqueos huérfanos a los 30 min):

1. Se lee la publicación vigente y se **verifica a fondo** (huellas, correspondencia, contrato). Si ya está dañada, no se publica encima (`PublicationError`).
2. Se evalúa el candidato con la misma compuerta de la §6. Sin cambios reales → `unchanged`: no se escribe nada. Bloqueado → no se escribe nada.
3. Se escribe la generación completa en `.staging/` (con `fsync`) y se **verifica**: archivos exactos, JSON válido, contrato, huellas del manifiesto, id coherente, evidencia ↔ calendario (mismos eventos, misma versión y fecha, alcance Santo Domingo, fuente oficial, no sintética, sin incidencias que bloqueen).
4. Se mueve a `generations/<id>/` (un solo `rename`) y se deja de solo lectura.
5. Se reemplaza `current.json` (`os.replace`, atómico) y después `latest.json`.

Garantías: la app **solo lee `latest.json`**, que siempre es una copia íntegra de una sola generación, así que nunca recibe un calendario de una generación y una evidencia de otra. Si el proceso se corta entre 4 y 5, lo vigente no cambia; si se corta entre el puntero y `latest.json`, la siguiente ejecución (o `publication verify --repair`) reconstruye `latest.json` desde el puntero. En el flujo, todo se sube en **un solo commit** y un `git push` normal (nunca forzado): si dos ejecuciones compitieran, la segunda subida se rechaza. Además el flujo tiene `concurrency` para que nunca haya dos a la vez.

### 9.4 Qué hace el flujo (`.github/workflows/calendario-institucional.yml`)

- **Cuándo:** una vez al día (`17 9 * * *`, 09:17 UTC) y a mano (`workflow_dispatch`).
- **Permisos:** ninguno por defecto; el único trabajo pide solo `contents: write` (subir la rama `calendario-publicado`). Usa únicamente `github.token`, ningún secreto propio; solo acciones oficiales `actions/*` con versión mayor fija; no usa `pull_request` ni datos externos en los comandos; `timeout-minutes: 20`; `runs-on: ubuntu-24.04`.
- **Pasos:** descargar el código → Python 3.11 → `pip install -r tools/calendar/requirements.txt` (Playwright fijado) + Chrome y `xvfb` (la captura usa ventana, que en el servidor es una pantalla virtual) → descargar la rama de publicación (o iniciarla si no existe) → verificar a fondo lo ya publicado → `python -m tools.calendar.run --live --channel chrome --publish publicacion --decisions data/calendar/decisions.json` → resumen en la pestaña del trabajo → verificar de nuevo y comprobar con `git diff` que no cambió ninguna generación → si hay cambios reales, un commit y un `git push` de la rama; si no, «Sin cambios reales» y no se publica nada → guarda el informe (`review.md`, candidatos) como artefacto 14 días.
- **Si algo falla** (código 2 o 3: captura, Cloudflare, cambio de estructura, validación, publicación dañada): no se sube nada, el trabajo termina en rojo con un resumen claro y **la última generación válida sigue vigente**.
- **Importante:** GitHub solo ejecuta los flujos programados (y permite lanzarlos a mano) cuando el archivo está en la **rama por defecto**. Mientras esté solo en `feature/fuente-central-calendario` no se ejecutará. Y desactiva los programados tras 60 días sin actividad en el repositorio.

### 9.5 Actualizar a mano, revisar errores y recuperar

```powershell
# Lanzar la actualización ahora: GitHub → pestaña Actions → «Calendario institucional (actualización diaria)» → Run workflow

# Revisar una publicación descargada (clonar la rama) – no cambia nada
git clone --branch calendario-publicado https://github.com/Dashnat/Planificador_Universitario.git publicacion
python -m tools.calendar.publication status publicacion
python -m tools.calendar.publication verify publicacion --deep      # código 0 = correcta, 4 = dañada

# Extraer y publicar desde tu equipo (misma lógica que el flujo; luego sube con git add/commit/push de la rama)
python -m tools.calendar.run --live --out work --publish publicacion
```

- **Revisar un error:** abre la ejecución en Actions → «Resumen» (código de salida y últimas líneas) y el artefacto `informe-extraccion` (`candidates/<fecha>/review.md` o `abort.json`). Códigos: `0` publicado o sin cambios · `2` bloqueado por la compuerta (el `review.md` dice por qué) · `3` abortado.
- **Volver a una publicación anterior:** *no* se revierte el commit (la app rechaza un calendario con fecha de generación anterior a la que ya guardó, para no retroceder sola). En su lugar se **republica el contenido de una generación vieja como una generación nueva**:

  ```powershell
  python -m tools.calendar.publication restore publicacion <id-de-la-generación> 
  cd publicacion; git add -A; git commit -m "Restaurar <id>"; git push origin HEAD:calendario-publicado
  ```

  La nueva generación queda enlazada (`provenance.restauradaDe`) y la historia no se reescribe. `restore` se niega si la generación elegida está dañada.
- **Si Cloudflare bloquea al extractor** (la captura aborta con «403»/«desafío»): el extractor **no** intenta saltarlo (ni CAPTCHAs, ni cambiar de IP, ni otros portales). No se publica nada y la última versión sigue vigente; la app seguirá mostrando la última copia. Qué hacer: (1) esperar a la siguiente ejecución, a veces es pasajero; (2) lanzar la captura desde un equipo con ventana normal (el último comando del bloque anterior) y subir la rama como arriba; (3) si ocurre siempre en GitHub, se puede pedir a la UNPHU un acceso permitido o un ejecutor propio (*self-hosted runner*): decisión del propietario, no del código. No se cambió el alcance (La Vega sigue fuera).
- **Comprobar que UniTrack usa la última versión válida:** compara `version` en `https://raw.githubusercontent.com/Dashnat/Planificador_Universitario/calendario-publicado/latest.json` (o `current.json` → `generation`) con la que muestra la app en el aviso del calendario académico («versión …, actualizado el …») o con `window.__inst.report().version` en la consola del navegador (`estado` debe ser `ok` o `cached`). Puede tardar hasta ~5 min en reflejar un cambio por la caché de GitHub y la app consulta como mucho cada 6 h (el botón «Actualizar» fuerza la consulta).

### 9.6 Cómo consulta la app

- **Frecuencia:** al abrir, solo si no hay copia o tiene más de 6 h; al volver la conexión o a la pestaña, igual; y **nunca** dos intentos automáticos seguidos en menos de 10 min. El botón «Actualizar / Reintentar» siempre consulta. Una app abierta días enteros se actualiza al volver a verla. Como el servidor cambia una vez al día y solo cuando hay cambios reales, no hay «versiones nuevas» sin cambios.
- **Petición:** `fetch` con `cache: 'no-store'`, `credentials: 'omit'`, `Accept: application/json`, 10 s de tiempo máximo, 2 MB máximo. Solo `https://` (o `http://localhost` en desarrollo); una respuesta que llegue por una redirección insegura se rechaza.
- **Reintento razonable:** una sola vez, a los 2 s, solo ante tiempo agotado o HTTP 5xx. No se reintenta un 404, un JSON malo, un contrato incompatible ni la falta de red (el evento `online` ya vuelve a intentar al reconectar).
- **Validación antes de usar:** contrato `unphu-calendar/1`, `generatedAt`, eventos válidos, sin duplicados, fecha no anterior a la guardada, misma fecha ⇒ mismo contenido.
- **Sin conexión / fallos:** se conserva siempre la última copia válida (`planificador-universitario:inst-v1`, sin cambiar) y se sigue mostrando; sin copia previa, el estado es `error` con un aviso claro («Tus fechas personales no se ven afectadas»). Un fallo de red **no borra** la copia.
- **Separación:** lo institucional vive en `INST` y en su clave aparte; es de solo lectura y no entra en `S.acad`, ni en las exportaciones, ni en los respaldos, ni en los datos personales. Un evento institucional llega `pending` y sin suspender clases salvo validación manual (`decisions.json`).

### 9.7 Configuración externa pendiente (la hace el propietario del repositorio)

1. **Fusionar el flujo a la rama por defecto (`main`)** — sin esto GitHub no lo programa ni deja ejecutarlo a mano.
2. **Actions habilitado** en el repositorio y, si la organización restringe el token, permitir que el flujo escriba contenido (`Settings → Actions → General → Workflow permissions`). El flujo ya pide `contents: write` por su cuenta.
3. **Primera ejecución manual** (Run workflow) para crear la rama `calendario-publicado`. Comprobar que la dirección estable responde con el JSON. **Es la primera vez que la captura corre en GitHub**: si Cloudflare la bloquea, ver §9.5.
4. Si hay reglas de protección de ramas por patrón (`*`), excluir `calendario-publicado` o permitir al bot de Actions subir.
5. **Publicar la app** con la nueva dirección por defecto (esta rama no despliega nada).
6. Si el repositorio cambia de nombre, actualizar la constante `INST_URL_DEFAULT` y probar la dirección.
7. Opcional: GitHub Pages como segunda vía; no es necesario.

### 9.8 Qué está probado y qué no

Probado en esta etapa (sin red): generación, inmutabilidad, puntero atómico y cortes simulados, correspondencia manifiesto/calendario/evidencia, manipulaciones, sin cambios, cambio real, fallos y bloqueos conservando lo vigente, POMA/PACE, concurrencia (hilos y procesos), restauración, flujo de `git` con un remoto local (incluida una subida concurrente rechazada), texto del flujo de Actions (permisos, horario, concurrencia, sin push forzado, con mutaciones), y la app real contra un servidor simulado con las cabeceras de GitHub (carga, caché, sin conexión, 18 respuestas malas, frecuencia, separación, exportación y respaldos).
**No probado:** la ejecución del flujo dentro de GitHub (no se puede desde aquí), el comportamiento de Cloudflare frente a los servidores de GitHub, la lectura real desde `raw.githubusercontent.com` (la rama aún no existe), y la obligación de CORS: las pruebas usan un servidor simulado y Playwright agrega el encabezado a toda respuesta simulada; que GitHub lo envía (`Access-Control-Allow-Origin: *`) se comprobó a mano sobre otro archivo del repositorio.
