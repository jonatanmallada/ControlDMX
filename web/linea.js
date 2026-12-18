"use strict";
// Pestaña Línea (pedido 2026-12-18): línea de tiempo sincronizada con una canción, como el
// timecode de un show. La canción suena acá, en el navegador; el servidor guarda la línea y
// dispara los eventos (controldmx/linea.py). Esta página le manda el reloj de la canción
// varias veces por segundo y apenas cruza un evento; cuando se salta, lo avisa para que el
// servidor arme el estado de ese momento en vez de disparar todo de golpe.
// El reloj corre en un Worker: las pestañas en segundo plano frenan los setInterval, pero
// no los mensajes de un Worker, así que la canción sigue mandando aunque se cambie de pestaña.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const APAGAR = "__apagar__";
const MAX_AUDIO = 40 * 1024 * 1024;
const EXTENSIONES = [".mp3", ".wav", ".ogg", ".oga", ".m4a", ".flac"];
const COLOR = { cue: "#35d07f", escena: "#b48cff", ejecutor: "#ffc37a", blackout: "#ff4b4b", bpm: "#4cc3ff" };
const NOMBRE_TIPO = { cue: "Cue", escena: "Escena", ejecutor: "Ejecutor", blackout: "Blackout", bpm: "BPM" };
const PISTAS = [
  { nombre: "Cues", tipos: ["cue"] },
  { nombre: "Escenas", tipos: ["escena"] },
  { nombre: "Ejecutores", tipos: ["ejecutor"] },
  { nombre: "Blackout · BPM", tipos: ["blackout", "bpm"] },
];
const G = 112;                                   // margen izquierdo (rótulos de las pistas)
const ALTO_PISTA = 34, ALTO_RESUMEN = 30, ALTO_REGLA = 24;
const FUENTE = '600 12px "Barlow SC", "Segoe UI", system-ui, sans-serif';

// ------------------------------------------------------------------- estado

let ls = { lineas: [], activa: null, linea: null, sonando: null, cues: {} };
let borrador = null;              // copia editable de la línea activa
let firma = "";
let pendiente = false;            // llegó un cambio mientras se arrastraba o escribía
let escenas = { lista: [], propias: [] };
let ejecutores = [];
let cs = { listas: [], activa: null, cues: [], actual: -1 };
let elegido = null;               // id del evento elegido
let plantilla = { tipo: "cue", nota: "" };     // lo que marca la tecla M (panel «Evento nuevo»)
const vista = { inicio: 0, escala: 20, seguir: true };     // escala = píxeles por segundo
let cursor = 0;                   // segundo del cursor cuando no hay audio cargado
let grabando = false;
let tGuardar = null;
let arrastre = null;
let hover = null;                 // x del mouse sobre el lienzo
let cajas = [];                   // dónde quedó dibujado cada evento (para tocarlo)
const brillos = new Map();        // id → cuándo se disparó (destello)
let sucio = true;

// audio: un <audio> con la canción (blob local, así saltar es instantáneo) y los picos de la onda
const audio = new Audio();
audio.preload = "auto";
let archivoCargado = null;
let estadoAudio = "";             // "" sin canción · cargando · listo · error
let picos = null;
const cachePicos = new Map();     // archivo → picos
const cacheBlob = new Map();      // archivo → URL del blob
let lineaDelAudio = null;         // nombre de la línea que suena (la página puede cambiar de línea)

// ------------------------------------------------------------------- ayudas

const redondear = (t) => Math.round(t * 1000) / 1000;
function mmss(t, decimales = 3) {
  t = Math.max(0, t || 0);
  const m = Math.floor(t / 60), s = t - m * 60;
  const ss = decimales ? s.toFixed(decimales).padStart(3 + decimales, "0") : String(Math.floor(s)).padStart(2, "0");
  return `${m}:${ss}`;
}
/** «1:23.5» o «83.5» → segundos (null si no se entiende). */
function leerTiempo(texto) {
  const m = /^\s*(?:(\d+):)?(\d+(?:[.,]\d*)?)\s*$/.exec(String(texto));
  if (!m) return null;
  return (m[1] ? Number(m[1]) * 60 : 0) + Number(m[2].replace(",", "."));
}
const audioListo = () => estadoAudio === "listo" && lineaDelAudio === borrador?.nombre;
const ahora = () => (audioListo() ? audio.currentTime : cursor);
const sonando = () => audioListo() && !audio.paused && !audio.ended;
function duracion() {
  const ultimo = borrador?.eventos.length ? borrador.eventos[borrador.eventos.length - 1].t : 0;
  return Math.max(borrador?.duracion || 0, picos?.duracion || 0, audioListo() ? audio.duration || 0 : 0,
                  ultimo + 5, 30);
}
const golpe = () => 60 / (borrador?.bpm || 120);
const pasoGrilla = () => golpe() / (borrador?.division || 1);
/** Ajuste a la grilla (si está prendido y no se pide lo contrario con Alt). */
function ajustar(t, libre = false) {
  if (!borrador || !borrador.grilla || libre) return Math.max(0, redondear(t));
  const p = pasoGrilla(), d = borrador.desfase || 0;
  let r = d + Math.round((t - d) / p) * p;
  if (r < 0) r += p * Math.ceil(-r / p);
  return redondear(r);
}
function nuevoId() { return Math.random().toString(36).slice(2, 12); }
function guardar() {
  clearTimeout(tGuardar); tGuardar = null;
  if (!borrador) return;
  const { bpm, desfase, compas, division, grilla, duracion: d, eventos } = borrador;
  C.enviar({ tipo: "linea_guardar", nombre: borrador.nombre,
             linea: { bpm, desfase, compas, division, grilla, duracion: d, eventos } });
}
function guardarPronto() { clearTimeout(tGuardar); tGuardar = setTimeout(guardar, 350); }
function ordenar() { borrador.eventos.sort((a, b) => a.t - b.t); }
const evento = (id) => borrador?.eventos.find((e) => e.id === id) || null;

// ---------------------------------------------------------- textos de un evento

function nombreEjecutor(n) {
  const e = ejecutores.find((x) => x.numero === Number(n));
  return e && e.nombre ? `${n} ${e.nombre}` : `Ejecutor ${n}`;
}
function cuesDe(lista) {
  if (lista && lista === cs.activa) return cs.cues.map((c) => ({ numero: c.numero, nombre: c.nombre }));
  return (ls.cues || {})[lista] || [];
}
function listasDeCues() { return [...new Set([...Object.keys(ls.cues || {}), ...(cs.listas || [])])]; }
function describir(e) {
  if (e.tipo === "cue") {
    const c = cuesDe(e.lista).find((x) => x.numero === e.cue);
    return `Cue ${e.cue}${c && c.nombre ? ` · ${c.nombre}` : ""}${e.lista !== cs.activa ? ` (${e.lista})` : ""}`;
  }
  if (e.tipo === "escena") return e.escena === APAGAR ? "Apagar escena" : e.escena;
  if (e.tipo === "ejecutor") return `${{ on: "▲", off: "▼", flash: "⚡" }[e.accion]} ${nombreEjecutor(e.numero)}${e.accion === "flash" ? ` ${e.duracion} s` : ""}`;
  if (e.tipo === "blackout") return e.valor ? "Blackout" : "Fin del blackout";
  if (e.tipo === "bpm") return `${e.bpm} BPM`;
  return e.tipo;
}

// ------------------------------------------------------------------ cabecera

function pintarCabecera() {
  const sel = $("li-lista");
  sel.innerHTML = ls.lineas.length
    ? ls.lineas.map((l) => `<option value="${esc(l.nombre)}" ${l.nombre === ls.activa ? "selected" : ""}>${esc(l.nombre)}</option>`).join("")
    : `<option value="">Todavía no hay líneas</option>`;
  sel.disabled = !ls.lineas.length;
  $("li-renombrar").disabled = $("li-borrar").disabled = !borrador;
  $("li-cargar").classList.toggle("deshabilitada", !borrador);
  const cancion = $("li-cancion");
  if (!borrador) cancion.innerHTML = "";
  else if (!borrador.audio) cancion.innerHTML = `<span class="rotulo">Sin canción</span>`;
  else {
    const estado = { cargando: " · cargando…", error: " · ⚠ no se encontró el archivo: cargala de nuevo" }[estadoAudio] || "";
    cancion.innerHTML = `<b>♫ ${esc(borrador.audio_nombre || borrador.audio)}</b><span class="rotulo">${mmss(borrador.duracion, 0)}${estado}</span>`;
    cancion.title = borrador.audio_nombre || borrador.audio;
  }
  const g = borrador || {};
  const poner = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  poner("li-bpm", g.bpm ?? 120);
  poner("li-desfase", g.desfase ?? 0);
  $("li-compas-sel").value = String(g.compas ?? 4);
  $("li-division").value = String(g.division ?? 1);
  $("li-ajustar").checked = !!g.grilla;
  for (const id of ["li-bpm", "li-desfase", "li-compas-sel", "li-division", "li-ajustar", "li-golpe", "li-tap"]) $(id).disabled = !borrador;
  $("li-exportar").disabled = !borrador;
  pintarDetectar();
  if (propuesta && (propuesta.archivo !== archivoCargado || !borrador)) { propuesta = null; pintarPropuesta(); }
  $("li-vacio").hidden = !!borrador;
  $("li-vacio").innerHTML = `<div><b>Línea de tiempo</b><p>Creá una línea para una canción (ej.: <b>Vals de los novios</b>),
    cargale el audio y marcá en el tiempo las cues, escenas, ejecutores y blackouts.<br>
    Al reproducir, la consola los dispara sola, sincronizados con la música.</p></div>`;
  pintarTransporte();
}

function pintarTransporte() {
  const listo = audioListo();
  $("li-play").disabled = !listo;
  $("li-play").textContent = sonando() ? "❚❚" : "▶";
  $("li-play").setAttribute("aria-label", sonando() ? "Pausa" : "Reproducir");
  $("li-play").classList.toggle("activo", sonando());
  $("li-parar").disabled = $("li-inicio").disabled = !borrador;
  $("li-grabar").disabled = !listo;
  $("li-grabar").classList.toggle("activo", grabando);
  $("li-total").textContent = `/ ${mmss(duracion(), 0)}`;
}

// -------------------------------------------------------- audio: carga y picos

