"use strict";
// «Al ritmo» (piloto automático para el DJ), botón de humo con temporizador y
// Move in Black. Todo corre en el servidor (controldmx/ritmo.py, humo.py,
// move_in_black.py); acá sólo se muestran y se cambian los ajustes.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const enviar = (m) => C.enviar(m);
const enfocado = (el) => document.activeElement === el;

let ritmo = null, humo = null, mib = null;

// ---------------------------------------------------------------- Al ritmo

$("al-ritmo").innerHTML = `
  <header class="rt-cabecera">
    <h3>Al ritmo</h3>
    <button class="tecla" id="rt-activo" title="Cambia de escena solo, al compás de la música"><span class="led"></span>Prender</button>
  </header>
  <div class="rt-estado" id="rt-estado">Apagado</div>
  <div class="rt-escucha" title="Lo que oye el micrófono (con BPM automático), relativo a lo que viene sonando">
    <div class="rt-medidor"><div id="rt-energia"></div><i id="rt-tema"></i></div>
    <span class="rt-oido" id="rt-oido">Sin audio</span>
  </div>
  <label class="control-esc rt-fila" title="Más sensible: detecta drops y subidas más chicas y oye música más bajita">Sensibilidad
    <input type="range" id="rt-sens" min="0" max="1" step="0.05"><output id="rt-sens-v"></output></label>
  <div class="rt-fila">
    <span class="rotulo">Cambia cada</span>
    <div class="segmentos chicos" id="rt-golpes"><button data-g="8">8</button><button data-g="16">16</button><button data-g="32">32</button></div>
    <span class="rotulo">golpes</span>
  </div>
  <div class="rt-dos">
    <label class="campo">Elige de
      <select id="rt-fuente">
        <option value="auto">Según la música</option><option value="cola">La cola</option>
        <option value="Tranqui">Tranqui</option><option value="Rápida">Rápida</option><option value="Bailable">Bailable</option>
      </select></label>
    <label class="campo">Género de la noche<select id="rt-genero"></select></label>
  </div>
  <div class="rt-dos">
    <label class="campo" title="Sólo escenas de este estilo (si no, según el género)">Estilo<select id="rt-estilo"></select></label>
    <label class="campo" title="Sólo escenas con este color">Color<select id="rt-color"></select></label>
  </div>
  <label class="rt-check"><input type="checkbox" id="rt-reposo"> Reposo tras
    <input type="number" id="rt-reposo-s" min="3" max="120" step="1"> s de silencio</label>
  <label class="rt-check"><input type="checkbox" id="rt-latigazos"> Latigazo de estrobo en los drops</label>
  <p class="ayuda" id="rt-ayuda"></p>`;

$("rt-activo").onclick = () => enviar({ tipo: "ritmo_config", activo: !(ritmo && ritmo.activo) });
$("rt-golpes").querySelectorAll("button").forEach((b) => b.onclick = () => enviar({ tipo: "ritmo_config", golpes: Number(b.dataset.g) }));
$("rt-fuente").onchange = () => enviar({ tipo: "ritmo_config", fuente: $("rt-fuente").value });
$("rt-genero").onchange = () => enviar({ tipo: "ritmo_config", genero: $("rt-genero").value });
$("rt-estilo").onchange = () => enviar({ tipo: "ritmo_config", estilo: $("rt-estilo").value });
$("rt-color").onchange = () => enviar({ tipo: "ritmo_config", color: $("rt-color").value });

