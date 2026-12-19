"use strict";
// Pestaña Escenas: 200 escenas automáticas (2026-12-19) con filtros por energía, velocidad,
// estilo / ocasión y color, búsqueda por nombre y favoritas; tempo con TAP, velocidad,
// fundido y una cola que se pasa sola, en bucle.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const DESCRIPCION = {
  "Tranqui": "Fundidos largos y movimientos lentos",
  "Rápida": "Cambios en el golpe con fundido corto, más movimiento",
  "Bailable": "Al compás: golpes, subidas, estrobo, láser y cabezas para todos lados",
};
// cómo se pinta cada color de los filtros
const MUESTRA = {
  rojo: "#ff2a2a", naranja: "#ff8c1a", amarillo: "#ffd400", verde: "#2bd94a", cian: "#1ad8e8", azul: "#2a5bff",
  violeta: "#8a3cff", rosa: "#ff3ca8", blanco: "#f4f1ea",
  dos: "linear-gradient(90deg, #ff2a2a 50%, #2a5bff 50%)",
  multicolor: "conic-gradient(#ff2a2a, #ffd400, #2bd94a, #1ad8e8, #2a5bff, #ff3ca8, #ff2a2a)",
};
const VELOCIDAD_ICONO = { "Tranqui": "▁", "Media": "▃", "Rápida": "▅", "A fondo": "▇" };

let e = null;              // último estado de escenas del servidor
let firmaLista = "";
let cola = [];             // copia local editable
let bucle = true;

// filtros (quedan guardados en este navegador)
const GUARDADO = "escenas-filtros";
const filtros = Object.assign({ energia: "", velocidad: "", estilo: "", color: "", buscar: "", favoritas: false, agrupar: "energia" },
                              JSON.parse(localStorage.getItem(GUARDADO) || "{}"));
const guardarFiltros = () => localStorage.setItem(GUARDADO, JSON.stringify({ ...filtros, buscar: "" }));
filtros.buscar = "";
let favoritas = new Set(JSON.parse(localStorage.getItem("escenas-favoritas") || "[]"));
const guardarFavoritas = () => localStorage.setItem("escenas-favoritas", JSON.stringify([...favoritas]));

const enviar = (m) => C.enviar(m);
const guardarCola = () => enviar({ tipo: "cola_guardar", cola, bucle });

function degradado(colores) {
  return `linear-gradient(135deg, ${colores.map((c, i) => `${c} ${Math.round(i / (colores.length - 1) * 100)}%`).join(", ")})`;
}

const sinTildes = (t) => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function pasaFiltros(x) {
  if (filtros.favoritas && !favoritas.has(x.nombre)) return false;
  if (filtros.energia && x.energia !== filtros.energia) return false;
  if (filtros.velocidad && x.velocidad !== filtros.velocidad) return false;
  if (filtros.estilo && x.estilo !== filtros.estilo) return false;
  if (filtros.color && x.color !== filtros.color && !(x.tags || []).includes(filtros.color)) return false;
  if (filtros.buscar) {
    const texto = sinTildes(`${x.nombre} ${x.descripcion} ${x.estilo}`);
    if (!sinTildes(filtros.buscar).split(/\s+/).every((p) => texto.includes(p))) return false;
  }
  return true;
}

