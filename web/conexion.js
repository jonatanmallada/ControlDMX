"use strict";
// Ventana Conexión (pedido 2026-12-18: «esto se tiene que poder configurar por el programa»):
// qué salida usar, en qué puerto, a qué equipo pertenece cada COM y cómo arreglar
// la interfaz cuando Windows no le dio puerto. Se abre tocando el estado de la barra.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const SALIDAS = [
  ["auto", "Automática", "USB-DMX si está enchufada; si no, Bluetooth"],
  ["bluetooth", "Bluetooth", "Interfaz RY por Bluetooth"],
  ["usb", "USB-DMX", "Interfaz por cable (Enttec Pro y compatibles)"],
  ["ninguna", "Sin salida", "Sólo la pantalla y el 3D"],
];

let info = null;          // última respuesta del servidor
let eleccion = null;      // lo elegido en la ventana, todavía sin aplicar
let vigia = 0;
let aplicando = false;

function abrir() {
  $("conexion-dialogo").showModal();
  eleccion = null;
  pedir();
  clearInterval(vigia);
  vigia = setInterval(pedir, 3000);      // al vincular en Windows el puerto aparece solo
}
function cerrar() {
  clearInterval(vigia); vigia = 0;
  $("conexion-dialogo").close();
}
function pedir() { C.enviar({ tipo: "conexion_listar" }); }

function diagnostico(i) {
  const usaBt = ["auto", "bluetooth"].includes((eleccion || i.config).salida);
  if (!usaBt) return "";
  if (i.puerto_interfaz) {
    return `<div class="cx-aviso bien"><b>Interfaz encontrada:</b> ${esc(i.interfaz_vinculada || "RY")} está en
      <b>${esc(i.puerto_interfaz)}</b>. Con el puerto en «Automático» la consola la usa sola, aunque cambie de número.</div>`;
  }
  if (i.interfaz_vinculada) {
    return `<div class="cx-aviso mal"><b>${esc(i.interfaz_vinculada)} está vinculada, pero no tiene puerto COM.</b>
      Pasa al cambiar de adaptador Bluetooth o cuando Windows no termina de vincularla. Con la interfaz prendida:
      <ol><li>Tocá <b>Puertos COM de Windows</b> › <b>Agregar…</b> › <b>Saliente</b> y elegí <b>${esc(i.interfaz_vinculada)}</b>.</li>
      <li>Si no aparece en la lista, tocá <b>Vincular en Windows</b>, quitala y volvé a agregarla.</li></ol>
      Esta ventana se actualiza sola: cuando el puerto aparezca lo vas a ver acá.</div>`;
  }
  return `<div class="cx-aviso mal"><b>La interfaz no está vinculada con esta PC.</b> Prendela y tocá
    <b>Vincular en Windows</b> › Agregar dispositivo › Bluetooth › <b>RY-…</b> (PIN 0000 o 1234 si lo pide).</div>`;
}