// estilos y colores del catálogo de escenas (200 escenas, 2026-12-19)
function pintarFiltrosRitmo(r) {
  const cat = C.ultimoEstado && C.ultimoEstado.escenas && C.ultimoEstado.escenas.catalogo;
  if (!cat) return;
  const est = $("rt-estilo"), col = $("rt-color");
  const firma = JSON.stringify([cat.estilos, cat.colores]);
  if (est.dataset.firma !== firma) {
    est.dataset.firma = firma;
    est.innerHTML = `<option value="">Cualquiera (según el género)</option>`
      + cat.estilos.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
    col.innerHTML = `<option value="">Cualquiera</option>`
      + cat.colores.map((c) => `<option value="${esc(c.clave)}">${esc(c.nombre)}</option>`).join("");
  }
  if (!enfocado(est)) est.value = r.estilo || "";
  if (!enfocado(col)) col.value = r.color || "";
}
$("rt-reposo").onchange = () => enviar({ tipo: "ritmo_config", reposo: $("rt-reposo").checked });
$("rt-reposo-s").onchange = () => enviar({ tipo: "ritmo_config", reposo_segundos: Number($("rt-reposo-s").value) || 10 });
$("rt-latigazos").onchange = () => enviar({ tipo: "ritmo_config", latigazos: $("rt-latigazos").checked });
const textoSens = (v) => (v < 0.34 ? "baja" : v > 0.66 ? "alta" : "media");
$("rt-sens").addEventListener("input", () => { $("rt-sens-v").textContent = textoSens(Number($("rt-sens").value)); });
$("rt-sens").onchange = () => enviar({ tipo: "ritmo_config", sensibilidad: Number($("rt-sens").value) });

function pintarRitmo() {
  const r = ritmo;
  if (!r) return;
  $("rt-activo").classList.toggle("activo", r.activo);
  $("rt-activo").lastChild.textContent = r.activo ? "Prendido" : "Prender";
  $("al-ritmo").classList.toggle("prendido", r.activo);
  $("rt-golpes").querySelectorAll("button").forEach((b) => b.classList.toggle("activo", Number(b.dataset.g) === r.golpes));
  if (!enfocado($("rt-fuente"))) $("rt-fuente").value = r.fuente;
  const sel = $("rt-genero");
  const firma = r.generos.map((g) => g.clave).join(",");
  if (sel.dataset.firma !== firma) {
    sel.dataset.firma = firma;
    sel.innerHTML = r.generos.map((g) => `<option value="${esc(g.clave)}">${esc(g.nombre)}${g.bpm ? ` (${esc(g.bpm)} BPM)` : ""}</option>`).join("");
  }
  if (!enfocado(sel)) sel.value = r.genero;
  pintarFiltrosRitmo(r);
  $("rt-reposo").checked = r.reposo;
  if (!enfocado($("rt-reposo-s"))) $("rt-reposo-s").value = Math.round(r.reposo_segundos);
  $("rt-latigazos").checked = r.latigazos;
  if (!enfocado($("rt-sens")) && r.sensibilidad != null) {
    $("rt-sens").value = r.sensibilidad;
    $("rt-sens-v").textContent = textoSens(r.sensibilidad);
  }
  // medidor: barra = nivel de ahora (0 = borde del silencio, 1 = lo más fuerte de los
  // últimos minutos); rayita = energía del tema; rótulo = lo que entiende de la música
  const md = r.medidor || { estado: "sin_audio", nombre: "Sin audio", nivel: 0 };
  $("rt-energia").style.width = `${Math.round((md.nivel || 0) * 100)}%`;
  $("rt-energia").classList.toggle("latigazo", !!r.latigazo);
  const tema = $("rt-tema");
  tema.hidden = md.energia_tema == null;
  if (md.energia_tema != null) tema.style.left = `${Math.round(md.energia_tema * 100)}%`;
  const oido = $("rt-oido");
  oido.textContent = md.nombre;
  oido.dataset.estado = md.estado;
  oido.title = md.db == null ? "" : `${md.db} dBFS · piso ${md.piso} · silencio bajo ${md.umbral} · techo ${md.techo}`;
  let texto = "Apagado: la cola y las escenas se manejan a mano";
  if (r.activo) {
    if (r.en_reposo) texto = "En reposo: no hay música (vuelve sola)";
    else {
      const n = Math.max(1, Math.ceil(r.faltan_golpes));
      const filtro = [r.estilo, r.color].filter(Boolean).join(" · ");
      texto = `${r.fuente === "cola" ? "De la cola" : r.clase}${filtro && r.fuente !== "cola" ? ` (${filtro})` : ""} · cambia en ${n} ${n === 1 ? "golpe" : "golpes"}`;
    }
    if (r.latigazo) texto += " · ¡latigazo!";
  }
  $("rt-estado").textContent = texto;
  $("rt-ayuda").textContent = r.audio ? ""
    : "Prendé «BPM automático» para que siga la energía de la música, entre en reposo y tire latigazos.";
}

