"use strict";
{
const TASAS = [5, 8, 10, 15];

// Varios universos: «faders» y «salida» van en orden de canal global (los primeros 512 son
// el universo 1; el canal d del universo u está en (u-1)*512 + d). «universo» es el que se
// mira en Canales; «universoPatch», el del mapa del Patch.
const estado = {
  canales: 512, universos: 8, faders: new Array(512 * 8).fill(0), salida: new Array(512).fill(0),
  universo: Number(localStorage.getItem("universo")) || 1, universoPatch: 1,
  pagina: 0, porPagina: 24, granMaster: 255, blackout: false, prueba: false,
  unidad: localStorage.getItem("unidad") || "pct",
  vista: location.hash === "#solo-3d" ? "escenario"
         : ["canales", "patch", "escenario", "escenas", "biblioteca", "programador", "monitor", "cues", "linea"].includes(location.hash.slice(1)) ? location.hash.slice(1)
         : (localStorage.getItem("vista") || "escenas"),
  patch: [], show: "",
};
const COLORES = ["#4cc3ff", "#ff3d7f", "#8be06a", "#b48cff", "#ffb04a", "#36d6c3", "#ff6b4a", "#e3e36a"];
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const colorDe = (e) => COLORES[estado.patch.indexOf(e) % COLORES.length];
/** Canal global (1..4096) del canal «n» (1..512) del universo «u». */
const canalGlobal = (n, u = estado.universo) => (u - 1) * 512 + n;
const inicioDe = (e) => e.inicio ?? e.direccion;
const finDe = (e) => e.fin ?? e.ultimo;
/** Equipo que ocupa el canal global. */
const dueñoDe = (g) => estado.patch.find((e) => inicioDe(e) <= g && g <= finDe(e));
/** «17» en el universo 1, «2.17» en los otros (como se escribe en el Patch). */
const rotulo = (n, u) => (u > 1 ? `${u}.${n}` : String(n));
/** Lee «2.17» (universo 2, dirección 17) o «17» (universo «u»). null si no se entiende. */
function leerDireccion(texto, u = 1) {
  const t = String(texto).trim().replace(",", ".");
  const m = /^(?:(\d+)\.)?(\d+)$/.exec(t);
  if (!m) return null;
  const universo = m[1] ? Number(m[1]) : u, direccion = Number(m[2]);
  if (universo < 1 || universo > estado.universos || direccion < 1 || direccion > 512) return null;
  return { universo, direccion };
}
/** Salida en vivo: el universo 1 en «valores» y los otros (los que tienen algo) en «universos». */
function unirSalida(m) {
  const otros = m.universos || {};
  const hasta = Math.max(1, ...Object.keys(otros).map(Number));
  if (hasta === 1) return m.valores;
  const s = new Array(hasta * 512).fill(0);
  m.valores.forEach((v, i) => { s[i] = v; });
  for (const [u, vals] of Object.entries(otros)) {
    const base = (Number(u) - 1) * 512;
    vals.forEach((v, i) => { s[base + i] = v; });
  }
  return s;
}
/** Selector de universo (botones 1…8) reutilizado en Canales, Patch y Monitor. Los
 *  universos con luces se marcan; se muestran hasta uno más que el último usado. */
function pintarUniversos(el, actual, elegir) {
  if (!el) return;
  const usados = new Set(estado.patch.map((e) => e.universo || 1));
  const hasta = Math.min(estado.universos, Math.max(actual, ...usados) + 1);
  const html = `<span class="rotulo">Universo</span>` + Array.from({ length: hasta }, (_, k) =>
    `<button data-u="${k + 1}" class="${k + 1 === actual ? "activo" : ""} ${usados.has(k + 1) ? "con-valor" : ""}"
      title="Universo ${k + 1}${usados.has(k + 1) ? " (con luces)" : ""}">${k + 1}</button>`).join("");
  if (el.dataset.html === html) return;
  el.dataset.html = html;
  el.innerHTML = html;
  el.querySelectorAll("[data-u]").forEach((b) => b.onclick = () => elegir(Number(b.dataset.u)));
}
const $ = (id) => document.getElementById(id);
let ws = null;

// ------------------------------------------------------------------ conexión

function conectar() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onmessage = (e) => recibir(JSON.parse(e.data));
  ws.onopen = () => avisar("");
  ws.onclose = () => {
    avisar("Sin conexión con la consola — reintentando");
    pintarInterfaz(null);
    setTimeout(conectar, 1500);
  };
}

