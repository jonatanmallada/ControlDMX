"use strict";
// BPM automático: escucha la música (micrófono o entrada de línea), detecta el tempo y
// cuándo cae cada golpe, y se lo manda a la consola para sincronizar las escenas.
//
// Método: energía de graves (bombo) y total cada 512 muestras → «novedad» (subidas de
// energía) → autocorrelación de los últimos 8 s para el tempo (70–190 BPM, preferencia
// suave por ~120) → peine de fase para el último golpe. Corre en un AudioWorklet, así
// sigue andando aunque la pestaña quede de fondo.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const SEGUNDOS = 8;

let ctx = null, flujo = null, nodo = null, fuentePrueba = null;
let fps = 93.75;                   // cuadros de energía por segundo (sampleRate / 512)
let nov = [];                      // novedad (onset) de los últimos SEGUNDOS
let antBajo = 0, antTotal = 0, cuadros = 0;
let historial = [];
let activo = false;
let acumE = 0, acumN = 0;          // energía acumulada para «Al ritmo»

function novedad(eBajo, eTotal) {
  const lb = Math.log(1e-9 + eBajo), lt = Math.log(1e-9 + eTotal);
  const v = Math.max(0, lb - antBajo) + 0.4 * Math.max(0, lt - antTotal);
  antBajo = lb; antTotal = lt;
  return v;
}

/** Tempo y fase a partir de la novedad. Devuelve {bpm, desde, confianza} o null. */
function estimar(senal, fps) {
  const n = senal.length;
  if (n < fps * 4) return null;
  const media = senal.reduce((s, x) => s + x, 0) / n;
  const e = senal.map((x) => Math.max(0, x - media));
  let energia = 0;
  for (const x of e) energia += x * x;
  if (energia < 1e-6) return null;
  const lagMin = Math.floor(fps * 60 / 190), lagMax = Math.ceil(fps * 60 / 70);
  const ac = new Float64Array(lagMax + 2);
  for (let L = lagMin - 1; L <= lagMax + 1; L++) {
    let s = 0;
    for (let i = L; i < n; i++) s += e[i] * e[i - L];
    ac[L] = s / (n - L);
  }
  let mejor = -1, mejorL = lagMin;
  for (let L = lagMin; L <= lagMax; L++) {
    const bpm = 60 * fps / L;
    const peso = Math.exp(-0.5 * (Math.log2(bpm / 120) / 1.0) ** 2);   // preferencia suave por ~120
    // sumar también el doble del período ayuda a elegir el tempo real y no la mitad
    const v = (ac[L] + 0.5 * (ac[Math.min(lagMax + 1, 2 * L)] || 0)) * peso;
    if (v > mejor) { mejor = v; mejorL = L; }
  }
  // afinar con una parábola entre los vecinos
  const a = ac[mejorL - 1], b = ac[mejorL], c = ac[mejorL + 1];
  const corr = (a - 2 * b + c) !== 0 ? 0.5 * (a - c) / (a - 2 * b + c) : 0;
  const L = mejorL + Math.max(-0.5, Math.min(0.5, corr));
  let bpm = 60 * fps / L;
  while (bpm < 85) bpm *= 2;
  while (bpm > 175) bpm /= 2;
  const confianza = Math.max(0, Math.min(1, b / (energia / n)));
  // fase: el desplazamiento que mejor junta los golpes (peine sobre los últimos 4 s)
  const periodo = 60 * fps / bpm;
  let mejorFase = 0, puntaje = -1;
  for (let f = 0; f < periodo; f += 0.5) {
    let s = 0;
    for (let k = 0; k < 8; k++) {
      const i = Math.round(n - 1 - f - k * periodo);
      if (i < 0) break;
      s += e[i] + 0.5 * ((e[i - 1] || 0) + (e[i + 1] || 0));
    }
    if (s > puntaje) { puntaje = s; mejorFase = f; }
  }
  return { bpm, desde: mejorFase / fps, confianza };
}

function mediana(xs) {
  const o = [...xs].sort((a, b) => a - b);
  return o[Math.floor(o.length / 2)];
}

function alCuadro([eBajo, eTotal]) {
  nov.push(novedad(eBajo, eTotal));
  if (nov.length > fps * SEGUNDOS) nov.shift();
  const nivel = Math.min(1, Math.sqrt(eTotal) * 4);
  $("bpm-nivel").style.width = `${nivel * 100}%`;
  // «Al ritmo»: RMS de la música sin recortar, unas 4 veces por segundo. Los umbrales
  // (ganancia, piso de ruido, silencio, subida, drop) los adapta el servidor
  // (controldmx/escucha.py); «nivel» queda para servidores viejos.
  acumE += eTotal;
  if (++acumN >= Math.round(fps / 4)) {
    const rms = Math.sqrt(acumE / acumN);
    C.enviar({ tipo: "ritmo_energia", rms: Number(rms.toPrecision(4)),
               nivel: Math.round(Math.min(1, rms * 4) * 1000) / 1000 });
    acumE = 0; acumN = 0;
  }
  if (++cuadros % Math.round(fps) !== 0) return;          // una estimación por segundo
  const r = estimar(nov, fps);
  if (!r) { $("bpm-estado").textContent = "Escuchando… (sin señal)"; return; }
  historial.push(r.bpm);
  if (historial.length > 6) historial.shift();
  const bpm = mediana(historial);
  // si el último difiere mucho de la mediana, la fase igual vale (el golpe es golpe)
  $("bpm-estado").textContent = `${bpm.toFixed(1)} BPM · confianza ${Math.round(r.confianza * 100)} %`;
  if (r.confianza >= 0.15 && historial.length >= 3) {
    const latencia = (ctx.baseLatency || 0) + (ctx.outputLatency || 0);
    C.enviar({ tipo: "tempo_auto", bpm: Math.round(bpm * 10) / 10, desde_golpe: r.desde + latencia, confianza: r.confianza });
  }
}

