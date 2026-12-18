"use strict";
// Programador por luz: elegís luces (botones o tocándolas en el 3D) y las manejás con
// color, intensidad, posición y el resto de sus funciones. Manda sobre escenas y faders.
// Se monta en dos lugares: la pestaña Programador y el panel del Escenario 3D.
{
const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const COLORES_EQ = ["#4cc3ff", "#ff3d7f", "#8be06a", "#b48cff", "#ffb04a", "#36d6c3", "#ff6b4a", "#e3e36a"];
const RAPIDOS = [
  ["Rojo", "#ff0000"], ["Naranja", "#ff6000"], ["Ámbar", "#ffa000"], ["Amarillo", "#ffe000"],
  ["Verde", "#00ff20"], ["Cian", "#00e0ff"], ["Azul", "#0030ff"], ["Violeta", "#7000ff"],
  ["Magenta", "#ff00c0"], ["Rosa", "#ff4080"], ["Cálido", "#ffc070"], ["Blanco", "#ffffff"],
];
// temperaturas de blanco rápidas (Kelvin): vela, incandescente, halógena, neutro, día, frío
const TEMPERATURAS = [[2200, "Vela"], [2700, "Cálido"], [3200, "Halógena"], [4300, "Neutro"], [5600, "Día"], [8000, "Frío"]];
const NOMBRE_LED = { "color.rojo": "Rojo", "color.verde": "Verde", "color.azul": "Azul", "color.blanco": "Blanco",
                     "color.ambar": "Ámbar", "color.lima": "Lima", "color.uv": "UV" };
let pedido = { rgb: null, kelvin: null };   // último color pedido (para sumarle UV sin perderlo)
let uvPedido = 0;
const NOMBRE = { "intensidad": "Intensidad", "obturador": "Estrobo", "posicion.velocidad": "Velocidad de movimiento",
                 "efecto.programa": "Programa interno", "efecto.velocidad": "Velocidad del programa",
                 "color.macro": "Macro de color", "haz.zoom": "Zoom", "control": "Reset" };

const seleccion = new Set();
const montajes = [];        // contenedores donde está montado
const pendientes = new Map();
let programado = false;
const otrasRangos = new Map(); // «atributo|celda» → tramos, para que el selector siga al valor
let espejo = "no";          // posición: «no» · «derecha» (mitad derecha al revés) · «pares» (alternadas)

// Orden izquierda → derecha del escenario (lo calcula el servidor con la posición real de
// cada luz) y las partes de una selección: igual que en los efectos (controldmx\grupos.py).
const grupos = {
  ordenar(numeros) {
    const orden = C.estado.orden_escenario || [];
    const lugar = (n) => { const i = orden.indexOf(n); return i < 0 ? 1e6 + n : i; };
    return [...numeros].map(Number).sort((a, b) => lugar(a) - lugar(b));
  },
  partir(numeros, parte) {
    const o = grupos.ordenar(numeros), n = o.length, mitad = Math.floor(n / 2);
    if (parte === "izquierda") return o.slice(0, mitad);
    if (parte === "derecha") return mitad ? o.slice(n - mitad) : [];
    if (parte === "centro") return n % 2 ? [o[mitad]] : [];
    if (parte === "impares") return o.filter((_, i) => i % 2 === 0);
    if (parte === "pares") return o.filter((_, i) => i % 2 === 1);
    return o;
  },
  guardados() {
    const hay = new Set(patch().map((e) => e.numero));
    return (C.estado.grupos || []).map((g) => ({ ...g, luces: g.luces.filter((n) => hay.has(n)) })).filter((g) => g.luces.length);
  },
};
window.ControlDMX.grupos = grupos;

function enviarPronto(clave, m) {
  pendientes.set(clave, m);
  if (programado) return;
  programado = true;
  requestAnimationFrame(() => { pendientes.forEach((x) => C.enviar(x)); pendientes.clear(); programado = false; });
}

const patch = () => C.estado.patch || [];
const elegidas = () => patch().filter((e) => seleccion.has(e.numero) && e.perfil);
const deHex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));

