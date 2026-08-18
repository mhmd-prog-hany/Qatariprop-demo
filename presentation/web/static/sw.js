/**
 * QatariProp Enterprise — Service Worker v6
 * Premium Progressive Web App
 */

const CACHE_VERSION = 'qp-v6-enterprise';
const STATIC_CACHE  = `${CACHE_VERSION}-static`;
const DYNAMIC_CACHE = `${CACHE_VERSION}-dynamic`;
const API_CACHE     = `${CACHE_VERSION}-api`;

const PRECACHE_ASSETS = [
  '/',
  '/dashboard',
  '/static/manifest.json',
  'https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@300;400;500;600;700&family=Cairo:wght@400;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap',
  'https://cdn.tailwindcss.com',
  'https://unpkg.com/htmx.org@1.9.12',
];

const OFFLINE_PAGE = '/offline';
const CACHE_MAX_AGE = 7 * 24 * 60 * 60 * 1000; // 7 days
const DYNAMIC_MAX   = 50;
const API_MAX       = 30;

//  Install 
self.addEventListener('install', event => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(STATIC_CACHE).then(cache => {
      return cache.addAll(PRECACHE_ASSETS).catch(err => {
        console.warn('[SW] Precache partial failure:', err);
      });
    })
  );
});

//  Activate 
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(
        keys
          .filter(k => k.startsWith('qp-') && ![STATIC_CACHE, DYNAMIC_CACHE, API_CACHE].includes(k))
          .map(k => caches.delete(k))
      )
    ).then(() => clients.claim())
  );
});

//  Fetch strategy 
self.addEventListener('fetch', event => {
  const { request } = event;
  const url = new URL(request.url);

  // Skip non-GET, chrome-extension, ws
  if (request.method !== 'GET' ||
      url.protocol === 'chrome-extension:' ||
      url.protocol === 'ws:' ||
      url.protocol === 'wss:') {
    return;
  }

  // Auth + form posts — network only
  if (['/login', '/register', '/logout'].includes(url.pathname)) {
    return;
  }

  // API / HTMX partials — network first, fallback cache
  if (url.pathname.startsWith('/api/') ||
      url.pathname.includes('/_partial') ||
      request.headers.get('HX-Request')) {
    event.respondWith(networkFirstAPI(request));
    return;
  }

  // Static assets — cache first
  if (url.pathname.startsWith('/static/') ||
      url.hostname.includes('fonts.googleapis') ||
      url.hostname.includes('fonts.gstatic') ||
      url.hostname.includes('cdn.jsdelivr') ||
      url.hostname.includes('unpkg.com') ||
      url.hostname.includes('cdnjs.cloudflare')) {
    event.respondWith(cacheFirst(request, STATIC_CACHE));
    return;
  }

  // HTML pages — stale-while-revalidate
  if (request.headers.get('accept')?.includes('text/html')) {
    event.respondWith(staleWhileRevalidate(request));
    return;
  }

  // Default — network first
  event.respondWith(networkFirst(request));
});

//  Strategies 
async function cacheFirst(request, cacheName) {
  const cached = await caches.match(request);
  if (cached) return cached;
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(cacheName);
      cache.put(request, response.clone());
    }
    return response;
  } catch {
    return new Response('Offline', { status: 503 });
  }
}

async function networkFirst(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(DYNAMIC_CACHE);
      cache.put(request, response.clone());
      trimCache(DYNAMIC_CACHE, DYNAMIC_MAX);
    }
    return response;
  } catch {
    const cached = await caches.match(request);
    return cached || new Response('Offline', { status: 503 });
  }
}

async function networkFirstAPI(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(API_CACHE);
      cache.put(request, response.clone());
      trimCache(API_CACHE, API_MAX);
    }
    return response;
  } catch {
    const cached = await caches.match(request);
    return cached || new Response(JSON.stringify({ error: 'offline', cached: false }), {
      status: 503,
      headers: { 'Content-Type': 'application/json' }
    });
  }
}

async function staleWhileRevalidate(request) {
  const cached = await caches.match(request);
  const fetchPromise = fetch(request).then(response => {
    if (response.ok) {
      caches.open(DYNAMIC_CACHE).then(cache => {
        cache.put(request, response.clone());
        trimCache(DYNAMIC_CACHE, DYNAMIC_MAX);
      });
    }
    return response;
  }).catch(() => null);
  return cached || fetchPromise;
}

async function trimCache(cacheName, maxEntries) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  if (keys.length > maxEntries) {
    await cache.delete(keys[0]);
  }
}

