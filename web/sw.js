// Service worker de TEAM NEXUS: guarda la app y el último pronóstico para usarlos sin señal.
// Subir VERSION cuando cambie index.html, app.js, textos.js o los íconos.
const VERSION = 'nexus-v4';
const APP = ['./', './index.html', './app.js', './textos.js', './manifest.webmanifest', './icono.svg', './icono-192.png', './icono-512.png'];
const DATOS = 'data/pronostico.json';

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(APP)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.endsWith(DATOS)) {
    // pronóstico: red primero (si hay señal, lo más nuevo); si no, el último guardado, marcado como tal
    e.respondWith(fetch(e.request).then((r) => {
      if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(DATOS, copia)); }
      return r;
    }).catch(() => caches.open(VERSION).then((c) => c.match(DATOS)).then((r) => {
      if (!r) return Response.error();
      const h = new Headers(r.headers); h.set('X-Nexus-Origen', 'cache');
      return r.blob().then((b) => new Response(b, { status: 200, headers: h }));
    })));
    return;
  }
  // la app: lo guardado primero (abre al instante y sin señal)
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then((r) => r || fetch(e.request)));
});
