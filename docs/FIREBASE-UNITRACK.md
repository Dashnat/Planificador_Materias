# UniTrack · integración con Firebase (primera etapa)

Estado: **cuentas (registro, inicio y cierre de sesión, recuperación de contraseña) listas y probadas con un Firebase simulado; reglas de Firestore escritas pero NO publicadas; sincronización de datos preparada y probada con una nube simulada, pero desactivada.** Nada de esto se ha probado contra el servicio real de Google (ver §9).

UniTrack sigue funcionando exactamente igual sin cuenta: los datos viven en este dispositivo (`localStorage`), con sus exportaciones JSON y copias de seguridad. La cuenta es opcional.

## 1. Qué se agregó (y qué no se tocó)

| | |
|---|---|
| Nuevo | `js/unitrack/*.js` (módulos ES), `firestore.rules`, esta guía, `tests/firebase/` |
| Cambiado (lo mínimo) | `index.html` (diálogo `#dCuenta`, página «Mi cuenta» —ver §13—, puente `UniTrackBridge`, cargador del módulo, CSS `cu-*`), `sw.js` (versión `plan-v51`, módulos nuevos sin conexión, **Google/Firebase nunca se interceptan**), `.gitignore` |
| Intacto | claves de `localStorage` (`planificador-universitario:v2`, `:respaldos`, `:inst-v1`, `planificador2027:v1`), formato de exportar/importar JSON, respaldos, `push()` de «copia en Claude», calendario institucional, todas las secciones |
| Claves nuevas (solo si usas la cuenta) | `planificador-universitario:cuenta-v1` (pista de sesión: uid, correo, nombre) y `planificador-universitario:sync-v1` (huellas de lo ya sincronizado; sin datos del estudiante) |

No se usa npm, build, React/Vue/Angular ni Vite. No hay Firebase Storage, Cloud Functions ni servicios de pago.

## 2. Cómo funciona

```
index.html ──(solo http/https, fuera de Claude)──▶ js/unitrack/cloud.js
                                                     │ start(UniTrackBridge)
        ┌────────────────────────────────────────────┼────────────────────────────┐
   account-ui.js (pantallas)                    session.js (estados)         sync-service.js (preparado)
        │                                            │                              │
        └──── auth-service.js ◀──── sdk.js ────▶ firestore-service.js ◀── sync-core.js + data-model.js (puros)
                                      │
                       Firebase 13.5.1 desde gstatic (import() diferido, UNA instancia)
```

- **Carga diferida.** El SDK de Firebase solo se descarga cuando abres la cuenta o si ya habías iniciado sesión antes. Quien nunca usa cuenta no hace ninguna petición a Google. Desde `file://` o dentro de Claude no se cargan los módulos y la app queda en modo local.
- **Una sola instancia.** `sdk.js` reutiliza `getApps()/getApp()` y guarda la promesa de carga: no se inicializa Firebase dos veces.
- **Estados de la cuenta** (`session.js`): `local` (sin sesión) → `cargando` (sesión detectada, cargando perfil) → `listo` (sesión y perfil); `sin-servicio` si había sesión pero no se pudo conectar (se sigue en modo local).
- **Contraseñas.** Las maneja solo Firebase Authentication. UniTrack no las guarda en Firestore ni en `localStorage`, ni las pone en mensajes de error. **UniTrack no pide ni acepta credenciales de UNPHUSIST ni de UNPHU Virtual** (las pantallas lo advierten).
- **Errores.** `auth-errors.js` traduce los códigos de Firebase a mensajes en español. «Correo no registrado» y «contraseña incorrecta» muestran el mismo mensaje; «recuperar contraseña» responde igual exista o no la cuenta.
- **Puente.** La app (un solo `index.html`) expone `window.UniTrackBridge` con lo mínimo (leer estado, exportar, respaldar, aplicar estado, semilla de perfil, aviso). No cambia ninguna función existente.

## 3. Estructura de Firestore

```
users/{uid}                                  perfil: schemaVersion, displayName, email, career, studentId?, createdAt, updatedAt, preferences, onboarding, photo? (§15)
users/{uid}/academicPeriods/{id}             ← periodos
users/{uid}/subjects/{id}                    ← materia (sin horario, notas ni asistencia)
users/{uid}/schedules/{subjectId}            ← sesiones (horario) de esa materia
users/{uid}/grades/{subjectId}               ← notas y literal
users/{uid}/attendance/{subjectId}           ← asistencia, horas y límite
users/{uid}/tasks/{id}                       ← actividades (kind 'activity') y fechas académicas personales (id 'acad-…', kind 'acad')
users/{uid}/pensumProgress/current           ← pensum cargado y su progreso;  hist-{id} ← historial de pensums
users/{uid}/userTools/{settings|study|planner} ← preferencias (sin el perfil local), estudio, comparador de horarios

institutionalCalendar · academicPrograms · pensums · publishedResources   (solo lectura para estudiantes; se publican fuera de la app)
```

Cada registro es un «sobre» `{id, schemaVersion, updatedAt (hora del servidor), deleted, data}`. Un borrado es un sobre con `deleted: true`, para que los otros dispositivos se enteren. **No se sincronizan** la papelera, el período seleccionado en pantalla ni el perfil local (`settings.account`): son del dispositivo. Los mismos ids que ya usa la app identifican cada registro, así que no hay duplicados por diseño; lo que «parece igual con otro id» solo se **avisa**.

La matrícula (`studentId`) es opcional y hoy ninguna pantalla la pide.

## 4. Sincronización (preparada, desactivada)

`FLAGS.sincronizacionAutomatica` es `false`: nada sincroniza solo, ninguna pantalla lo ofrece y **no se migra ningún dato**. Se puede probar desde la consola del navegador (con sesión iniciada): `await UniTrackCloud.sincronizacion.vistaPrevia({estrategia:'fusionar'})` muestra el plan sin aplicar nada.

Reglas del motor (`sync-core.js`, con pruebas):

1. Se lee **toda** la nube primero. Si algo falla (sin conexión, sin permiso) no se toca ni lo local ni lo remoto.
2. **La nube vacía nunca borra datos locales**: lo que falta allá se vuelve a subir. Solo un borrado explícito (`deleted: true`) de otro dispositivo borra algo aquí.
3. Fusión de tres vías por registro (local / nube / último acuerdo): cambió solo aquí → sube; solo allá → baja; en los dos → gana el más reciente y la copia perdedora se informa. **Editar gana a borrar.**
4. La primera vez con una cuenta exige elegir estrategia: *fusionar* (unión por id, sin borrar), *este dispositivo manda* o *la nube manda* (las dos últimas piden confirmación). Cambiar de cuenta descarta los acuerdos anteriores.
5. Antes de cambiar el estado local se crea una **copia de seguridad** (la de Respaldos). Si los datos cambian mientras se sincroniza, se cancela.
6. Un lote que falla deja registrado solo lo confirmado; el resto se reintenta. Un borrado remoto masivo exige confirmación.
7. Un registro que no se puede guardar en la nube (lista dentro de lista, nombre de campo no válido, más de ~900 KB; Firestore admite 1 MiB por documento) **se aísla**: se informa en `informe.rechazados`, no se da por acordado (se reintenta y se vuelve a informar), no se borra nada local y el resto se sincroniza con normalidad.

## 5. Reglas de seguridad (`firestore.rules`) — NO publicadas

Hoy el proyecto está en modo producción con reglas que **niegan todo**: las cuentas funcionan (Authentication no depende de Firestore) pero el perfil y los datos **no se pueden guardar en la nube** hasta que publiques las reglas. UniTrack lo tolera: la sesión queda activa con el perfil «pendiente» y un aviso.