/** Valor actual de un atributo en la primera luz elegida: programador o lo que sale. */
function valorActual(e, atributo, celda = "") {
  const prog = (C.estado.programador || {})[e.numero] || {};
  const v = prog[`${atributo}|${celda || "*"}`] ?? prog[`${atributo}|*`];
  if (v !== undefined) return v;
  const i = e.canales.findIndex((c) => c.atributo === atributo && (!celda || c.celda === celda));
  // sin canal de intensidad: el dimmer virtual arranca a fondo
  if (i < 0 && atributo === "intensidad") return 255;
  return i >= 0 ? (C.estado.salida[(e.inicio ?? e.direccion) - 1 + i] || 0) : 0;
}

/** Color que da ahora la luz (mezcla real de sus LED, web/luz.js), sin el dimmer: [r, g, b] 0..1. */
function colorVisible(e) {
  const tiene = (a) => e.canales.some((c) => c.atributo === a);
  const { rgb } = C.luz.visible((a) => (tiene(a) ? valorActual(e, a) / 255 : null), e.fisico);
  const pico = Math.max(...rgb);
  return pico > 0 ? rgb.map((x) => x / pico) : [0, 0, 0];
}

/** Manda el color pedido (o la temperatura) con el UV a las luces elegidas. */
function mandarColor(clave = "color") {
  const m = { tipo: "prog_color", numeros: numeros(), uv: uvPedido };
  if (pedido.kelvin) m.kelvin = pedido.kelvin;
  const [r, g, b] = (pedido.rgb || [1, 1, 1]).map((x) => Math.round(x * 255));
  Object.assign(m, { r, g, b });
  enviarPronto(clave, m);
}

/** Luces elegidas que tienen pan (las que el espejo afecta). */
function movibles(sel) { return sel.filter((e) => e.canales.some((c) => c.atributo === "posicion.pan")).map((e) => e.numero); }

/** Las que van con el pan al revés según el espejo elegido (orden del escenario). */
function espejadas(sel) {
  if (espejo === "no") return [];
  return grupos.partir(movibles(sel), espejo === "derecha" ? "derecha" : "pares");
}

/** Intensidad (pedido del 2026-12-18): la barra va en % de brillo. En un dimmer real el
 * canal recibe el valor con la curva del perfil (prog_nivel en el servidor); el valor DMX
 * guardado no cambia, así que escenas y paletas grabadas antes siguen iguales. */
const conDimmer = (e) => e.canales.some((c) => c.atributo === "intensidad");
function nivelActual(e) {
  const v = valorActual(e, "intensidad");
  return conDimmer(e) ? C.luz.nivelDeDmx(v, e.fisico) : v / 255;
}
function textoNivel(e, nivel) {
  const pct = `${Math.round(nivel * 100)} %`;
  if (!e || !conDimmer(e)) return pct;
  return `${pct} · DMX ${Math.round(C.luz.curva(nivel, e.fisico) * 255)}`;
}

function tieneAtributo(atributo) { return elegidas().some((e) => e.canales.some((c) => c.atributo === atributo)); }

