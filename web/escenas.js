"use strict";
// Pestaña Escenas: 30 escenas automáticas (10 paletas × Tranqui / Rápida / Bailable),
// tempo con TAP, velocidad, fundido y una cola que se pasa sola, en bucle.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const DESCRIPCION = {
  "Tranqui": "Colores iguales que cambian despacio, movimientos lentos",
  "Rápida": "Mismos colores, cambios y movimientos más rápidos",
  "Bailable": "Color al compás, golpes al tempo, barridos, tiras y láser",
};

let e = null;              // último estado de escenas del servidor
let firmaLista = "";
let cola = [];             // copia local editable
let bucle = true;

const enviar = (m) => C.enviar(m);
const guardarCola = () => enviar({ tipo: "cola_guardar", cola, bucle });

function degradado(colores) {
  return `linear-gradient(135deg, ${colores.map((c, i) => `${c} ${Math.round(i / (colores.length - 1) * 100)}%`).join(", ")})`;
}

function pintarLista() {
  const grupos = ["Tranqui", "Rápida", "Bailable"];
  $("energias").innerHTML = grupos.map((g) => `
    <section class="energia">
      <header><h3>${g}</h3><span>${DESCRIPCION[g]}</span></header>
      <div class="tarjetas">
        ${e.lista.filter((x) => x.energia === g).map((x) => `
          <div class="tarjeta" data-nombre="${esc(x.nombre)}" title="${esc(x.descripcion || "")}">
            <button class="tarjeta-activar" style="--fondo:${degradado(x.colores)}" aria-label="Poner ${esc(x.nombre)} ahora">
              <span class="tarjeta-nombre">${esc(x.nombre)}<small>${esc(x.descripcion || "")}</small></span>
            </button>
            <button class="tarjeta-cola" title="Agregar a la cola" aria-label="Agregar ${esc(x.nombre)} a la cola">+</button>
          </div>`).join("")}
      </div>
    </section>`).join("");
  $("energias").querySelectorAll(".tarjeta").forEach((t) => {
    t.querySelector(".tarjeta-activar").onclick = () => enviar({ tipo: "escena_activar", nombre: t.dataset.nombre });
    t.querySelector(".tarjeta-cola").onclick = () => {
      cola.push({ nombre: t.dataset.nombre, duracion: Number($("cola-duracion").value) || 60 });
      guardarCola();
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

let firmaPropias = "";
window.addEventListener("dmx-escenas", (ev) => {
  e = ev.detail;
  const fp = JSON.stringify([e.propias, e.activa]);
  if (fp !== firmaPropias && !$("propias").contains(document.activeElement)) { firmaPropias = fp; pintarPropias(); }
  const firma = JSON.stringify(e.lista.map((x) => x.nombre));
  if (firma !== firmaLista) { firmaLista = firma; pintarLista(); }
  cola = e.cola.map((x) => ({ ...x }));
  bucle = e.bucle;
  pintarEstado();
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