Qué dicen:
- Cada persona lee y escribe **solo** `users/{su uid}/…`. Nadie lista ni lee los datos de otra persona; `users` no se puede listar.
- El perfil admite una lista **cerrada** de campos (no existe `role`, `admin`, etc.); el correo debe ser el de la cuenta; `createdAt` no cambia; `updatedAt` es la hora del servidor.
- Los registros deben traer un sobre válido, en una de las 8 colecciones conocidas, con un id de formato seguro.
- Los datos institucionales: lectura con sesión; **ninguna escritura desde la web**. Se publican con la consola de Firebase o con credenciales de administración del proyecto (que se saltan las reglas). **No hay sistema de administradores dentro de la web** y ningún rol sale de lo que mande la aplicación.
- Todo lo demás: denegado. Nunca `allow … if true`.

### Cómo probarlas y publicarlas (lo haces tú, en Firebase Console)
1. Firestore Database → **Reglas** → pega el contenido de `firestore.rules` → **no publiques todavía**.
2. **Simulador de reglas**: prueba, por ejemplo, *get* `/users/UID_A` autenticado como `UID_A` (debe permitir) y como `UID_B` (debe denegar); *create* `/users/UID_A/subjects/s1` con un sobre válido (permite) y con un campo extra (deniega); *get* `/otraColeccion/x` (deniega); *update* `/institutionalCalendar/2026` (deniega).
3. Si todo coincide, **Publicar**. (Alternativa avanzada: `tests/firebase/rules/README.md`, emulador con Java 11+.)

**Limitaciones conocidas de las reglas** (no son defectos de seguridad, pero conviene saberlas):
- No hay control de concurrencia: si dos dispositivos editan el mismo registro, gana la última escritura que llegue al servidor (la fusión de tres vías del cliente reduce el riesgo, no lo elimina).
- Las reglas no limitan cuántos documentos ni cuánto pesan (más allá del 1 MiB por documento de Firestore): un usuario con sesión puede gastar su propio espacio y la cuota diaria del proyecto (Spark: 20 000 escrituras/día). Si hiciera falta, se resuelve con App Check o cuotas, no con estas reglas.
- `users/{uid}` solo se puede crear con `createdAt == request.time`: si dos dispositivos crean el perfil a la vez, el segundo se toma como un reemplazo y se rechaza; el cliente lo resuelve releyendo el perfil ya existente.

## 6. Qué debes configurar a mano en Firebase (no lo hace el código)

- [ ] **Publicar las reglas** de `firestore.rules` (§5) cuando las hayas probado.
- [ ] **Authentication → Configuración → Dominios autorizados:** agrega `dashnat.github.io` (el sitio de GitHub Pages) y deja `localhost`. Sin esto el inicio de sesión falla en el sitio publicado con *auth/unauthorized-domain*.
- [ ] **Restringir la clave de API web** (Google Cloud Console → APIs y servicios → Credenciales): restricción por **referente HTTP** a `https://dashnat.github.io/*` (y `http://localhost:*` para desarrollo) y limitada a las APIs de Identity Toolkit/Firestore. La `apiKey` de una app web no es un secreto, pero conviene restringirla.
- [ ] **Authentication → Plantillas:** revisa el correo de «restablecer contraseña» (idioma español, remitente).
- [ ] Opcional: activar la **protección contra enumeración de correos** y una **política de contraseñas** en Authentication → Configuración.
- [ ] Confirmar que sigues en el plan **Spark** (sin Blaze) y que Storage y Functions siguen sin activarse.
- [ ] Probar con una cuenta real (§9).

## 7. Privacidad y límites

- No se guardan contraseñas ni tokens propios; la pista de sesión solo tiene uid, correo y nombre.
- La cuenta es **de UniTrack**, no de la UNPHU. UniTrack es independiente y no oficial.
- El Service Worker no intercepta nunca `firestore.googleapis.com`, `identitytoolkit.googleapis.com`, `securetoken.googleapis.com`, `www.googleapis.com`, `apis.google.com`, `firebaseinstallations.googleapis.com` ni el dominio de autenticación.

## 8. Pruebas

| Archivo | Qué prueba | Corre en la suite |
|---|---|---|
| `tests/firebase/test_modulos_node.py` → `node/test_puros.mjs`, `node/test_servicios.mjs` | validadores, errores, modelo de datos, motor de sincronización, SDK (una instancia), autenticación, Firestore, sesión, sincronización entre dos dispositivos, rutas dentro de `users/<uid>` — con Firebase **simulado** | sí (necesita Node 18+) |
| `node/test_evaluador.mjs` | el **intérprete del lenguaje de reglas** (`fake_sdk/evaluador-reglas.js`) con reglas pequeñas y conocidas | sí |
| `node/test_reglas_ejecutadas.mjs` + `rules/casos.mjs` | **el texto real de `firestore.rules`** evaluado por el intérprete con más de 300 casos de seguridad (otro estudiante, sin sesión, administradores, campos extra, instituciones, colecciones desconocidas, estructuras inválidas, documentos válidos) y pruebas de sensibilidad (se debilita una regla a propósito y alguna prueba debe fallar) | sí |
| `node/test_contrato.mjs` | lo que UniTrack realmente escribe (perfil, sobres, borrados lógicos, dos dispositivos) pasa por las reglas reales sin ningún rechazo; registros imposibles de guardar se aíslan; límite de tamaño; carrera al crear el perfil | sí |
| `tests/firebase/test_app_cuenta.py` | la app real por HTTP local con el SDK simulado (que ahora aplica las reglas reales): pantallas, registro/entrada/salida, persistencia al recargar, validaciones, modo sin servicio, protección sin sesión, aislamiento entre cuentas, sincronizar entre dos dispositivos, exportar sin datos de cuenta, claves de `localStorage`, sin errores de JS | sí (necesita Playwright) |
| `tests/firebase/test_reglas_estaticas.py` | texto de `firestore.rules`, compatibilidad con Spark (solo `firebase-app`, `firebase-auth` y `firebase-firestore`; sin Functions, Storage ni despliegue), coherencia de versiones del emulador | sí |
| `tests/firebase/rules/firestore.rules.test.mjs` y `contrato.emulador.test.mjs` | los mismos casos (`casos.mjs`) y los módulos reales de UniTrack con el SDK real en el **emulador oficial** de Firestore | **no** (opt-in: necesita Java 11+ y `npm install`; ver su README). Última corrida: **409 de 409 correctas** con Java 21 |

**Qué significa «intérprete» y qué no:** el intérprete lo escribimos nosotros para poder ejecutar de verdad el texto de `firestore.rules` aunque el equipo solo tenga Java 8. Cubre el subconjunto del lenguaje que usan las reglas (`match` anidados y comodines, funciones, `keys().hasOnly/hasAll`, `in`, `is`, `size`, `lower`, `matches`, `request.time`, `request.auth.token`, errores que deniegan). **No es el motor de Google** y no sustituye al Simulador de reglas de Firebase Console; en la corrida del emulador oficial coincidió con él en todos los casos. Las reglas **sí se ejecutaron en el emulador oficial** (local, proyecto `demo-unitrack`), pero nada se ha probado contra Firebase real.

## 9. Lo que NO se ha podido probar

Todo lo que requiere el servicio real: crear una cuenta real, que llegue el correo de recuperación, el dominio autorizado, las reglas publicadas respondiendo de verdad, la latencia/cuotas de Firestore y la restricción de la clave. El emulador local no equivale al servicio real (cuotas, latencia, Authentication y claims reales). Hasta hacer esas pruebas manuales (§6) no se debe afirmar que la integración funciona en producción.