function enviar(m) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(m));
}

function recibir(m) {
  if (m.tipo === "estado") {
    Object.assign(estado, { canales: m.canales, universos: m.universos || 1, granMaster: m.gran_master,
                            faders: m.faders.concat(new Array(Math.max(0, 512 * (m.universos || 1) - m.faders.length)).fill(0)),
                            blackout: m.blackout, prueba: m.prueba, patch: m.patch, show: m.show,
                            biblioteca: m.biblioteca || [], atributos: m.atributos || [], tipos: m.tipos || [],
                            programador: m.programador || {}, paletas: m.paletas || [],
                            grupos: m.grupos || [], orden_escenario: m.orden_escenario || [] });
    pintarInterfaz(m.salida);
    pintarTodo();
    pintarPatch();
    $("alerta-wifi").hidden = !m.wifi_24;
    estado.blackout = m.blackout;
    if (m.ejecutores) ejecutoresActuales = m.ejecutores;
    avisoLaser();
    window.ControlDMX.ultimoEstado = m;          // el 3D puede cargar después de este mensaje
    window.dispatchEvent(new CustomEvent("dmx-estado", { detail: m }));
    if (m.escenas) window.dispatchEvent(new CustomEvent("dmx-escenas", { detail: m.escenas }));
  } else if (m.tipo === "canal") {
    const u = m.universo || 1;
    estado.faders[canalGlobal(m.canal, u) - 1] = m.valor;
    if (u === estado.universo) { pintarCanal(m.canal); pintarPaginas(); }
  } else if (m.tipo === "salida") {
    estado.salida = unirSalida(m);
    if (estado.vista === "canales") pintarSalidas();
    if (estado.vista === "monitor") window.dispatchEvent(new CustomEvent("dmx-salida", { detail: m }));
    // el estado del enlace se junta siempre (el gráfico del Monitor guarda 2 minutos)
    if (m.interfaz) window.dispatchEvent(new CustomEvent("dmx-interfaz", { detail: m.interfaz }));
    if (m.interfaz) pintarInterfaz(m.interfaz);
    if (m.prendido) window.dispatchEvent(new CustomEvent("dmx-prendido", { detail: m.prendido }));
    if (m.escenas) {
      // el refresco periódico no repite la lista de 200 escenas (no cambia): se conserva
      const previo = window.ControlDMX.ultimoEstado && window.ControlDMX.ultimoEstado.escenas;
      if (!m.escenas.lista && previo) { m.escenas.lista = previo.lista; m.escenas.catalogo = previo.catalogo; }
      if (window.ControlDMX.ultimoEstado) window.ControlDMX.ultimoEstado.escenas = m.escenas;
      window.dispatchEvent(new CustomEvent("dmx-escenas", { detail: m.escenas }));
    }
  } else if (m.tipo === "escenas") {
    // mantener al día la copia del estado (la usan el editor de escenas, MIDI y ejecutores)
    if (window.ControlDMX.ultimoEstado) window.ControlDMX.ultimoEstado.escenas = m.escenas;
    window.dispatchEvent(new CustomEvent("dmx-escenas", { detail: m.escenas }));
  } else if (m.tipo === "error") {
    avisar(m.texto);
    window.dispatchEvent(new CustomEvent("dmx-error", { detail: m.texto }));
  } else if (["paletas", "versiones", "perfil_importado", "conexion", "catalogo", "ritmo", "cues", "remoto",
              "apuntado", "montaje_propuesta", "lineas", "linea_vivo", "prendido", "origen"].includes(m.tipo)) {
    window.dispatchEvent(new CustomEvent(`dmx-${m.tipo}`, { detail: m }));
  } else if (m.tipo === "midi") {
    window.dispatchEvent(new CustomEvent("dmx-midi", { detail: m.midi }));
  } else if (m.tipo === "ejecutores") {
    window.dispatchEvent(new CustomEvent("dmx-ejecutores", { detail: m.ejecutores }));
  } else if (m.tipo === "programador") {
    estado.programador = m.programador;
    window.dispatchEvent(new CustomEvent("dmx-programador"));
  } else if (m.tipo === "perfil") {
    window.dispatchEvent(new CustomEvent("dmx-perfil", { detail: m }));
  } else if (m.tipo === "wifi") {
    $("alerta-wifi").hidden = !m.wifi_24;
  } else if (m.tipo === "aviso") {
    avisar("");
    window.dispatchEvent(new CustomEvent("dmx-aviso", { detail: m.texto, clave: m.clave }));
    window.dispatchEvent(new CustomEvent("dmx-aviso-detalle", { detail: m }));
  }
}

