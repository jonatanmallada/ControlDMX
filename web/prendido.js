"use strict";
// «¿Qué está prendido?»: indicador en la barra de arriba (visible desde cualquier pestaña)
// y panel con cada fuente que está dando luz — escena (y si la maneja la cola, «Al ritmo»
// o una línea), Canales, Programador, Ejecutores, Flash, Prueba, humo… — con cuántos
// canales y luces toca, un botón para liberarla y «Liberar todo» (deja sólo la escena;
// el show guardado no cambia). El servidor lo calcula (Consola.que_esta_prendido) y lo
// manda con la salida en vivo cada ~0,4 s. Pedido del 2026-12-18: «hay veces que se
// quedan prendidas las luces sin nada que las esté habilitando».
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let ultimo = null;

function pintarIndicador(p) {
  const fuentes = (p.fuentes || []).filter((f) => f.clave !== "reposo");
  const led = $("prendido-led");
  const avisos = fuentes.some((f) => f.aviso && f.clave === "interfaz");
  led.className = "led" + (avisos ? " mal" : p.fuera_de_escena ? " aviso" : fuentes.length ? " ok" : "");
  $("prendido-cuenta").textContent = fuentes.length ? String(fuentes.length) : "0";
  const boton = $("prendido-abrir");
  boton.classList.toggle("con-capas", p.fuera_de_escena > 0);
  boton.title = "¿Qué está prendido?" + (fuentes.length ? "\n" + fuentes.map((f) => "· " + f.nombre).join("\n")
    : "\nNada: sólo el reposo");
}

function pintarPanel(p) {
  const fuentes = p.fuentes || [];
  $("prendido-resumen").textContent = p.canales_encendidos
    ? (p.canales_encendidos === 1 ? "1 canal encendido en la salida." : `${p.canales_encendidos} canales encendidos en la salida.`) +(p.fuera_de_escena
      ? ` ${p.fuera_de_escena === 1 ? "Hay 1 capa" : `Hay ${p.fuera_de_escena} capas`} encima de la escena.` : "")
    : "Todo en reposo: no sale nada encendido.";
  $("prendido-lista").innerHTML = fuentes.length ? fuentes.map((f) => `
    <div class="prendido-fila ${f.aviso ? "alerta" : ""}" data-clave="${esc(f.clave)}">
      <div class="prendido-texto"><b>${esc(f.nombre)}</b>${f.detalle ? `<span>${esc(f.detalle)}</span>` : ""}</div>
      <div class="prendido-cifras">${f.canales ? `<b>${f.canales}</b> ${f.canales === 1 ? "canal" : "canales"}` : ""}${f.luces ? ` · <b>${f.luces}</b> ${f.luces === 1 ? "luz" : "luces"}` : ""}</div>
      ${f.liberar ? `<button class="tecla chica" data-liberar="${esc(f.clave)}">${esc(f.liberar)}</button>` : "<span></span>"}
    </div>`).join("")
    : `<p class="ayuda">Nada está dando luz.</p>`;
  $("prendido-lista").querySelectorAll("[data-liberar]").forEach((b) =>
    b.onclick = () => C.enviar({ tipo: "prendido_liberar", fuente: b.dataset.liberar }));
  const cambios = p.cambios || [];
  $("prendido-cambios").innerHTML = cambios.length
    ? cambios.map((c) => `<li><time>${esc(c.hora)}</time> ${esc(c.texto)}</li>`).join("")
    : `<li class="ayuda">Todavía no cambió ninguna escena desde que se abrió la consola.</li>`;
  $("prendido-todo").disabled = !p.fuera_de_escena;
}

function recibir(p) {
  ultimo = p;
  pintarIndicador(p);
  if ($("prendido-dialogo").open) pintarPanel(p);
}

window.addEventListener("dmx-prendido", (ev) => recibir(ev.detail));
$("prendido-abrir").onclick = () => {
  if (ultimo) pintarPanel(ultimo);
  $("prendido-dialogo").showModal();
  C.enviar({ tipo: "prendido_pedir" });            // al día, sin esperar el próximo refresco
};
$("prendido-cerrar").onclick = () => $("prendido-dialogo").close();
$("prendido-todo").onclick = () => C.enviar({ tipo: "prendido_liberar", fuente: "todo" });
}