## 10. Siguientes pasos sugeridos

1. Publicar reglas, autorizar el dominio y probar el flujo con una cuenta real.
2. ~~Ejecutar las pruebas del emulador~~ (hecho, §12).
3. Ofrecer la sincronización en pantalla (vista previa + elección de estrategia + informe de conflictos), activando `FLAGS.sincronizacionAutomatica` solo cuando lo anterior esté probado.
4. Publicar datos institucionales (`institutionalCalendar`, pensums) desde fuera de la app.

## 11. Segunda auditoría (reglas ↔ datos reales)

Resultado de comparar `firestore.rules` con lo que generan `data-model.js`, `firestore-service.js` y `sync-service.js`, ejecutando las reglas reales con el intérprete:

**Hallazgos corregidos**
1. *Un solo registro inválido abortaba toda la sincronización:* `limpiarParaFirestore` lanzaba un error (lista dentro de lista, nombre de campo no válido) antes de escribir nada. Ahora cada registro se valida por separado; los inválidos se informan en `rechazados` y el resto se sincroniza.
2. *Sin control del tamaño de documento:* un registro de más de 1 MiB habría hecho fallar el lote entero. Se rechaza solo ese registro (límite práctico 900 000 bytes).
3. *Carrera al crear el perfil entre dos dispositivos:* el segundo `setDoc` se evalúa como actualización y las reglas lo rechazan (`createdAt` cambiaría), dejando el perfil «pendiente» para siempre. Ahora, ante un `permission-denied`, se relee el perfil y, si existe, se usa.
4. *Las pruebas anteriores no ejecutaban las reglas:* el Firestore falso usaba una comprobación escrita a mano. Ahora ejecuta el texto de `firestore.rules`, de modo que cualquier incompatibilidad entre cliente y reglas rompe las pruebas.
5. *`tests/firebase/rules/package.json` fijaba `@firebase/rules-unit-testing ^4`,* cuya dependencia par es una versión de `firebase` anterior a la 13.5.1 que usa la app; ahora `^6` (par `firebase ^13`, comprobado en el registro de npm) y `firebase-tools ^15.40`.

**Comprobado sin hallar rechazos:** perfil (crear con/sin `career`/`studentId`/`preferences`/`onboarding`, correo con mayúsculas, actualizar), las 8 colecciones (crear, reescribir, actualizar, borrado lógico, borrar), ids reales de la app (UUID, `acad-`, `hist-`), instituciones solo lectura, colecciones desconocidas denegadas. Ninguna operación legítima del cliente es rechazada por las reglas actuales (según el intérprete).

**Pendiente**
- ~~Ejecutar `tests/firebase/rules/` en el emulador oficial~~ (hecho, §12).
- Probar en el Simulador de reglas de Firebase Console y con una cuenta real antes de publicar. Publicar las reglas es una decisión manual posterior.
- Sin control de concurrencia optimista ni límite de cantidad de documentos (ver §5).

## 12. Pruebas con el emulador oficial (Java 21)

Entorno: Temurin 21.0.13, Node 22.23.5, `firebase-tools` 15.40.0 (emulador de Firestore v1.22.0), `@firebase/rules-unit-testing` 6.0.0, SDK `firebase` 13.5.1. Contra el emulador local `demo-unitrack`; no se publicó nada ni se usó Firebase real.

- **409 pruebas, 409 correctas, 0 fallidas** (`npm test` en `tests/firebase/rules/`): permisos de lectura, escritura, actualización y borrado; aislamiento entre dos usuarios; datos institucionales de solo lectura; colecciones desconocidas bloqueadas; y el contrato de los módulos reales de UniTrack con el SDK real.
- **Las reglas no necesitaron cambios**: el emulador oficial coincidió con el intérprete propio en todos los casos.
- **Sensibilidad:** con cinco reglas debilitadas a propósito el emulador hizo fallar 17, 5, 268, 8 y 112 pruebas (con las reglas reales, 0).
- **Problemas del montaje de pruebas corregidos:** `firebase-tools` rechaza reglas fuera de la carpeta del proyecto (ahora `npm test` copia `firestore.rules` antes de correr); y dos archivos de prueba en paralelo compartían proyecto y se borraban los datos entre sí (proyectos distintos y `--test-concurrency=1`).
- **Límites:** no se probó Authentication real, ni cuotas, ni latencia; Firebase Console (Simulador de reglas) sigue siendo la comprobación previa a publicar.

## 13. Rediseño del sistema de cuentas («Mi cuenta»)

Objetivo: que el estudiante tenga **un solo perfil** (nombre, universidad, carrera, pensum) y **una sola cuenta opcional**, sin tarjetas duplicadas ni listas de carreras repetidas. Las reglas de Firestore **no cambiaron** (409/409 con el emulador oficial); la sincronización sigue **desactivada** (`FLAGS.sincronizacionAutomatica=false`) y no se usa Storage, Cloud Functions ni servicios de pago.

### 13.1 Arquitectura

```
index.html (perfil local: nombre, foto, universidad UNPHU, carrera, pensum, «acceso»)
   │  ├─ pantalla de bienvenida (asistente `wz`): Iniciar sesión · Crear cuenta · Continuar sin cuenta
   │  ├─ página «Mi cuenta» (#cuenta): cabecera, información personal, información académica
   │  └─ UniTrackBridge: perfil(), alAutenticar(), alCerrarSesion(), alCuentaEliminada(), irAMiCuenta(), semillaPerfil()
   ▼
js/unitrack/  account-ui.js (diálogo de acceso: entrar · registro · recuperar)
              cuenta-pagina.js (seguridad y administración: contraseña, cerrar sesión, eliminar cuenta)
              dom.js (campos con botón mostrar/ocultar contraseña, errores)
              session.js (estados + registrar/entrar/cambiarNombre/guardarAcademico/cambiarClave/eliminarCuenta)
              auth-service.js · firestore-service.js (eliminarDatosDeUsuario) · validators.js · auth-errors.js
```

- **Fuente única de la carrera:** `S.settings.lib.c` (id de la biblioteca institucional). `settings.career` es solo su nombre derivado (se conserva por compatibilidad). La universidad es siempre **UNPHU** (campo de solo lectura). Hay un único selector de carrera/pensum (`acadPickHTML`), usado en Mi cuenta, en la vista Pensum y como búsqueda en el asistente.
- **Mi cuenta** es una ruta nueva (`#cuenta`, ítem «Mi cuenta» del menú, con icono de usuario y estado activo; en móvil vive en «Más»). Funciona con y sin cuenta. Se eliminaron el botón suelto «Cuenta UniTrack», la tarjeta «Perfil» y la tarjeta «Cuenta UniTrack» de Configuración (que conserva apariencia, preferencias, respaldos, importar/exportar y borrar datos locales).
- **Claves de `localStorage` nuevas (solo de este dispositivo):** `planificador-universitario:foto-v1` (foto de perfil, JPEG de 192 px) y `planificador-universitario:acceso-v1` (`{modo:'local'|'cuenta'}`: recuerda la elección para no repetir la bienvenida). Las claves existentes no se tocan.

### 13.2 Flujos