/** Picos (mínimo y máximo) por bloques de 64, 512, 4096… muestras para dibujar rápido a cualquier zoom. */
function armarPicos(mono, sr, dur) {
  const niveles = [];
  let bloque = 64, n = Math.ceil(mono.length / 64);
  let min = new Float32Array(n), max = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let a = 1, b = -1;
    for (let k = i * 64, fin = Math.min(mono.length, k + 64); k < fin; k++) { const v = mono[k]; if (v < a) a = v; if (v > b) b = v; }
    min[i] = a; max[i] = b;
  }
  niveles.push({ bloque, min, max });
  while (n > 8) {
    const n2 = Math.ceil(n / 8), min2 = new Float32Array(n2), max2 = new Float32Array(n2);
    for (let i = 0; i < n2; i++) {
      let a = 1, b = -1;
      for (let k = i * 8, fin = Math.min(n, k + 8); k < fin; k++) { if (min[k] < a) a = min[k]; if (max[k] > b) b = max[k]; }
      min2[i] = a; max2[i] = b;
    }
    bloque *= 8; n = n2; min = min2; max = max2;
    niveles.push({ bloque, min, max });
  }
  let pico = 0.01;                                    // normalizar: canciones bajas también se ven
  for (let i = 0; i < niveles[0].min.length; i++) pico = Math.max(pico, -niveles[0].min[i], niveles[0].max[i]);
  return { mono, sr, duracion: dur, niveles, escala: Math.min(4, 0.95 / pico) };
}

/** Decodifica el audio a 11 kHz y en mono (alcanza para la onda y ocupa poco). */
async function decodificar(datos) {
  const ctx = new OfflineAudioContext(1, 1, 11025);
  const buf = await ctx.decodeAudioData(datos);
  const mono = new Float32Array(buf.length);
  for (let c = 0; c < buf.numberOfChannels; c++) {
    const d = buf.getChannelData(c);
    for (let i = 0; i < d.length; i++) mono[i] += d[i] / buf.numberOfChannels;
  }
  return armarPicos(mono, buf.sampleRate, buf.duration);
}

function ponerFuente(url) {
  audio.src = url;
  audio.load();
}

function cargarAudio() {
  const archivo = borrador?.audio || "";
  if (borrador?.nombre !== lineaDelAudio) {         // otra línea: la anterior deja de sonar
    if (!audio.paused) audio.pause();
    lineaDelAudio = borrador?.nombre ?? null;
  }
  if (archivo === archivoCargado) return;
  if (!audio.paused) audio.pause();
  archivoCargado = archivo;
  picos = cachePicos.get(archivo) || null;
  if (!archivo) { estadoAudio = ""; audio.removeAttribute("src"); audio.load(); sucio = true; pintarCabecera(); return; }
  estadoAudio = "cargando";
  if (cacheBlob.has(archivo) && picos) { ponerFuente(cacheBlob.get(archivo)); return; }
  fetch(`/linea/cancion/${encodeURIComponent(archivo)}`)
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.blob(); })
    .then(async (blob) => {
      const url = URL.createObjectURL(blob);
      cacheBlob.set(archivo, url);
      const p = cachePicos.get(archivo) || await decodificar(await blob.arrayBuffer());
      cachePicos.set(archivo, p);
      if (archivoCargado !== archivo) return;
      picos = p;
      ponerFuente(url);
      verTodo();
    })
    .catch(() => { if (archivoCargado === archivo) { estadoAudio = "error"; pintarCabecera(); sucio = true; } });
  pintarCabecera();
}

audio.addEventListener("loadedmetadata", () => {
  estadoAudio = "listo";
  if (borrador && Math.abs((borrador.duracion || 0) - audio.duration) > 0.5 && Number.isFinite(audio.duration)) {
    borrador.duracion = redondear(audio.duration);
    guardar();
  }
  pintarCabecera();
  sucio = true;
});
audio.addEventListener("error", () => { if (audio.getAttribute("src")) { estadoAudio = "error"; pintarCabecera(); } });

// ------------------------------------------------- detectar BPM y primer golpe
// El análisis (web/linea-bpm.js) corre en un Worker sobre el mismo audio de la onda. Propone;
// el operador acepta (o elige la mitad / el doble) y recién ahí cambia la grilla.

let detector = null, idDetector = 0;
let detectando = null;            // { archivo, avance } mientras analiza
let propuesta = null;             // { archivo, bpm, primer, confianza, base }
const cacheBpm = new Map();       // archivo → resultado

function analizarBpm(mono, sr, avance) {
  if (!detector) detector = new Worker("/web/linea-bpm.js");
  const id = ++idDetector;
  return new Promise((ok, mal) => {
    const oir = (ev) => {
      if (ev.data.id !== id) return;
      if (ev.data.tipo === "avance") { if (avance) avance(ev.data.valor); return; }
      detector.removeEventListener("message", oir);
      if (ev.data.tipo === "listo") ok(ev.data.resultado); else mal(new Error(ev.data.texto));
    };
    detector.addEventListener("message", oir);
    detector.postMessage({ id, mono, sr });
  });
}

function pintarDetectar() {
  const b = $("li-detectar");
  b.disabled = !borrador || !picos || !!detectando;
  b.textContent = detectando ? `♪ Analizando… ${detectando.avance} %` : "♪ Detectar BPM";
}

async function detectarBpm() {
  if (!borrador) return;
  if (!picos) { C.avisar(borrador.audio ? "Esperá a que termine de leer la canción" : "Primero cargá la canción"); return; }
  if (detectando) return;
  const archivo = archivoCargado;
  if (cacheBpm.has(archivo)) { mostrarPropuesta(archivo, cacheBpm.get(archivo)); return; }
  detectando = { archivo, avance: 0 };
  pintarDetectar();
  try {
    const r = await analizarBpm(picos.mono, picos.sr, (v) => { if (detectando) { detectando.avance = v; pintarDetectar(); } });
    if (!r) { C.avisar("No se encontraron golpes claros en la canción: marcá el BPM con TAP"); return; }
    cacheBpm.set(archivo, r);
    if (archivoCargado === archivo) mostrarPropuesta(archivo, r);
  } catch (err) {
    C.avisar(`No se pudo analizar la canción: ${err.message || err}`);
  } finally {
    detectando = null;
    pintarDetectar();
  }
}

function mostrarPropuesta(archivo, r) {
  propuesta = { archivo, ...r, base: r.bpm };
  pintarPropuesta();
  sucio = true;
}

function pintarPropuesta() {
  const caja = $("li-propuesta");
  if (!propuesta || propuesta.archivo !== archivoCargado || !borrador) { caja.hidden = true; caja.innerHTML = ""; return; }
  const p = propuesta, conf = Math.round(p.confianza * 100);
  const nivel = p.confianza >= 0.6 ? "alta" : p.confianza >= 0.3 ? "media" : "baja";
  const opciones = [[p.base / 2, "½"], [p.base, "×1"], [p.base * 2, "×2"]].filter(([b]) => b >= 40 && b <= 220);
  caja.hidden = false;
  caja.innerHTML = `
    <span class="rotulo">Detectado</span>
    <b class="li-prop-bpm">${p.bpm.toFixed(2)} BPM</b>
    <span>primer golpe <b>${mmss(p.primer)}</b></span>
    <span class="li-conf ${nivel}" title="Qué tan claros son los golpes de la canción">confianza ${conf} %${nivel === "baja" ? " · revisalo con TAP" : ""}</span>
    <div class="segmentos chicos" title="Si se escucha al doble o a la mitad">${opciones.map(([b, t]) =>
      `<button type="button" data-bpm="${b}" class="${Math.abs(b - p.bpm) < 0.001 ? "activo" : ""}">${t} ${(Math.round(b * 100) / 100)}</button>`).join("")}</div>
    <span class="ayuda">La grilla propuesta se ve en celeste sobre la onda.</span>
    <button class="tecla li-aceptar" data-a="aceptar">✓ Usar este BPM</button>
    <button class="tecla" data-a="descartar">Descartar</button>`;
  caja.querySelectorAll("[data-bpm]").forEach((b) => b.onclick = () => { p.bpm = Math.round(Number(b.dataset.bpm) * 100) / 100; pintarPropuesta(); sucio = true; });
  caja.querySelector("[data-a=aceptar]").onclick = aceptarPropuesta;
  caja.querySelector("[data-a=descartar]").onclick = () => { propuesta = null; pintarPropuesta(); sucio = true; };
}

function aceptarPropuesta() {
  if (!propuesta || !borrador) return;
  const p = propuesta, largo = 60 / p.bpm * (borrador.compas || 4);
  let primer = p.primer;
  while (primer > 60) primer -= largo;              // el primer golpe se guarda dentro del primer minuto
  borrador.bpm = p.bpm;
  borrador.desfase = redondear(Math.max(0, primer));
  borrador.grilla = true;                           // para verla y que los eventos caigan en los golpes
  propuesta = null;
  pintarPropuesta();
  cambiarGrilla("grilla", true);
  pintarCabecera();
  C.avisar("");
}

/** Pista de clicks (o con algo de «música») a un BPM conocido, para probar el detector. */
function pistaDePrueba(bpm, primer = 0.5, segundos = 90, musica = false, sr = 11025) {
  const n = Math.round(segundos * sr), d = new Float32Array(n), periodo = 60 / bpm;
  let semilla = 12345;
  const azar = () => { semilla = (semilla * 1103515245 + 12345) & 0x7fffffff; return semilla / 0x7fffffff * 2 - 1; };
  for (let k = 0, t = primer; t < segundos; k++, t = primer + k * periodo) {
    const i0 = Math.round(t * sr);
    const largo = Math.round(sr * (musica ? 0.15 : 0.012));
    for (let j = 0; j < largo && i0 + j < n; j++) {
      const s = j / sr;
      d[i0 + j] += musica
        ? Math.sin(2 * Math.PI * (50 + 90 * Math.exp(-s * 35)) * s) * Math.exp(-s * 16) * 0.8      // bombo
        : Math.sin(2 * Math.PI * 1000 * s) * Math.exp(-s / 0.002) * 0.8;                          // click
    }
    if (musica) {                                    // contratiempo de platillo y un acorde de fondo
      const i1 = Math.round((t + periodo / 2) * sr);
      for (let j = 0; j < sr * 0.04 && i1 + j < n; j++) d[i1 + j] += azar() * Math.exp(-j / sr / 0.01) * 0.3;
    }
  }
  if (musica) for (let i = 0; i < n; i++) d[i] += 0.08 * Math.sin(2 * Math.PI * 220 * i / sr) + 0.02 * azar();
  return d;
}

/** Prueba del detector con audio sintético: en la consola del navegador,
 *  await ControlDMX.lineaBpm.probar(123.4, 0.37, 90). Devuelve el error en BPM y en el golpe. */