function pintar() {
  const i = info;
  if (!i) return;
  const cfg = eleccion || i.config;
  const bt = i.puertos.filter((p) => p.tipo === "bluetooth");
  const usb = i.puertos.filter((p) => p.tipo === "usb");
  const s = i.salida || {};
  const cambiado = eleccion && JSON.stringify(eleccion) !== JSON.stringify(i.config);
  const opcion = (valor, texto, sel, deshabilitada = false) =>
    `<option value="${esc(valor)}" ${valor === sel ? "selected" : ""} ${deshabilitada ? "disabled" : ""}>${esc(texto)}</option>`;
  // un COM fijo que ya no existe sigue apareciendo, marcado, para que se entienda qué pasó
  const fijoBt = cfg.puerto_bt !== "auto" && !bt.some((p) => p.puerto === cfg.puerto_bt) ? [cfg.puerto_bt] : [];

  $("conexion-cuerpo").innerHTML = `
    <section class="cx-actual">
      <span class="led ${s.conectada ? "ok" : (s.tasa ? "mal" : "")}"></span>
      <div><b>${esc(s.nombre || "—")}</b>
        <span>${s.conectada ? `conectada · ${Number(s.tramas_s || 0).toFixed(0)} por s` : esc(s.error || (s.tasa ? "sin conectar" : "no manda a las luces"))}</span></div>
      <div class="cx-radio">${(i.radios || []).length ? i.radios.map((r) => `
        <span>Bluetooth de la PC: <b>${esc(r.nombre)}</b> · ${r.interna
          ? "interno (comparte la radio con el Wi-Fi: con Wi-Fi en 2,4 GHz se puede cortar)"
          : "externo (radio propia, el Wi-Fi no lo afecta)"}</span>`).join("")
        : "<span>No hay ningún Bluetooth funcionando en la PC</span>"}</div>
    </section>

    <section>
      <div class="rotulo">Salida</div>
      <div class="cx-salidas">${SALIDAS.map(([v, t, d]) => `
        <button class="cx-salida ${cfg.salida === v ? "activo" : ""}" data-salida="${v}"><b>${t}</b><span>${d}</span></button>`).join("")}
      </div>
    </section>

    <section class="cx-puertos-elegir">
      <label class="campo ${["auto", "bluetooth"].includes(cfg.salida) ? "" : "apagado"}">Puerto Bluetooth
        <select id="cx-bt">
          ${opcion("auto", `Automático: el de la interfaz${i.puerto_interfaz ? ` (ahora ${i.puerto_interfaz})` : " (no encontrada)"}`, cfg.puerto_bt)}
          ${bt.map((p) => opcion(p.puerto, `${p.puerto} · ${p.equipo}`, cfg.puerto_bt, !p.usable)).join("")}
          ${fijoBt.map((p) => opcion(p, `${p} · ya no existe`, cfg.puerto_bt)).join("")}
        </select></label>
      <label class="campo ${["auto", "usb"].includes(cfg.salida) ? "" : "apagado"}">Puerto USB-DMX
        <select id="cx-usb">
          ${opcion("auto", usb.length ? `Automático (ahora ${usb[0].puerto})` : "Automático (no hay ninguna enchufada)", cfg.puerto_usb)}
          ${usb.map((p) => opcion(p.puerto, `${p.puerto} · ${p.equipo}`, cfg.puerto_usb)).join("")}
        </select></label>
      <button class="tecla guardar" id="cx-aplicar" ${cambiado && !aplicando ? "" : "disabled"}>${aplicando ? "Conectando…" : "Conectar"}</button>
    </section>

    ${diagnostico(i)}

    <section>
      <div class="cx-titulo-lista"><span class="rotulo">Puertos de esta PC</span>
        <span class="cx-botones">
          <button class="tecla chica" data-windows="bluetooth">Vincular en Windows</button>
          <button class="tecla chica" data-windows="puertos">Puertos COM de Windows</button>
          <button class="tecla chica" id="cx-actualizar">Actualizar</button>
        </span></div>
      <div class="cx-lista">
        ${i.puertos.length ? i.puertos.map((p) => `
          <div class="cx-puerto ${p.interfaz ? "interfaz" : ""} ${p.usable ? "" : "inutil"}">
            <b>${esc(p.puerto)}</b>
            <span class="cx-tipo">${p.tipo === "bluetooth" ? "Bluetooth" : p.tipo === "usb" ? "USB" : "Otro"}</span>
            <span>${esc(p.equipo || p.descripcion)}</span>
            <span class="cx-marca">${p.interfaz ? "Interfaz de luces" : p.usable ? "" : "no sirve"}</span>
          </div>`).join("") : `<div class="ayuda">No hay ningún puerto COM.</div>`}
      </div>
    </section>
    ${i.se_puede_cambiar ? "" : `<p class="ayuda">Esta consola se abrió en modo de prueba: no cambia la salida.</p>`}`;

  const cuerpo = $("conexion-cuerpo");
  const tocar = (cambio) => { eleccion = { ...(eleccion || i.config), ...cambio }; pintar(); };
  cuerpo.querySelectorAll("[data-salida]").forEach((b) => b.onclick = () => tocar({ salida: b.dataset.salida }));
  $("cx-bt").onchange = () => tocar({ puerto_bt: $("cx-bt").value });
  $("cx-usb").onchange = () => tocar({ puerto_usb: $("cx-usb").value });
  $("cx-aplicar").onclick = () => {
    aplicando = true; pintar();
    C.enviar({ tipo: "conexion_cambiar", ...eleccion });
  };
  $("cx-actualizar").onclick = pedir;
  cuerpo.querySelectorAll("[data-windows]").forEach((b) => b.onclick = () => C.enviar({ tipo: "conexion_windows", que: b.dataset.windows }));
}

window.addEventListener("dmx-conexion", (ev) => {
  info = ev.detail;
  if (aplicando) { aplicando = false; eleccion = null; }
  if (eleccion && JSON.stringify(eleccion) === JSON.stringify(info.config)) eleccion = null;
  // no repintar mientras se está eligiendo en una lista (se cerraría sola)
  const enLista = document.activeElement && document.activeElement.tagName === "SELECT"
    && $("conexion-cuerpo").contains(document.activeElement);
  if ($("conexion-dialogo").open && !enLista) pintar();
});
window.addEventListener("dmx-error", () => { if (aplicando) { aplicando = false; pintar(); } });

$("estado").addEventListener("click", abrir);
$("estado").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(); } });
$("conexion-cerrar").onclick = cerrar;
$("conexion-dialogo").addEventListener("close", () => { clearInterval(vigia); vigia = 0; });
}
