"use strict";
// Ventana Remoto: celular / tablet (con QR), VirtualDJ (OS2L) y OSC.
// La configuración vive en el servidor (controldmx/remoto.py) y se guarda en config.json.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let info = null;
let vigia = 0;

function abrir() {
  $("remoto-dialogo").showModal();
  pedir();
  clearInterval(vigia);
  vigia = setInterval(pedir, 2000);           // estado de VirtualDJ / OSC al día
}
function cerrar() { clearInterval(vigia); vigia = 0; $("remoto-dialogo").close(); }
function pedir() { C.enviar({ tipo: "remoto_info" }); }
const cambiar = (cambio) => C.enviar({ tipo: "remoto_config", ...cambio });

function interruptor(id, prendido, texto) {
  return `<label class="rm-interruptor"><input type="checkbox" id="${id}" ${prendido ? "checked" : ""}><span></span>${texto}</label>`;
}

function seccionCelular(i) {
  if (!i.red) {
    return `<div class="rm-qr-apagado">
      <p>El celular y la tablet se conectan por el Wi-Fi a esta PC. Para eso la consola tiene que
         aceptar otros equipos de la red (también sirve para VirtualDJ u OSC desde otra PC).</p>
      <button class="tecla" id="rm-red-si">Permitir el celular</button>
      <p class="ayuda">Mientras tanto, desde esta PC: <b>${esc(i.url_local)}</b></p></div>`;
  }
  if (!i.url_movil) {
    return `<div class="cx-aviso mal"><b>La PC no está conectada a ninguna red.</b> Conectala al mismo Wi-Fi
      que el celular (o prendé el punto de acceso del celular y conectá la PC a él).</div>`;
  }
  let qr = "";
  try { qr = window.QRMinimo.svg(i.url_movil, 220); } catch (e) { qr = ""; }
  const otras = i.ips.slice(1).map((ip) => `<code>http://${esc(ip)}:${i.puerto_http}/movil</code>`).join(" ");
  return `<div class="rm-qr">
      <div class="rm-qr-img">${qr}</div>
      <div class="rm-qr-texto">
        <p>Con el celular en el <b>mismo Wi-Fi</b> que esta PC, apuntá la cámara al código o escribí:</p>
        <div class="rm-url">${esc(i.url_movil)}</div>
        ${otras ? `<p class="ayuda">Si no abre, probá con otra placa de red de la PC: ${otras}</p>` : ""}
        ${i.error_red ? `<div class="cx-aviso mal">No se pudo escuchar en ${esc(i.error_red)}</div>` : ""}
        <p class="ayuda">La primera vez Windows puede preguntar si deja pasar a Python por el firewall:
          marcá <b>Redes privadas</b> y aceptá.</p>
        ${i.red_forzada ? `<p class="ayuda">La consola se abrió con <code>--red</code>: ya acepta otros equipos.</p>`
          : `<button class="tecla chica" id="rm-red-no">Dejar de aceptar otros equipos</button>`}
      </div></div>`;
}

function estadoOs2l(o) {
  if (!o.prendido) return `<span class="rm-estado">Apagado</span>`;
  if (o.error) return `<span class="rm-estado mal">${esc(o.error)}</span>`;
  if (!o.escuchando) return `<span class="rm-estado">Arrancando…</span>`;
  const golpe = o.golpe_hace !== null && o.golpe_hace < 3;
  if (o.conexiones) {
    return `<span class="rm-estado bien"><span class="led ok"></span>VirtualDJ conectado${golpe ? ` · <b>${Number(o.bpm).toFixed(1)} BPM</b> (manda el tempo)` : " · sin música sonando"}</span>`;
  }
  return `<span class="rm-estado"><span class="led"></span>Esperando a VirtualDJ en el puerto ${o.puerto}${o.anunciado ? " (anunciada en la red)" : ""}</span>`;
}

function estadoOsc(o) {
  if (!o.prendido) return `<span class="rm-estado">Apagado</span>`;
  if (o.error && !o.escuchando) return `<span class="rm-estado mal">${esc(o.error)}</span>`;
  return `<span class="rm-estado ${o.paquetes ? "bien" : ""}"><span class="led ${o.paquetes ? "ok" : ""}"></span>Escuchando en UDP ${o.puerto}${
    o.paquetes ? ` · ${o.paquetes} mensajes · último: <code>${esc(o.ultimo)}</code> desde ${esc(o.desde)}` : " · todavía no llegó nada"}</span>`;
}