function avisar(t) { $("aviso").textContent = t; $("aviso").title = t; }

// Láseres que no se apagan por DMX (K800, probado 2026-12-18): si se pide apagón o
// «láser apagado», avisar fuerte que siguen prendidos y hay que cortarles la corriente.
let ejecutoresActuales = [];
function avisoLaser() {
  const sinApagado = (estado.patch || []).filter((e) => e.tipo === "laser" && e.fisico && e.fisico.apaga_por_dmx === false);
  const pideApagar = estado.blackout || ejecutoresActuales.some((x) => x.activo && x.tipo === "accion"
    && ["laser_off", "apagon"].includes(x.datos && x.datos.accion));
  const caja = $("alerta-laser");
  caja.hidden = !(sinApagado.length && pideApagar);
  if (!caja.hidden) {
    caja.innerHTML = `<b>⚠ ${sinApagado.map((e) => e.nombre).join(", ")} sigue prendido:</b> este láser no se apaga
      desde la consola. Si tiene que quedar apagado, cortale la corriente.`;
  }
}
window.addEventListener("dmx-ejecutores", (ev) => { ejecutoresActuales = ev.detail || []; avisoLaser(); });

// Un mensaje por cuadro de pantalla al arrastrar, para no saturar.
const pendientes = new Map();
let programado = false;
function enviarPronto(clave, m) {
  pendientes.set(clave, m);
  if (programado) return;
  programado = true;
  requestAnimationFrame(() => { pendientes.forEach(enviar); pendientes.clear(); programado = false; });
}

// -------------------------------------------------------------------- texto

function texto(v) {
  if (estado.unidad === "dmx") return String(v);
  if (v === 255) return "FL";
  return String(Math.round((v / 255) * 100));
}

// ------------------------------------------------------------------- faders

/** Fader: arrastrar (relativo, sin saltos), rueda, flechas y doble toque (0 ↔ FL). */
function crearFader(el, leer, cambiar) {
  el.tabIndex = 0;
  el.innerHTML = '<div class="ranura"><div class="luz"></div></div><div class="perilla"></div>';
  let inicioY = 0, inicioV = 0;
  const alto = () => el.getBoundingClientRect().height - 20;
  el.addEventListener("pointerdown", (e) => {
    el.setPointerCapture(e.pointerId);
    inicioY = e.clientY; inicioV = leer();
    const r = el.getBoundingClientRect();
    const posPerilla = r.bottom - 10 - (inicioV / 255) * alto();
    if (Math.abs(e.clientY - posPerilla) > 18) {      // toque fuera de la perilla: salta ahí
      inicioV = Math.round(255 * Math.min(1, Math.max(0, (r.bottom - 10 - e.clientY) / alto())));
      cambiar(inicioV);
    }
  });
  el.addEventListener("pointermove", (e) => {
    if (!el.hasPointerCapture(e.pointerId)) return;
    const fino = e.shiftKey ? 0.25 : 1;
    cambiar(Math.round(Math.min(255, Math.max(0, inicioV + ((inicioY - e.clientY) / alto()) * 255 * fino))));
  });
  el.addEventListener("wheel", (e) => {
    e.preventDefault();
    // ruedita de a 1 (pedido del usuario 2026-12-18); con Shift, de a 10 para ir rápido
    const paso = e.shiftKey ? 10 : 1;
    cambiar(Math.min(255, Math.max(0, leer() + (e.deltaY < 0 ? paso : -paso))));
  }, { passive: false });
  el.addEventListener("keydown", (e) => {
    const pasos = { ArrowUp: 5, ArrowDown: -5, PageUp: 26, PageDown: -26 };
    if (e.key in pasos) { e.preventDefault(); cambiar(Math.min(255, Math.max(0, leer() + pasos[e.key]))); }
    if (e.key === "Home") cambiar(255);
    if (e.key === "End") cambiar(0);
  });
  el.addEventListener("dblclick", () => cambiar(leer() > 0 ? 0 : 255));
}

function pintarFader(el, v) { el.style.setProperty("--v", v / 255); }

function canalDeTira(i) { return estado.pagina * estado.porPagina + i + 1; }

