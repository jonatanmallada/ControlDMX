"use strict";
// Barra de ejecutores: 8 faders con botón para tocar en vivo (teclas 1–8 = flash).
// Cada uno lleva una acción, un look capturado, una escena o un efecto (editor).
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NOMBRE_FORMA = { seno: "Seno (suave)", cuadrada: "Cuadrada (prende/apaga)", sierra: "Sierra (sube)",
                       rampa_abajo: "Rampa (baja)", triangulo: "Triángulo (va y vuelve)", pulso: "Pulso (golpe)", azar: "Al azar" };
const NOMBRE_ATR = { intensidad: "Intensidad", color: "Color", pan: "Pan (giro)", tilt: "Tilt (cabeceo)" };
const CICLOS = [[0.25, "¼ tiempo"], [0.5, "½ tiempo"], [1, "1 tiempo"], [2, "2 tiempos"], [4, "1 compás"], [8, "2 compases"], [16, "4 compases"]];

let lista = [];
let info = { acciones: {}, formas: [], atributos: [], presets: {}, cantidad: 8 };
let editando = null;           // número de ejecutor en el diálogo
let borrador = null;
const apretados = new Set();

const enviar = (m) => C.enviar(m);

function etiqueta(e) {
  if (e.nombre) return e.nombre;
  if (e.tipo === "accion") return info.acciones[e.datos.accion] || "Acción";
  if (e.tipo === "escena") return e.datos.nombre || "Escena";
  if (e.tipo === "efecto") return e.datos.preset || "Efecto";
  if (e.tipo === "look") return "Look";
  return "Vacío";
}

function pintarFila() {
  $("ejec-fila").innerHTML = lista.map((e) => `
    <div class="ejec ${e.activo ? "activo" : ""} ${e.tipo === "vacio" ? "vacio" : ""}" data-n="${e.numero}">
      <div class="ejec-cabeza">
        <span class="ejec-num">${e.numero}</span>
        <span class="ejec-nombre" title="${esc(etiqueta(e))}">${esc(etiqueta(e))}</span>
        <button class="ejec-editar" title="Configurar" aria-label="Configurar ejecutor ${e.numero}">⚙</button>
      </div>
      <input type="range" class="ejec-fader" min="0" max="255" value="${e.nivel}" aria-label="Nivel del ejecutor ${e.numero}">
      <button class="ejec-boton" ${e.tipo === "vacio" ? "disabled" : ""}>
        <span class="led"></span>${e.tipo === "escena" ? "GO" : e.modo === "toggle" ? "ON/OFF" : "FLASH"}
      </button>
    </div>`).join("");
  $("ejec-fila").querySelectorAll(".ejec").forEach((caja) => {
    const n = Number(caja.dataset.n);
    const boton = caja.querySelector(".ejec-boton");
    boton.addEventListener("pointerdown", (ev) => { boton.setPointerCapture(ev.pointerId); presionar(n); });
    const soltarB = () => soltar(n);
    boton.addEventListener("pointerup", soltarB);
    boton.addEventListener("pointercancel", soltarB);
    const fader = caja.querySelector(".ejec-fader");
    fader.addEventListener("input", () => enviar({ tipo: "ejecutor_nivel", numero: n, nivel: Number(fader.value) }));
    caja.querySelector(".ejec-editar").onclick = () => abrir(n);
  });
}

function presionar(n) {
  if (apretados.has(n)) return;
  apretados.add(n);
  enviar({ tipo: "ejecutor_presionar", numero: n });
}
function soltar(n) {
  if (!apretados.has(n)) return;
  apretados.delete(n);
  enviar({ tipo: "ejecutor_soltar", numero: n });
}

// teclas 1–8: mantener = flash (o toque = prende/apaga en modo toggle)
document.addEventListener("keydown", (ev) => {
  if (ev.repeat || /INPUT|SELECT|TEXTAREA/.test(ev.target.tagName) || ev.ctrlKey || ev.altKey) return;
  const n = Number(ev.key);
  if (n >= 1 && n <= lista.length) { ev.preventDefault(); presionar(n); }
});
document.addEventListener("keyup", (ev) => {
  const n = Number(ev.key);
  if (n >= 1 && n <= lista.length) soltar(n);
});
window.addEventListener("blur", () => [...apretados].forEach(soltar));

