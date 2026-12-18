"use strict";
// Deshacer / versiones, Monitor DMX, editor de escena ágil (en el Programador) e
// importación de perfiles (Biblioteca).
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const COLORES_EQ = ["#4cc3ff", "#ff3d7f", "#8be06a", "#b48cff", "#ffb04a", "#36d6c3", "#ff6b4a", "#e3e36a"];

// =========================================================== deshacer / versiones

$("deshacer").onclick = () => C.enviar({ tipo: "deshacer" });
document.addEventListener("keydown", (ev) => {
  if (ev.ctrlKey && (ev.key === "z" || ev.key === "Z") && !/INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) {
    ev.preventDefault();
    C.enviar({ tipo: "deshacer" });
  }
});
$("versiones-abrir").onclick = () => { $("versiones-dialogo").showModal(); C.enviar({ tipo: "versiones_lista" }); };
$("versiones-cerrar").onclick = () => $("versiones-dialogo").close();
window.addEventListener("dmx-versiones", (ev) => {
  const lista = ev.detail.lista || [];
  $("versiones-lista").innerHTML = lista.length ? lista.map((v, i) => `
    <div class="version-fila"><span>${i === 0 ? "<b>Actual</b> · " : ""}${esc(v.fecha)}</span>
      ${i === 0 ? "" : `<button class="tecla chica" data-archivo="${esc(v.archivo)}">Volver a esta</button>`}</div>`).join("")
    : `<p class="ayuda">Todavía no hay versiones.</p>`;
  $("versiones-lista").querySelectorAll("[data-archivo]").forEach((b) =>
    b.onclick = () => C.enviar({ tipo: "version_restaurar", archivo: b.dataset.archivo }));
});

// =========================================================== monitor DMX

const historial = [];           // paquetes por segundo de los últimos 2 minutos
let ultimaInterfaz = null;
let monUniverso = 1;            // universo que se mira (la grilla es de 512)

function elegirUniversoMonitor(u) {
  monUniverso = u;
  pintarGrilla();
  pintarValores(C.estado.salida);
}

function pintarGrilla() {
  const patch = C.estado.patch || [];
  const base = (monUniverso - 1) * 512;
  // canal global (universo 2 empieza en 513): «inicio»/«fin» los manda el servidor
  const dueño = (g) => patch.find((e) => (e.inicio ?? e.direccion) <= g && g <= (e.fin ?? e.ultimo));
  C.pintarUniversos($("universo-monitor"), monUniverso, elegirUniversoMonitor);
  let html = "";
  for (let c = 1; c <= 512; c++) {
    const e = dueño(base + c);
    const k = e ? patch.indexOf(e) : -1;
    const canal = e && e.canales[c - e.direccion];
    const r = C.rotulo(c, monUniverso);
    const titulo = e ? `${r} · ${e.nombre} · ${canal ? canal.nombre : "reservado"}` : `${r} · libre`;
    html += `<button class="mon-celda ${e ? "ocupada" : ""}" data-c="${base + c}" style="${e ? `--c:${COLORES_EQ[k % COLORES_EQ.length]}` : ""}" title="${esc(titulo)}"><i>${c}</i><b></b></button>`;
  }
  $("mon-grilla").innerHTML = html;
  // referencias: qué luz es cada color y sus canales
  let refs = $("mon-referencias");
  if (!refs) {
    refs = document.createElement("div");
    refs.id = "mon-referencias"; refs.className = "mon-referencias";
    $("mon-grilla").before(refs);
  }
  refs.innerHTML = patch.filter((e) => e.perfil && (e.universo || 1) === monUniverso).map((e, k) =>
    `<span style="--c:${COLORES_EQ[patch.indexOf(e) % COLORES_EQ.length]}"><i></i>${esc(e.nombre)}
     <small>${C.rotulo(e.direccion, e.universo || 1)}–${e.ultimo}</small></span>`).join("") +
    `<span class="mon-ayuda">Tocá un canal para probarlo en Canales</span>`;
  $("mon-grilla").querySelectorAll(".mon-celda").forEach((b) => {
    b.onclick = () => {
      // probar un canal: ir a Canales en el banco de ese canal
      window.dispatchEvent(new CustomEvent("dmx-ir-canal", { detail: Number(b.dataset.c) }));
    };
    // qué capa le da el valor (al pasar el mouse, o al tocar y mantener en pantalla táctil)
    b.onpointerenter = () => { celdaMirada = b; contarOrigen(); };
    b.onfocus = b.onpointerenter;
  });
  origenes = [];
}

