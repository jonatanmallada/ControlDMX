"use strict";
// Celular / tablet: control liviano de la consola por el mismo WebSocket que la pantalla.
// Manda exactamente los mismos mensajes que la consola (escena_activar, tempo_tap,
// blackout, ejecutor_presionar/soltar, gran_master, prog_poner…).
{
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const est = {
  escenas: null, ejecutores: [], gm: 255, blackout: false, patch: [],
  pestana: localStorage.getItem("movil-pestana") || "escenas",
  elegidas: new Set(JSON.parse(localStorage.getItem("movil-cabezas") || "[]")),
  favoritas: new Set(JSON.parse(localStorage.getItem("movil-favoritas") || "[]")),
};
let ws = null;

// ------------------------------------------------------------------ conexión

function conectar() {
  ws = new WebSocket(`ws://${location.host}/ws?desde=celular`);    // el registro de escenas dice «celular»
  ws.onopen = () => { $("m-led").classList.add("ok"); avisar(""); };
  ws.onmessage = (e) => recibir(JSON.parse(e.data));
  ws.onclose = () => {
    $("m-led").classList.remove("ok");
    avisar("Sin conexión con la consola — reintentando…");
    setTimeout(conectar, 1500);
  };
}
function enviar(m) { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(m)); }

// un mensaje por cuadro al arrastrar (faders, pad)
const pendientes = new Map();
let programado = false;
function enviarPronto(clave, m) {
  pendientes.set(clave, m);
  if (programado) return;
  programado = true;
  requestAnimationFrame(() => { pendientes.forEach(enviar); pendientes.clear(); programado = false; });
}

let avisoHasta = 0;
function avisar(t, segundos = 0) {
  $("m-aviso").textContent = t;
  $("m-aviso").hidden = !t;
  avisoHasta = segundos ? Date.now() + segundos * 1000 : 0;
  if (segundos) setTimeout(() => { if (Date.now() >= avisoHasta) $("m-aviso").hidden = true; }, segundos * 1000 + 50);
}

function recibir(m) {
  if (m.tipo === "estado") {
    est.gm = m.gran_master; est.blackout = m.blackout; est.patch = m.patch || [];
    if (m.ejecutores) est.ejecutores = m.ejecutores;
    if (m.escenas) est.escenas = m.escenas;
    pintarTodo();
  } else if (m.tipo === "escenas" || (m.tipo === "salida" && m.escenas)) {
    // el refresco periódico no repite la lista de escenas (no cambia): se conserva
    if (!m.escenas.lista && est.escenas) { m.escenas.lista = est.escenas.lista; m.escenas.catalogo = est.escenas.catalogo; }
    est.escenas = m.escenas;
    pintarEscenas();
    pintarGrupos();
  } else if (m.tipo === "grupo_escenas_creado") {
    if (G.esperandoCreado) { G.esperandoCreado = false; G.abrir = m.nombre; }   // se abre cuando llegue el grupo
  } else if (m.tipo === "grupo_escenas_renombrado") {
    if (G.renombrando) { G.editando = m.nombre; G.renombrando = false; }
  } else if (m.tipo === "ejecutores") {
    est.ejecutores = m.ejecutores || [];
    pintarEjecutores();
  } else if (m.tipo === "error") {
    avisar(m.texto, 4);
    if (G.renombrando) { G.renombrando = false; const n = $("g-nombre"); if (n && G.editando) n.value = G.editando; }
    G.esperandoCreado = false;
  }
}

// --------------------------------------------------------------- pestañas

function mostrar(p) {
  est.pestana = p;
  localStorage.setItem("movil-pestana", p);
  for (const id of ["escenas", "grupos", "ejecutores", "master", "posicion"]) $(`p-${id}`).hidden = id !== p;
  [...$("m-pestanas").children].forEach((b) => b.classList.toggle("activo", b.dataset.p === p));
}
[...$("m-pestanas").children].forEach((b) => b.onclick = () => mostrar(b.dataset.p));

// ------------------------------------------------------------------ arriba

$("m-tap").addEventListener("pointerdown", () => enviar({ tipo: "tempo_tap" }));
$("m-blackout").onclick = () => enviar({ tipo: "blackout", valor: !est.blackout });
$("m-go").onclick = () => enviar({ tipo: "cue_go" });
$("m-atras").onclick = () => enviar({ tipo: "cue_atras" });
$("m-cola-play").onclick = () => enviar({ tipo: "cola_reproducir" });
$("m-cola-sig").onclick = () => enviar({ tipo: "cola_siguiente" });
$("m-quitar").onclick = () => enviar({ tipo: "escena_detener" });

