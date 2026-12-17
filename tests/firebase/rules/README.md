# Pruebas de `firestore.rules` con el emulador (preparadas, NO ejecutadas)

Estas pruebas usan el emulador de Firestore. **No se pudieron ejecutar al preparar la integración**: el emulador necesita Java 11 o superior y el equipo de desarrollo tiene Java 8.

## Cómo correrlas (una vez, en un equipo con Node 18+ y Java 11+)

```powershell
cd tests/firebase/rules
npm install
npm test
```

`npm install` instala `firebase-tools` y `@firebase/rules-unit-testing` **solo dentro de esta carpeta** (UniTrack no usa npm ni tiene `package.json` en la raíz). El proyecto es `demo-unitrack`: el emulador no toca el proyecto real `unitrack-8e9ff` ni necesita iniciar sesión en Firebase.

## Qué cubren

Dueño vs. otro usuario vs. anónimo; que no se puedan listar perfiles; que no existan roles ni campos extra; correo igual al de la cuenta; `createdAt` inmutable; sobre válido (`id`, `schemaVersion`, `updatedAt == request.time`, `deleted`, `data`); colecciones cerradas; ids con formato; instituciones solo lectura; y la regla final de «todo denegado».

## Mientras tanto

- `tests/firebase/test_reglas_estaticas.py` (sí corre en la suite normal) revisa el texto de las reglas.
- Antes de publicar, prueba las reglas a mano en Firebase Console → Firestore Database → Reglas → **Simulador de reglas** (ver `docs/FIREBASE-UNITRACK.md`).
