// Shows a clear page when there is no signal. Nothing else is stored on purpose: an old
// price or rating must never look current, and Wealth Tree figures are private.
const CACHE = 'mosee-offline-1'
const OFFLINE = '/offline.html'

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => cache.add(new Request(OFFLINE, { cache: 'reload' })))
      .then(() => self.skipWaiting())
  )
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name)
    // Lets the page request start while this worker is still waking up.
    await self.registration.navigationPreload?.enable()
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', event => {
  if (event.request.mode !== 'navigate') return
  event.respondWith((async () => {
    try {
      return (await event.preloadResponse) || (await fetch(event.request))
    } catch {
      return (await caches.match(OFFLINE)) || Response.error()
    }
  })())
})