// ----- de dónde sale el valor de cada canal (Consola.origenes, una vez por segundo)
let origenes = [], nombresCapa = {}, celdaMirada = null;
function contarOrigen() {
  const b = celdaMirada;
  if (!b || !b.isConnected) return;
  const g = Number(b.dataset.c), i = (g - 1) % 512;
  const v = C.estado.salida[g - 1] || 0;
  const o = origenes[i];
  const quien = o ? (nombresCapa[o] || o) : "nadie (sale 0)";
  $("mon-origen").innerHTML = `<b>${esc(b.title)}</b> = ${v} — ${v || o ? `lo da: <b>${esc(quien)}</b>` : "apagado"}`;
}
window.addEventListener("dmx-origen", (ev) => {
  const m = ev.detail;
  if (m.universo !== monUniverso) return;
  origenes = m.origen || [];
  nombresCapa = m.nombres || {};
  const celdas = $("mon-grilla").children;
  if (celdas.length === 512) {
    for (let i = 0; i < 512; i++) {
      const o = origenes[i] || "";
      if (celdas[i].dataset.o !== o) celdas[i].dataset.o = o;
    }
  }
  contarOrigen();
});
setInterval(() => {
  if (C.estado.vista === "monitor" && !document.hidden) C.enviar({ tipo: "origen_pedir", universo: monUniverso });
}, 1000);

function pintarValores(valores) {
  const celdas = $("mon-grilla").children;
  if (celdas.length !== 512) return;
  const base = (monUniverso - 1) * 512;
  for (let i = 0; i < 512; i++) {
    const v = valores[base + i] || 0;
    const b = celdas[i].lastChild;
    if (b.textContent !== String(v)) {
      b.textContent = v ? v : "";
      celdas[i].style.setProperty("--v", v / 255);
    }
  }
}

function pintarEnlace(s) {
  if (!s) return;
  ultimaInterfaz = s;
  $("mon-salida").textContent = s.nombre;
  $("mon-totales").innerHTML = [
    [s.conectada ? "Sí" : "No", "conectada"], [`${Math.round(s.tramas_s)}/${s.tasa_actual ?? s.tasa}`, "paquetes por s"],
    [s.cortes ?? 0, "cortes"], [s.atorones ?? 0, "atorones"], [s.tramas_enviadas ?? 0, "enviados"],
  ].map(([v, t]) => `<div class="total"><b>${esc(v)}</b><span>${t}</span></div>`).join("");
  // Art-Net / sACN por universo (se configuran en Conexión)
  $("mon-red").innerHTML = (s.extra || []).map((x) =>
    `<span>Universo <b>${esc(x.universo_consola ?? 1)}</b> → ${esc(x.nombre)} · ${x.error ? `<b>${esc(x.error)}</b>` : `${esc(x.tramas_enviadas ?? 0)} enviados`}</span>`).join("");
}

