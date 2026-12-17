# Pruebas de `firestore.rules` con el emulador oficial (preparadas, NO ejecutadas)

**Estado honesto:** estas pruebas **no se han ejecutado nunca** en el emulador. El emulador de Firestore necesita **Java 11 o superior** y el equipo donde se preparó UniTrack solo tiene **Java 1.8.0** (un JRE 8). Por eso `firestore.rules` **no ha sido verificada con el motor oficial de Firebase**.

Lo que sí se ejecuta hoy, en la suite normal (`python -m unittest discover -s tests -t .`):

| Prueba | Qué hace | Límite |
|---|---|---|
| `tests/firebase/node/test_reglas_ejecutadas.mjs` | Ejecuta **el texto real** de `firestore.rules` con un intérprete propio (`fake_sdk/evaluador-reglas.js`) sobre los mismos casos que usa el emulador (`casos.mjs`) y añade pruebas de sensibilidad (si se debilita una regla, alguna prueba debe fallar). | El intérprete lo escribimos nosotros: **no es el motor de Google**. Puede tener diferencias sutiles de semántica. |
| `tests/firebase/node/test_evaluador.mjs` | Prueba el propio intérprete con reglas pequeñas y conocidas. | Idem. |
| `tests/firebase/node/test_contrato.mjs` y los tests de sincronización | Hacen pasar lo que UniTrack realmente escribe por las reglas reales (vía el intérprete). | Idem. |
| `tests/firebase/test_reglas_estaticas.py` | Revisa el texto de las reglas. | No evalúa nada. |

## El problema de Java y cómo resolverlo

Síntoma: `firebase emulators:exec` falla con un mensaje sobre Java («Could not spawn `java -version`» o «Firestore Emulator … requires Java 11+»).

1. Comprueba la versión: `java -version`. Si dice `1.8.0_…`, es Java 8 y no sirve.
2. Instala un **JDK 21** (por ejemplo Eclipse Temurin; con `winget install EclipseAdoptium.Temurin.21.JDK`). Java 21 sirve también para las versiones recientes de `firebase-tools`, que piden más que Java 11.
3. Cierra y vuelve a abrir la terminal. Si `java -version` sigue mostrando 1.8, el `PATH` aún apunta al Java viejo (en Windows suele ser `C:\Program Files\Java\jre1.8…` o `C:\Program Files (x86)\Common Files\Oracle\Java\javapath`). Pon `JAVA_HOME` en la carpeta del JDK nuevo y su `bin` **antes** en el `PATH`:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Eclipse Adoptium\jdk-21.0.x-hotspot'   # ajusta la ruta real
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
java -version
```

## Cómo correrlas (Node 22 o superior y Java 21 o al menos 11)

```powershell
cd tests/firebase/rules
npm install
npm test
```

`npm install` instala `firebase-tools`, `firebase` y `@firebase/rules-unit-testing` **solo dentro de esta carpeta** (UniTrack no usa npm ni tiene `package.json` en la raíz). El proyecto es `demo-unitrack`: el emulador no toca el proyecto real `unitrack-8e9ff` ni necesita iniciar sesión en Firebase.

Versiones: `@firebase/rules-unit-testing@6` declara `firebase ^13` como dependencia par (comprobado en el registro de npm), por eso `firebase` está fijado en `13.5.1`, igual que el SDK de la app. `firebase-tools@16` exige Node 22 o superior. **Estas versiones no se han instalado ni probado**: si `npm install` o el emulador se quejan, ajústalas y anota el cambio aquí.

## Qué cubren

`casos.mjs` es la lista única de casos (más de 300): dueño vs. otro estudiante vs. sin sesión; perfiles (crear, actualizar, borrar, listar; sin roles ni `admin`/`claims`; campos desconocidos; correo igual al de la cuenta sin distinguir mayúsculas; `createdAt` inmutable; `updatedAt == request.time`; tipos y longitudes); las 8 colecciones de registros con sobre válido e inválido, borrado lógico, ids con formato (80 caracteres, sin punto, espacio ni acento); colecciones y subcolecciones desconocidas; datos institucionales (lectura solo con sesión, escritura nunca, también en rutas anidadas); y la regla final de «todo denegado».

Los casos se escriben una vez y los usan los dos ejecutores; si añades un caso, queda en ambos.

## Si el emulador y el intérprete discrepan

Manda el emulador. Corrige `fake_sdk/evaluador-reglas.js` (o `firestore.rules`, si el defecto es de las reglas) y vuelve a correr la suite.

## Además

Antes de publicar, prueba las reglas a mano en Firebase Console → Firestore Database → Reglas → **Simulador de reglas** (ver `docs/FIREBASE-UNITRACK.md`). Publicarlas es una decisión manual posterior.
