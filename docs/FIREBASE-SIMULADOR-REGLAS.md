# Guía: probar `firestore.rules` en el Simulador de reglas de Firebase Console

Objetivo: comprobar a mano, **sin publicar nada**, que las reglas hacen lo esperado en el proyecto real `unitrack-8e9ff`, antes de decidir si se publican.

> Esta guía se escribió sin abrir la consola (no hay sesión de Firebase en el entorno de desarrollo). Los nombres de botones pueden variar un poco según el idioma y la versión de la consola; la lógica es la misma. Lo que sí está comprobado es el comportamiento de las reglas en el emulador oficial (409 pruebas correctas, ver `docs/FIREBASE-UNITRACK.md` §12).

## 0. Reglas de oro (léelas antes de empezar)

- **No pulses «Publicar».** El simulador evalúa el texto que está en el editor de reglas **sin publicarlo**. Si cierras la pestaña sin publicar, no pasa nada.
- Hoy el proyecto tiene reglas que niegan todo. Al pegar `firestore.rules` en el editor solo cambias el borrador; las reglas vigentes siguen siendo las de antes hasta que publiques.
- Las simulaciones no escriben ni borran datos reales.
- Si algo te hace dudar, recarga la página: el borrador se descarta.

## 1. Preparación

1. Abre Firebase Console → proyecto **unitrack-8e9ff** → **Firestore Database** → pestaña **Reglas**.
2. Copia el contenido de `firestore.rules` (raíz del repositorio) y pégalo en el editor, reemplazando el texto. **No publiques.**
3. Comprueba que no aparezcan errores rojos de sintaxis en el editor.
4. Abre el **Simulador de reglas** («Rules Playground»), junto al botón Publicar.

Para cada caso rellena: **tipo de simulación** (`get`, `list`, `create`, `update`, `delete`), **ruta**, y si está **autenticado** (con su UID). Usa dos usuarios ficticios: `UID_A` y `UID_B` (inventa dos textos, por ejemplo `uidA` y `uidB`; el simulador no exige que existan).

## 2. Casos que el simulador SÍ puede comprobar bien

Resultado esperado: **Permitido** (✔) o **Denegado** (✘).

| # | Simulación | Ruta | Autenticado como | Esperado | Qué demuestra |
|---|---|---|---|---|---|
| 1 | `get` | `/users/UID_A` | `UID_A` | ✔ | el dueño lee su perfil |
| 2 | `get` | `/users/UID_A` | `UID_B` | ✘ | otro estudiante no lo lee |
| 3 | `get` | `/users/UID_A` | sin autenticar | ✘ | sin sesión no se lee |
| 4 | `list` | `/users` | `UID_A` | ✘ | no se pueden listar perfiles |
| 5 | `get` | `/users/UID_A/subjects/s1` | `UID_A` | ✔ | el dueño lee sus registros |
| 6 | `get` | `/users/UID_A/subjects/s1` | `UID_B` | ✘ | aislamiento entre estudiantes |
| 7 | `list` | `/users/UID_A/tasks` | `UID_A` | ✔ | el dueño lista sus tareas |
| 8 | `list` | `/users/UID_A/tasks` | `UID_B` | ✘ | otro no lista tareas ajenas |
| 9 | `delete` | `/users/UID_A/subjects/s1` | `UID_B` | ✘ | otro no borra datos ajenos |
| 10 | `delete` | `/users/UID_A/subjects/s1` | `UID_A` | ✔ | el dueño borra lo suyo |
| 11 | `get` | `/users/UID_A/admins/x` | `UID_A` | ✘ | subcolección desconocida bloqueada |
| 12 | `get` | `/admins/UID_A` | `UID_A` | ✘ | colección raíz desconocida bloqueada |
| 13 | `list` | `/cualquierCosa` | `UID_A` | ✘ | colecciones desconocidas no se listan |
| 14 | `get` | `/institutionalCalendar/2026` | `UID_A` | ✔ | datos institucionales: lectura con sesión |
| 15 | `get` | `/institutionalCalendar/2026` | sin autenticar | ✘ | institucional: sin sesión no se lee |
| 16 | `list` | `/pensums` | `UID_A` | ✔ | idem para `pensums` (repite con `academicPrograms` y `publishedResources`) |
| 17 | `create` | `/institutionalCalendar/nuevo` (cualquier campo) | `UID_A` | ✘ | los estudiantes no escriben datos institucionales |
| 18 | `update` | `/pensums/2026` (cualquier campo) | `UID_A` | ✘ | idem |
| 19 | `delete` | `/publishedResources/x` | `UID_A` | ✘ | idem |
| 20 | `create` | `/config/app` (cualquier campo) | `UID_A` | ✘ | colecciones desconocidas no se escriben |

Notas:
- Los casos `get` del 5 al 10 y 14 funcionan aunque el documento no exista: las reglas deciden por la ruta y la sesión.
- Para `create`/`update`/`delete` el simulador pide datos del documento; para los casos ✘ de arriba sirve cualquier dato.

## 3. Lo que el simulador NO puede comprobar bien (y ya está cubierto por el emulador)

Crear o actualizar **perfiles** y **registros válidos** exige que `updatedAt` sea igual a la hora del servidor (`request.time`), algo que la app consigue con `serverTimestamp()`. En el simulador los campos de fecha son valores fijos, así que un documento **válido** saldrá **Denegado** por `updatedAt`; no es un fallo de las reglas, es una limitación del simulador. Por eso:

- No uses el simulador para confirmar que un `create` válido se acepta. Eso lo comprueban las 409 pruebas del emulador (`tests/firebase/rules/`) con el SDK real.
- Sí puedes usarlo para confirmar rechazos por **campos de más** (por ejemplo, un perfil con `role: "admin"` o `isAdmin: true`): siempre debe salir ✘, con o sin fecha correcta.

## 4. Si algún resultado no coincide con la tabla

1. No publiques. Anota el caso (tipo, ruta, usuario, resultado) y haz una captura del texto de las reglas que muestra el simulador (indica qué línea decidió).
2. Comprueba que pegaste `firestore.rules` completo y actual.
3. Avísame con el caso exacto: lo reproduzco en el emulador y, si es un defecto real, lo corregimos antes de pensar en publicar.

## 5. Cuando todo coincida (decisión tuya, después)

Publicar es una decisión manual posterior y aparte. Antes de hacerlo, revisa también `docs/FIREBASE-UNITRACK.md` §6 (dominio autorizado, restricción de la clave de API, plan Spark) y haz una prueba con una cuenta real. Mientras no publiques, el perfil y los datos seguirán sin guardarse en la nube (las cuentas funcionan igual).
