"use strict";
// Tener la página del celular como app (ícono en la pantalla de inicio, sin barra del
// navegador). La consola se sirve por http en la red de la casa (no https), y Chrome en
// Android sólo instala apps de verdad desde sitios seguros: por eso, si el navegador no
// ofrece instalarla, el botón ⤓ explica cómo hacerlo en cada teléfono.
{
  const boton = document.getElementById("m-instalar");
  const hoja = document.getElementById("m-hoja-instalar");
  const texto = document.getElementById("m-instalar-texto");
  let pedido = null;

  const comoApp = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const ua = navigator.userAgent;
  const iphone = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  const android = /Android/.test(ua);
  const origen = location.origin;

  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  }
  if (!comoApp) boton.hidden = false;

  window.addEventListener("beforeinstallprompt", (ev) => {
    ev.preventDefault();
    pedido = ev;
    boton.classList.add("listo");             // el navegador la deja instalar: un toque alcanza
  });
  window.addEventListener("appinstalled", () => { boton.hidden = true; hoja.close?.(); });

  function explicar() {
    const pasos = [];
    if (iphone) {
      pasos.push(`<p>En <b>Safari</b>: tocá <b>Compartir</b> (el cuadrado con la flecha) › <b>Agregar a inicio</b> › <b>Agregar</b>.</p>
        <p class="m-chico">Se abre a pantalla completa, como una app.</p>`);
    } else if (android) {
      pasos.push(`<p><b>Rápido:</b> menú <b>⋮</b> de Chrome › <b>Agregar a la pantalla principal</b>. Queda el ícono; puede abrirse con la barra del navegador.</p>
        <p><b>Como app completa</b> (una sola vez):</p>
        <ol>
          <li>En Chrome abrí <code>chrome://flags/#unsafely-treat-insecure-origin-as-secure</code></li>
          <li>Pegá esta dirección en el cuadro: <code id="m-origen">${origen}</code> <button class="m-tecla chica" id="m-copiar">Copiar</button></li>
          <li>Ponelo en <b>Enabled</b> y tocá <b>Relaunch</b>.</li>
          <li>Volvé a esta página y tocá <b>⤓</b>: ahora aparece <b>Instalar</b>.</li>
        </ol>
        <p class="m-chico">Hace falta porque la consola se sirve por la red de tu casa sin https.</p>`);
    } else {
      pasos.push(`<p>Menú del navegador › <b>Instalar</b> o <b>Agregar a la pantalla de inicio</b>.</p>`);
    }
    pasos.push(`<p class="m-chico">La app abre <code>${origen}/movil</code>: si la PC cambia de dirección en la red, volvé a escanear el código QR de la consola (Remoto) y reinstalala.</p>`);
    texto.innerHTML = pasos.join("");
    document.getElementById("m-copiar")?.addEventListener("click", async (ev) => {
      try { await navigator.clipboard.writeText(origen); ev.target.textContent = "Copiado ✓"; }
      catch { ev.target.textContent = "Mantené apretada la dirección para copiarla"; }
    });
    hoja.showModal();
  }

  boton.addEventListener("click", async () => {
    if (pedido) {
      pedido.prompt();
      const { outcome } = await pedido.userChoice;
      pedido = null;
      if (outcome === "accepted") boton.hidden = true;
      return;
    }
    explicar();
  });
  document.getElementById("m-instalar-cerrar").addEventListener("click", () => hoja.close());
}