function pintarGrafico() {
  const cv = $("mon-grafico");
  const dpr = window.devicePixelRatio || 1;
  const ancho = cv.clientWidth || 600, alto = cv.clientHeight || 90;
  cv.width = ancho * dpr; cv.height = alto * dpr;
  const g = cv.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, ancho, alto);
  const tasa = ultimaInterfaz ? (ultimaInterfaz.tasa || 0) : 0;
  const maximo = Math.max(10, tasa * 1.25, ...historial.map((x) => x.v));
  const y = (v) => alto - 6 - (v / maximo) * (alto - 16);
  const x = (i) => ancho - 44 - (historial.length - 1 - i) * ((ancho - 50) / 120);
  // grilla: una línea cada 30 s y la escala a la derecha
  g.strokeStyle = "rgba(255,255,255,.06)"; g.lineWidth = 1;
  for (let s = 0; s <= 120; s += 30) { const px = ancho - 44 - s * ((ancho - 50) / 120); g.beginPath(); g.moveTo(px, 4); g.lineTo(px, alto - 4); g.stroke(); }
  g.fillStyle = "#8b92a0"; g.font = "11px 'Barlow SC', sans-serif"; g.textAlign = "left";
  g.fillText(`${Math.round(maximo)}/s`, ancho - 38, 14);
  g.fillText("0", ancho - 38, alto - 6);
  g.textAlign = "center";
  [["−2 min", 120], ["−1 min", 60], ["ahora", 0]].forEach(([t, s]) => g.fillText(t, ancho - 44 - s * ((ancho - 50) / 120), alto - 2));
  // velocidad elegida (línea punteada de referencia)
  if (tasa) {
    g.setLineDash([4, 4]); g.strokeStyle = "rgba(255,195,122,.45)";
    g.beginPath(); g.moveTo(6, y(tasa)); g.lineTo(ancho - 44, y(tasa)); g.stroke(); g.setLineDash([]);
  }
  // cortes: franjas rojas
  g.fillStyle = "rgba(255,75,75,.55)";
  historial.forEach((m, i) => { if (m.corte) g.fillRect(x(i) - 1.5, 4, 3, alto - 8); });
  // paquetes por segundo: área verde
  if (historial.length > 1) {
    g.beginPath(); g.moveTo(x(0), y(0));
    historial.forEach((m, i) => g.lineTo(x(i), y(m.v)));
    g.lineTo(x(historial.length - 1), y(0)); g.closePath();
    g.fillStyle = "rgba(53,208,127,.12)"; g.fill();
    g.beginPath();
    historial.forEach((m, i) => (i ? g.lineTo(x(i), y(m.v)) : g.moveTo(x(i), y(m.v))));
    g.strokeStyle = "#35d07f"; g.lineWidth = 2; g.stroke();
  }
  // aclaración: sin cambios no se manda nada (no es un corte)
  const ultimos = historial.slice(-5);
  if (!historial.length || (ultimos.every((m) => m.v < 0.5) && ultimaInterfaz && ultimaInterfaz.conectada)) {
    g.fillStyle = "#8b92a0"; g.textAlign = "center"; g.font = "13px 'Barlow SC', sans-serif";
    g.fillText(historial.length ? "Sin cambios en las luces: la consola no manda nada hasta que algo cambie (no es un corte)"
      : "Juntando datos del enlace…", (ancho - 44) / 2, alto / 2);
  }
}

let cortesPrevios = null;
setInterval(() => {                         // una muestra por segundo para el gráfico
  const s = ultimaInterfaz;
  if (!s) return;
  const corte = cortesPrevios !== null && (s.cortes ?? 0) > cortesPrevios;
  cortesPrevios = s.cortes ?? 0;
  historial.push({ v: s.tramas_s || 0, corte });
  if (historial.length > 120) historial.shift();
  if (C.estado.vista === "monitor") pintarGrafico();
}, 1000);

window.addEventListener("dmx-salida", () => pintarValores(C.estado.salida));       // todos los universos
window.addEventListener("dmx-interfaz", (ev) => {
  ultimaInterfaz = ev.detail;
  if (C.estado.vista === "monitor") pintarEnlace(ev.detail);
});
window.addEventListener("dmx-estado", (ev) => { pintarGrilla(); pintarEnlace(ev.detail.salida); });
if (C.ultimoEstado) pintarEnlace(C.ultimoEstado.salida);
window.addEventListener("dmx-vista", (ev) => { if (ev.detail === "monitor") { pintarGrilla(); pintarValores(C.estado.salida); pintarGrafico(); } });

// =========================================================== editor de escena ágil

let escenaEd = localStorage.getItem("escena-editando") || "";
let pasoSel = null;

function propias() { return C.ultimoEstado?.escenas?.propias || []; }

