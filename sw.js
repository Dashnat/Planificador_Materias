/* Service worker del Planificador universitario.
   Guarda la app para que abra sin internet. Cambia VERSION al publicar una actualización. */
const VERSION = 'plan-v57';
// 'reload' ignora la caché HTTP del servidor: así una versión nueva nunca guarda archivos viejos.
// Archivos sin los que la app no abre: si falta alguno, la instalación falla (y se reintenta).
const SHELL = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png', './apple-touch-icon.png'];
// Archivos que mejoran la experiencia (lector de PDF local): se guardan uno a uno y, si faltan, no impiden instalar.
const OPCIONALES = ['./pdf.min.js', './pdf.worker.min.js',
  // Cuenta UniTrack (Firebase): módulos propios, para que la app abra igual sin internet.
  './js/unitrack/cloud.js', './js/unitrack/config.js', './js/unitrack/sdk.js', './js/unitrack/session.js', './js/unitrack/auth-service.js',
  './js/unitrack/auth-errors.js', './js/unitrack/foto.js', './js/unitrack/validators.js', './js/unitrack/account-ui.js', './js/unitrack/firestore-service.js',
  './js/unitrack/data-model.js', './js/unitrack/sync-core.js', './js/unitrack/sync-service.js', './js/unitrack/dom.js', './js/unitrack/cuenta-pagina.js',
  './js/unitrack/observador.js', './js/unitrack/modelo.js', './js/unitrack/fusion.js', './js/unitrack/motor.js', './js/unitrack/sombra.js',
  './js/unitrack/cola.js', './js/unitrack/estado-sync.js', './js/unitrack/dispositivo.js',
  './js/unitrack/sincronizador.js', './js/unitrack/nube-firestore.js', './js/unitrack/conflictos-texto.js', './js/unitrack/decisiones-ui.js'];
// Servicios de Google/Firebase (inicio de sesión y Firestore): NUNCA se interceptan ni se guardan (llevan sesiones y datos de la persona).
const SIN_INTERCEPTAR = new Set(['firestore.googleapis.com', 'identitytoolkit.googleapis.com', 'securetoken.googleapis.com', 'www.googleapis.com', 'apis.google.com', 'firebaseinstallations.googleapis.com', 'unitrack-8e9ff.firebaseapp.com']);

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(VERSION)
      .then(c => c.addAll(SHELL.map(u => new Request(u, { cache: 'reload' }))).then(() => Promise.all(OPCIONALES.map(u => c.add(new Request(u, { cache: 'reload' })).catch(() => null)))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSION).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const mismo = url.origin === self.location.origin;
  if (SIN_INTERCEPTAR.has(url.hostname)) return; // el navegador lo resuelve directamente
  // Datos del calendario institucional (JSON): siempre de la red; la app guarda su propia copia aparte. Nunca se cachean aquí.
  if ((req.headers.get('accept') || '') === 'application/json') return;
  // Páginas: primero la red (para ver actualizaciones), y si no hay internet, la copia guardada.
  if (req.mode === 'navigate') {
    e.respondWith(
      fetch(req, { cache: 'no-cache' }).then(r => { if (r.ok) { const cp = r.clone(); caches.open(VERSION).then(c => c.put('./index.html', cp)); } return r; })
        .catch(() => caches.match('./index.html'))
    );
    return;
  }
  // Módulos de la app (js/…): primero la red, y la copia guardada solo si no hay internet. Con «copia primero» una actualización tardaba una
  // recarga extra en verse (la primera recarga todavía usaba el módulo viejo): así una versión nueva se ve en la primera recarga.
  if (mismo && /\/js\/.+\.js$/.test(url.pathname)) {
    e.respondWith(
      fetch(req, { cache: 'no-cache' }).then(r => { if (r.ok) { const cp = r.clone(); caches.open(VERSION).then(c => c.put(req, cp)); } return r; })
        .catch(() => caches.match(req))
    );
    return;
  }
  // Archivos propios: copia guardada y se refresca en segundo plano.
  if (mismo) {
    e.respondWith(
      caches.match(req).then(hit => {
        const red = fetch(req, { cache: 'no-cache' }).then(r => { if (r.ok) { const cp = r.clone(); caches.open(VERSION).then(c => c.put(req, cp)); } return r; }).catch(() => hit);
        return hit || red;
      })
    );
    return;
  }
  // Recursos externos (lector de PDF, fuentes): se guardan al usarlos una vez.
  e.respondWith(
    fetch(req).then(r => { if (r.ok || r.type === 'opaque') { const cp = r.clone(); caches.open(VERSION).then(c => c.put(req, cp)); } return r; })
      .catch(() => caches.match(req))
  );
});