// pulso al ritmo del BPM (de adorno: la fase real la lleva la consola)
let pulsoBpm = 0, pulsoTimer = 0;
function pulso(bpm) {
  if (!bpm || bpm === pulsoBpm) return;
  pulsoBpm = bpm;
  clearInterval(pulsoTimer);
  pulsoTimer = setInterval(() => {
    const i = $("m-pulso");
    i.classList.add("golpe");
    setTimeout(() => i.classList.remove("golpe"), 90);
  }, 60000 / bpm);
}

// ----------------------------------------------------------------- escenas

let firmaEscenas = "";
function tarjeta(nombre, detalle, colores) {
  const fav = est.favoritas.has(nombre);
  return `<button class="m-escena" data-nombre="${esc(nombre)}">${fav ? '<span class="m-fav">★</span>' : ""}
    ${esc(nombre)}${detalle ? `<small>${esc(detalle)}</small>` : ""}
    ${colores && colores.length ? `<span class="m-colores">${colores.slice(0, 6).map((c) => `<i style="background:${esc(c)}"></i>`).join("")}</span>` : ""}</button>`;
}

function pintarEscenas() {
  const e = est.escenas;
  if (!e) return;
  $("m-escena").textContent = e.activa || "Sin escena";
  document.querySelector(".m-vivo .m-rotulo").textContent = e.grupo_sonando ? `En vivo · grupo ${e.grupo_sonando}` : "En vivo";
  $("m-bpm").textContent = Number(e.bpm).toFixed(Number.isInteger(e.bpm) ? 0 : 1);
  pulso(e.bpm);
  const auto = Object.fromEntries((e.lista || []).map((x) => [x.nombre, x]));
  const propias = (e.propias || []).map((x) => x.nombre);
  const firma = JSON.stringify([e.cola, propias, (e.lista || []).length, [...est.favoritas]]);
  if (firma !== firmaEscenas) {
    firmaEscenas = firma;
    const detalle = (n) => (auto[n] ? `${auto[n].paleta} · ${auto[n].energia}` : "Mi escena");
    const colores = (n) => (auto[n] ? auto[n].colores : (e.propias.find((x) => x.nombre === n)?.pasos[0]?.colores || []));
    const grupo = (titulo, nombres) => nombres.length
      ? `<div class="m-grupo">${titulo}</div><div class="m-grilla">${nombres.map((n) => tarjeta(n, detalle(n), colores(n))).join("")}</div>` : "";
    const favs = [...est.favoritas].filter((n) => auto[n] || propias.includes(n));
    const cola = [...new Set((e.cola || []).map((x) => x.nombre))];
    const previo = $("m-escenas").querySelector("details");
    // abiertas si no hay nada arriba (o si ya estaban abiertas)
    const abierta = previo ? previo.open : !(cola.length || favs.length || propias.length);
    $("m-escenas").innerHTML =
      grupo("Cola", cola) +
      grupo("Favoritas", favs) +
      grupo("Mis escenas", propias) +
      `<details class="m-todas" ${abierta ? "open" : ""}><summary>Todas las automáticas (${(e.lista || []).length})</summary>
        <div class="m-grilla">${(e.lista || []).map((x) => tarjeta(x.nombre, `${x.paleta} · ${x.energia}`, x.colores)).join("")}</div></details>`;
    $("m-escenas").querySelectorAll(".m-escena").forEach(armarTarjeta);
  }
  $("m-escenas").querySelectorAll(".m-escena").forEach((b) => b.classList.toggle("activa", b.dataset.nombre === e.activa));
}

function armarTarjeta(b) {
  let timer = 0, largo = false;
  b.addEventListener("pointerdown", () => {
    largo = false;
    timer = setTimeout(() => {                    // apretado largo: favorita sí / no
      largo = true;
      const n = b.dataset.nombre;
      if (est.favoritas.has(n)) est.favoritas.delete(n); else est.favoritas.add(n);
      localStorage.setItem("movil-favoritas", JSON.stringify([...est.favoritas]));
      if (navigator.vibrate) navigator.vibrate(30);
      pintarEscenas();
    }, 600);
  });
  const cancelar = () => clearTimeout(timer);
  b.addEventListener("pointerup", cancelar);
  b.addEventListener("pointerleave", cancelar);
  b.addEventListener("pointercancel", cancelar);
  b.addEventListener("contextmenu", (ev) => ev.preventDefault());
  b.addEventListener("click", () => { if (!largo) enviar({ tipo: "escena_activar", nombre: b.dataset.nombre }); });
}

// ------------------------------------------------------------------ grupos
// Grupos de escenas en bucle (pedido 2026-12-19): lista con ▶ grande, editor con las
// escenas (buscar, filtros rápidos, quitar, ordenar arrastrando o con ↑↓) y los segundos
// por escena de 10 a 120. Los grupos viven en el show (grupos_escenas.py), no acá.