async function probarDetector(bpm = 123.4, primer = 0.37, segundos = 90, musica = false) {
  const sr = 11025, t0 = performance.now();
  const r = await analizarBpm(pistaDePrueba(bpm, primer, segundos, musica, sr), sr);
  if (!r) return { bpm, detectado: null };
  const periodo = 60 / bpm;
  let dif = ((r.primer - primer) % periodo + periodo) % periodo;
  if (dif > periodo / 2) dif -= periodo;
  return { bpm, detectado: r.bpm, error: Math.round(Math.abs(r.bpm - bpm) * 1000) / 1000,
           primer, primerDetectado: r.primer, errorGolpe: Math.round(Math.abs(dif) * 1000) / 1000,
           confianza: r.confianza, ms: Math.round(performance.now() - t0) };
}
C.lineaBpm = { probar: probarDetector, pista: pistaDePrueba, analizar: analizarBpm };

// ------------------------------------------------------- subir una canción

$("li-archivo").addEventListener("change", async () => {
  const f = $("li-archivo").files[0];
  $("li-archivo").value = "";
  if (!f) return;
  if (!borrador) { C.avisar("Creá primero una línea de tiempo"); return; }
  const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
  if (!EXTENSIONES.includes(ext)) { C.avisar("Formato no soportado: usá mp3, wav, ogg, m4a o flac"); return; }
  if (f.size > MAX_AUDIO) { C.avisar(`«${f.name}» pesa ${(f.size / 1048576).toFixed(0)} MB: el máximo es 40 MB`); return; }
  const linea = borrador.nombre;
  $("li-cancion").innerHTML = `<span class="rotulo">Leyendo «${esc(f.name)}»…</span>`;
  let p;
  try {
    p = await decodificar(await f.arrayBuffer());
  } catch {
    C.avisar(`No se pudo leer «${f.name}»: ¿es un archivo de audio?`);
    pintarCabecera();
    return;
  }
  const xhr = new XMLHttpRequest();
  xhr.open("POST", `/linea/cancion?linea=${encodeURIComponent(linea)}&archivo=${encodeURIComponent(f.name)}&duracion=${p.duracion.toFixed(3)}`);
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.upload.onprogress = (ev) => {
    if (ev.lengthComputable) $("li-cancion").innerHTML = `<span class="rotulo">Subiendo «${esc(f.name)}»… ${Math.round(ev.loaded / ev.total * 100)} %</span>`;
  };
  xhr.onload = () => {
    let r = {};
    try { r = JSON.parse(xhr.responseText); } catch { /* respuesta rara */ }
    if (xhr.status !== 200) { C.avisar(r.error || `No se pudo subir la canción (${xhr.status})`); pintarCabecera(); return; }
    cachePicos.set(r.archivo, p);                  // ya está decodificada: no se baja de nuevo
    if (!cacheBlob.has(r.archivo)) cacheBlob.set(r.archivo, URL.createObjectURL(f));
    C.avisar("");
  };
  xhr.onerror = () => { C.avisar("No se pudo subir la canción: ¿se cerró la consola?"); pintarCabecera(); };
  xhr.send(f);
});

// ------------------------------------------------------------- reloj → consola

let ultimoEnviado = -1, ultimoEnvioMs = 0, saltoPendiente = false, propioHasta = 0;

/** ¿Hay un evento (o el fin de un flash) entre «desde» (sin incluir) y «hasta»? */
function cruzaAlgo(desde, hasta) {
  if (!borrador || hasta <= desde) return false;
  return borrador.eventos.some((e) => (e.t > desde && e.t <= hasta)
    || (e.accion === "flash" && e.t + e.duracion > desde && e.t + e.duracion <= hasta));
}

function enviarTiempo(reproduciendo) {
  if (!borrador || lineaDelAudio !== borrador.nombre) return;
  const t = audio.currentTime;
  // lo que dispare esta línea no se graba como si lo hubiera tocado el operador
  if (saltoPendiente || t < ultimoEnviado || cruzaAlgo(ultimoEnviado, t)) propioHasta = performance.now() + 500;
  C.enviar({ tipo: "linea_tiempo", nombre: borrador.nombre, t: redondear(t), reproduciendo, salto: saltoPendiente });
  saltoPendiente = false;
  ultimoEnviado = t;
  ultimoEnvioMs = performance.now();
}

function tic() {
  if (!sonando()) return;
  const t = audio.currentTime;
  if (saltoPendiente || cruzaAlgo(ultimoEnviado, t) || performance.now() - ultimoEnvioMs > 200) enviarTiempo(true);
}
const relojWorker = new Worker(URL.createObjectURL(new Blob(["setInterval(() => postMessage(0), 15);"], { type: "text/javascript" })));
relojWorker.onmessage = tic;

audio.addEventListener("play", () => {
  vista.seguir = true;
  ultimoEnviado = audio.currentTime;
  propioHasta = performance.now() + 500;          // al arrancar la consola puede armar el estado de ahí
  enviarTiempo(true);
  pintarTransporte();
});
audio.addEventListener("pause", () => {
  if (cruzaAlgo(ultimoEnviado, audio.currentTime) && !saltoPendiente) enviarTiempo(true);  // lo que faltó
  saltoPendiente = false;
  enviarTiempo(false);
  soltarGrabacion();
  pintarTransporte();
});

function irA(t) {
  t = Math.max(0, Math.min(duracion(), t));
  cursor = t;
  if (audioListo()) {
    audio.currentTime = t;
    if (sonando()) saltoPendiente = true;          // el próximo aviso es un salto
  }
  vista.seguir = true;
  mostrarCursor(t);
  sucio = true;
}

function mostrarCursor(t) {
  const span = (ancho() - G) / vista.escala;
  if (t < vista.inicio || t > vista.inicio + span) { vista.inicio = t - span * 0.1; limitarVista(); }
}

function playPausa() {
  if (!audioListo()) return;
  if (audio.paused) audio.play().catch(() => C.avisar("El navegador no dejó reproducir: tocá ▶ de nuevo"));
  else audio.pause();
}

// --------------------------------------------------------------- grabar en vivo
// Mientras suena y está «Grabar en vivo», lo que el operador toca queda marcado en ese
// instante: GO de las cues, escenas, ejecutores y blackout. Se mira el estado que manda la
// consola, así sirve igual con el teclado, el mouse, el MIDI o el celular.

const previo = { cue: undefined, escena: undefined, blackout: undefined, bpm: undefined, ejec: new Map() };
let cueHasta = 0;                                 // lo que cambia por una cue no se graba aparte
const flashesGrabando = new Map();               // ejecutor en flash apretado → su evento

function grabar(datos) {
  if (!grabando || !sonando() || !borrador) return null;
  if (borrador.eventos.length >= 2000) { C.avisar("La línea llegó a 2000 eventos"); return null; }
  const e = { id: nuevoId(), t: ajustar(audio.currentTime), ...datos };
  borrador.eventos.push(e);
  ordenar();
  brillos.set(e.id, performance.now());
  guardarPronto();
  pintarLista();
  sucio = true;
  return e;
}
function soltarGrabacion() { flashesGrabando.clear(); }

function vigilarCues(c) {
  if (!c) return;
  const clave = c.actual >= 0 && c.cues[c.actual] ? `${c.activa}\u0001${c.cues[c.actual].numero}` : null;
  if (clave && clave !== previo.cue && previo.cue !== undefined && performance.now() > propioHasta) {
    grabar({ tipo: "cue", lista: c.activa, cue: c.cues[c.actual].numero });
    cueHasta = performance.now() + 400;
  }
  previo.cue = clave;
}
function vigilarEscena(e) {
  if (!e) return;
  const activa = e.activa ?? null;
  if (activa !== previo.escena && previo.escena !== undefined && performance.now() > Math.max(propioHasta, cueHasta))
    grabar({ tipo: "escena", escena: activa ?? APAGAR });
  previo.escena = activa;
}
// BPM: el TAP de Escenas cambia el BPM en cada toque; los cambios seguidos (menos de 2,5 s entre
// uno y otro) corrigen el mismo evento en vez de llenar la línea. El BPM automático (micrófono)
// se mueve solo todo el tiempo: eso no se graba.
let bpmGrabado = null;                            // { e, cuando } el último evento de BPM grabado
function vigilarBpm(e) {
  if (!e || typeof e.bpm !== "number") return;
  const bpm = Math.round(e.bpm * 10) / 10, antes = previo.bpm;
  previo.bpm = bpm;
  if (antes === undefined || Math.abs(bpm - antes) < 0.05 || e.bpm_auto) return;
  const ahoraMs = performance.now();
  if (ahoraMs <= Math.max(propioHasta, cueHasta) || bpm < 40 || bpm > 220) return;
  if (bpmGrabado && ahoraMs - bpmGrabado.cuando < 2500 && evento(bpmGrabado.e.id) && grabando && sonando()) {
    bpmGrabado.e.bpm = bpm;
    bpmGrabado.cuando = ahoraMs;
    brillos.set(bpmGrabado.e.id, ahoraMs);
    guardarPronto(); pintarLista(); sucio = true;
    return;
  }
  const ev = grabar({ tipo: "bpm", bpm });
  bpmGrabado = ev ? { e: ev, cuando: ahoraMs } : null;
}

function vigilarEjecutores(lista) {
  const libre = performance.now() > Math.max(propioHasta, cueHasta);
  for (const x of lista || []) {
    const antes = previo.ejec.get(x.numero);
    previo.ejec.set(x.numero, !!x.activo);
    if (antes === undefined || antes === !!x.activo || !libre || x.tipo === "escena" || x.tipo === "vacio") continue;
    if (x.activo) {
      const e = grabar({ tipo: "ejecutor", numero: x.numero, accion: "on" });
      if (e && x.modo === "flash") flashesGrabando.set(x.numero, e);
    } else if (flashesGrabando.has(x.numero)) {      // se soltó un flash: un solo evento con su duración
      const e = flashesGrabando.get(x.numero);
      flashesGrabando.delete(x.numero);
      e.accion = "flash";
      e.duracion = Math.max(0.05, Math.min(30, Math.round((audio.currentTime - e.t) * 100) / 100));
      guardarPronto(); pintarLista(); sucio = true;
    } else {
      grabar({ tipo: "ejecutor", numero: x.numero, accion: "off" });
    }
  }
}
function vigilarBlackout(valor) {
  if (valor === undefined) return;
  if (valor !== previo.blackout && previo.blackout !== undefined && performance.now() > propioHasta)
    grabar({ tipo: "blackout", valor });
  previo.blackout = valor;
}

// ------------------------------------------------------------------- eventos

function plantillaPara(tipo, base = {}) {
  const listas = listasDeCues();
  const propias = escenas.propias || [], auto = escenas.lista || [];
  const d = {
    cue: { lista: listas.includes(cs.activa) ? cs.activa : (listas[0] || ""), cue: "" },
    escena: { escena: propias[0]?.nombre || auto[0]?.nombre || APAGAR, fundido: null },
    ejecutor: { numero: 1, accion: "on", duracion: 0.5 },
    blackout: { valor: true },
    bpm: { bpm: borrador?.bpm || 120 },
  }[tipo];
  return { ...d, ...Object.fromEntries(Object.entries(base).filter(([k, v]) => k in d && v !== undefined)) };
}