function plantilla() {
  const lista = patch();
  const sel = elegidas();
  const primera = sel[0];
  const tipos = [...new Set(lista.filter((e) => e.perfil).map((e) => e.tipo))];
  const NOMBRE_TIPO = { par: "PAR", cabeza_movil: "Cabezas", laser: "Láser", barra: "Barras", estrobo: "Estrobos" };
  let html = `
    <div class="prog-seleccion">
      ${lista.map((e, k) => `<button class="prog-luz ${seleccion.has(e.numero) ? "activo" : ""}" data-n="${e.numero}"
          style="--c:${COLORES_EQ[k % COLORES_EQ.length]}" ${e.perfil ? "" : "disabled title=\"Sin perfil\""}>
          <b>${e.numero}</b>${esc(e.nombre)}</button>`).join("")}
      <div class="prog-grupos">
        <button class="tecla chica" data-g="todas">Todas</button>
        ${tipos.map((t) => `<button class="tecla chica" data-g="${t}">${NOMBRE_TIPO[t] || t}</button>`).join("")}
        ${grupos.guardados().map((g) => `<span class="paleta"><button class="tecla chica grupo" data-grupo="${esc(g.nombre)}"
            title="${g.luces.length} luces">${esc(g.nombre)}</button><button class="paleta-x" data-borrar-grupo="${esc(g.nombre)}" aria-label="Borrar el grupo ${esc(g.nombre)}">✕</button></span>`).join("")}
        <button class="tecla chica" data-g="ninguna">Ninguna</button>
      </div>
      ${sel.length >= 2 ? `
      <div class="prog-grupos prog-partes">
        <span class="rotulo">De las elegidas, quedarse con</span>
        <button class="tecla chica" data-parte="izquierda">Mitad izquierda</button>
        <button class="tecla chica" data-parte="derecha">Mitad derecha</button>
        <button class="tecla chica" data-parte="impares">1.ª, 3.ª, 5.ª…</button>
        <button class="tecla chica" data-parte="pares">2.ª, 4.ª, 6.ª…</button>
        <span class="prog-guardar-grupo">
          <input class="grupo-nombre" placeholder="Nombre del grupo" maxlength="30" aria-label="Nombre del grupo">
          <button class="tecla chica" data-guardar-grupo>Guardar como grupo</button>
        </span>
      </div>` : ""}
    </div>`;
  if (!sel.length) {
    return html + `<div class="prog-vacio">
      <div class="prog-vacio-titulo">Elegí qué luces querés manejar</div>
      <ol>
        <li><b>Tocá una luz</b> de arriba, o varias para manejarlas juntas.</li>
        <li>O usá un <b>grupo</b>: Todas, PAR, Cabezas… o los que guardes vos.</li>
        <li>En el <b>Escenario 3D</b> también podés tocarlas directamente.</li>
      </ol>
      <p>Lo que hagas acá manda sobre las escenas y los faders hasta que toques <b>Soltar</b>.</p>
    </div>`;
  }
  const LEDS = C.luz.ATRIBUTOS;
  const conColor = sel.some((e) => e.canales.some((c) => LEDS.includes(c.atributo)));
  html += `<div class="prog-controles">`;
  if (tieneAtributo("intensidad") || conColor) {
    const virtual = !tieneAtributo("intensidad");
    const ref = sel.find((e) => conDimmer(e)) || primera;
    const nivel = ref ? nivelActual(ref) : 0;
    const curvas = [...new Set(sel.filter(conDimmer).map((e) => (C.luz.curva(0.5, e.fisico) < 0.5 ? "suave" : "lineal")))];
    html += `
      <section class="prog-bloque">
        <h4>Intensidad ${virtual ? `<span class="rotulo" title="La luz no tiene canal de intensidad: la consola escala los colores">dimmer virtual</span>`
          : curvas.includes("suave") ? `<span class="rotulo" title="El tipo de luz tiene curva de dimmer suave (Biblioteca › Color y dimmer): la barra va en % de brillo y el canal recibe el valor con la curva">curva suave</span>` : ""}</h4>
        <input type="range" class="prog-int" min="0" max="1000" value="${Math.round(nivel * 1000)}" data-nivel aria-label="Intensidad">
        <div class="prog-int-valor rotulo">${textoNivel(ref, nivel)}</div>
      </section>`;
  }
  if (conColor) {
    // selector único: funciona igual para un PAR RGB que para uno RGBWA+UV (la consola
    // reparte el color entre los LED que tenga cada luz; controldmx/luz.py)
    const actual = primera ? colorVisible(primera) : [1, 1, 1];
    const { h, s } = C.luz.aHsv(actual);
    const px = 50 + Math.cos(h * 2 * Math.PI) * s * 50, py = 50 - Math.sin(h * 2 * Math.PI) * s * 50;
    const tipos = [...new Set(sel.flatMap((e) => e.canales.filter((c) => LEDS.includes(c.atributo)).map((c) => c.atributo)))];
    const leds = tipos.map((a) => NOMBRE_LED[a]).join(" · ");
    html += `
      <section class="prog-bloque prog-color">
        <h4>Color <span class="rotulo" title="La consola reparte el color entre los LED de cada luz">LED: ${esc(leds)}</span></h4>
        <div class="prog-color-cuerpo">
          <div class="prog-rueda" tabindex="0" role="slider" aria-label="Rueda de color: tono y saturación">
            <div class="prog-rueda-punto" style="left:${px}%;top:${py}%;--gel:${C.luz.aHex(actual)}"></div>
          </div>
          <div class="prog-color-lado">
            <div class="prog-vista"><span class="prog-vista-muestra" style="--m:${C.luz.aHex(actual)}"></span>
              <span class="rotulo">Lo que da la luz ahora</span>
              <input type="color" class="prog-picker" value="${C.luz.aHex(actual)}" aria-label="Elegir el tono exacto" title="Elegir el tono exacto"></div>
            <div class="prog-rapidos">${RAPIDOS.map(([n, c]) =>
              `<button class="prog-muestra" style="--m:${c}" data-color="${c}" title="${n}" aria-label="${n}"></button>`).join("")}</div>
          </div>
        </div>
        <div class="prog-temp">
          <span class="rotulo">Blanco por temperatura</span>
          <div class="prog-temp-botones">${TEMPERATURAS.map(([k, n]) =>
            `<button class="tecla chica" data-kelvin="${k}" style="--m:${C.luz.aHex(C.luz.kelvin(k))}" title="${k} K">${n}<small>${k} K</small></button>`).join("")}</div>
          <input type="range" class="prog-kelvin" min="2000" max="10000" step="100" value="${pedido.kelvin || 4300}" aria-label="Temperatura de color en Kelvin">
          <span class="prog-kelvin-valor rotulo">${pedido.kelvin || 4300} K</span>
        </div>
        <label class="prog-uv-fila"><span>UV / luz negra${tipos.includes("color.uv") ? "" : ` <span class="rotulo" title="Ninguna de las elegidas tiene LED UV: se simula con violeta">(simulado)</span>`}</span>
          <input type="range" class="prog-uv" min="0" max="255" value="${uvPedido}" aria-label="UV"></label>
        <details class="prog-leds"><summary>LED uno por uno</summary>
          ${tipos.map((a) => `<label class="prog-led"><span>${NOMBRE_LED[a]}</span>
            <input type="range" min="0" max="255" value="${primera ? valorActual(primera, a) : 0}" data-atr="${a}" aria-label="${NOMBRE_LED[a]}"></label>`).join("")}
        </details>
      </section>`;
  }
  if (tieneAtributo("posicion.pan") || tieneAtributo("posicion.tilt")) {
    const pan = primera ? valorActual(primera, "posicion.pan") : 128, tilt = primera ? valorActual(primera, "posicion.tilt") : 128;
    html += `
      <section class="prog-bloque">
        <h4>Posición <span class="rotulo">pan ↔ · tilt ↕</span></h4>
        <div class="prog-pad" tabindex="0" aria-label="Posición pan y tilt">
          <div class="prog-pad-punto" style="left:${pan / 255 * 100}%;top:${(1 - tilt / 255) * 100}%"></div>
        </div>
        <div class="prog-pad-pie">
          <button class="tecla chica" data-centrar>Centrar</button>
          ${movibles(sel).length >= 2 ? `
          <span class="rotulo">Espejo</span>
          <div class="segmentos chicos">${[["no", "No"], ["derecha", "Mitad derecha"], ["pares", "Alternadas"]].map(([v, t]) =>
            `<button data-espejo="${v}" class="${espejo === v ? "activo" : ""}">${t}</button>`).join("")}</div>` : ""}
        </div>
        ${espejo !== "no" && movibles(sel).length >= 2 ? `<p class="ayuda">Al revés (pan espejado): ${
          esc(espejadas(sel).map((n) => patch().find((e) => e.numero === n)?.nombre || n).join(", ") || "ninguna")}</p>` : ""}
      </section>`;
  }
  // el resto de las funciones de la(s) luz(es): una barra por función, con sus tramos
  const otras = new Map();
  for (const e of sel) e.canales.forEach((c, i) => {
    if (/^color\.(rojo|verde|azul|blanco|ambar|lima|uv)$|^intensidad$|^posicion\.(pan|tilt)$/.test(c.atributo)) return;
    const clave = `${c.atributo}|${c.celda || ""}`;
    if (!otras.has(clave)) otras.set(clave, { atributo: c.atributo, celda: c.celda || "", nombre: c.nombre, rangos: e.rangos[i] || [], e });
  });
  otrasRangos.clear();
  otras.forEach((o) => otrasRangos.set(`${o.atributo}|${o.celda}`, o.rangos));
  if (otras.size) {
    html += `<section class="prog-bloque ancho"><h4>Otras funciones</h4><div class="prog-otras">` +
      [...otras.values()].map((o) => {
        const v = valorActual(o.e, o.atributo, o.celda);
        const tramos = o.rangos.length ? `<select class="prog-tramo" aria-label="Tramo de ${esc(o.nombre)}">${o.rangos.map((r) =>
          `<option value="${Math.round((r.desde + r.hasta) / 2)}" ${v >= r.desde && v <= r.hasta ? "selected" : ""}>${esc(r.nombre || `${r.desde}–${r.hasta}`)}</option>`).join("")}</select>` : "";
        return `<div class="prog-otra" data-atr="${o.atributo}" data-celda="${esc(o.celda)}">
          <span>${esc(o.nombre || NOMBRE[o.atributo] || o.atributo)}</span>
          <input type="range" min="0" max="255" value="${v}" aria-label="${esc(o.nombre || o.atributo)}">
          <span class="prog-fino">
            <button type="button" data-paso="-5" aria-label="Bajar 5" title="Bajar 5">−5</button>
            <input type="number" min="0" max="255" value="${v}" aria-label="Valor exacto">
            <button type="button" data-paso="5" aria-label="Subir 5" title="Subir 5">+5</button>
          </span>${tramos}</div>`;
      }).join("") + `</div></section>`;
  }
  // paletas: tocar = aplicar a las luces elegidas; guardar = lo que tienen ahora en el programador
  const paletas = C.estado.paletas || [];
  const ICONO = { color: "●", posicion: "✥", haz: "✦", todo: "★" };
  html += `<section class="prog-bloque ancho"><h4>Paletas <span class="rotulo">tocá una para aplicarla a las luces elegidas</span></h4>
      <div class="prog-paletas">${paletas.length ? paletas.map((p) =>
        `<span class="paleta"><button class="tecla chica" data-paleta="${esc(p.nombre)}">${ICONO[p.tipo] || ""} ${esc(p.nombre)}</button><button class="paleta-x" data-borrar-paleta="${esc(p.nombre)}" aria-label="Borrar paleta">✕</button></span>`).join("")
        : `<span class="rotulo">Todavía no hay paletas.</span>`}</div>
      <div class="prog-paletas">
        <input class="paleta-nombre" placeholder="Nombre de la paleta" maxlength="30">
        <button class="tecla chica" data-guardar-paleta="color">Guardar color</button>
        <button class="tecla chica" data-guardar-paleta="posicion">Guardar posición</button>
        <button class="tecla chica" data-guardar-paleta="haz">Guardar haz/efectos</button>
        <button class="tecla chica" data-guardar-paleta="todo">Guardar todo</button>
      </div></section>`;
  html += `</div>
    <div class="prog-pie">
      <button class="tecla" data-limpiar="sel">Soltar las elegidas</button>
      <button class="tecla" data-limpiar="todo">Soltar todo</button>
      <span class="rotulo">El programador manda sobre escenas y faders. «Foto de la salida» en Mis escenas lo graba.</span>
    </div>`;
  return html;
}

