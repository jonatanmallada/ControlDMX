"use strict";
// Pestaña Cues (pedido 2026-12-18): listas de momentos para eventos (bodas, XV, obras).
// Se arma la lista antes y en vivo sólo se aprieta GO (barra espaciadora); Retroceso = Atrás.
// Cada cue pone una escena, prende / apaga ejecutores y puede cambiar el BPM, con tiempo
// de entrada y de salida, espera para entrar sola y una nota para el operador.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const APAGAR = "__apagar__";

let cs = { listas: [], activa: null, cues: [], actual: -1, siguiente: null, espera_restante: null, espera_total: null };
let borrador = [];            // copia editable de las cues de la lista activa
let escenas = { lista: [], propias: [] };
let ejecutores = [];
let firmaTabla = "";
let pendiente = false;        // llegó un cambio mientras se escribía en la tabla
let enfocarUltima = false;
let esperaHasta = null;       // performance.now() en que entra sola la próxima

const enviar = (m) => C.enviar(m);
const guardar = () => enviar({ tipo: "cues_guardar", lista: cs.activa, cues: borrador });

function mmss(s) {
  s = Math.max(0, Math.ceil(s));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
const num = (v) => (v === "" || v == null ? null : Number(v));

// ------------------------------------------------------------- textos de una cue

function nombreEscena(nombre) {
  if (!nombre) return "";
  if (nombre === APAGAR) return "Apagar escena";
  return nombre;
}

function nombreEjecutor(n) {
  const e = ejecutores.find((x) => x.numero === Number(n));
  return e && e.nombre ? e.nombre : `Ejecutor ${n}`;
}

/** Resumen de lo que hace la cue, para el panel en vivo. */
function resumen(c) {
  const partes = [];
  if (c.escena) partes.push(nombreEscena(c.escena));
  const ej = Object.entries(c.ejecutores || {});
  if (ej.length) partes.push(ej.map(([n, on]) => `${on ? "▲" : "▼"} ${nombreEjecutor(n)}`).join(", "));
  if (c.bpm) partes.push(`${c.bpm} BPM`);
  partes.push(c.entrada === c.salida ? `${c.entrada} s` : `↑${c.entrada} s ↓${c.salida} s`);
  return partes.join(" · ");
}

// ------------------------------------------------------------- cabecera

function pintarCabecera() {
  const sel = $("cues-lista");
  sel.innerHTML = cs.listas.length
    ? cs.listas.map((n) => `<option ${n === cs.activa ? "selected" : ""}>${esc(n)}</option>`).join("")
    : `<option value="">Todavía no hay listas</option>`;
  sel.disabled = !cs.listas.length;
  $("cues-renombrar").disabled = !cs.activa;
  $("cues-borrar-lista").disabled = !cs.activa;
  $("cues-agregar").disabled = !cs.activa;
  $("cues-renumerar").disabled = !cs.activa || !borrador.length;
}

// ------------------------------------------------------------- tabla de cues

function opcionesEscena(elegida) {
  const auto = escenas.lista || [], propias = escenas.propias || [];
  const existe = !elegida || elegida === APAGAR || auto.some((x) => x.nombre === elegida) || propias.some((x) => x.nombre === elegida);
  const op = (v, t) => `<option value="${esc(v)}" ${v === elegida ? "selected" : ""}>${esc(t)}</option>`;
  const grupo = (titulo, lista) => lista.length ? `<optgroup label="${esc(titulo)}">${lista.map((x) => op(x.nombre, x.nombre)).join("")}</optgroup>` : "";
  return op("", "— sigue la que está —") + op(APAGAR, "Apagar escena (a negro)")
    + (existe ? "" : op(elegida, `⚠ ${elegida} (no existe)`))
    + grupo("Mis escenas", propias)
    + ["Tranqui", "Rápida", "Bailable"].map((g) => grupo(g, auto.filter((x) => x.energia === g))).join("");
}

function chipsEjecutores(c) {
  const cantidad = Math.max(8, ejecutores.length);
  return Array.from({ length: cantidad }, (_, k) => {
    const n = String(k + 1);
    const v = n in (c.ejecutores || {}) ? (c.ejecutores[n] ? "on" : "off") : "";
    const que = v === "on" ? "lo prende" : v === "off" ? "lo apaga" : "no lo toca";
    return `<button class="cue-ej ${v}" data-n="${n}" title="${esc(nombreEjecutor(n))}: ${que} (tocá para cambiar)"
      aria-label="${esc(nombreEjecutor(n))}: ${que}">${n}</button>`;
  }).join("");
}

function pintarTabla() {
  const tabla = $("cues-tabla");
  if (!cs.activa) {
    tabla.innerHTML = `<div class="cola-vacia">Creá una lista para el evento (ej.: <b>Boda Pérez</b>) y agregale los momentos.<br>
      En vivo sólo apretás <b>GO</b> (o la barra espaciadora).</div>`;
    return;
  }
  if (!borrador.length) {
    tabla.innerHTML = `<div class="cola-vacia">La lista está vacía. Tocá <b>+ Agregar cue</b> para el primer momento
      (ej.: «Entrada de los novios»).</div>`;
    return;
  }
  tabla.innerHTML = `
    <div class="cue cue-titulos" aria-hidden="true">
      <span class="c-ir"></span><span class="c-num">N.º</span><span class="c-nombre">Momento</span>
      <span class="c-escena">Escena</span><span class="c-entrada" title="Lo que sube tarda…">Entrada s</span>
      <span class="c-salida" title="Lo que baja tarda…">Salida s</span>
      <span class="c-espera" title="Entra sola estos segundos después de la cue anterior">Entra sola s</span>
      <span class="c-bpm">BPM</span><span class="c-acciones"></span>
    </div>` + borrador.map((c, i) => `
    <div class="cue" data-i="${i}">
      <button class="c-ir cue-ir" title="Ir a esta cue ahora" aria-label="Ir a la cue ${esc(c.numero)}">▶</button>
      <input class="c-num" data-k="numero" value="${esc(c.numero)}" maxlength="8" aria-label="Número">
      <input class="c-nombre" data-k="nombre" value="${esc(c.nombre)}" maxlength="60" placeholder="Ej.: Entrada de los novios" aria-label="Momento">
      <select class="c-escena" data-k="escena" aria-label="Escena">${opcionesEscena(c.escena)}</select>
      <input class="c-entrada" data-k="entrada" type="number" min="0" max="60" step="0.5" value="${c.entrada}" aria-label="Tiempo de entrada (s)">
      <input class="c-salida" data-k="salida" type="number" min="0" max="60" step="0.5" value="${c.salida}" aria-label="Tiempo de salida (s)">
      <input class="c-espera" data-k="espera" type="number" min="0" max="3600" step="1" value="${c.espera ?? ""}" placeholder="GO" aria-label="Entra sola después de (s)">
      <input class="c-bpm" data-k="bpm" type="number" min="40" max="220" step="1" value="${c.bpm ?? ""}" placeholder="—" aria-label="BPM">
      <div class="c-acciones cola-acciones">
        <button data-a="subir" aria-label="Subir" title="Subir">↑</button>
        <button data-a="bajar" aria-label="Bajar" title="Bajar">↓</button>
        <button data-a="duplicar" aria-label="Duplicar" title="Duplicar">⧉</button>
        <button data-a="borrar" aria-label="Borrar cue" title="Borrar">✕</button>
      </div>
      <div class="c-ejec"><span class="rotulo">Ejecutores</span>${chipsEjecutores(c)}</div>
      <input class="c-nota" data-k="nota" value="${esc(c.nota)}" maxlength="200" placeholder="Nota para el operador (ej.: esperar que entren los novios)" aria-label="Nota">
    </div>`).join("");

  tabla.querySelectorAll(".cue[data-i]").forEach((fila) => {
    const i = Number(fila.dataset.i);
    fila.querySelector(".cue-ir").onclick = () => enviar({ tipo: "cue_ir", indice: i });
    fila.querySelectorAll("[data-k]").forEach((campo) => campo.addEventListener("change", () => {
      const k = campo.dataset.k;
      borrador[i][k] = ["entrada", "salida", "espera", "bpm"].includes(k) ? num(campo.value) : campo.value;
      if (k === "entrada" || k === "salida") borrador[i][k] = borrador[i][k] ?? 0;
      if (campo.tagName === "SELECT") campo.blur();       // que la barra espaciadora vuelva a ser GO
      guardar();
    }));
    fila.querySelectorAll(".cue-ej").forEach((b) => b.onclick = () => {
      const n = b.dataset.n, ej = { ...(borrador[i].ejecutores || {}) };
      // sin cambio → prende → apaga → sin cambio
      if (!(n in ej)) ej[n] = true; else if (ej[n]) ej[n] = false; else delete ej[n];
      borrador[i].ejecutores = ej;
      guardar();
      b.blur();
    });
    fila.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => {
      const a = b.dataset.a;
      if (a === "borrar") {
        if (!b.dataset.confirmar) {
          b.dataset.confirmar = "1"; b.textContent = "?"; b.classList.add("confirmar");
          setTimeout(() => { delete b.dataset.confirmar; b.textContent = "✕"; b.classList.remove("confirmar"); }, 3000);
          return;
        }
        borrador.splice(i, 1);
      }
      if (a === "subir" && i > 0) [borrador[i - 1], borrador[i]] = [borrador[i], borrador[i - 1]];
      if (a === "bajar" && i < borrador.length - 1) [borrador[i + 1], borrador[i]] = [borrador[i], borrador[i + 1]];
      if (a === "duplicar") borrador.splice(i + 1, 0, { ...structuredClone(borrador[i]), numero: numeroEntre(i), nombre: `${borrador[i].nombre} (copia)`.slice(0, 60) });
      guardar();
    });
  });
  if (enfocarUltima) {
    enfocarUltima = false;
    const ultima = tabla.querySelector(".cue[data-i]:last-child .c-nombre");
    if (ultima) { ultima.focus(); ultima.scrollIntoView({ block: "nearest" }); }
  }
  pintarVivoEnTabla();
}