function pintarEditorEscena() {
  const caja = $("editor-escena");
  const lista = propias();
  const e = lista.find((x) => x.nombre === escenaEd);
  const pasos = e ? e.pasos : [];
  caja.innerHTML = `
    <div class="ed-cabecera">
      <h3>Escena</h3>
      <input id="ed-nombre" list="ed-lista" value="${esc(escenaEd)}" placeholder="Nombre (nueva o existente)" maxlength="40">
      <datalist id="ed-lista">${lista.map((x) => `<option value="${esc(x.nombre)}">`).join("")}</datalist>
      <label>dura <input type="number" id="ed-dur" min="0.1" step="0.5" value="${localStorage.getItem("ed-dur") || 4}"> s</label>
      <label>fundido <input type="number" id="ed-fun" min="0" step="0.5" value="${localStorage.getItem("ed-fun") || 1}"> s</label>
      <button class="tecla guardar" id="ed-mas">+ Paso con lo que se ve</button>
      ${pasoSel !== null && pasoSel < pasos.length ? `<button class="tecla" id="ed-actualizar">↻ Actualizar paso ${pasoSel + 1}</button>` : ""}
      <span class="ed-sep"></span>
      ${e ? `<button class="tecla" id="ed-play">▶ Reproducir</button>` : ""}
      <button class="tecla" id="ed-stop">■ Quitar escena</button>
      <button class="tecla" id="ed-soltar">Soltar programador</button>
    </div>
    <div class="ed-pasos">${pasos.length ? pasos.map((p, i) => `
      <div class="ed-paso ${i === pasoSel ? "elegido" : ""}" data-i="${i}" title="Tocá para cargarlo en el programador y retocarlo">
        <div class="ed-num">${i + 1}</div>
        <div class="ed-colores">${(p.colores || []).map((c) => `<span style="background:${esc(c)}"></span>`).join("")}</div>
        <div class="ed-tiempos">${p.duracion}s · ${p.fundido}s</div>
        <div class="ed-acciones">
          <button data-a="izq" aria-label="Mover antes">←</button><button data-a="der" aria-label="Mover después">→</button>
          <button data-a="dup" aria-label="Duplicar">⧉</button><button data-a="borrar" aria-label="Borrar">✕</button>
        </div>
      </div>`).join("") : `<p class="ayuda">Elegí luces abajo, poneles color/posición y tocá «+ Paso con lo que se ve». Repetí para cada paso.</p>`}</div>`;
  const nombre = () => $("ed-nombre").value.trim();
  $("ed-nombre").onchange = () => { escenaEd = nombre(); localStorage.setItem("escena-editando", escenaEd); pasoSel = null; pintarEditorEscena(); };
  $("ed-dur").onchange = () => localStorage.setItem("ed-dur", $("ed-dur").value);
  $("ed-fun").onchange = () => localStorage.setItem("ed-fun", $("ed-fun").value);
  const tiempos = () => ({ duracion: Number($("ed-dur").value) || 4, fundido: Number($("ed-fun").value) || 0 });
  $("ed-mas").onclick = () => {
    if (!nombre()) { $("ed-nombre").focus(); C.avisar("Poné un nombre a la escena"); return; }
    escenaEd = nombre(); localStorage.setItem("escena-editando", escenaEd);
    C.enviar({ tipo: "propia_grabar", nombre: escenaEd, origen: "salida", ...tiempos() });
    pasoSel = (pasos.length);
  };
  if ($("ed-actualizar")) $("ed-actualizar").onclick = () =>
    C.enviar({ tipo: "propia_grabar", nombre: escenaEd, origen: "salida", reemplazar: pasoSel,
               duracion: pasos[pasoSel].duracion, fundido: pasos[pasoSel].fundido });
  if ($("ed-play")) $("ed-play").onclick = () => { C.enviar({ tipo: "prog_limpiar" }); C.enviar({ tipo: "escena_activar", nombre: escenaEd }); };
  $("ed-stop").onclick = () => C.enviar({ tipo: "escena_detener" });
  $("ed-soltar").onclick = () => C.enviar({ tipo: "prog_limpiar" });
  caja.querySelectorAll(".ed-paso").forEach((tarjeta) => {
    const i = Number(tarjeta.dataset.i);
    tarjeta.onclick = (ev) => {
      const a = ev.target.dataset?.a;
      if (a === "izq") return C.enviar({ tipo: "propia_paso", nombre: escenaEd, indice: i, mover: -1 });
      if (a === "der") return C.enviar({ tipo: "propia_paso", nombre: escenaEd, indice: i, mover: 1 });
      if (a === "dup") return C.enviar({ tipo: "propia_duplicar", nombre: escenaEd, indice: i });
      if (a === "borrar") { pasoSel = null; return C.enviar({ tipo: "propia_paso", nombre: escenaEd, indice: i, borrar: true }); }
      pasoSel = i;
      C.enviar({ tipo: "escena_detener" });            // que no se mezcle con otra escena
      C.enviar({ tipo: "propia_cargar_programador", nombre: escenaEd, indice: i });
      pintarEditorEscena();
    };
  });
}

