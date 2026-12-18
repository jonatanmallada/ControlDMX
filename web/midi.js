"use strict";
// Controlador MIDI (Web MIDI de Chrome): faders y botones físicos para los ejecutores,
// el gran master, el blackout, el TAP y las escenas. Plantillas para Akai APC mini
// (mk1 y mk2) y Korg nanoKONTROL2, o «Aprender» para cualquier controlador.
// Luces del controlador: ejecutores activos y escena sonando (APC mini).
// Sólo una ventana maneja el MIDI a la vez (la última que lo activó).
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let acceso = null, entrada = null, salida = null;
let mapa = [];                 // [{tipo:"cc"|"nota", canal, numero, destino}]
let plantilla = "";
let aprendiendo = null;        // destino esperando un control
let activoAca = localStorage.getItem("midi-activo") === "1";
const canalVentanas = "BroadcastChannel" in window ? new BroadcastChannel("controldmx-midi") : null;
const yo = Math.random().toString(36).slice(2);
const pendientes = new Map();
let programado = false;
let estadoEjec = [], escenaActiva = null, blackout = false;

// ------------------------------------------------------------------ plantillas

function plantillaAPC(mk2) {
  const m = [];
  for (let i = 0; i < 8; i++) m.push({ tipo: "cc", canal: 0, numero: 48 + i, destino: `ejecutor_nivel:${i + 1}` });
  m.push({ tipo: "cc", canal: 0, numero: 56, destino: "gran_master" });
  const abajo = mk2 ? 100 : 64, derecha = mk2 ? 112 : 82;
  for (let i = 0; i < 8; i++) m.push({ tipo: "nota", canal: 0, numero: abajo + i, destino: `ejecutor_boton:${i + 1}` });
  ["blackout", "tap", "siguiente", "bpm_auto", "cola_play", "cola_stop", "quitar_escena", "soltar_programador"]
    .forEach((d, i) => m.push({ tipo: "nota", canal: 0, numero: derecha + i, destino: d }));
  // grilla 8×8 → escenas (fila de arriba primero): nota = (7 − fila) × 8 + columna
  escenasOrdenadas().slice(0, 64).forEach((nombre, i) => {
    const fila = Math.floor(i / 8), col = i % 8;
    m.push({ tipo: "nota", canal: 0, numero: (7 - fila) * 8 + col, destino: `escena:${nombre}` });
  });
  return m;
}

function plantillaNano() {
  const m = [];
  for (let i = 0; i < 8; i++) {
    m.push({ tipo: "cc", canal: 0, numero: i, destino: `ejecutor_nivel:${i + 1}` });
    m.push({ tipo: "cc", canal: 0, numero: 32 + i, destino: `ejecutor_boton:${i + 1}` });
  }
  m.push({ tipo: "cc", canal: 0, numero: 16, destino: "gran_master" });
  m.push({ tipo: "cc", canal: 0, numero: 17, destino: "velocidad" });
  m.push({ tipo: "cc", canal: 0, numero: 45, destino: "blackout" });       // REC
  m.push({ tipo: "cc", canal: 0, numero: 60, destino: "tap" });            // MARKER SET
  m.push({ tipo: "cc", canal: 0, numero: 46, destino: "bpm_auto" });       // CYCLE
  m.push({ tipo: "cc", canal: 0, numero: 41, destino: "cola_play" });      // PLAY
  m.push({ tipo: "cc", canal: 0, numero: 42, destino: "cola_stop" });      // STOP
  m.push({ tipo: "cc", canal: 0, numero: 44, destino: "siguiente" });      // FF
  return m;
}

const PLANTILLAS = {
  "apc-mk2": ["Akai APC mini mk2", () => plantillaAPC(true)],
  "apc-mk1": ["Akai APC mini (primera versión)", () => plantillaAPC(false)],
  "nano2": ["Korg nanoKONTROL2", plantillaNano],
};

function escenasOrdenadas() {
  const e = C.ultimoEstado?.escenas || {};
  return [...(e.lista || []).map((x) => x.nombre), ...(e.propias || []).map((x) => x.nombre)];
}

// ------------------------------------------------------------------ destinos