function pintar() {
  const i = info;
  if (!i) return;
  const s = i.sesion;
  const enfocado = document.activeElement && $("remoto-cuerpo").contains(document.activeElement) ? document.activeElement.id : "";
  const host = i.red ? (i.ips[0] || "IP_DE_LA_PC") : "127.0.0.1";
  $("remoto-cuerpo").innerHTML = `
    <section>
      <div class="rotulo">Celular o tablet</div>
      ${seccionCelular(i)}
    </section>

    <section class="rm-bloque">
      <div class="rm-titulo">${interruptor("rm-os2l", s.os2l, "<b>VirtualDJ</b> (OS2L)")}
        <label class="campo corto">Puerto TCP<input id="rm-puerto-os2l" type="number" min="1024" max="65535" value="${s.puerto_os2l}"></label>
        ${interruptor("rm-tempo", s.os2l_tempo, "Seguir su tempo")}</div>
      ${estadoOs2l(i.os2l)}
      <p class="ayuda">VirtualDJ encuentra la consola solo (Config › Options › buscar <b>os2l</b>: tiene que estar activado).
        Si no la encuentra, poné en <b>os2lDirectIp</b>: <code>${esc(host)}:${s.puerto_os2l}</code>.
        Con cada golpe, el BPM y la fase de las escenas quedan exactos (sin micrófono).
        Botones de VirtualDJ (<code>os2l_button "nombre"</code>): <code>blackout</code>, <code>tap</code>, <code>go</code>,
        <code>atras</code>, <code>siguiente</code>, <code>parar</code>, <code>ejecutor 1</code>…<code>ejecutor 8</code>,
        <code>escena Nombre</code> o <code>escena 3</code>. Comandos (<code>os2l_cmd</code>): id 0 = gran master, 1 a 8 = fader del ejecutor.</p>
    </section>

    <section class="rm-bloque">
      <div class="rm-titulo">${interruptor("rm-osc", s.osc, "<b>OSC</b> (Companion, Stream Deck, TouchOSC, QLab)")}
        <label class="campo corto">Puerto UDP<input id="rm-puerto-osc" type="number" min="1024" max="65535" value="${s.puerto_osc}"></label></div>
      ${estadoOsc(i.osc)}
      <p class="ayuda">Mandá a <code>${esc(host)}</code>, puerto <b>${s.puerto_osc}</b>. Los botones que mandan 1 al apretar y 0 al soltar funcionan tal cual.</p>
      <div class="rm-direcciones">${i.direcciones_osc.map(([d, t]) => `<code>${esc(d)}</code><span>${esc(t)}</span>`).join("")}</div>
      <details class="rm-escenas"><summary>Números de escena para <code>/dmx/escena/N</code></summary>
        <ol>${i.escenas.map((n) => `<li>${esc(n)}</li>`).join("")}</ol></details>
    </section>

    ${i.error ? `<p class="ayuda">Último aviso: ${esc(i.error)}</p>` : ""}
    ${i.guardable ? "" : `<p class="ayuda">Consola de prueba (<code>--sin-salida</code> u otro show): los cambios valen hasta cerrarla, no se guardan.</p>`}`;

  const red = (v) => () => cambiar({ red: v });
  if ($("rm-red-si")) $("rm-red-si").onclick = red(true);
  if ($("rm-red-no")) $("rm-red-no").onclick = red(false);
  $("rm-os2l").onchange = () => cambiar({ os2l: $("rm-os2l").checked });
  $("rm-tempo").onchange = () => cambiar({ os2l_tempo: $("rm-tempo").checked });
  $("rm-osc").onchange = () => cambiar({ osc: $("rm-osc").checked });
  $("rm-puerto-os2l").onchange = () => cambiar({ puerto_os2l: Number($("rm-puerto-os2l").value) });
  $("rm-puerto-osc").onchange = () => cambiar({ puerto_osc: Number($("rm-puerto-osc").value) });
  if (enfocado && $(enfocado)) $(enfocado).focus();
}

function pintarBoton(i) {
  const vdj = i.os2l && i.os2l.conexiones > 0;
  $("remoto-led").className = "led" + (vdj ? " ok" : "");
  $("remoto-abrir").title = `Celular, VirtualDJ y OSC${vdj ? " — VirtualDJ conectado" : ""}`;
}

window.addEventListener("dmx-remoto", (ev) => {
  info = ev.detail;
  pintarBoton(info);
  // no repintar mientras se escribe un puerto
  const escribiendo = document.activeElement && document.activeElement.tagName === "INPUT"
    && document.activeElement.type === "number" && $("remoto-cuerpo").contains(document.activeElement);
  if ($("remoto-dialogo").open && !escribiendo) pintar();
});

$("remoto-abrir").onclick = abrir;
$("remoto-cerrar").onclick = cerrar;
$("remoto-dialogo").addEventListener("close", () => { clearInterval(vigia); vigia = 0; });
// el LED del botón: pedir el estado de vez en cuando aunque la ventana esté cerrada
setInterval(() => { if (!$("remoto-dialogo").open) pedir(); }, 5000);
setTimeout(pedir, 800);
}