function armarBanco() {
  const cont = $("faders");
  cont.style.gridTemplateColumns = `repeat(${estado.porPagina}, minmax(0, 1fr))`;
  soltadores.forEach((s) => s());           // se rearma el banco: nada queda apretado
  soltadores.length = 0;
  cont.innerHTML = Array.from({ length: estado.porPagina }, () =>
    '<div class="tira"><div class="lectura"></div><div class="funcion"></div><div class="fader"></div>' +
    '<span class="salida"></span><div class="nombre"></div><div class="equipo-rotulo"></div>' +
    '<button class="flash">FLASH</button></div>'
  ).join("");
  [...cont.children].forEach((tira, i) => {
    crearFader(tira.querySelector(".fader"),
      () => estado.faders[canalGlobal(canalDeTira(i)) - 1] || 0,
      (v) => {
        const n = canalDeTira(i), u = estado.universo;
        if (n > estado.canales) return;
        estado.faders[canalGlobal(n, u) - 1] = v;
        pintarCanal(n);
        enviarPronto(`c${u}.${n}`, { tipo: "canal", canal: n, universo: u, valor: v });
      });
    const flash = tira.querySelector(".flash");
    const soltar = () => {
      if (!flash.classList.contains("activo")) return;
      flash.classList.remove("activo");
      enviar({ tipo: "flash", canal: Number(flash.dataset.canal), universo: Number(flash.dataset.universo), activo: false });
    };
    flash.addEventListener("pointerdown", (e) => {
      flash.setPointerCapture(e.pointerId);
      flash.dataset.canal = canalDeTira(i);
      flash.dataset.universo = estado.universo;
      flash.classList.add("activo");
      enviar({ tipo: "flash", canal: canalDeTira(i), universo: estado.universo, activo: true });
    });
    flash.addEventListener("pointerup", soltar);
    flash.addEventListener("pointercancel", soltar);
    flash.addEventListener("lostpointercapture", soltar);
    soltadores.push(soltar);
  });
}
// La ventana pierde el foco con un FLASH apretado (Alt+Tab, otra ventana encima): el
// «soltar» del mouse puede no llegar nunca y el canal quedaba a fondo. Se suelta ya.
const soltadores = [];
window.addEventListener("blur", () => soltadores.forEach((s) => s()));
document.addEventListener("visibilitychange", () => { if (document.hidden) soltadores.forEach((s) => s()); });

function totalPaginas() { return Math.ceil(estado.canales / estado.porPagina); }

function armarPaginas() {
  $("paginas").innerHTML = Array.from({ length: totalPaginas() }, (_, p) =>
    `<button data-p="${p}" title="Canales ${p * estado.porPagina + 1}–${Math.min(estado.canales, (p + 1) * estado.porPagina)}">${p + 1}</button>`
  ).join("");
  [...$("paginas").children].forEach((b) => b.onclick = () => irAPagina(Number(b.dataset.p)));
}