/** Número para una cue insertada después de la i (entre medio, como las «cues punto»). */
function numeroEntre(i) {
  const a = Number(borrador[i].numero), b = i + 1 < borrador.length ? Number(borrador[i + 1].numero) : NaN;
  if (Number.isFinite(a) && Number.isFinite(b) && b > a) return String(Math.round((a + b) / 2 * 100) / 100);
  if (Number.isFinite(a)) return String(Math.floor(a) + 1);
  return String(i + 2);
}

function proximoNumero() {
  const nums = borrador.map((c) => Number(c.numero)).filter(Number.isFinite);
  return String(nums.length ? Math.floor(Math.max(...nums)) + 1 : borrador.length + 1);
}

// ------------------------------------------------------------- en vivo

function pintarVivoEnTabla() {
  $("cues-tabla").querySelectorAll(".cue[data-i]").forEach((fila) => {
    const i = Number(fila.dataset.i);
    fila.classList.toggle("actual", i === cs.actual);
    fila.classList.toggle("proxima", i === cs.siguiente);
  });
  const viva = $("cues-tabla").querySelector(".cue.actual");
  if (viva && !$("cues-tabla").contains(document.activeElement)) viva.scrollIntoView({ block: "nearest" });
}

function caja(c, vacio) {
  if (!c) return `<div class="cues-vivo-vacio">${vacio}</div>`;
  return `<div class="cues-vivo-titulo"><b>${esc(c.numero)}</b><span>${esc(c.nombre || "Sin nombre")}</span></div>
    <div class="cues-vivo-que">${esc(resumen(c))}${c.espera ? ` · entra sola a los ${c.espera} s` : ""}</div>
    ${c.nota ? `<div class="cues-vivo-nota">${esc(c.nota)}</div>` : ""}`;
}

