"use strict";
// Celular / tablet: control liviano de la consola por el mismo WebSocket que la pantalla.
// Manda exactamente los mismos mensajes que la consola (escena_activar, tempo_tap,
// blackout, ejecutor_presionar/soltar, gran_master, prog_poner…).
{
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const est = {
  escenas: null, ejecutores: [], gm: 255, blackout: false, patch: [],
  pestana: localStorage.getItem("movil-pestana") || "escenas",
  elegidas: new Set(JSON.parse(localStorage.getItem("movil-cabezas") || "[]")),
  favoritas: new Set(JSON.parse(localStorage.getItem("movil-favoritas") || "[]")),
};
let ws = null;

// ------------------------------------------------------------------ conexión

function conectar() {
  ws = new WebSocket(`ws://${location.host}/ws?desde=celular`);    // el registro de escenas dice «celular»
  ws.onopen = () => { $("m-led").classList.add("ok"); avisar(""); };
  ws.onmessage = (e) => recibir(JSON.parse(e.data));
  ws.onclose = () => {
    $("m-led").classList.remove("ok");
    avisar("Sin conexión con la consola — reintentando…");
    setTimeout(conectar, 1500);
  };
}
function enviar(m) { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(m)); }

// un mensaje por cuadro al arrastrar (faders, pad)
const pendientes = new Map();
let programado = false;
function enviarPronto(clave, m) {
  pendientes.set(clave, m);
  if (programado) return;
  programado = true;
  requestAnimationFrame(() => { pendientes.forEach(enviar); pendientes.clear(); programado = false; });
}

let avisoHasta = 0;
function avisar(t, segundos = 0) {
  $("m-aviso").textContent = t;
  $("m-aviso").hidden = !t;
  avisoHasta = segundos ? Date.now() + segundos * 1000 : 0;
  if (segundos) setTimeout(() => { if (Date.now() >= avisoHasta) $("m-aviso").hidden = true; }, segundos * 1000 + 50);
}

function recibir(m) {
  if (m.tipo === "estado") {
    est.gm = m.gran_master; est.blackout = m.blackout; est.patch = m.patch || [];
    if (m.ejecutores) est.ejecutores = m.ejecutores;
    if (m.escenas) est.escenas = m.escenas;
    pintarTodo();
  } else if (m.tipo === "escenas" || (m.tipo === "salida" && m.escenas)) {
    // el refresco periódico no repite la lista de escenas (no cambia): se conserva
    if (!m.escenas.lista && est.escenas) { m.escenas.lista = est.escenas.lista; m.escenas.catalogo = est.escenas.catalogo; }
    est.escenas = m.escenas;
    pintarEscenas();
  } else if (m.tipo === "ejecutores") {
    est.ejecutores = m.ejecutores || [];
    pintarEjecutores();
  } else if (m.tipo === "error") {
    avisar(m.texto, 4);
  }
}

// --------------------------------------------------------------- pestañas

function mostrar(p) {
  est.pestana = p;
  localStorage.setItem("movil-pestana", p);
  for (const id of ["escenas", "ejecutores", "master", "posicion"]) $(`p-${id}`).hidden = id !== p;
  [...$("m-pestanas").children].forEach((b) => b.classList.toggle("activo", b.dataset.p === p));
}
[...$("m-pestanas").children].forEach((b) => b.onclick = () => mostrar(b.dataset.p));

// ------------------------------------------------------------------ arriba

$("m-tap").addEventListener("pointerdown", () => enviar({ tipo: "tempo_tap" }));
$("m-blackout").onclick = () => enviar({ tipo: "blackout", valor: !est.blackout });
$("m-go").onclick = () => enviar({ tipo: "cue_go" });
$("m-atras").onclick = () => enviar({ tipo: "cue_atras" });
$("m-cola-play").onclick = () => enviar({ tipo: "cola_reproducir" });
$("m-cola-sig").onclick = () => enviar({ tipo: "cola_siguiente" });
$("m-quitar").onclick = () => enviar({ tipo: "escena_detener" });

// pulso al ritmo del BPM (de adorno: la fase real la lleva la consola)
let pulsoBpm = 0, pulsoTimer = 0;
function pulso(bpm) {
  if (!bpm || bpm === pulsoBpm) return;
  pulsoBpm = bpm;
  clearInterval(pulsoTimer);
  pulsoTimer = setInterval(() => {
    const i = $("m-pulso");
    i.classList.add("golpe");
    setTimeout(() => i.classList.remove("golpe"), 90);
  }, 60000 / bpm);
}

// ----------------------------------------------------------------- escenas

let firmaEscenas = "";
function tarjeta(nombre, detalle, colores) {
  const fav = est.favoritas.has(nombre);
  return `<button class="m-escena" data-nombre="${esc(nombre)}">${fav ? '<span class="m-fav">★</span>' : ""}
    ${esc(nombre)}${detalle ? `<small>${esc(detalle)}</small>` : ""}
    ${colores && colores.length ? `<span class="m-colores">${colores.slice(0, 6).map((c) => `<i style="background:${esc(c)}"></i>`).join("")}</span>` : ""}</button>`;
}