let firmaEd = "";
window.addEventListener("dmx-escenas", () => {
  const f = JSON.stringify(propias());
  if (f !== firmaEd && !$("editor-escena").contains(document.activeElement)) { firmaEd = f; pintarEditorEscena(); }
});
if (C.ultimoEstado) pintarEditorEscena();

// =========================================================== importar perfiles

$("bib-importar").addEventListener("change", async () => {
  const archivo = $("bib-importar").files[0];
  if (!archivo) return;
  if (/\.(pff|fxt)$/i.test(archivo.name)) {
    // Freestyler: .pff es binario y .fxt viene en Windows-1252 → se manda en base64
    const bytes = new Uint8Array(await archivo.arrayBuffer());
    let binario = "";
    for (let i = 0; i < bytes.length; i += 0x8000) binario += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    C.enviar({ tipo: "perfil_importar", archivo: archivo.name, base64: btoa(binario) });
  } else {
    C.enviar({ tipo: "perfil_importar", archivo: archivo.name, contenido: await archivo.text() });
  }
  $("bib-importar").value = "";
});
window.addEventListener("dmx-perfil_importado", (ev) => {
  // abrir el perfil importado en el editor de la Biblioteca para revisarlo y guardarlo
  window.dispatchEvent(new CustomEvent("dmx-bib-nuevo", { detail: ev.detail.perfil }));
});

// =========================================================== catálogo de luces
// Miles de perfiles traídos de otras bibliotecas (herramientas/importar_catalogo.py):
// se busca por marca, modelo o función y con un toque se abre en el editor para guardarlo.

const NOMBRE_TIPO_CAT = { par: "PAR", cabeza_movil: "Cabeza", laser: "Láser", barra: "Barra", estrobo: "Estrobo", humo: "Humo", otro: "Otro" };
let tipoCatalogo = "", esperaCatalogo = 0;
function buscarCatalogo() {
  clearTimeout(esperaCatalogo);
  esperaCatalogo = setTimeout(() => C.enviar({ tipo: "catalogo_buscar", texto: $("cat-buscar").value, tipo_luz: tipoCatalogo }), 180);
}
$("cat-buscar").addEventListener("input", buscarCatalogo);
document.querySelectorAll("#cat-tipos [data-tipo]").forEach((b) => b.onclick = () => {
  tipoCatalogo = b.dataset.tipo;
  document.querySelectorAll("#cat-tipos [data-tipo]").forEach((x) => x.classList.toggle("activo", x === b));
  buscarCatalogo();
});
window.addEventListener("dmx-catalogo", (ev) => {
  const r = ev.detail;
  $("cat-total").textContent = r.en_catalogo ? `${r.en_catalogo} luces` : "";
  if (!r.en_catalogo) {
    $("cat-resultados").innerHTML = `<p class="ayuda">El catálogo está vacío. Se llena con
      <code>herramientas\\importar_catalogo.py CARPETA</code> (bibliotecas de QLC+, Open Fixture Library o Freestyler).</p>`;
    return;
  }
  $("cat-resultados").innerHTML = (r.resultados.length ? r.resultados.map((e) => `
    <button class="cat-item" data-id="${esc(e.id)}" title="${esc(e.archivo)}">
      <b>${esc(e.fabricante)} · ${esc(e.modelo)}</b>
      <span>${NOMBRE_TIPO_CAT[e.tipo] || e.tipo} · ${e.canales} canales</span>
    </button>`).join("") : `<p class="ayuda">No hay luces con «${esc(r.texto)}».</p>`)
    + (r.total > r.resultados.length ? `<p class="ayuda">Mostrando ${r.resultados.length} de ${r.total}: escribí algo más.</p>` : "");
  $("cat-resultados").querySelectorAll(".cat-item").forEach((b) => b.onclick = () => C.enviar({ tipo: "catalogo_traer", id: b.dataset.id }));
});
window.addEventListener("dmx-vista", (ev) => { if (ev.detail === "biblioteca" && !$("cat-resultados").children.length) buscarCatalogo(); });
if (C.estado.vista === "biblioteca") buscarCatalogo();
}