function destinos() {
  const lista = [];
  for (let i = 1; i <= 8; i++) {
    lista.push([`ejecutor_nivel:${i}`, `Ejecutor ${i} – fader`]);
    lista.push([`ejecutor_boton:${i}`, `Ejecutor ${i} – botón`]);
  }
  lista.push(["gran_master", "Gran master"], ["blackout", "Blackout"], ["tap", "TAP (tempo)"],
             ["bpm_auto", "BPM automático"], ["velocidad", "Velocidad de escenas"], ["siguiente", "Cola: siguiente"],
             ["cola_play", "Cola: reproducir"], ["cola_stop", "Cola: parar"], ["quitar_escena", "Quitar escena"],
             ["soltar_programador", "Soltar programador"], ["cue_go", "Cues: GO"], ["cue_atras", "Cues: atrás"]);
  for (const n of escenasOrdenadas()) lista.push([`escena:${n}`, `Escena: ${n}`]);
  return lista;
}

function nombreDestino(d) { return (destinos().find(([v]) => v === d) || [d, d])[1]; }

// ------------------------------------------------------------------ envío

function enviarPronto(clave, m) {
  pendientes.set(clave, m);
  if (programado) return;
  programado = true;
  requestAnimationFrame(() => { pendientes.forEach((x) => mandar(x)); pendientes.clear(); programado = false; });
}

// lo que manda el controlador va marcado: el registro de escenas dice «MIDI (pantalla)»
const mandar = (m) => C.enviar({ ...m, via: "MIDI" });
// destinos continuos (fader / perilla): todos los valores cuentan
const CONTINUOS = new Set(["ejecutor_nivel", "gran_master", "velocidad"]);
// último estado (apretado o no) de cada CC: un fader o perilla mapeado a un botón
// (p. ej. «Cola: reproducir») mandaba la orden con cada valor arriba de 64; ahora sólo
// al cruzar (como un botón de verdad)
const estadoCC = new Map();
// ejecutores apretados desde el controlador: si se desenchufa con uno apretado, el "soltar"
// no llega nunca y el ejecutor quedaba prendido: se sueltan al perder el dispositivo
const apretadosMIDI = new Set();
function soltarMIDI() {
  apretadosMIDI.forEach((n) => mandar({ tipo: "ejecutor_soltar", numero: n }));
  apretadosMIDI.clear();
  estadoCC.clear();
}

function ejecutar(destino, valor, apretado) {
  const [tipo, arg] = destino.split(/:(.*)/s);
  const nivel255 = Math.round(valor / 127 * 255);
  switch (tipo) {
    case "ejecutor_nivel": return enviarPronto(destino, { tipo: "ejecutor_nivel", numero: Number(arg), nivel: nivel255 });
    case "ejecutor_boton":
      (apretado ? apretadosMIDI.add(Number(arg)) : apretadosMIDI.delete(Number(arg)));
      return mandar({ tipo: apretado ? "ejecutor_presionar" : "ejecutor_soltar", numero: Number(arg) });
    case "gran_master": return enviarPronto(destino, { tipo: "gran_master", valor: nivel255 });
    case "velocidad": return enviarPronto(destino, { tipo: "escena_ajustes", velocidad: Math.round((0.25 + valor / 127 * 2.75) * 20) / 20 });
  }
  if (!apretado) return;                    // el resto actúa al apretar
  switch (tipo) {
    case "blackout": return mandar({ tipo: "blackout", valor: !blackout });
    case "tap": return mandar({ tipo: "tempo_tap" });
    case "bpm_auto": return $("bpm-auto").click();
    case "siguiente": return mandar({ tipo: "cola_siguiente" });
    case "cola_play": return mandar({ tipo: "cola_reproducir", desde: 0 });
    case "cola_stop": return mandar({ tipo: "cola_detener" });
    case "quitar_escena": return mandar({ tipo: "escena_detener" });
    case "soltar_programador": return mandar({ tipo: "prog_limpiar" });
    case "cue_go": return mandar({ tipo: "cue_go" });
    case "cue_atras": return mandar({ tipo: "cue_atras" });
    case "escena": return mandar({ tipo: "escena_activar", nombre: arg });
  }
}

/** Procesa un mensaje MIDI crudo (3 bytes). Se exporta para poder probarlo sin aparato. */
function procesar(datos) {
  const [estado, numero, valor = 0] = datos;
  const clase = estado & 0xf0, canal = estado & 0x0f;
  let tipo, apretado;
  if (clase === 0x90 || clase === 0x80) { tipo = "nota"; apretado = clase === 0x90 && valor > 0; }
  else if (clase === 0xb0) { tipo = "cc"; apretado = valor >= 64; }
  else return;
  if (aprendiendo) {
    mapa = mapa.filter((x) => x.destino !== aprendiendo && !(x.tipo === tipo && x.canal === canal && x.numero === numero));
    mapa.push({ tipo, canal, numero, destino: aprendiendo });
    aprendiendo = null;
    guardar();
    pintarDialogo();
    return;
  }
  if (!activoAca) return;
  let cruzo = true;
  if (tipo === "cc") {
    const clave = `${canal}:${numero}`;
    cruzo = estadoCC.get(clave) !== apretado;
    estadoCC.set(clave, apretado);
  }
  for (const x of mapa) {
    if (x.tipo !== tipo || x.canal !== canal || x.numero !== numero) continue;
    if (!cruzo && !CONTINUOS.has(x.destino.split(":")[0])) continue;
    ejecutar(x.destino, valor, apretado);
  }
}