/** La plantilla siempre con datos que existen (listas de cues y escenas cambian). */
function normalizarPlantilla() {
  Object.assign(plantilla, plantillaPara(plantilla.tipo, plantilla));
  if (plantilla.tipo === "cue" && !listasDeCues().includes(plantilla.lista)) {
    plantilla.lista = plantillaPara("cue").lista;
    plantilla.cue = "";
  }
  if (plantilla.tipo === "cue" && plantilla.cue && !cuesDe(plantilla.lista).some((c) => c.numero === plantilla.cue)) plantilla.cue = "";
}

/** Evento nuevo en «t» según la plantilla. Una cue «siguiente» sigue a la última cue de antes. */
function nuevoEvento(t, tipo = plantilla.tipo) {
  normalizarPlantilla();
  const base = tipo === plantilla.tipo ? plantilla : plantillaPara(tipo);
  const e = { id: nuevoId(), t, tipo, ...plantillaPara(tipo, base) };
  if (base.nota) e.nota = base.nota;
  if (tipo === "cue") {
    if (!e.lista) { C.avisar("Primero armá una lista de cues en la pestaña Cues"); return null; }
    if (!e.cue) {
      const cues = cuesDe(e.lista);
      const antes = borrador.eventos.filter((x) => x.tipo === "cue" && x.lista === e.lista && x.t <= t);
      const ultima = antes.length ? cues.findIndex((c) => c.numero === antes[antes.length - 1].cue) : -1;
      const sig = cues[ultima + 1] || cues[cues.length - 1];
      if (!sig) { C.avisar(`La lista «${e.lista}» no tiene cues`); return null; }
      e.cue = sig.numero;
    }
  }
  return e;
}

function agregar(t, tipo, elegir = true) {
  if (!borrador) return;
  if (borrador.eventos.length >= 2000) { C.avisar("La línea llegó a 2000 eventos"); return; }
  const e = nuevoEvento(ajustar(t), tipo);
  if (!e) return;
  borrador.eventos.push(e);
  ordenar();
  brillos.set(e.id, performance.now());
  if (elegir) elegirEvento(e.id); else { pintarLista(); sucio = true; }
  guardar();
}

function marcar() {
  if (!borrador) return;
  agregar(ahora(), plantilla.tipo, !sonando());
}

function borrarElegido() {
  if (!elegido || !borrador) return;
  const i = borrador.eventos.findIndex((e) => e.id === elegido);
  if (i < 0) return;
  borrador.eventos.splice(i, 1);
  const sig = borrador.eventos[i] || borrador.eventos[i - 1];
  elegirEvento(sig ? sig.id : null);
  guardar();
}

function elegirEvento(id) {
  elegido = id;
  pintarEditor();
  pintarLista();
  sucio = true;
}

// --------------------------------------------------------------- editor del evento

function opcionesEscena(elegida) {
  const auto = escenas.lista || [], propias = escenas.propias || [];
  const existe = elegida === APAGAR || auto.some((x) => x.nombre === elegida) || propias.some((x) => x.nombre === elegida);
  const op = (v, t) => `<option value="${esc(v)}" ${v === elegida ? "selected" : ""}>${esc(t)}</option>`;
  const grupo = (titulo, lista) => lista.length ? `<optgroup label="${esc(titulo)}">${lista.map((x) => op(x.nombre, x.nombre)).join("")}</optgroup>` : "";
  return op(APAGAR, "Apagar escena (a negro)") + (existe ? "" : op(elegida, `⚠ ${elegida} (no existe)`))
    + grupo("Mis escenas", propias) + ["Tranqui", "Rápida", "Bailable"].map((g) => grupo(g, auto.filter((x) => x.energia === g))).join("");
}

function camposDe(e, nuevo) {
  const seg = (k, opciones) => `<div class="segmentos chicos" data-seg="${k}">${opciones.map(([v, t]) =>
    `<button type="button" data-v="${esc(v)}" class="${String(e[k]) === String(v) ? "activo" : ""}">${esc(t)}</button>`).join("")}</div>`;
  if (e.tipo === "cue") {
    const listas = listasDeCues();
    const cues = cuesDe(e.lista);
    const existe = !e.cue || cues.some((c) => c.numero === e.cue);
    return `<label class="campo">Lista de cues<select data-k="lista">${listas.length
        ? listas.map((l) => `<option ${l === e.lista ? "selected" : ""}>${esc(l)}</option>`).join("")
        : `<option value="">No hay listas (pestaña Cues)</option>`}</select></label>
      <label class="campo">Cue<select data-k="cue">
        ${nuevo ? `<option value="" ${!e.cue ? "selected" : ""}>La siguiente (automática)</option>` : ""}
        ${existe ? "" : `<option value="${esc(e.cue)}" selected>⚠ ${esc(e.cue)} (no existe)</option>`}
        ${cues.map((c) => `<option value="${esc(c.numero)}" ${c.numero === e.cue ? "selected" : ""}>${esc(c.numero)} · ${esc(c.nombre || "Sin nombre")}</option>`).join("")}
      </select></label>`;
  }
  if (e.tipo === "escena") {
    return `<label class="campo">Escena<select data-k="escena">${opcionesEscena(e.escena)}</select></label>
      <label class="campo" title="Vacío = el fundido general de Escenas">Fundido s<input data-k="fundido" type="number" min="0" max="60" step="0.1" value="${e.fundido ?? ""}" placeholder="General"></label>`;
  }
  if (e.tipo === "ejecutor") {
    const cantidad = Math.max(8, ejecutores.length);
    return `<label class="campo">Ejecutor<select data-k="numero">${Array.from({ length: cantidad }, (_, k) =>
        `<option value="${k + 1}" ${k + 1 === Number(e.numero) ? "selected" : ""}>${esc(nombreEjecutor(k + 1))}</option>`).join("")}</select></label>
      <div class="campo">Acción${seg("accion", [["on", "▲ Prender"], ["off", "▼ Apagar"], ["flash", "⚡ Flash"]])}</div>
      ${e.accion === "flash" ? `<label class="campo">Dura s<input data-k="duracion" type="number" min="0.05" max="30" step="0.05" value="${e.duracion ?? 0.5}"></label>` : ""}`;
  }
  if (e.tipo === "blackout") return `<div class="campo">Blackout${seg("valor", [["true", "Prender"], ["false", "Soltar"]])}</div>`;
  if (e.tipo === "bpm") return `<label class="campo">BPM<input data-k="bpm" type="number" min="40" max="220" step="0.5" value="${e.bpm ?? 120}"></label>`;
  return "";
}

function pintarEditor() {
  const caja = $("li-evento");
  if (!borrador) { caja.innerHTML = ""; return; }
  const e = elegido ? evento(elegido) : null;
  const nuevo = !e;
  if (nuevo) normalizarPlantilla();
  const d = e || plantilla;
  caja.innerHTML = `
    <header><h3>${nuevo ? "Evento nuevo" : "Evento elegido"}</h3>
      ${nuevo ? `<span class="rotulo">se marca en el cursor con <kbd>M</kbd></span>` : `<button class="tecla chica li-cerrar" data-a="soltar" title="Dejar de elegirlo (Esc)" aria-label="Dejar de elegirlo">✕</button>`}</header>
    <div class="segmentos chicos li-tipos" data-seg="tipo">${Object.keys(NOMBRE_TIPO).map((t) =>
      `<button type="button" data-v="${t}" class="${d.tipo === t ? "activo" : ""}" style="--c:${COLOR[t]}">${NOMBRE_TIPO[t]}</button>`).join("")}</div>
    <div class="li-campos">
      ${nuevo ? "" : `<label class="campo">Tiempo<input data-k="t" value="${mmss(d.t)}" title="m:ss.mmm o segundos"></label>`}
      ${camposDe(d, nuevo)}
      <label class="campo li-nota">Nota<input data-k="nota" value="${esc(d.nota || "")}" maxlength="60" placeholder="Para acordarte (opcional)"></label>
    </div>
    <div class="li-acciones">
      ${nuevo
        ? `<button class="tecla li-marcar" data-a="marcar">+ Marcar en el cursor <kbd>M</kbd></button>`
        : `<button class="tecla" data-a="ir" title="Llevar el cursor al evento">⇥ Ir</button>
           <button class="tecla" data-a="duplicar" title="Una copia en el cursor">⧉ Copia en el cursor</button>
           <button class="tecla li-borrar-ev" data-a="borrar" title="Borrar (Supr)">✕ Borrar</button>`}
    </div>`;

  const cambiar = (k, v) => {
    const obj = e || plantilla;
    if (k === "tipo") {
      if (obj.tipo === v) return;
      for (const x of ["lista", "cue", "escena", "fundido", "numero", "accion", "duracion", "valor", "bpm"]) delete obj[x];
      Object.assign(obj, { tipo: v }, plantillaPara(v));
      if (v === "cue" && !nuevo) { const n = nuevoEvento(obj.t, "cue"); obj.cue = n ? n.cue : ""; }
      pintarEditor();
    } else if (k === "t") {
      const t = leerTiempo(v);
      if (t == null) { C.avisar("Tiempo: escribí m:ss.mmm (1:23.5) o segundos (83.5)"); pintarEditor(); return; }
      obj.t = redondear(Math.max(0, Math.min(4 * 3600, t)));
      ordenar();
    } else if (["fundido", "duracion", "bpm", "numero"].includes(k)) {
      obj[k] = v === "" ? null : Number(v);
    } else if (k === "valor") {
      obj[k] = v === "true";
    } else {
      obj[k] = v;
      if (k === "lista") { obj.cue = nuevo ? "" : (cuesDe(v)[0]?.numero || ""); pintarEditor(); }
    }
    if (k === "accion") pintarEditor();
    if (!nuevo) { guardarPronto(); pintarLista(); sucio = true; }
  };
  caja.querySelectorAll("[data-k]").forEach((campo) => campo.addEventListener("change", () => {
    cambiar(campo.dataset.k, campo.value);
    if (campo.tagName === "SELECT") campo.blur();      // que el teclado vuelva a la línea
  }));
  caja.querySelectorAll("[data-seg]").forEach((s) => s.querySelectorAll("button").forEach((b) => b.onclick = () => {
    cambiar(s.dataset.seg, b.dataset.v);
    s.querySelectorAll("button").forEach((x) => x.classList.toggle("activo", x === b));
    b.blur();
  }));
  caja.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => {
    const a = b.dataset.a;
    if (a === "marcar") marcar();
    if (a === "soltar") elegirEvento(null);
    if (a === "ir" && e) irA(e.t);
    if (a === "borrar") borrarElegido();
    if (a === "duplicar" && e) {
      const copia = { ...structuredClone(e), id: nuevoId(), t: ajustar(ahora()) };
      borrador.eventos.push(copia); ordenar(); elegirEvento(copia.id); guardar();
    }
    b.blur();
  });
}

