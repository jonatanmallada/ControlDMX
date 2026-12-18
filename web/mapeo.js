"use strict";
// Asistente de mapeo: arma el perfil de una luz sin tabla de canales, probando
// canal por canal con la luz real. El borrador se guarda en el navegador para no
// perder lo hecho si se cierra la ventana.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ATRIBUTOS = [
  ["", "— sin probar —"],
  ["intensidad", "Intensidad (dimmer)"],
  ["color.rojo", "Rojo"], ["color.verde", "Verde"], ["color.azul", "Azul"], ["color.blanco", "Blanco"],
  ["color.ambar", "Ámbar"], ["color.lima", "Lima"], ["color.uv", "UV"], ["color.rueda", "Rueda de color"], ["color.macro", "Macro de color"],
  ["posicion.pan", "Pan (giro horizontal)"], ["posicion.pan_fino", "Pan fino"],
  ["posicion.tilt", "Tilt (inclinación)"], ["posicion.tilt_fino", "Tilt fino"],
  ["posicion.velocidad", "Velocidad de movimiento"],
  ["obturador", "Estrobo / obturador"],
  ["haz.gobo", "Gobo"], ["haz.prisma", "Prisma"], ["haz.foco", "Foco"], ["haz.zoom", "Zoom"],
  ["efecto.programa", "Programa automático / sonido"], ["efecto.velocidad", "Velocidad del programa"],
  ["control", "Reset / control"],
  ["otro", "Otra función"],
];
const CELDAS = ["", "Cara 1", "Cara 2"];

// Tabla candidata: perfil comunitario de QLC+ «Lixada 5LED 50W Beam Wash Double Sides RGBW»
// (misma familia: doble cara, 15/21 canales). Sin verificar con la luz: es punto de partida.
const CANDIDATA = {
  15: [
    ["posicion.pan", "Pan"], ["posicion.tilt", "Tilt"], ["otro", "Tilt giro infinito"],
    ["posicion.velocidad", "Velocidad XY"], ["intensidad", "Intensidad"], ["obturador", "Estrobo"],
    ["color.rojo", "Rojo"], ["color.verde", "Verde"], ["color.azul", "Azul"], ["color.blanco", "Blanco"],
    ["efecto.programa", "Automático / sonido"], ["otro", "Sensibilidad al sonido"],
    ["color.macro", "Macro de color"], ["efecto.velocidad", "Velocidad de la macro"], ["control", "Reset"],
  ],
  21: [
    ["posicion.pan", "Pan"], ["posicion.pan_fino", "Pan fino"], ["posicion.tilt", "Tilt"],
    ["posicion.tilt_fino", "Tilt fino"], ["otro", "Tilt giro infinito"], ["posicion.velocidad", "Velocidad XY"],
    ["intensidad", "Intensidad"], ["obturador", "Estrobo"],
    ["color.rojo", "Rojo cara 1", "Cara 1"], ["color.verde", "Verde cara 1", "Cara 1"],
    ["color.azul", "Azul cara 1", "Cara 1"], ["color.blanco", "Blanco cara 1", "Cara 1"],
    ["color.rojo", "Rojo cara 2", "Cara 2"], ["color.verde", "Verde cara 2", "Cara 2"],
    ["color.azul", "Azul cara 2", "Cara 2"], ["color.blanco", "Blanco cara 2", "Cara 2"],
    ["efecto.programa", "Automático / sonido"], ["otro", "Sensibilidad al sonido"],
    ["color.macro", "Macro de color"], ["efecto.velocidad", "Velocidad de la macro"], ["control", "Reset"],
  ],
};

let equipo = null;
let borrador = null;      // { modo: 15|21, filas: [{atributo, nombre, celda, probado}] }

const claveBorrador = () => `mapeo-${equipo.numero}`;
const guardarBorrador = () => localStorage.setItem(claveBorrador(), JSON.stringify(borrador));
const vacias = (n) => Array.from({ length: n }, () => ({ atributo: "", nombre: "", celda: "", probado: false }));

function abrir(numero) {
  equipo = C.estado.patch.find((e) => e.numero === numero);
  if (!equipo) return;
  borrador = JSON.parse(localStorage.getItem(claveBorrador()) || "null") || { modo: 15, filas: vacias(15) };
  $("mapeo-titulo").textContent = equipo.nombre;
  $("mapeo-direccion").value = (equipo.universo > 1 ? `${equipo.universo}.` : "") + String(equipo.direccion).padStart(3, "0");
  $("mapeo-modo").value = String(borrador.modo);
  $("mapeo-estado").textContent = "";
  pintar();
  $("mapeo").showModal();
}