function guardar() { C.enviar({ tipo: "midi_guardar", mapa, plantilla }); }

// ------------------------------------------------------------------ luces del controlador

function luces() {
  if (!salida || !activoAca) return;
  const apc2 = plantilla === "apc-mk2", apc1 = plantilla === "apc-mk1";
  for (const x of mapa) {
    if (x.tipo !== "nota") continue;
    const [tipo, arg] = x.destino.split(/:(.*)/s);
    let on = null, color = 0;
    if (tipo === "ejecutor_boton") { const e = estadoEjec.find((y) => y.numero === Number(arg)); on = !!(e && e.activo); }
    else if (tipo === "blackout") on = blackout;
    else if (tipo === "escena") {
      on = arg === escenaActiva;
      // mk2: paleta de colores (5 rojo, 21 verde, 45 azul, 9 naranja); mk1: 1 verde, 3 rojo, 5 amarillo
      const energia = (C.ultimoEstado?.escenas?.lista || []).find((y) => y.nombre === arg)?.energia;
      if (apc2) color = on ? 21 : energia === "Bailable" ? 5 : energia === "Rápida" ? 9 : energia === "Tranqui" ? 45 : 3;
      else if (apc1) color = on ? 1 : 5;
      else color = on ? 127 : 0;
      try { salida.send([apc2 ? (on ? 0x96 : 0x91) : 0x90 | x.canal, x.numero, color]); } catch (_) { /* desconectado */ }
      continue;
    }
    if (on === null) continue;
    try { salida.send([0x90 | x.canal, x.numero, on ? (apc2 || apc1 ? 1 : 127) : 0]); } catch (_) { /* desconectado */ }
  }
}

// ------------------------------------------------------------------ dispositivos

async function conectarMIDI() {
  if (!navigator.requestMIDIAccess) throw new Error("este navegador no tiene MIDI (usá Chrome o Edge)");
  acceso = acceso || await navigator.requestMIDIAccess({ sysex: false });
  acceso.onstatechange = () => { elegirDispositivo(); pintarDialogo(); };
  elegirDispositivo();
}

function elegirDispositivo() {
  if (!acceso) return;
  const preferido = localStorage.getItem("midi-dispositivo") || "";
  const entradas = [...acceso.inputs.values()];
  const nueva = entradas.find((i) => i.name === preferido) || entradas[0] || null;
  if (entrada && entrada !== nueva) { entrada.onmidimessage = null; soltarMIDI(); }
  entrada = nueva;
  if (entrada) {
    entrada.onmidimessage = (ev) => procesar(ev.data);
    salida = [...acceso.outputs.values()].find((o) => o.name === entrada.name) || null;
  } else {
    salida = null;
  }
  $("midi-led").className = "led" + (entrada && activoAca ? " ok" : "");
  luces();
}

function tomarControl(si) {
  activoAca = si;
  localStorage.setItem("midi-activo", si ? "1" : "");
  if (si && canalVentanas) canalVentanas.postMessage({ dueño: yo });
  $("midi-led").className = "led" + (entrada && activoAca ? " ok" : "");
  luces();
}
if (canalVentanas) canalVentanas.onmessage = (ev) => {
  if (ev.data.dueño && ev.data.dueño !== yo && activoAca) { activoAca = false; $("midi-led").className = "led"; pintarDialogo(); }
};

// ------------------------------------------------------------------ diálogo

