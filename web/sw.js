// Service worker mínimo de ControlDMX: sólo está para que Chrome / Edge ofrezcan «Instalar
// la app». No guarda nada en caché: la consola siempre habla con el servidor de esta PC, y
// una copia vieja de la página podría mandar órdenes que el servidor ya no entiende.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (ev) => ev.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});        // todo va a la red, como sin service worker