| Flujo | Qué pasa |
|---|---|
| Primera visita | Pantalla «Bienvenido a UniTrack · Tu vida universitaria, bajo control.» con tres acciones. Quien ya inició sesión (pista `cuenta-v1`) o eligió «sin cuenta» (`acceso-v1`) no vuelve a verla. |
| Crear cuenta | Nombre, correo, contraseña, repetir contraseña y aceptación → Firebase Authentication (el nombre se guarda con `updateProfile`) → perfil en Firestore con el UID → sigue **solo** con carrera y pensum (no se vuelve a pedir nombre ni correo). |
| Continuar sin cuenta | Sin Firebase, sin contraseña, sin correo: nombre → carrera → pensum → período. Todo en este dispositivo. |
| Crear cuenta después | Desde Mi cuenta. El nombre y la carrera ya existentes se reutilizan; no se borra nada ni se sobrescribe con valores vacíos; el perfil de la nube nace con la carrera/pensum actuales. **No se sube ni sincroniza ningún dato (materias, notas, horario…)** sin una acción explícita aparte. |
| Iniciar sesión | Si hay un nombre local distinto al de la cuenta, no se pisa ninguno en silencio (el local se conserva; si está vacío se toma el de la cuenta). Si no hay carrera, se lleva a Mi cuenta. |
| Cambiar nombre | Con cuenta: Firebase Auth + perfil de Firestore + local (si la nube falla, queda local y se avisa). Sin cuenta: local. |
| Cambiar carrera/pensum | Pasa por `libApply`: explica cuántas materias marcadas se conservan, crea copia de seguridad, archiva el pensum anterior en el historial; horario, notas y asistencia no se tocan. Con sesión, copia carrera/pensum al perfil de la nube (`preferences.universidad/carreraId/pensumId`). |
| Cambiar contraseña | Contraseña actual (reautenticación con `reauthenticateWithCredential`) → `updatePassword`. Si Firebase pide un inicio de sesión reciente, el mensaje en español dice cómo continuar. La contraseña nunca se guarda. |
| Cerrar sesión | Solo termina la sesión; la cuenta y los datos locales siguen. Acción separada de «Eliminar cuenta». |
| Eliminar cuenta | Advertencias, contraseña y casilla de confirmación → reautenticación → borra los documentos de las 8 colecciones del usuario y `users/{uid}` (verifica releyendo) → `deleteUser`. **Si la nube no puede borrarse (sin conexión, reglas que lo impiden), la cuenta NO se elimina y se informa.** Los datos locales se conservan. |

### 13.3 Correcciones

- **Botón mostrar/ocultar contraseña (`.cu-ojo`):** ya no se posiciona con `position:absolute; top:…`. El campo y el botón viven en un contenedor flexible (`.cu-ctl`) que tiene el borde; el botón queda dentro, centrado en vertical, sin tapar el texto, con área táctil ≥ 36×32 px, `aria-label`, `aria-pressed`, `aria-controls` y uso por teclado. Probado en escritorio (1280 px) y móvil (360 px) en registro, entrada y cambio de contraseña.
- **Nombre «—» tras registrarse:** `onAuthStateChanged` llegaba con el nombre vacío antes de terminar `updateProfile`, y la semilla del perfil local pisaba el nombre escrito. Ahora la sesión conserva el nombre escrito (`nombrePendiente`), espera a quedar «lista» y la interfaz muestra el nombre sin recargar (probado con un `updateProfile` retrasado 700 ms).
- **Duplicación de carrera:** había un selector libre (`career` de texto) y otro de biblioteca; ahora hay uno solo y el nombre se deriva del id.
- Vista Pensum sin pensum: llamaba a `libPickHTML` (retirado); usa el selector único.

### 13.4 Migración (compatibilidad con datos existentes)

`normalize()` (al cargar, importar o restaurar) aplica, **sin borrar nada**:
1. si ya existe `lib.c` → el nombre de la carrera se alinea con la biblioteca;
2. si solo había un nombre de carrera que coincide con la biblioteca (sin importar mayúsculas/acentos, o un texto parcial que identifica **una sola** carrera) → se deduce `lib.c`;
3. si es un texto libre que no existe en la biblioteca → se deja tal cual y Mi cuenta muestra «Sin carrera elegida» para que lo elijas;
4. nombre, correo antiguo (`settings.account`), créditos, materias, horarios, tareas, notas y asistencia no se tocan; `blank()` ahora incluye `lib:{c:'',p:''}`.

Los usuarios antiguos con datos no ven la bienvenida (el asistente solo aparece sin perfil ni datos). Los respaldos y la exportación JSON conservan su formato (no incluyen la foto ni datos de la cuenta).

### 13.5 Pruebas

- Node: 102 pruebas (`node --test tests/firebase/node/test_*.mjs`), incluidas 8 nuevas de servicios (nombre sin «—», cambio de nombre, datos académicos, cambio de contraseña, `requires-recent-login`, eliminación de datos y de cuenta con fallos honestos) y el SDK falso ampliado (`reauthenticateWithCredential`, `updatePassword`, `deleteUser`, `requires-recent-login`, lote con `delete`, `updateProfile` retrasado).
- Navegador (Playwright + SDK falso, `tests/firebase/test_app_cuenta.py`): 40 pruebas — bienvenida (escritorio y móvil), registro (sin repetir nombre/correo), sin cuenta, crear cuenta después, iniciar sesión, recuperar contraseña, Mi cuenta (nombre, carrera, pensum, foto, contraseña, cerrar sesión, eliminar cuenta con confirmación y fallos honestos), botón de contraseña, accesibilidad básica, migraciones y compatibilidad.
- Emulador oficial (Java 21): reglas sin cambios; **411/411** (las 409 anteriores + 2 nuevas con los módulos reales: carrera/pensum en `preferences` y cambio de nombre aceptados por las reglas, y `eliminarDatosDeUsuario` borrando las 8 colecciones y el perfil de una cuenta sin tocar a otra).

### 13.6 Límites conocidos

- **Cambio de correo no implementado:** el correo se muestra solo de lectura. Hacerlo bien exige `verifyBeforeUpdateEmail` (correo de verificación) y no se puede probar sin Firebase real.
- **Foto de perfil solo local** (no hay Firebase Storage): no viaja con la cuenta ni a otros dispositivos.
- **Eliminar cuenta con las reglas aún sin publicar:** mientras `firestore.rules` no esté publicada, Firestore deniega todo; el borrado de datos de la nube falla y, por diseño, la cuenta no se elimina (se informa). Tras publicar las reglas, el borrado es posible porque el dueño puede borrar sus 8 colecciones y `users/{uid}`.
- Nada de esto se probó contra Firebase real (Authentication, envío de correos, límites del plan Spark): solo contra el SDK falso y el emulador de reglas.
- El nombre local y el de la cuenta pueden diferir si se editan en dispositivos distintos; no hay sincronización automática (la elección se hace desde Mi cuenta).

## 14. Segunda fase: avance por carrera, selector único y pensums de solo consulta

### 14.1 Avance académico independiente por carrera y versión de pensum

**Modelo anterior (la causa del problema).** El avance (aprobadas `passed`, en plan `plan`, convalidadas `conv`, reprobadas `fail`, letras `lit`, semestre ofrecido `off`) vive dentro del pensum personal `S.pensum`. Al cambiar de carrera se creaba un pensum nuevo y se copiaba **automáticamente** lo que coincidía por código; el resto solo quedaba como una copia suelta en `pensumHist`. Al volver a Arquitectura se partía otra vez desde cero + lo que coincidiera con Medicina, así que parte del avance original «desaparecía».

**Modelo nuevo.** `S.progreso` (en `planificador-universitario:v2`, local; **no** se sube a Firestore) guarda **una entrada por combinación `carrera|pensum`** de la biblioteca institucional (`car-arq|pen-arq-1`):

