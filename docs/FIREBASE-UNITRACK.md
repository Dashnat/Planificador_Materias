# UniTrack · integración con Firebase (primera etapa)

Estado: **cuentas (registro, inicio y cierre de sesión, recuperación de contraseña) listas y probadas con un Firebase simulado; reglas de Firestore escritas pero NO publicadas; sincronización de datos preparada y probada con una nube simulada, pero desactivada.** Nada de esto se ha probado contra el servicio real de Google (ver §9).

UniTrack sigue funcionando exactamente igual sin cuenta: los datos viven en este dispositivo (`localStorage`), con sus exportaciones JSON y copias de seguridad. La cuenta es opcional.

## 1. Qué se agregó (y qué no se tocó)

| | |
|---|---|
| Nuevo | `js/unitrack/*.js` (módulos ES), `firestore.rules`, esta guía, `tests/firebase/` |
| Cambiado (lo mínimo) | `index.html` (diálogo `#dCuenta`, tarjeta «Cuenta UniTrack» al final de Configuración, botón «Cuenta UniTrack» en el menú lateral, puente `UniTrackBridge`, cargador del módulo, CSS `cu-*`), `sw.js` (versión `plan-v50`, módulos nuevos sin conexión, **Google/Firebase nunca se interceptan**), `.gitignore` |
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
users/{uid}                                  perfil: schemaVersion, displayName, email, career, studentId?, createdAt, updatedAt, preferences, onboarding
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
