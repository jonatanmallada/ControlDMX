"use strict";
// Detección del BPM y del primer golpe de una canción entera (pestaña Línea, botón «Detectar BPM»).
// Corre en un Worker: la página le pasa el audio en mono (el mismo que dibuja la onda, 11 kHz)
// y recibe avisos de avance y el resultado, sin trabarse.
//
// Método:
//   1. Envolvente de golpes: energía en tres bandas (graves < 150 Hz, medios, agudos > 2,5 kHz)
//      cada 64 muestras (≈ 6 ms); la «novedad» es la suma de las subidas de energía (logarítmica)
//      de cada banda: un flujo espectral simple. Se le resta la media local y se suaviza.
//   2. Tempo aproximado: autocorrelación de la envolvente entre 60 y 200 BPM, sumando también
//      los múltiplos del período (peine), y llevado a 85–170 BPM (mitades y dobles).
//   3. Tempo fino y fase: peine sobre la canción entera alrededor del aproximado (pasos de
//      0,01 BPM): el BPM y el desfase que mejor juntan los golpes de punta a punta. Sobre varios
//      minutos un error de 0,1 BPM ya corre los golpes, así que el resultado sale muy preciso.
//   4. Primer golpe: el primero de esa grilla donde la música ya suena.
//   Confianza: cuánto sobresale la mejor fase del promedio de todas (golpes claros = alta).

const SALTO = 64;                    // muestras por cuadro de la envolvente
const MAX_ANALISIS = 8 * 60;         // segundos que se miran para el tempo (un set largo no se eterniza)
const RETARDO = 0;                  // s que la envolvente llega tarde respecto del golpe (medido: 0–4 ms antes)

function envolvente(mono, sr, avance) {
  const n = Math.floor(mono.length / SALTO);
  const bandas = [new Float32Array(n), new Float32Array(n), new Float32Array(n)];
  const aB = 1 - Math.exp(-2 * Math.PI * 150 / sr), aA = 1 - Math.exp(-2 * Math.PI * 2500 / sr);
  let lpB = 0, lpA = 0, i = 0;
  for (let f = 0; f < n; f++) {
    let eb = 0, em = 0, ea = 0;
    for (let k = 0; k < SALTO; k++, i++) {
      const x = mono[i];
      lpB += aB * (x - lpB);
      lpA += aA * (x - lpA);
      const m = lpA - lpB, h = x - lpA;
      eb += lpB * lpB; em += m * m; ea += h * h;
    }
    bandas[0][f] = eb; bandas[1][f] = em; bandas[2][f] = ea;
    if ((f & 16383) === 0) avance(0.3 * f / n);
  }
  // subidas de energía (logarítmica, normalizada por la media de la banda), entre un cuadro y dos antes
  const nov = new Float32Array(n);
  const pesos = [1.0, 0.7, 0.5];
  bandas.forEach((e, b) => {
    let media = 0;
    for (let f = 0; f < n; f++) media += e[f];
    media = media / Math.max(1, n) || 1e-12;
    const c = new Float32Array(n);
    for (let f = 0; f < n; f++) c[f] = Math.log1p(20 * (e[f] + (f ? e[f - 1] : 0)) / media);
    for (let f = 2; f < n; f++) { const d = c[f] - c[f - 2]; if (d > 0) nov[f] += pesos[b] * d; }
  });
  // sin la media local (≈ 0,4 s) y suavizado (los golpes cercanos suman de a poco)
  const fps = sr / SALTO, ventana = Math.max(3, Math.round(fps * 0.4));
  const limpia = new Float32Array(n);
  let suma = 0;
  for (let f = 0; f < n; f++) {
    suma += nov[f];
    if (f >= ventana) suma -= nov[f - ventana];
    const media = suma / Math.min(f + 1, ventana);
    limpia[f] = Math.max(0, nov[Math.max(0, f - (ventana >> 1))] - media);
  }
  // el recorte de arriba corrió la señal media ventana: se vuelve a poner en su lugar
  const corrida = ventana >> 1, env = new Float32Array(n);
  for (let f = 0; f + corrida < n; f++) env[f] = limpia[f + corrida];
  const nucleo = [0.06, 0.24, 0.4, 0.24, 0.06];
  const suave = new Float32Array(n);
  for (let f = 0; f < n; f++) {
    let s = 0;
    for (let k = -2; k <= 2; k++) { const j = f + k; if (j >= 0 && j < n) s += nucleo[k + 2] * env[j]; }
    suave[f] = s;
  }
  return { env: suave, fps };
}

/** Valor de la envolvente en una posición fraccionaria (interpolación lineal). */
function en(env, x) {
  const i = Math.floor(x), f = x - i;
  if (i < 0 || i + 1 >= env.length) return 0;
  return env[i] * (1 - f) + env[i + 1] * f;
}

/** Puntaje del peine: la mejor fase para un período (en cuadros) entre «desde» y «hasta». */
function peine(env, periodo, desde, hasta, paso = 0.5) {
  let mejor = -1, fase = 0, total = 0, cuantas = 0;
  for (let p = 0; p < periodo; p += paso) {
    let s = 0, golpes = 0;
    for (let x = desde + p; x < hasta; x += periodo) { s += en(env, x); golpes++; }
    s /= Math.max(1, golpes);                         // por golpe: un BPM más alto no suma de más
    total += s; cuantas++;
    if (s > mejor) { mejor = s; fase = desde + p; }
  }
  return { puntaje: mejor, fase, media: total / Math.max(1, cuantas) };
}