function pintarEscenas() {
  const e = est.escenas;
  if (!e) return;
  $("m-escena").textContent = e.activa || "Sin escena";
  $("m-bpm").textContent = Number(e.bpm).toFixed(Number.isInteger(e.bpm) ? 0 : 1);
  pulso(e.bpm);
  const auto = Object.fromEntries((e.lista || []).map((x) => [x.nombre, x]));
  const propias = (e.propias || []).map((x) => x.nombre);
  const firma = JSON.stringify([e.cola, propias, (e.lista || []).length, [...est.favoritas]]);
  if (firma !== firmaEscenas) {
    firmaEscenas = firma;
    const detalle = (n) => (auto[n] ? `${auto[n].paleta} · ${auto[n].energia}` : "Mi escena");
    const colores = (n) => (auto[n] ? auto[n].colores : (e.propias.find((x) => x.nombre === n)?.pasos[0]?.colores || []));
    const grupo = (titulo, nombres) => nombres.length
      ? `<div class="m-grupo">${titulo}</div><div class="m-grilla">${nombres.map((n) => tarjeta(n, detalle(n), colores(n))).join("")}</div>` : "";
    const favs = [...est.favoritas].filter((n) => auto[n] || propias.includes(n));
    const cola = [...new Set((e.cola || []).map((x) => x.nombre))];
    const previo = $("m-escenas").querySelector("details");
    // abiertas si no hay nada arriba (o si ya estaban abiertas)
    const abierta = previo ? previo.open : !(cola.length || favs.length || propias.length);
    $("m-escenas").innerHTML =
      grupo("Cola", cola) +
      grupo("Favoritas", favs) +
      grupo("Mis escenas", propias) +
      `<details class="m-todas" ${abierta ? "open" : ""}><summary>Todas las automáticas (${(e.lista || []).length})</summary>
        <div class="m-grilla">${(e.lista || []).map((x) => tarjeta(x.nombre, `${x.paleta} · ${x.energia}`, x.colores)).join("")}</div></details>`;
    $("m-escenas").querySelectorAll(".m-escena").forEach(armarTarjeta);
  }
  $("m-escenas").querySelectorAll(".m-escena").forEach((b) => b.classList.toggle("activa", b.dataset.nombre === e.activa));
}

function armarTarjeta(b) {
  let timer = 0, largo = false;
  b.addEventListener("pointerdown", () => {
    largo = false;
    timer = setTimeout(() => {                    // apretado largo: favorita sí / no
      largo = true;
      const n = b.dataset.nombre;
      if (est.favoritas.has(n)) est.favoritas.delete(n); else est.favoritas.add(n);
      localStorage.setItem("movil-favoritas", JSON.stringify([...est.favoritas]));
      if (navigator.vibrate) navigator.vibrate(30);
      pintarEscenas();
    }, 600);
  });
  const cancelar = () => clearTimeout(timer);
  b.addEventListener("pointerup", cancelar);
  b.addEventListener("pointerleave", cancelar);
  b.addEventListener("pointercancel", cancelar);
  b.addEventListener("contextmenu", (ev) => ev.preventDefault());
  b.addEventListener("click", () => { if (!largo) enviar({ tipo: "escena_activar", nombre: b.dataset.nombre }); });
}

// -------------------------------------------------------------- ejecutores

let firmaEjec = "";
function pintarEjecutores() {
  const lista = est.ejecutores || [];
  const firma = JSON.stringify(lista.map((x) => [x.numero, x.nombre, x.tipo, x.modo]));
  if (firma !== firmaEjec) {
    firmaEjec = firma;
    $("m-ejecutores").innerHTML = lista.map((x) => `
      <div class="m-ejec ${x.tipo === "vacio" ? "vacio" : ""}" data-n="${x.numero}">
        <button class="m-tecla">${esc(x.nombre || `Ejecutor ${x.numero}`)}<small>${x.numero} · ${x.modo === "toggle" ? "prende / apaga" : "flash"}</small></button>
        <input type="range" min="0" max="255" value="${x.nivel}" aria-label="Nivel del ejecutor ${x.numero}">
      </div>`).join("");
    $("m-ejecutores").querySelectorAll(".m-ejec").forEach((caja) => {
      const n = Number(caja.dataset.n), boton = caja.querySelector("button"), barra = caja.querySelector("input");
      let apretado = false;
      const soltar = () => {
        if (!apretado) return;
        apretado = false;
        boton.classList.remove("apretada");
        enviar({ tipo: "ejecutor_soltar", numero: n });
      };
      boton.addEventListener("pointerdown", (ev) => {
        boton.setPointerCapture(ev.pointerId);
        apretado = true;
        boton.classList.add("apretada");
        enviar({ tipo: "ejecutor_presionar", numero: n });
      });
      boton.addEventListener("pointerup", soltar);
      boton.addEventListener("pointercancel", soltar);
      boton.addEventListener("lostpointercapture", soltar);
      boton.addEventListener("contextmenu", (ev) => ev.preventDefault());
      barra.addEventListener("input", () => enviarPronto(`n${n}`, { tipo: "ejecutor_nivel", numero: n, nivel: Number(barra.value) }));
    });
  }
  lista.forEach((x) => {
    const caja = $("m-ejecutores").querySelector(`[data-n="${x.numero}"]`);
    if (!caja) return;
    caja.querySelector("button").classList.toggle("activo", !!x.activo);
    const barra = caja.querySelector("input");
    if (document.activeElement !== barra) barra.value = x.nivel;
  });
}

