/* Todo service worker. Served from /sw.js (scope "/").
   - /static/*   : cache-first (cache name is versioned: bump VERSION when assets change)
   - pages (GET navigations): network-first, last good copy as fallback, /cevrimdisi/ if nothing cached
   - never cached: non-GET, /api/, /ui/ (HTMX partials, JSON), any XHR/fetch with HX-Request */
const VERSION = 'v1';
const STATIC = 'todo-static-' + VERSION;
const PAGES = 'todo-pages-' + VERSION;
const OFFLINE_URL = '/cevrimdisi/';
const PRECACHE = [
  OFFLINE_URL, '/manifest.webmanifest',
  '/static/css/app.css', '/static/js/app.js', '/static/vendor/htmx.min.js', '/static/vendor/alpine.min.js',
  '/static/fonts/geist-sans-latin-400-normal.woff2', '/static/fonts/geist-sans-latin-500-normal.woff2',
  '/static/fonts/geist-sans-latin-600-normal.woff2', '/static/fonts/geist-sans-latin-700-normal.woff2',
  '/static/fonts/geist-mono-latin-400-normal.woff2', '/static/fonts/geist-mono-latin-500-normal.woff2',
  '/static/icons/icon.svg', '/static/icons/icon-192.png', '/static/icons/icon-512.png',
];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(STATIC).then(c => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => ![STATIC, PAGES].includes(k)).map(k => caches.delete(k))))
      .then(() => self.clients.claim()));
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;                       // never cache POST & co
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/ui/') || url.pathname === '/sw.js') return;
  if (req.headers.get('HX-Request')) return;              // HTMX partials

  if (url.pathname.startsWith('/static/') || url.pathname === '/manifest.webmanifest') {
    event.respondWith(caches.match(req).then(hit => hit || fetch(req).then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(STATIC).then(c => c.put(req, copy)); }
      return res;
    })));
    return;
  }

  if (req.mode === 'navigate') {
    event.respondWith(fetch(req).then(res => {
      const cacheable = res.ok && !res.redirected && !url.pathname.startsWith('/giris/');
      if (cacheable) { const copy = res.clone(); caches.open(PAGES).then(c => c.put(req, copy)); }
      return res;
    }).catch(() => caches.match(req).then(hit => hit || caches.match(OFFLINE_URL))));
  }
});

self.addEventListener('sync', event => {
  if (event.tag === 'todo-quickadd') {
    event.waitUntil(self.clients.matchAll({ type: 'window' }).then(cs => cs.forEach(c => c.postMessage('todo-flush'))));
  }
});
