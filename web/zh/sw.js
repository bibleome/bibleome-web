/* Bibleome PWA Service Worker (Project 162, BAPP2)
 * - Never caches /api/auth/* or /api/user/* (private user data)
 * - Network-first for HTML (always fetches latest shell when online, falls back to cache offline)
 * - Stale-while-revalidate for public read-only Scripture/OIA JSON APIs
 * - Cache-first for versioned static assets
 */
const CACHE_SHELL = 'bibleome-shell-v2';
const CACHE_DATA = 'bibleome-data-v1';
const SHELL_URLS = [
  '/',
  '/manifest.json',
  '/logo.png',
  '/icon-192.png',
  '/icon-512.png',
  '/favicon.svg',
  '/app/app-shell.css',
  '/app/auth-sync.js',
  '/app/app-shell.js',
  '/app/canvas-blocks.js',
  '/explore/',
  '/me/'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_SHELL).then((c) => c.addAll(SHELL_URLS).catch(() => {})).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== CACHE_SHELL && k !== CACHE_DATA)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Never cache private auth/user endpoints or large MP4 video streams
  if (
    url.pathname.startsWith('/api/auth') ||
    url.pathname.startsWith('/api/user') ||
    url.pathname.endsWith('.mp4')
  ) {
    return;
  }

  // Public read-only Bibleome APIs: stale-while-revalidate for offline reading
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(
      caches.open(CACHE_DATA).then(async (cache) => {
        const cached = await cache.match(req);
        const netPromise = fetch(req)
          .then((resp) => {
            if (resp && resp.ok) cache.put(req, resp.clone());
            return resp;
          })
          .catch(() => cached);
        return cached || netPromise;
      })
    );
    return;
  }

  // HTML navigations: network-first, offline fallback to cached shell
  if (req.mode === 'navigate' || (req.headers.get('accept') || '').includes('text/html')) {
    event.respondWith(
      fetch(req)
        .then((resp) => {
          if (resp && resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_SHELL).then((c) => c.put(req, copy));
          }
          return resp;
        })
        .catch(() => caches.match(req).then((r) => r || caches.match('/')))
    );
    return;
  }

  // Static assets: cache-first with background refresh
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((resp) => {
        if (resp && resp.ok) {
          const copy = resp.clone();
          caches.open(CACHE_SHELL).then((c) => c.put(req, copy));
        }
        return resp;
      });
    })
  );
});
