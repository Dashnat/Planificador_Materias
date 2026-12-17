# Pruebas de `firestore.rules` con el emulador oficial

**Estado:** ejecutadas con el **Firebase Emulator Suite** (emulador de Firestore v1.22.0 descargado por `firebase-tools`), Java **Temurin 21.0.13**, Node 22.23.5, `firebase-tools` 15.40.0, `@firebase/rules-unit-testing` 6.0.0 y `firebase` (SDK web) 13.5.1, el mismo que usa la app.

Resultado de la última corrida: **409 pruebas, 409 correctas, 0 fallidas** (`npm test`, ~35 s). Corren solo contra el emulador local (proyecto `demo-unitrack`): no tocan el proyecto real `unitrack-8e9ff`, no inician sesión y **no publican nada**.

| Archivo | Qué prueba |
|---|---|
| `firestore.rules.test.mjs` | Los casos de `casos.mjs` (más de 400 pruebas con el emulador): lectura, escritura, actualización y borrado; dueño vs. otro estudiante vs. sin sesión; perfiles (campos cerrados, sin roles, correo de la cuenta, `createdAt` inmutable, `updatedAt` del servidor); las 8 colecciones con sobre válido e inválido; ids; colecciones desconocidas; datos institucionales de solo lectura; regla final de «todo denegado». |
| `contrato.emulador.test.mjs` | Los módulos **reales** de UniTrack (`firestore-service.js`, `sync-service.js`, `data-model.js`) con el SDK real contra el emulador: crear/actualizar el perfil, escribir las 8 colecciones con ids reales, borrado lógico, aislamiento entre dos usuarios, carrera al crear el perfil, registros no guardables, sincronización entre dos dispositivos y lectura institucional. La autenticación se simula con los contextos del emulador (uid + correo en el token): el servicio real de Authentication no interviene. |
| `casos.mjs` | Lista única de casos; también la usa el intérprete propio de la suite normal (`tests/firebase/node/test_reglas_ejecutadas.mjs`). |

## Cómo correrlas

Requisitos: Node 22 o superior y **Java 11 o superior** (probado con JDK 21).

```powershell
cd tests/firebase/rules
npm install
npm test
```

- `npm install` instala `firebase-tools`, `firebase` y `@firebase/rules-unit-testing` **solo dentro de esta carpeta** (UniTrack no usa npm; `node_modules` y `package-lock.json` están en `.gitignore`).
- La primera vez, `firebase-tools` **descarga el JAR del emulador de Firestore** (130 MB) a `~/.cache/firebase/emulators`. Con `CI=true` evita preguntas interactivas.
- `npm test` ejecuta antes `copiar-reglas.mjs`: `firebase-tools` exige que el archivo de reglas esté dentro de la carpeta del proyecto, así que se copia `firestore.rules` a `firestore.rules.copia` (ignorada por git). Además, las pruebas cargan el texto de `../../../firestore.rules` directamente, de modo que lo evaluado es siempre el archivo real.
- Los dos archivos de prueba usan **proyectos distintos** (`demo-unitrack` y `demo-unitrack-contrato`) y `--test-concurrency=1`: `clearFirestore()` borra un proyecto entero y, si dos archivos compartieran proyecto, se pisarían (se observó en la primera corrida conjunta).
- `firebase-tools` 15 avisa de que la versión 16 pedirá Java 25 o superior; con Java 21 funciona hoy.

### Si falla por Java

Síntoma: el emulador no arranca y menciona Java. Comprueba `java -version`; si dice `1.8.0`, el `PATH` aún apunta al Java 8. Instala un JDK 21 (por ejemplo `winget install EclipseAdoptium.Temurin.21.JDK`), abre una terminal nueva y, si hace falta, pon su `bin` al principio del `PATH` y define `JAVA_HOME`.

## Pruebas de sensibilidad (¿las pruebas detectan reglas débiles?)

`UNITRACK_REGLAS_ALTERNATIVAS` (ruta a un archivo de reglas) sustituye a `firestore.rules` **solo en las pruebas**, para comprobar que se detecta un debilitamiento. Con cinco reglas debilitadas a propósito (se ignora al dueño, instituciones escribibles, regla final abierta, perfil sin lista cerrada de campos, sobre sin validar), el emulador hizo fallar 17, 5, 268, 8 y 112 pruebas respectivamente. Con el archivo real: 0.

## Mientras no se corra el emulador

La suite normal (`python -m unittest discover -s tests -t .`) ejecuta los mismos casos con un intérprete propio del lenguaje de reglas (`tests/firebase/fake_sdk/evaluador-reglas.js`). Ese intérprete **no es el motor de Google**; en la corrida del emulador coincidió con él en todos los casos.

## Además

Antes de publicar las reglas, pruébalas a mano en Firebase Console → Firestore Database → Reglas → **Simulador de reglas** (ver `docs/FIREBASE-UNITRACK.md`). Publicarlas es una decisión manual posterior.
