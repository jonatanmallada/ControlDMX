// Ya no se usa service worker (Chrome y Edge instalan la app sólo con el manifiesto). Este
// archivo queda para borrar el que se registró el 2026-12-18 en las PCs que lo tengan: se
// da de baja solo y no intercepta nada.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (ev) => ev.waitUntil(self.registration.unregister()));