```
progreso["car-arq|pen-arq-1"] = {
  c, p, at, name, origen,               // origen: '' | 'actual' | 'historial' (solo lo marca la migración)
  passed[], plan[], conv[], fail[],      // códigos de materia
  lit{código: 'A'|'B'|'C'}, off{código: 1..4},
  eq{código: {c, p, n, at}},             // origen de cada equivalencia aceptada
  meta                                   // origen/estado de revisión del pensum
}
```

No se inventaron campos: son exactamente los que ya tenía el pensum personal. Los créditos obtenidos, los períodos completados y el porcentaje de avance **se calculan** desde ese avance y la estructura del pensum, igual que antes. Las notas, el horario y la asistencia son de los períodos académicos y no dependen del pensum.

**Reglas.** `penArchive()` (que ya se llamaba en todo reemplazo o retiro del pensum) ahora también guarda el avance de la combinación activa (`progGuardarActivo`). Al elegir una combinación (`libApply`): si ya tiene avance guardado se **restaura tal cual**; si no, empieza en blanco. Nunca se sobrescribe el avance de otra combinación; `pensumHist` y las copias de seguridad se siguen creando como antes.

**Equivalencias.** Las materias que coinciden por código con el avance de la carrera anterior ya no se copian solas: el diálogo de cambio las **propone** (casilla opcional, desmarcada por defecto). Si se aceptan, se marcan como *convalidadas* y se anota su origen en `eq`; la entrada original de la carrera de origen no se modifica. «Información de mi pensum» muestra cuántas materias se reconocieron y desde dónde.

**Mi cuenta → «Avance guardado por carrera»** lista las combinaciones guardadas (solo lectura).

### 14.2 Migración desde el modelo anterior

`normalize()` (carga, importación, restauración) ejecuta `progMigrar()` **una sola vez** por dato (marca `progresoMig = {v:1, claves[], revertida?}`):
1. crea la primera entrada de la combinación activa a partir de `S.pensum` (`origen:'actual'`);
2. rescata además, para cada combinación de la biblioteca que aparezca en `pensumHist`, la copia más reciente (`origen:'historial'`): así el avance que se «perdía» al cambiar de carrera se recupera;
3. no toca `S.pensum` ni `S.pensumHist`, no pisa entradas existentes ni duplica (idempotente), y si algo falla no deja nada a medias;
4. antes de persistir, el arranque guarda una copia de seguridad con los datos tal como estaban («Antes de crear el historial de avance por carrera»);
5. **reversible:** Mi cuenta → Avance guardado → «Deshacer la migración inicial» elimina solo las entradas creadas por la migración que nadie volvió a guardar; los datos originales nunca se modificaron y la migración revertida no se vuelve a hacer sola.

Funciona igual sin cuenta Firebase y con ella; no se sube nada y la sincronización automática sigue desactivada. Importar/sincronizar con «reemplazar» fusiona `progreso` (`progMerge`) en vez de descartar el local; la exportación JSON incluye `progreso` y `progresoMig`.

### 14.3 Otros cambios

- **Selector único de carrera** (Mi cuenta): un solo desplegable con búsqueda integrada (filtra sin tildes, resalta coincidencias, estado sin resultados, ↑/↓/Home/End/Enter/Esc, `aria-activedescendant`, lista desplazable, móvil). Lee la biblioteca institucional (`LIB`); no hay un catálogo duplicado. Si la carrera tiene una sola versión, queda elegida.
- **Cambiar contraseña** es un único apartado: contraseña actual, nueva, repetir (fortaleza validada, reautenticación si Firebase la exige) y, debajo, «¿Olvidaste tu contraseña?», que confirma el correo de la cuenta y envía el enlace oficial de Firebase sin pedir la contraseña actual. No se guardan contraseñas en ningún almacenamiento propio.
- **Cerrar sesión** pide confirmación (modal «¿Quieres cerrar tu sesión?», Volver / Cerrar sesión); Volver y Escape no cambian nada; los datos locales y la cuenta se conservan.
- **Recursos UNPHU = solo consulta.** Se quitó «Usar como mi pensum»; solo se consulta (carreras, versiones, períodos, materias, créditos, requisitos) y se remite a Mi cuenta. Mirar la biblioteca no modifica el perfil ni el avance. La vista Pensum sin pensum también remite a Mi cuenta (el selector vive solo allí).
- **Presentación de pensums:** nombres claros («Pensum 2024-1»; «Pensum sin año» cuando el nombre de la versión no trae año: no se inventa) y sin avisos internos («pendiente de revisión», «extraído de un PDF», «compáralo con UNPHUSIST»…). **Solo es presentación**: `status`, `file`, `chk`, `added` y `meta.review` siguen intactos. El control de revisión previo al lanzamiento está en `docs/REVISION-PENSMUS-PRELANZAMIENTO.md` (0 de 25 pensums verificados).
- **Tarjetas del pensum** (Materias · Períodos · Créditos) en Mi cuenta y Recursos, con los datos del pensum elegido (si no trae créditos se muestra «—»). El campo «Créditos totales» manual solo aparece si el pensum no trae créditos.
- `sw.js`: `plan-v53`.

### 14.4 Pruebas de la segunda fase

- `tests/firebase/test_app_fase2.py` (navegador + SDK falso): Arquitectura→Medicina→Arquitectura, Arquitectura→Ing. Civil→Arquitectura, versiones 2024-1/2026-1 de una misma carrera (se inyecta una segunda versión en la biblioteca **solo en la prueba**), equivalencias opcionales con origen registrado, usuario sin cuenta y con cuenta (nada se sube), recarga y cierre/reapertura, migración (con historial rescatado, copia previa, idempotencia y reversión), datos corruptos, exportación; selector (filtro, resaltado, teclado, ARIA, móvil); contraseña (un apartado, débil, reautenticación, «olvidé» sin pedir contraseña); cierre de sesión con modal; Recursos de solo consulta; etiquetas y ausencia de avisos internos; tarjetas y créditos manuales.

### 14.5 Límites conocidos

- Cada carrera de la biblioteca tiene hoy **una sola** versión de pensum; el soporte de varias versiones por carrera está probado inyectando una segunda en la prueba, pero la biblioteca real aún no las trae.
- El avance por carrera es **local a cada dispositivo** (como el resto de los datos, mientras no haya sincronización automática).
- Los pensums siguen **sin verificar** (extraídos de PDF): el checklist previo al lanzamiento está pendiente y no se corrigió ningún dato de materias, créditos o períodos.
- Nada se probó contra Firebase real.

### 14.6 Ajustes de uso posteriores

- **Casilla de equivalencias** del diálogo «Cambiar tu pensum»: casilla de 28 px dentro de una fila completa (`label.eqf`, mínimo 64 px de alto, borde y fondo suave) que se marca o desmarca con un clic en cualquier parte; el texto está asociado con `label for` y un solo `change` por clic. Nace **desmarcada**. Debajo, un aviso en rojo («Debes marcar esta opción…») que pasa a verde («¡Perfecto! Se reconocerán…») al marcarla (`role=status`, `aria-live=polite`). La lógica de equivalencias y de progreso no cambió.
- **Nota sobre spam** bajo «¿Olvidaste tu contraseña?» (Mi cuenta → Seguridad), discreta y con un icono «i» en CSS. No cambia el envío del correo ni la configuración de Firebase Authentication.
- Pruebas: clase `MejorasDeUso` en `tests/firebase/test_app_fase2.py` (8 pruebas).

## 15. Perfil sincronizado entre dispositivos (nombre y foto)

> Estado: implementado en el repositorio y probado **solo** con el Firebase falso y el emulador de reglas. Las reglas modificadas **NO están publicadas** y nada se probó contra Firebase real. No se usa Firebase Storage, ni el plan Blaze, ni Cloud Functions.

