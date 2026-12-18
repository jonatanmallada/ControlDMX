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
  cerrarAsistentes();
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
  cerrarAsistentes();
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
      <h3 class="ancho">Color y dimmer <span class="rotulo">para que distintas luces den el mismo color</span>
        ${nuevo ? "" : `<button class="tecla chica" data-abrir-balance title="Ajustar la ganancia mirando las luces reales">Balance de blanco (asistente)</button>`}</h3>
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
        ${!nuevo && tieneRgb(p) ? `<button class="tecla ${bal ? "activo" : ""}" data-abrir-balance title="Asistente: igualar el blanco mirando las luces reales">Balance de blanco</button>` : ""}
        ${!nuevo && primerEstrobo(modo) ? `<button class="tecla ${med ? "activo" : ""}" id="bib-medir-estrobo" title="Asistente: medir cuántos destellos por segundo da la luz real">Medir estrobo</button>` : ""}
        ${nuevo ? "" : `<button class="tecla" id="bib-duplicar">Duplicar</button>`}
        <button class="tecla guardar" id="bib-guardar">Guardar</button>
      </div>
    </header>
    <div class="guardado" id="bib-estado">${cambiado ? "Cambios sin guardar" : ""}</div>
    ${bal ? panelBalance() : ""}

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
  ed.querySelectorAll("[data-abrir-balance]").forEach((b) => b.onclick = () => {
    if (bal) cerrarBalance(); else { cerrarMedicion(); abrirBalance(); }
    pintarEditor();
    if (bal) $("bib-balance")?.scrollIntoView({ block: "start", behavior: "smooth" });
  });
  if ($("bib-medir-estrobo")) $("bib-medir-estrobo").onclick = () => {
    if (med) { cerrarMedicion(); pintarEditor(); return; }
    cerrarBalance();
    const [i, j] = primerEstrobo(modo);
    tramosAbiertos.add(i);
    abrirMedicion(i, j, modo.canales[i], modo.canales[i].rangos[j]);
    pintarEditor();
    document.querySelector(".bib-medir")?.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  if (med) conectarMedicion(modo);
  if (bal) conectarBalance();
}

const tieneRgb = (p) => p.modos.some((m) => m.canales.some((c) => ["color.rojo", "color.verde", "color.azul"].includes(c.atributo)));

/** [canal, tramo] del primer tramo de estrobo del modo (o null). */
function primerEstrobo(modo) {
  for (let i = 0; i < modo.canales.length; i++) {
    const j = (modo.canales[i].rangos || []).findIndex((r) => r.tipo === "estrobo");
    if (j >= 0) return [i, j];
  }
  return null;
}

// ------------------------------------------- foto del programador (los dos asistentes)
// Los asistentes manejan las luces reales por el programador. Al empezar se saca una foto
// de lo que tenía cada luz en el programador y al terminar se devuelve tal cual
// (prog_restaurar): la luz vuelve a lo que estaba haciendo (escena, programador, faders).

let foto = {};

function sacarFoto(numeros) {
  const p = C.estado.programador || {};
  for (const n of numeros) if (!(n in foto)) foto[n] = p[n] ? { ...p[n] } : null;
}

function devolver(numeros = Object.keys(foto).map(Number)) {
  const luces = {};
  for (const n of numeros) if (n in foto) { luces[n] = foto[n]; delete foto[n]; }
  if (Object.keys(luces).length) C.enviar({ tipo: "prog_restaurar", luces });
}

/** Deja el obturador de la luz «sin estrobo» (tramo abierto), para que no destelle. */
function obturadorAbierto(e) {
  e.canales.forEach((c, i) => {
    if (c.atributo !== "obturador") return;
    const r = (e.rangos[i] || []).find((x) => x.tipo === "abierto");
    if (r) C.enviar({ tipo: "prog_poner", numeros: [e.numero], atributo: "obturador", celda: c.celda || "*", valor: r.desde });
  });
}

function cerrarAsistentes() { cerrarMedicion(); cerrarBalance(); }

