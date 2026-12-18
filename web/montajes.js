"use strict";
// Montajes por salón (controldmx/montajes.py): guardar el patch + 3D + grupos de cada lugar,
// cargarlos y adaptar las escenas, ejecutores y paletas a las luces nuevas.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const MOTIVOS = { nombre: "mismo nombre", grupo: "mismo grupo", modelo: "mismo modelo", tipo: "mismo tipo", familia: "parecida", "": "" };
let datos = { lista: [], actual: "", modificado: false };
let propuesta = null;          // respuesta «montaje_propuesta» mientras se revisa la correspondencia
let renombrando = "";          // montaje con el nombre en edición
let porBorrar = "", porBorrarHasta = 0;
let ok = { texto: "", hasta: 0 };       // último aviso del servidor (guardado, renombrado…)

const dialogo = $("montajes-dialogo");

function abrir() {
  propuesta = null;
  renombrando = "";
  pintar();
  if (!dialogo.open) dialogo.showModal();
}

$("montajes-abrir").onclick = abrir;
document.addEventListener("click", (ev) => { if (ev.target.closest("[data-abrir-montajes]")) abrir(); });
$("montajes-cerrar").onclick = () => dialogo.close();

window.addEventListener("dmx-estado", (ev) => {
  datos = ev.detail.montajes || { lista: [], actual: "", modificado: false };
  const nombre = datos.actual || "sin guardar";
  $("patch-montaje").textContent = nombre + (datos.modificado ? " · con cambios" : "");
  $("montajes-led").className = "led" + (datos.actual ? (datos.modificado ? " mal" : " ok") : "");
  $("montajes-abrir").title = `Montaje en uso: ${nombre}${datos.modificado ? " (con cambios sin guardar)" : ""}`;
  if (dialogo.open && !propuesta) pintar();
});

window.addEventListener("dmx-montaje_propuesta", (ev) => { propuesta = ev.detail; pintarCorrespondencia(); });

// ---------------------------------------------------------------- lista

