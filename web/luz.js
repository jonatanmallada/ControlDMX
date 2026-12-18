"use strict";
// Color de las luces en la pantalla: la misma cuenta que controldmx/luz.py, al revés.
// Con los valores DMX de una luz (rojo, verde, azul, blanco, ámbar, lima, UV) da el color
// que se ve, así el 3D, el programador y las vistas previas muestran lo que da la luz real.
// También la temperatura de color (Kelvin) y el pasaje HSV del selector de color.
{
const C = window.ControlDMX;

const ATRIBUTOS = ["color.rojo", "color.verde", "color.azul", "color.blanco", "color.ambar", "color.lima", "color.uv"];
const CORTO = { "color.rojo": "rojo", "color.verde": "verde", "color.azul": "azul", "color.blanco": "blanco",
                "color.ambar": "ambar", "color.lima": "lima", "color.uv": "uv" };
// lo que se ve de cada LED a fondo (igual que EMISOR en luz.py)
const EMISOR = {
  "color.rojo": [1, 0, 0], "color.verde": [0, 1, 0], "color.azul": [0, 0, 1], "color.blanco": [1, 1, 1],
  "color.ambar": [1, 0.65, 0], "color.lima": [0.75, 1, 0], "color.uv": [0.25, 0, 0.5],
};

const recortar = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));

/** Blanco de esa temperatura (Tanner Helland), [r, g, b] 0..1 con el más alto en 1. */
function kelvin(k) {
  const t = recortar(Number(k) || 6500, 1500, 12000) / 100;
  let r, g, b;
  if (t <= 66) {
    r = 255; g = 99.4708025861 * Math.log(t) - 161.1195681661;
    b = t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307;
  } else {
    r = 329.698727446 * Math.pow(t - 60, -0.1332047592);
    g = 288.1221695283 * Math.pow(t - 60, -0.0755148492); b = 255;
  }
  const rgb = [r, g, b].map((x) => recortar(x / 255));
  const pico = Math.max(...rgb) || 1;
  return rgb.map((x) => x / pico);
}

function emisor(atributo, fisico) {
  if (atributo === "color.blanco" && fisico && fisico.blanco_k) return kelvin(fisico.blanco_k);
  return EMISOR[atributo];
}

/**
 * Color que se ve con esos canales. «leer(atributo)» devuelve 0..1 o null si la luz no
 * tiene ese canal. Devuelve { rgb: [r, g, b] (puede pasar de 1), hay: si tiene colores }.
 * La ganancia del perfil se deshace: el canal corregido da el color pedido.
 */
function visible(leer, fisico = {}) {
  const ganancia = (fisico && fisico.ganancia) || {};
  const rgb = [0, 0, 0];
  let hay = false;
  for (const a of ATRIBUTOS) {
    const v = leer(a);
    if (v === null || v === undefined) continue;
    hay = true;
    const k = Number(ganancia[CORTO[a]]) || 1;
    const e = emisor(a, fisico);
    for (let i = 0; i < 3; i++) rgb[i] += (v / k) * e[i];
  }
  return { rgb, hay };
}

/** HSV (h 0..1, s 0..1, v 0..1) → [r, g, b] 0..1. */
function hsv(h, s, v = 1) {
  const f = (n) => { const k = (n + h * 6) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); };
  return [f(5), f(3), f(1)];
}

/** [r, g, b] 0..1 → { h, s, v }. */
function aHsv([r, g, b]) {
  const v = Math.max(r, g, b), d = v - Math.min(r, g, b);
  let h = 0;
  if (d > 0) {
    if (v === r) h = ((g - b) / d) % 6; else if (v === g) h = (b - r) / d + 2; else h = (r - g) / d + 4;
    h = ((h / 6) % 1 + 1) % 1;
  }
  return { h, s: v ? d / v : 0, v };
}

const aHex = (rgb) => "#" + rgb.map((x) => Math.round(recortar(x) * 255).toString(16).padStart(2, "0")).join("");

/** Curva del dimmer del perfil (como luz.curva): nivel pedido 0..1 → nivel a mandar. */
const suave = (fisico) => ["cuadratica", "suave"].includes((fisico || {}).curva_dimmer);
const curva = (nivel, fisico) => { const n = recortar(Number(nivel) || 0); return suave(fisico) ? n * n : n; };
/** Lo contrario: valor DMX de un dimmer real → nivel pedido 0..1 (luz.nivel_de_dmx). */
const nivelDeDmx = (v, fisico) => { const x = recortar((Number(v) || 0) / 255); return suave(fisico) ? Math.sqrt(x) : x; };

/**
 * Reparte un color [r, g, b] 0..1 entre los LED que tenga la luz, con la ganancia del
 * perfil (misma cuenta que luz.mezclar, sin el UV). Lo usa el asistente de balance de
 * blanco para mostrar en la luz real una ganancia que todavía no se guardó.
 */
function mezclar(rgb, atributos, fisico = {}) {
  const tiene = new Set(atributos);
  let resto = rgb.map((x) => recortar(x));
  const salida = {};
  const hayRgb = ["color.rojo", "color.verde", "color.azul"].some((a) => tiene.has(a));
  if (!hayRgb) {
    for (const a of ["color.blanco", "color.ambar", "color.lima"]) if (tiene.has(a)) salida[a] = Math.max(...resto);
  } else {
    for (const a of ["color.blanco", "color.ambar", "color.lima"]) {
      if (!tiene.has(a)) continue;
      const e = emisor(a, fisico);
      const k = recortar(Math.min(...[0, 1, 2].filter((i) => e[i] > 0.05).map((i) => resto[i] / e[i])));
      salida[a] = k;
      resto = resto.map((x, i) => Math.max(0, x - k * e[i]));
    }
  }
  if (tiene.has("color.uv")) salida["color.uv"] = 0;
  ["color.rojo", "color.verde", "color.azul"].forEach((a, i) => { if (tiene.has(a)) salida[a] = resto[i]; });
  const g = (fisico && fisico.ganancia) || {};
  for (const a of Object.keys(salida)) salida[a] = recortar(salida[a] * (Number(g[CORTO[a]] ?? 1)));
  return salida;
}

C.luz = { ATRIBUTOS, EMISOR, kelvin, visible, hsv, aHsv, aHex, curva, nivelDeDmx, mezclar };
}