function pintarVivo() {
  const actual = cs.actual >= 0 ? cs.cues[cs.actual] : null;
  const prox = cs.siguiente != null ? cs.cues[cs.siguiente] : null;
  $("cue-actual").innerHTML = caja(actual, cs.cues.length ? "Todavía no empezó: el primer GO dispara la cue 1" : "Sin cues");
  $("cue-proxima").innerHTML = caja(prox, cs.cues.length && cs.actual >= 0 ? "Fin de la lista" : "—");
  $("cue-go").disabled = !prox;
  $("cue-go").querySelector("small").textContent = prox ? `${prox.numero} · ${prox.nombre || "Sin nombre"}` : (cs.cues.length ? "Fin de la lista" : "Sin cues");
  $("cue-atras").disabled = cs.actual <= 0;
  $("cue-principio").disabled = cs.actual < 0;
  $("cues-posicion").textContent = cs.cues.length ? `${Math.max(0, cs.actual + 1)} de ${cs.cues.length}` : "";
  esperaHasta = cs.espera_restante != null ? performance.now() + cs.espera_restante * 1000 : null;
  pintarEspera();
  pintarVivoEnTabla();
}

function pintarEspera() {
  const caja = $("cue-espera");
  caja.hidden = esperaHasta == null;
  if (esperaHasta == null) return;
  const resta = Math.max(0, (esperaHasta - performance.now()) / 1000);
  caja.querySelector("span").textContent = `La próxima entra sola en ${mmss(resta)}`;
  caja.querySelector(".cola-barra div").style.width = `${cs.espera_total ? (1 - resta / cs.espera_total) * 100 : 0}%`;
}
setInterval(pintarEspera, 100);