const fecha = (t) => {
  const m = /^(\d{4})-(\d\d)-(\d\d) (\d\d:\d\d)/.exec(t || "");
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}` : "";
};

function fila(f) {
  const lugar = f.lugar && f.lugar.ancho ? `${f.lugar.ancho} × ${f.lugar.fondo} m` : "";
  const meta = [`${f.luces} ${f.luces === 1 ? "luz" : "luces"}`,
                f.estructuras ? `${f.estructuras} ${f.estructuras === 1 ? "estructura" : "estructuras"}` : "",
                f.grupos ? `${f.grupos} ${f.grupos === 1 ? "grupo" : "grupos"}` : "", lugar,
                f.guardado ? `guardado ${fecha(f.guardado)}` : ""].filter(Boolean).join(" · ");
  const actual = f.nombre === datos.actual;
  const nombre = renombrando === f.nombre
    ? `<input class="montaje-renombrar" id="montaje-nuevo-nombre" maxlength="40" value="${esc(f.nombre)}">`
    : `<b>${esc(f.nombre)}</b>${actual ? `<span class="montaje-chip ${datos.modificado ? "aviso" : "ok"}">${datos.modificado ? "en uso · con cambios" : "en uso"}</span>` : ""}`;
  const borrar = porBorrar === f.nombre && Date.now() < porBorrarHasta;
  return `
    <div class="montaje-fila ${actual ? "actual" : ""}" data-nombre="${esc(f.nombre)}">
      <div class="montaje-info"><div class="montaje-nombre">${nombre}</div><div class="montaje-meta">${esc(meta)}</div></div>
      <div class="montaje-acciones">
        ${renombrando === f.nombre
          ? `<button class="tecla" data-accion="renombrar-ok">Listo</button><button class="tecla" data-accion="renombrar-no">Cancelar</button>`
          : `<button class="tecla montaje-cargar" data-accion="cargar">${actual ? "Volver a cargar" : "Cargar…"}</button>
             <button class="tecla" data-accion="renombrar">Renombrar</button>
             <button class="tecla" data-accion="duplicar">Duplicar</button>
             <button class="tecla ${borrar ? "peligro activo" : ""}" data-accion="borrar">${borrar ? "¿Borrar? Sí" : "Borrar"}</button>`}
      </div>
    </div>`;
}

function pintar() {
  $("montajes-rotulo").textContent = "Salones";
  $("montajes-titulo").textContent = "Montajes";
  const propios = datos.lista.filter((f) => !f.respaldo);
  const respaldos = datos.lista.filter((f) => f.respaldo);
  const sugerido = datos.actual || "";
  $("montajes-cuerpo").innerHTML = `
    ${ok.texto && Date.now() < ok.hasta ? `<div class="montajes-ok ${ok.error ? "error" : ""}" role="status">${esc(ok.texto)}</div>` : ""}
    <p class="ayuda montajes-intro">Un montaje guarda lo que cambia de un salón a otro: el <b>patch</b>, el <b>escenario 3D</b>
      (lugar, tarimas, estructuras y objetos) y los <b>grupos</b>. Al cargar otro cambian las luces y el 3D;
      tus escenas, cues, ejecutores, efectos y paletas se quedan y se adaptan a las luces nuevas.</p>
    <form class="montajes-guardar" id="montajes-guardar">
      <div class="montaje-en-uso-grande">
        <span class="rotulo">En uso</span>
        <b>${esc(datos.actual || "Sin guardar")}</b>
        ${datos.modificado ? `<span class="montaje-chip aviso">con cambios sin guardar</span>` : ""}
      </div>
      <label class="campo">Guardar lo de ahora como
        <input id="montaje-nombre" maxlength="40" placeholder="Ej.: Salón Los Álamos" value="${esc(sugerido)}"></label>
      <button class="tecla guardar" type="submit">Guardar montaje</button>
    </form>
    <div class="montajes-lista">
      ${propios.length ? propios.map(fila).join("") : `<p class="ayuda montajes-vacio">Todavía no hay montajes guardados. Poné un nombre arriba y guardá el de ahora.</p>`}
      ${respaldos.length ? `<h3 class="montajes-seccion">Respaldos automáticos <span>se guardan solos antes de cargar otro montaje (quedan los últimos 5)</span></h3>
        ${respaldos.map(fila).join("")}` : ""}
    </div>`;
  const nombre = $("montaje-nombre");
  $("montajes-guardar").onsubmit = (ev) => {
    ev.preventDefault();
    const n = nombre.value.trim();
    if (!n) { nombre.focus(); return; }
    const existe = datos.lista.some((f) => f.nombre === n);
    if (existe && n !== datos.actual && !nombre.dataset.confirmar) {
      nombre.dataset.confirmar = "1";
      $("montajes-guardar").querySelector("button").textContent = "¿Reemplazar? Sí";
      return;
    }
    C.enviar({ tipo: "montaje_guardar", nombre: n });
  };
  nombre.oninput = () => { delete nombre.dataset.confirmar; $("montajes-guardar").querySelector("button").textContent = "Guardar montaje"; };
  $("montajes-cuerpo").querySelectorAll(".montaje-fila").forEach((el) => {
    const n = el.dataset.nombre;
    el.querySelectorAll("[data-accion]").forEach((b) => b.onclick = () => accion(b.dataset.accion, n));
  });
  const ren = $("montaje-nuevo-nombre");
  if (ren) {
    ren.focus();
    ren.select();
    ren.onkeydown = (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); accion("renombrar-ok", renombrando); }
      if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); accion("renombrar-no", renombrando); }
    };
  }
}

function accion(que, nombre) {
  if (que === "cargar") {
    $("montajes-cuerpo").innerHTML = `<p class="ayuda montajes-intro">Buscando qué luz del montaje «${esc(nombre)}» reemplaza a cada una de las de ahora…</p>`;
    C.enviar({ tipo: "montaje_proponer", nombre });
  } else if (que === "renombrar") {
    renombrando = nombre; pintar();
  } else if (que === "renombrar-no") {
    renombrando = ""; pintar();
  } else if (que === "renombrar-ok") {
    const nuevo = ($("montaje-nuevo-nombre")?.value || "").trim();
    renombrando = "";
    if (nuevo && nuevo !== nombre) C.enviar({ tipo: "montaje_renombrar", nombre, nuevo });
    else pintar();
  } else if (que === "duplicar") {
    C.enviar({ tipo: "montaje_duplicar", nombre });
  } else if (que === "borrar") {
    if (porBorrar === nombre && Date.now() < porBorrarHasta) {
      porBorrar = "";
      C.enviar({ tipo: "montaje_borrar", nombre });
    } else {
      porBorrar = nombre; porBorrarHasta = Date.now() + 4000;
      pintar();
      setTimeout(() => { if (dialogo.open && !propuesta) pintar(); }, 4100);
    }
  }
}

// ------------------------------------------------------- correspondencia

const LADO = { izquierda: "izq.", derecha: "der.", centro: "centro", "sin montar": "sin montar" };

function opcionNueva(n) {
  return `${n.numero} · ${n.nombre} — ${n.clase}, ${LADO[n.lado] || n.lado}`;
}

function pintarCorrespondencia() {
  const p = propuesta;
  if (!p) return;
  $("montajes-rotulo").textContent = "Cargar montaje";
  $("montajes-titulo").textContent = p.nombre;
  const elegido = new Map(p.propuesta.map((x) => [x.viejo, x.nuevo]));
  const motivo = new Map(p.propuesta.map((x) => [x.viejo, x.motivo]));
  const filas = p.viejas.map((v) => `
    <div class="corr-fila" data-viejo="${v.numero}">
      <div class="corr-luz">
        <b>${v.numero} · ${esc(v.nombre)}</b>
        <span>${esc(v.clase)} · ${esc(v.modelo)} · ${esc(LADO[v.lado] || v.lado)}${v.grupos_nombres.length ? ` · ${esc(v.grupos_nombres.join(", "))}` : ""}</span>
      </div>
      <div class="corr-usos ${v.usos ? "" : "tenue"}" title="Escenas propias, looks, efectos y paletas que usan esta luz">${v.usos ? `${v.usos} uso${v.usos === 1 ? "" : "s"}` : "sin usar"}</div>
      <div class="corr-flecha" aria-hidden="true">→</div>
      <select class="corr-elegir" aria-label="Luz del montaje nuevo para ${esc(v.nombre)}">
        <option value="">— Sin equivalente —</option>
        ${p.nuevas.map((n) => `<option value="${n.numero}" ${elegido.get(v.numero) === n.numero ? "selected" : ""}>${esc(opcionNueva(n))}</option>`).join("")}
      </select>
      <div class="corr-motivo" data-motivo>${esc(MOTIVOS[motivo.get(v.numero)] || "")}</div>
    </div>`).join("");
  $("montajes-cuerpo").innerHTML = `
    <p class="ayuda montajes-intro">Cada luz de ahora se reemplaza por la luz del montaje que elijas. Lo que usaban las
      escenas propias, los looks y efectos de los ejecutores, las paletas y Move in Black pasa a la luz nueva,
      traducido por función (color, intensidad, posición, estrobo…): lo que la luz nueva no tiene se omite.
      Antes de cargar se guarda solo un respaldo del montaje de ahora.</p>
    <div class="corr-tabla">
      <div class="corr-fila cabeza"><div>Luz de ahora</div><div>Uso</div><div></div><div>Luz del montaje «${esc(p.nombre)}»</div><div>Por</div></div>
      ${p.viejas.length ? filas : `<p class="ayuda">Ahora no hay luces en el patch: no hay nada para adaptar.</p>`}
    </div>
    <div class="corr-libres" id="corr-libres"></div>
    <footer class="mapeo-pie corr-pie">
      <label class="campo check"><input type="checkbox" id="corr-adaptar" checked> Adaptar escenas, ejecutores y paletas a las luces nuevas</label>
      <div class="corr-botones">
        <button class="tecla secundaria" id="corr-volver">Volver</button>
        <button class="tecla" id="corr-cargar">Cargar «${esc(p.nombre)}»</button>
      </div>
    </footer>`;
  const libres = () => {
    const usadas = new Set([...$("montajes-cuerpo").querySelectorAll(".corr-elegir")].map((s) => Number(s.value)).filter(Boolean));
    const repetidas = [...$("montajes-cuerpo").querySelectorAll(".corr-elegir")].map((s) => s.value).filter(Boolean);
    const dobles = new Set(repetidas.filter((x, i) => repetidas.indexOf(x) !== i));
    $("montajes-cuerpo").querySelectorAll(".corr-elegir").forEach((s) => s.classList.toggle("doble", dobles.has(s.value)));
    const sin = p.nuevas.filter((n) => !usadas.has(n.numero));
    $("corr-libres").innerHTML = (sin.length ? `<span class="rotulo">Luces nuevas que no reemplazan a ninguna:</span> ${sin.map((n) => `<span class="montaje-chip">${esc(n.nombre)}</span>`).join(" ")}` : "")
      + (dobles.size ? `<div class="corr-aviso">Hay luces nuevas elegidas para más de una luz de ahora: si las dos piden cosas distintas, manda la última.</div>` : "");
  };
  $("montajes-cuerpo").querySelectorAll(".corr-elegir").forEach((s) => s.onchange = () => {
    s.closest(".corr-fila").querySelector("[data-motivo]").textContent = "a mano";
    libres();
  });
  $("corr-adaptar").onchange = () => $("montajes-cuerpo").querySelector(".corr-tabla").classList.toggle("apagada", !$("corr-adaptar").checked);
  libres();
  $("corr-volver").onclick = () => { propuesta = null; pintar(); };
  $("corr-cargar").onclick = () => {
    const correspondencia = {};
    $("montajes-cuerpo").querySelectorAll(".corr-fila[data-viejo]").forEach((f) => {
      const v = f.querySelector(".corr-elegir").value;
      correspondencia[f.dataset.viejo] = v ? Number(v) : null;
    });
    C.enviar({ tipo: "montaje_cargar", nombre: p.nombre, correspondencia, adaptar: $("corr-adaptar").checked });
    propuesta = null;
    dialogo.close();
  };
}

window.addEventListener("dmx-error", (ev) => {
  if (!dialogo.open || !/^Montajes:/.test(ev.detail || "")) return;
  ok = { texto: ev.detail, hasta: Date.now() + 6000, error: true };
  if (propuesta === null) pintar();
});

// avisos del servidor (guardado, renombrado…): arriba de la lista unos segundos
window.addEventListener("dmx-aviso", (ev) => {
  if (dialogo.open && /^Montaje|^Copia/.test(ev.detail || "")) {
    ok = { texto: ev.detail, hasta: Date.now() + 5000, error: false };
    if (!propuesta) pintar();
    setTimeout(() => { if (dialogo.open && !propuesta) pintar(); }, 5100);
  } else if (/^Montaje «.*» cargado/.test(ev.detail || "")) {
    $("aviso").style.color = "var(--verde)";
    $("aviso").textContent = ev.detail;
    setTimeout(() => { $("aviso").style.color = ""; if ($("aviso").textContent === ev.detail) $("aviso").textContent = ""; }, 6000);
  }
});
}