// ------------------------------------------------------------ balance de blanco
// Pedido 2026-12-18: igualar el blanco de un tipo de luz mirando las luces reales. Las
// luces de ese tipo se ponen en blanco por el programador con la ganancia de prueba
// (mezcla de web/luz.js, la misma de controldmx/luz.py); se mueven las barras hasta que
// el blanco no tire a ningún color y se guarda en fisico.ganancia del perfil.

const LEDS_BALANCE = LEDS_GANANCIA.filter(([k]) => k !== "uv");
const RGB_ATR = ["color.rojo", "color.verde", "color.azul"];
const PISTAS = [
  ["#c8ffc8", "Verdoso", "bajá <b>Verde</b>"], ["#c8d8ff", "Azulado / frío", "bajá <b>Azul</b>"],
  ["#ffc8c8", "Rosado / rojizo", "bajá <b>Rojo</b>"], ["#ffc8ff", "Magenta / violeta", "bajá <b>Rojo</b> y <b>Azul</b>"],
  ["#ffffc0", "Amarillento", "bajá <b>Rojo</b> y <b>Verde</b>"], ["#c8ffff", "Celeste / cian", "bajá <b>Verde</b> y <b>Azul</b>"],
];

let bal = null;   // { luces: Set, comparar, compModo, k, nivel, ganancia, soloRgb, prendido }

/** Luces del patch de este tipo (cualquier modo) que tienen LED de colores. */
function lucesDelTipo() {
  if (nuevo || !clave) return [];
  return (C.estado.patch || []).filter((e) => e.perfil === clave && e.canales.some((c) => C.luz.ATRIBUTOS.includes(c.atributo)));
}

/** Luces de otros tipos que sirven de comparación (con color o con intensidad). */
function lucesParaComparar() {
  return (C.estado.patch || []).filter((e) => e.perfil && e.perfil !== clave &&
    e.canales.some((c) => C.luz.ATRIBUTOS.includes(c.atributo)));
}

/** Tipos de luz del patch con LED RGB (para elegir en el asistente). */
function tiposConColor() {
  const vistos = new Map();
  for (const e of C.estado.patch || []) {
    if (e.perfil && !vistos.has(e.perfil) && e.canales.some((c) => RGB_ATR.includes(c.atributo))) vistos.set(e.perfil, e.modelo);
  }
  return [...vistos];
}

function abrirBalance() {
  bal = { luces: new Set(lucesDelTipo().map((e) => e.numero)), comparar: null, compModo: "blanco", k: 6500,
          nivel: 1, ganancia: { ...(perfil.fisico.ganancia || {}) }, soloRgb: false, prendido: false };
}

function cerrarBalance() {
  if (!bal) return;
  bal = null;
  devolver();
}