// ---------------------------------------------------------------- lista de eventos

function pintarLista() {
  const caja = $("li-eventos");
  if (!borrador) { caja.innerHTML = ""; $("li-cuenta").textContent = ""; return; }
  $("li-cuenta").textContent = borrador.eventos.length ? `${borrador.eventos.length}` : "";
  if (!borrador.eventos.length) {
    caja.innerHTML = `<div class="cola-vacia">Sin eventos todavía. Poné el cursor donde va algo y tocá <kbd>M</kbd>,
      hacé doble clic en una pista o grabá en vivo mientras suena.</div>`;
    return;
  }
  caja.innerHTML = borrador.eventos.map((e) => `
    <button class="li-fila ${e.id === elegido ? "elegido" : ""}" data-id="${esc(e.id)}" style="--c:${COLOR[e.tipo]}">
      <span class="li-t">${mmss(e.t, 2)}</span><i></i><span class="li-que">${esc(describir(e))}</span>
      ${e.nota ? `<span class="li-nota-fila">${esc(e.nota)}</span>` : ""}
    </button>`).join("");
  caja.querySelectorAll(".li-fila").forEach((b) => b.onclick = () => { elegirEvento(b.dataset.id); irA(evento(b.dataset.id).t); b.blur(); });
  const fila = caja.querySelector(".elegido");
  if (fila) fila.scrollIntoView({ block: "nearest" });
  marcarPasados(true);
}

let ultimoPasados = -2;
function marcarPasados(forzar = false) {
  if (!borrador) return;
  const t = ahora();
  const n = borrador.eventos.filter((e) => e.t <= t + 0.0005).length;
  if (n === ultimoPasados && !forzar) return;
  ultimoPasados = n;
  $("li-eventos").querySelectorAll(".li-fila").forEach((f, i) => {
    f.classList.toggle("pasado", i < n);
    f.classList.toggle("proximo", i === n);
  });
  const prox = borrador.eventos[n], ult = borrador.eventos[n - 1];
  $("li-proximo").innerHTML = `
    <span class="rotulo">Último</span><div class="li-prox-que">${ult ? `<i style="--c:${COLOR[ult.tipo]}"></i>${esc(describir(ult))}` : "—"}</div>
    <span class="rotulo">Próximo</span><div class="li-prox-que grande">${prox ? `<i style="--c:${COLOR[prox.tipo]}"></i>${esc(describir(prox))}` : "Fin de la línea"}</div>
    <div class="li-prox-en" id="li-prox-en"></div>`;
}

function pintarCuentaRegresiva() {
  const caja = $("li-prox-en");
  if (!caja || !borrador) return;
  const t = ahora();
  const prox = borrador.eventos.find((e) => e.t > t + 0.0005);
  caja.textContent = prox ? `en ${mmss(prox.t - t, 1)}` : "";
}

// ------------------------------------------------------------------- dibujo

const cv = $("li-canvas");
const ctx = cv.getContext("2d");
let W = 0, H = 0, dpr = 1;
let ondaCache = null;             // { clave, sonada, resto } lienzos de la onda en la vista
let resumenCache = null;          // { clave, lienzo } onda de la canción entera

const ancho = () => W;
function geo() {
  const yRegla = ALTO_RESUMEN + 6, yOnda = yRegla + ALTO_REGLA;
  const hOnda = Math.max(60, H - yOnda - ALTO_PISTA * PISTAS.length - 8);
  return { yRegla, yOnda, hOnda, yPistas: yOnda + hOnda + 8 };
}
const tX = (t) => G + (t - vista.inicio) * vista.escala;
const xT = (x) => vista.inicio + (x - G) / vista.escala;

function medir() {
  const r = $("li-lienzo").getBoundingClientRect();
  if (!r.width || !r.height) return;
  dpr = window.devicePixelRatio || 1;
  W = r.width; H = r.height;
  cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  cv.style.width = `${W}px`; cv.style.height = `${H}px`;
  ondaCache = resumenCache = null;
  limitarVista();
  sucio = true;
}
new ResizeObserver(medir).observe($("li-lienzo"));

function escalaMinima() { return (W - G) / duracion(); }
function limitarVista() {
  if (W <= G) return;
  vista.escala = Math.max(escalaMinima(), Math.min(2000, vista.escala));
  const span = (W - G) / vista.escala;
  vista.inicio = Math.max(0, Math.min(Math.max(0, duracion() - span), vista.inicio));
}
function verTodo() { vista.escala = escalaMinima(); vista.inicio = 0; limitarVista(); ondaCache = resumenCache = null; sucio = true; }
function zoomEn(factor, x = G + (W - G) / 2) {
  const t = xT(x);
  vista.escala *= factor;
  limitarVista();
  vista.inicio = t - (x - G) / vista.escala;
  limitarVista();
  sucio = true;
}

/** Mínimo y máximo de las muestras entre s0 y s1 (eligiendo el nivel de picos que conviene). */
function picosEntre(s0, s1) {
  const p = picos;
  let nivel = null;
  for (const n of p.niveles) if (n.bloque <= s1 - s0) nivel = n;
  let a = 1, b = -1;
  if (!nivel) {
    const fin = Math.min(p.mono.length, Math.ceil(s1));
    for (let k = Math.max(0, Math.floor(s0)); k < fin; k++) { const v = p.mono[k]; if (v < a) a = v; if (v > b) b = v; }
  } else {
    const fin = Math.min(nivel.min.length, Math.max(Math.floor(s0 / nivel.bloque) + 1, Math.ceil(s1 / nivel.bloque)));
    for (let k = Math.max(0, Math.floor(s0 / nivel.bloque)); k < fin; k++) {
      if (nivel.min[k] < a) a = nivel.min[k];
      if (nivel.max[k] > b) b = nivel.max[k];
    }
  }
  return a > b ? [0, 0] : [a, b];
}

function lienzo(w, h) {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * dpr)); c.height = Math.max(1, Math.round(h * dpr));
  const x = c.getContext("2d");
  x.setTransform(dpr, 0, 0, dpr, 0, 0);
  return [c, x];
}

/** La onda de la vista actual en dos colores (lo que ya sonó y lo que falta). */
function onda(g) {
  const clave = `${archivoCargado}|${vista.inicio}|${vista.escala}|${W}|${H}|${dpr}`;
  if (ondaCache && ondaCache.clave === clave) return ondaCache;
  const w = W - G, h = g.hOnda, medio = h / 2;
  const columnas = Math.ceil(w * dpr);
  const lineas = [];
  for (let i = 0; i < columnas; i++) {
    const t0 = vista.inicio + i / dpr / vista.escala, t1 = t0 + 1 / dpr / vista.escala;
    if (t0 > picos.duracion) break;
    const [a, b] = picosEntre(t0 * picos.sr, t1 * picos.sr);
    lineas.push([i / dpr, a * picos.escala, b * picos.escala]);
  }
  const hacer = (arriba, abajo) => {
    const [c, x] = lienzo(w, h);
    const grad = x.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, arriba); grad.addColorStop(0.5, abajo); grad.addColorStop(1, arriba);
    x.fillStyle = grad;
    for (const [px, a, b] of lineas) {
      const y0 = medio - Math.min(1, b) * (medio - 2), y1 = medio - Math.max(-1, a) * (medio - 2);
      x.fillRect(px, y0, 1 / dpr, Math.max(1 / dpr, y1 - y0));
    }
    return c;
  };
  ondaCache = { clave, sonada: hacer("#ffb15c", "#ffe7c4"), resto: hacer("#3d4350", "#7d8597") };
  return ondaCache;
}

function resumen() {
  const clave = `${archivoCargado}|${W}|${dpr}|${duracion()}`;
  if (resumenCache && resumenCache.clave === clave) return resumenCache.lienzo;
  const w = W - G, h = ALTO_RESUMEN - 6, medio = h / 2;
  const [c, x] = lienzo(w, h);
  x.fillStyle = "#59606e";
  const dur = duracion();
  for (let i = 0; i < w; i++) {
    const t0 = i / w * dur, t1 = (i + 1) / w * dur;
    if (t0 > picos.duracion) break;
    const [a, b] = picosEntre(t0 * picos.sr, t1 * picos.sr);
    x.fillRect(i, medio - Math.min(1, b * picos.escala) * medio, 1, Math.max(1, (b - a) * picos.escala * medio));
  }
  resumenCache = { clave, lienzo: c };
  return c;
}

function pasoRegla() {
  for (const p of [0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]) if (p * vista.escala >= 70) return p;
  return 1200;
}

function chip(x, y, w, h, color, texto, elegidoEv, brillo) {
  ctx.save();
  if (brillo > 0) { ctx.shadowColor = color; ctx.shadowBlur = 18 * brillo; }
  ctx.fillStyle = elegidoEv ? color : `${color}33`;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 4);
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = elegidoEv ? "#fff" : `${color}aa`;
  ctx.lineWidth = elegidoEv ? 1.5 : 1;
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.fillRect(x, y, 3, h);
  if (w > 14) {
    ctx.beginPath(); ctx.rect(x + 6, y, w - 9, h); ctx.clip();
    ctx.fillStyle = elegidoEv ? "#0c0d10" : "#eef0f4";
    ctx.fillText(texto, x + 7, y + h / 2 + 0.5);
  }
  ctx.restore();
}