function pintarDialogo() {
  if (!$("midi-dialogo").open) return;
  const nombres = acceso ? [...acceso.inputs.values()].map((i) => i.name) : [];
  $("midi-cuerpo").innerHTML = `
    ${acceso ? "" : `<p class="ayuda">Chrome va a pedir permiso para usar dispositivos MIDI.</p>
      <button class="tecla guardar" id="midi-permiso">Buscar controladores</button>`}
    ${acceso ? `
    <div class="campos3">
      <label class="campo">Controlador<select id="midi-disp">${nombres.length ? nombres.map((n) =>
        `<option ${entrada && entrada.name === n ? "selected" : ""}>${esc(n)}</option>`).join("") : "<option>No hay ninguno conectado</option>"}</select></label>
      <label class="campo">Plantilla<select id="midi-plantilla"><option value="">— elegí para cargarla —</option>${Object.entries(PLANTILLAS).map(([k, [t]]) =>
        `<option value="${k}" ${k === plantilla ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
      <label class="campo check"><input type="checkbox" id="midi-aca" ${activoAca ? "checked" : ""}> Esta ventana maneja el MIDI</label>
    </div>` : ""}
    <h3>Controles asignados (${mapa.length})</h3>
    <p class="ayuda">Tocá <b>Aprender</b> y después mové o apretá el control del controlador.
      ${aprendiendo ? `<b class="esperando">Esperando un control para «${esc(nombreDestino(aprendiendo))}»…</b>` : ""}</p>
    <div class="midi-lista">${destinos().map(([d, t]) => {
      const asig = mapa.filter((x) => x.destino === d);
      return `<div class="midi-fila ${aprendiendo === d ? "aprendiendo" : ""}">
        <span>${esc(t)}</span>
        <span class="midi-asig">${asig.map((x) => `${x.tipo === "cc" ? "CC" : "Nota"} ${x.numero}${x.canal ? ` (canal ${x.canal + 1})` : ""}`).join(", ") || "—"}</span>
        <button class="tecla chica" data-aprender="${esc(d)}">Aprender</button>
        ${asig.length ? `<button class="tecla chica" data-borrar="${esc(d)}">✕</button>` : "<span></span>"}
      </div>`;
    }).join("")}</div>`;
  if ($("midi-permiso")) $("midi-permiso").onclick = async () => {
    try { await conectarMIDI(); localStorage.setItem("midi-permiso", "1"); tomarControl(true); } catch (err) { $("midi-cuerpo").insertAdjacentHTML("afterbegin", `<p class="bib-aviso">${esc(err.message || err)}</p>`); return; }
    pintarDialogo();
  };
  if ($("midi-disp")) $("midi-disp").onchange = () => { localStorage.setItem("midi-dispositivo", $("midi-disp").value); elegirDispositivo(); };
  if ($("midi-plantilla")) $("midi-plantilla").onchange = () => {
    const k = $("midi-plantilla").value;
    if (!k) return;
    plantilla = k; mapa = PLANTILLAS[k][1](); guardar(); luces(); pintarDialogo();
  };
  if ($("midi-aca")) $("midi-aca").onchange = () => tomarControl($("midi-aca").checked);
  document.querySelectorAll("[data-aprender]").forEach((b) => b.onclick = () => {
    aprendiendo = aprendiendo === b.dataset.aprender ? null : b.dataset.aprender; pintarDialogo();
  });
  document.querySelectorAll("[data-borrar]").forEach((b) => b.onclick = () => {
    mapa = mapa.filter((x) => x.destino !== b.dataset.borrar); guardar(); pintarDialogo();
  });
}

$("midi-abrir").onclick = async () => {
  $("midi-dialogo").showModal();
  if (localStorage.getItem("midi-permiso") === "1" && !acceso) { try { await conectarMIDI(); } catch (_) { /* sin MIDI */ } }
  pintarDialogo();
};
$("midi-cerrar").onclick = () => { aprendiendo = null; $("midi-dialogo").close(); };

// estados que se reflejan en las luces del controlador
window.addEventListener("dmx-ejecutores", (ev) => { estadoEjec = ev.detail; luces(); });
window.addEventListener("dmx-escenas", (ev) => {
  if (ev.detail.activa !== escenaActiva) { escenaActiva = ev.detail.activa; luces(); }
});
window.addEventListener("dmx-estado", (ev) => {
  const m = ev.detail;
  blackout = !!m.blackout;
  if (m.ejecutores) estadoEjec = m.ejecutores;
  if (m.midi) { mapa = m.midi.mapa || []; plantilla = m.midi.plantilla || ""; }
  luces();
});
window.addEventListener("dmx-midi", (ev) => { mapa = ev.detail.mapa || []; plantilla = ev.detail.plantilla || ""; pintarDialogo(); luces(); });

// si ya se dio permiso antes, reconectar solo al abrir la consola
if (activoAca && navigator.requestMIDIAccess) {
  conectarMIDI().then(() => localStorage.setItem("midi-permiso", "1")).catch(() => {});
}

// para pruebas sin controlador: cargar una plantilla y mandarle mensajes MIDI simulados
window.ControlDMX.midi = {
  procesar, plantillas: PLANTILLAS, tomarControl,
  cargarPlantilla(k) { plantilla = k; mapa = PLANTILLAS[k][1](); guardar(); },
  mapa: () => mapa,
};
}
