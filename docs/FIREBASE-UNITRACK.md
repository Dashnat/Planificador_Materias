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
| `tests/firebase/test_app_cuenta.py` | la app real por HTTP local con el SDK simulado: pantallas, registro/entrada/salida, persistencia al recargar, validaciones, modo sin servicio, protección sin sesión, aislamiento entre cuentas, sincronizar entre dos dispositivos, exportar sin datos de cuenta, claves de `localStorage`, sin errores de JS | sí (necesita Playwright) |
| `tests/firebase/test_reglas_estaticas.py` | texto de `firestore.rules` (sin `if true`, dueño, campos cerrados, instituciones de solo lectura, regla final) | sí |
| `tests/firebase/rules/` | las reglas **ejecutadas** en el emulador | **no** (necesita Java 11+; ver su README) |

## 9. Lo que NO se ha podido probar

Todo lo que requiere el servicio real: crear una cuenta real, que llegue el correo de recuperación, el dominio autorizado, las reglas publicadas respondiendo de verdad, la latencia/cuotas de Firestore y la restricción de la clave. También las reglas en el emulador (Java 8 en el equipo de desarrollo). Hasta hacer esas pruebas manuales (§6) no se debe afirmar que la integración funciona en producción.

## 10. Siguientes pasos sugeridos

1. Publicar reglas, autorizar el dominio y probar el flujo con una cuenta real.
2. Ejecutar las pruebas del emulador (Java 11+).
3. Ofrecer la sincronización en pantalla (vista previa + elección de estrategia + informe de conflictos), activando `FLAGS.sincronizacionAutomatica` solo cuando lo anterior esté probado.
4. Publicar datos institucionales (`institutionalCalendar`, pensums) desde fuera de la app.
