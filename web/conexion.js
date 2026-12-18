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
  ["opendmx", "Open DMX USB", "Cable FTDI sin microcontrolador (Enttec Open DMX y clones): la PC arma la señal"],
  ["udmx", "uDMX", "Interfaz uDMX (Anyma y clones): necesita pyusb y el driver de Zadig"],
  ["ninguna", "Sin salida", "Sólo la pantalla y el 3D"],
];
// las salidas que usan un puerto COM FTDI (la lista «Puerto USB-DMX»)
const CON_PUERTO_USB = ["auto", "usb", "opendmx"];

// nota corta de la salida elegida (sólo las que tienen algo que saber)
function notaSalida(salida) {
  if (salida === "opendmx") {
    return `<div class="cx-aviso"><b>Open DMX USB:</b> la interfaz no tiene microcontrolador y la señal DMX la arma
      la PC todo el tiempo. Si la PC se traba, las luces pueden parpadear: para eventos conviene una interfaz Pro.
      Por el USB no se distingue de una Enttec Pro (las dos son chip FTDI), por eso hay que elegirla acá:
      «Automática» la trataría como Pro.</div>`;
  }
  if (salida === "udmx") {
    return `<div class="cx-aviso"><b>uDMX:</b> no usa puerto COM, se busca solo por USB. Hace falta, una sola vez:
      <ol><li>En el .venv de la consola: <code>pip install pyusb libusb-package</code>.</li>
      <li>En Windows, ponerle el driver <b>WinUSB</b> (o libusb-win32) con <b>Zadig</b> (zadig.akeo.ie).</li></ol>
      Si falta algo, la consola sigue andando y arriba dice qué instalar.</div>`;
  }
  return "";
}

// Salidas de red por universo de la consola (Art-Net y/o sACN). La interfaz principal
// (Bluetooth/USB) maneja un solo universo: siempre el 1.
const RED_POR_DEFECTO = (u) => ({ artnet: false, artnet_ip: "255.255.255.255", artnet_universo: u - 1,
  sacn: false, sacn_ip: "", sacn_universo: u, sacn_prioridad: 100 });
const redDe = (cfg, u) => ({ ...RED_POR_DEFECTO(u), ...((cfg.universos || {})[u] || {}) });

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
      <label class="campo ${CON_PUERTO_USB.includes(cfg.salida) ? "" : "apagado"}">Puerto USB-DMX
        <select id="cx-usb">
          ${opcion("auto", usb.length ? `Automático (ahora ${usb[0].puerto})` : "Automático (no hay ninguna enchufada)", cfg.puerto_usb)}
          ${usb.map((p) => opcion(p.puerto, `${p.puerto} · ${p.equipo}`, cfg.puerto_usb)).join("")}
        </select></label>
      <button class="tecla guardar" id="cx-aplicar" ${cambiado && !aplicando ? "" : "disabled"}>${aplicando ? "Conectando…" : "Conectar"}</button>
    </section>

    ${notaSalida(cfg.salida)}

    ${pintarUniversosRed(i, cfg, cambiado)}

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
  const aplicar = () => {
    aplicando = true; pintar();
    // sólo se guardan los universos que mandan algo por la red
    const universos = Object.fromEntries(Object.entries(eleccion.universos || i.config.universos || {})
      .filter(([, d]) => d.artnet || d.sacn));
    C.enviar({ tipo: "conexion_cambiar", ...eleccion, universos });
  };
  $("cx-aplicar").onclick = aplicar;
  $("cx-aplicar-red").onclick = aplicar;
  // universos: cada cambio queda en «eleccion» hasta tocar Conectar / Aplicar
  cuerpo.querySelectorAll("[data-red]").forEach((el) => el.onchange = () => {
    const u = Number(el.closest("[data-universo]").dataset.universo);
    const k = el.dataset.red;
    const valor = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value) : el.value.trim();
    const base = eleccion || i.config;
    const universos = {};
    for (let x = 1; x <= (i.universos || 8); x++) universos[x] = redDe(base, x);
    universos[u] = { ...universos[u], [k]: valor };
    tocar({ universos });
  });
  $("cx-actualizar").onclick = pedir;
  cuerpo.querySelectorAll("[data-windows]").forEach((b) => b.onclick = () => C.enviar({ tipo: "conexion_windows", que: b.dataset.windows }));
}