function pintar() {
  const opciones = (sel) => ATRIBUTOS.map(([v, t]) =>
    `<option value="${v}" ${v === sel ? "selected" : ""}>${esc(t)}</option>`).join("");
  const celdas = (sel) => CELDAS.map((c) =>
    `<option value="${c}" ${c === sel ? "selected" : ""}>${c || "Toda la luz"}</option>`).join("");
  $("mapeo-filas").innerHTML = `
    <div class="mapeo-fila cabeza"><span>Canal</span><span>Probar</span><span>Función</span><span>Nombre</span><span>Parte</span><span>Probado</span></div>` +
    borrador.filas.map((f, i) => {
      const dmx = equipo.direccion + i;
      const v = C.estado.faders[(equipo.inicio ?? equipo.direccion) - 1 + i] || 0;      // faders: canal global
      return `
      <div class="mapeo-fila ${f.probado ? "hecho" : ""}" data-i="${i}">
        <span class="mapeo-canal"><b>${i + 1}</b><i>DMX ${equipo.universo > 1 ? equipo.universo + "." : ""}${dmx}</i></span>
        <span class="mapeo-prueba"><input type="range" min="0" max="255" value="${v}" aria-label="Valor del canal ${i + 1}"><output>${v}</output></span>
        <select data-k="atributo" aria-label="Función del canal ${i + 1}">${opciones(f.atributo)}</select>
        <input data-k="nombre" value="${esc(f.nombre)}" placeholder="Qué hace" aria-label="Nombre del canal ${i + 1}">
        <select data-k="celda" aria-label="Parte de la luz del canal ${i + 1}">${celdas(f.celda)}</select>
        <label class="mapeo-ok"><input type="checkbox" data-k="probado" ${f.probado ? "checked" : ""}> ✓</label>
      </div>`;
    }).join("");

  $("mapeo-filas").querySelectorAll(".mapeo-fila[data-i]").forEach((fila) => {
    const i = Number(fila.dataset.i);
    const deslizador = fila.querySelector("input[type=range]");
    deslizador.addEventListener("input", () => {
      fila.querySelector("output").textContent = deslizador.value;
      C.enviar({ tipo: "canal", canal: equipo.direccion + i, universo: equipo.universo || 1, valor: Number(deslizador.value) });
    });
    fila.querySelectorAll("[data-k]").forEach((el) => el.addEventListener("change", () => {
      borrador.filas[i][el.dataset.k] = el.type === "checkbox" ? el.checked : el.value;
      if (el.dataset.k === "atributo" && !borrador.filas[i].nombre) {
        borrador.filas[i].nombre = ATRIBUTOS.find(([v]) => v === el.value)?.[1] || "";
        fila.querySelector("[data-k=nombre]").value = borrador.filas[i].nombre;
      }
      fila.classList.toggle("hecho", borrador.filas[i].probado);
      guardarBorrador();
      contar();
    }));
  });
  contar();
}

function contar() {
  const hechos = borrador.filas.filter((f) => f.probado).length;
  $("mapeo-estado").textContent = `${hechos} de ${borrador.filas.length} canales probados`;
}

function todoACero() {
  for (let i = 0; i < borrador.filas.length; i++) C.enviar({ tipo: "canal", canal: equipo.direccion + i, universo: equipo.universo || 1, valor: 0 });
  $("mapeo-filas").querySelectorAll("input[type=range]").forEach((r) => {
    r.value = 0; r.nextElementSibling.textContent = "0";
  });
}

function guardar() {
  const faltan = borrador.filas.map((f, i) => (f.atributo ? null : i + 1)).filter(Boolean);
  if (faltan.length) {
    $("mapeo-estado").textContent = `Falta elegir la función de los canales ${faltan.join(", ")}`;
    return;
  }
  const modo = `${borrador.modo} canales`;
  const caras = borrador.filas.some((f) => f.celda);
  const perfil = {
    fabricante: "Genérico",
    modelo: "Double-Face Mini Moving Head",
    codigo: "",
    tipo: "cabeza_movil",
    fuente: `Mapeado con la luz real en ControlDMX (${new Date().toLocaleDateString("es-AR")}); punto de partida: perfil QLC+ Lixada 5LED Beam Wash Double Sides`,
    fisico: {
      forma: "doble_cara", pan_grados: 540, tilt_grados: 190,
      apertura_grados: 6, apertura_wash_grados: 25,
      estimado: ["pan_grados", "tilt_grados", "apertura_grados", "apertura_wash_grados"],
    },
    notas: [
      "Mapeado probando canal por canal con la luz; los canales sin tramos se cargaron como 0–255.",
      caras ? "Cara 1 y Cara 2: cada una con su color (modo de 21 canales)." : "En 15 canales las dos caras comparten el color.",
    ],
    modos: [{
      nombre: modo,
      canales: borrador.filas.map((f, i) => {
        const c = { n: i + 1, atributo: f.atributo, nombre: f.nombre || f.atributo };
        if (f.celda) c.celda = f.celda;
        if (f.atributo === "control") c.rangos = [
          { desde: 0, hasta: 249, nombre: "Normal", tipo: "ninguno" },
          { desde: 250, hasta: 255, nombre: "Reiniciar", tipo: "reinicio" }];
        return c;
      }),
    }],
  };
  $("mapeo-estado").textContent = "Guardando…";
  C.enviar({ tipo: "mapeo_guardar", numero: equipo.numero, clave: "generico/double-face", perfil, modo });
}

$("mapeo-modo").addEventListener("change", () => {
  const n = Number($("mapeo-modo").value);
  const filas = vacias(n);
  borrador.filas.slice(0, n).forEach((f, i) => { filas[i] = f; });
  borrador = { modo: n, filas };
  guardarBorrador();
  pintar();
});
$("mapeo-candidata").onclick = () => {
  const n = borrador.modo;
  borrador.filas = CANDIDATA[n].map(([atributo, nombre, celda = ""]) => ({ atributo, nombre, celda, probado: false }));
  guardarBorrador();
  pintar();
};
$("mapeo-cero").onclick = todoACero;
$("mapeo-guardar").onclick = guardar;
$("mapeo-cerrar").onclick = () => $("mapeo").close();

window.addEventListener("dmx-mapear", (ev) => abrir(ev.detail));
window.addEventListener("dmx-error", (ev) => {
  if ($("mapeo").open) $("mapeo-estado").textContent = ev.detail;
});
window.addEventListener("dmx-aviso", (ev) => {
  if (!$("mapeo").open) return;
  localStorage.removeItem(claveBorrador());
  $("mapeo-estado").textContent = ev.detail;
  setTimeout(() => $("mapeo").close(), 1200);
});
}
