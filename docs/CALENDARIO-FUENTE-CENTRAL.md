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

**Captura segura.** `capture()` no sobrescribe: si la carpeta ya contiene archivos de una captura, falla antes de abrir el navegador. Escribe con modo exclusivo, y `meta.json` va de último (sin él no hay instantánea utilizable). Tras el `goto` comprueba la URL final y toda la cadena de redirecciones: HTTPS, dominio exactamente `unphu.edu.do`, ruta exactamente `/admisiones/calendario`, sin parámetros ni fragmento. Única tolerancia (9.10): la URL de la **página** puede llevar un momento el parámetro temporal de la comprobación de Cloudflare, y antes de leer nada tiene que volver a la URL canónica.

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
LEEME.txt  .gitignore  .gitattributes  .nojekyll
.lock/  .staging/  .tmp-*  ← trabajo interno; nunca se versiona (se limpia solo si queda abandonado más de 1 h)
```

- **Identificador de generación:** `<generatedAt compacto>-<8 primeros caracteres del SHA-256 de calendar.json>`, p. ej. `20261216T225030Z-6c12809b`. Depende del contenido: el mismo contenido da el mismo id.
- **Manifiesto:** `generation`, `previous`, `createdAt`, `contract` (`schema`, `version`, `generatedAt`), `files` (SHA-256 y tamaño de `calendar.json` y `evidence.json`), `counts` (eventos totales y por categoría), `provenance` (URL oficial, alcance `santo-domingo`, fecha de captura, navegador, datos de la ejecución de GitHub: repositorio, flujo, id de ejecución, evento, commit — solo variables conocidas, nunca el entorno completo — e `interpretacion` de la vigencia: ninguna) y `validation` (`status`, lista de comprobaciones, incidencias por gravedad, `pomaIncluded`/`pomaExcluded`).
- **Vigencia:** el indicador verde de la página (`indicadorVerde`) se conserva **por evento** en `evidence.json`, y el manifiesto cuenta cuántos eventos lo traen. No se interpreta ni se deduce que un evento «esté vigente» por tener fecha pasada.
- **Inmutables:** una generación publicada no se modifica ni se sobrescribe (los archivos se dejan de solo lectura; si el directorio ya existe con otro contenido se aborta con `ImmutableError`; si existe idéntico se reutiliza). `tools/calendar/gitpub.py stage` vuelve a comprobarlo contra git antes de subir: bajo `generations/` solo se aceptan archivos **nuevos**; cualquier modificación, borrado, enlace simbólico o archivo suelto detiene la subida.

### 9.3 Cómo se publica una generación (atómico)

`publication.publish_generation()`, bajo un bloqueo exclusivo (`.lock/`, con recuperación de bloqueos huérfanos a los 30 min):

1. Se lee la publicación vigente y se **verifica a fondo**: forma completa del puntero (campos, tipos, formatos), huellas, rutas y tamaños que el puntero declara frente a los archivos de la generación que señala, contrato, cadena `previous` y correspondencia entre archivos. `current_state()`, `reconcile()`, `check_pointer()` y `verify` aplican la **misma** comprobación del puntero frente a la generación (antes `current_state`/`reconcile` solo miraban la generación). Si algo no cuadra, no se publica encima (`PublicationError`).
2. Se evalúa el candidato con la misma compuerta de la §6. Sin cambios reales → `unchanged`: no se escribe nada. Bloqueado → no se escribe nada.
3. Se escribe la generación completa en `.staging/` (con `fsync`) y se **verifica**: archivos exactos, JSON válido, contrato, huellas del manifiesto, id coherente, evidencia ↔ calendario (mismos eventos, misma versión y fecha, alcance Santo Domingo, fuente oficial, no sintética, sin incidencias que bloqueen).
4. Se mueve a `generations/<id>/` (un solo `rename`) y se deja de solo lectura.
5. Se reemplaza `current.json` (`os.replace`, atómico) y después `latest.json`.

Garantías: la app **solo lee `latest.json`**, que siempre es una copia íntegra de una sola generación, así que nunca recibe un calendario de una generación y una evidencia de otra. Si el proceso se corta entre 4 y 5, lo vigente no cambia; si se corta entre el puntero y `latest.json`, la siguiente ejecución (o `publication verify --repair`) reconstruye `latest.json` desde el puntero. En el flujo, todo se sube en **un solo commit** y un `git push` normal (nunca forzado) a `refs/heads/calendario-publicado`; después se comprueba que el remoto quedó en ese commit. Si dos ejecuciones compitieran, la segunda subida se rechaza y no pisa nada. Además el flujo tiene `concurrency` para que nunca haya dos a la vez.

### 9.4 Qué hace el flujo (`.github/workflows/calendario-institucional.yml`)

> **Estado actual: la programación diaria está temporalmente desactivada, a propósito.** El disparador `schedule` (`17 9 * * *`, 09:17 UTC = 05:17 en República Dominicana) está comentado en el flujo y **no se ejecuta solo**. La **ejecución manual (`workflow_dispatch`) permanece habilitada** y es la única forma de lanzarlo. Se hacen primero dos ejecuciones manuales: la **primera** comprueba la infraestructura de GitHub Actions (Chrome, Xvfb, permisos, creación de `calendario-publicado`, Cloudflare desde los servidores de GitHub) y la **segunda** comprueba el comportamiento «Sin cambios reales» (sin commit nuevo). El cron se reactivará **después de ambas pruebas satisfactorias** (ver 9.7, pasos 4–8). Esto no cambia la seguridad ni las reglas de extracción.

- **Cuándo:** hoy, **solo a mano** (`workflow_dispatch`; no tiene parámetros). Cuando se reactive, también una vez al día. Nada más lo dispara (ni `push`, ni `pull_request`).
- **Entorno:** `ubuntu-24.04`, Python 3.11, Playwright 1.66.0 con **Google Chrome** (`--channel chrome`) y **Xvfb** (`xvfb-run -a`): la captura usa un navegador con ventana —el modo sin ventana lo bloquea Cloudflare y no se usa— y en el servidor la ventana es una pantalla virtual. Si en Linux no hay pantalla, `snapshot.capture` falla con un mensaje que pide `xvfb-run` (no cambia de modo). No hay nada específico de Windows en la captura.
- **Permisos:** ninguno por defecto (`permissions: {}`); el único trabajo pide solo `contents: write` (subir la rama `calendario-publicado`). Usa únicamente `github.token`; ningún secreto propio; `timeout-minutes: 20`; `concurrency` sin cancelar una publicación en curso.
- **Pasos, en orden:**
  1. `actions/checkout` (sin guardar credenciales en `.git`), `actions/setup-python` 3.11.
  2. `pip install --require-hashes -r tools/calendar/requirements.txt` + `xvfb` + `playwright install --with-deps chrome`.
  3. **Preparar la rama** (`python -m tools.calendar.gitpub prepare`): si la rama existe, se descarga; si el remoto responde que **no existe**, se inicia vacía. Si la consulta falla por red o credenciales **se aborta**: nunca se interpreta como «la rama no existe» (no se inicia ni se sobrescribe nada). Para confirmar la ausencia se exige además que una consulta general al remoto sí responda.
  4. **Verificar a fondo lo ya publicado** (`publication verify --deep`). Si está dañado, el trabajo termina en rojo sin tocar nada.
  5. **Extraer y publicar la generación** (`xvfb-run -a python -m tools.calendar.run --live --channel chrome --publish publicacion --decisions data/calendar/decisions.json`), guardando el código de salida.
  6. **Resumen** de la ejecución en la pestaña del trabajo (código, últimas líneas, publicación vigente).
  7. **Preparar y subir** (solo si el código fue 0): `gitpub stage` verifica a fondo y prepara únicamente los archivos permitidos (`current.json`, `latest.json`, `generations/**` **nuevas**, `.gitignore`, `.gitattributes`, `.nojekyll`, `LEEME.txt`; nunca `git add -A`). Si no hay cambios → «Sin cambios reales», no se crea commit. Si hay → `gitpub push` (commit del bot de Actions + `git push` normal; verifica el resultado).
  8. Guarda el informe (`review.md`, `abort.json`, candidatos) como artefacto 14 días y, si la extracción no fue correcta, termina en rojo.
- **Si algo falla** (código 2 o 3: captura, Cloudflare, cambio de estructura, validación, publicación dañada, red, credenciales): no se sube nada, el trabajo termina en rojo con un resumen claro y **la última generación válida sigue vigente**.
- **Importante:** GitHub solo permite lanzar a mano (y, cuando esté activo, ejecutar de forma programada) un flujo cuando el archivo está en la **rama por defecto**, y entonces usa el código de esa rama. Mientras todo esté solo en `feature/fuente-central-calendario` no se podrá ejecutar. Cuando se reactive el cron, GitHub lo desactivará tras 60 días sin actividad en el repositorio.

**Por qué la lógica de git está en `gitpub.py` y no en el YAML:** se puede probar con repositorios reales (un remoto local), con `core.autocrlf=true`, y el YAML queda como una lista corta de pasos. Las pruebas cubren: rama existente, rama inexistente, remoto inalcanzable o inválido (no se inicia nada), archivo suelto, temporales, generación modificada o borrada, publicación o puntero dañado, sin cambios, cambio real, push rechazado porque la rama avanzó, y que cada commit remoto es una publicación completa y verificable.

### 9.5 Actualizar a mano, revisar errores y recuperar

```powershell
# Lanzar la actualización ahora: GitHub → pestaña Actions → «Calendario institucional (actualización diaria)» → Run workflow

# Revisar una publicación descargada (clonar la rama) – no cambia nada
git clone --branch calendario-publicado https://github.com/Dashnat/Planificador_Universitario.git publicacion
python -m tools.calendar.publication status publicacion
python -m tools.calendar.publication verify publicacion --deep      # código 0 = correcta, 4 = dañada

# Extraer y publicar desde tu equipo (misma lógica que el flujo)
python -m tools.calendar.run --live --out work --publish publicacion
python -m tools.calendar.gitpub stage publicacion     # 0 = hay cambios preparados · 10 = sin cambios · 5 = algo no es seguro
python -m tools.calendar.gitpub push publicacion calendario-publicado --message "Calendario institucional: actualización manual"
```

**Cómo interpretar un resultado** (pestaña del trabajo → «Resumen»; artefacto `informe-extraccion`):

| Lo que ves | Qué significa | Qué hacer |
|---|---|---|
| Verde + «Publicada la generación …» | Había cambios reales y se publicaron | Nada |
| Verde + «Sin cambios reales» | La página no cambió | Nada: es lo normal casi todos los días |
| Rojo, código 2 (`BLOCKED`) | La compuerta bloqueó el candidato (p. ej. desaparecen más del 20 % de eventos, captura sintética) | Leer `review.md` del artefacto; si el cambio es legítimo, revisar con `decisions.json`/manual. Lo vigente no cambió |
| Rojo, código 3 con «403», «desafío» o «No aparecieron tablas» | Cloudflare (o un cambio de la página) impidió la captura | Ver «Si Cloudflare bloquea» abajo. Lo vigente no cambió |
| Rojo, código 3 con «No hay pantalla (DISPLAY)» o «La captura con el navegador falló» | Problema del entorno (Xvfb, Chrome) | Revisar el paso de instalación y el registro; no se publicó nada |
| Rojo, código 3 con «Otra ejecución está publicando» | Un bloqueo `.lock` quedó vivo (<30 min) | Reintentar pasados 30 min (se recupera solo) |
| Rojo en «Preparar la rama» con «No se pudo consultar el remoto» | Red o credenciales de git fallaron | Reintentar; si persiste, revisar permisos del token. **No** se inició ni se sobrescribió nada |
| Rojo en «Comprobar la publicación existente» | La rama publicada está dañada o fue manipulada | Ver «Recuperar» abajo |
| Rojo en «Preparar y subir» con «Una generación ya publicada no puede modificarse…» o «Archivo fuera de la publicación» | Alguien cambió la rama a mano | Revisar el historial de la rama; ver «Recuperar» |
| Rojo en el `git push` (rechazado) | La rama avanzó mientras tanto | Reintentar la ejecución: no se pisó nada |

- **Recuperar una rama dañada:** `verify --deep` dice qué falla. Si hay una generación anterior válida, **republícala como generación nueva** (no se revierte el historial, porque la app rechaza un calendario con fecha de generación anterior a la que ya guardó):

  ```powershell
  python -m tools.calendar.publication restore publicacion <id-de-la-generación>
  python -m tools.calendar.gitpub stage publicacion
  python -m tools.calendar.gitpub push publicacion calendario-publicado --message "Restaurar <id>"
  ```

  La nueva generación queda enlazada (`provenance.restauradaDe`). `restore` se niega si la generación elegida está dañada o si el puntero está dañado y no puede leerse; en ese caso lo más sencillo es volver a un commit anterior de la rama que sí verifique (`git revert` en un clon, que crea un commit nuevo) o, si no hay ninguno, eliminar la rama `calendario-publicado` y lanzar el flujo para empezar de nuevo (la app conserva su copia).
- **Si queda una carpeta de generación con contenido distinto** al esperado (`ImmutableError`): no se sobrescribe; hay que retirarla a mano de la rama.
- **Si Cloudflare bloquea al extractor** (la captura aborta con «403»/«desafío»): el extractor **no** intenta saltarlo (ni CAPTCHAs, ni cambiar de IP, ni otros portales). No se publica nada y la última versión sigue vigente; la app seguirá mostrando la última copia. Qué hacer: (1) esperar a la siguiente ejecución, a veces es pasajero; (2) lanzar la captura desde un equipo con ventana normal (el bloque de arriba) y subir la rama; (3) si ocurre siempre en GitHub, se puede pedir a la UNPHU un acceso permitido o usar un ejecutor propio (*self-hosted runner*): decisión del propietario, no del código. No se cambió el alcance (La Vega sigue fuera).
- **Comprobar que UniTrack usa la última versión válida:** compara `version` en `https://raw.githubusercontent.com/Dashnat/Planificador_Universitario/calendario-publicado/latest.json` (o `current.json` → `generation`) con la que muestra la app en el aviso del calendario académico («versión …, actualizado el …») o con `window.__inst.report().version` en la consola del navegador (`estado` debe ser `ok` o `cached`). Puede tardar hasta ~5 min en reflejar un cambio por la caché de GitHub y la app consulta como mucho cada 6 h (el botón «Actualizar» fuerza la consulta).

### 9.6 Cómo consulta la app

- **Frecuencia:** al abrir, solo si no hay copia o tiene más de 6 h; al volver la conexión o a la pestaña, igual; y **nunca** dos intentos automáticos seguidos en menos de 10 min. El botón «Actualizar / Reintentar» siempre consulta. Una app abierta días enteros se actualiza al volver a verla. Como el servidor cambia una vez al día y solo cuando hay cambios reales, no hay «versiones nuevas» sin cambios.
- **Petición:** `fetch` con `cache: 'no-store'`, `credentials: 'omit'`, `Accept: application/json`, 10 s de tiempo máximo, 2 MB máximo. Solo `https://` (o `http://localhost` en desarrollo); una respuesta que llegue por una redirección insegura se rechaza.
- **Reintento razonable:** una sola vez, a los 2 s, solo ante tiempo agotado o HTTP 5xx. No se reintenta un 404, un JSON malo, un contrato incompatible ni la falta de red (el evento `online` ya vuelve a intentar al reconectar).
- **Validación antes de usar:** contrato `unphu-calendar/1`, `generatedAt`, eventos válidos, sin duplicados, fecha no anterior a la guardada, misma fecha ⇒ mismo contenido.
- **Sin conexión / fallos:** se conserva siempre la última copia válida (`planificador-universitario:inst-v1`, sin cambiar) y se sigue mostrando; sin copia previa, el estado es `error` con un aviso claro («Tus fechas personales no se ven afectadas»). Un fallo de red **no borra** la copia.
- **Separación:** lo institucional vive en `INST` y en su clave aparte; es de solo lectura y no entra en `S.acad`, ni en las exportaciones, ni en los respaldos, ni en los datos personales. Un evento institucional llega `pending` y sin suspender clases salvo validación manual (`decisions.json`).

### 9.7 Activación real (la hace el propietario del repositorio; **nada de esto está hecho**)

**Archivos que deben llegar a la rama por defecto (`main`)** para que el flujo exista y funcione (GitHub ejecuta el flujo con el código de `main`):

| Archivo | Para qué |
|---|---|
| `.github/workflows/calendario-institucional.yml` | El flujo. Sin él en `main`, GitHub no lo programa ni permite lanzarlo a mano |
| `tools/__init__.py`, `tools/calendar/**` (`snapshot.py`, `build.py`, `gate.py`, `run.py`, `publication.py`, `gitpub.py`, `poma.py`, `parse_dom.py`, `parse_embedded.py`, `normalize.py`, `category_map.json`, `requirements.txt`, `__init__.py`) | El extractor, la publicación y la lógica de git (el flujo hace `python -m tools.calendar.…`) |
| `data/calendar/decisions.json` | Decisiones manuales de validación que lee el flujo (`--decisions`) |
| `index.html` | La app con la dirección por defecto `INST_URL_DEFAULT` (necesario para que UniTrack lea la publicación; no lo usa el flujo) |
| `.gitignore`, `.gitattributes` (si procede) | Higiene del repositorio |

Los archivos de `tests/`, `docs/`, `data/calendar/latest.json` y `fixtures` **no** hacen falta para ejecutar el flujo (una prueba lo comprueba copiando solo lo anterior a una carpeta vacía y publicando desde ella). Conviene fusionar también `tests/` y `docs/`, pero no condicionan la ejecución.

**Pasos para activarlo** (en este orden; todos son decisión del propietario y esta rama no hizo ninguno):

1. Revisar y **fusionar `feature/fuente-central-calendario` a `main`** (por ejemplo con un *pull request*). No se cambia la rama por defecto.
2. Comprobar en `Settings → Actions → General`: Actions habilitado; se permiten las acciones de GitHub (`actions/*`, las únicas que usa el flujo); si la organización fija el token en solo lectura, permitir *Read and write permissions* (el flujo ya declara `contents: write`, pero una política de organización puede impedirlo).
3. Si hay reglas de protección de ramas o *rulesets* por patrón (`*`), excluir `calendario-publicado` o permitir al bot `github-actions[bot]` subir sin *pull request*.
4. **Primera ejecución manual** (comprueba la infraestructura de GitHub Actions): pestaña *Actions* → «Calendario institucional (actualización diaria)» → *Run workflow* (en `main`). Es la primera vez que todo esto corre en GitHub. La programación diaria está desactivada en el flujo, así que nada más se ejecuta solo.
5. Comprobar, en este orden: (a) el trabajo termina en verde y el resumen dice «Publicada la generación …»; (b) existe la rama `calendario-publicado` con `current.json`, `latest.json`, `generations/<id>/`; (c) `https://raw.githubusercontent.com/Dashnat/Planificador_Universitario/calendario-publicado/latest.json` devuelve el JSON; (d) `python -m tools.calendar.publication verify publicacion --deep` sobre un clon da 0; (e) la app (ya publicada con la dirección nueva) muestra «versión …».
6. **Segunda ejecución manual** inmediata (comprueba el comportamiento «Sin cambios reales»): debe terminar en verde con «Sin cambios reales» y **sin commit nuevo** en la rama.
7. **Reactivar la programación diaria** (solo si 4–6 salieron bien): en `.github/workflows/calendario-institucional.yml` quitar el `# ` de las líneas `schedule` / `cron` (están comentadas junto con el motivo de la pausa), cambiar la prueba `test_solo_se_lanza_a_mano_y_la_programacion_diaria_esta_pausada` y actualizar la nota de estado de 9.4; fusionar ese cambio. Esperar a la **ejecución programada** del día siguiente (09:17 UTC) y comprobar que aparece en *Actions* con el evento `schedule` y termina en verde o en «Sin cambios reales».
8. **Solo entonces** se puede decir que el calendario se actualiza automáticamente. Hasta que existan los pasos 4–7 en verde, no está demostrado.
9. **Publicar la app** con la dirección por defecto (esta rama no despliega nada). Si el repositorio cambia de nombre, actualizar `INST_URL_DEFAULT`.
10. Mantenimiento: cada cierto tiempo (o cuando Dependabot/GitHub avise) actualizar las acciones fijadas por SHA: resolver la etiqueta nueva a su SHA con la API de GitHub, cambiar SHA y comentario, y volver a pasar las pruebas. Si pasan 60 días sin actividad en el repositorio, GitHub desactiva los flujos programados (cuando el cron esté reactivado): reactivar desde *Actions*.

### 9.8 Seguridad del flujo y de las dependencias

| Aspecto | Estado |
|---|---|
| Acciones externas | Solo `actions/checkout`, `actions/setup-python`, `actions/upload-artifact`, **fijadas a la SHA de un commit** (con la versión en un comentario). Las SHA y que son versiones publicadas se resolvieron con la API de GitHub; una prueba exige 40 hex y comentario de versión |
| Dependencias de Python | `tools/calendar/requirements.txt` con `playwright==1.66.0` y `greenlet==3.5.6` y **huellas SHA-256 de todos sus archivos**; se instala con `pip --require-hashes` (si algo no coincide, falla). Resueltas para Linux x86-64 / CPython 3.11, que es el entorno del flujo |
| Token | Solo `github.token`, solo `contents: write` y solo en los pasos de git que lo necesitan; `persist-credentials: false`; en `gitpub` el token va en el entorno de git (`GIT_CONFIG_*`), no en argumentos, y **solo** para `https://github.com/`; `GIT_TERMINAL_PROMPT=0` |
| Datos externos en comandos | Ninguno: no se usan `github.event.*`, ramas ni entradas manuales en `run:`; lo único interpolado es un código de salida numérico generado por el propio flujo |
| Qué se sube | Solo la lista de archivos permitidos; nunca `git add -A`; sin enlaces simbólicos, submódulos, modificaciones ni borrados de lo ya publicado; verificación profunda antes de subir |
| Qué se publica | El manifiesto solo recoge variables de GitHub conocidas (no el entorno completo; hay una prueba con un secreto de mentira) |
| Archivos temporales | `.tmp-*`, `.staging/`, `.lock/` están en `.gitignore` y se limpian si quedan abandonados |
| No resuelto | El navegador (Google Chrome vía `playwright install --with-deps chrome`) y los paquetes `apt` (`xvfb`) se descargan sin huella fija: confianza en esos repositorios. Es un riesgo aceptado y documentado |

### 9.9 Qué está probado y qué no

**Probado localmente** (371 pruebas, `python -B -I -m unittest discover -s tests -t . -v`, sin red):

- Generación, inmutabilidad, puntero atómico y cortes simulados, correspondencia manifiesto/calendario/evidencia, manipulaciones, sin cambios, cambio real, fallos y bloqueos conservando lo vigente, POMA/PACE, concurrencia (hilos y procesos), restauración.
- **Puntero:** incompleto, tipos o formatos erróneos, huellas/rutas/tamaños/contrato/`previous` que no cuadran con la generación, señalando una generación inexistente, ilegible; `status`, `verify` y `restore` responden con un código de error, nunca con una excepción.
- **Limpieza** de temporales abandonados y mantenimiento exacto de `.gitignore`/`.gitattributes`.
- **Git real con un remoto local** y `core.autocrlf=true` (`gitpub`): rama existente, rama inexistente, remoto inalcanzable (no se inicia nada), push rechazado por avance de la rama, archivos sueltos, generaciones modificadas o borradas, sin cambios, línea de comandos y códigos de salida.
- **Captura:** un navegador inexistente produce un aborto limpio (código 3, publicación intacta), la regla de pantalla en Linux, una instantánea con otra forma aborta en vez de caerse.
- **Autosuficiencia:** con solo los archivos del flujo copiados a una carpeta vacía, el extractor publica y la segunda vuelta no cambia nada; `tools/` no importa `tests/`.
- Texto del flujo (permisos, horario, concurrencia, acciones fijadas por SHA, dependencias con huellas, orden de pasos, sin comandos de git sueltos), con verificaciones de mutación.
- La app real contra un servidor simulado con las cabeceras de GitHub (carga, caché, sin conexión, 18 respuestas malas, frecuencia, separación, exportación y respaldos).

**Requiere una ejecución real en GitHub (no probado):** que el flujo se inicie y termine (**ya se inició: la primera ejecución real llegó hasta la extracción y la captura abortó; ver 9.10**); `playwright install --with-deps chrome` y `xvfb-run` en `ubuntu-24.04`; que Chrome arranque en Xvfb; que **Cloudflare deje pasar** a los servidores de GitHub (la captura real solo se hizo desde el equipo del desarrollador); que el token de la ejecución pueda crear y subir la rama (política de la organización/repositorio); la lectura real desde `raw.githubusercontent.com` (la rama aún no existe) y la obligación de CORS: las pruebas usan un servidor simulado y Playwright agrega el encabezado a toda respuesta simulada (que GitHub envía `Access-Control-Allow-Origin: *` se comprobó a mano sobre otro archivo del repositorio); la ejecución programada.

**Limitaciones conocidas:** la CDN de GitHub guarda cada archivo ~5 min; la app consulta como mucho cada 6 h; los flujos programados pueden retrasarse en horas punta; el desafío de Cloudflare puede cambiar sin aviso; el formato de los datos embebidos de la página es interno y puede cambiar (POMA/PACE se excluye sin bloquear el resto); las huellas de dependencias cubren Linux x86-64 / Python 3.11 (otro entorno exigiría regenerarlas); no se interpretan los indicadores de vigencia de la página.

### 9.10 Primera ejecución real en GitHub Actions: rechazo de la URL por el parámetro de Cloudflare

**Qué pasó.** La primera ejecución manual real llegó correctamente hasta «Iniciar la extracción» (descarga del código, Python, dependencias con huellas, preparación de la rama de publicación y verificación de lo publicado). La extracción abortó con `Redirección o URL no autorizada (santo-domingo) en página: parámetros no autorizados para la vista santo-domingo`, con la URL de la página acabada en `?__cf_chl_rt_tk=<token>`. No se publicó nada y la última versión válida siguió vigente (código 3, como está diseñado).

**Causa identificada.** El rechazo ocurrió en la **tercera** comprobación de `_check_navigation`, la de `page.url` tras el `goto` (la URL solicitada, la cadena de redirecciones y la URL de la respuesta ya habían pasado la validación estricta, porque el mensaje dice «en página»). `__cf_chl_rt_tk` es el parámetro temporal que la página de verificación de Cloudflare deja en la URL de la página mientras comprueba el navegador. El validador solo aceptaba la URL canónica sin parámetros y, correctamente, no lo conocía. **Lo que no se sabe:** qué código HTTP devolvió esa primera respuesta (la validación de URL ocurre antes de leer el estado) ni si la comprobación habría terminado sola. Tampoco se conserva el valor del token (es temporal y no debe guardarse); la forma que se exige se basó en el formato conocido de estos tokens (letras, números, `.`, `_`, `~`, `-`), no en el valor observado.

**Solución aplicada (`tools/calendar/snapshot.py`).**

| Qué | Regla |
|---|---|
| Parámetro tolerado | Solo `__cf_chl_rt_tk`, **una vez**, como **único** parámetro: la consulta tiene que ser exactamente `__cf_chl_rt_tk=<valor>`. Valor de 16 a 512 caracteres sin codificar (letras, números, `.`, `_`, `~`, `-`); vacío, duplicado, con otro parámetro delante o detrás, con `%`, `+`, `/`, `=`, espacios o saltos de línea se rechaza. Cualquier otro `__cf_chl_*` también. |
| Dónde se tolera | **Solo** en la URL de la página (`page.url`) mientras la comprobación está en curso. **No** en la URL que se solicita, ni en la cadena de redirecciones, ni en la URL de la respuesta, ni en la comprobación final. |
| Qué se exige después | Antes de leer nada (`_esperar_url_canonica`) la página tiene que volver a la URL canónica sin parámetros; mientras espera se revalida la URL en cada vuelta (otro dominio, ruta, puerto, HTTP o parámetros extra abortan al instante). Si no llega a tiempo, se aborta sin capturar. La comprobación final de `page.url` vuelve a ser estricta. |
| Espera | Pasiva: no se pulsa ni se resuelve nada, no se reintenta, no se vuelve a navegar. |

**Restricciones que se mantienen (sin cambios):** HTTPS; dominio exactamente `unphu.edu.do` (sin subdominios ni otros dominios); puerto 443 o ausente; ruta exactamente `/admisiones/calendario`; sin credenciales, sin fragmento; URL malformada o con espacios/caracteres de control rechazada (nuevo: `urlsplit` descarta saltos de línea en silencio); cualquier otro parámetro rechazado (incluido `campus=la-vega`); un estado HTTP distinto de 200 (403, 503…) **sigue abortando** («no se intenta saltar»); si aparece la comprobación de Cloudflare con un bloqueo, el mensaje lo indica y no se espera ni se reintenta; sin CAPTCHA, sin evasión, sin proxies ni agentes falsos; navegador cerrado en `finally`; fuente exclusiva, Santo Domingo, La Vega excluida, contrato `unphu-calendar/1`, eventos `pending`, `affectsClasses: false`, `gitpub`, inmutabilidad y el flujo (el cron sigue **pausado**, ver 9.4).

**Protección del token temporal.** El valor de `__cf_chl_*` no se escribe en ningún sitio: `CaptureError` lo redacta siempre (`<redactado>`), los mensajes de rechazo muestran la URL sin valores de parámetros (solo sus nombres) ni credenciales, `run.py` lo redacta otra vez antes de escribir `abort.json` y de imprimir (lo que acaba en el resumen del trabajo y en el artefacto `informe-extraccion`), y `meta.json` solo puede llevar la URL canónica (la comprobación final es estricta). Las pruebas buscan el token en la salida, en `abort.json`, en las capturas, en los informes y en toda la publicación.

**Pruebas (`tests/calendar/test_cloudflare_fase.py`, 35, más las de `test_snapshot_urls.py`):** URL canónica, URL con el parámetro legítimo, fase temporal que termina en la URL canónica, y la ejecución completa con el navegador simulado hasta publicar; y rechazos de dominio externo, subdominio, HTTP, puerto, ruta, parámetro desconocido, vacío, duplicado, acompañado de otro, credenciales, URL mal formada, redirección a otro dominio o ruta, fase que no termina, y bloqueo 403. Se comprobó con mutaciones que cada regla importa (si se ensancha la expresión, se tolera el token en otro punto, se deja de redactar o se ignora el 403, fallan las pruebas).

**Lo que falta (no se da por resuelto):**
1. **Una segunda ejecución real** autorizada. Estas pruebas simulan el navegador; no demuestran que Cloudflare deje pasar a los servidores de GitHub.
2. Si la respuesta de esa primera navegación fue un bloqueo (HTTP 403/503), la extracción **seguirá abortando**, ahora con el mensaje «HTTP 403 … este entorno está bloqueado». No se intenta saltar: la salida sería ejecutar la extracción desde otro entorno autorizado o pedir a la UNPHU una forma estable de acceso, no cambiar este código.
3. Si el token real tuviera caracteres fuera de los admitidos, la captura abortará (fallo seguro); habría que revisar la forma, sin ampliar el resto.
4. El flujo en `main` es el de la fusión del PR n.º 1: este cambio llega a `main` solo cuando el propietario lo fusione.
