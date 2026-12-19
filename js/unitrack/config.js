/* UniTrack · configuración de Firebase (una sola fuente de verdad).
 *
 * La «apiKey» de una aplicación web de Firebase NO es un secreto: solo identifica el proyecto. Lo que protege los datos son las reglas de
 * Firestore (firestore.rules) y la autenticación, no esta clave. Aun así, conviene restringirla por dominio en Google Cloud Console
 * (ver docs/FIREBASE-UNITRACK.md). Aquí nunca van contraseñas, claves privadas ni cuentas de servicio.
 */

export const FIREBASE_VERSION = '13.5.1';
export const FIREBASE_CDN = 'https://www.gstatic.com/firebasejs/' + FIREBASE_VERSION;

export const firebaseConfig = Object.freeze({
  apiKey: 'AIzaSyDL26DMDouEfi56L_J0MSvPSzBh3MTUqns',
  authDomain: 'unitrack-8e9ff.firebaseapp.com',
  projectId: 'unitrack-8e9ff',
  storageBucket: 'unitrack-8e9ff.firebasestorage.app',
  messagingSenderId: '451047658470',
  appId: '1:451047658470:web:de19d87b80af14f43b7c27',
});

/* Versión del esquema de los documentos que UniTrack escribe en Firestore (sobre «envoltorio» y perfil). */
export const SCHEMA_VERSION = 1;

/* Claves NUEVAS de localStorage (las existentes —planificador-universitario:v2, :respaldos, :inst-v1— no se tocan):
 *  - cuenta: solo una pista de la última sesión (uid, correo, nombre) para saber si conviene cargar Firebase al abrir. Nunca contraseñas ni tokens.
 *  - sync:   metadatos de sincronización (qué versión de cada registro se acordó con la nube). No contiene los datos del estudiante. */
export const STORAGE_KEYS = Object.freeze({
  cuenta: 'planificador-universitario:cuenta-v1',
  sync: 'planificador-universitario:sync-v1',
  dispositivo: 'planificador-universitario:dispositivo-v1', // identificador aleatorio de este navegador (sin datos personales)
  syncBeta: 'planificador-universitario:sync-beta-v1',      // interruptor beta por cuenta: {uid: true}; apagado por defecto
});

/* Colecciones de cada usuario: users/{uid}/<colección>/{id}. */
export const USER_COLLECTIONS = Object.freeze({
  subjects: 'subjects',               // materias (sin horario, notas ni asistencia)
  schedules: 'schedules',             // horario de cada materia (sus sesiones), con el id de la materia
  tasks: 'tasks',                     // tareas/actividades personales y fechas académicas personales
  grades: 'grades',                   // notas de cada materia, con el id de la materia
  attendance: 'attendance',           // asistencia de cada materia, con el id de la materia
  academicPeriods: 'academicPeriods', // períodos académicos
  pensumProgress: 'pensumProgress',   // pensum cargado, su progreso y su historial
  userTools: 'userTools',             // preferencias, estudio y comparador de horarios (un documento cada uno)
});

/* Colecciones institucionales: solo lectura para estudiantes (se publican fuera de la app; ver docs). */
export const INSTITUTIONAL_COLLECTIONS = Object.freeze(['institutionalCalendar', 'academicPrograms', 'pensums', 'publishedResources']);

/* Interruptores. La sincronización de datos está preparada y probada, pero NO se activa sola: no se migran datos de nadie todavía. */
export const FLAGS = Object.freeze({
  sincronizacionAutomatica: false,
});

export const LIMITES = Object.freeze({
  nombreMin: 2,
  nombreMax: 60,
  correoMax: 120,
  claveMin: 8,
  claveMax: 128,
});