function plegar(bpm) {
  while (bpm < 85) bpm *= 2;
  while (bpm > 170) bpm /= 2;
  return bpm;
}

/**
 * BPM, primer golpe (s) y confianza (0–1) de un audio mono. «avance(0..1)» informa el progreso.
 * Devuelve null si no hay golpes que medir (silencio, ruido parejo).
 */
function detectarBpm(mono, sr, avance = () => {}) {
  const { env, fps } = envolvente(mono, sr, avance);
  const n = env.length;
  if (n < fps * 4) return null;
  // dónde empieza la música (el tramo que se analiza arranca ahí)
  let pico = 0;
  for (let f = 0; f < n; f++) if (env[f] > pico) pico = env[f];
  if (pico <= 1e-9) return null;
  let inicio = 0;
  while (inicio < n && env[inicio] < pico * 0.05) inicio++;
  const fin = Math.min(n, inicio + Math.round(MAX_ANALISIS * fps));
  if (fin - inicio < fps * 4) return null;
  avance(0.35);

  // 2. autocorrelación con peine (60–200 BPM)
  const lagMin = Math.floor(fps * 60 / 200), lagMax = Math.ceil(fps * 60 / 60);
  const tope = lagMax * 4 + 2;
  const ac = new Float64Array(tope + 1);
  for (let L = lagMin; L <= tope; L++) {
    let s = 0;
    for (let i = inicio + L; i < fin; i++) s += env[i] * env[i - L];
    ac[L] = s / Math.max(1, fin - inicio - L);
    if ((L & 15) === 0) avance(0.35 + 0.25 * (L - lagMin) / (tope - lagMin));
  }
  const acEn = (x) => { const i = Math.floor(x), f = x - i; return i + 1 <= tope ? ac[i] * (1 - f) + ac[i + 1] * f : 0; };
  let mejorL = lagMin, mejorV = -1;
  for (let L = lagMin; L <= lagMax; L += 0.25) {
    let v = 0;
    for (let k = 1; k <= 4; k++) v += acEn(k * L) / k;
    if (v > mejorV) { mejorV = v; mejorL = L; }
  }
  const aproximado = plegar(60 * fps / mejorL);
  avance(0.6);

  // 3. peine fino sobre todo el tramo: primero cada 0,05 BPM (±3), después cada 0,01
  const probar = (bpm) => peine(env, 60 * fps / bpm, inicio, fin);
  let mejor = null;
  const buscar = (desde, hasta, paso, base, peso) => {
    const pasos = Math.round((hasta - desde) / paso);
    for (let k = 0; k <= pasos; k++) {
      const bpm = desde + k * paso;
      const r = probar(bpm);
      if (!mejor || r.puntaje > mejor.puntaje) mejor = { ...r, bpm };
      if ((k & 7) === 0) avance(base + peso * k / pasos);
    }
  };
  buscar(Math.max(60, aproximado - 3), Math.min(200, aproximado + 3), 0.05, 0.6, 0.3);
  const grueso = mejor.bpm;
  buscar(grueso - 0.06, grueso + 0.06, 0.01, 0.9, 0.08);
  const bpm = Math.round(mejor.bpm * 100) / 100;
  const periodo = 60 * fps / bpm;

  // fase fina (cada 0,1 cuadro) para ese BPM
  const fino = peine(env, periodo, inicio, fin, 0.1);
  const confianza = Math.max(0, Math.min(1, (fino.puntaje / Math.max(1e-12, fino.media) - 1.4) / 2.6));

  // 4. primer golpe: el primero de la grilla donde ya hay golpes de verdad
  let fase = fino.fase;
  while (fase - periodo >= 0) fase -= periodo;
  const fuerzas = [];
  for (let x = fase; x < fin; x += periodo) {
    let m = 0;
    for (let d = -2; d <= 2; d++) m = Math.max(m, en(env, x + d));
    fuerzas.push(m);
  }
  const ordenadas = [...fuerzas].sort((a, b) => a - b);
  const umbral = 0.3 * (ordenadas[Math.floor(ordenadas.length * 0.75)] || 0);
  let k = fuerzas.findIndex((v) => v >= umbral);
  if (k < 0) k = 0;
  let primer = (fase + k * periodo) / fps - RETARDO;
  if (primer < 0) primer += 60 / bpm;
  avance(1);
  return { bpm, primer: Math.round(primer * 1000) / 1000, confianza: Math.round(confianza * 100) / 100,
           aproximado: Math.round(aproximado * 10) / 10 };
}

if (typeof self !== "undefined" && typeof window === "undefined") {
  self.onmessage = (ev) => {
    const { mono, sr, id } = ev.data;
    try {
      let ultimo = -1;
      const r = detectarBpm(mono, sr, (v) => {
        const p = Math.round(v * 100);
        if (p !== ultimo) { ultimo = p; self.postMessage({ id, tipo: "avance", valor: p }); }
      });
      self.postMessage({ id, tipo: "listo", resultado: r });
    } catch (err) {
      self.postMessage({ id, tipo: "error", texto: String(err && err.message || err) });
    }
  };
}
