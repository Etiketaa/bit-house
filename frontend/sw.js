/* Service Worker · Bit House PWA */
const CACHE = 'bit-house-v1';
const ASSETS = [
  '/', '/manifest.json', '/assets/logo-emblema.png',
  '/static/styles.css', '/static/app.js',
  '/assets/fonts/Poppins-Regular.ttf',
  '/assets/fonts/Poppins-Medium.ttf',
  '/assets/fonts/Poppins-SemiBold.ttf',
  '/assets/fonts/Poppins-Bold.ttf'
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith('/api/')) return; // No cachear API
  e.respondWith(
    caches.match(e.request).then(r => r || fetch(e.request).then(res => {
      if (res.ok && e.request.method === 'GET') {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
      }
      return res;
    }).catch(() => caches.match('/')))
  );
});

// Mensaje para actualización
self.addEventListener('message', e => {
  if (e.data === 'skipWaiting') self.skipWaiting();
});