function pintar() {
  for (const caja of montajes) {
    if (caja.contains(document.activeElement) && ["range", "number"].includes(document.activeElement.type)) continue;
    caja.innerHTML = plantilla();
    conectar(caja);
  }
}

function numeros() { return [...seleccion]; }

function conectar(caja) {
  // tocar una luz la suma o la saca de la selección (varias a la vez)
  caja.querySelectorAll(".prog-luz").forEach((b) => b.onclick = () => {
    const n = Number(b.dataset.n);
    seleccion.has(n) ? seleccion.delete(n) : seleccion.add(n);
    pintar();
    window.dispatchEvent(new CustomEvent("dmx-seleccion", { detail: [...seleccion] }));
  });
  caja.querySelectorAll("[data-g]").forEach((b) => b.onclick = () => {
    const g = b.dataset.g;
    seleccion.clear();
    if (g !== "ninguna") patch().filter((e) => e.perfil && (g === "todas" || e.tipo === g)).forEach((e) => seleccion.add(e.numero));
    pintar();
    window.dispatchEvent(new CustomEvent("dmx-seleccion", { detail: [...seleccion] }));
  });
  const avisarSeleccion = () => { pintar(); window.dispatchEvent(new CustomEvent("dmx-seleccion", { detail: [...seleccion] })); };
  caja.querySelectorAll("[data-grupo]").forEach((b) => b.onclick = () => {
    const g = grupos.guardados().find((x) => x.nombre === b.dataset.grupo);
    seleccion.clear();
    (g ? g.luces : []).forEach((n) => seleccion.add(n));
    avisarSeleccion();
  });
  caja.querySelectorAll("[data-borrar-grupo]").forEach((b) => b.onclick = () =>
    C.enviar({ tipo: "grupo_borrar", nombre: b.dataset.borrarGrupo }));
  caja.querySelectorAll("[data-parte]").forEach((b) => b.onclick = () => {
    const parte = grupos.partir(elegidas().map((e) => e.numero), b.dataset.parte);
    seleccion.clear();
    parte.forEach((n) => seleccion.add(n));
    avisarSeleccion();
  });
  const guardarGrupo = caja.querySelector("[data-guardar-grupo]");
  if (guardarGrupo) guardarGrupo.onclick = () => {
    const nombre = caja.querySelector(".grupo-nombre").value.trim();
    if (!nombre) { caja.querySelector(".grupo-nombre").focus(); return; }
    C.enviar({ tipo: "grupo_guardar", nombre, numeros: grupos.ordenar(numeros()) });
  };
  caja.querySelectorAll("[data-espejo]").forEach((b) => b.onclick = () => { espejo = b.dataset.espejo; pintar(); });
  caja.querySelectorAll("input[data-atr]").forEach((inp) => inp.addEventListener("input", () =>
    enviarPronto(`p-${inp.dataset.atr}`, { tipo: "prog_poner", numeros: numeros(), atributo: inp.dataset.atr, valor: Number(inp.value) })));
  const barraNivel = caja.querySelector("input[data-nivel]");
  if (barraNivel) {
    const ponerNivel = (nivel) => {
      nivel = Math.min(1, Math.max(0, nivel));
      barraNivel.value = Math.round(nivel * 1000);
      const sel = elegidas();
      caja.querySelector(".prog-int-valor").textContent = textoNivel(sel.find(conDimmer) || sel[0], nivel);
      enviarPronto("p-nivel", { tipo: "prog_nivel", numeros: numeros(), nivel });
    };
    barraNivel.addEventListener("input", () => ponerNivel(Number(barraNivel.value) / 1000));
    barraNivel.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      ponerNivel(Number(barraNivel.value) / 1000 + (ev.deltaY < 0 ? 0.01 : -0.01));
    }, { passive: false });
  }
  // color: muestras, rueda, selector exacto, temperatura y UV (todo pasa por prog_color)
  const verColor = (rgb) => {
    const hexa = C.luz.aHex(rgb);
    caja.querySelectorAll(".prog-vista-muestra").forEach((m) => m.style.setProperty("--m", hexa));
    const pk = caja.querySelector(".prog-picker");
    if (pk && document.activeElement !== pk) pk.value = hexa;
  };
  const elegirRgb = (rgb, clave = "color") => { pedido = { rgb, kelvin: null }; verColor(rgb); mandarColor(clave); };
  caja.querySelectorAll(".prog-muestra").forEach((b) => b.onclick = () =>
    elegirRgb(deHex(b.dataset.color).map((x) => x / 255)));
  const picker = caja.querySelector(".prog-picker");
  if (picker) picker.addEventListener("input", () => elegirRgb(deHex(picker.value).map((x) => x / 255)));
  const rueda = caja.querySelector(".prog-rueda");
  if (rueda) {
    const tocar = (ev) => {
      const r = rueda.getBoundingClientRect();
      const dx = (ev.clientX - r.left) / r.width * 2 - 1, dy = 1 - (ev.clientY - r.top) / r.height * 2;
      const s = Math.min(1, Math.hypot(dx, dy)), h = ((Math.atan2(dy, dx) / (2 * Math.PI)) + 1) % 1;
      const rgb = C.luz.hsv(h, s, 1);
      const punto = rueda.querySelector(".prog-rueda-punto");
      punto.style.left = `${50 + Math.cos(h * 2 * Math.PI) * s * 50}%`;
      punto.style.top = `${50 - Math.sin(h * 2 * Math.PI) * s * 50}%`;
      punto.style.setProperty("--gel", C.luz.aHex(rgb));
      elegirRgb(rgb);
    };
    rueda.addEventListener("pointerdown", (ev) => { rueda.setPointerCapture(ev.pointerId); tocar(ev); });
    rueda.addEventListener("pointermove", (ev) => { if (rueda.hasPointerCapture(ev.pointerId)) tocar(ev); });
  }
  const kelvin = caja.querySelector(".prog-kelvin");
  const ponerKelvin = (k) => {
    pedido = { rgb: C.luz.kelvin(k), kelvin: k };
    if (kelvin) kelvin.value = k;
    caja.querySelectorAll(".prog-kelvin-valor").forEach((x) => { x.textContent = `${k} K`; });
    verColor(pedido.rgb);
    mandarColor();
  };
  if (kelvin) kelvin.addEventListener("input", () => ponerKelvin(Number(kelvin.value)));
  caja.querySelectorAll("[data-kelvin]").forEach((b) => b.onclick = () => ponerKelvin(Number(b.dataset.kelvin)));
  const uv = caja.querySelector(".prog-uv");
  if (uv) uv.addEventListener("input", () => {
    uvPedido = Number(uv.value);
    if (!pedido.rgb) { const e = elegidas()[0]; pedido = { rgb: e ? colorVisible(e) : [0, 0, 0], kelvin: null }; }
    mandarColor();
  });
  const pad = caja.querySelector(".prog-pad");
  if (pad) {
    const mover = (ev) => {
      const r = pad.getBoundingClientRect();
      const x = Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width));
      const y = Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height));
      const punto = pad.querySelector(".prog-pad-punto");
      punto.style.left = `${x * 100}%`; punto.style.top = `${y * 100}%`;
      // espejo: las elegidas «al revés» reciben el pan reflejado (mismo movimiento hacia el otro lado)
      const reves = new Set(espejadas(elegidas()));
      const derechas = numeros().filter((n) => !reves.has(n));
      if (derechas.length) enviarPronto("pan", { tipo: "prog_poner", numeros: derechas, atributo: "posicion.pan", valor: x * 255 });
      if (reves.size) enviarPronto("pan-espejo", { tipo: "prog_poner", numeros: [...reves], atributo: "posicion.pan", valor: (1 - x) * 255 });
      enviarPronto("tilt", { tipo: "prog_poner", numeros: numeros(), atributo: "posicion.tilt", valor: (1 - y) * 255 });
    };
    pad.addEventListener("pointerdown", (ev) => { pad.setPointerCapture(ev.pointerId); mover(ev); });
    pad.addEventListener("pointermove", (ev) => { if (pad.hasPointerCapture(ev.pointerId)) mover(ev); });
    caja.querySelector("[data-centrar]").onclick = () => {
      C.enviar({ tipo: "prog_poner", numeros: numeros(), atributo: "posicion.pan", valor: 128 });
      C.enviar({ tipo: "prog_poner", numeros: numeros(), atributo: "posicion.tilt", valor: 128 });
    };
  }
  caja.querySelectorAll(".prog-otra").forEach((fila) => {
    const atributo = fila.dataset.atr, celda = fila.dataset.celda || "*";
    const barra = fila.querySelector("input[type=range]"), numero = fila.querySelector("input[type=number]");
    const tramo = fila.querySelector("select");
    const poner = (v) => {
      v = Math.max(0, Math.min(255, Math.round(Number(v) || 0)));
      barra.value = v;
      if (document.activeElement !== numero) numero.value = v;
      if (tramo) {                                    // el tramo elegido sigue al valor
        const op = [...tramo.options].find((o, i) => {
          const r = (fila._rangos || [])[i];
          return r && v >= r.desde && v <= r.hasta;
        });
        if (op) tramo.value = op.value;
      }
      enviarPronto(`o-${atributo}-${celda}`, { tipo: "prog_poner", numeros: numeros(), atributo, celda, valor: v });
    };
    fila._rangos = [...(otrasRangos.get(`${atributo}|${fila.dataset.celda || ""}`) || [])];
    barra.addEventListener("input", () => poner(barra.value));
    numero.addEventListener("change", () => poner(numero.value));
    numero.addEventListener("keydown", (ev) => { if (ev.key === "Enter") poner(numero.value); });
    fila.querySelectorAll("[data-paso]").forEach((b) => b.onclick = () => poner(Number(barra.value) + Number(b.dataset.paso)));
    // ruedita del mouse sobre la barra o el número: de a 1 (pedido del usuario 2026-12-18)
    const rueda = (ev) => {
      ev.preventDefault();                              // que no se mueva la página
      poner(Number(barra.value) + (ev.deltaY < 0 ? 1 : -1));
    };
    barra.addEventListener("wheel", rueda, { passive: false });
    numero.addEventListener("wheel", rueda, { passive: false });
    if (tramo) tramo.addEventListener("change", () => poner(tramo.value));
  });
  caja.querySelectorAll("[data-paleta]").forEach((b) => b.onclick = () =>
    C.enviar({ tipo: "paleta_aplicar", nombre: b.dataset.paleta, numeros: numeros() }));
  caja.querySelectorAll("[data-borrar-paleta]").forEach((b) => b.onclick = () =>
    C.enviar({ tipo: "paleta_borrar", nombre: b.dataset.borrarPaleta }));
  caja.querySelectorAll("[data-guardar-paleta]").forEach((b) => b.onclick = () =>
    C.enviar({ tipo: "paleta_guardar", tipo_paleta: b.dataset.guardarPaleta, numeros: numeros(),
               nombre: caja.querySelector(".paleta-nombre").value }));
  caja.querySelectorAll("[data-limpiar]").forEach((b) => b.onclick = () =>
    C.enviar(b.dataset.limpiar === "todo" ? { tipo: "prog_limpiar" } : { tipo: "prog_limpiar", numeros: numeros() }));
}