// ---------------------------------------------------------------------- humo

$("humo-bloque").innerHTML = `
  <header class="rt-cabecera"><h3>💨 Humo</h3><span class="rotulo" id="hm-estado"></span></header>
  <button class="tecla hm-boton" id="hm-boton" title="Larga humo mientras lo mantenés apretado">💨 Humo (mantener)</button>
  <div class="rt-fila">
    <label class="rt-check" title="Temporizador"><input type="checkbox" id="hm-temp"> ⏱</label>
    <input type="number" id="hm-seg" min="1" max="120" step="1" aria-label="Segundos de humo"> s cada
    <input type="number" id="hm-min" min="0.5" max="120" step="0.5" aria-label="Minutos entre disparos"> min
  </div>
  <p class="ayuda" id="hm-ayuda"></p>`;

/** Botón de mantener: aprieta al bajar, suelta al levantar o si se pierde el puntero.
 *  Si la pantalla se cierra o se corta, el servidor lo suelta solo. */
function botonHumo(b) {
  const soltar = () => {
    if (!b.classList.contains("apretado")) return;
    b.classList.remove("apretado");
    enviar({ tipo: "humo_pulsar", activo: false });
  };
  b.addEventListener("pointerdown", (ev) => {
    if (b.disabled) return;
    b.setPointerCapture(ev.pointerId);
    b.classList.add("apretado");
    enviar({ tipo: "humo_pulsar", activo: true });
  });
  b.addEventListener("pointerup", soltar);
  b.addEventListener("pointercancel", soltar);
  b.addEventListener("lostpointercapture", soltar);
  window.addEventListener("blur", soltar);
}
botonHumo($("hm-boton"));
botonHumo($("humo-tab"));

$("hm-temp").onchange = () => enviar({ tipo: "humo_config", temporizador: $("hm-temp").checked,
                                       segundos: Number($("hm-seg").value), minutos: Number($("hm-min").value) });
$("hm-seg").onchange = () => enviar({ tipo: "humo_config", segundos: Number($("hm-seg").value) || 10 });
$("hm-min").onchange = () => enviar({ tipo: "humo_config", minutos: Number($("hm-min").value) || 5 });

function mmss(s) {
  const m = Math.floor(s / 60), r = Math.round(s % 60);
  return m ? `${m}:${String(r).padStart(2, "0")} min` : `${r} s`;
}

function pintarHumo() {
  const h = humo;
  if (!h) return;
  const hay = h.maquinas.length > 0;
  const ayuda = hay ? `Máquina: ${h.maquinas.join(", ")}`
    : "No hay máquina de humo en el patch: agregala en Patch (tipo «Máquina de humo DMX», 1 o 2 canales).";
  for (const b of [$("hm-boton"), $("humo-tab")]) {
    b.disabled = !hay;
    b.title = hay ? "Larga humo mientras lo mantenés apretado" : ayuda;
    b.classList.toggle("saliendo", h.saliendo);
  }
  $("hm-temp").disabled = !hay;
  $("hm-temp").checked = h.temporizador;
  if (!enfocado($("hm-seg"))) $("hm-seg").value = Math.round(h.segundos);
  if (!enfocado($("hm-min"))) $("hm-min").value = h.minutos;
  $("hm-ayuda").textContent = ayuda;
  let estado = "";
  if (h.saliendo) estado = h.motivo === "temporizador" ? `saliendo · quedan ${mmss(h.faltan)}` : "saliendo";
  else if (h.temporizador && h.faltan != null) estado = `próximo en ${mmss(h.faltan)}`;
  $("hm-estado").textContent = estado;
  $("humo-tab").textContent = h.temporizador && !h.saliendo ? "💨 Humo ⏱" : "💨 Humo";
}

