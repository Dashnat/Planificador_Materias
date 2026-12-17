// firebase-tools exige que el archivo de reglas esté dentro de la carpeta del proyecto (la que tiene firebase.json); firestore.rules vive
// en la raíz del repositorio. Antes de cada corrida se copia aquí (la copia está en .gitignore y nunca se edita a mano).
// Las pruebas además cargan el texto de ../../../firestore.rules directamente, así que lo evaluado es siempre el archivo real.
import { copyFileSync } from 'node:fs';
copyFileSync(new URL('../../../firestore.rules', import.meta.url), new URL('./firestore.rules.copia', import.meta.url));
console.log('firestore.rules copiado a tests/firebase/rules/firestore.rules.copia');
