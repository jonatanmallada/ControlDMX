"use strict";
// Pestaña Biblioteca: crear tipos de luz nuevos y modificar los canales de los actuales
// (pedido 2026-12-18). El servidor valida el perfil y que el patch siga cerrando.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const NOMBRE_ATRIBUTO = {
  "intensidad": "Intensidad (dimmer)", "color.rojo": "Rojo", "color.verde": "Verde", "color.azul": "Azul",
  "color.blanco": "Blanco", "color.ambar": "Ámbar", "color.lima": "Lima", "color.uv": "UV", "color.rueda": "Rueda de color",
  "color.macro": "Macro de color", "posicion.pan": "Pan (giro)", "posicion.pan_fino": "Pan fino",
  "posicion.tilt": "Tilt (inclinación)", "posicion.tilt_fino": "Tilt fino", "posicion.velocidad": "Velocidad de movimiento",
  "obturador": "Estrobo / obturador", "haz.gobo": "Gobo", "haz.gobo_giro": "Giro de gobo", "haz.prisma": "Prisma",
  "haz.prisma_giro": "Giro de prisma",
  "haz.foco": "Foco", "haz.zoom": "Zoom / tamaño", "efecto.programa": "Programa automático",
  "efecto.velocidad": "Velocidad del programa", "laser.modo": "Láser: modo", "laser.patron": "Láser: figura",
  "laser.punto": "Láser: trazo/puntos", "laser.dibujo": "Láser: dibujo",
  "humo.salida": "Humo: salida", "humo.ventilador": "Humo: ventilador", "control": "Reset / control", "otro": "Otra función",
};
const NOMBRE_TIPO = { par: "PAR / foco", cabeza_movil: "Cabeza móvil", barra: "Barra LED", estrobo: "Estrobo",
                      laser: "Láser", humo: "Máquina de humo", otro: "Otro" };
// Forma en el 3D (fisico.forma; controldmx/formas.py). Vacío = la deduce el programa por el
// tipo, el nombre y los canales (gobo → spot, zoom → wash, prisma → beam…).
const FORMAS_3D = [
  ["", "Automática (según tipo, nombre y canales)"],
  ["spot", "Cabeza móvil spot (gobos)"], ["wash", "Cabeza móvil wash (haz ancho)"], ["beam", "Cabeza móvil beam (haz fino)"],
  ["doble_cara", "Cabeza de doble cara (beam + wash)"], ["doble_cabeza", "Doble cabeza (dos cubos con láser)"],
  ["escaner", "Escáner (espejo móvil)"], ["seguidor", "Cañón seguidor"],
  ["derby", "Derby (haces que barren)"], ["moonflower", "Moonflower (abanico que gira)"],
  ["bola_espejada", "Bola espejada"], ["efecto", "Efecto de varias lentes"], ["uv", "Luz negra (UV)"],
  ["estrobo", "Estrobo"], ["blinder", "Blinder (lámparas COB)"],
  ["humo", "Máquina de humo"], ["hazer", "Hazer (niebla fina)"], ["burbujas", "Máquina de burbujas"],
  ["chispas", "Chispero frío"], ["lampara", "Lámpara / dimmer"],
  ["par", "PAR"], ["barra", "Barra LED"], ["matrix", "Matrix LED"], ["laser", "Láser"],
];
const TIPOS_TRAMO = ["ninguno", "abierto", "cerrado", "estrobo", "intensidad", "programa", "manual", "posicion",
                     "fijo", "animado", "apagado", "normal", "puntos", "reinicio", "color"];
// corrección de color por tipo de luz (fisico.ganancia, controldmx/luz.py)
const LEDS_GANANCIA = [["rojo", "color.rojo", "Rojo"], ["verde", "color.verde", "Verde"], ["azul", "color.azul", "Azul"],
                       ["blanco", "color.blanco", "Blanco"], ["ambar", "color.ambar", "Ámbar"], ["lima", "color.lima", "Lima"],
                       ["uv", "color.uv", "UV"]];