function dibujar() {
  if (!W || !H) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  ctx.font = FUENTE;
  ctx.textBaseline = "middle";
  const g = geo(), dur = duracion(), t = ahora(), fin = xT(W);
  const span = (W - G) / vista.escala;
  cajas = [];

  // resumen de la canción entera, con la ventana que se está viendo
  ctx.fillStyle = "#0a0b0e";
  ctx.fillRect(G, 0, W - G, ALTO_RESUMEN);
  if (picos) ctx.drawImage(resumen(), G, 3, W - G, ALTO_RESUMEN - 6);
  const rx = (s) => G + s / dur * (W - G);
  if (borrador) for (const e of borrador.eventos) { ctx.fillStyle = COLOR[e.tipo]; ctx.fillRect(rx(e.t), ALTO_RESUMEN - 4, 1.5, 4); }
  ctx.fillStyle = "rgba(255,255,255,.08)";
  ctx.strokeStyle = "rgba(255,255,255,.35)";
  ctx.lineWidth = 1;
  ctx.fillRect(rx(vista.inicio), 0.5, Math.max(3, rx(vista.inicio + span) - rx(vista.inicio)), ALTO_RESUMEN - 1);
  ctx.strokeRect(rx(vista.inicio) + 0.5, 0.5, Math.max(3, rx(vista.inicio + span) - rx(vista.inicio)) - 1, ALTO_RESUMEN - 1);
  ctx.fillStyle = "#ff3d7f";
  ctx.fillRect(rx(t) - 0.5, 0, 2, ALTO_RESUMEN);
  ctx.fillStyle = "#8b92a0";
  ctx.textAlign = "right";
  ctx.fillText("Canción", G - 10, ALTO_RESUMEN / 2);

  // fondos: regla, onda y pistas
  ctx.fillStyle = "#101217"; ctx.fillRect(G, g.yRegla, W - G, ALTO_REGLA);
  ctx.fillStyle = "#08090c"; ctx.fillRect(G, g.yOnda, W - G, g.hOnda);
  PISTAS.forEach((p, i) => {
    const y = g.yPistas + i * ALTO_PISTA;
    ctx.fillStyle = i % 2 ? "#121419" : "#0e1014";
    ctx.fillRect(G, y, W - G, ALTO_PISTA - 2);
    ctx.fillStyle = "#1a1d24"; ctx.fillRect(0, y, G - 4, ALTO_PISTA - 2);
    ctx.fillStyle = COLOR[p.tipos[0]]; ctx.fillRect(0, y, 3, ALTO_PISTA - 2);
    ctx.fillStyle = "#c9ced8"; ctx.textAlign = "left";
    ctx.fillText(p.nombre, 10, y + ALTO_PISTA / 2 - 1);
  });
  ctx.fillStyle = "#8b92a0"; ctx.textAlign = "right";
  ctx.fillText(borrador?.grilla ? "Compás" : "Tiempo", G - 10, g.yRegla + ALTO_REGLA / 2);
  ctx.fillText("Onda", G - 10, g.yOnda + 12);
  ctx.textAlign = "left";

  ctx.save();
  ctx.beginPath(); ctx.rect(G, g.yRegla, W - G, H - g.yRegla); ctx.clip();

  // grilla de golpes y compases
  if (borrador && borrador.grilla) {
    const b = golpe(), d = borrador.desfase || 0, div = borrador.division || 1, comp = borrador.compas || 4;
    let paso = b / div, cada = 1;                      // si la grilla queda muy apretada, se ralea
    while (paso * cada * vista.escala < 6 && cada < 4096) cada *= 2;
    const pasoComp = comp * div;
    const i0 = Math.ceil((vista.inicio - d) / paso / cada) * cada;
    for (let i = i0; d + i * paso <= fin; i += cada) {
      const tt = d + i * paso;
      if (tt < 0) continue;
      const x = Math.round(tX(tt)) + 0.5;
      const esComp = ((i % pasoComp) + pasoComp) % pasoComp === 0, esGolpe = i % div === 0;
      ctx.strokeStyle = esComp ? "rgba(255,195,122,.30)" : esGolpe ? "rgba(255,255,255,.09)" : "rgba(255,255,255,.04)";
      ctx.beginPath(); ctx.moveTo(x, g.yOnda); ctx.lineTo(x, H); ctx.stroke();
      if (esComp && i >= 0 && pasoComp * paso * vista.escala >= 26) {
        ctx.fillStyle = "#ffc37a";
        ctx.fillText(String(Math.floor(i / pasoComp) + 1), x + 3, g.yRegla + 7);
      }
    }
  }

  // grilla propuesta por «Detectar BPM» (celeste, sobre la onda) hasta que se acepte o descarte
  if (propuesta && propuesta.archivo === archivoCargado) {
    const pb = 60 / propuesta.bpm;
    let cada = 1;
    while (pb * cada * vista.escala < 5 && cada < 4096) cada *= 2;
    const k0 = Math.max(0, Math.ceil((vista.inicio - propuesta.primer) / pb / cada) * cada);
    ctx.strokeStyle = "rgba(76,195,255,.55)";
    ctx.setLineDash([4, 3]);
    for (let k = k0; propuesta.primer + k * pb <= fin; k += cada) {
      const x = Math.round(tX(propuesta.primer + k * pb)) + 0.5;
      ctx.beginPath(); ctx.moveTo(x, g.yOnda); ctx.lineTo(x, g.yOnda + g.hOnda); ctx.stroke();
    }
    ctx.setLineDash([]);
  }

  // regla de tiempo
  const p = pasoRegla(), sub = p / (p >= 1 && p !== 15 ? 5 : 2);
  ctx.strokeStyle = "rgba(255,255,255,.18)";
  const porMayor = Math.round(p / sub);
  for (let k = Math.max(0, Math.floor(vista.inicio / sub)); k * sub <= fin; k++) {
    const mayor = k % porMayor === 0;
    const s = mayor ? (k / porMayor) * p : k * sub;     // sin acumular errores de redondeo
    const x = Math.round(tX(s)) + 0.5;
    ctx.beginPath(); ctx.moveTo(x, g.yRegla + ALTO_REGLA - (mayor ? 10 : 4)); ctx.lineTo(x, g.yRegla + ALTO_REGLA); ctx.stroke();
    if (mayor) {
      ctx.fillStyle = "#8b92a0";
      ctx.fillText(p < 1 ? mmss(s, p < 0.1 ? 2 : 1) : mmss(s, 0), x + 3, g.yRegla + (borrador?.grilla ? 17 : 11));
      if (!borrador?.grilla) { ctx.strokeStyle = "rgba(255,255,255,.05)"; ctx.beginPath(); ctx.moveTo(x, g.yOnda); ctx.lineTo(x, H); ctx.stroke(); ctx.strokeStyle = "rgba(255,255,255,.18)"; }
    }
  }

  // onda
  const xc = tX(t);
  if (picos) {
    const o = onda(g);
    ctx.drawImage(o.resto, G, g.yOnda, W - G, g.hOnda);
    if (xc > G) {
      ctx.save(); ctx.beginPath(); ctx.rect(G, g.yOnda, Math.min(W, xc) - G, g.hOnda); ctx.clip();
      ctx.drawImage(o.sonada, G, g.yOnda, W - G, g.hOnda);
      ctx.restore();
    }
    const xf = tX(picos.duracion);                     // después del final de la canción
    if (xf < W) { ctx.fillStyle = "rgba(0,0,0,.45)"; ctx.fillRect(xf, g.yOnda, W - xf, g.hOnda); }
  } else {
    ctx.fillStyle = "#5b6372"; ctx.textAlign = "center";
    const msg = !borrador ? "" : !borrador.audio ? "Cargá la canción (♫ Cargar canción…) para ver la forma de onda. Los eventos se pueden marcar igual."
      : estadoAudio === "error" ? "No se encontró el archivo de la canción: cargala de nuevo" : "Leyendo la canción…";
    ctx.fillText(msg, G + (W - G) / 2, g.yOnda + g.hOnda / 2);
    ctx.textAlign = "left";
    ctx.strokeStyle = "rgba(255,255,255,.08)";
    ctx.beginPath(); ctx.moveTo(G, g.yOnda + g.hOnda / 2 + 0.5); ctx.lineTo(W, g.yOnda + g.hOnda / 2 + 0.5); ctx.stroke();
  }

  // eventos en sus pistas
  if (borrador) {
    const ahoraMs = performance.now();
    PISTAS.forEach((pista, i) => {
      const y = g.yPistas + i * ALTO_PISTA + 4, h = ALTO_PISTA - 10;
      const evs = borrador.eventos.filter((e) => pista.tipos.includes(e.tipo));
      evs.forEach((e, k) => {
        const x = tX(e.t);
        const sig = evs[k + 1] ? tX(evs[k + 1].t) : Infinity;
        if (x > W + 2 || (sig < G && x < G)) return;     // fuera de la vista
        const texto = describir(e) + (e.nota ? ` · ${e.nota}` : "");
        const largo = Math.min(Math.max(16, sig - x - 3), ctx.measureText(texto).width + 14);
        const brillo = brillos.has(e.id) ? Math.max(0, 1 - (ahoraMs - brillos.get(e.id)) / 900) : 0;
        if (e.tipo === "ejecutor" && e.accion === "flash") {
          ctx.fillStyle = `${COLOR.ejecutor}40`;
          ctx.fillRect(x, y + h - 3, Math.max(2, e.duracion * vista.escala), 3);
        }
        // mientras suena, lo que ya pasó queda más apagado: se ve de un vistazo qué viene
        const pasado = sonando() && e.t < t - 0.05 && e.id !== elegido && brillo === 0;
        if (pasado) ctx.globalAlpha = 0.45;
        chip(x, y, largo, h, COLOR[e.tipo], texto, e.id === elegido, brillo);
        ctx.globalAlpha = 1;
        cajas.push({ id: e.id, x0: x - 4, x1: x + largo, y0: y, y1: y + h });
        if (e.id === elegido) {
          ctx.strokeStyle = "rgba(255,255,255,.55)"; ctx.setLineDash([3, 3]);
          ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, g.yRegla); ctx.lineTo(Math.round(x) + 0.5, y); ctx.stroke();
          ctx.setLineDash([]);
        }
      });
    });
  }

  // mouse y cursor
  if (hover != null && hover > G && !arrastre) {
    ctx.strokeStyle = "rgba(255,255,255,.25)";
    ctx.beginPath(); ctx.moveTo(Math.round(hover) + 0.5, g.yRegla); ctx.lineTo(Math.round(hover) + 0.5, H); ctx.stroke();
    // el tiempo (y el compás) donde está el mouse, en la regla
    const th = ajustar(xT(hover));
    let rotulo = mmss(th, 2);
    if (borrador?.grilla && th >= (borrador.desfase || 0)) {
      const golpes = Math.round((th - (borrador.desfase || 0)) / golpe() * 1000) / 1000, comp = borrador.compas || 4;
      rotulo += `  ·  ${Math.floor(golpes / comp) + 1}.${Math.floor(golpes % comp) + 1}`;
    }
    const anchoR = ctx.measureText(rotulo).width + 10;
    const xr = Math.min(W - anchoR - 2, Math.max(G + 2, hover + 6));
    ctx.fillStyle = "rgba(12,13,16,.92)";
    ctx.fillRect(xr, g.yRegla + 2, anchoR, ALTO_REGLA - 4);
    ctx.fillStyle = "#eef0f4";
    ctx.fillText(rotulo, xr + 5, g.yRegla + ALTO_REGLA / 2);
  }
  if (xc >= G - 1 && xc <= W + 1) {
    ctx.fillStyle = "#ff3d7f";
    ctx.fillRect(Math.round(xc) - 1, g.yRegla, 2, H - g.yRegla);
    ctx.beginPath(); ctx.moveTo(xc - 6, g.yRegla); ctx.lineTo(xc + 6, g.yRegla); ctx.lineTo(xc, g.yRegla + 8); ctx.fill();
  }
  ctx.restore();

  // separadores
  ctx.fillStyle = "#000";
  ctx.fillRect(G - 1, 0, 1, H);
}