### 15.1 Qué se sincroniza (y qué no)

- **Sí:** el **nombre** y la **foto de perfil** de quien tiene cuenta. Viven en el documento `users/{uid}` (campos `displayName` y `photo`).
- **No:** materias, horarios, notas, asistencia, tareas, avance académico ni pensums. La sincronización de datos académicos **no se tocó** (sigue desactivada: `FLAGS.sincronizacionAutomatica = false`).
- Quien **no** tiene cuenta no cambia nada: su nombre y su foto siguen en este dispositivo (`planificador-universitario:v2` y `:foto-v1`).

### 15.2 Arquitectura

| Pieza | Qué hace |
| --- | --- |
| `js/unitrack/foto.js` (nuevo) | Constantes y validación de la foto; `comprimirImagen` (recorte cuadrado centrado, hasta 512 × 512, WebP o JPEG de respaldo, probando tamaños y calidades hasta que los datos quepan); `dataUrlDeFoto` (solo arma la URL de imagen si la foto tiene la forma exacta esperada). |
| `firestore-service.js` | `actualizarPerfil` acepta `photo` (valida antes de enviar; `photo: null` borra el campo). `observarPerfil` abre **una sola** escucha `onSnapshot` sobre `users/{uid}`. |
| `session.js` | Mantiene la escucha mientras haya sesión; la cierra al salir, al eliminar la cuenta o al destruir la sesión. `cambiarFoto` / `quitarFoto` guardan y **verifican releyendo** el perfil. |
| `index.html` | «Mi cuenta»: vista previa de la foto antes de guardar, «Guardar en mi cuenta», «Quitar foto de mi cuenta» (con confirmación), estados de carga y de error. `perfilNube(p)` pasa el nombre central a los datos locales. |

Reglas de comportamiento:

- **La nube manda** para quien tiene cuenta: al iniciar sesión y en cada cambio en vivo se usa el nombre central.
- Un nombre **vacío** (o solo espacios) de la nube **nunca** pisa un nombre válido.
- Los eventos repetidos, el eco de mis propias escrituras y los reintentos no vuelven a pintar nada (se compara una firma del perfil).
- Si estás escribiendo en el campo del nombre, un cambio remoto actualiza el título pero **no borra tu borrador**.
- Sin conexión no cambia nada; al volver la conexión la escucha entrega el estado más reciente.
- La foto de la cuenta **no se copia** a `localStorage` (así no queda en el dispositivo tras cerrar sesión). La foto local de quien no tiene cuenta se queda en `foto-v1` y **no se sube sola**: existe el botón «Usar la foto de este dispositivo en mi cuenta».
- Si las reglas aún no permiten leer el perfil (hoy, mientras no se publiquen), la cuenta sigue funcionando, no se abre la escucha y la foto queda local.

### 15.3 Dónde se guarda la foto y por qué

La foto va **dentro del perfil**: `users/{uid}.photo = { data, type, w, h }` (`data` en base64 sin prefijo; `type` = `image/webp` o `image/jpeg`; `w` y `h` ≤ 512).

- No necesita Storage (que exige plan Blaze): funciona en **Spark**.
- Se borra junto con el perfil: no quedan archivos huérfanos al eliminar la cuenta.
- Costo: la foto (≤ 120 000 caracteres base64, unos 90 KB) viaja en **cada lectura del perfil**. Con una escucha por sesión, una lectura inicial más una por cambio, el uso es mínimo para el plan gratuito.
- Si algún día la foto pesara demasiado o hubiera muchos usuarios, la alternativa sería Storage (requiere Blaze): no se activa sin tu decisión.

### 15.4 Reglas (`firestore.rules`) — modificadas, NO publicadas

El único cambio respecto a la versión anterior: se admite el campo opcional `photo` en el perfil, con esta validación (`photoValid`):

- `photo` es un mapa con **exactamente** `data`, `type`, `w`, `h`.
- `type` solo `image/webp` o `image/jpeg`.
- `data` es texto no vacío de **hasta 120 000 caracteres**.
- `w` y `h` son enteros entre 1 y 512.

Seguridad que se mantiene: solo la persona dueña (`uid` de la sesión validada) lee o escribe su perfil; **no se pueden listar** perfiles; el correo debe coincidir con el del token; `createdAt` no cambia; `updatedAt == request.time`; sin `role`/`admin`/`claims`. La ruta de la foto es el propio perfil: no se abre ninguna ruta nueva.

Límite conocido: las reglas verifican tamaño, tipo y medidas, pero **no** que `data` sea base64 válido; eso lo comprueba el cliente (`validarFoto`) y al mostrarla solo se usa si tiene la forma exacta esperada (nada de lo que llegue de la nube se inserta tal cual en la página).

**Antes de publicar las reglas** (decisión tuya, no se hizo): pega `firestore.rules` en Firebase Console → Firestore → Reglas → *Simulador de reglas* y prueba, como la persona dueña, una escritura de `photo` válida y una de 120 001 caracteres; o ejecuta el emulador (`tests/firebase/rules`, ver su README). Hasta que las publiques, contra el proyecto real la foto en la nube fallará con «permiso denegado» y la app seguirá usando la foto local.

### 15.5 Pruebas

- Node: `tests/firebase/node/test_perfil_nube.mjs` (13): foto, servicio, escucha en vivo, dos sesiones, nombre vacío, desconexión y reconexión, fallos de permisos y de red, cerrar sesión, eliminar cuenta, aislamiento entre personas.
- Emulador de reglas: 32 casos nuevos «foto · …» en `tests/firebase/rules/casos.mjs` (límite de 120 000 / 120 001, tipos, medidas, campos extra, otra persona, sin sesión, no listar).
- Navegador (app real + Firebase falso): `tests/firebase/test_app_perfil.py` (18): nombre de PC a celular y en vivo, foto subida y vista en otro dispositivo, imagen grande reducida, formatos no compatibles, cancelar, varios cambios y quitar, cambios remotos en vivo, foto manipulada en la nube ignorada, sin conexión, sin cuenta (foto local, sin pedir nada a Firebase), eliminar cuenta, una sola escucha, accesibilidad y móvil.
- `tests/firebase/test_reglas_estaticas.py`: ahora exige el campo `photo` y la ausencia de Storage.
- `sw.js`: `plan-v54` (añade `foto.js` a la lista de módulos guardados).

### 15.6 Riesgos y pendientes

- **Nada probado contra Firebase real.** Todo se verificó con el SDK falso y el emulador.
- Las reglas nuevas están solo en el repositorio; hasta publicarlas, la foto de la cuenta no funcionará en el proyecto real.
- `preferences` sigue sin tope de tamaño en las reglas (preexistente); el tope total de 1 MiB por documento de Firestore sigue siendo el límite duro.
- Conflictos: gana el último cambio que llega a Firestore (no hay fusión campo a campo entre dos dispositivos que editan a la vez).
- La compresión depende del navegador (WebP vía canvas); si no hay WebP se usa JPEG.

---

## 16. Sincronización de datos — Fase 0 (cimientos; NO sincroniza ni migra nada)

Esta fase solo construye y prueba las piezas. **No envía nada a Firebase, no migra datos, no cambia reglas y no cambia el comportamiento de la app** para quien no activa la prueba beta (apagada por defecto, por cuenta y por dispositivo). Detalle de la arquitectura aprobada: informe técnico de la sincronización (arquitectura local primero, un documento por registro, sombra, cola derivada, fusión de tres vías, escuchas incrementales).

### 16.1 Módulos nuevos (`js/unitrack/`)