// ------------------------------------------------------------- estado del servidor

function recibir(nuevo) {
  if (!nuevo) return;
  cs = nuevo;
  const firma = JSON.stringify([cs.activa, cs.cues, (escenas.lista || []).map((x) => x.nombre),
    (escenas.propias || []).map((x) => x.nombre), ejecutores.map((x) => x.nombre)]);
  if (firma !== firmaTabla) {
    if ($("cues-tabla").contains(document.activeElement) && document.activeElement.tagName !== "BUTTON") {
      pendiente = true;                    // no pisar lo que se está escribiendo
    } else {
      firmaTabla = firma;
      borrador = structuredClone(cs.cues);
      pintarTabla();
    }
  }
  pintarCabecera();
  pintarVivo();
}

$("cues-tabla").addEventListener("focusout", (ev) => {
  if (pendiente && !$("cues-tabla").contains(ev.relatedTarget)) {
    pendiente = false;
    firmaTabla = "";
    setTimeout(() => recibir(cs), 0);
  }
});

window.addEventListener("dmx-estado", (ev) => {
  const m = ev.detail;
  if (m.escenas) escenas = m.escenas;
  if (m.ejecutores) ejecutores = m.ejecutores;
  recibir(m.cues);
});
window.addEventListener("dmx-cues", (ev) => recibir(ev.detail.cues));
window.addEventListener("dmx-escenas", (ev) => {
  const antes = JSON.stringify([escenas.lista?.map((x) => x.nombre), escenas.propias?.map((x) => x.nombre)]);
  escenas = ev.detail;
  if (JSON.stringify([escenas.lista?.map((x) => x.nombre), escenas.propias?.map((x) => x.nombre)]) !== antes) recibir(cs);
});
window.addEventListener("dmx-ejecutores", (ev) => {
  const antes = JSON.stringify(ejecutores.map((x) => x.nombre));
  ejecutores = ev.detail || [];
  if (JSON.stringify(ejecutores.map((x) => x.nombre)) !== antes) recibir(cs);
});