/** Tabla de universos: qué sale por cada uno (interfaz principal, Art-Net, sACN). */
function pintarUniversosRed(i, cfg, cambiado) {
  const extra = (i.salida && i.salida.extra) || [];
  const envio = (u, prefijo) => {
    const x = extra.find((e) => (e.universo_consola ?? 1) === u && e.nombre.startsWith(prefijo));
    if (!x) return "";
    return x.error ? `<span class="cx-envio mal">${esc(x.error)}</span>`
      : `<span class="cx-envio">${esc(x.tramas_enviadas ?? 0)} enviados</span>`;
  };
  const filas = Array.from({ length: i.universos || 8 }, (_, k) => {
    const u = k + 1, d = redDe(cfg, u);
    return `
      <div class="cx-universo" data-universo="${u}">
        <b>${u}</b>
        <span class="cx-principal">${u === 1 ? `<b>${esc((SALIDAS.find(([v]) => v === cfg.salida) || [, "—"])[1])}</b><br>interfaz principal` : "—"}</span>
        <span class="cx-red">
          <label><input type="checkbox" data-red="artnet" ${d.artnet ? "checked" : ""}> Art-Net</label>
          <span class="${d.artnet ? "" : "apagado"}">
            <input type="text" data-red="artnet_ip" value="${esc(d.artnet_ip)}" title="IP del nodo o de difusión (255.255.255.255, 2.255.255.255)" aria-label="IP Art-Net del universo ${u}">
            <input type="number" data-red="artnet_universo" min="0" max="32767" value="${d.artnet_universo}" title="Universo Art-Net (empieza en 0)" aria-label="Universo Art-Net del universo ${u}">
          </span>
        </span>
        <span class="cx-red">
          <label><input type="checkbox" data-red="sacn" ${d.sacn ? "checked" : ""}> sACN</label>
          <span class="${d.sacn ? "" : "apagado"}">
            <input type="text" data-red="sacn_ip" value="${esc(d.sacn_ip)}" placeholder="multicast" title="Vacío = multicast (239.255.x.x, lo escuchan todos los nodos de ese universo); o la IP de un nodo" aria-label="IP sACN del universo ${u}">
            <input type="number" data-red="sacn_universo" min="1" max="63999" value="${d.sacn_universo}" title="Universo sACN (1–63999)" aria-label="Universo sACN del universo ${u}">
            <input type="number" data-red="sacn_prioridad" min="0" max="200" value="${d.sacn_prioridad}" title="Prioridad sACN (0–200; 100 normal)" aria-label="Prioridad sACN del universo ${u}">
          </span>
        </span>
        <span>${envio(u, "Art-Net")}${envio(u, "sACN")}</span>
      </div>`;
  }).join("");
  return `
    <section>
      <div class="cx-titulo-lista"><span class="rotulo">Universos: qué sale por cada uno</span>
        <span class="cx-botones"><button class="tecla chica guardar" id="cx-aplicar-red" ${cambiado && !aplicando ? "" : "disabled"}>Aplicar</button></span></div>
      <div class="cx-universos">
        <div class="cx-universo cabeza"><span>U</span><span>Interfaz</span><span>Art-Net · IP · universo</span><span>sACN · IP (vacío = multicast) · universo · prioridad</span><span>Envío</span></div>
        ${filas}
      </div>
      <p class="ayuda">La interfaz Bluetooth/USB (Pro, Open DMX o uDMX) lleva sólo el universo 1. Art-Net y sACN pueden ir en cualquier universo (también junto con la interfaz en el 1).</p>
    </section>`;
}

window.addEventListener("dmx-conexion", (ev) => {
  info = ev.detail;
  if (aplicando) { aplicando = false; eleccion = null; }
  if (eleccion && JSON.stringify(eleccion) === JSON.stringify(info.config)) eleccion = null;
  // no repintar mientras se está eligiendo en una lista (se cerraría sola)
  const enLista = document.activeElement && ["SELECT", "INPUT"].includes(document.activeElement.tagName)
    && $("conexion-cuerpo").contains(document.activeElement);
  if ($("conexion-dialogo").open && !enLista) pintar();
});
window.addEventListener("dmx-error", () => { if (aplicando) { aplicando = false; pintar(); } });

$("estado").addEventListener("click", abrir);
$("estado").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(); } });
$("conexion-cerrar").onclick = cerrar;
$("conexion-dialogo").addEventListener("close", () => { clearInterval(vigia); vigia = 0; });
}