// --------------------------------------------------------------- bucle de pantalla

let ultimoTexto = "";
function cuadro() {
  requestAnimationFrame(cuadro);
  if (C.estado.vista !== "linea") return;
  const t = ahora();
  if (sonando() && vista.seguir) {
    const span = (W - G) / vista.escala;
    if (t > vista.inicio + span * 0.92 || t < vista.inicio) { vista.inicio = t - span * 0.08; limitarVista(); }
  }
  let brillando = false;
  for (const [id, cuando] of brillos) { if (performance.now() - cuando > 900) brillos.delete(id); else brillando = true; }
  if (sucio || sonando() || brillando || arrastre) { dibujar(); sucio = false; }
  const texto = mmss(t);
  if (texto !== ultimoTexto) {
    ultimoTexto = texto;
    $("li-tiempo").textContent = texto;
    if (borrador && borrador.grilla && t >= (borrador.desfase || 0)) {
      const golpes = Math.floor((t - (borrador.desfase || 0)) / golpe() + 1e-6), comp = borrador.compas || 4;
      $("li-compas").textContent = `${Math.floor(golpes / comp) + 1}.${(golpes % comp) + 1}`;
    } else $("li-compas").textContent = "";
    marcarPasados();
    pintarCuentaRegresiva();
  }
}
requestAnimationFrame(cuadro);

// ---------------------------------------------------------------- mouse

function pos(ev) { const r = cv.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; }
function tocado(x, y) {
  for (let i = cajas.length - 1; i >= 0; i--) {
    const c = cajas[i];
    if (x >= c.x0 && x <= c.x1 && y >= c.y0 && y <= c.y1) return c.id;
  }
  return null;
}
function pistaEn(y) {
  const i = Math.floor((y - geo().yPistas) / ALTO_PISTA);
  return i >= 0 && i < PISTAS.length ? PISTAS[i] : null;
}

cv.addEventListener("pointerdown", (ev) => {
  if (!borrador || ev.button !== 0) return;
  cv.focus();
  const { x, y } = pos(ev);
  const g = geo();
  if (x < G) return;
  cv.setPointerCapture(ev.pointerId);
  if (y < g.yRegla - 2) {                                   // resumen: mover la ventana
    arrastre = { tipo: "resumen" };
    vista.seguir = false;
    moverResumen(x);
    return;
  }
  const id = y >= g.yPistas ? tocado(x, y) : null;
  if (id) {
    const e = evento(id);
    if (elegido !== id) elegirEvento(id);
    arrastre = { tipo: "evento", id, dx: x - tX(e.t), t0: e.t, movido: false };
    return;
  }
  if (y >= g.yPistas && elegido) elegirEvento(null);
  arrastre = { tipo: "cursor" };
  irA(xT(x));
});
function moverResumen(x) {
  const span = (W - G) / vista.escala;
  vista.inicio = (x - G) / (W - G) * duracion() - span / 2;
  limitarVista();
  sucio = true;
}
cv.addEventListener("pointermove", (ev) => {
  const { x, y } = pos(ev);
  hover = x;
  if (!arrastre) {
    const id = y >= geo().yPistas ? tocado(x, y) : null;
    cv.style.cursor = id ? "grab" : x > G ? "pointer" : "default";
    const e = id && evento(id);
    const titulo = e ? `${mmss(e.t)} · ${describir(e)}${e.nota ? ` · ${e.nota}` : ""}` : "";
    if (cv.title !== titulo) cv.title = titulo;
    if (!sonando()) sucio = true;
    return;
  }
  if (arrastre.tipo === "resumen") moverResumen(x);
  else if (arrastre.tipo === "cursor") irA(xT(x));
  else if (arrastre.tipo === "evento") {
    const e = evento(arrastre.id);
    if (!e) return;
    cv.style.cursor = "grabbing";
    const t = Math.max(0, Math.min(duracion(), ajustar(xT(x - arrastre.dx), ev.altKey)));
    if (t !== e.t) { e.t = t; arrastre.movido = true; sucio = true; }
    // si se arrastra hasta el borde, la vista acompaña
    if (x > W - 20) { vista.inicio += 8 / vista.escala; limitarVista(); }
    if (x < G + 20) { vista.inicio -= 8 / vista.escala; limitarVista(); }
  }
});
function terminarArrastre() {
  if (arrastre && arrastre.tipo === "evento" && arrastre.movido) {
    ordenar(); guardar(); pintarLista(); pintarEditor();
  }
  arrastre = null;
  if (pendiente) { pendiente = false; firma = ""; recibir(ls); }
  sucio = true;
}
cv.addEventListener("pointerup", terminarArrastre);
cv.addEventListener("pointercancel", terminarArrastre);
cv.addEventListener("pointerleave", () => { hover = null; sucio = true; });
cv.addEventListener("dblclick", (ev) => {
  if (!borrador) return;
  const { x, y } = pos(ev);
  if (x < G) return;
  const id = tocado(x, y);
  if (id) { $("li-evento").querySelector("select, input")?.focus(); return; }
  const pista = pistaEn(y);
  if (!pista) return;
  const tipo = pista.tipos.includes(plantilla.tipo) ? plantilla.tipo : pista.tipos[0];
  agregar(xT(x), tipo, true);
});
cv.addEventListener("wheel", (ev) => {
  ev.preventDefault();
  if (ev.ctrlKey || ev.metaKey) { zoomEn(ev.deltaY < 0 ? 1.25 : 0.8, pos(ev).x); return; }
  const d = Math.abs(ev.deltaX) > Math.abs(ev.deltaY) ? ev.deltaX : ev.deltaY;
  vista.inicio += d / vista.escala;
  vista.seguir = false;
  limitarVista();
  sucio = true;
}, { passive: false });

// ---------------------------------------------------------------- botones

$("li-play").onclick = () => { playPausa(); $("li-play").blur(); };
$("li-parar").onclick = () => { if (audioListo()) audio.pause(); irA(0); $("li-parar").blur(); };
$("li-inicio").onclick = () => { irA(0); $("li-inicio").blur(); };
$("li-grabar").onclick = () => { grabando = !grabando; soltarGrabacion(); pintarTransporte(); $("li-grabar").blur(); };
$("li-alejar").onclick = () => zoomEn(0.66);
$("li-acercar").onclick = () => zoomEn(1.5);
$("li-todo").onclick = () => verTodo();
$("li-lista").onchange = () => { C.enviar({ tipo: "linea_elegir", nombre: $("li-lista").value }); $("li-lista").blur(); };
$("li-nueva").onclick = () => {
  const nombre = $("li-nombre").value.trim();
  if (!nombre) { $("li-nombre").focus(); C.avisar("Escribí el nombre de la línea (ej.: el nombre de la canción)"); return; }
  C.enviar({ tipo: "linea_crear", nombre });
  $("li-nombre").value = "";
};
$("li-nombre").addEventListener("keydown", (ev) => { if (ev.key === "Enter") $("li-nueva").click(); });
$("li-renombrar").onclick = () => {
  const nuevo = $("li-nombre").value.trim();
  if (!nuevo) { $("li-nombre").value = borrador?.nombre || ""; $("li-nombre").focus(); C.avisar("Escribí el nombre nuevo y tocá Renombrar"); return; }
  C.enviar({ tipo: "linea_renombrar", nombre: borrador.nombre, nuevo });
  $("li-nombre").value = "";
};
$("li-borrar").onclick = () => {
  const b = $("li-borrar");
  if (!b.dataset.confirmar) {
    b.dataset.confirmar = "1"; b.textContent = "¿Seguro? Tocá de nuevo"; b.classList.add("activo");
    setTimeout(() => { delete b.dataset.confirmar; b.textContent = "Borrar línea"; b.classList.remove("activo"); }, 4000);
    return;
  }
  if (!audio.paused) audio.pause();
  C.enviar({ tipo: "linea_borrar", nombre: borrador.nombre });
};
$("li-cargar").addEventListener("click", (ev) => { if (!borrador) { ev.preventDefault(); C.avisar("Creá primero una línea de tiempo"); } });
$("li-detectar").onclick = () => { detectarBpm(); $("li-detectar").blur(); };

// ayuda
function abrirAyuda() { if (!$("li-ayuda-dialogo").open) $("li-ayuda-dialogo").showModal(); }
$("li-ayuda-abrir").onclick = () => { abrirAyuda(); $("li-ayuda-abrir").blur(); };
$("li-ayuda-cerrar").onclick = () => $("li-ayuda-dialogo").close();