window.ControlDMX.programador = {
  montar(caja) { montajes.push(caja); caja.innerHTML = plantilla(); conectar(caja); },
  seleccionar(numero, agregar) {
    if (!agregar) seleccion.clear();
    seleccion.has(numero) && agregar ? seleccion.delete(numero) : seleccion.add(numero);
    pintar();
    window.dispatchEvent(new CustomEvent("dmx-seleccion", { detail: [...seleccion] }));
  },
  seleccion: () => [...seleccion],
};

let firma = "";
window.addEventListener("dmx-estado", (ev) => {
  const f = JSON.stringify([ev.detail.patch.map((e) => [e.numero, e.nombre, e.perfil, e.modo, (e.fisico || {}).curva_dimmer]),
                            ev.detail.grupos, ev.detail.orden_escenario]);
  if (f !== firma) { firma = f; pintar(); }
});
window.addEventListener("dmx-paletas", (ev) => { C.estado.paletas = ev.detail.paletas; pintar(); });
window.addEventListener("dmx-programador", () => {
  // valores nuevos: sólo refrescar si no se está arrastrando algo
  if (!montajes.some((c) => c.contains(document.activeElement))) pintar();
});

window.ControlDMX.programador.montar($("prog-principal"));
window.ControlDMX.programador.montar($("prog-3d"));
}