// ------------------------------------------------------------------ master

let tocandoGm = false;
function pintarMaster() {
  $("m-gm").style.setProperty("--v", est.gm / 255);
  $("m-gm-valor").textContent = est.gm >= 255 ? "FL" : `${Math.round(est.gm / 255 * 100)}%`;
  $("m-blackout").classList.toggle("activo", est.blackout);
}
function ponerGm(v) {
  est.gm = Math.max(0, Math.min(255, Math.round(v)));
  pintarMaster();
  enviarPronto("gm", { tipo: "gran_master", valor: est.gm });
}
{
  const f = $("m-gm");
  const desde = (ev) => { const r = f.getBoundingClientRect(); ponerGm((r.bottom - ev.clientY) / r.height * 255); };
  f.addEventListener("pointerdown", (ev) => { f.setPointerCapture(ev.pointerId); tocandoGm = true; desde(ev); });
  f.addEventListener("pointermove", (ev) => { if (f.hasPointerCapture(ev.pointerId)) desde(ev); });
  f.addEventListener("pointerup", () => { tocandoGm = false; });
  f.addEventListener("pointercancel", () => { tocandoGm = false; });
  $("m-gm-fl").onclick = () => ponerGm(255);
  $("m-gm-cero").onclick = () => ponerGm(0);
}

// ---------------------------------------------------------------- posición

const cabezas = () => est.patch.filter((e) => e.canales && e.canales.some((c) => c.atributo === "posicion.pan" || c.atributo === "posicion.tilt"));
const numeros = () => {
  const todas = cabezas().map((e) => e.numero);
  const sel = todas.filter((n) => est.elegidas.has(n));
  return sel.length ? sel : todas;
};
let firmaCabezas = "";
function pintarCabezas() {
  const lista = cabezas();
  const firma = JSON.stringify([lista.map((e) => [e.numero, e.nombre]), [...est.elegidas]]);
  if (firma === firmaCabezas) return;
  firmaCabezas = firma;
  if (!lista.length) {
    $("m-cabezas").innerHTML = '<p class="m-ayuda">No hay cabezas móviles en el patch.</p>';
    return;
  }
  const ninguna = !lista.some((e) => est.elegidas.has(e.numero));
  $("m-cabezas").innerHTML = `<button data-n="todas" class="${ninguna ? "activo" : ""}">Todas</button>` +
    lista.map((e) => `<button data-n="${e.numero}" class="${est.elegidas.has(e.numero) ? "activo" : ""}">${esc(e.nombre)}</button>`).join("");
  $("m-cabezas").querySelectorAll("button").forEach((b) => b.onclick = () => {
    if (b.dataset.n === "todas") est.elegidas.clear();
    else {
      const n = Number(b.dataset.n);
      if (est.elegidas.has(n)) est.elegidas.delete(n); else est.elegidas.add(n);
    }
    localStorage.setItem("movil-cabezas", JSON.stringify([...est.elegidas]));
    pintarCabezas();
  });
}
{
  const pad = $("m-pad");
  const mover = (ev) => {
    const r = pad.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width));
    const y = Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height));
    $("m-pad-punto").style.left = `${x * 100}%`;
    $("m-pad-punto").style.top = `${y * 100}%`;
    enviarPronto("pan", { tipo: "prog_poner", numeros: numeros(), atributo: "posicion.pan", valor: x * 255 });
    enviarPronto("tilt", { tipo: "prog_poner", numeros: numeros(), atributo: "posicion.tilt", valor: (1 - y) * 255 });
  };
  pad.addEventListener("pointerdown", (ev) => { pad.setPointerCapture(ev.pointerId); mover(ev); });
  pad.addEventListener("pointermove", (ev) => { if (pad.hasPointerCapture(ev.pointerId)) mover(ev); });
  $("m-centro").onclick = () => {
    $("m-pad-punto").style.left = "50%"; $("m-pad-punto").style.top = "50%";
    enviar({ tipo: "prog_poner", numeros: numeros(), atributo: "posicion.pan", valor: 128 });
    enviar({ tipo: "prog_poner", numeros: numeros(), atributo: "posicion.tilt", valor: 128 });
  };
  $("m-soltar").onclick = () => enviar({ tipo: "prog_limpiar", numeros: numeros() });
}

// ------------------------------------------------------------------- todo

function pintarTodo() {
  pintarEscenas();
  pintarEjecutores();
  if (!tocandoGm) pintarMaster(); else $("m-blackout").classList.toggle("activo", est.blackout);
  pintarCabezas();
}

mostrar(est.pestana);
conectar();
}