| Módulo | Qué hace |
|---|---|
| `modelo.js` | Modelo de datos v2: `S` ⇄ registros. Añade **`S.progreso`** (un registro `pensumProgress/prog-{carrera}__{pensum}` por cada combinación usada), `S.progresoMig` (`userTools/progmig`), período seleccionado (`userTools/view`), registro de estudio por mes (`userTools/study-AAAA-MM`) y deja la identidad (nombre, carrera, `lib`, `ob`, cuenta local) **fuera** de `userTools/settings`. Lo que no se puede sincronizar (id no válido) se avisa y **se conserva** al aplicar. |
| `fusion.js` | Fusión de tres vías **por campo** (base, local, nube). Listas con id se fusionan por id; códigos de materia (aprobadas/en plan/convalidadas/reprobadas) por altas y bajas respecto a la base; notas por casilla; asistencia por fecha; registro de estudio como multiconjunto. Borrar contra editar: gana la edición. Un código no puede tener dos estados. **Notas, asistencia, materias, horario, períodos y avance académico se PREGUNTAN** si el mismo campo cambió de forma distinta; tareas y ajustes se resuelven solos (gana lo más reciente, la copia perdedora queda registrada). Simétrica: `fusionar(B,L,R)` = `fusionar(B,R,L)`. |
| `motor.js` | Planificación pura por registro (subir, bajar, adoptar, borrar, decisión) y ejecución contra una nube **abstracta** («comparar y cambiar» con revisión). Faltar en la nube **nunca** es borrar; borrados masivos y dispositivos que perdieron casi todo lo que recordaban piden decisión («restaurar» trae todo de la nube sin escribir en ella); respaldo antes de tocar datos locales; idempotente tras cortes. |
| `sombra.js` | Copia «sombra» (lo último acordado con la nube) en **IndexedDB** (`unitrack-sync`), aislada por cuenta; lotes atómicos; lápidas con revisión. Si se pierde no se pierde ningún dato. |
| `cola.js` | Cola de cambios **derivada** (crear/editar/borrar = diferencia con la sombra): sobrevive a recargas y no puede desfasarse. Marcas de tiempo, errores con espera creciente (2 s … 5 min). |
| `estado-sync.js` | Estados visibles: sincronizado, sincronizando, pendiente, sin conexión, error, decisión, observación (Fase 0) y desactivado; textos claros. |
| `dispositivo.js` | Identificador aleatorio del navegador (`…:dispositivo-v1`, sin datos personales) e interruptor beta por cuenta (`…:sync-beta-v1`). |
| `observador.js` | Solo Fase 0: con la prueba activa, toma una instantánea inicial en la sombra y calcula los cambios pendientes tras cada `persist()`. No importa Firebase ni usa la red. |

`data-model.js`, `sync-core.js` y `sync-service.js` (sincronización manual preparada, apagada) **no cambian** (solo se exporta `ordenarComoBase`).

### 16.2 Lo que ve la persona

En «Mi cuenta» (con sesión), entre «Información académica» y «Seguridad», aparece «Sincronización de datos · beta», apagada. Al activarla muestra un indicador discreto («Observación local · N cambios registrados · todavía no se envía nada»). Al desactivarla se borra la copia de control de este dispositivo. Sin cuenta no aparece nada y no se crea ninguna clave ni base de datos.

### 16.3 Decisiones de diseño relevantes para las fases siguientes

- La fuente central es la cuenta: en la primera vinculación, si lo local y la nube difieren y no hay base, **la nube gana en las colecciones automáticas** (ajustes) y se **pregunta** en las que no deben perder datos; un dispositivo vacío nunca pisa la nube con valores por defecto.
- El historial académico es permanente: cada `carrera|pensum` tiene su registro; cambiar de carrera nunca borra otro; `pensumHist` es inmutable.
- `aplicarEstado` de la app ya une `pensumHist` y `progreso` con lo local (nunca los pierde): se mantiene.
- Reglas (NO publicadas, sin cambios en esta fase): en la Fase 2 hará falta el campo `rev` («comparar y cambiar») y restringir ids por colección; se probará en el emulador y las publicas tú.
- Limitaciones conocidas: la hora del dispositivo solo desempata colecciones automáticas (nunca notas/asistencia/avance); `study.log` se reordena por mes al aplicarse; la hora del servidor y las escuchas incrementales llegan con la nube real (Fase 2).

### 16.4 Pruebas

- Node (sin red): `test_fase0_modelo.mjs` (11), `test_fase0_fusion.mjs` (19), `test_fase0_motor.mjs` (26: escenarios + **10 semillas de convergencia** con 3 dispositivos, desconexiones y decisiones; `FUZZ_N=300` ejecuta 300 más), `test_fase0_infra.mjs` (14).
- Navegador (app real + Firebase falso): `test_app_sync_fase0.py` (13; **sustituido en la Fase 1** por `test_app_sync_fase1.py`, que conserva posición de la tarjeta, apagada sin rastro, otra cuenta no hereda, móvil y Service Worker, y cambia lo demás porque ahora sí se sincroniza): posición de la tarjeta, oculta sin cuenta, actualización con Service Worker, apagada sin rastro, activar no envía nada, cola derivada y persistente, desactivar limpia, cerrar sesión, otra cuenta no hereda, sin IndexedDB, móvil.
- `sw.js`: `plan-v56` (Fase 1: `plan-v57`; módulos nuevos en la lista; los módulos `js/…` se piden «red primero»: antes, con «copia primero», la primera recarga tras una actualización seguía usando el módulo viejo y la tarjeta tardaba una recarga más en verse. Prueba: `ActualizacionConServiceWorker`).
- Si una actualización no se ve: recarga la página **dos veces** (la primera instala el Service Worker nuevo) o, en DevTools → Application → Service Workers, marca «Update on reload» / «Unregister».

---

## 17. Sincronización de datos — Fase 1 (recuperar la cuenta en otro dispositivo; beta por cuenta)

Primera fase en la que los datos **sí** viajan a la cuenta, y solo si la persona activa «Sincronización de datos · beta» en Mi cuenta (apagada por defecto, por cuenta). `FLAGS.sincronizacionAutomatica` (el interruptor global) **sigue en `false`**. Sin cuenta, sin activarla o sin conexión, la app se comporta como antes. **Las reglas de Firestore NO están publicadas** (ver 17.6): contra el Firebase real, hoy la nube negaría todo y la tarjeta mostraría un aviso amable sin tocar los datos locales.

### 17.1 Qué se sincroniza y cómo se recupera

| Se sincroniza (colección `users/{uid}/…`) | Detalle |
|---|---|
| `userTools/academic` (nuevo) | carrera (`career`), carrera y pensum activos (`lib`), universidad. **No** lleva nombre, `ob` ni la cuenta local (el nombre ya vive en el perfil). |
| `pensumProgress/current` + `prog-{carrera}__{pensum}` | pensum activo y **un avance independiente por cada combinación carrera+pensum** usada. El avance de la carrera activa se publica siempre al día (`leerEstadoSync` en el puente). Cambiar de carrera nunca borra el avance de otra. |
| `pensumProgress/hist-…` | historial de pensums (inmutable, se une por id). |
| `subjects`, `schedules`, `grades`, `attendance`, `tasks`, `academicPeriods`, `userTools` (ajustes, registro de estudio por mes, comparador) | como en la Fase 0 (modelo v2). |

