"use strict";
// Instalar ControlDMX como app de Chrome / Edge (ventana propia, ícono en el escritorio y en
// el menú Inicio). El botón «Instalar app» de la barra aparece sólo cuando el navegador lo
// permite y la consola no está ya abierta como app.
{
  const boton = document.getElementById("instalar-app");
  let pedido = null;

  const comoApp = () => matchMedia("(display-mode: standalone)").matches
    || matchMedia("(display-mode: window-controls-overlay)").matches;

  // sin service worker: Chrome y Edge ya no lo piden para instalar, y uno registrado en la
  // ventana de la consola coincidió con que se cerrara sola (2026-12-18). Se borra el viejo.
  navigator.serviceWorker?.getRegistrations?.().then((rs) => rs.forEach((r) => r.unregister())).catch(() => {});

  window.addEventListener("beforeinstallprompt", (ev) => {
    ev.preventDefault();                  // sin el cartel automático: lo ofrece nuestro botón
    pedido = ev;
    if (boton && !comoApp()) boton.hidden = false;
  });

  boton?.addEventListener("click", async () => {
    if (!pedido) {
      window.ControlDMX?.avisar?.("Para instalarla: menú ⋮ del navegador › «Transmitir, guardar y compartir» › «Instalar ControlDMX»");
      return;
    }
    pedido.prompt();
    const { outcome } = await pedido.userChoice;
    pedido = null;
    boton.hidden = true;
    if (outcome === "accepted") window.ControlDMX?.avisar?.("ControlDMX quedó instalada: abrila desde el escritorio o el menú Inicio");
  });

  window.addEventListener("appinstalled", () => { if (boton) boton.hidden = true; });
}