//  Background sync 
self.addEventListener('sync', event => {
  if (event.tag === 'sync-payments') {
    event.waitUntil(syncOfflinePayments());
  }
});

async function syncOfflinePayments() {
  // Placeholder for offline payment queue sync
  console.log('[SW] Syncing offline payments...');
}

//  Push notifications 
self.addEventListener('push', event => {
  if (!event.data) return;
  const data = event.data.json();
  event.waitUntil(
    self.registration.showNotification(data.title || 'QatariProp', {
      body: data.body || '',
      icon: '/static/icons/icon-192.png',
      badge: '/static/icons/icon-192.png',
      dir: 'rtl',
      lang: 'ar',
      data: { url: data.url || '/dashboard' },
      actions: data.actions || [],
    })
  );
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const url = event.notification.data?.url || '/dashboard';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clientList => {
      for (const client of clientList) {
        if (client.url === url && 'focus' in client) return client.focus();
      }
      return clients.openWindow(url);
    })
  );
});


//  Push Notifications (Android / iOS 16.4+) 
self.addEventListener('push', event => {
  if (!event.data) return;
  let payload;
  try { payload = event.data.json(); }
  catch { payload = { title: 'QatariProp', body: event.data.text() }; }

  const options = {
    body:    payload.body   || '',
    icon:    payload.icon   || '/static/icons/icon-192.png',
    badge:   payload.badge  || '/static/icons/icon-72.png',
    tag:     payload.tag    || 'qatariprop-notification',
    data:    payload.data   || { url: '/dashboard' },
    vibrate: [100, 50, 100],
    requireInteraction: payload.requireInteraction || false,
    actions: payload.actions || [
      { action: 'open',    title: 'فتح',    icon: '/static/icons/icon-48.png' },
      { action: 'dismiss', title: 'إغلاق' },
    ],
    dir: 'rtl',
    lang: 'ar',
  };

  event.waitUntil(
    self.registration.showNotification(payload.title || 'QatariProp', options)
  );
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  if (event.action === 'dismiss') return;

  const targetUrl = (event.notification.data && event.notification.data.url)
    ? event.notification.data.url
    : '/dashboard';

  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
      for (const client of list) {
        if (new URL(client.url).origin === self.location.origin) {
          client.focus();
          return client.navigate(targetUrl);
        }
      }
      return clients.openWindow(targetUrl);
    })
  );
});

//  Background Sync (Payment reminders, contract alerts) 
self.addEventListener('sync', event => {
  if (event.tag === 'sync-payments') {
    event.waitUntil(syncPendingPayments());
  } else if (event.tag === 'sync-contracts') {
    event.waitUntil(syncExpiringContracts());
  }
});

async function syncPendingPayments() {
  try {
    const response = await fetch('/api/v1/payments/pending-reminders', {
      credentials: 'include',
    });
    if (response.ok) {
      const data = await response.json();
      if (data.count > 0) {
        await self.registration.showNotification('QatariProp — تذكير دفع', {
          body: `لديك ${data.count} دفعة معلقة تستحق قريباً`,
          icon: '/static/icons/icon-192.png',
          badge: '/static/icons/icon-72.png',
          tag: 'payment-reminder',
          data: { url: '/payments' },
          dir: 'rtl',
          lang: 'ar',
        });
      }
    }
  } catch (err) {
    console.warn('[SW] syncPendingPayments failed:', err);
  }
}

async function syncExpiringContracts() {
  try {
    const response = await fetch('/api/v1/contracts/expiring-soon', {
      credentials: 'include',
    });
    if (response.ok) {
      const data = await response.json();
      if (data.count > 0) {
        await self.registration.showNotification('QatariProp — عقود تنتهي قريباً', {
          body: `${data.count} عقد ينتهي خلال 30 يوماً`,
          icon: '/static/icons/icon-192.png',
          tag: 'contract-expiry',
          data: { url: '/contracts?filter=expiring' },
          dir: 'rtl',
          lang: 'ar',
        });
      }
    }
  } catch (err) {
    console.warn('[SW] syncExpiringContracts failed:', err);
  }
}

//  Periodic Background Sync (Chrome Android) 
self.addEventListener('periodicsync', event => {
  if (event.tag === 'daily-digest') {
    event.waitUntil(sendDailyDigest());
  }
});

async function sendDailyDigest() {
  try {
    await fetch('/api/v1/notifications/daily-digest', {
      method: 'POST',
      credentials: 'include',
    });
  } catch (err) {
    console.warn('[SW] daily-digest sync failed:', err);
  }
}