// «Más»: exportar / importar una línea con su canción y limpiar canciones sin usar
const cerrarMas = () => { $("li-mas").open = false; };
document.addEventListener("pointerdown", (ev) => { if ($("li-mas").open && !$("li-mas").contains(ev.target)) cerrarMas(); });
const megas = (b) => b < 1048576 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1048576).toFixed(b < 10485760 ? 1 : 0)} MB`;

$("li-exportar").onclick = () => {
  cerrarMas();
  if (!borrador) return;
  // un enlace de descarga: el navegador guarda el .zip con el nombre de la línea
  const a = document.createElement("a");
  a.href = `/linea/exportar?linea=${encodeURIComponent(borrador.nombre)}`;
  a.download = `${borrador.nombre.replace(/[\\/:*?"<>|]+/g, "_")}.zip`;
  document.body.appendChild(a); a.click(); a.remove();
  C.avisar(`Exportando «${borrador.nombre}»${borrador.audio ? " con su canción" : ""}…`);
  setTimeout(() => C.avisar(""), 4000);
};

$("li-importar-archivo").addEventListener("change", async () => {
  const f = $("li-importar-archivo").files[0];
  $("li-importar-archivo").value = "";
  cerrarMas();
  if (!f) return;
  if (!/\.zip$/i.test(f.name)) { C.avisar("Elegí el .zip que exportó «Exportar línea»"); return; }
  C.avisar(`Importando «${f.name}»…`);
  try {
    const r = await fetch("/linea/importar", { method: "POST", body: f, headers: { "Content-Type": "application/zip" } });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { C.avisar(d.error || `No se pudo importar (${r.status})`); return; }
    C.avisar(d.avisos && d.avisos.length
      ? `Importada «${d.nombre}». Este show no tiene: ${d.avisos.join(", ")}`
      : `Importada «${d.nombre}»`);
  } catch {
    C.avisar("No se pudo importar: ¿se cerró la consola?");
  }
});

let limpiarHasta = 0;
$("li-limpiar").onclick = async () => {
  const b = $("li-limpiar");
  try {
    if (performance.now() < limpiarHasta) {        // segundo toque: confirmado
      limpiarHasta = 0;
      const r = await fetch("/linea/canciones/limpiar", { method: "POST" });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { C.avisar(d.error || `No se pudo limpiar (${r.status})`); return; }
      C.avisar(d.movidas.length ? `${d.movidas.length} canción(es) (${megas(d.bytes)}) movidas a canciones\\papelera\\ (se pueden volver a poner a mano)` :"No había canciones sin usar");
      cerrarMas();
      return;
    }
    const r = await fetch("/linea/canciones/sin-usar");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { C.avisar(d.error || `No se pudo revisar (${r.status})`); return; }
    if (!d.archivos.length) { C.avisar("No hay canciones sin usar: todas las usa alguna línea, show o versión guardada"); cerrarMas(); return; }
    limpiarHasta = performance.now() + 6000;
    b.textContent = `Mover ${d.archivos.length} (${megas(d.bytes)}) a la papelera: tocá de nuevo`;
    b.classList.add("activo");
    b.title = d.archivos.map((a) => a.archivo).join("\n");
    setTimeout(() => { b.textContent = "Limpiar canciones sin usar…"; b.classList.remove("activo"); b.title = "Mueve a canciones\\papelera\\ los audios que no usa ninguna línea, ningún otro show ni ninguna versión guardada"; }, 6000);
  } catch {
    C.avisar("No se pudo revisar la carpeta de canciones: ¿se cerró la consola?");
  }
};

// grilla
function cambiarGrilla(k, v) {
  if (!borrador) return;
  borrador[k] = v;
  ondaCache = null; sucio = true;
  guardar();
}
$("li-bpm").onchange = () => { const v = Number($("li-bpm").value); if (v >= 40 && v <= 220) cambiarGrilla("bpm", Math.round(v * 100) / 100); else pintarCabecera(); };
$("li-desfase").onchange = () => { const v = Number($("li-desfase").value); if (v >= 0 && v <= 60) cambiarGrilla("desfase", redondear(v)); else pintarCabecera(); };
$("li-compas-sel").onchange = () => { cambiarGrilla("compas", Number($("li-compas-sel").value)); $("li-compas-sel").blur(); };
$("li-division").onchange = () => { cambiarGrilla("division", Number($("li-division").value)); $("li-division").blur(); };
$("li-ajustar").onchange = () => { cambiarGrilla("grilla", $("li-ajustar").checked); $("li-ajustar").blur(); };
$("li-golpe").onclick = () => {
  // el primer golpe queda donde está el cursor, llevado al primer compás (antes de 60 s)
  const largo = golpe() * (borrador.compas || 4), t = ahora();
  cambiarGrilla("desfase", redondear(t <= 60 ? t : t % largo));
  pintarCabecera();
  $("li-golpe").blur();
};
let toques = [];
$("li-tap").onclick = () => {
  const t = ahora(), reloj = sonando() ? t : performance.now() / 1000;
  if (toques.length && reloj - toques[toques.length - 1] > 2) toques = [];
  toques.push(reloj);
  toques = toques.slice(-12);
  if (toques.length >= 4) {
    const intervalo = (toques[toques.length - 1] - toques[0]) / (toques.length - 1);
    const bpm = Math.round(60 / intervalo * 10) / 10;
    if (bpm >= 40 && bpm <= 220) {
      borrador.bpm = bpm;
      if (sonando()) {                                 // el último toque es un golpe
        const b = 60 / bpm;
        borrador.desfase = redondear(((t % b) + b) % b);
      }
      cambiarGrilla("bpm", bpm);
      pintarCabecera();
    }
  }
  $("li-tap").blur();
};

// ---------------------------------------------------------------- teclado

function escribiendo(el) {
  if (!el) return false;
  if (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
  return el.tagName === "INPUT" && !["range", "checkbox", "radio", "button", "color"].includes(el.type);
}

document.addEventListener("keydown", (ev) => {
  if (C.estado.vista !== "linea" || ev.ctrlKey || ev.metaKey || escribiendo(ev.target)) return;
  if (document.querySelector("dialog[open]")) return;
  const k = ev.key;
  const hecho = () => { ev.preventDefault(); if (ev.target instanceof HTMLElement && ev.target !== cv) ev.target.blur(); };
  if (ev.altKey && !["ArrowLeft", "ArrowRight"].includes(k)) return;
  if (k === " ") { hecho(); if (!ev.repeat) playPausa(); }
  else if (k === "m" || k === "M") { hecho(); if (!ev.repeat) marcar(); }
  else if (k === "r" || k === "R") { hecho(); $("li-grabar").click(); }
  else if (k === "Enter") { hecho(); if (!ev.repeat) C.enviar({ tipo: "cue_go" }); }
  else if (k === "Delete" || k === "Backspace") { hecho(); borrarElegido(); }
  else if (k === "Escape") { if (elegido) { hecho(); elegirEvento(null); } }
  else if (k === "Home") { hecho(); irA(0); }
  else if (k === "End") { hecho(); irA(duracion()); }
  else if (k === "+" || k === "=") { hecho(); zoomEn(1.5, tX(ahora())); }
  else if (k === "-") { hecho(); zoomEn(0.66, tX(ahora())); }
  else if (k === "0") { hecho(); verTodo(); }
  else if (k === "PageUp" || k === "PageDown" || k === "[" || k === "]") {
    hecho();
    if (!borrador || !borrador.eventos.length) return;
    const evs = borrador.eventos, atras = k === "PageUp" || k === "[";
    const i = elegido ? evs.findIndex((x) => x.id === elegido) : -1;
    let e;
    if (i >= 0) e = evs[i + (atras ? -1 : 1)];        // con uno elegido: el de al lado en la lista
    else {
      const t = ahora();
      e = atras ? [...evs].reverse().find((x) => x.t < t - 0.0005) : evs.find((x) => x.t > t + 0.0005);
    }
    if (e) { elegirEvento(e.id); irA(e.t); }
  }
  else if (k === "ArrowLeft" || k === "ArrowRight") {
    hecho();
    const signo = k === "ArrowLeft" ? -1 : 1;
    const paso = borrador?.grilla && !ev.altKey ? pasoGrilla() : (ev.shiftKey ? 1 : 0.1);
    const e = elegido && evento(elegido);
    if (e) {
      e.t = Math.max(0, borrador?.grilla && !ev.altKey ? ajustar(e.t + signo * paso) : redondear(e.t + signo * paso));
      ordenar(); guardarPronto(); pintarLista(); pintarEditor(); mostrarCursor(e.t); sucio = true;
    } else {
      irA(borrador?.grilla && !ev.altKey ? ajustar(ahora() + signo * paso) : ahora() + signo * paso);
    }
  }
});

// ---------------------------------------------------------------- del servidor

function editandoPanel() {
  const a = document.activeElement;
  return !!a && $("li-evento").contains(a) && escribiendo(a);
}

function recibir(nuevo) {
  if (!nuevo) return;
  ls = nuevo;
  const f = JSON.stringify(ls.linea);
  if (f !== firma) {
    if (arrastre || tGuardar || editandoPanel()) pendiente = true;      // no pisar lo que se está tocando
    else {
      const otra = !borrador || !ls.linea || borrador.nombre !== ls.linea.nombre;
      firma = f;
      borrador = ls.linea ? structuredClone(ls.linea) : null;
      if (elegido && !evento(elegido)) elegido = null;
      if (otra) { elegido = null; cursor = 0; }
      cargarAudio();
      if (otra) verTodo();
      pintarEditor();
      pintarLista();
    }
  }
  pintarCabecera();
  marcarPasados(true);
  sucio = true;
}

$("li-evento").addEventListener("focusout", (ev) => {
  if (pendiente && !$("li-evento").contains(ev.relatedTarget)) { pendiente = false; firma = ""; setTimeout(() => recibir(ls), 0); }
});
// lo que se guarda con demora: cuando sale, se acepta lo que diga la consola
setInterval(() => { if (pendiente && !arrastre && !tGuardar && !editandoPanel()) { pendiente = false; firma = ""; recibir(ls); } }, 500);

window.addEventListener("dmx-estado", (ev) => {
  const m = ev.detail;
  if (m.cues) { cs = m.cues; vigilarCues(m.cues); }          // primero la cue: lo que ella cambia no se graba aparte
  if (m.escenas) { escenas = m.escenas; vigilarEscena(m.escenas); vigilarBpm(m.escenas); }
  if (m.ejecutores) { ejecutores = m.ejecutores; vigilarEjecutores(m.ejecutores); }
  vigilarBlackout(m.blackout);
  recibir(m.lineas);
});
window.addEventListener("dmx-lineas", (ev) => recibir(ev.detail.lineas));
window.addEventListener("dmx-linea_vivo", (ev) => {
  const ahoraMs = performance.now();
  for (const id of ev.detail.disparados || []) brillos.set(id, ahoraMs);
  sucio = true;
});
window.addEventListener("dmx-cues", (ev) => {
  cs = ev.detail.cues;
  vigilarCues(cs);
  if (!editandoPanel()) pintarEditor();
  pintarLista();
});
window.addEventListener("dmx-escenas", (ev) => {
  const antes = JSON.stringify([escenas.lista?.map((x) => x.nombre), escenas.propias?.map((x) => x.nombre)]);
  escenas = ev.detail;
  vigilarEscena(escenas);
  vigilarBpm(escenas);
  if (JSON.stringify([escenas.lista?.map((x) => x.nombre), escenas.propias?.map((x) => x.nombre)]) !== antes && !editandoPanel()) pintarEditor();
});
window.addEventListener("dmx-ejecutores", (ev) => {
  ejecutores = ev.detail || [];
  vigilarEjecutores(ejecutores);
});
window.addEventListener("dmx-vista", (ev) => { if (ev.detail === "linea") { medir(); sucio = true; } });

// si el estado llegó antes de cargar este archivo
if (C.ultimoEstado) {
  const m = C.ultimoEstado;
  if (m.escenas) { escenas = m.escenas; previo.escena = m.escenas.activa ?? null; vigilarBpm(m.escenas); }
  if (m.ejecutores) { ejecutores = m.ejecutores; vigilarEjecutores(m.ejecutores); }
  if (m.cues) { cs = m.cues; vigilarCues(m.cues); }
  previo.blackout = m.blackout;
  recibir(m.lineas);
} else {
  pintarCabecera(); pintarEditor(); pintarLista();
}
}