// ------------------------------------------------------------- Move in Black

$("mib-bloque").innerHTML = `
  <header class="rt-cabecera"><h3>Move in Black</h3></header>
  <label class="rt-check"><input type="checkbox" id="mib-activo"> Apagar la luz mientras cambia color / gobo</label>
  <label class="rt-check"><input type="checkbox" id="mib-pos"> También en los saltos grandes de posición</label>
  <label class="control-esc rt-fila">Tiempo a oscuras <input type="range" id="mib-tiempo" min="0.3" max="0.5" step="0.05"><output id="mib-tiempo-v"></output></label>
  <div class="mib-luces" id="mib-luces"></div>
  <p class="ayuda">Con una escena propia, la luz que está apagada deja lista la rueda y la posición del próximo paso.</p>`;

const configMib = (m) => enviar({ tipo: "mib_config", ...m });
$("mib-activo").onchange = () => configMib({ activo: $("mib-activo").checked });
$("mib-pos").onchange = () => configMib({ posicion: $("mib-pos").checked });
$("mib-tiempo").addEventListener("input", () => { $("mib-tiempo-v").textContent = `${Number($("mib-tiempo").value).toFixed(2)} s`; });
$("mib-tiempo").onchange = () => configMib({ tiempo: Number($("mib-tiempo").value) });

function pintarMib() {
  const m = mib;
  if (!m) return;
  $("mib-activo").checked = m.activo;
  $("mib-pos").checked = m.posicion;
  if (!enfocado($("mib-tiempo"))) {
    $("mib-tiempo").value = m.tiempo;
    $("mib-tiempo-v").textContent = `${Number(m.tiempo).toFixed(2)} s`;
  }
  const firma = JSON.stringify([m.luces, m.excluir, m.activo]);
  const cont = $("mib-luces");
  if (cont.dataset.firma !== firma) {
    cont.dataset.firma = firma;
    cont.innerHTML = m.luces.length
      ? m.luces.map((l) => `<label class="rt-chip"><input type="checkbox" data-n="${l.numero}"
          ${m.excluir.includes(l.numero) ? "" : "checked"} ${m.activo ? "" : "disabled"}> ${esc(l.nombre)}</label>`).join("")
      : `<span class="rotulo">No hay luces con rueda de color, gobo o movimiento en el patch.</span>`;
    cont.querySelectorAll("input").forEach((inp) => inp.onchange = () => {
      const excluir = [...cont.querySelectorAll("input")].filter((x) => !x.checked).map((x) => Number(x.dataset.n));
      configMib({ excluir });
    });
  }
  const oscuras = new Set(m.a_oscuras || []);
  cont.querySelectorAll(".rt-chip").forEach((chip) =>
    chip.classList.toggle("a-oscuras", oscuras.has(Number(chip.querySelector("input").dataset.n))));
}

// -------------------------------------------------------------------- avisos

function recibir(m) {
  if (!m) return;
  ritmo = m.ritmo; humo = m.humo; mib = m.mib;
  pintarRitmo(); pintarHumo(); pintarMib();
}
window.addEventListener("dmx-ritmo", (ev) => recibir(ev.detail));
window.addEventListener("dmx-estado", (ev) => recibir(ev.detail.ritmo));
if (C.ultimoEstado) recibir(C.ultimoEstado.ritmo);
}