// ------------------------------------------------------------- botones

$("cue-go").onclick = () => enviar({ tipo: "cue_go" });
$("cue-atras").onclick = () => enviar({ tipo: "cue_atras" });
$("cue-principio").onclick = () => enviar({ tipo: "cue_reiniciar" });
$("cues-lista").onchange = () => { enviar({ tipo: "cue_lista_elegir", nombre: $("cues-lista").value }); $("cues-lista").blur(); };
$("cues-nueva").onclick = () => {
  const nombre = $("cues-nombre").value.trim();
  if (!nombre) { $("cues-nombre").focus(); C.avisar("Escribí el nombre de la lista (ej.: Boda Pérez)"); return; }
  enviar({ tipo: "cue_lista_crear", nombre });
  $("cues-nombre").value = "";
};
$("cues-renombrar").onclick = () => {
  const nuevo = $("cues-nombre").value.trim();
  if (!nuevo) { $("cues-nombre").value = cs.activa || ""; $("cues-nombre").focus(); C.avisar("Escribí el nombre nuevo y tocá Renombrar"); return; }
  enviar({ tipo: "cue_lista_renombrar", nombre: cs.activa, nuevo });
  $("cues-nombre").value = "";
};
$("cues-nombre").addEventListener("keydown", (ev) => { if (ev.key === "Enter") $("cues-nueva").click(); });
$("cues-borrar-lista").onclick = () => {
  const b = $("cues-borrar-lista");
  if (!b.dataset.confirmar) {
    b.dataset.confirmar = "1"; b.textContent = "¿Seguro? Tocá de nuevo"; b.classList.add("activo");
    setTimeout(() => { delete b.dataset.confirmar; b.textContent = "Borrar lista"; b.classList.remove("activo"); }, 4000);
    return;
  }
  enviar({ tipo: "cue_lista_borrar", nombre: cs.activa });
};
$("cues-agregar").onclick = () => {
  borrador.push({ numero: proximoNumero(), nombre: "", escena: "", ejecutores: {}, bpm: null,
                  entrada: 2, salida: 2, espera: null, nota: "" });
  enfocarUltima = true;
  guardar();
};
$("cues-renumerar").onclick = () => {
  borrador.forEach((c, i) => { c.numero = String(i + 1); });
  guardar();
};

// ------------------------------------------------------------- teclado
// Barra espaciadora = GO y Retroceso = Atrás, desde cualquier pantalla, salvo cuando se
// está escribiendo. Un fader o una casilla con el foco no frenan el GO (en vivo pasa
// seguido después de tocar un ejecutor).

function escribiendo(el) {
  if (!el) return false;
  if (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
  return el.tagName === "INPUT" && !["range", "checkbox", "radio", "button", "color"].includes(el.type);
}

document.addEventListener("keydown", (ev) => {
  if (ev.ctrlKey || ev.altKey || ev.metaKey || escribiendo(ev.target)) return;
  if (ev.key !== " " && ev.key !== "Backspace") return;
  if (C.estado.vista === "linea") return;             // en Línea: Espacio = reproducir, Retroceso = borrar evento
  if (!cs.cues.length || document.querySelector("dialog[open]")) return;
  ev.preventDefault();
  // que el botón con el foco no se apriete también con la barra
  if (ev.target instanceof HTMLElement && ev.target !== document.body) ev.target.blur();
  if (ev.repeat) return;                              // mantener apretado no dispara varias
  enviar({ tipo: ev.key === " " ? "cue_go" : "cue_atras" });
});

// si el estado llegó antes de cargar este archivo
if (C.ultimoEstado) {
  if (C.ultimoEstado.escenas) escenas = C.ultimoEstado.escenas;
  if (C.ultimoEstado.ejecutores) ejecutores = C.ultimoEstado.ejecutores;
  recibir(C.ultimoEstado.cues);
} else {
  pintarCabecera(); pintarTabla(); pintarVivo();
}
}