let clave = null;          // perfil abierto
let perfil = null;         // copia editable (JSON crudo)
let nuevo = false;
let modoSel = 0;
let tramosAbiertos = new Set();
let cambiado = false;

const slug = (t) => String(t).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
  .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "sin-nombre";

function pintarLista() {
  $("bib-tipos").innerHTML = (C.estado.biblioteca || []).map((b) => `
    <button class="bib-tipo ${b.clave === clave ? "activo" : ""}" data-clave="${esc(b.clave)}">
      <b>${esc(`${b.fabricante} ${b.modelo}`.replace("Genérico ", ""))}</b>
      <span>${esc(NOMBRE_TIPO[b.tipo] || b.tipo)} · ${b.modos.map((m) => m.cantidad).join(" / ")} canales${b.en_uso ? " · en uso" : ""}</span>
    </button>`).join("");
  $("bib-tipos").querySelectorAll(".bib-tipo").forEach((b) => b.onclick = () => abrir(b.dataset.clave));
}

function abrir(c) {
  if (cambiado && !confirmarDescartar()) return;
  cerrarMedicion();
  clave = c; nuevo = false;
  C.enviar({ tipo: "perfil_leer", clave: c });
  $("bib-editor").innerHTML = `<div class="bib-vacio">Cargando…</div>`;
  pintarLista();
}

function confirmarDescartar() {
  return window.confirm ? true : true;   // sin diálogos del navegador: se descarta (los cambios no guardados se pierden)
}

function nuevoPerfil(base, importado = false) {
  perfil = base ? structuredClone(base) : {
    fabricante: "Genérico", modelo: "Luz nueva", codigo: "", tipo: "par", fuente: "Cargada a mano en ControlDMX",
    fisico: { apertura_grados: 25 }, notas: [],
    modos: [{ nombre: "4 canales", canales: [
      { n: 1, atributo: "intensidad", nombre: "Intensidad" }, { n: 2, atributo: "color.rojo", nombre: "Rojo" },
      { n: 3, atributo: "color.verde", nombre: "Verde" }, { n: 4, atributo: "color.azul", nombre: "Azul" }] }],
  };
  if (base && !importado) perfil.modelo = `${perfil.modelo} (copia)`;
  cerrarMedicion();
  clave = null; nuevo = true; modoSel = 0; tramosAbiertos = new Set(); cambiado = true;
  pintarLista();
  pintarEditor();
}

/** Corrección de color y dimmer (luces con LED de colores): ganancia por LED, temperatura
 * del LED blanco, cantidad de LED y diámetro para el 3D, curva del dimmer. */
function correccionColor(p) {
  const presentes = new Set(p.modos.flatMap((m) => m.canales.map((c) => c.atributo)));
  const leds = LEDS_GANANCIA.filter(([, a]) => presentes.has(a));
  if (!leds.length) return "";
  const g = p.fisico.ganancia || {};
  return `
    <section class="bib-datos campos3 bib-color">
      <h3 class="ancho">Color y dimmer <span class="rotulo">para que distintas luces den el mismo color</span></h3>
      ${leds.map(([k, , n]) => `<label class="campo">Ganancia ${n} (0–1)<input type="number" min="0.05" max="1" step="0.01"
          data-ganancia="${k}" value="${g[k] ?? 1}" title="Bajá el LED que sobra: si el blanco tira a verde, verde 0,8"></label>`).join("")}
      ${presentes.has("color.blanco") ? `<label class="campo">LED blanco (K)<input type="number" min="1500" max="12000" step="100"
          data-f="blanco_k" value="${p.fisico.blanco_k ?? ""}" placeholder="neutro" title="Temperatura del LED blanco: 3000 cálido, 6500 neutro/frío"></label>` : ""}
      <label class="campo">Curva del dimmer<select data-ft="curva_dimmer">
        <option value="lineal" ${p.fisico.curva_dimmer !== "cuadratica" ? "selected" : ""}>Lineal</option>
        <option value="cuadratica" ${p.fisico.curva_dimmer === "cuadratica" ? "selected" : ""}>Suave (cuadrática)</option></select></label>
      <label class="campo">Cantidad de LED (3D)<input type="number" min="1" max="91" data-f="cantidad_leds" value="${p.fisico.cantidad_leds ?? ""}"></label>
      <label class="campo">Diámetro de la lente (m, 3D)<input type="number" min="0.08" max="0.4" step="0.01" data-f="diametro_m" value="${p.fisico.diametro_m ?? ""}"></label>
    </section>`;
}