function irAPagina(p) {
  estado.pagina = Math.max(0, Math.min(totalPaginas() - 1, p));
  pintarTodo();
  $("paginas").children[estado.pagina]?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

function pintarPaginas() {
  const pp = estado.porPagina, base = canalGlobal(0);
  [...$("paginas").children].forEach((b, p) => {
    b.classList.toggle("activo", p === estado.pagina);
    b.classList.toggle("con-valor", estado.faders.slice(base + p * pp, base + Math.min(estado.canales, (p + 1) * pp)).some((v) => v > 0));
  });
  const desde = estado.pagina * pp + 1;
  $("rango").textContent = `${estado.universo > 1 ? `U${estado.universo} · ` : ""}${desde}–${Math.min(estado.canales, desde + pp - 1)}`;
  pintarUniversos($("universo-canales"), estado.universo, elegirUniverso);
}

/** Canales: pasar a otro universo (se queda en el mismo banco). */
function elegirUniverso(u) {
  estado.universo = u;
  localStorage.setItem("universo", u);
  pintarTodo();
}

function pintarCanal(n) {
  const i = n - 1 - estado.pagina * estado.porPagina;
  if (i < 0 || i >= estado.porPagina) return;
  const tira = $("faders").children[i];
  const g = canalGlobal(n);
  const v = estado.faders[g - 1] || 0;
  pintarFader(tira.querySelector(".fader"), v);
  const lectura = tira.querySelector(".lectura");
  lectura.textContent = texto(v);
  lectura.classList.toggle("encendida", v > 0);
  // canales por tramos (programa, estrobo, modo…): mostrar qué hace el tramo actual
  const e = dueñoDe(g);
  const rangos = e && e.rangos ? e.rangos[g - inicioDe(e)] : null;
  const funcion = tira.querySelector(".funcion");
  const r = rangos && rangos.length ? rangos.find((x) => x.desde <= v && v <= x.hasta) : null;
  funcion.textContent = r ? r.nombre : "";
  funcion.title = r ? `${r.nombre} (${r.desde}–${r.hasta})` : "";
}

function pintarSalidas() {
  const tiras = $("faders").children;
  for (let i = 0; i < estado.porPagina; i++) {
    const n = canalDeTira(i) - 1;
    const v = n < estado.canales ? (estado.salida[canalGlobal(n)] || 0) : 0;
    tiras[i].querySelector(".salida").style.setProperty("--s", v / 255);
    tiras[i].classList.toggle("salida-viva", v > 0);
  }
}

function pintarTodo() {
  const tiras = $("faders").children;
  for (let i = 0; i < estado.porPagina; i++) {
    const n = canalDeTira(i);
    tiras[i].style.visibility = n <= estado.canales ? "visible" : "hidden";
    tiras[i].querySelector(".nombre").textContent = n;
    const e = dueñoDe(canalGlobal(n));
    const rotulo = tiras[i].querySelector(".equipo-rotulo");
    if (e) {
      const canal = e.canales[canalGlobal(n) - inicioDe(e)];
      rotulo.innerHTML = `<b>${esc(e.nombre)}</b>${esc(canal ? canal.nombre : "Reservado")}`;
      tiras[i].title = `${e.nombre} — ${canal ? canal.nombre : "canal reservado"}`;
      tiras[i].style.setProperty("--c", colorDe(e));
    } else {
      rotulo.textContent = "";
      tiras[i].title = "";
      tiras[i].style.removeProperty("--c");
    }
    if (n <= estado.canales) pintarCanal(n);
  }
  pintarPaginas();
  pintarFader($("gran-master"), estado.granMaster);
  $("gm-lectura").textContent = texto(estado.granMaster);
  $("gm-lectura").classList.toggle("encendida", estado.granMaster > 0);
  $("blackout").classList.toggle("activo", estado.blackout);
  $("prueba").classList.toggle("activo", estado.prueba);
  [...$("unidades").children].forEach((b) => b.classList.toggle("activo", b.dataset.u === estado.unidad));
  pintarSalidas();
}

function pintarInterfaz(s) {
  const led = $("led");
  led.className = "led";
  if (!s) { $("interfaz-nombre").textContent = "Sin consola"; $("interfaz-medida").textContent = ""; led.classList.add("mal"); return; }
  led.classList.add(s.conectada ? "ok" : (s.tasa ? "mal" : "led"));
  $("interfaz-nombre").textContent = s.nombre;
  $("interfaz-medida").textContent = s.tasa ? `${s.tramas_s.toFixed(0)} / ${s.tasa} por s` : "solo pantalla";
  if (s.error) avisar(s.error); else if (s.conectada) avisar("");
  // las velocidades posibles dependen de la interfaz (Bluetooth 5–15, USB-DMX Pro 20–40)
  const tasas = s.tasas || TASAS;
  if ($("tasas").dataset.lista !== tasas.join(",")) {
    $("tasas").dataset.lista = tasas.join(",");
    $("tasas").innerHTML = tasas.map((t) => `<button data-t="${t}">${t}</button>`).join("");
    [...$("tasas").children].forEach((b) => b.onclick = () => enviar({ tipo: "tasa", valor: Number(b.dataset.t) }));
  }
  [...$("tasas").children].forEach((b) => b.classList.toggle("activo", Number(b.dataset.t) === s.tasa));
  $("tasas").parentElement.style.display = s.tasa ? "" : "none";
}

// --------------------------------------------------------------------- patch

const NOMBRE_TIPO = { par: "PAR LED", laser: "Láser", cabeza_movil: "Cabeza móvil", reservado: "canales reservados" };

function pintarPatch() {
  $("show-nombre").textContent = estado.show || "Sin título";
  // el mapa muestra un universo por vez (se elige arriba del mapa)
  const up = estado.universoPatch;
  const delUniverso = estado.patch.filter((e) => (e.universo || 1) === up);
  const usados = estado.patch.reduce((s, e) => s + e.cantidad, 0);
  const usadosAca = delUniverso.reduce((s, e) => s + e.cantidad, 0);
  $("patch-totales").innerHTML =
    `<div class="total"><b>${estado.patch.length}</b><span>equipos</span></div>` +
    `<div class="total"><b>${usados}</b><span>canales usados</span></div>` +
    `<div class="total"><b>${estado.canales - usadosAca}</b><span>libres${estado.universos > 1 ? ` en el universo ${up}` : ""}</span></div>`;
  pintarUniversos($("universo-patch"), up, (u) => { estado.universoPatch = u; pintarPatch(); });

  // mapa: filas de 32 canales hasta pasar el último usado
  const ultimo = Math.max(0, ...delUniverso.map((e) => e.ultimo));
  const hasta = Math.min(estado.canales, Math.max(96, Math.ceil((ultimo + 16) / 32) * 32));
  const mapa = $("mapa");
  mapa.style.gridTemplateColumns = "repeat(32, minmax(0, 1fr))";
  let html = "";
  for (let c = 1; c <= hasta; c++) {
    const e = dueñoDe(canalGlobal(c, up));
    const r = rotulo(c, up);
    if (!e) { html += `<div class="celda-mapa" title="Canal ${r} libre">${c}</div>`; continue; }
    const clases = ["celda-mapa", "ocupada", c === e.direccion ? "inicio" : "", e.perfil ? "" : "reservada"].join(" ");
    const canal = e.canales[c - e.direccion];
    html += `<div class="${clases}" style="--c:${colorDe(e)}" title="${esc(`${r} · ${e.nombre} · ${canal ? canal.nombre : "reservado"}`)}">${c === e.direccion ? e.numero : ""}</div>`;
  }
  mapa.innerHTML = html;

  $("fichas").innerHTML = estado.patch.map((e) => {
    const celdas = [...new Set(e.canales.map((c) => c.celda).filter(Boolean))];
    const chips = e.canales.map((c) => {
      const k = celdas.indexOf(c.celda);
      return `<span class="chip ${k >= 0 && k < 2 ? "celda-" + (k + 1) : ""}"><i>${c.n}</i>${esc(c.nombre)}</span>`;
    }).join("");
    const avisos = e.notas.map((t) => `<li>${esc(t)}</li>`).join("");
    return `
    <article class="ficha" style="--c:${colorDe(e)}" data-numero="${e.numero}">
      <div class="ficha-cabeza">
        <div class="ficha-numero">${e.numero}</div>
        <div class="ficha-titulo"><h2>${esc(e.nombre)}</h2>
          <div>${esc(e.modelo)} · ${esc(NOMBRE_TIPO[e.tipo] || e.tipo)}${e.modo ? " · " + esc(e.modo) : ""}</div></div>
        <div class="ficha-rango"><b>${rotulo(e.direccion, e.universo || 1)}–${e.ultimo}</b><span>${e.cantidad} canales${(e.universo || 1) > 1 ? ` · universo ${e.universo}` : ""}</span></div>
      </div>
      ${e.nota ? `<div class="en-la-luz"><span class="rotulo">En la luz</span>${esc(e.nota)}</div>` : ""}
      <div class="direccion">
        <span class="rotulo" title="«17» = canal 17 del universo 1 · «2.17» = canal 17 del universo 2">Dirección</span>
        <button class="tecla" data-paso="-1" aria-label="Bajar dirección">−</button>
        <input type="text" inputmode="decimal" value="${rotulo(e.direccion, e.universo || 1)}" data-universo="${e.universo || 1}"
          title="«17» o «2.17» (universo.dirección)" aria-label="Dirección DMX de ${esc(e.nombre)} (universo.dirección)">
        <button class="tecla" data-paso="1" aria-label="Subir dirección">+</button>
        <button class="tecla aplicar">Aplicar</button>
      </div>
      <div class="ficha-acciones">
        ${e.perfil ? "" : `<button class="tecla mapear" data-numero="${e.numero}">Mapear canales</button>`}
        <button class="tecla quitar-luz" data-numero="${e.numero}">Quitar luz</button>
      </div>
      ${chips ? `<div class="chips">${chips}</div>` : ""}
      ${avisos ? `<ul class="avisos">${avisos}</ul>` : ""}
    </article>`;
  }).join("");

  $("fichas").querySelectorAll(".ficha").forEach((f) => {
    const input = f.querySelector("input");
    const actual = () => leerDireccion(input.value, Number(input.dataset.universo));
    f.querySelectorAll("[data-paso]").forEach((b) => b.onclick = () => {
      const d = actual();
      if (!d) return;
      input.value = rotulo(Math.max(1, Math.min(estado.canales, d.direccion + Number(b.dataset.paso))), d.universo);
    });
    f.querySelector(".aplicar").onclick = () => {
      const d = actual();
      if (!d) { avisar(`«${input.value}» no es una dirección: escribí 17 o 2.17 (universo.dirección)`); return; }
      enviar({ tipo: "patch_cambiar", numero: Number(f.dataset.numero), direccion: d.direccion, universo: d.universo });
    };
    const mapear = f.querySelector(".mapear");
    if (mapear) mapear.onclick = () =>
      window.dispatchEvent(new CustomEvent("dmx-mapear", { detail: Number(mapear.dataset.numero) }));
    // quitar: el primer toque pide confirmación, el segundo (antes de 4 s) quita
    const quitar = f.querySelector(".quitar-luz");
    quitar.onclick = () => {
      if (quitar.dataset.confirmar) {
        enviar({ tipo: "patch_quitar", numero: Number(quitar.dataset.numero) });
        return;
      }
      quitar.dataset.confirmar = "1";
      quitar.textContent = "¿Seguro? Tocá de nuevo";
      quitar.classList.add("activo");
      setTimeout(() => { delete quitar.dataset.confirmar; quitar.textContent = "Quitar luz"; quitar.classList.remove("activo"); }, 4000);
    };
  });
  pintarAgregarLuz();
}

function pintarAgregarLuz() {
  const sel = $("nueva-perfil");
  const elegido = sel.value;
  sel.innerHTML = estado.biblioteca.map((b) =>
    `<option value="${esc(b.clave)}">${esc(`${b.fabricante} ${b.modelo}`.replace("Genérico ", ""))}</option>`).join("");
  if (elegido && estado.biblioteca.some((b) => b.clave === elegido)) sel.value = elegido;
  pintarModosNuevaLuz();
}

function pintarModosNuevaLuz() {
  const b = estado.biblioteca.find((x) => x.clave === $("nueva-perfil").value);
  $("nueva-modo").innerHTML = b ? b.modos.map((m) => `<option>${esc(m.nombre)}</option>`).join("") : "";
}

$("nueva-perfil").addEventListener("change", pintarModosNuevaLuz);
$("agregar-luz").addEventListener("submit", (ev) => {
  ev.preventDefault();
  // vacío = la primera libre (del universo elegido en el mapa); «17» o «2.17»
  const escrito = $("nueva-direccion").value.trim();
  const d = escrito ? leerDireccion(escrito, estado.universoPatch) : null;
  if (escrito && !d) { avisar(`«${escrito}» no es una dirección: escribí 17 o 2.17 (universo.dirección)`); return; }
  enviar({ tipo: "patch_agregar", perfil: $("nueva-perfil").value, modo: $("nueva-modo").value,
           nombre: $("nueva-nombre").value, direccion: d ? d.direccion : null,
           universo: d ? d.universo : estado.universoPatch });
  $("nueva-nombre").value = ""; $("nueva-direccion").value = "";
});

function mostrarVista(v) {
  estado.vista = v;
  if (location.hash !== "#solo-3d") localStorage.setItem("vista", v);
  $("vista-canales").hidden = v !== "canales";
  $("vista-patch").hidden = v !== "patch";
  $("vista-escenario").hidden = v !== "escenario";
  $("vista-escenas").hidden = v !== "escenas";
  $("vista-biblioteca").hidden = v !== "biblioteca";
  $("vista-programador").hidden = v !== "programador";
  $("vista-monitor").hidden = v !== "monitor";
  $("vista-cues").hidden = v !== "cues";
  $("vista-linea").hidden = v !== "linea";
  [...$("vistas").children].forEach((b) => b.classList.toggle("activo", b.dataset.v === v));
  if (v === "canales") { ajustarAncho(); pintarSalidas(); }
  // la dirección muestra la pantalla: se puede guardar como favorito y anda «atrás»
  if (location.hash !== "#solo-3d" && location.hash !== `#${v}`) {
    if (location.hash) history.pushState(null, "", `#${v}`); else history.replaceState(null, "", `#${v}`);
  }
  window.dispatchEvent(new CustomEvent("dmx-vista", { detail: v }));
}
const VISTAS = ["canales", "patch", "escenario", "escenas", "biblioteca", "programador", "monitor", "cues", "linea"];
window.addEventListener("popstate", () => {
  const v = location.hash.slice(1);
  if (VISTAS.includes(v) && v !== estado.vista) mostrarVista(v);
});

// Para el escenario 3D (módulo aparte): estado, envío y avisos.
window.ControlDMX = { estado, enviar, avisar, mostrarVista, pintarUniversos, rotulo };
// desde el Monitor: abrir Canales en el banco del canal tocado (canal global: trae el universo)
window.addEventListener("dmx-ir-canal", (ev) => {
  const g = Number(ev.detail);
  estado.universo = Math.floor((g - 1) / 512) + 1;
  localStorage.setItem("universo", estado.universo);
  mostrarVista("canales");
  irAPagina(Math.floor(((g - 1) % 512) / estado.porPagina));
});
if (location.hash === "#solo-3d") document.body.classList.add("solo-3d");

// Cantidad de tiras según el ancho disponible (tiras de ~60 px como mínimo).
function ajustarAncho() {
  const ancho = $("faders").clientWidth || window.innerWidth;
  const opciones = [24, 16, 12, 8, 6, 4];
  const nuevo = opciones.find((o) => ancho / o >= 58) || 4;
  if (nuevo === estado.porPagina && $("faders").children.length) return;
  const primero = estado.pagina * estado.porPagina;
  estado.porPagina = nuevo;
  estado.pagina = Math.floor(primero / nuevo);
  armarBanco();
  armarPaginas();
  pintarTodo();
}

// -------------------------------------------------------------------- inicio

$("tasas").innerHTML = TASAS.map((t) => `<button data-t="${t}">${t}</button>`).join("");
[...$("tasas").children].forEach((b) => b.onclick = () => enviar({ tipo: "tasa", valor: Number(b.dataset.t) }));

[...$("unidades").children].forEach((b) => b.onclick = () => {
  estado.unidad = b.dataset.u;
  localStorage.setItem("unidad", estado.unidad);
  pintarTodo();
});

crearFader($("gran-master"), () => estado.granMaster, (v) => {
  estado.granMaster = v;
  pintarFader($("gran-master"), v);
  $("gm-lectura").textContent = texto(v);
  $("gm-lectura").classList.toggle("encendida", v > 0);
  enviarPronto("gm", { tipo: "gran_master", valor: v });
});

$("blackout").onclick = () => enviar({ tipo: "blackout", valor: !estado.blackout });
$("todo-cero").onclick = () => enviar({ tipo: "todo_a_cero" });
$("prueba").onclick = () => enviar({ tipo: "prueba", activa: !estado.prueba, primero: 1, ultimo: 16, periodo: 2 });
$("anterior").onclick = () => irAPagina(estado.pagina - 1);
$("siguiente").onclick = () => irAPagina(estado.pagina + 1);

/** ¿Se está escribiendo? Entonces las teclas son texto, no atajos (antes la «b» de un
 *  nombre de escena prendía el apagón general). */
const escribiendo = (el) => !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
window.ControlDMX_escribiendo = escribiendo;

document.addEventListener("keydown", (e) => {
  if (escribiendo(e.target) || e.ctrlKey || e.metaKey) return;
  if (e.altKey) {                                     // Alt + 1…9: cambiar de pantalla
    const v = ["escenas", "programador", "canales", "escenario", "patch", "biblioteca", "monitor", "cues", "linea"][Number(e.key) - 1];
    if (v) { e.preventDefault(); mostrarVista(v); }
    return;
  }
  if (e.key === "?" || e.key === "F1") {
    e.preventDefault();
    if (document.querySelector("dialog[open]")) return;
    // en la pestaña Línea, su propia ayuda (tiene muchos atajos propios)
    (estado.vista === "linea" && $("li-ayuda-dialogo") ? $("li-ayuda-dialogo") : $("atajos")).showModal();
    return;
  }
  if (e.target.classList?.contains("fader")) return;
  if (e.key === "b" || e.key === "B") enviar({ tipo: "blackout", valor: !estado.blackout });
  if (estado.vista === "canales" && e.key === "ArrowRight") irAPagina(estado.pagina + 1);
  if (estado.vista === "canales" && e.key === "ArrowLeft") irAPagina(estado.pagina - 1);
});
$("atajos-cerrar").onclick = () => $("atajos").close();
$("atajos-abrir").onclick = () => $("atajos").showModal();

const reloj = () => { $("reloj").textContent = new Date().toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit" }); };
reloj(); setInterval(reloj, 10000);

[...$("vistas").children].forEach((b) => b.onclick = () => mostrarVista(b.dataset.v));
mostrarVista(estado.vista);

const observador = new ResizeObserver(ajustarAncho);
observador.observe($("faders"));
ajustarAncho();
conectar();
}