function panelBalance() {
  const luces = lucesDelTipo();
  const comp = lucesParaComparar();
  const presentes = new Set(perfil.modos.flatMap((m) => m.canales.map((c) => c.atributo)));
  const leds = LEDS_BALANCE.filter(([, a]) => presentes.has(a));
  const conBlanco = ["color.blanco", "color.ambar", "color.lima"].some((a) => presentes.has(a));
  const g = bal.ganancia;
  const guardada = perfil.fisico.ganancia || {};
  const igualGuardado = leds.every(([k]) => (g[k] ?? 1) === (guardada[k] ?? 1));
  const ningunaEnUno = leds.length && leds.every(([k]) => (g[k] ?? 1) < 1);
  const muestra = C.luz.aHex(C.luz.kelvin(bal.k));
  return `
    <section class="bib-balance" id="bib-balance">
      <header class="asis-cabecera">
        <div><div class="rotulo">Asistente</div><h3>Balance de blanco</h3></div>
        <label class="campo">Tipo de luz<select id="bal-tipo">${tiposConColor().map(([k, n]) =>
          `<option value="${esc(k)}" ${k === clave ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
        <button class="tecla" id="bal-cerrar">Terminar</button>
      </header>
      <ol class="asis-pasos">
        <li><b>Prepará:</b> apuntá las luces de este tipo a una <b>pared o tela blanca</b>, una al lado de la otra (si usás una
          luz para comparar, ponela al lado). Bajá o apagá las demás luces del lugar.
          <div class="bal-luces">${luces.length ? luces.map((e) => `<label class="chip-check"><input type="checkbox" data-bal-luz="${e.numero}" ${bal.luces.has(e.numero) ? "checked" : ""}>
              ${esc(e.nombre)} <small>d${String(e.direccion).padStart(3, "0")}</small></label>`).join("")
            : `<span class="ayuda">Ninguna luz del patch es de este tipo: agregala en <b>Patch</b> para verla en vivo.</span>`}</div>
          <label class="campo bal-comparar">Luz para comparar (opcional)<select id="bal-comparar">
            <option value="">Ninguna</option>${comp.map((e) => `<option value="${e.numero}" ${e.numero === bal.comparar ? "selected" : ""}>${esc(e.nombre)} · ${esc(e.modelo)}</option>`).join("")}</select></label>
          ${bal.comparar != null ? `<div class="segmentos chicos" id="bal-comp-modo">
            <button data-v="blanco" class="${bal.compModo === "blanco" ? "activo" : ""}">Su blanco (con su corrección guardada)</button>
            <button data-v="kelvin" class="${bal.compModo === "kelvin" ? "activo" : ""}">Blanco de ${bal.k} K</button></div>` : ""}
        </li>
        <li><b>Prendé:</b>
          <button class="tecla guardar" id="bal-prender">${bal.prendido ? "Apagar la prueba" : "Prender en blanco"}</button>
          <span class="ayuda">${bal.prendido ? "Las luces están en blanco por el programador." : "Se ponen en blanco a fondo; al terminar vuelven a lo que estaban haciendo."}</span>
          <div class="bal-nivel">Brillo de la prueba
            ${[[1, "100 %"], [0.5, "50 %"], [0.2, "20 %"]].map(([n, t]) => `<button class="tecla chica ${bal.nivel === n ? "activo" : ""}" data-bal-nivel="${n}">${t}</button>`).join("")}
            ${conBlanco ? `<label class="chip-check" title="Para igualar la mezcla de rojo, verde y azul con el LED blanco apagado"><input type="checkbox" id="bal-solo-rgb" ${bal.soloRgb ? "checked" : ""}> Sólo R+G+B (LED blanco/ámbar apagados)</label>` : ""}
          </div>
        </li>
        <li><b>Mirá la mancha en la pared y corregí:</b> bajá el color que sobra; dejá siempre <b>uno en 1</b> (el que menos sobra),
          así la luz no pierde brillo. Probá también al 50 % y al 20 %.
          <div class="bal-cuerpo">
            <div class="bal-barras">${leds.map(([k, , n]) => `
              <label class="bal-barra" style="--c:${{ rojo: "#ff4040", verde: "#40e060", azul: "#4080ff", blanco: "#f0f0f0", ambar: "#ffa020", lima: "#c0ff30" }[k]}">
                <span>${n}</span>
                <input type="range" min="5" max="100" value="${Math.round((g[k] ?? 1) * 100)}" data-bal-g="${k}" aria-label="Ganancia ${n}">
                <b data-bal-v="${k}">${(g[k] ?? 1).toFixed(2)}</b></label>`).join("")}
              <div class="bal-acciones">
                <button class="tecla chica" id="bal-uno">Todo en 1</button>
                <button class="tecla chica" id="bal-subir" title="Sube todas por igual hasta que la más alta llegue a 1 (mismo color, más brillo)">Subir al máximo</button>
                <button class="tecla chica" id="bal-guardado" ${igualGuardado ? "disabled" : ""}>Volver a lo guardado</button>
              </div>
              ${ningunaEnUno ? `<p class="bib-aviso">Ninguna barra está en 1: la luz da menos de lo que puede. Tocá «Subir al máximo».</p>` : ""}
            </div>
            <div class="bal-ayudas">
              <div class="bal-pistas"><span class="rotulo">Si el blanco se ve…</span>
                ${PISTAS.map(([c, t, h]) => `<div><i style="background:${c}"></i>${t}: ${h}</div>`).join("")}</div>
              <div class="bal-kelvin"><span class="rotulo">Muestra de blanco en pantalla</span>
                <div class="bal-muestras"><span style="background:${muestra}" id="bal-muestra"></span></div>
                <input type="range" id="bal-k" min="2700" max="9000" step="100" value="${bal.k}" aria-label="Temperatura de la muestra">
                <span class="rotulo" id="bal-k-n">${bal.k} K ${bal.k <= 3500 ? "· cálido" : bal.k >= 7500 ? "· frío" : bal.k >= 6000 && bal.k <= 7000 ? "· neutro" : ""}</span>
                <p class="ayuda">La pantalla no está calibrada: sirve de guía. La mejor referencia es la luz de comparación
                  o una hoja blanca con luz de día.</p></div>
            </div>
          </div>
        </li>
        <li><b>Guardá:</b> <button class="tecla guardar" id="bal-guardar" ${igualGuardado ? "disabled" : ""}>Guardar en el tipo de luz</button>
          <span class="ayuda">Queda en <b>Color y dimmer › Ganancia</b>; escenas, programador y 3D la usan enseguida.</span></li>
      </ol>
    </section>`;
}

const pendientesBal = new Map();
let rafBal = 0;
function enviarBal(clave, m) {
  pendientesBal.set(clave, m);
  if (rafBal) return;
  rafBal = requestAnimationFrame(() => { rafBal = 0; pendientesBal.forEach((x) => C.enviar(x)); pendientesBal.clear(); });
}

/** Manda el blanco de prueba (con la ganancia de las barras) a las luces elegidas. */
function mandarBalance(todo = false) {
  if (!bal || !bal.prendido) return;
  const fisico = { ...perfil.fisico, ganancia: bal.ganancia };
  const luces = lucesDelTipo().filter((e) => bal.luces.has(e.numero));
  if (todo && luces.length) {
    // programa interno / macro en «ninguno» y dimmer a fondo; después se pisan los colores
    C.enviar({ tipo: "prog_color", numeros: luces.map((e) => e.numero), r: 255, g: 255, b: 255 });
    luces.forEach(obturadorAbierto);
  }
  for (const e of luces) {
    const atrs = [...new Set(e.canales.map((c) => c.atributo).filter((a) => C.luz.ATRIBUTOS.includes(a)))];
    const usar = bal.soloRgb ? atrs.filter((a) => RGB_ATR.includes(a)) : atrs;
    const v = C.luz.mezclar([1, 1, 1], usar, fisico);
    for (const a of atrs) enviarBal(`${e.numero}|${a}`, { tipo: "prog_poner", numeros: [e.numero], atributo: a, valor: Math.round((v[a] ?? 0) * 255) });
  }
  if (luces.length) enviarBal("nivel", { tipo: "prog_nivel", numeros: luces.map((e) => e.numero), nivel: bal.nivel });
  mandarComparacion(todo);
}

function mandarComparacion(todo = false) {
  if (!bal || !bal.prendido || bal.comparar == null) return;
  const e = (C.estado.patch || []).find((x) => x.numero === bal.comparar);
  if (!e) return;
  const m = { tipo: "prog_color", numeros: [e.numero], r: 255, g: 255, b: 255 };
  if (bal.compModo === "kelvin") m.kelvin = bal.k;
  enviarBal("comparar", m);
  enviarBal("comparar-nivel", { tipo: "prog_nivel", numeros: [e.numero], nivel: bal.nivel });
  if (todo) obturadorAbierto(e);
}

function conectarBalance() {
  const repintar = () => pintarEditor();
  $("bal-cerrar").onclick = () => { cerrarBalance(); repintar(); };
  $("bal-tipo").onchange = () => {
    const nueva = $("bal-tipo").value;
    if (nueva === clave) return;
    cerrarBalance();
    balPendiente = nueva;
    abrir(nueva);
  };
  $("bal-prender").onclick = () => {
    if (bal.prendido) { bal.prendido = false; devolver(); }
    else {
      bal.prendido = true;
      sacarFoto([...bal.luces, ...(bal.comparar != null ? [bal.comparar] : [])]);
      mandarBalance(true);
    }
    repintar();
  };
  document.querySelectorAll("[data-bal-luz]").forEach((ch) => ch.onchange = () => {
    const n = Number(ch.dataset.balLuz);
    if (ch.checked) { bal.luces.add(n); if (bal.prendido) { sacarFoto([n]); mandarBalance(true); } }
    else { bal.luces.delete(n); devolver([n]); }
  });
  $("bal-comparar").onchange = () => {
    if (bal.comparar != null) devolver([bal.comparar]);
    bal.comparar = $("bal-comparar").value === "" ? null : Number($("bal-comparar").value);
    if (bal.comparar != null && bal.prendido) { sacarFoto([bal.comparar]); mandarComparacion(true); }
    repintar();
  };
  document.querySelectorAll("#bal-comp-modo [data-v]").forEach((b) => b.onclick = () => {
    bal.compModo = b.dataset.v; mandarComparacion(); repintar();
  });
  document.querySelectorAll("[data-bal-nivel]").forEach((b) => b.onclick = () => {
    bal.nivel = Number(b.dataset.balNivel); mandarBalance(); repintar();
  });
  if ($("bal-solo-rgb")) $("bal-solo-rgb").onchange = () => { bal.soloRgb = $("bal-solo-rgb").checked; mandarBalance(); };
  const ponerGanancia = (k, v) => {
    v = Math.round(Math.min(1, Math.max(0.05, v)) * 100) / 100;
    if (v >= 1) delete bal.ganancia[k]; else bal.ganancia[k] = v;
  };
  document.querySelectorAll("[data-bal-g]").forEach((barra) => {
    barra.oninput = () => {
      ponerGanancia(barra.dataset.balG, Number(barra.value) / 100);
      document.querySelector(`[data-bal-v="${barra.dataset.balG}"]`).textContent = (bal.ganancia[barra.dataset.balG] ?? 1).toFixed(2);
      mandarBalance();
    };
    barra.onchange = repintar;       // avisos y botones al soltar
    barra.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      barra.value = Number(barra.value) + (ev.deltaY < 0 ? 1 : -1);
      barra.oninput();
    }, { passive: false });
  });
  $("bal-uno").onclick = () => { bal.ganancia = {}; mandarBalance(); repintar(); };
  $("bal-subir").onclick = () => {
    const presentes = new Set(perfil.modos.flatMap((m) => m.canales.map((c) => c.atributo)));
    const ks = LEDS_BALANCE.filter(([, a]) => presentes.has(a)).map(([k]) => k);
    const pico = Math.max(...ks.map((k) => bal.ganancia[k] ?? 1));
    if (pico > 0) ks.forEach((k) => ponerGanancia(k, (bal.ganancia[k] ?? 1) / pico));
    mandarBalance(); repintar();
  };
  $("bal-guardado").onclick = () => { bal.ganancia = { ...(perfil.fisico.ganancia || {}) }; mandarBalance(); repintar(); };
  $("bal-k").oninput = () => {
    bal.k = Number($("bal-k").value);
    $("bal-muestra").style.background = C.luz.aHex(C.luz.kelvin(bal.k));
    $("bal-k-n").textContent = `${bal.k} K`;
    if (bal.compModo === "kelvin") mandarComparacion();
  };
  $("bal-k").onchange = repintar;
  $("bal-guardar").onclick = () => {
    const g = {};
    for (const [k, v] of Object.entries(bal.ganancia)) if (v < 1) g[k] = v;
    if (Object.keys(g).length) perfil.fisico.ganancia = g; else delete perfil.fisico.ganancia;
    marcar();
    guardar();
    repintar();
  };
}

let balPendiente = null;   // tipo elegido en el asistente: se abre el asistente al llegar el perfil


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
  cerrarAsistentes();
  const modo = perfil.modos[modoSel] || perfil.modos[0];
  const luces = lucesDelModo(modo);
  // arranca en el primer valor sugerido que falte medir
  const falta = sugeridos(r).find((v) => !(r.hz || []).some(([x]) => x === v));
  const valor = falta ?? r.desde;
  med = { i, j, numero: luces.length ? luces[0].numero : null, valor, hz: hzMedido(r, valor),
          forma: "tocar", crono: null, cuenta: 10, aviso: "" };
  toques = [];
  if (med.numero != null) sacarFoto([med.numero]);
  enviarALaLuz(c);
}

function cerrarMedicion() {
  if (med && med.numero != null) devolver([med.numero]);
  med = null;
  cancelAnimationFrame(animando); animando = 0;
}

/** Valores para probar a lo largo del tramo: principio, ¼, mitad, ¾ y final. */
function sugeridos(r) {
  return [...new Set([0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(r.desde + (r.hasta - r.desde) * f)))];
}

/** La luz elegida, a fondo y en blanco, con el estrobo en el valor que se está midiendo. */
function enviarALaLuz(c, todo = true) {
  if (!med || med.numero == null) return;
  const numeros = [med.numero];
  if (todo) {
    C.enviar({ tipo: "prog_color", numeros, r: 255, g: 255, b: 255 });
    C.enviar({ tipo: "prog_nivel", numeros, nivel: 1 });
  }
  C.enviar({ tipo: "prog_poner", numeros, atributo: c.atributo, celda: c.celda || "*", valor: med.valor });
}

function panelMedir(c, r) {
  const modo = perfil.modos[modoSel] || perfil.modos[0];
  const luces = lucesDelModo(modo);
  const puntos = r.hz || [];
  const medido = (v) => puntos.some(([x]) => x === v);
  const FORMAS = [["tocar", "Tocar con cada destello", "lentos, hasta ~6 por segundo"],
                  ["crono", "Contar N destellos", "medianos: cronómetro"],
                  ["circulo", "Igualar con el círculo", "rápidos"]];
  return `
    <div class="bib-medir">
      <div class="medir-lado">
        <div class="medir-destello" id="med-destello" aria-label="Destello de referencia"></div>
        <div class="medir-hz"><span class="grande" id="med-hz-n">${redondearHz(med.hz)}</span> destellos/s</div>
        <span class="ayuda">El círculo destella a esa velocidad: si va junto con la luz, la medición está bien.</span>
      </div>
      <ol class="asis-pasos medir-pasos">
        <li><b>Luz:</b>
          ${luces.length
            ? `<select id="med-luz">${luces.map((e) => `<option value="${e.numero}" ${e.numero === med.numero ? "selected" : ""}>${esc(e.nombre)} · d${String(e.direccion).padStart(3, "0")}</option>`).join("")}</select>
               <span class="ayuda">Se prende en blanco a fondo con el estrobo en el valor elegido. Mirala de frente o contra una pared; bajá las otras luces.</span>`
            : `<span class="ayuda">${nuevo ? "Guardá el tipo de luz y agregalo al patch para medirlo." : `Ninguna luz del patch usa el modo «${esc(modo.nombre)}».`}</span>`}</li>
        <li><b>Valor a probar</b> <span class="ayuda">(canal ${esc(c.nombre)}, tramo ${r.desde}–${r.hasta}): tocá uno de los sugeridos, de a uno.</span>
          <div class="medir-sugeridos">${sugeridos(r).map((v) =>
            `<button class="tecla chica ${v === med.valor ? "activo" : ""} ${medido(v) ? "medido" : ""}" data-sug="${v}">${v}${medido(v) ? " ✓" : ""}</button>`).join("")}
            <input type="range" id="med-valor" min="${r.desde}" max="${r.hasta}" value="${med.valor}" aria-label="Valor DMX">
            <input type="number" id="med-valor-n" min="${r.desde}" max="${r.hasta}" value="${med.valor}" aria-label="Valor DMX exacto"></div></li>
        <li><b>Contá los destellos</b> de la luz real, de la forma que te resulte más cómoda:
          <div class="segmentos chicos" id="med-formas">${FORMAS.map(([v, t, s]) =>
            `<button data-forma="${v}" class="${med.forma === v ? "activo" : ""}" title="${s}">${t}</button>`).join("")}</div>
          <div class="medir-forma">${
            med.forma === "tocar" ? `
              <button class="tecla medir-grande" id="med-tocar">Tocá acá con cada destello</button>
              <span class="ayuda" id="med-toques">${toques.length ? `${toques.length} toques` : "Tocá al menos 4 veces seguidas, al mismo tiempo que la luz."}</span>`
            : med.forma === "crono" ? `
              <label>Destellos a contar <select id="med-cuenta">${[5, 10, 20, 30].map((n) =>
                `<option ${n === med.cuenta ? "selected" : ""}>${n}</option>`).join("")}</select></label>
              <button class="tecla medir-grande ${med.crono ? "activo" : ""}" id="med-crono">${med.crono ? `Listo (destello ${med.cuenta})` : "Empezar"}</button>
              <span class="ayuda" id="med-crono-t">Tocá <b>Empezar</b> justo en un destello (ese es el cero), contá ${med.cuenta} destellos más
                y en el último tocá <b>Listo</b>.</span>`
            : `
              <input type="range" id="med-hz" min="0" max="1" step="0.001" value="${barraDeHz(med.hz)}" aria-label="Destellos por segundo">
              <span class="ayuda">Mové la barra hasta que el círculo y la luz destellen juntos. Para muy rápidos, filmá la luz con el
                celular en cámara lenta y contá los destellos de un segundo.</span>`}
          </div>
          ${med.aviso ? `<div class="bib-aviso">${esc(med.aviso)}</div>` : ""}</li>
        <li><b>Guardá</b> y pasá al siguiente valor:
          <button class="tecla guardar" id="med-guardar">Guardar ${med.valor} → ${redondearHz(med.hz)}/s</button>
          <span class="ayuda">Queda en el tipo de luz (el 3D y las escenas lo usan enseguida). Con el principio y el final
            alcanza si la luz acelera parejo; los cinco, si no.</span></li>
      </ol>
      <div class="medir-fila medir-puntos">
        <label>Medidos</label>
        ${puntos.length ? puntos.map(([v, h], k) => `
          <span class="medir-punto">${v} → <b>${redondearHz(h)}</b>/s<button data-k="${k}" aria-label="Borrar punto">✕</button></span>`).join("")
          : `<span class="ayuda">Todavía ninguno: el 3D usa una velocidad estimada.</span>`}
        <button class="tecla chica" id="med-cerrar" style="margin-left:auto">Terminar (la luz vuelve a lo que hacía)</button>
      </div>
    </div>`;
}

function conectarMedicion(modo) {
  const c = modo.canales[med.i];
  const r = c && c.rangos && c.rangos[med.j];
  if (!r || !$("med-destello")) { med = null; return; }
  const ponerHz = (hz) => {
    med.hz = Math.min(HZ_MAX, Math.max(HZ_MIN, hz));
    if ($("med-hz")) $("med-hz").value = barraDeHz(med.hz);
    $("med-hz-n").textContent = redondearHz(med.hz);
    $("med-guardar").textContent = `Guardar ${med.valor} → ${redondearHz(med.hz)}/s`;
  };
  const ponerValor = (v, repintar = false) => {
    med.valor = Math.min(r.hasta, Math.max(r.desde, Math.round(v) || r.desde));
    med.crono = null; toques = []; med.aviso = "";
    $("med-valor").value = med.valor; $("med-valor-n").value = med.valor;
    if ((r.hz || []).length) ponerHz(hzMedido(r, med.valor)); else ponerHz(med.hz);   // arranca de lo ya medido
    enviarALaLuz(c, false);
    if (repintar) pintarEditor();
  };
  if ($("med-luz")) $("med-luz").onchange = () => {
    if (med.numero != null) devolver([med.numero]);
    med.numero = Number($("med-luz").value);
    sacarFoto([med.numero]);
    enviarALaLuz(c);
  };
  document.querySelectorAll("[data-sug]").forEach((b) => b.onclick = () => ponerValor(Number(b.dataset.sug), true));
  $("med-valor").oninput = () => ponerValor(Number($("med-valor").value));
  $("med-valor").onchange = () => pintarEditor();
  $("med-valor-n").onchange = () => ponerValor(Number($("med-valor-n").value), true);
  document.querySelectorAll("[data-forma]").forEach((b) => b.onclick = () => {
    med.forma = b.dataset.forma; med.crono = null; toques = []; pintarEditor();
  });
  if ($("med-hz")) $("med-hz").oninput = () => ponerHz(hzDeBarra(Number($("med-hz").value)));
  if ($("med-tocar")) $("med-tocar").onpointerdown = () => {
    const ahora = performance.now();
    if (toques.length && ahora - toques[toques.length - 1] > 2500) toques = [];
    toques.push(ahora);
    toques = toques.slice(-8);
    if (toques.length >= 3) ponerHz(1000 * (toques.length - 1) / (toques[toques.length - 1] - toques[0]));
    $("med-toques").textContent = toques.length >= 3 ? `${toques.length} toques · seguí hasta que el número se quede quieto`
      : `${toques.length} ${toques.length === 1 ? "toque" : "toques"}`;
  };
  if ($("med-cuenta")) $("med-cuenta").onchange = () => { med.cuenta = Number($("med-cuenta").value); med.crono = null; pintarEditor(); };
  if ($("med-crono")) $("med-crono").onclick = () => {
    if (!med.crono) {
      med.crono = performance.now();
      $("med-crono").textContent = `Listo (destello ${med.cuenta})`;
      $("med-crono").classList.add("activo");
      const reloj = () => {
        if (!med || !med.crono || !$("med-crono-t")) return;
        $("med-crono-t").textContent = `${((performance.now() - med.crono) / 1000).toFixed(1)} s… contando ${med.cuenta} destellos`;
        requestAnimationFrame(reloj);
      };
      requestAnimationFrame(reloj);
      return;
    }
    const s = (performance.now() - med.crono) / 1000;
    med.crono = null;
    if (s < 0.2) { med.aviso = "Fue demasiado rápido: probá contando más destellos."; pintarEditor(); return; }
    ponerHz(med.cuenta / s);
    med.aviso = `${med.cuenta} destellos en ${s.toFixed(2)} s = ${redondearHz(med.cuenta / s)} por segundo.`;
    pintarEditor();
  };
  $("med-guardar").onclick = () => {
    const puntos = (r.hz || []).filter(([v]) => v !== med.valor);
    puntos.push([med.valor, redondearHz(med.hz)]);
    r.hz = puntos.sort((a, b) => a[0] - b[0]);
    // pasa solo al siguiente valor sugerido que falte
    const siguiente = sugeridos(r).find((v) => !r.hz.some(([x]) => x === v));
    med.aviso = "";
    if (siguiente !== undefined) {
      med.valor = siguiente; med.hz = hzMedido(r, siguiente); toques = []; med.crono = null;
      enviarALaLuz(c, false);
    }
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
  if (balPendiente === clave && tieneRgb(perfil)) abrirBalance();
  balPendiente = null;
  pintarEditor();
});
// los asistentes manejan luces reales: al salir de Biblioteca o cerrar la página, todo vuelve
window.addEventListener("dmx-vista", (ev) => {
  if (ev.detail !== "biblioteca" && (bal || med)) { cerrarAsistentes(); if (perfil) pintarEditor(); }
});
window.addEventListener("beforeunload", () => cerrarAsistentes());
$("bib-balance-abrir").onclick = () => {
  const tipos = tiposConColor().map(([k]) => k);
  const elegido = clave && perfil && !nuevo && tieneRgb(perfil) ? clave : tipos[0];
  if (!elegido) { C.avisar?.("No hay luces con color en el patch para el balance de blanco"); return; }
  if (elegido === clave && perfil && !nuevo) {
    cerrarMedicion();
    if (!bal) abrirBalance();
    pintarEditor();
    $("bib-balance")?.scrollIntoView({ block: "start", behavior: "smooth" });
  } else { balPendiente = elegido; abrir(elegido); }
};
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