function marcar() {
  cambiado = true;
  const estadoG = $("bib-estado");
  if (estadoG) estadoG.textContent = "Cambios sin guardar";
}

function renumerar(modo) { modo.canales.forEach((c, i) => { c.n = i + 1; }); }

function pintarEditor() {
  const p = perfil;
  p.fisico = p.fisico || {};
  p.notas = p.notas || [];
  const modo = p.modos[modoSel] || p.modos[0];
  const atributos = (C.estado.atributos || Object.keys(NOMBRE_ATRIBUTO));
  const opcionesAtr = (sel) => atributos.map((a) =>
    `<option value="${a}" ${a === sel ? "selected" : ""}>${esc(NOMBRE_ATRIBUTO[a] || a)}</option>`).join("");
  const tipos = (C.estado.tipos || Object.keys(NOMBRE_TIPO));
  const enUso = !nuevo && (C.estado.biblioteca || []).find((b) => b.clave === clave)?.en_uso;

  $("bib-editor").innerHTML = `
    <header class="bib-cabecera">
      <div>
        <div class="rotulo">${nuevo ? "Tipo de luz nuevo" : esc(clave)}</div>
        <h2>${esc(`${p.fabricante} ${p.modelo}`.replace("Genérico ", ""))}</h2>
        ${enUso ? `<div class="bib-aviso">Está en el patch: si cambiás la cantidad de canales, la consola revisa que no se pise con otra luz.</div>` : ""}
      </div>
      <div class="bib-botones">
        ${nuevo ? "" : `<button class="tecla" id="bib-duplicar">Duplicar</button>`}
        <button class="tecla guardar" id="bib-guardar">Guardar</button>
      </div>
    </header>
    <div class="guardado" id="bib-estado">${cambiado ? "Cambios sin guardar" : ""}</div>

    <section class="bib-datos campos3">
      <label class="campo">Fabricante<input data-p="fabricante" value="${esc(p.fabricante)}"></label>
      <label class="campo">Modelo<input data-p="modelo" value="${esc(p.modelo)}"></label>
      <label class="campo">Código<input data-p="codigo" value="${esc(p.codigo || "")}"></label>
      <label class="campo">Tipo<select data-p="tipo">${tipos.map((t) =>
        `<option value="${t}" ${t === p.tipo ? "selected" : ""}>${esc(NOMBRE_TIPO[t] || t)}</option>`).join("")}</select></label>
      <label class="campo">Apertura del haz (°)<input type="number" data-f="apertura_grados" value="${p.fisico.apertura_grados ?? ""}"></label>
      <label class="campo">Giro pan (°)<input type="number" data-f="pan_grados" value="${p.fisico.pan_grados ?? ""}"></label>
      <label class="campo">Giro tilt (°)<input type="number" data-f="tilt_grados" value="${p.fisico.tilt_grados ?? ""}"></label>
      <label class="campo" title="Qué dibujo usa el escenario 3D para esta luz">Forma en el 3D<select data-ft="forma">${FORMAS_3D.map(([v, n]) =>
        `<option value="${v}" ${(p.fisico.forma || "") === v ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
      ${(p.fisico.cabezas || 0) >= 2 ? `<label class="campo" title="Cuánto sube el eje de giro de cada cabeza sobre la horizontal (0 = derechos a los costados; 30 = cuerpo con lados a 60°)">Ejes de las cabezas (° sobre la horizontal)<input type="number" min="0" max="90" data-f="angulo_ejes_grados" value="${p.fisico.angulo_ejes_grados ?? ""}"></label>` : ""}
      <label class="campo ancho">Notas (una por línea)<textarea id="bib-notas" rows="3">${esc(p.notas.join("\n"))}</textarea></label>
    </section>
    ${correccionColor(p)}

    <section class="bib-modos">
      <div class="bib-modos-barra">
        <span class="rotulo">Modos DMX</span>
        <div class="segmentos">${p.modos.map((m, i) =>
          `<button data-modo="${i}" class="${i === modoSel ? "activo" : ""}">${esc(m.nombre)} (${m.canales.length})</button>`).join("")}</div>
        <button class="tecla chica" id="bib-modo-mas">+ Modo</button>
      </div>
      <div class="bib-modo-datos">
        <label class="campo">Nombre del modo<input id="bib-modo-nombre" value="${esc(modo.nombre)}"></label>
        ${p.modos.length > 1 ? `<button class="tecla" id="bib-modo-quitar">Quitar este modo</button>` : ""}
      </div>
      <div class="bib-canales">
        <div class="bib-fila cabeza"><span>#</span><span>Función</span><span>Nombre</span><span>Parte (opcional)</span><span>Tramos</span><span></span></div>
        ${modo.canales.map((c, i) => `
          <div class="bib-fila" data-i="${i}">
            <span class="bib-n">${i + 1}</span>
            <select data-c="atributo">${opcionesAtr(c.atributo)}</select>
            <input data-c="nombre" value="${esc(c.nombre || "")}">
            <input data-c="celda" value="${esc(c.celda || "")}" placeholder="Toda la luz">
            <button class="tecla chica tramos-boton ${tramosAbiertos.has(i) ? "activo" : ""}" data-a="tramos">${(c.rangos || []).length ? `${c.rangos.length} tramos` : "0–255"}</button>
            <span class="bib-acciones">
              <button data-a="subir" aria-label="Subir">↑</button><button data-a="bajar" aria-label="Bajar">↓</button>
              <button data-a="quitar" aria-label="Quitar canal">✕</button>
            </span>
          </div>
          ${tramosAbiertos.has(i) ? `
          <div class="bib-tramos" data-i="${i}">
            ${(c.rangos || []).map((r, j) => `
              <div class="bib-tramo" data-j="${j}">
                <input type="number" min="0" max="255" data-r="desde" value="${r.desde}" aria-label="Desde">
                <span>a</span>
                <input type="number" min="0" max="255" data-r="hasta" value="${r.hasta}" aria-label="Hasta">
                <input data-r="nombre" value="${esc(r.nombre || "")}" placeholder="Qué hace" aria-label="Qué hace">
                <select data-r="tipo">${TIPOS_TRAMO.map((t) => `<option ${t === r.tipo ? "selected" : ""}>${t}</option>`).join("")}</select>
                ${r.tipo === "estrobo"
                  ? `<button data-a="medir" class="tramo-medir ${(r.hz || []).length ? "medido" : ""} ${med && med.i === i && med.j === j ? "activo" : ""}"
                       title="Medir la velocidad real con la luz">${(r.hz || []).length ? `Medido · ${r.hz.length}` : "Medir velocidad"}</button>`
                  : r.tipo === "color"
                  ? `<input type="color" data-r="color" value="${esc(r.color || "#ffffff")}" title="Color que da la luz en este tramo (macro de color; lo usa el 3D)" aria-label="Color del tramo">`
                  : "<span></span>"}
                <button data-a="quitar-tramo" aria-label="Quitar tramo">✕</button>
              </div>
              ${med && med.i === i && med.j === j ? panelMedir(c, r) : ""}`).join("")}
            <button class="tecla chica" data-a="mas-tramo">+ Tramo</button>
          </div>` : ""}`).join("")}
      </div>
      <button class="tecla" id="bib-canal-mas">+ Canal</button>
    </section>`;

  const ed = $("bib-editor");
  ed.querySelectorAll("[data-p]").forEach((el) => el.addEventListener("change", () => { p[el.dataset.p] = el.value; marcar(); }));
  ed.querySelectorAll("[data-f]").forEach((el) => el.addEventListener("change", () => {
    if (el.value === "") delete p.fisico[el.dataset.f]; else p.fisico[el.dataset.f] = Number(el.value);
    marcar();
  }));
  ed.querySelectorAll("[data-ganancia]").forEach((el) => el.addEventListener("change", () => {
    const g = { ...(p.fisico.ganancia || {}) };
    const v = Number(el.value);
    if (el.value === "" || v >= 1) delete g[el.dataset.ganancia]; else g[el.dataset.ganancia] = Math.max(0.05, v);
    if (Object.keys(g).length) p.fisico.ganancia = g; else delete p.fisico.ganancia;
    marcar();
  }));
  ed.querySelectorAll("[data-ft]").forEach((el) => el.addEventListener("change", () => {
    if (el.value === "") delete p.fisico[el.dataset.ft]; else p.fisico[el.dataset.ft] = el.value;
    marcar();
  }));
  $("bib-notas").addEventListener("change", () => {
    p.notas = $("bib-notas").value.split("\n").map((x) => x.trim()).filter(Boolean); marcar();
  });
  ed.querySelectorAll("[data-modo]").forEach((b) => b.onclick = () => { cerrarMedicion(); modoSel = Number(b.dataset.modo); tramosAbiertos = new Set(); pintarEditor(); });
  $("bib-modo-nombre").addEventListener("change", () => { modo.nombre = $("bib-modo-nombre").value.trim() || modo.nombre; marcar(); pintarEditor(); });
  $("bib-modo-mas").onclick = () => {
    p.modos.push({ nombre: `${modo.canales.length + 1} canales`, canales: structuredClone(modo.canales) });
    modoSel = p.modos.length - 1; marcar(); pintarEditor();
  };
  if ($("bib-modo-quitar")) $("bib-modo-quitar").onclick = () => { p.modos.splice(modoSel, 1); modoSel = 0; marcar(); pintarEditor(); };
  $("bib-canal-mas").onclick = () => {
    modo.canales.push({ n: modo.canales.length + 1, atributo: "otro", nombre: "Canal nuevo" }); marcar(); pintarEditor();
  };
  ed.querySelectorAll(".bib-fila[data-i]").forEach((fila) => {
    const i = Number(fila.dataset.i), c = modo.canales[i];
    fila.querySelectorAll("[data-c]").forEach((el) => el.addEventListener("change", () => {
      const k = el.dataset.c;
      if (k === "celda" && !el.value.trim()) delete c.celda; else c[k] = el.value.trim();
      if (k === "atributo" && (!c.nombre || c.nombre === "Canal nuevo")) c.nombre = NOMBRE_ATRIBUTO[c.atributo] || c.atributo;
      marcar(); if (k === "atributo") pintarEditor();
    }));
    fila.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => {
      const a = b.dataset.a;
      if (med && (a !== "tramos" || med.i === i)) cerrarMedicion();
      if (a === "tramos") { tramosAbiertos.has(i) ? tramosAbiertos.delete(i) : tramosAbiertos.add(i); pintarEditor(); return; }
      if (a === "quitar") modo.canales.splice(i, 1);
      if (a === "subir" && i > 0) [modo.canales[i - 1], modo.canales[i]] = [modo.canales[i], modo.canales[i - 1]];
      if (a === "bajar" && i < modo.canales.length - 1) [modo.canales[i + 1], modo.canales[i]] = [modo.canales[i], modo.canales[i + 1]];
      tramosAbiertos = new Set(); renumerar(modo); marcar(); pintarEditor();
    });
  });
  ed.querySelectorAll(".bib-tramos").forEach((caja) => {
    const c = modo.canales[Number(caja.dataset.i)];
    c.rangos = c.rangos || [];
    caja.querySelectorAll(".bib-tramo").forEach((t) => {
      const r = c.rangos[Number(t.dataset.j)];
      t.querySelectorAll("[data-r]").forEach((el) => el.addEventListener("change", () => {
        r[el.dataset.r] = el.type === "number" ? Number(el.value) : el.value; marcar();
        if (el.dataset.r === "tipo") { cerrarMedicion(); pintarEditor(); }   // aparece/desaparece «Medir velocidad»
      }));
      t.querySelector("[data-a=quitar-tramo]").onclick = () => {
        cerrarMedicion();
        c.rangos.splice(Number(t.dataset.j), 1); if (!c.rangos.length) delete c.rangos; marcar(); pintarEditor();
      };
      const botonMedir = t.querySelector("[data-a=medir]");
      if (botonMedir) botonMedir.onclick = () => {
        const i = Number(caja.dataset.i), j = Number(t.dataset.j);
        if (med && med.i === i && med.j === j) cerrarMedicion();
        else abrirMedicion(i, j, c, r);
        pintarEditor();
      };
    });
    caja.querySelector("[data-a=mas-tramo]").onclick = () => {
      const ultimo = c.rangos.length ? c.rangos[c.rangos.length - 1].hasta + 1 : 0;
      c.rangos.push({ desde: Math.min(255, ultimo), hasta: 255, nombre: "", tipo: "ninguno" }); marcar(); pintarEditor();
    };
  });
  if ($("bib-duplicar")) $("bib-duplicar").onclick = () => nuevoPerfil(perfil);
  $("bib-guardar").onclick = guardar;
  if (med) conectarMedicion(modo);
}

// ------------------------------------------------- medir la velocidad real del estrobo
// La luz del patch recibe el valor elegido (por el programador) y en pantalla destella un
// círculo: se ajustan los destellos por segundo hasta que los dos van juntos y se guarda
// el punto. El 3D interpola entre los puntos medidos (escenario.js, hzEstrobo).

let med = null;            // { i, j, numero, valor, hz }
let toques = [];
let animando = 0;
const HZ_MIN = 0.2, HZ_MAX = 30;
const hzDeBarra = (x) => HZ_MIN * Math.pow(HZ_MAX / HZ_MIN, x);
const barraDeHz = (hz) => Math.log(hz / HZ_MIN) / Math.log(HZ_MAX / HZ_MIN);
const redondearHz = (hz) => Math.round(hz * (hz < 5 ? 100 : 10)) / (hz < 5 ? 100 : 10);

/** Luces del patch que usan este tipo y este modo. */
function lucesDelModo(modo) {
  if (nuevo || !clave) return [];
  return (C.estado.patch || []).filter((e) => e.perfil === clave && e.modo === modo.nombre);
}

/** Velocidad de los puntos ya medidos en ese valor (igual que el 3D); sin puntos, 2 por segundo. */
function hzMedido(r, valor) {
  const p = r.hz || [];
  if (!p.length) return 2;
  if (valor <= p[0][0]) return p[0][1];
  for (let k = 1; k < p.length; k++) {
    if (valor <= p[k][0]) return p[k - 1][1] + (p[k][1] - p[k - 1][1]) * (valor - p[k - 1][0]) / Math.max(1, p[k][0] - p[k - 1][0]);
  }
  return p[p.length - 1][1];
}

function abrirMedicion(i, j, c, r) {
  cerrarMedicion();
  const modo = perfil.modos[modoSel] || perfil.modos[0];
  const luces = lucesDelModo(modo);
  med = { i, j, numero: luces.length ? luces[0].numero : null, valor: r.desde, hz: hzMedido(r, r.desde) };
  toques = [];
  enviarALaLuz(c);
}

function cerrarMedicion() {
  if (med && med.numero != null) C.enviar({ tipo: "prog_limpiar", numeros: [med.numero] });
  med = null;
  cancelAnimationFrame(animando); animando = 0;
}

/** La luz elegida, a fondo y en blanco, con el estrobo en el valor que se está midiendo. */
function enviarALaLuz(c, todo = true) {
  if (!med || med.numero == null) return;
  const numeros = [med.numero];
  if (todo) {
    C.enviar({ tipo: "prog_poner", numeros, atributo: "intensidad", valor: 255 });
    C.enviar({ tipo: "prog_color", numeros, r: 255, g: 255, b: 255 });
  }
  C.enviar({ tipo: "prog_poner", numeros, atributo: c.atributo, celda: c.celda || "*", valor: med.valor });
}

function panelMedir(c, r) {
  const modo = perfil.modos[modoSel] || perfil.modos[0];
  const luces = lucesDelModo(modo);
  const puntos = r.hz || [];
  return `
    <div class="bib-medir">
      <div class="medir-destello" id="med-destello" aria-label="Destello de referencia"></div>
      <div class="medir-fila">
        <label>Luz que destella</label>
        ${luces.length
          ? `<select id="med-luz">${luces.map((e) => `<option value="${e.numero}" ${e.numero === med.numero ? "selected" : ""}>${esc(e.nombre)} · d${String(e.direccion).padStart(3, "0")}</option>`).join("")}</select>`
          : `<span class="ayuda">${nuevo ? "Guardá el tipo de luz y agregalo al patch para medirlo." : `Ninguna luz del patch usa el modo «${esc(modo.nombre)}».`}</span>`}
      </div>
      <div class="medir-fila">
        <label>Valor DMX del canal</label>
        <input type="range" id="med-valor" min="${r.desde}" max="${r.hasta}" value="${med.valor}">
        <input type="number" id="med-valor-n" min="${r.desde}" max="${r.hasta}" value="${med.valor}">
      </div>
      <div class="medir-fila">
        <label>Destellos por segundo</label>
        <input type="range" id="med-hz" min="0" max="1" step="0.001" value="${barraDeHz(med.hz)}">
        <span class="grande" id="med-hz-n">${redondearHz(med.hz)}</span>
        <button class="tecla" id="med-tocar" title="Tocá cada vez que destella la luz (sirve hasta unos 6 por segundo)">Tocá al ritmo</button>
        <button class="tecla guardar" id="med-guardar">Guardar punto</button>
      </div>
      <div class="medir-fila medir-puntos" style="grid-column: 1 / -1">
        <label>Puntos medidos</label>
        ${puntos.length ? puntos.map(([v, h], k) => `
          <span class="medir-punto">${v} → <b>${redondearHz(h)}</b>/s<button data-k="${k}" aria-label="Borrar punto">✕</button></span>`).join("")
          : `<span class="ayuda">Todavía ninguno: el 3D usa una velocidad estimada.</span>`}
        <button class="tecla chica" id="med-cerrar" style="margin-left:auto">Terminar</button>
      </div>
      <p class="ayuda">Mirá la luz y el círculo a la vez y mové <b>Destellos por segundo</b> hasta que vayan juntos
        (si es lento, usá <b>Tocá al ritmo</b>). Medí al menos el principio y el final del tramo, y algún punto del medio
        si la luz no acelera parejo. <b>Guardar punto</b> guarda el tipo de luz y el 3D lo usa enseguida.
        Al terminar, la luz vuelve a lo que estaba haciendo.</p>
    </div>`;
}

function conectarMedicion(modo) {
  const c = modo.canales[med.i];
  const r = c && c.rangos && c.rangos[med.j];
  if (!r || !$("med-destello")) { med = null; return; }
  const ponerHz = (hz) => {
    med.hz = Math.min(HZ_MAX, Math.max(HZ_MIN, hz));
    $("med-hz").value = barraDeHz(med.hz);
    $("med-hz-n").textContent = redondearHz(med.hz);
  };
  const ponerValor = (v) => {
    med.valor = Math.min(r.hasta, Math.max(r.desde, Math.round(v) || r.desde));
    $("med-valor").value = med.valor; $("med-valor-n").value = med.valor;
    if ((r.hz || []).length) ponerHz(hzMedido(r, med.valor));   // arranca de lo ya medido
    enviarALaLuz(c, false);
  };
  if ($("med-luz")) $("med-luz").onchange = () => {
    if (med.numero != null) C.enviar({ tipo: "prog_limpiar", numeros: [med.numero] });
    med.numero = Number($("med-luz").value); enviarALaLuz(c);
  };
  $("med-valor").oninput = () => ponerValor(Number($("med-valor").value));
  $("med-valor-n").onchange = () => ponerValor(Number($("med-valor-n").value));
  $("med-hz").oninput = () => ponerHz(hzDeBarra(Number($("med-hz").value)));
  $("med-tocar").onpointerdown = () => {
    const ahora = performance.now();
    if (toques.length && ahora - toques[toques.length - 1] > 2500) toques = [];
    toques.push(ahora);
    toques = toques.slice(-8);
    if (toques.length >= 3) ponerHz(1000 * (toques.length - 1) / (toques[toques.length - 1] - toques[0]));
  };
  $("med-guardar").onclick = () => {
    const puntos = (r.hz || []).filter(([v]) => v !== med.valor);
    puntos.push([med.valor, redondearHz(med.hz)]);
    r.hz = puntos.sort((a, b) => a[0] - b[0]);
    marcar(); pintarEditor();
    if (!nuevo) guardar();
  };
  document.querySelectorAll(".medir-punto button").forEach((b) => b.onclick = () => {
    r.hz.splice(Number(b.dataset.k), 1);
    if (!r.hz.length) delete r.hz;
    marcar(); pintarEditor();
    if (!nuevo) guardar();
  });
  $("med-cerrar").onclick = () => { cerrarMedicion(); pintarEditor(); };

  // el círculo destella como el 3D (30 % del ciclo prendido; el estrobo del láser, la mitad)
  const encendido = (c.atributo === "laser.modo" || perfil.tipo === "laser") ? 0.5 : 0.3;
  const destello = $("med-destello");
  cancelAnimationFrame(animando);
  const cuadro = (ms) => {
    if (!med || !destello.isConnected) { animando = 0; return; }
    destello.classList.toggle("prendido", ((ms / 1000) * med.hz) % 1 < encendido);
    animando = requestAnimationFrame(cuadro);
  };
  animando = requestAnimationFrame(cuadro);
}

function guardar() {
  for (const m of perfil.modos) {
    renumerar(m);
    for (const c of m.canales) if (c.rangos && !c.rangos.length) delete c.rangos;
  }
  const destino = nuevo ? `${slug(perfil.fabricante)}/${slug(perfil.modelo)}` : clave;
  $("bib-estado").textContent = "Guardando…";
  C.enviar({ tipo: "perfil_guardar", clave: destino, perfil });
  window._bibGuardando = destino;
}

window.addEventListener("dmx-perfil", (ev) => {
  if (ev.detail.clave !== clave) return;
  perfil = ev.detail.perfil; modoSel = 0; tramosAbiertos = new Set(); cambiado = false;
  pintarEditor();
});
window.addEventListener("dmx-aviso-detalle", (ev) => {
  const m = ev.detail;
  if (!m.clave || m.clave !== window._bibGuardando) return;
  clave = m.clave; nuevo = false; cambiado = false;
  if ($("bib-estado")) $("bib-estado").textContent = "Guardado ✓";
});
window.addEventListener("dmx-error", (ev) => {
  if (C.estado.vista === "biblioteca" && $("bib-estado")) $("bib-estado").textContent = `No se guardó: ${ev.detail}`;
});
window.addEventListener("dmx-estado", () => { pintarLista(); });
$("bib-nuevo").onclick = () => nuevoPerfil(null);
// perfil importado de QLC+ / OFL: se abre como nuevo para revisarlo antes de guardar
window.addEventListener("dmx-bib-nuevo", (ev) => { C.mostrarVista("biblioteca"); nuevoPerfil(ev.detail, true); });
if (C.ultimoEstado) pintarLista();
}