// ---------------------------------------------------------------- editor

function abrir(n) {
  editando = n;
  const e = lista.find((x) => x.numero === n);
  borrador = structuredClone({ nombre: e.nombre, tipo: e.tipo === "vacio" ? "accion" : e.tipo, modo: e.modo, datos: e.datos });
  if (borrador.tipo === "accion" && !borrador.datos.accion) borrador.datos = { accion: "estrobo", color: "#ff0000" };
  $("ejec-titulo").textContent = `Ejecutor ${n}`;
  pintarEditor();
  $("ejec-dialogo").showModal();
}

function datosPorTipo(tipo) {
  if (tipo === "accion") return { accion: "estrobo", color: "#ff0000" };
  if (tipo === "escena") return { nombre: (C.ultimoEstado?.escenas?.lista || [])[0]?.nombre || "" };
  if (tipo === "efecto") return { ...structuredClone(info.presets["Ola de intensidad"]), preset: "Ola de intensidad", luces: [] };
  return {};
}

function pintarEditor() {
  const b = borrador, d = b.datos;
  const escenas = [...(C.ultimoEstado?.escenas?.lista || []).map((x) => x.nombre),
                   ...(C.ultimoEstado?.escenas?.propias || []).map((x) => x.nombre)];
  const luces = (C.estado.patch || []).filter((e) => e.perfil);
  const G = C.grupos;
  const lucesOrdenadas = G.ordenar(luces.map((e) => e.numero)).map((n) => luces.find((e) => e.numero === n));
  const lucesEfecto = (d.luces || []).length ? lucesOrdenadas.filter((e) => d.luces.includes(e.numero)) : lucesOrdenadas;
  let cuerpo = `
    <div class="campos3">
      <label class="campo">Nombre<input id="ej-nombre" value="${esc(b.nombre)}" maxlength="24" placeholder="(automático)"></label>
      <label class="campo">Contenido<select id="ej-tipo">
        ${[["accion", "Acción de show"], ["look", "Look (foto del programador)"], ["escena", "Escena"], ["efecto", "Efecto"]]
          .map(([v, t]) => `<option value="${v}" ${v === b.tipo ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      ${b.tipo === "escena" ? "" : `<label class="campo">Botón<select id="ej-modo">
        <option value="flash" ${b.modo === "flash" ? "selected" : ""}>Flash (mientras lo mantenés)</option>
        <option value="toggle" ${b.modo === "toggle" ? "selected" : ""}>Prende / apaga</option></select></label>`}
    </div>`;
  if (b.tipo === "accion") {
    cuerpo += `<div class="ej-acciones">${Object.entries(info.acciones).map(([k, t]) =>
      `<button class="tecla ${d.accion === k ? "activo" : ""}" data-accion="${k}">${esc(t)}</button>`).join("")}</div>
      ${d.accion === "color" ? `<label class="campo corto">Color<input type="color" id="ej-color" value="${esc(d.color || "#ff0000")}"></label>` : ""}`;
  } else if (b.tipo === "look") {
    const n = Object.keys(d.canales || {}).length;
    cuerpo += `<p class="ayuda">Armá el look en el <b>Programador</b> (o dejá sonando lo que quieras) y capturalo.
      ${n ? `Este ejecutor tiene un look de ${n} canales.` : "Todavía no tiene look."}</p>
      <div class="ej-acciones">
        <button class="tecla" id="ej-capturar-prog">Capturar del programador</button>
        <button class="tecla" id="ej-capturar-salida">Capturar toda la salida</button></div>`;
  } else if (b.tipo === "escena") {
    cuerpo += `<label class="campo">Escena que dispara<select id="ej-escena">${escenas.map((x) =>
      `<option ${x === d.nombre ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>`;
  } else if (b.tipo === "efecto") {
    cuerpo += `
      <div class="ej-presets"><span class="rotulo">Empezar desde</span>${Object.keys(info.presets).map((p) =>
        `<button class="tecla chica ${d.preset === p ? "activo" : ""}" data-preset="${esc(p)}">${esc(p)}</button>`).join("")}</div>
      <div class="ej-capas">${d.capas.map((c, i) => `
        <div class="ej-capa" data-i="${i}">
          <select data-k="atributo">${info.atributos.map((a) => `<option value="${a}" ${a === c.atributo ? "selected" : ""}>${NOMBRE_ATR[a] || a}</option>`).join("")}</select>
          <select data-k="forma">${info.formas.map((f) => `<option value="${f}" ${f === c.forma ? "selected" : ""}>${NOMBRE_FORMA[f] || f}</option>`).join("")}</select>
          <label>desfase <input type="range" min="0" max="1" step="0.05" value="${c.desfase}" data-k="desfase"></label>
          ${d.capas.length > 1 ? `<button data-quitar="${i}" aria-label="Quitar capa">✕</button>` : ""}
        </div>`).join("")}
        <button class="tecla chica" id="ej-capa-mas">+ Capa</button>
      </div>
      <div class="campos3">
        <label class="campo">Un ciclo dura<select id="ej-ciclo">${CICLOS.map(([v, t]) =>
          `<option value="${v}" ${Number(d.ciclo) === v ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label class="campo">Tamaño <input type="range" id="ej-tamano" min="0" max="1" step="0.05" value="${d.tamano}"></label>
        <label class="campo">Cómo se mueven entre sí<select id="ej-sincronia">${Object.entries(info.sincronias || {}).map(([v, t]) =>
          `<option value="${v}" ${(d.sincronia || "ola") === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
        ${luces.some((e) => e.tipo === "barra") ? `
        <label class="campo">Barras LED y matrix<select id="ej-pixeles">${Object.entries(info.repartos_pixel || {}).map(([v, t]) =>
          `<option value="${v}" ${(d.pixeles || "entera") === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>` : ""}
        ${(d.sincronia || "ola") === "ola" ? `
        <label class="campo">Separación de la ola <input type="range" id="ej-reparto" min="0" max="1" step="0.05" value="${d.reparto}"></label>` : ""}
        ${d.capas.some((c) => c.atributo === "pan" || c.atributo === "tilt") ? `
        <label class="campo">Espejo del movimiento<select id="ej-espejo">${Object.entries(info.espejos || {}).map(([v, t]) =>
          `<option value="${v}" ${(d.espejo || "ninguno") === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>` : ""}
        ${d.capas.some((c) => c.atributo === "color") ? `
        <label class="campo">Color A (vacío = arcoíris)<input type="color" id="ej-c1" value="${esc(d.colores?.[0] || "#ff0040")}"></label>
        <label class="campo">Color B<input type="color" id="ej-c2" value="${esc(d.colores?.[1] || "#0060ff")}"></label>
        <label class="campo check"><input type="checkbox" id="ej-arcoiris" ${(d.colores || []).length < 2 ? "checked" : ""}> Arcoíris en vez de dos colores</label>` : ""}
      </div>
      <div class="ej-luces"><span class="rotulo">Luces (ninguna marcada = todas) · de izquierda a derecha</span>
        <span class="ej-grupos">${[["", "Todas"], ...G.guardados().map((g) => [g.nombre, g.nombre])].map(([v, t]) =>
          `<button class="tecla chica" data-usar-grupo="${esc(v)}">${esc(t)}</button>`).join("")}</span>
        ${lucesOrdenadas.map((e) =>
        `<label class="campo check"><input type="checkbox" data-luz="${e.numero}" ${(d.luces || []).includes(e.numero) ? "checked" : ""}> ${esc(e.nombre)}</label>`).join("")}</div>
      ${d.espejo === "por_luz" ? `
      <div class="ej-espejo-luces"><span class="rotulo">Al revés en este efecto</span>${lucesEfecto.filter((e) =>
        e.tipo !== "laser" && e.canales.some((c) => c.atributo === "posicion.pan" || c.atributo === "posicion.tilt")).map((e) => `
        <label class="campo">${esc(e.nombre)}<select data-espejo-luz="${e.numero}">
          ${[["", "Normal"], ["pan", "Pan al revés"], ["tilt", "Tilt al revés"], ["ambos", "Pan y tilt al revés"]].map(([v, t]) =>
            `<option value="${v}" ${(d.espejo_luces || {})[e.numero] === v || (!v && !(d.espejo_luces || {})[e.numero]) ? "selected" : ""}>${t}</option>`).join("")}
        </select></label>`).join("")}</div>` : ""}
      <p class="ayuda">El efecto sigue el BPM (TAP o automático). Las mitades y las alternadas se cuentan de izquierda a
        derecha según dónde está cada luz en el escenario; con un número impar, la del medio no es de ninguna mitad.
        El espejo hace el mismo movimiento hacia el otro lado (pan reflejado), sin tocar cómo está montada la luz.
        En las barras LED y matrix el efecto puede recorrer los píxeles: todas en una sola tira, cada barra por su
        lado o cada barra entera como una luz más.</p>`;
  }
  cuerpo += `<footer class="mapeo-pie">
      <button class="tecla" id="ej-vaciar">Vaciar ejecutor</button>
      <span class="guardado" id="ej-estado"></span>
      <button class="tecla guardar" id="ej-guardar">Guardar</button></footer>`;
  $("ejec-editor").innerHTML = cuerpo;
  conectarEditor();
}

function conectarEditor() {
  const b = borrador, d = b.datos;
  $("ej-nombre").onchange = () => { b.nombre = $("ej-nombre").value; };
  $("ej-tipo").onchange = () => { b.tipo = $("ej-tipo").value; b.datos = datosPorTipo(b.tipo); pintarEditor(); };
  if ($("ej-modo")) $("ej-modo").onchange = () => { b.modo = $("ej-modo").value; };
  document.querySelectorAll("[data-accion]").forEach((x) => x.onclick = () => { d.accion = x.dataset.accion; pintarEditor(); });
  if ($("ej-color")) $("ej-color").oninput = () => { d.color = $("ej-color").value; };
  if ($("ej-escena")) $("ej-escena").onchange = () => { d.nombre = $("ej-escena").value; };
  if ($("ej-capturar-prog")) $("ej-capturar-prog").onclick = () => capturar("programador");
  if ($("ej-capturar-salida")) $("ej-capturar-salida").onclick = () => capturar("salida");
  document.querySelectorAll("[data-preset]").forEach((x) => x.onclick = () => {
    b.datos = { ...structuredClone(info.presets[x.dataset.preset]), preset: x.dataset.preset, luces: d.luces || [],
                pixeles: d.pixeles || "entera" };
    if (!b.nombre) b.nombre = "";
    pintarEditor();
  });
  document.querySelectorAll(".ej-capa").forEach((fila) => {
    const c = d.capas[Number(fila.dataset.i)];
    fila.querySelectorAll("[data-k]").forEach((el) => el.addEventListener("change", () => {
      c[el.dataset.k] = el.type === "range" ? Number(el.value) : el.value;
      if (el.dataset.k === "atributo") pintarEditor();
    }));
  });
  document.querySelectorAll("[data-quitar]").forEach((x) => x.onclick = () => { d.capas.splice(Number(x.dataset.quitar), 1); pintarEditor(); });
  if ($("ej-capa-mas")) $("ej-capa-mas").onclick = () => { d.capas.push({ atributo: "intensidad", forma: "seno", desfase: 0 }); pintarEditor(); };
  if ($("ej-ciclo")) $("ej-ciclo").onchange = () => { d.ciclo = Number($("ej-ciclo").value); };
  if ($("ej-tamano")) $("ej-tamano").oninput = () => { d.tamano = Number($("ej-tamano").value); };
  if ($("ej-reparto")) $("ej-reparto").oninput = () => { d.reparto = Number($("ej-reparto").value); };
  if ($("ej-pixeles")) $("ej-pixeles").onchange = () => { d.pixeles = $("ej-pixeles").value; };
  if ($("ej-sincronia")) $("ej-sincronia").onchange = () => { d.sincronia = $("ej-sincronia").value; pintarEditor(); };
  if ($("ej-espejo")) $("ej-espejo").onchange = () => { d.espejo = $("ej-espejo").value; pintarEditor(); };
  document.querySelectorAll("[data-espejo-luz]").forEach((s) => s.onchange = () => {
    d.espejo_luces = { ...(d.espejo_luces || {}) };
    if (s.value) d.espejo_luces[s.dataset.espejoLuz] = s.value; else delete d.espejo_luces[s.dataset.espejoLuz];
  });
  document.querySelectorAll("[data-usar-grupo]").forEach((x) => x.onclick = () => {
    const g = C.grupos.guardados().find((y) => y.nombre === x.dataset.usarGrupo);
    d.luces = g ? [...g.luces] : [];
    pintarEditor();
  });
  const colores = () => {
    d.colores = $("ej-arcoiris").checked ? [] : [$("ej-c1").value, $("ej-c2").value];
  };
  if ($("ej-arcoiris")) { $("ej-arcoiris").onchange = colores; $("ej-c1").oninput = colores; $("ej-c2").oninput = colores; }
  document.querySelectorAll("[data-luz]").forEach((x) => x.onchange = () => {
    d.luces = [...document.querySelectorAll("[data-luz]:checked")].map((y) => Number(y.dataset.luz));
    if (d.espejo === "por_luz") pintarEditor();          // la lista de «al revés» sigue a las luces elegidas
  });
  $("ej-vaciar").onclick = () => { enviar({ tipo: "ejecutor_vaciar", numero: editando }); $("ejec-dialogo").close(); };
  $("ej-guardar").onclick = guardar;
}

function capturar(origen) {
  enviar({ tipo: "ejecutor_capturar", numero: editando, origen, nombre: $("ej-nombre").value });
  $("ej-estado").textContent = "Look capturado";
  borrador.tipo = "look";
}

function guardar() {
  const b = borrador;
  if (b.tipo === "look") {               // el look ya se guardó al capturarlo; acá sólo nombre/modo
    enviar({ tipo: "ejecutor_config", numero: editando, nombre: b.nombre, modo: b.modo });
  } else {
    enviar({ tipo: "ejecutor_config", numero: editando, nombre: b.nombre, tipo_ejecutor: b.tipo,
             modo: b.tipo === "escena" ? "flash" : b.modo, datos: b.datos });
  }
  $("ejec-dialogo").close();
}

$("ejec-cerrar").onclick = () => $("ejec-dialogo").close();
function plegar(plegada) {
  document.body.classList.toggle("ejec-plegados", plegada);
  $("ejec-plegar").textContent = plegada ? "Ejecutores ▴" : "Ejecutores ▾";
}
$("ejec-plegar").onclick = () => {
  const plegada = !document.body.classList.contains("ejec-plegados");
  localStorage.setItem("ejecutores-plegados", plegada ? "1" : "0");     // elegido a mano: se respeta
  plegar(plegada);
};
/** Sin preferencia guardada: plegada mientras estén todos vacíos (deja lugar a la pantalla). */
function plegarSola() {
  const elegido = localStorage.getItem("ejecutores-plegados");
  if (elegido === "1" || elegido === "0") return plegar(elegido === "1");
  plegar(lista.length > 0 && lista.every((e) => e.tipo === "vacio"));
}
plegarSola();

window.addEventListener("dmx-ejecutores", (ev) => {
  lista = ev.detail;
  plegarSola();
  if (!$("ejec-fila").contains(document.activeElement) || document.activeElement.type !== "range") pintarFila();
  else lista.forEach((e) => {                 // mientras se arrastra un fader, sólo actualizar los LED
    const caja = $("ejec-fila").querySelector(`[data-n="${e.numero}"]`);
    if (caja) caja.classList.toggle("activo", e.activo);
  });
});
window.addEventListener("dmx-estado", (ev) => {
  if (ev.detail.ejecutores_info) info = ev.detail.ejecutores_info;
  if (ev.detail.ejecutores) { lista = ev.detail.ejecutores; pintarFila(); plegarSola(); }
});
if (C.ultimoEstado) {
  info = C.ultimoEstado.ejecutores_info || info;
  lista = C.ultimoEstado.ejecutores || [];
  pintarFila();
  plegarSola();
}
}