**Primer inicio de sesión en un dispositivo nuevo** (flujo): abrir UniTrack → «Iniciar sesión» → pantalla «Recuperando tu información...» (el asistente de bienvenida no se muestra mientras tanto) → la cuenta se lee y se aplica en el dispositivo → se va a Inicio. Si la cuenta nunca se configuró, se muestra el asistente de siempre. Resultados posibles de `recuperarCuenta()`: `recuperado`, `recuperado-basico` (cuenta que aún no sincroniza datos pero tiene carrera y pensum en el perfil: se restauran desde la biblioteca y no se pide el asistente), `decisiones` (se abre «Revisar y decidir»), `sin-configurar`, `error` (diálogo con «Reintentar» / «Continuar sin recuperar»; nada se borra) y `sin-sesion`. También ocurre al abrir la app cuando ya hay una cuenta conocida pero el dispositivo está vacío.

Dispositivo **con datos propios** que inicia sesión en una cuenta que ya sincroniza: se pregunta «¿Unir los datos de este dispositivo con los de tu cuenta?» (nunca se unen solos). «No sincronizar aquí» se recuerda (`…:sync-rechazo-v1`, clave nueva) y no vuelve a preguntar.

### 17.2 Módulos (`js/unitrack/`)

| Módulo | Qué hace |
|---|---|
| `sincronizador.js` | Orquesta: motor de la Fase 0 + nube de Firestore + sombra (IndexedDB, aislada por uid) + app. Pasadas serializadas, espera tras cada cambio (1,5 s), escucha en vivo de otros dispositivos, «online/offline», reintentos con espera creciente, copia de seguridad antes de activar (`puente.makeBackup`), interruptor por cuenta guardado en el perfil (`preferences.sincronizacion`), `recuperarCuenta()`, decisiones y `olvidar(uid)` al eliminar la cuenta. Reemplaza a `observador.js` en `cloud.js` (el observador y sus pruebas se conservan). |
| `nube-firestore.js` | Implementa la «nube» abstracta del motor sobre Firestore: lectura incremental por `updatedAt` (hora del **servidor**), escritura «comparar y cambiar» (`rev`), escucha `onSnapshot`. Un `permission-denied` se distingue de un conflicto releyendo el documento. Rechaza antes de enviar lo que Firestore no admite (listas anidadas, ~1 MB). |
| `conflictos-texto.js` / `decisiones-ui.js` | Traducen las decisiones a frases («Notas de «Cálculo I» · Nota 2: este dispositivo 55, tu cuenta 70») y ofrecen la ventana «Revisar y decidir» (elegir cada una o todas; «Decidir después» no pierde nada). |
| `modelo.js` / `fusion.js` / `motor.js` (cambios) | registro `userTools/academic`; dos pensums activos distintos = **una** decisión («Pensum que queda activo») y el avance de cada carrera se conserva con cualquier elección; `at` del avance = el más reciente (nunca conflicto); opción `nubePrimero` (dispositivo vacío: gana la cuenta sin preguntas). |
| `session.js` | `guardarSincronizacion(activa)` (interruptor en el perfil; conserva el resto de `preferences`). |

Puente (`window.UniTrackBridge`, `index.html`): `leerEstadoSync`, `aplicarSync` (aplica exactamente lo decidido por el motor; ya no mezcla historiales a ciegas), `dispositivoVacio`, `recuperarBasico`, `ofrecerUnion`.

### 17.3 Protección de los datos

- Copia de seguridad (la de «Respaldos») antes de activar y antes de que el motor cambie datos locales. Faltar en la nube **nunca** se interpreta como borrar; un dispositivo vacío trae la cuenta en lugar de vaciarla; si un dispositivo perdió casi todo, se pide confirmación («Restaurar desde mi cuenta» es la opción recomendada).
- Notas, asistencia, materias, períodos y avance académico: si el mismo campo cambió distinto en dos dispositivos, **se pregunta**; mientras tanto ese registro no se envía ni se cambia.
- Desactivar la sincronización o cerrar sesión no borra nada (ni local ni en la nube). Eliminar la cuenta borra solo su información en la nube (como antes) y la copia de control de este dispositivo.
- Aislamiento por uid: ruta de Firestore, sombra, interruptor beta y copia de control; probado que dos cuentas nunca se mezclan.
- Compatibilidad: no cambia ninguna clave de localStorage existente; claves nuevas solo con cuenta y sincronización: `…:dispositivo-v1`, `…:sync-beta-v1` (Fase 0) y `…:sync-rechazo-v1`. Documentos de Firestore anteriores (sin `rev`) se leen como revisión 0.

### 17.4 Reglas (`firestore.rules`) — modificadas, **NO publicadas**

El sobre admite dos campos opcionales: `rev` (entero ≥ 1) y `device` (texto 1–40). Crear: `rev` ausente o `1`. Actualizar: `rev == rev anterior + 1` (si el documento anterior no tenía, `1`). Eso hace que dos dispositivos no puedan pisarse: el que escribe con una revisión vieja recibe `permission-denied`, relee y fusiona. Los sobres sin `rev` (la sincronización manual antigua) siguen siendo válidos.

### 17.5 Pruebas (qué es simulado y qué es el emulador oficial)

| Nivel | Qué prueba | Archivos |
|---|---|---|
| **Simulado** (Node, SDK de Firestore falso que ejecuta las reglas reales con un intérprete propio) | nube con revisiones, recuperación sin repetir el asistente, Arquitectura→Medicina→Arquitectura, conflictos y elección, desconexión, dos cuentas, textos, interruptor | `tests/firebase/node/test_fase1_nube.mjs` (18), `test_fase1_modelo_texto.mjs` (8); reglas: casos nuevos de `rev`/`device` en `tests/firebase/rules/casos.mjs` + 3 mutaciones nuevas en `test_reglas_ejecutadas.mjs` |
| **Simulado** (app real en Chromium + Firebase falso, dos «dispositivos») | recuperar en un dispositivo nuevo con «Recuperando tu información...» y sin asistente, cuenta conocida al abrir, historial por carrera entre dispositivos, ventana de decisiones (nube / este dispositivo / decidir después), unir un dispositivo con datos, sin conexión, fallos de la nube, permisos denegados, cuentas distintas, móvil, actualización con Service Worker | `tests/firebase/test_app_sync_fase1.py` |
| **Emulador oficial de Firestore** (SDK real 13.5.1, reglas reales) | `rev` como «comparar y cambiar», doc anterior sin `rev`, lectura incremental con hora del servidor, dos dispositivos con conflicto, escucha en vivo real, aislamiento entre cuentas, 128 casos nuevos de reglas | `tests/firebase/rules/sync.emulador.test.mjs` (8) + `casos.mjs` vía `firestore.rules.test.mjs`; `cd tests/firebase/rules; npm test` → 579 |
| **Firebase real** | **Nada se probó contra Firebase real**: ni Authentication, ni las reglas publicadas, ni la red real. | — |

### 17.6 Pendiente / límites conocidos

- Hay que publicar las reglas revisadas (tú, en Firebase Console) y probar con dos dispositivos reales antes de ofrecer la beta.
- Cada registro se sube con una escritura propia (secuencial): suficiente para el volumen de un estudiante; se puede pasar a lotes después.
- La hora del dispositivo solo desempata colecciones automáticas (ajustes, tareas); nunca notas, asistencia o avance.
- El interruptor de la cuenta vive en `preferences.sincronizacion` del perfil (no hay un documento aparte).
- `S.progreso` de la carrera activa se refresca solo al sincronizar (vista `leerEstadoSync`), no en `localStorage`; la app lo guarda como siempre al cambiar de carrera.
- Una cuenta sin sincronización de datos que solo tiene carrera/pensum en el perfil se restaura desde la biblioteca; si el pensum que usó era importado desde PDF (no de la biblioteca) no se puede restaurar sin sincronización.