function pintarFiltros() {
  const cat = e.catalogo || { estilos: [], colores: [], velocidades: [], energias: [] };
  const seg = (clave, valores, todas = "Todas") => `
    <div class="segmentos chicos" data-f="${clave}">
      <button data-v="" class="${filtros[clave] ? "" : "activo"}">${todas}</button>
      ${valores.map((v) => `<button data-v="${esc(v)}" class="${filtros[clave] === v ? "activo" : ""}">${esc(v)}</button>`).join("")}
    </div>`;
  $("esc-filtros").innerHTML = `
    <div class="esc-fila">
      <input type="search" id="esc-buscar" placeholder="Buscar escena (nombre, estilo, ocasión…)" value="${esc(filtros.buscar)}" aria-label="Buscar escena">
      <button class="tecla chica fav-filtro ${filtros.favoritas ? "activo" : ""}" id="esc-fav" title="Sólo las favoritas">★ Favoritas</button>
      <label class="campo-inline">Estilo
        <select id="esc-estilo"><option value="">Todos</option>${cat.estilos.map((s) => `<option ${s === filtros.estilo ? "selected" : ""}>${esc(s)}</option>`).join("")}</select></label>
      <label class="campo-inline">Agrupar
        <select id="esc-agrupar">${[["energia", "por energía"], ["estilo", "por estilo"], ["color", "por color"], ["velocidad", "por velocidad"], ["", "sin agrupar"]]
          .map(([v, t]) => `<option value="${v}" ${filtros.agrupar === v ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <span class="esc-cuenta" id="esc-cuenta"></span>
      <button class="tecla chica" id="esc-a-cola" title="Agrega a la cola todas las escenas que se ven con estos filtros">+ Estas a la cola</button>
      <button class="tecla chica" id="esc-limpiar" title="Quita todos los filtros">Ver todas</button>
    </div>
    <div class="esc-fila">
      <span class="rotulo">Energía</span>${seg("energia", cat.energias)}
      <span class="rotulo">Velocidad</span>${seg("velocidad", cat.velocidades)}
    </div>
    <div class="esc-fila esc-colores" data-f="color">
      <span class="rotulo">Color</span>
      <button data-v="" class="color-chip ${filtros.color ? "" : "activo"}"><i style="background:linear-gradient(135deg,#555,#999)"></i>Todos</button>
      ${cat.colores.map((c) => `<button data-v="${c.clave}" class="color-chip ${filtros.color === c.clave ? "activo" : ""}" title="${esc(c.nombre)}"><i style="background:${MUESTRA[c.clave] || "#777"}"></i>${esc(c.nombre)}</button>`).join("")}
    </div>`;
  const f = $("esc-filtros");
  f.querySelectorAll("[data-f]").forEach((grupo) => grupo.querySelectorAll("button[data-v]").forEach((b) => b.onclick = () => {
    filtros[grupo.dataset.f] = b.dataset.v;
    guardarFiltros(); pintarFiltros(); pintarLista();
  }));
  $("esc-buscar").oninput = () => { filtros.buscar = $("esc-buscar").value; pintarLista(); };
  $("esc-fav").onclick = () => { filtros.favoritas = !filtros.favoritas; guardarFiltros(); pintarFiltros(); pintarLista(); };
  $("esc-estilo").onchange = () => { filtros.estilo = $("esc-estilo").value; guardarFiltros(); pintarLista(); };
  $("esc-agrupar").onchange = () => { filtros.agrupar = $("esc-agrupar").value; guardarFiltros(); pintarLista(); };
  $("esc-limpiar").onclick = () => {
    Object.assign(filtros, { energia: "", velocidad: "", estilo: "", color: "", buscar: "", favoritas: false });
    guardarFiltros(); pintarFiltros(); pintarLista();
  };
  $("esc-a-cola").onclick = () => {
    const visibles = e.lista.filter(pasaFiltros);
    if (!visibles.length) return;
    const duracion = Number($("cola-duracion").value) || 60;
    visibles.forEach((x) => cola.push({ nombre: x.nombre, duracion }));
    guardarCola();
    C.avisar && C.avisar(`${visibles.length} ${visibles.length === 1 ? "escena agregada" : "escenas agregadas"} a la cola`);
  };
}

function tarjeta(x) {
  const fav = favoritas.has(x.nombre);
  return `
    <div class="tarjeta ${x.nombre === e.activa ? "activa" : ""}" data-nombre="${esc(x.nombre)}" title="${esc(x.descripcion || "")}">
      <button class="tarjeta-activar" style="--fondo:${degradado(x.colores)}" aria-label="Poner ${esc(x.nombre)} ahora">
        <span class="tarjeta-nombre">${esc(x.nombre)}<small>${esc(x.descripcion || "")}</small></span>
        <span class="tarjeta-datos"><b>${esc(x.estilo || x.energia)}</b><em title="Velocidad: ${esc(x.velocidad)}">${VELOCIDAD_ICONO[x.velocidad] || ""} ${esc(x.velocidad || "")}</em></span>
      </button>
      <button class="tarjeta-fav ${fav ? "activo" : ""}" title="${fav ? "Quitar de favoritas" : "Marcar como favorita"}" aria-label="Favorita">${fav ? "★" : "☆"}</button>
      <button class="tarjeta-cola" title="Agregar a la cola" aria-label="Agregar ${esc(x.nombre)} a la cola">+</button>
    </div>`;
}

function grupos(lista) {
  const cat = e.catalogo || {};
  const por = filtros.agrupar;
  if (!por) return [{ titulo: "", texto: "", items: lista }];
  let claves, titulo, texto = () => "";
  if (por === "energia") { claves = ["Tranqui", "Rápida", "Bailable"]; titulo = (k) => k; texto = (k) => DESCRIPCION[k]; }
  else if (por === "velocidad") { claves = cat.velocidades || []; titulo = (k) => `${VELOCIDAD_ICONO[k] || ""} ${k}`; }
  else if (por === "estilo") { claves = cat.estilos || []; titulo = (k) => k; }
  else { claves = (cat.colores || []).map((c) => c.clave); titulo = (k) => (cat.colores.find((c) => c.clave === k) || {}).nombre || k; }
  const de = (x) => (por === "color" ? x.color : x[por]);
  return claves.map((k) => ({ titulo: titulo(k), clave: k, texto: texto(k), items: lista.filter((x) => de(x) === k) }))
    .filter((g) => g.items.length);
}

function pintarLista() {
  const visibles = e.lista.filter(pasaFiltros);
  if (typeof pintarGrupos === "function" && $("gr-lista")) setTimeout(pintarGrupos, 0);
  $("esc-cuenta").textContent = `${visibles.length} de ${e.lista.length} escenas`;
  if (!visibles.length) {
    $("energias").innerHTML = `<div class="cola-vacia">Ninguna escena con estos filtros. ${filtros.favoritas && !favoritas.size ? "Marcá favoritas con ☆ en cada escena." : "Tocá «Ver todas»."}</div>`;
    return;
  }
  $("energias").innerHTML = grupos(visibles).map((g) => `
    <section class="energia">
      ${g.titulo ? `<header>${filtros.agrupar === "color" ? `<i class="punto-color" style="background:${MUESTRA[g.clave]}"></i>` : ""}<h3>${esc(g.titulo)}</h3><span>${esc(g.texto)}</span><span class="cuenta">${g.items.length}</span></header>` : ""}
      <div class="tarjetas">${g.items.map(tarjeta).join("")}</div>
    </section>`).join("");
  $("energias").querySelectorAll(".tarjeta").forEach((t) => {
    t.querySelector(".tarjeta-activar").onclick = () => enviar({ tipo: "escena_activar", nombre: t.dataset.nombre });
    t.querySelector(".tarjeta-cola").onclick = () => {
      cola.push({ nombre: t.dataset.nombre, duracion: Number($("cola-duracion").value) || 60 });
      guardarCola();
    };
    t.querySelector(".tarjeta-fav").onclick = () => {
      const n = t.dataset.nombre;
      if (favoritas.has(n)) favoritas.delete(n); else favoritas.add(n);
      guardarFavoritas();
      pintarLista();
    };
  });
}

function mmss(s) {
  const m = Math.floor(s / 60), r = Math.round(s % 60);
  return `${m}:${String(r).padStart(2, "0")}`;
}

function pintarCola() {
  const lista = $("cola-lista");
  if (!cola.length) {
    lista.innerHTML = `<div class="cola-vacia">Tocá <b>+</b> en una escena para agregarla.<br>La cola se pasa sola y, en bucle, vuelve a empezar.</div>`;
    return;
  }
  const colores = Object.fromEntries([...e.lista.map((x) => [x.nombre, x.colores]),
                                      ...(e.propias || []).map((p) => [p.nombre, ["#5a5f6b", "#b0b6c2"]])]);
  lista.innerHTML = cola.map((item, i) => {
    const actual = e.cola_activa && e.cola_indice === i;
    const progreso = actual && e.cola_restante != null ? (1 - e.cola_restante / item.duracion) * 100 : 0;
    return `
    <div class="cola-item ${actual ? "actual" : ""}" data-i="${i}">
      <span class="cola-muestra" style="background:${degradado(colores[item.nombre] || ["#333", "#555"])}"></span>
      <div class="cola-texto">
        <b>${esc(item.nombre)}</b>
        <span>${actual ? `quedan ${mmss(e.cola_restante)}` : mmss(item.duracion)}</span>
        ${actual ? `<div class="cola-barra"><div style="width:${progreso}%"></div></div>` : ""}
      </div>
      <div class="cola-acciones">
        <button data-a="ir" title="Pasar a esta" aria-label="Pasar a esta escena">▶</button>
        <button data-a="subir" aria-label="Subir">↑</button>
        <button data-a="bajar" aria-label="Bajar">↓</button>
        <button data-a="quitar" aria-label="Quitar de la cola">✕</button>
      </div>
    </div>`;
  }).join("");
  lista.querySelectorAll(".cola-item").forEach((fila) => {
    const i = Number(fila.dataset.i);
    fila.querySelectorAll("button").forEach((b) => b.onclick = () => {
      if (b.dataset.a === "ir") { enviar({ tipo: "cola_reproducir", desde: i }); return; }
      if (b.dataset.a === "quitar") cola.splice(i, 1);
      if (b.dataset.a === "subir" && i > 0) [cola[i - 1], cola[i]] = [cola[i], cola[i - 1]];
      if (b.dataset.a === "bajar" && i < cola.length - 1) [cola[i + 1], cola[i]] = [cola[i], cola[i + 1]];
      guardarCola();
      pintarCola();
    });
  });
}

function pintarEstado() {
  $("bpm").textContent = Math.round(e.bpm);
  if (document.activeElement !== $("esc-velocidad")) $("esc-velocidad").value = e.velocidad;
  if (document.activeElement !== $("esc-fundido")) $("esc-fundido").value = e.fundido;
  $("esc-velocidad-v").textContent = `×${Number(e.velocidad).toFixed(2)}`;
  $("esc-fundido-v").textContent = `${Number(e.fundido).toFixed(1)} s`;
  $("esc-activa").textContent = e.activa || "Sin escena";
  $("cola-bucle").checked = e.bucle;
  $("cola-titulo").textContent = e.grupo ? `Cola · grupo ${e.grupo}` : "Cola";
  $("cola-play").classList.toggle("activo", e.cola_activa);
  $("energias").querySelectorAll(".tarjeta").forEach((t) =>
    t.classList.toggle("activa", t.dataset.nombre === e.activa));
}

// --------------------------------------------------------------- mis escenas

function pintarPropias() {
  const propias = e.propias || [];
  $("propias-lista").innerHTML = propias.map((p) => `<option value="${esc(p.nombre)}">`).join("");
  if (!propias.length) {
    $("propias").innerHTML = `<div class="cola-vacia">Todavía no grabaste ninguna. Escribí un nombre y tocá «Grabar paso».</div>`;
    return;
  }
  $("propias").innerHTML = propias.map((p) => `
    <article class="propia ${p.nombre === e.activa ? "activa" : ""}" data-nombre="${esc(p.nombre)}">
      <header>
        <b>${esc(p.nombre)}</b>
        <span>${p.pasos.length} pasos · ${mmss(p.pasos.reduce((s, x) => s + x.duracion, 0))}</span>
        <div class="propia-botones">
          <button class="tecla chica" data-a="play">▶ Poner</button>
          <button class="tecla chica" data-a="cola">+ Cola</button>
          <button class="tecla chica" data-a="editar">Grabar acá</button>
          <button class="tecla chica" data-a="borrar">Borrar</button>
        </div>
      </header>
      <div class="pasos">${p.pasos.map((x, i) => `
        <div class="paso" data-i="${i}">
          <b>${i + 1}</b>
          <label>dura <input type="number" min="0.1" step="0.5" value="${x.duracion}" data-k="duracion"> s</label>
          <label>fundido <input type="number" min="0" step="0.5" value="${x.fundido}" data-k="fundido"> s</label>
          <button data-p="cargar" title="Cargar este paso en los faders para retocarlo">✎</button>
          <button data-p="reemplazar" title="Reemplazar este paso por lo que hay en los faders">⟳</button>
          <button data-p="subir" aria-label="Subir">↑</button><button data-p="bajar" aria-label="Bajar">↓</button>
          <button data-p="borrar" aria-label="Borrar paso">✕</button>
        </div>`).join("")}</div>
    </article>`).join("");
  $("propias").querySelectorAll(".propia").forEach((art) => {
    const nombre = art.dataset.nombre;
    art.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => {
      const a = b.dataset.a;
      if (a === "play") enviar({ tipo: "escena_activar", nombre });
      if (a === "cola") { cola.push({ nombre, duracion: Number($("cola-duracion").value) || 60 }); guardarCola(); }
      if (a === "editar") { $("propia-nombre").value = nombre; $("propia-nombre").focus(); }
      if (a === "borrar") {
        if (b.dataset.confirmar) { enviar({ tipo: "propia_borrar", nombre }); return; }
        b.dataset.confirmar = "1"; b.textContent = "¿Seguro?";
        setTimeout(() => { delete b.dataset.confirmar; b.textContent = "Borrar"; }, 4000);
      }
    });
    art.querySelectorAll(".paso").forEach((fila) => {
      const indice = Number(fila.dataset.i);
      fila.querySelectorAll("[data-k]").forEach((inp) => inp.addEventListener("change", () =>
        enviar({ tipo: "propia_paso", nombre, indice, [inp.dataset.k]: Number(inp.value) })));
      fila.querySelectorAll("[data-p]").forEach((b) => b.onclick = () => {
        const p = b.dataset.p;
        if (p === "cargar") enviar({ tipo: "propia_cargar", nombre, indice });
        if (p === "reemplazar") enviar({ tipo: "propia_grabar", nombre, origen: "faders", reemplazar: indice,
                                         duracion: Number(fila.querySelector("[data-k=duracion]").value),
                                         fundido: Number(fila.querySelector("[data-k=fundido]").value) });
        if (p === "subir") enviar({ tipo: "propia_paso", nombre, indice, mover: -1 });
        if (p === "bajar") enviar({ tipo: "propia_paso", nombre, indice, mover: 1 });
        if (p === "borrar") enviar({ tipo: "propia_paso", nombre, indice, borrar: true });
      });
    });
  });
}

function grabar(origen) {
  const nombre = $("propia-nombre").value.trim();
  if (!nombre) { $("propia-nombre").focus(); C.avisar && C.avisar("Escribí el nombre de la escena antes de grabar"); return; }
  enviar({ tipo: "propia_grabar", nombre, origen, duracion: Number($("propia-duracion").value) || 4,
           fundido: Number($("propia-fundido").value) || 0 });
}
$("grabar-faders").onclick = () => grabar("faders");
$("grabar-salida").onclick = () => grabar("salida");
$("limpiar-faders").onclick = () => enviar({ tipo: "todo_a_cero" });

// ------------------------------------------------------- grupos de escenas
// Los mismos grupos que se arman en el celular (grupos_escenas.py): listar, reproducir en
// bucle, crear con lo filtrado o con la cola, sumar lo filtrado, segundos por escena y nombre.

let firmaGrupos = "";
function pintarGrupos() {
  const lista = e.grupos || [];
  const firma = JSON.stringify([lista, e.grupo_sonando, filtrosFirma()]);
  if (firma === firmaGrupos || $("gr-lista").contains(document.activeElement)) return;
  firmaGrupos = firma;
  const visibles = e.lista.filter(pasaFiltros).length;
  $("gr-desde-filtro").textContent = `Con lo filtrado (${visibles})`;
  $("gr-desde-cola").disabled = !cola.length;
  const colores = Object.fromEntries(e.lista.map((x) => [x.nombre, x.colores]));
  $("gr-lista").innerHTML = lista.length ? lista.map((g) => {
    const suena = g.nombre === e.grupo_sonando;
    return `<div class="gr-item ${suena ? "sonando" : ""}" data-n="${esc(g.nombre)}">
      <button class="tecla gr-play ${suena ? "activo" : ""}" data-a="${suena ? "parar" : "play"}" title="${suena ? "Detener" : "Reproducir en bucle"}">${suena ? "■" : "▶"}</button>
      <div class="gr-texto">
        <input class="gr-nom" value="${esc(g.nombre)}" maxlength="40" aria-label="Nombre del grupo">
        <span>${g.escenas.length} escenas · vuelta ${mmss(g.escenas.length * g.segundos)}</span>
        <span class="gr-franja">${g.escenas.slice(0, 30).map((n) => `<i style="background:${(colores[n] || ["#5a5f6b"])[0]}"></i>`).join("")}</span>
      </div>
      <label class="gr-seg" title="Segundos por escena (10 a 120)"><input type="number" min="10" max="120" step="5" value="${g.segundos}"> s</label>
      <div class="cola-acciones">
        <button data-a="sumar" title="Sumar al grupo las escenas filtradas" aria-label="Sumar las filtradas">＋</button>
        <button data-a="borrar" title="Borrar el grupo" aria-label="Borrar el grupo">✕</button>
      </div>
    </div>`;
  }).join("") : `<div class="cola-vacia">Sin grupos todavía. Filtrá escenas y tocá «Con lo filtrado», o armalos en el celular (pestaña Grupos).</div>`;
  $("gr-lista").querySelectorAll(".gr-item").forEach((fila) => {
    const nombre = fila.dataset.n;
    fila.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => {
      const a = b.dataset.a;
      if (a === "play") enviar({ tipo: "grupo_escenas_reproducir", nombre });
      if (a === "parar") enviar({ tipo: "cola_detener" });
      if (a === "sumar") {
        const visibles = e.lista.filter(pasaFiltros).map((x) => x.nombre);
        if (visibles.length) enviar({ tipo: "grupo_escenas_editar", nombre, agregar: visibles });
      }
      if (a === "borrar") {
        if (b.dataset.confirmar) { enviar({ tipo: "grupo_escenas_borrar", nombre }); return; }
        b.dataset.confirmar = "1"; b.classList.add("confirmar"); b.textContent = "?";
        setTimeout(() => { delete b.dataset.confirmar; b.classList.remove("confirmar"); b.textContent = "✕"; }, 3000);
      }
    });
    const seg = fila.querySelector(".gr-seg input");
    seg.onchange = () => {
      const v = Number(seg.value);
      if (!(v >= 10 && v <= 120)) { C.avisar && C.avisar("Los segundos por escena van de 10 a 120"); seg.value = (e.grupos.find((g) => g.nombre === nombre) || {}).segundos; return; }
      enviar({ tipo: "grupo_escenas_editar", nombre, segundos: v });
    };
    const nom = fila.querySelector(".gr-nom");
    nom.onchange = () => { if (nom.value.trim() && nom.value.trim() !== nombre) enviar({ tipo: "grupo_escenas_renombrar", nombre, nuevo: nom.value.trim() }); };
    nom.onkeydown = (ev) => { if (ev.key === "Enter") nom.blur(); };
    [seg, nom].forEach((x) => x.addEventListener("blur", () => { firmaGrupos = ""; setTimeout(pintarGrupos, 0); }));
  });
}
const filtrosFirma = () => JSON.stringify(filtros) + favoritas.size + cola.length;

function crearGrupo(escenas) {
  if (!escenas.length) { C.avisar && C.avisar("No hay escenas para armar el grupo"); return; }
  const segundos = Math.max(10, Math.min(120, Math.round((Number($("cola-duracion").value) || 30) / 5) * 5));
  enviar({ tipo: "grupo_escenas_crear", nombre: $("gr-nombre").value.trim(), escenas: escenas.slice(0, 200), segundos });
  $("gr-nombre").value = "";
}
$("gr-desde-filtro").onclick = () => crearGrupo(e.lista.filter(pasaFiltros).map((x) => x.nombre));
$("gr-desde-cola").onclick = () => crearGrupo(cola.map((x) => x.nombre));
$("gr-nombre").onkeydown = (ev) => { if (ev.key === "Enter") $("gr-desde-filtro").click(); };

let firmaPropias = "";
window.addEventListener("dmx-escenas", (ev) => {
  e = ev.detail;
  const fp = JSON.stringify([e.propias, e.activa]);
  if (fp !== firmaPropias && !$("propias").contains(document.activeElement)) { firmaPropias = fp; pintarPropias(); }
  const firma = JSON.stringify(e.lista.map((x) => x.nombre));
  if (firma !== firmaLista) { firmaLista = firma; pintarFiltros(); pintarLista(); }
  cola = e.cola.map((x) => ({ ...x }));
  bucle = e.bucle;
  pintarEstado();
  pintarGrupos();
  const firma2 = JSON.stringify([e.cola, e.cola_activa, e.cola_indice]);
  if (firma2 !== firmaCola) { firmaCola = firma2; pintarCola(); }
  else actualizarProgreso();
});

let firmaCola = "";
function actualizarProgreso() {
  if (!e.cola_activa || e.cola_restante == null) return;
  const fila = $("cola-lista").querySelector(".cola-item.actual");
  const item = cola[e.cola_indice];
  if (!fila || !item) return;
  fila.querySelector(".cola-texto span").textContent = `quedan ${mmss(e.cola_restante)}`;
  const barra = fila.querySelector(".cola-barra div");
  if (barra) barra.style.width = `${(1 - e.cola_restante / item.duracion) * 100}%`;
}

$("tap").onclick = () => enviar({ tipo: "tempo_tap" });
$("esc-velocidad").addEventListener("input", () => {
  $("esc-velocidad-v").textContent = `×${Number($("esc-velocidad").value).toFixed(2)}`;
});
$("esc-velocidad").addEventListener("change", () => enviar({ tipo: "escena_ajustes", velocidad: Number($("esc-velocidad").value) }));
$("esc-fundido").addEventListener("input", () => {
  $("esc-fundido-v").textContent = `${Number($("esc-fundido").value).toFixed(1)} s`;
});
$("esc-fundido").addEventListener("change", () => enviar({ tipo: "escena_ajustes", fundido: Number($("esc-fundido").value) }));
$("esc-apagar").onclick = () => enviar({ tipo: "escena_detener" });
$("cola-play").onclick = () => enviar({ tipo: "cola_reproducir", desde: 0 });
$("cola-stop").onclick = () => enviar({ tipo: "cola_detener" });
$("cola-sig").onclick = () => enviar({ tipo: "cola_siguiente" });
$("cola-bucle").onchange = () => { bucle = $("cola-bucle").checked; guardarCola(); };
$("cola-vaciar").onclick = () => { cola = []; guardarCola(); pintarCola(); };
document.addEventListener("keydown", (ev) => {
  if (C.estado.vista === "escenas" && (ev.key === "t" || ev.key === "T") && ev.target.tagName !== "INPUT") enviar({ tipo: "tempo_tap" });
});

if (C.ultimoEstado && C.ultimoEstado.escenas)
  window.dispatchEvent(new CustomEvent("dmx-escenas", { detail: C.ultimoEstado.escenas }));
}