async function prender() {
  const prueba = new URLSearchParams(location.search).get("prueba_bpm");
  ctx = new AudioContext({ latencyHint: "interactive" });
  await ctx.audioWorklet.addModule("/web/tempo-procesador.js");
  fps = ctx.sampleRate / 512;
  nodo = new AudioWorkletNode(ctx, "energia-golpes");
  nodo.port.onmessage = (ev) => alCuadro(ev.data);
  if (prueba) {
    // modo de prueba: un bombo sintético al tempo pedido (para verificar sin música)
    fuentePrueba = ctx.createBufferSource();
    fuentePrueba.buffer = bomboSintetico(ctx, Number(prueba));
    fuentePrueba.loop = true;
    fuentePrueba.connect(nodo);
    fuentePrueba.start();
  } else {
    const id = $("bpm-entrada").value;
    flujo = await navigator.mediaDevices.getUserMedia({ audio: {
      deviceId: id ? { exact: id } : undefined,
      echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
    ctx.createMediaStreamSource(flujo).connect(nodo);
    listarEntradas();
  }
  nov = []; historial = []; cuadros = 0;
  activo = true;
  prendidoEn = performance.now();
  C.enviar({ tipo: "tempo_modo", auto: true });
  pintar();
}

function apagar() {
  activo = false;
  try { fuentePrueba && fuentePrueba.stop(); } catch (_) { /* ya parada */ }
  if (flujo) flujo.getTracks().forEach((t) => t.stop());
  if (ctx) ctx.close();
  ctx = flujo = nodo = fuentePrueba = null;
  C.enviar({ tipo: "tempo_modo", auto: false });
  $("bpm-estado").textContent = "";
  $("bpm-nivel").style.width = "0";
  pintar();
}

function bomboSintetico(ctx, bpm) {
  const largo = Math.round(ctx.sampleRate * 60 / bpm * 16);
  const b = ctx.createBuffer(1, largo, ctx.sampleRate);
  const d = b.getChannelData(0);
  const paso = ctx.sampleRate * 60 / bpm;
  for (let i = 0; i < largo; i++) d[i] = (Math.random() * 2 - 1) * 0.02;   // un poco de ruido
  for (let g = 0; g < 16; g++) {
    const ini = Math.round(g * paso);
    for (let j = 0; j < ctx.sampleRate * 0.12 && ini + j < largo; j++) {
      const t = j / ctx.sampleRate;
      d[ini + j] += Math.sin(2 * Math.PI * (55 + 80 * Math.exp(-t * 30)) * t) * Math.exp(-t * 18) * 0.9;
    }
  }
  return b;
}

async function listarEntradas() {
  try {
    const dispositivos = await navigator.mediaDevices.enumerateDevices();
    const sel = $("bpm-entrada"), actual = sel.value;
    sel.innerHTML = `<option value="">Micrófono / entrada por defecto</option>` + dispositivos
      .filter((d) => d.kind === "audioinput" && d.deviceId && d.deviceId !== "default")
      .map((d) => `<option value="${d.deviceId}">${(d.label || "Entrada de audio").replace(/[<>&"]/g, "")}</option>`).join("");
    sel.value = actual;
  } catch (_) { /* sin permiso todavía */ }
}

function pintar() {
  $("bpm-auto").classList.toggle("activo", activo);
  $("tap").title = activo ? "Tocar TAP apaga el BPM automático" : "";
}

$("bpm-auto").onclick = async () => {
  if (activo) { apagar(); return; }
  try {
    await prender();
  } catch (err) {
    apagar();
    $("bpm-estado").textContent = err && err.name === "NotAllowedError"
      ? "El navegador no dio permiso para el micrófono" : `No se pudo escuchar: ${err.message || err}`;
  }
};
$("bpm-entrada").addEventListener("change", async () => { if (activo) { apagar(); await prender(); } });
$("tap").addEventListener("click", () => { if (activo) apagar(); });
let prendidoEn = 0;
window.addEventListener("dmx-escenas", (ev) => {
  // si otra pantalla apagó el automático (o tocó TAP), reflejarlo; los primeros
  // segundos se ignoran porque pueden llegar estados viejos todavía en camino
  if (activo && ev.detail.bpm_auto === false && performance.now() - prendidoEn > 3000) apagar();
});
listarEntradas();

window.ControlDMX.tempo = { estimar };      // para pruebas
}