const MUESTRA = {
  rojo: "#ff2a2a", naranja: "#ff8c1a", amarillo: "#ffd400", verde: "#2bd94a", cian: "#1ad8e8", azul: "#2a5bff",
  violeta: "#8a3cff", rosa: "#ff3ca8", blanco: "#f4f1ea",
  dos: "linear-gradient(90deg, #ff2a2a 50%, #2a5bff 50%)",
  multicolor: "conic-gradient(#ff2a2a, #ffd400, #2bd94a, #1ad8e8, #2a5bff, #ff3ca8, #ff2a2a)",
};
const VEL_ICONO = { "Tranqui": "▁", "Media": "▃", "Rápida": "▅", "A fondo": "▇" };
const G = {
  editando: null,          // nombre del grupo abierto en el editor
  local: null,             // copia que se edita (manda sobre la del servidor mientras se toca)
  tocadoEn: 0,
  esperandoCreado: false, renombrando: false,
  filtro: { texto: "", energia: "", velocidad: "", color: "", fav: "" },
  finEn: 0, duracion: 0,   // cuenta regresiva local entre refrescos
};
const sinTildes = (t) => String(t).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const mmss = (s) => { s = Math.max(0, Math.round(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const grupos = () => (est.escenas && est.escenas.grupos) || [];
const grupoDe = (n) => grupos().find((x) => x.nombre === n);

function datosEscena(n) {
  const e = est.escenas || {};
  const a = (e.lista || []).find((x) => x.nombre === n);
  if (a) return { colores: a.colores, detalle: `${a.estilo || a.energia} · ${VEL_ICONO[a.velocidad] || ""} ${a.velocidad}` };
  const p = (e.propias || []).find((x) => x.nombre === n);
  return { colores: (p && p.pasos[0] && p.pasos[0].colores) || ["#5a5f6b", "#b0b6c2"], detalle: "Mi escena" };
}
const degradado = (c) => (c.length > 1 ? `linear-gradient(135deg, ${c.join(", ")})` : c[0] || "#333");

function franja(escenas) {
  if (!escenas.length) return '<span class="g-franja vacia"></span>';
  return `<span class="g-franja">${escenas.slice(0, 24).map((n) => `<i style="background:${degradado(datosEscena(n).colores.slice(0, 3))}"></i>`).join("")}</span>`;
}
const resumen = (g) => `${g.escenas.length} ${g.escenas.length === 1 ? "escena" : "escenas"} · ${g.segundos} s c/u · vuelta ${mmss(g.escenas.length * g.segundos)}`;

let firmaGrupos = "";
function pintarGrupos() {
  const e = est.escenas;
  if (!e) return;
  if (e.cola_activa && e.cola_restante != null) {
    G.finEn = performance.now() + e.cola_restante * 1000;
    G.duracion = (e.cola[e.cola_indice] || {}).duracion || 0;
  }
  pintarSonando();
  if (G.abrir && grupoDe(G.abrir)) { const n = G.abrir; G.abrir = null; abrirEditor(n); return; }
  if (G.editando !== null) {
    const g = grupoDe(G.editando);
    if (!g && !G.renombrando) { cerrarEditor(); avisar("El grupo se borró desde otra pantalla", 3); return; }
    // lo que llega del servidor reemplaza la copia local sólo si no se está tocando
    if (g && Date.now() - G.tocadoEn > 1500 && JSON.stringify(g) !== JSON.stringify(G.local)) {
      G.local = JSON.parse(JSON.stringify(g));
      pintarEditor(false);
    } else {
      marcarSonandoEnFilas();
    }
    return;
  }
  const firma = JSON.stringify([grupos(), e.grupo_sonando, (e.lista || []).length]);
  if (firma === firmaGrupos) return;
  firmaGrupos = firma;
  const lista = grupos();
  $("g-lista").innerHTML = lista.length ? lista.map((g) => {
    const suena = g.nombre === e.grupo_sonando;
    return `<article class="g-tarjeta ${suena ? "sonando" : ""}" data-n="${esc(g.nombre)}">
      <button class="g-info" data-a="editar" aria-label="Editar ${esc(g.nombre)}">
        <b>${esc(g.nombre)}</b><small>${resumen(g)}</small>${franja(g.escenas)}
      </button>
      <button class="g-play ${suena ? "stop" : ""}" data-a="${suena ? "parar" : "play"}"
        aria-label="${suena ? "Detener" : `Reproducir ${esc(g.nombre)} en bucle`}">${suena ? "■" : "▶"}</button>
    </article>`;
  }).join("") : '<div class="g-vacio"><b>Todavía no hay grupos</b>Armá uno con las escenas que van juntas (para la previa, para bailar…) y reproducilo en bucle.</div>';
  $("g-lista").querySelectorAll(".g-tarjeta").forEach((t) => t.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => {
    const n = t.dataset.n;
    if (b.dataset.a === "editar") abrirEditor(n);
    else if (b.dataset.a === "parar") enviar({ tipo: "cola_detener" });
    else reproducirGrupo(n);
  }));
}

function reproducirGrupo(n) {
  const g = grupoDe(n);
  if (g && !g.escenas.length) { avisar("El grupo no tiene escenas: tocá el grupo y agregale", 3); return; }
  enviar({ tipo: "grupo_escenas_reproducir", nombre: n });
  if (navigator.vibrate) navigator.vibrate(20);
}

let firmaSonando = "";
function pintarSonando() {
  const e = est.escenas, caja = $("g-sonando");
  const n = e.grupo_sonando;
  caja.hidden = !n;
  if (!n) { firmaSonando = ""; return; }
  const firma = JSON.stringify([n, e.activa, e.cola_indice, e.cola.length]);
  if (firma !== firmaSonando) {
    firmaSonando = firma;
    caja.innerHTML = `
      <div class="g-sonando-cab"><span class="g-eq" aria-hidden="true"><i></i><i></i><i></i></span>
        <div><span class="m-rotulo">Sonando en bucle</span><b>${esc(n)}</b></div>
        <span class="g-pos">${e.cola_indice + 1} de ${e.cola.length}</span></div>
      <div class="g-sonando-escena"><span>${esc(e.activa || "—")}</span><span id="g-s-falta"></span></div>
      <div class="g-barra"><div id="g-s-barra"></div></div>
      <div class="g-sonando-botones">
        <button class="m-tecla" id="g-s-stop">■ Detener</button>
        <button class="m-tecla" id="g-s-sig">⏭ Siguiente</button>
      </div>`;
    $("g-s-stop").onclick = () => enviar({ tipo: "cola_detener" });
    $("g-s-sig").onclick = () => enviar({ tipo: "cola_siguiente" });
  }
  cuenta();
}
function cuenta() {
  const f = $("g-s-falta");
  if (!f || $("g-sonando").hidden) return;
  const resta = Math.max(0, (G.finEn - performance.now()) / 1000);
  f.textContent = `quedan ${mmss(resta)}`;
  $("g-s-barra").style.width = `${G.duracion ? (1 - resta / G.duracion) * 100 : 0}%`;
}
setInterval(cuenta, 250);

$("g-nuevo").onclick = () => {
  G.esperandoCreado = true;
  enviar({ tipo: "grupo_escenas_crear", segundos: 30 });
};

// -------------------------------------------------------------- editor de grupo

function abrirEditor(n) {
  const g = grupoDe(n);
  if (!g) return;
  G.editando = n;
  G.local = JSON.parse(JSON.stringify(g));
  G.tocadoEn = 0;
  $("g-lista-vista").hidden = true;
  $("g-editor").hidden = false;
  pintarEditor(true);
  document.querySelector(".m-cuerpo").scrollTop = 0;
}
function cerrarEditor() {
  G.editando = null; G.local = null; firmaGrupos = "";
  $("g-editor").hidden = true;
  $("g-lista-vista").hidden = false;
  pintarGrupos();
}

function mandarEdicion(cambios) {
  G.tocadoEn = Date.now();
  Object.assign(G.local, cambios);
  enviar({ tipo: "grupo_escenas_editar", nombre: G.editando, ...cambios });
}

function pintarEditor(armar) {
  const g = G.local;
  if (armar || !$("g-filas")) {
    const cat = (est.escenas && est.escenas.catalogo) || { energias: [], velocidades: [], colores: [] };
    const chips = (clave, valores, rotulo = (v) => v) => `<div class="m-chips g-chips" data-f="${clave}">
      <span class="g-chips-rot">${clave === "energia" ? "Energía" : "Velocidad"}</span>
      <button data-v="" class="${G.filtro[clave] ? "" : "activo"}">Todas</button>
      ${valores.map((v) => `<button data-v="${esc(v)}" class="${G.filtro[clave] === v ? "activo" : ""}">${esc(rotulo(v))}</button>`).join("")}</div>`;
    $("g-editor").innerHTML = `
      <div class="g-ed-cab">
        <button class="m-tecla chica" id="g-volver" aria-label="Volver a los grupos">‹ Grupos</button>
        <input id="g-nombre" maxlength="40" aria-label="Nombre del grupo" enterkeyhint="done">
        <button class="g-play chico" id="g-ed-play" aria-label="Reproducir este grupo en bucle">▶</button>
      </div>
      <div class="g-seg">
        <div class="g-seg-cab"><span class="m-rotulo">Segundos por escena</span><b id="g-seg-v"></b><small id="g-vuelta"></small></div>
        <div class="g-seg-fila">
          <button class="m-tecla chica" id="g-seg-menos" aria-label="5 segundos menos">−5</button>
          <input type="range" min="10" max="120" step="5" id="g-seg" aria-label="Segundos por escena">
          <button class="m-tecla chica" id="g-seg-mas" aria-label="5 segundos más">+5</button>
        </div>
        <div class="g-seg-marcas"><span>10 s</span><span>1 min</span><span>2 min</span></div>
      </div>
      <div class="g-columnas">
        <section class="g-bloque">
          <div class="m-grupo" id="g-en-grupo"></div>
          <div class="g-filas" id="g-filas"></div>
        </section>
        <section class="g-bloque">
          <div class="m-grupo">Agregar escenas</div>
          <input type="search" id="g-buscar" placeholder="Buscar (nombre, estilo, ocasión…)" aria-label="Buscar escena" value="${esc(G.filtro.texto)}">
          <div class="m-chips g-chips" data-f="fav"><button data-v="" class="${G.filtro.fav ? "" : "activo"}">Todas</button><button data-v="1" class="${G.filtro.fav === "1" ? "activo" : ""}">★ Favoritas</button>${(est.escenas.propias || []).length ? `<button data-v="propias" class="${G.filtro.fav === "propias" ? "activo" : ""}">Mis escenas</button>` : ""}</div>
          ${chips("energia", cat.energias)}
          ${chips("velocidad", cat.velocidades, (v) => `${VEL_ICONO[v] || ""} ${v}`)}
          <div class="g-colores" data-f="color">
            <button data-v="" class="${G.filtro.color ? "" : "activo"}" aria-label="Todos los colores"><i style="background:linear-gradient(135deg,#555,#999)"></i></button>
            ${cat.colores.map((c) => `<button data-v="${c.clave}" class="${G.filtro.color === c.clave ? "activo" : ""}" aria-label="${esc(c.nombre)}" title="${esc(c.nombre)}"><i style="background:${MUESTRA[c.clave] || "#777"}"></i></button>`).join("")}
          </div>
          <div class="g-res-cab"><span id="g-cuenta"></span><button class="m-tecla chica" id="g-todas"></button></div>
          <div class="m-grilla g-resultados" id="g-resultados"></div>
        </section>
      </div>
      <button class="m-tecla chica g-borrar" id="g-borrar">Borrar grupo</button>`;
    $("g-volver").onclick = cerrarEditor;
    $("g-ed-play").onclick = () => reproducirGrupo(G.editando);
    const nombre = $("g-nombre");
    nombre.addEventListener("change", () => {
      const nuevo = nombre.value.trim();
      if (!nuevo || nuevo === G.editando) { nombre.value = G.editando; return; }
      G.renombrando = true;
      enviar({ tipo: "grupo_escenas_renombrar", nombre: G.editando, nuevo });
    });
    nombre.addEventListener("keydown", (ev) => { if (ev.key === "Enter") nombre.blur(); });
    const seg = $("g-seg");
    seg.addEventListener("input", () => { G.tocadoEn = Date.now(); G.local.segundos = Number(seg.value); pintarSegundos(); });
    seg.addEventListener("change", () => mandarEdicion({ segundos: Number(seg.value) }));
    const paso = (d) => {
      const v = Math.max(10, Math.min(120, Math.round((G.local.segundos + d) / 5) * 5));
      mandarEdicion({ segundos: v }); pintarSegundos();
    };
    $("g-seg-menos").onclick = () => paso(-5);
    $("g-seg-mas").onclick = () => paso(5);
    $("g-buscar").oninput = () => { G.filtro.texto = $("g-buscar").value; pintarResultados(); };
    $("g-editor").querySelectorAll("[data-f]").forEach((caja) => caja.querySelectorAll("button").forEach((b) => b.onclick = () => {
      const f = caja.dataset.f;
      if (f === "fav") G.filtro.fav = b.dataset.v;
      else G.filtro[f] = b.dataset.v;
      caja.querySelectorAll("button").forEach((x) => x.classList.toggle("activo", x === b));
      pintarResultados();
    }));
    $("g-todas").onclick = () => {
      const visibles = escenasFiltradas();
      if (!visibles.length) return;
      mandarEdicion({ escenas: [...G.local.escenas, ...visibles].slice(0, 200) });
      pintarFilas(); pintarResultados();
      avisar(`${visibles.length} ${visibles.length === 1 ? "escena agregada" : "escenas agregadas"}`, 2);
    };
    const borrar = $("g-borrar");
    borrar.onclick = () => {
      if (borrar.dataset.confirmar) { enviar({ tipo: "grupo_escenas_borrar", nombre: G.editando }); G.editando = null; cerrarEditor(); return; }
      borrar.dataset.confirmar = "1"; borrar.textContent = "Tocá otra vez para borrar"; borrar.classList.add("m-peligro", "activo");
      setTimeout(() => { if (!borrar.isConnected) return; delete borrar.dataset.confirmar; borrar.textContent = "Borrar grupo"; borrar.classList.remove("m-peligro", "activo"); }, 3500);
    };
    armarArrastre();
  }
  if (document.activeElement !== $("g-nombre")) $("g-nombre").value = G.editando;
  pintarSegundos();
  pintarFilas();
  pintarResultados();
}

function pintarSegundos() {
  const g = G.local;
  if (document.activeElement !== $("g-seg")) $("g-seg").value = g.segundos;
  $("g-seg-v").textContent = `${g.segundos} s`;
  $("g-vuelta").textContent = g.escenas.length ? `vuelta completa ${mmss(g.escenas.length * g.segundos)}` : "";
}

function pintarFilas() {
  const g = G.local;
  $("g-en-grupo").textContent = `En el grupo (${g.escenas.length})`;
  $("g-filas").innerHTML = g.escenas.length ? g.escenas.map((n, i) => {
    const d = datosEscena(n);
    return `<div class="g-fila" data-i="${i}">
      <span class="g-asa" aria-label="Arrastrar para ordenar">⠿</span>
      <span class="g-muestra" style="background:${degradado(d.colores.slice(0, 4))}"></span>
      <span class="g-fila-n"><b>${esc(n)}</b><small>${esc(d.detalle)}</small></span>
      <button data-a="subir" aria-label="Subir" ${i === 0 ? "disabled" : ""}>↑</button>
      <button data-a="bajar" aria-label="Bajar" ${i === g.escenas.length - 1 ? "disabled" : ""}>↓</button>
      <button data-a="quitar" class="quitar" aria-label="Quitar ${esc(n)}">✕</button>
    </div>`;
  }).join("") : '<div class="g-vacio chico">Tocá escenas de abajo para sumarlas. Se pasan en este orden y vuelve a empezar.</div>';
  $("g-filas").querySelectorAll(".g-fila button").forEach((b) => b.onclick = () => {
    const i = Number(b.closest(".g-fila").dataset.i), lista = [...G.local.escenas];
    if (b.dataset.a === "quitar") lista.splice(i, 1);
    if (b.dataset.a === "subir" && i > 0) [lista[i - 1], lista[i]] = [lista[i], lista[i - 1]];
    if (b.dataset.a === "bajar" && i < lista.length - 1) [lista[i + 1], lista[i]] = [lista[i], lista[i + 1]];
    mandarEdicion({ escenas: lista });
    pintarFilas(); pintarSegundos(); pintarResultados();
  });
  marcarSonandoEnFilas();
}

function marcarSonandoEnFilas() {
  const e = est.escenas, caja = $("g-filas");
  if (!caja) return;
  const suena = e.grupo_sonando === G.editando;
  $("g-ed-play").classList.toggle("sonando", suena);
  caja.querySelectorAll(".g-fila").forEach((f) => f.classList.toggle("suena", suena && f.querySelector("b").textContent === e.activa));
}

// ordenar arrastrando la manija ⠿ (la captura la toma la lista, que no se mueve)
function armarArrastre() {
  const caja = $("g-filas");
  let fila = null;
  caja.addEventListener("pointerdown", (ev) => {
    if (!ev.target.classList.contains("g-asa")) return;
    ev.preventDefault();
    fila = ev.target.closest(".g-fila");
    fila.classList.add("arrastrando");
    caja.setPointerCapture(ev.pointerId);
  });
  caja.addEventListener("pointermove", (ev) => {
    if (!fila) return;
    const otra = document.elementFromPoint(ev.clientX, ev.clientY)?.closest(".g-fila");
    if (!otra || otra === fila || otra.parentNode !== caja) return;
    const r = otra.getBoundingClientRect();
    caja.insertBefore(fila, ev.clientY > r.top + r.height / 2 ? otra.nextSibling : otra);
  });
  const soltar = () => {
    if (!fila) return;
    fila.classList.remove("arrastrando");
    fila = null;
    const orden = [...caja.querySelectorAll(".g-fila")].map((f) => Number(f.dataset.i));
    if (orden.some((v, i) => v !== i)) {
      mandarEdicion({ escenas: orden.map((i) => G.local.escenas[i]) });
      if (navigator.vibrate) navigator.vibrate(15);
    }
    pintarFilas();
  };
  caja.addEventListener("pointerup", soltar);
  caja.addEventListener("pointercancel", soltar);
}

function escenasFiltradas() {
  const e = est.escenas, f = G.filtro;
  const propias = (e.propias || []).map((p) => ({ nombre: p.nombre, propia: true }));
  let lista = f.fav === "propias" ? propias : [...propias, ...(e.lista || [])];
  if (f.fav === "1") lista = lista.filter((x) => est.favoritas.has(x.nombre));
  const otros = f.energia || f.velocidad || f.color;
  return lista.filter((x) => {
    if (x.propia && otros) return false;
    if (f.energia && x.energia !== f.energia) return false;
    if (f.velocidad && x.velocidad !== f.velocidad) return false;
    if (f.color && x.color !== f.color && !(x.tags || []).includes(f.color)) return false;
    if (f.texto) {
      const texto = sinTildes(`${x.nombre} ${x.descripcion || ""} ${x.estilo || ""}`);
      if (!sinTildes(f.texto).split(/\s+/).every((p) => texto.includes(p))) return false;
    }
    return true;
  }).map((x) => x.nombre);
}

function pintarResultados() {
  const visibles = escenasFiltradas();
  const cuantas = {};
  G.local.escenas.forEach((n) => { cuantas[n] = (cuantas[n] || 0) + 1; });
  $("g-cuenta").textContent = `${visibles.length} ${visibles.length === 1 ? "escena" : "escenas"}`;
  $("g-todas").textContent = `＋ Sumar ${visibles.length === 1 ? "esta" : `estas ${visibles.length}`}`;
  $("g-todas").disabled = !visibles.length;
  $("g-resultados").innerHTML = visibles.length ? visibles.map((n) => {
    const d = datosEscena(n);
    return `<button class="m-escena g-sumar ${cuantas[n] ? "en-grupo" : ""}" data-nombre="${esc(n)}">
      ${cuantas[n] ? `<span class="g-ya">✓${cuantas[n] > 1 ? ` ×${cuantas[n]}` : ""}</span>` : '<span class="g-mas">＋</span>'}
      ${esc(n)}<small>${esc(d.detalle)}</small>
      <span class="m-colores">${d.colores.slice(0, 6).map((c) => `<i style="background:${esc(c)}"></i>`).join("")}</span></button>`;
  }).join("") : '<div class="g-vacio chico">Ninguna escena con estos filtros.</div>';
  $("g-resultados").querySelectorAll(".g-sumar").forEach((b) => b.onclick = () => {
    if (G.local.escenas.length >= 200) { avisar("Un grupo tiene hasta 200 escenas", 3); return; }
    mandarEdicion({ escenas: [...G.local.escenas, b.dataset.nombre] });
    if (navigator.vibrate) navigator.vibrate(10);
    pintarFilas(); pintarSegundos(); pintarResultados();
  });
}

// -------------------------------------------------------------- ejecutores

let firmaEjec = "";
function pintarEjecutores() {
  const lista = est.ejecutores || [];
  const firma = JSON.stringify(lista.map((x) => [x.numero, x.nombre, x.tipo, x.modo]));
  if (firma !== firmaEjec) {
    firmaEjec = firma;
    $("m-ejecutores").innerHTML = lista.map((x) => `
      <div class="m-ejec ${x.tipo === "vacio" ? "vacio" : ""}" data-n="${x.numero}">
        <button class="m-tecla">${esc(x.nombre || `Ejecutor ${x.numero}`)}<small>${x.numero} · ${x.modo === "toggle" ? "prende / apaga" : "flash"}</small></button>
        <input type="range" min="0" max="255" value="${x.nivel}" aria-label="Nivel del ejecutor ${x.numero}">
      </div>`).join("");
    $("m-ejecutores").querySelectorAll(".m-ejec").forEach((caja) => {
      const n = Number(caja.dataset.n), boton = caja.querySelector("button"), barra = caja.querySelector("input");
      let apretado = false;
      const soltar = () => {
        if (!apretado) return;
        apretado = false;
        boton.classList.remove("apretada");
        enviar({ tipo: "ejecutor_soltar", numero: n });
      };
      boton.addEventListener("pointerdown", (ev) => {
        boton.setPointerCapture(ev.pointerId);
        apretado = true;
        boton.classList.add("apretada");
        enviar({ tipo: "ejecutor_presionar", numero: n });
      });
      boton.addEventListener("pointerup", soltar);
      boton.addEventListener("pointercancel", soltar);
      boton.addEventListener("lostpointercapture", soltar);
      boton.addEventListener("contextmenu", (ev) => ev.preventDefault());
      barra.addEventListener("input", () => enviarPronto(`n${n}`, { tipo: "ejecutor_nivel", numero: n, nivel: Number(barra.value) }));
    });
  }
  lista.forEach((x) => {
    const caja = $("m-ejecutores").querySelector(`[data-n="${x.numero}"]`);
    if (!caja) return;
    caja.querySelector("button").classList.toggle("activo", !!x.activo);
    const barra = caja.querySelector("input");
    if (document.activeElement !== barra) barra.value = x.nivel;
  });
}

// ------------------------------------------------------------------ master

let tocandoGm = false;
function pintarMaster() {
  $("m-gm").style.setProperty("--v", est.gm / 255);
  $("m-gm-valor").textContent = est.gm >= 255 ? "FL" : `${Math.round(est.gm / 255 * 100)}%`;
  $("m-blackout").classList.toggle("activo", est.blackout);
}
function ponerGm(v) {
  est.gm = Math.max(0, Math.min(255, Math.round(v)));
  pintarMaster();
  enviarPronto("gm", { tipo: "gran_master", valor: est.gm });
}
{
  const f = $("m-gm");
  const desde = (ev) => { const r = f.getBoundingClientRect(); ponerGm((r.bottom - ev.clientY) / r.height * 255); };
  f.addEventListener("pointerdown", (ev) => { f.setPointerCapture(ev.pointerId); tocandoGm = true; desde(ev); });
  f.addEventListener("pointermove", (ev) => { if (f.hasPointerCapture(ev.pointerId)) desde(ev); });
  f.addEventListener("pointerup", () => { tocandoGm = false; });
  f.addEventListener("pointercancel", () => { tocandoGm = false; });
  $("m-gm-fl").onclick = () => ponerGm(255);
  $("m-gm-cero").onclick = () => ponerGm(0);
}

// ---------------------------------------------------------------- posición

const cabezas = () => est.patch.filter((e) => e.canales && e.canales.some((c) => c.atributo === "posicion.pan" || c.atributo === "posicion.tilt"));
const numeros = () => {
  const todas = cabezas().map((e) => e.numero);
  const sel = todas.filter((n) => est.elegidas.has(n));
  return sel.length ? sel : todas;
};
let firmaCabezas = "";
function pintarCabezas() {
  const lista = cabezas();
  const firma = JSON.stringify([lista.map((e) => [e.numero, e.nombre]), [...est.elegidas]]);
  if (firma === firmaCabezas) return;
  firmaCabezas = firma;
  if (!lista.length) {
    $("m-cabezas").innerHTML = '<p class="m-ayuda">No hay cabezas móviles en el patch.</p>';
    return;
  }
  const ninguna = !lista.some((e) => est.elegidas.has(e.numero));
  $("m-cabezas").innerHTML = `<button data-n="todas" class="${ninguna ? "activo" : ""}">Todas</button>` +
    lista.map((e) => `<button data-n="${e.numero}" class="${est.elegidas.has(e.numero) ? "activo" : ""}">${esc(e.nombre)}</button>`).join("");
  $("m-cabezas").querySelectorAll("button").forEach((b) => b.onclick = () => {
    if (b.dataset.n === "todas") est.elegidas.clear();
    else {
      const n = Number(b.dataset.n);
      if (est.elegidas.has(n)) est.elegidas.delete(n); else est.elegidas.add(n);
    }
    localStorage.setItem("movil-cabezas", JSON.stringify([...est.elegidas]));
    pintarCabezas();
  });
}
{
  const pad = $("m-pad");
  const mover = (ev) => {
    const r = pad.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width));
    const y = Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height));
    $("m-pad-punto").style.left = `${x * 100}%`;
    $("m-pad-punto").style.top = `${y * 100}%`;
    enviarPronto("pan", { tipo: "prog_poner", numeros: numeros(), atributo: "posicion.pan", valor: x * 255 });
    enviarPronto("tilt", { tipo: "prog_poner", numeros: numeros(), atributo: "posicion.tilt", valor: (1 - y) * 255 });
  };
  pad.addEventListener("pointerdown", (ev) => { pad.setPointerCapture(ev.pointerId); mover(ev); });
  pad.addEventListener("pointermove", (ev) => { if (pad.hasPointerCapture(ev.pointerId)) mover(ev); });
  $("m-centro").onclick = () => {
    $("m-pad-punto").style.left = "50%"; $("m-pad-punto").style.top = "50%";
    enviar({ tipo: "prog_poner", numeros: numeros(), atributo: "posicion.pan", valor: 128 });
    enviar({ tipo: "prog_poner", numeros: numeros(), atributo: "posicion.tilt", valor: 128 });
  };
  $("m-soltar").onclick = () => enviar({ tipo: "prog_limpiar", numeros: numeros() });
}

// ------------------------------------------------------------------- todo

function pintarTodo() {
  pintarEscenas();
  pintarGrupos();
  pintarEjecutores();
  if (!tocandoGm) pintarMaster(); else $("m-blackout").classList.toggle("activo", est.blackout);
  pintarCabezas();
}

mostrar(est.pestana);
conectar();
}
