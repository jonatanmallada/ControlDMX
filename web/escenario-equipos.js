// Escenario 3D de ControlDMX: modelos de los equipos que no son PAR, barra ni láser
// (pedido 2026-12-18: «que todos los equipos tengan un modelo 3D propio y que se comporte
// según sus canales»). Va aparte de escenario.js para chocar poco con él: escenario.js
// llama a armarModelo() desde armarEquipo() y le pasa sus ayudas (lectura DMX, estrobo
// medido, mezcla de color, motores de pan/tilt) en «h».
//
// Formas (fisico.forma o deducida, controldmx/formas.py y deducirForma() acá abajo):
//   cabeza clásica spot · wash · beam · seguidor (base + yugo + cabeza), escáner (espejo),
//   derby · moonflower · efecto (muchos haces), bola espejada, estrobo, blinder, uv,
//   lámpara, humo · hazer · burbujas · chispas (partículas).
// Mismas coordenadas: metros, x a la derecha (vista desde el público), y arriba, z al público.
// Cada constructor arma el cuerpo en «g» (el cuerpo de la luz, ya inclinado según el
// montaje) y devuelve actualizar(t), que se llama en cada cuadro.

import * as THREE from "three";
import * as Obj from "/web/escenario-objetos.js";

const rad = THREE.MathUtils.degToRad;
const LARGO = 11;                       // largo de los haces (como LARGO_HAZ de escenario.js)
// eje del tilt de la cabeza clásica sobre la base: el mismo de la Double-Face y de
// controldmx/apuntar.py (ALTURA_EJE); «Un solo punto» cuenta con esta medida
export const ALTURA_EJE = 0.32;
// recorridos por defecto (los mismos de controldmx/apuntar.py)
const RECORRIDO_CLASICA = [540, 270];
const RECORRIDO_ESCANER = [170, 90];

const sinTildes = (t) => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const recorte = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const azar = (n) => { const x = Math.sin(n * 12.9898 + 78.233) * 43758.5453; return x - Math.floor(x); };

// ------------------------------------------------------------- forma del equipo

// Copia de controldmx/formas.py (respaldo: el servidor ya manda «forma» en el patch).
const PALABRAS = [
  [["doble-cabeza-laser", "doble cabeza", "double head", "dual head"], "doble_cabeza"],
  [["double face", "double-face", "doble cara", "double side", "dual face"], "doble_cara"],
  [["mirror ball", "mirrorball", "bola espej", "bola de espejo", "disco ball", "espejada"], "bola_espejada"],
  [["moonflower", "moon flower", "flower", "flor ", "hexaflower"], "moonflower"],
  [["derby", "mushroom", "hongo", " gem", "swarm", "kinta", "centrelight", "centerpiece", "ball"], "derby"],
  [["gobo"], "efecto"],
  [["scanner", "escaner", " scan", "robozap"], "escaner"],
  [["hazer", "haze", "neblin"], "hazer"],
  [["fog", "smoke", "humo", "niebla", "geyser", "humareda"], "humo"],
  [["bubble", "burbuj"], "burbujas"],
  [["spark", "chisp", "chispero"], "chispas"],
  [["blinder", "molefay", "audience"], "blinder"],
  [["follow", "seguidor"], "seguidor"],
  [["strobe", "estrob", "strobo", "atomic", "flash"], "estrobo"],
  [["blacklight", "black light", "luz negra", "ultraviol", " uv"], "uv"],
  [["dimmer", "pinspot", "pin spot", "switch", "relay", "rele", "par64", "par 64", "lamp", "fresnel"], "lampara"],
];
const CABEZA = ["doble_cabeza", "doble_cara", "escaner", "seguidor"];
const POR_TIPO = {
  cabeza_movil: CABEZA, estrobo: ["estrobo", "blinder", "uv"], humo: ["humo", "hazer", "burbujas", "chispas"],
};
const SOLO_CABEZA = ["spot", "wash", "beam", "doble_cara", "doble_cabeza", "par", "barra", "matrix", "laser"];
export const FORMAS = ["spot", "wash", "beam", "doble_cara", "doble_cabeza", "escaner", "seguidor", "derby",
  "moonflower", "bola_espejada", "efecto", "uv", "estrobo", "blinder", "humo", "hazer", "burbujas", "chispas",
  "lampara", "par", "barra", "matrix", "laser"];

/** Forma del 3D de una fila del patch: la del servidor (e.forma), la del perfil o deducida. */
export function formaDe(e) {
  if (e.forma) return e.forma;
  const f = e.fisico || {};
  if (FORMAS.includes(f.forma)) return f.forma;
  const tipo = e.tipo || "otro";
  if (["par", "barra", "laser", "reservado"].includes(tipo)) return "";
  const texto = ` ${sinTildes(`${e.perfil || ""} ${e.modelo || ""}`).replace(/_/g, " ")} `;
  const permitidas = POR_TIPO[tipo] || FORMAS.filter((x) => !SOLO_CABEZA.includes(x));
  for (const [palabras, forma] of PALABRAS) {
    if (permitidas.includes(forma) && palabras.some((p) => texto.includes(p))) return forma;
  }
  const atr = new Set(e.canales.map((c) => c.atributo));
  const celdas = new Set(e.canales.map((c) => c.celda || ""));
  if (tipo === "cabeza_movil") {
    if (celdas.has("Cabeza 1") && celdas.has("Cabeza 2")) return "doble_cabeza";
    if (celdas.has("Cara 1") && celdas.has("Cara 2")) return "doble_cara";
    for (const [p, forma] of [[" beam", "beam"], [" wash", "wash"], [" spot", "spot"], ["profile", "spot"]]) if (texto.includes(p)) return forma;
    if (atr.has("haz.gobo")) return "spot";
    if (atr.has("haz.zoom")) return "wash";
    const ap = f.apertura_grados;
    if (atr.has("haz.prisma") || (ap && ap <= 6)) return "beam";
    if (ap && ap >= 20) return "wash";
    return "spot";
  }
  if (tipo === "estrobo") return "estrobo";
  if (tipo === "humo") return "humo";
  if (atr.has("humo.salida")) return "humo";
  if (atr.has("posicion.pan") || atr.has("posicion.tilt")) return "escaner";
  const utiles = [...atr].filter((a) => !["otro", "control", ""].includes(a));
  if (utiles.length && utiles.every((a) => a === "intensidad")) return "lampara";
  if (utiles.length && utiles.every((a) => a === "intensidad" || a === "obturador")) return "estrobo";
  if (utiles.length && utiles.every((a) => a === "color.uv" || a === "intensidad")) return "uv";
  return "efecto";
}

// ---------------------------------------------------------------- materiales

const M = {
  cuerpo: new THREE.MeshStandardMaterial({ color: 0x1d1f24, metalness: 0.35, roughness: 0.5 }),
  cuerpoClaro: new THREE.MeshStandardMaterial({ color: 0x2c2f36, metalness: 0.4, roughness: 0.45 }),
  rejilla: new THREE.MeshStandardMaterial({ color: 0x0d0e11, metalness: 0.2, roughness: 0.8 }),
  metal: new THREE.MeshStandardMaterial({ color: 0x8d939e, metalness: 0.85, roughness: 0.25 }),
  vidrio: new THREE.MeshStandardMaterial({ color: 0x07080b, metalness: 0.6, roughness: 0.08 }),
  reflector: new THREE.MeshStandardMaterial({ color: 0xc9ccd2, metalness: 1, roughness: 0.22, side: THREE.DoubleSide }),
  pantalla: new THREE.MeshBasicMaterial({ color: 0x1b6cff }),
};
export const MATERIALES_COMPARTIDOS = new Set(Object.values(M));

const caja = (a, b, c, mat = M.cuerpo) => new THREE.Mesh(new THREE.BoxGeometry(a, b, c), mat);
const cilindro = (r1, r2, h, mat = M.cuerpo, seg = 28) => new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h, seg), mat);
/** Cilindro acostado a lo largo de z (de z0 a z1). */
function tubo(r0, r1, z0, z1, mat = M.cuerpo, seg = 28) {
  const m = cilindro(r1, r0, Math.abs(z1 - z0), mat, seg);
  m.rotation.x = Math.PI / 2; m.position.z = (z0 + z1) / 2;
  return m;
}
const disco = (r, mat, seg = 32) => new THREE.Mesh(new THREE.CircleGeometry(r, seg), mat);
const basico = (c = 0x000000) => new THREE.MeshBasicMaterial({ color: c });

// ------------------------------------------------------------------------ haz

/**
 * Haz de luz con su foco (pedido 2026-12-18, ideas de otras consolas): la clase del haz dice
 * cómo nace y cómo se abre —«spot» sale casi de un punto y se abre con la distancia, con borde
 * nítido; «beam» sale con el ancho de su lente y casi no se abre (a 20 m sigue siendo un
 * círculo chico), núcleo intenso; «wash» sale ancho y suave—. Los grados salen de la clase,
 * pero si el perfil trae su ángulo, manda el perfil. Color «partido» (rueda entre dos
 * colores): medio haz de cada uno. El haz va de z = 0 a z = largo, hacia +z del padre.
 */
const CLASES_HAZ = {
  spot: { apertura: 16, boca: 0.012, nitido: 0.85, exp: 1.2, penumbra: 0.12, brillo: 1 },
  beam: { apertura: 3, boca: 0.035, nitido: 0.3, exp: 0.6, penumbra: 0.04, brillo: 1.6 },
  wash: { apertura: 30, boca: 0.07, nitido: 0, exp: 2.2, penumbra: 0.7, brillo: 0.8 },
  suave: { apertura: 40, boca: 0.05, nitido: 0, exp: 2.6, penumbra: 0.9, brillo: 0.6 },
};

function materialHaz(clase) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color() }, uColor2: { value: new THREE.Color() }, uPartido: { value: 0 },
      uFuerza: { value: 0 }, uLargo: { value: LARGO }, uNitido: { value: clase.nitido }, uExp: { value: clase.exp },
    },
    vertexShader: `
      varying float vZ; varying float vX; varying vec3 vNormal; varying vec3 vVista;
      void main() {
        vZ = position.z; vX = position.x;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vVista = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      uniform vec3 uColor; uniform vec3 uColor2; uniform float uPartido; uniform float uFuerza;
      uniform float uLargo; uniform float uNitido; uniform float uExp;
      varying float vZ; varying float vX; varying vec3 vNormal; varying vec3 vVista;
      void main() {
        float caida = pow(1.0 - clamp(vZ / uLargo, 0.0, 1.0), 1.7);
        float c = abs(dot(normalize(vNormal), normalize(vVista)));
        float perfil = mix(pow(c, uExp), smoothstep(0.02, 0.28, c), uNitido);
        vec3 col = (uPartido > 0.5 && vX < 0.0) ? uColor2 : uColor;
        gl_FragColor = vec4(col * uFuerza * caida * (0.12 + 0.88 * perfil), 1.0);
      }`,
    transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
  });
}

class HazPro {
  /** padre: grupo que mira a +z; opciones: clase (spot/beam/wash/suave), apertura (°), boca (m), foco, largo */
  constructor(padre, h, { clase = "spot", apertura, boca, foco = true, largo = LARGO } = {}) {
    this.h = h;
    this.clase = CLASES_HAZ[clase] || CLASES_HAZ.spot;
    this.boca = boca ?? this.clase.boca;
    this.largo = largo;
    this.grados = apertura || this.clase.apertura;
    const seg = Obj.calidad().segmentos;
    const geo = new THREE.CylinderGeometry(this.boca, this.boca + Math.tan(rad(this.grados / 2)) * largo, largo, seg, 1, true);
    geo.translate(0, -largo / 2, 0);
    geo.rotateX(-Math.PI / 2);
    this.cono = new THREE.Mesh(geo, materialHaz(this.clase));
    this.cono.renderOrder = 2;
    this.cono.userData.sinSombra = true;
    this.cono.material.uniforms.uLargo.value = largo;
    padre.add(this.cono);
    if (foco) {
      this.foco = new THREE.SpotLight(0xffffff, 0, 0, this.anguloFoco(), this.clase.penumbra, 0);
      this.foco.position.set(0, 0, 0);
      this.foco.target.position.set(0, 0, 1);
      padre.add(this.foco, this.foco.target);
    }
  }
  anguloFoco() { return Math.min(1.25, rad(this.grados / 2) * 1.05 + Math.atan(this.boca / 4)); }
  /** Cambia la apertura (zoom) moviendo los vértices del cono; sólo si cambia de verdad. */
  apertura(grados) {
    if (Math.abs(grados - this.grados) < 0.3) return;
    this.grados = grados;
    const p = this.cono.geometry.attributes.position, tan = Math.tan(rad(grados / 2));
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i), r = Math.hypot(x, y) || 1;
      const nuevo = this.boca + tan * z;
      p.setXY(i, x / r * nuevo, y / r * nuevo);
    }
    p.needsUpdate = true;
    this.cono.geometry.computeBoundingSphere();
    if (this.foco) this.foco.angle = this.anguloFoco();
  }
  /** color (THREE.Color, tono con el pico en 1), nivel 0..1, color2 = la otra mitad (color partido) */
  poner(color, nivel, color2 = null, conCono = true) {
    const u = this.cono.material.uniforms;
    this.cono.visible = conCono && nivel > 0.004;
    u.uColor.value.copy(color);
    u.uPartido.value = color2 ? 1 : 0;
    if (color2) u.uColor2.value.copy(color2);
    u.uFuerza.value = nivel * this.clase.brillo * this.h.fuerzaHumo();
    if (this.foco) {
      this.foco.color.copy(color);
      if (color2) this.foco.color.lerp(color2, 0.5);
      this.foco.intensity = nivel > 0.004 ? nivel * 30 * Math.min(1.4, this.clase.brillo) : 0;
    }
  }
}

// --------------------------------------------------------- color de la luz

// nombres de colores en los tramos de las ruedas (minúsculas, sin tildes)
const NOMBRES_COLOR = [
  [["light blue", "celeste", "cyan", "cian", "turquesa"], "#22d8ff"], [["congo"], "#3a10c0"],
  [["dark blue", "azul oscuro"], "#1020c0"], [["blue", "azul"], "#2a48ff"],
  [["light green", "verde claro"], "#7aff6a"], [["green", "verde"], "#1cff3a"],
  [["amber", "ambar"], "#ffaa1c"], [["orange", "naranja"], "#ff7a10"], [["yellow", "amarillo"], "#ffe41a"],
  [["magenta", "fucsia", "pink", "rosa"], "#ff2ad4"], [["purple", "violet", "violeta", "morado", "lavanda", "lavender"], "#9a3aff"],
  [["uv", "ultravio"], "#6a20ff"], [["cto", "warm", "calido"], "#ffcf8f"], [["ctb", "cold", "frio"], "#cfe0ff"],
  [["red", "rojo"], "#ff1e1e"], [["lime", "lima"], "#b0ff1a"], [["white", "blanco", "open", "abierto"], "#ffffff"],
];
// rueda sin tramos: un color cada 16 valores
const RUEDA_TIPICA = ["#ffffff", "#ff1e1e", "#ff7a10", "#ffe41a", "#1cff3a", "#22d8ff", "#2a48ff", "#ff2ad4",
  "#9a3aff", "#ffcf8f", "#7aff6a", "#cfe0ff", "#ffaa1c", "#3a10c0", "#ff1e1e", "#ffffff"].map((c) => new THREE.Color(c));

/** Colores que aparecen en un texto, en el orden en que aparecen. */
function coloresEn(nombre) {
  const n = ` ${sinTildes(nombre)} `;
  const hallados = [];
  for (const [palabras, hex] of NOMBRES_COLOR) {
    for (const p of palabras) {
      const re = new RegExp(`(^|[^a-z])${p.replace(/ /g, "\\s*")}([^a-z]|$)`);
      const m = re.exec(n);
      if (m && !hallados.some((x) => x.i <= m.index && m.index < x.fin)) { hallados.push({ i: m.index, fin: m.index + m[0].length, hex }); break; }
    }
  }
  return hallados.sort((a, b) => a.i - b.i).map((x) => new THREE.Color(x.hex));
}

/**
 * Color de la rueda de color: el del tramo (color anotado o el nombre), con «partido» si el
 * tramo nombra dos colores o el valor cae entre dos casilleros; «rainbow/giro» = va pasando.
 * Devuelve { c1, c2 } o null si no hay rueda.
 */
function colorRueda(h, e, t) {
  const r = h.leer(e, "color.rueda");
  if (!r) return null;
  const i = e.canales.findIndex((c) => c.atributo === "color.rueda");
  const tramos = e.rangos[i] || [];
  const nombre = sinTildes(r.nombre);
  if (tramos.length) {
    if (r.color) return { c1: new THREE.Color(r.color), c2: null };
    if (r.tipo === "programa" || /rainbow|arco|scroll|rotat|giro|rot\.|cw|ccw|auto/.test(nombre)) {
      const k = Math.floor(t * (0.5 + (r.v - r.desde) / Math.max(1, r.hasta - r.desde) * 3));
      return { c1: RUEDA_TIPICA[1 + (k % 12)].clone(), c2: null };
    }
    const cs = coloresEn(r.nombre);
    if (cs.length >= 2) return { c1: cs[0], c2: cs[1] };
    if (cs.length === 1) return { c1: cs[0], c2: null };
    const k = tramos.findIndex((x) => x.desde === r.desde);
    return { c1: RUEDA_TIPICA[Math.max(0, k) % RUEDA_TIPICA.length].clone(), c2: null };
  }
  if (r.v >= 224) return { c1: RUEDA_TIPICA[1 + (Math.floor(t * (1 + (r.v - 224) / 10)) % 12)].clone(), c2: null };
  const k = Math.floor(r.v / 16), resto = r.v % 16;
  return { c1: RUEDA_TIPICA[k].clone(), c2: resto >= 11 ? RUEDA_TIPICA[(k + 1) % 14].clone() : null };
}

/** Color de la luz con lo que tenga: LED (mezcla de luz.js), rueda, macro o blanco. */
function colorDe(h, e, t, celda = "", blanco = new THREE.Color(1, 1, 1)) {
  const led = h.colorLuz(e, celda);
  const macro = h.leer(e, "color.macro", celda);
  if (macro && macro.tipo === "color" && macro.color) return { c1: new THREE.Color(macro.color), c2: null };
  if (macro && macro.tipo === "programa") return { c1: h.programaInterno(macro.nombre, t, 0.4).color, c2: null };
  const rueda = colorRueda(h, e, t);
  if (led) {
    // con rueda además de LED (raro): el LED tiñe y la rueda filtra
    if (rueda) { led.multiply(rueda.c1); return { c1: led, c2: rueda.c2 ? rueda.c2.multiply(led) : null }; }
    return { c1: led, c2: null };
  }
  return rueda || { c1: blanco.clone(), c2: null };
}

/** Tono con el pico en 1 y el brillo aparte (blanco + RGB puede pasar de 1). */
function normalizar(c) {
  const m = Math.max(c.r, c.g, c.b);
  if (m > 0) c.multiplyScalar(1 / m);
  return Math.min(1, m);
}

/**
 * Nivel de salida con dimmer y obturador: «cerrado» apaga; «estrobo» corta al ritmo medido
 * (hzEstrobo) o estimado; sin tipo, > 10 = estrobo (perfiles importados sin tramos).
 */
function nivelDe(h, e, t, celda = "", sinDimmer = 1) {
  const dim = h.leer(e, "intensidad", celda);
  let nivel = dim ? h.curva(e, dim.n) : sinDimmer;
  const o = h.leer(e, "obturador", celda);
  if (o) {
    const tipo = o.tipo || (o.v > 10 ? "estrobo" : "abierto");
    if (tipo === "cerrado") nivel = 0;
    if (tipo === "estrobo" && !h.parpadeo(t, h.hzEstrobo(o, h.hzEstimado(o)), 0.35)) nivel = 0;
  }
  return nivel;
}

/** Valor más alto de los canales que no son de color/posición (equipos de un canal). */
function algunCanal(h, e) {
  let max = 0;
  for (const c of e.canales) {
    if (/^(posicion|color)\./.test(c.atributo)) continue;
    const r = h.leer(e, c.atributo, c.celda || "");
    if (r) max = Math.max(max, r.n);
  }
  return max;
}

// ----------------------------------------------------------- cabeza clásica

/**
 * Cabeza móvil clásica (spot, wash, beam o seguidor): base con display, plato del pan, yugo
 * en U y la cabeza en el eje del tilt (ALTURA_EJE sobre la base). Tilt 128 = haz al techo,
 * positivo = hacia el público; pan y tilt con los recorridos del perfil e invertir_* del
 * montaje (como la Double-Face y controldmx/apuntar.py).
 *   spot: cuerpo largo, lente chica, haz de borde nítido (los gobos los proyecta el foco,
 *         escenario-objetos.js), rueda de color, prisma;
 *   wash: cabeza ancha con lente de LED, haz suave y ancho, zoom;
 *   beam: cabeza compacta, lente chica muy brillante, haz finísimo, prisma;
 *   seguidor: cañón largo; sin canales de posición mira al frente (según su inclinación).
 */
function armarCabeza(g, e, m, h, variante) {
  const f = e.fisico || {};
  const dim = { spot: [0.085, 0.32, 0.06], wash: [0.105, 0.24, 0.095], beam: [0.08, 0.25, 0.04],
                seguidor: [0.085, 0.5, 0.07] }[variante];
  const [radio, largo, lente] = dim;
  // base
  const anchoBase = Math.max(0.3, radio * 2 + 0.12);
  const base = caja(anchoBase, 0.11, 0.26); base.position.y = 0.055; g.add(base);
  const frenteBase = caja(anchoBase - 0.04, 0.07, 0.004, M.rejilla); frenteBase.position.set(0, 0.055, 0.131); g.add(frenteBase);
  const display = new THREE.Mesh(new THREE.PlaneGeometry(0.05, 0.022), M.pantalla); display.position.set(0.06, 0.06, 0.134); g.add(display);
  for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const pata = cilindro(0.012, 0.014, 0.008, M.rejilla, 10); pata.position.set(x * (anchoBase / 2 - 0.03), 0.004, z * 0.1); g.add(pata);
  }
  const plato = cilindro(0.11, 0.11, 0.012, M.cuerpoClaro, 32); plato.position.y = 0.116; g.add(plato);
  // yugo (gira con el pan)
  const giro = new THREE.Group(); giro.position.y = 0.122; g.add(giro);
  const brazoX = radio + 0.032;
  const travesano = caja(brazoX * 2 + 0.035, 0.035, 0.12, M.cuerpo); travesano.position.y = 0.0175; giro.add(travesano);
  const altoEje = ALTURA_EJE - 0.122;
  for (const s of [-1, 1]) {
    const brazo = caja(0.035, altoEje, 0.11, M.cuerpo); brazo.position.set(s * brazoX, altoEje / 2 + 0.01, 0); giro.add(brazo);
    const tapa = cilindro(0.055, 0.055, 0.037, M.cuerpoClaro, 24); tapa.rotation.z = Math.PI / 2; tapa.position.set(s * brazoX, altoEje, 0); giro.add(tapa);
    const marca = cilindro(0.02, 0.02, 0.039, M.metal, 16); marca.rotation.z = Math.PI / 2; marca.position.set(s * brazoX, altoEje, 0); giro.add(marca);
  }
  // cabeza (gira con el tilt), el haz sale por +z
  const incl = new THREE.Group(); incl.position.y = altoEje; giro.add(incl);
  const atras = -largo * 0.42, adelante = largo * 0.58;
  if (variante === "wash") {
    incl.add(tubo(radio * 0.8, radio, atras, adelante - 0.03, M.cuerpo, 36));
    incl.add(tubo(radio, radio * 1.02, adelante - 0.03, adelante, M.cuerpoClaro, 36));
  } else if (variante === "beam") {
    incl.add(tubo(radio * 0.75, radio, atras, adelante * 0.55, M.cuerpo, 32));
    incl.add(tubo(radio, lente * 1.35, adelante * 0.55, adelante, M.cuerpoClaro, 32));
  } else {
    incl.add(tubo(radio * 0.82, radio, atras, adelante * 0.35, M.cuerpo, 32));
    incl.add(tubo(radio * 0.92, lente * 1.25, adelante * 0.35, adelante, M.cuerpoClaro, 32));
  }
  // aletas de ventilación atrás
  for (let i = 0; i < 4; i++) {
    const aleta = new THREE.Mesh(new THREE.TorusGeometry(radio * 0.8, 0.004, 6, 28), M.rejilla);
    aleta.position.z = atras + 0.012 + i * 0.012; incl.add(aleta);
  }
  const boca = new THREE.Group(); boca.position.z = adelante + 0.002; incl.add(boca);
  const aro = new THREE.Mesh(new THREE.TorusGeometry(variante === "wash" ? radio * 0.98 : lente * 1.15, 0.006, 8, 32), M.metal);
  boca.add(aro);
  const vidrio = disco(variante === "wash" ? radio * 0.95 : lente * 1.1, M.vidrio); vidrio.position.z = 0.001; boca.add(vidrio);
  // lo que brilla: en el wash, los LED del frente; en los demás, la lente
  const brillo = basico();
  if (variante === "wash") {
    const n = Math.max(7, Math.min(37, f.cantidad_leds || 19));
    const anillos = n <= 7 ? 1 : n <= 19 ? 2 : 3;
    const geo = new THREE.CircleGeometry(radio * 0.9 / (anillos + 0.5) * 0.42, 14);
    const pts = [[0, 0]];
    for (let k = 1; k <= anillos; k++) for (let j = 0; j < 6 * k && pts.length < n; j++) {
      const a = j / (6 * k) * Math.PI * 2; pts.push([Math.cos(a) * k / (anillos + 0.5), Math.sin(a) * k / (anillos + 0.5)]);
    }
    for (const [x, y] of pts) { const led = new THREE.Mesh(geo, brillo); led.position.set(x * radio * 0.9, y * radio * 0.9, 0.003); boca.add(led); }
  } else {
    const l = disco(lente, brillo); l.position.z = 0.002; boca.add(l);
  }
  // haces: el principal con foco (proyecta gobos) y las copias del prisma
  const clase = variante === "seguidor" ? "spot" : variante;
  const salida = new THREE.Group(); salida.position.z = 0.004; boca.add(salida);
  const aperturaPerfil = f.apertura_grados;
  const haz = new HazPro(salida, h, { clase, apertura: aperturaPerfil, boca: variante === "wash" ? radio * 0.85 : lente * 0.9 });
  const zoom = e.canales.some((c) => c.atributo === "haz.zoom");
  const zoomMin = f.zoom_min_grados || (variante === "wash" ? 8 : variante === "beam" ? 2 : 10);
  const zoomMax = f.zoom_max_grados || f.apertura_grados || (variante === "wash" ? 45 : variante === "beam" ? 8 : 30);
  let prisma = null;
  if (e.canales.some((c) => c.atributo === "haz.prisma")) {
    prisma = { grupo: new THREE.Group(), haces: [], angulo: 0 };
    salida.add(prisma.grupo);
    for (let k = 0; k < 8; k++) {
      const p = new THREE.Group(); prisma.grupo.add(p);
      prisma.haces.push({ grupo: p, haz: new HazPro(p, h, { clase, apertura: haz.grados, boca: haz.boca, foco: false }) });
    }
  }
  const [panDef, tiltDef] = RECORRIDO_CLASICA;
  const panR = f.pan_grados || panDef, tiltR = f.tilt_grados || tiltDef;
  const motores = h.motor(e);
  const sinPos = !e.canales.some((c) => c.atributo === "posicion.tilt");
  let ultimo = null;
  return (t) => {
    const dt = motores.paso(t);
    const dtReal = ultimo === null ? 0 : Math.min(0.1, Math.max(0, t - ultimo)); ultimo = t;
    const pan = h.leer(e, "posicion.pan"), tilt = h.leer(e, "posicion.tilt"), auto = h.leer(e, "efecto.programa");
    if (auto && auto.tipo === "programa" && !sinPos) {
      const mv = h.movimientoAutomatico(auto.nombre, t, 0);
      giro.rotation.y = rad(motores.seguir("pan", mv.pan, dt * 2));
      incl.rotation.x = -Math.PI / 2 + rad(motores.seguir("tilt", Math.sin(t * 0.7) * tiltR / 3, dt * 2));
    } else {
      giro.rotation.y = rad(motores.seguir("pan", ((pan ? pan.n : 0.5) - 0.5) * panR * h.signo(m, "pan"), dt));
      // seguidor sin canales de posición: mira al frente
      const tiltObj = sinPos && variante === "seguidor" ? 90 : ((tilt ? tilt.n : 0.5) - 0.5) * tiltR * h.signo(m, "tilt");
      incl.rotation.x = -Math.PI / 2 + rad(motores.seguir("tilt", tiltObj, dt));
    }
    const { c1, c2 } = colorDe(h, e, t);
    const pico = normalizar(c1);
    if (c2) normalizar(c2);
    let nivel = nivelDe(h, e, t) * pico;
    // gobo puesto: pasa menos luz
    const gobo = h.leer(e, "haz.gobo");
    if (gobo && gobo.v >= 8 && gobo.tipo !== "abierto" && !/abierto|open|sin gobo|blanco/i.test(gobo.nombre || "")) nivel *= 0.75;
    if (zoom) {
      const z = h.leer(e, "haz.zoom");
      const grados = zoomMin + (zoomMax - zoomMin) * (z ? z.n : 0.5);
      haz.apertura(grados);
      if (prisma) prisma.haces.forEach((p) => p.haz.apertura(grados));
    }
    // prisma: N caras según el tramo («Normal»/abierto = sin prisma), gira con su canal
    let caras = 0;
    if (prisma) {
      const pr = h.leer(e, "haz.prisma");
      const nombre = sinTildes(pr ? pr.nombre : "");
      const sinPrisma = !pr || pr.tipo === "abierto" || pr.tipo === "ninguno" || /normal|open|abierto|sin prisma|off|no function/.test(nombre)
        || (!pr.nombre && pr.v < 10);
      if (!sinPrisma) {
        const num = /(\d+)\s*(caras|facet|face|f\b|-?prism)/.exec(nombre) || /(\d+)/.exec(nombre);
        caras = Math.max(2, Math.min(8, num ? Number(num[1]) : 3));
        const giroP = h.leer(e, "haz.prisma_giro");
        let vel = 0;
        if (giroP && giroP.v >= 5) vel = giroP.v < 128 ? 0.05 + giroP.v / 127 * 0.8 : -(0.05 + (giroP.v - 128) / 127 * 0.8);
        else if (!giroP && /rot|gir|spin/.test(nombre)) vel = 0.3;
        prisma.angulo += vel * Math.PI * 2 * dtReal;
        prisma.grupo.rotation.z = prisma.angulo;
        const abre = rad(Math.max(6, haz.grados * 0.6 + 5));   // las caras del prisma abren el haz
        prisma.haces.forEach((p, k) => {
          const a = k / caras * Math.PI * 2;
          p.grupo.rotation.set(Math.sin(a) * abre, Math.cos(a) * abre, 0, "XYZ");
          p.haz.poner(c1, k < caras ? nivel / caras * 1.8 : 0, c2);
        });
      } else prisma.haces.forEach((p) => p.haz.poner(c1, 0));
    }
    haz.poner(c1, nivel, c2, caras === 0);
    brillo.color.copy(c1).multiplyScalar(Math.min(1, nivel * 1.7));
  };
}

// ------------------------------------------------------------------ escáner

/**
 * Escáner: caja de la lámpara a lo largo de z y un espejo al frente que se mueve (pan y
 * tilt chicos). El haz sale del espejo: en 128/128 va al frente y 30° hacia abajo; el pan lo
 * corre a los costados y el tilt arriba/abajo. El espejo queda a mitad de camino entre la
 * luz que le llega y la que sale (se ve moverse a la mitad del haz, como en los reales).
 */
function armarEscaner(g, e, m, h) {
  const f = e.fisico || {};
  g.position.y = 0.09;
  const cuerpo = caja(0.16, 0.15, 0.42); cuerpo.position.z = -0.05; g.add(cuerpo);
  const rejilla = caja(0.162, 0.06, 0.2, M.rejilla); rejilla.position.set(0, 0.03, -0.12); g.add(rejilla);
  const asa = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.008, 6, 20, Math.PI), M.metal); asa.position.set(0, 0.075, -0.05); asa.rotation.y = Math.PI / 2; g.add(asa);
  const boca = cilindro(0.045, 0.045, 0.05, M.cuerpoClaro, 24); boca.rotation.x = Math.PI / 2; boca.position.z = 0.185; g.add(boca);
  const lente = disco(0.035, basico()); lente.position.z = 0.211; g.add(lente);
  // soporte del espejo
  const horquilla = caja(0.13, 0.012, 0.09, M.cuerpo); horquilla.position.set(0, -0.07, 0.25); g.add(horquilla);
  const espejo = new THREE.Group(); espejo.position.set(0, 0, 0.27); g.add(espejo);
  const placa = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.12), M.reflector); espejo.add(placa);
  const dorso = caja(0.104, 0.124, 0.006, M.cuerpo); dorso.position.z = -0.004; espejo.add(dorso);
  const salida = new THREE.Group(); salida.position.set(0, 0, 0.27); g.add(salida);
  const haz = new HazPro(salida, h, { clase: f.apertura_grados && f.apertura_grados > 12 ? "wash" : "spot", apertura: f.apertura_grados || 12 });
  const [panDef, tiltDef] = RECORRIDO_ESCANER;
  const panR = f.pan_grados || panDef, tiltR = f.tilt_grados || tiltDef;
  const motores = h.motor(e);
  const entra = new THREE.Vector3(0, 0, 1), sale = new THREE.Vector3(), normal = new THREE.Vector3(), z = new THREE.Vector3(0, 0, 1);
  return (t) => {
    const dt = motores.paso(t);
    const pan = h.leer(e, "posicion.pan"), tilt = h.leer(e, "posicion.tilt"), auto = h.leer(e, "efecto.programa");
    let p, q;
    if (auto && auto.tipo === "programa") { p = Math.sin(t * 0.9) * panR / 2; q = Math.sin(t * 1.3) * tiltR / 2; }
    else {
      p = ((pan ? pan.n : 0.5) - 0.5) * panR * h.signo(m, "pan");
      q = ((tilt ? tilt.n : 0.5) - 0.5) * tiltR * h.signo(m, "tilt");
    }
    const ap = rad(motores.seguir("pan", p, dt)), aq = rad(30 + motores.seguir("tilt", q, dt));
    salida.rotation.set(aq, ap, 0, "YXZ");
    sale.set(0, 0, 1).applyEuler(salida.rotation);
    normal.subVectors(entra, sale).normalize();
    if (normal.lengthSq() < 1e-6) normal.set(0, 0, -1);
    espejo.quaternion.setFromUnitVectors(z, normal.negate());
    const { c1, c2 } = colorDe(h, e, t);
    const pico = normalizar(c1);
    if (c2) normalizar(c2);
    const nivel = nivelDe(h, e, t) * pico;
    haz.poner(c1, nivel, c2);
    lente.material.color.copy(c1).multiplyScalar(Math.min(1, nivel * 1.6));
  };
}

// ------------------------------------------------------- derby, flor, efecto

/**
 * Efectos de muchos haces: «derby» (caja con domo de lentes, haces en abanico que barren de
 * un lado al otro), «moonflower» (domo con un abanico ancho que gira siempre) y «efecto»
 * (caja con varias lentes, haces que se cruzan). Colores por haz: los de la luz (LED o
 * rueda) o, si no tiene canales de color, rojo/verde/azul/blanco/ámbar como los reales.
 * La velocidad de giro sale de «efecto.velocidad», del giro de gobo o del programa.
 * Un solo foco con el color promedio ilumina el piso (un foco por haz sería muy pesado).
 */
function armarMultihaz(g, e, m, h, forma) {
  const alta = Obj.nivelCalidad() !== "basica";
  const n = forma === "moonflower" ? (alta ? 18 : 12) : forma === "derby" ? (alta ? 12 : 8) : (alta ? 9 : 6);
  // cuerpo
  if (forma === "moonflower") {
    const base = cilindro(0.17, 0.19, 0.1); base.position.y = 0.05; g.add(base);
    const domo = new THREE.Mesh(new THREE.SphereGeometry(0.16, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), M.vidrio);
    domo.position.y = 0.1; g.add(domo);
  } else {
    const base = caja(0.3, 0.16, 0.22); base.position.y = 0.08; g.add(base);
    const frente = caja(0.26, 0.12, 0.004, M.rejilla); frente.position.set(0, 0.08, 0.111); g.add(frente);
  }
  const mats = [], lentes = [];
  const rotor = new THREE.Group(); g.add(rotor);
  if (forma === "moonflower") rotor.position.y = 0.1; else rotor.position.set(0, 0.08, 0.115);
  const geoLente = new THREE.CircleGeometry(forma === "moonflower" ? 0.018 : 0.022, 14);
  const haces = [];
  for (let i = 0; i < n; i++) {
    const p = new THREE.Group();
    if (forma === "moonflower") {
      // abanico en el domo: anillos de lentes mirando hacia afuera y arriba
      const anillo = i % 3, a = (i / n) * Math.PI * 2;
      p.rotation.set(-(Math.PI / 2 - (0.35 + anillo * 0.35)), a, 0, "YXZ");
      p.position.set(Math.sin(a) * 0.16 * Math.cos(0.35 + anillo * 0.35), 0.16 * Math.sin(0.35 + anillo * 0.35), Math.cos(a) * 0.16 * Math.cos(0.35 + anillo * 0.35));
      p.rotation.set(-(0.35 + anillo * 0.35), a, 0, "YXZ");
    } else {
      const col = i % (forma === "derby" ? 4 : 3), fila = Math.floor(i / (forma === "derby" ? 4 : 3));
      const filas = Math.ceil(n / (forma === "derby" ? 4 : 3));
      p.position.set((col - ((forma === "derby" ? 4 : 3) - 1) / 2) * 0.055, (fila - (filas - 1) / 2) * 0.04, 0);
      p.rotation.set((fila - (filas - 1) / 2) * 0.3 + 0.55, (col - ((forma === "derby" ? 4 : 3) - 1) / 2) * 0.45, 0, "YXZ");
    }
    rotor.add(p);
    const lente = new THREE.Mesh(geoLente, basico()); lente.position.z = 0.002; p.add(lente); lentes.push(lente);
    const haz = new HazPro(p, h, { clase: "beam", apertura: forma === "moonflower" ? 1.6 : 2.2, boca: 0.01, foco: false });
    haces.push(haz);
    mats.push(i);
  }
  const foco = new THREE.SpotLight(0xffffff, 0, 0, 1.1, 0.8, 0);
  foco.position.set(0, 0.1, 0.1); foco.target.position.set(0, -0.3, 1); g.add(foco, foco.target);
  const PROPIOS = ["#ff2020", "#20ff40", "#2050ff", "#ffffff", "#ffb020", "#ff30d0"].map((c) => new THREE.Color(c));
  const conColor = e.canales.some((c) => /^color\./.test(c.atributo));
  const conNivel = e.canales.some((c) => c.atributo === "intensidad" || c.atributo === "obturador");
  let angulo = 0, ultimo = null;
  const suma = new THREE.Color();
  return (t) => {
    const dt = ultimo === null ? 0 : Math.min(0.1, Math.max(0, t - ultimo)); ultimo = t;
    let nivel = conNivel ? nivelDe(h, e, t) : (algunCanal(h, e) > 0.02 ? 1 : 0);
    const prog = h.leer(e, "efecto.programa"), vel = h.leer(e, "efecto.velocidad") || h.leer(e, "haz.gobo_giro");
    let rps = vel ? (vel.v < 5 ? 0 : 0.05 + vel.n * 0.6) : 0.15;
    if (prog && prog.tipo === "programa") rps = Math.max(rps, 0.25);
    if (forma === "moonflower") { angulo += rps * Math.PI * 2 * dt; rotor.rotation.y = angulo; }
    else { angulo += rps * dt * 3; rotor.rotation.y = Math.sin(angulo) * 0.7; rotor.rotation.x = Math.sin(angulo * 0.63) * 0.25; }
    let base = null;
    if (conColor) { const c = colorDe(h, e, t); base = c.c1; nivel *= normalizar(base); }
    suma.setRGB(0, 0, 0);
    haces.forEach((hz, i) => {
      const c = base ? base : PROPIOS[(i + Math.floor(t * (prog && prog.tipo === "programa" ? 1.5 : 0))) % PROPIOS.length];
      hz.poner(c, nivel * 0.35);
      lentes[i].material.color.copy(c).multiplyScalar(Math.min(1, nivel * 1.5));
      suma.add(c);
    });
    normalizar(suma);
    foco.color.copy(suma);
    foco.intensity = nivel * 14;
  };
}

// ------------------------------------------------------------ bola espejada

let focosEscena = [], focosHasta = -1;
/**
 * Bola espejada: esfera de espejitos colgada de un motor. Gira con su canal (o lento si no
 * tiene); si otra luz le apunta, tira puntitos de luz que recorren paredes, piso y techo.
 */
function armarBola(g, e, m, h) {
  const alta = Obj.nivelCalidad() !== "basica";
  const r = Math.max(0.1, Math.min(0.5, (e.fisico?.diametro_m || 0.3) / 2));
  const motorCaja = cilindro(0.04, 0.04, 0.06, M.cuerpo, 16); motorCaja.position.y = 0.03; g.add(motorCaja);
  const vara = cilindro(0.004, 0.004, 0.12, M.metal, 6); vara.position.y = 0.12; g.add(vara);
  const bola = new THREE.Mesh(new THREE.IcosahedronGeometry(r, alta ? 4 : 3),
    new THREE.MeshPhongMaterial({ color: 0xb8bcc4, specular: 0xffffff, shininess: 120, flatShading: true, emissive: 0x15161a }));
  bola.position.y = 0.18 + r; g.add(bola);
  // puntitos: direcciones fijas en la bola, cada cuadro se busca dónde pegan en el salón
  const n = alta ? 220 : 90;
  const dirs = [];
  for (let i = 0; i < n; i++) {
    const y = 1 - 2 * (i + 0.5) / n, rr = Math.sqrt(1 - y * y), a = i * 2.399963;
    dirs.push(new THREE.Vector3(Math.cos(a) * rr, y, Math.sin(a) * rr));
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const puntos = new THREE.Points(geo, new THREE.PointsMaterial({ size: 0.09, color: 0xffffff, map: texturaPunto(),
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, sizeAttenuation: true }));
  puntos.frustumCulled = false;
  h.mundo().add(puntos);
  const centro = new THREE.Vector3(), q = new THREE.Quaternion(), d = new THREE.Vector3(), luz = new THREE.Color(),
    pf = new THREE.Vector3(), df = new THREE.Vector3(), hacia = new THREE.Vector3();
  let giro = 0, ultimo = null;
  const conCanal = e.canales.length > 0;
  return (t) => {
    const dt = ultimo === null ? 0 : Math.min(0.1, Math.max(0, t - ultimo)); ultimo = t;
    const rps = conCanal ? algunCanal(h, e) * 0.5 : 0.1;
    giro += rps * Math.PI * 2 * dt;
    bola.rotation.y = giro;
    bola.getWorldPosition(centro);
    // luz que le llega: focos de las otras luces que apuntan a la bola
    if (t > focosHasta) {
      focosEscena = [];
      h.mundo().traverse((o) => { if (o.isSpotLight) focosEscena.push(o); });
      focosHasta = t + 2;
    }
    luz.setRGB(0, 0, 0);
    for (const s of focosEscena) {
      if (!s.intensity || !s.parent) continue;
      s.getWorldPosition(pf); s.target.getWorldPosition(df);
      df.sub(pf).normalize();
      hacia.subVectors(centro, pf);
      const dist = hacia.length();
      if (dist < 0.3) continue;
      const cos = df.dot(hacia.normalize());
      if (cos > Math.cos(s.angle + Math.atan(r / dist))) luz.add(new THREE.Color().copy(s.color).multiplyScalar(s.intensity / 30));
    }
    const fuerza = Math.min(1.5, Math.max(luz.r, luz.g, luz.b));
    puntos.visible = fuerza > 0.02;
    if (!puntos.visible) return;
    puntos.material.color.copy(luz).multiplyScalar(1 / Math.max(0.001, fuerza)).multiplyScalar(Math.min(1, fuerza) * h.fuerzaHumo() * 1.6 + 0.3);
    bola.getWorldQuaternion(q);
    const { ancho, fondo, alto } = h.lugar();
    const pos = geo.attributes.position.array;
    for (let i = 0; i < n; i++) {
      d.copy(dirs[i]).applyQuaternion(q);
      let k = 1e9;
      const plano = (p, v, lim) => { if (Math.abs(v) > 1e-4) { const s = (lim - p) / v; if (s > 0.05 && s < k) k = s; } };
      plano(centro.y, d.y, 0); plano(centro.y, d.y, alto);
      plano(centro.x, d.x, -ancho / 2); plano(centro.x, d.x, ancho / 2);
      plano(centro.z, d.z, -fondo / 2); plano(centro.z, d.z, fondo / 2);
      if (k > 1e8) k = 0;
      pos[i * 3] = centro.x + d.x * k * 0.995; pos[i * 3 + 1] = centro.y + d.y * k * 0.995; pos[i * 3 + 2] = centro.z + d.z * k * 0.995;
    }
    geo.attributes.position.needsUpdate = true;
  };
}

let _texPunto = null, _texHumo = null, _texBurbuja = null;
function texturaRedonda(dibujar) {
  const c = document.createElement("canvas"); c.width = c.height = 64;
  dibujar(c.getContext("2d"));
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
function texturaPunto() {
  return _texPunto || (_texPunto = texturaRedonda((x) => {
    const gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.35, "rgba(255,255,255,0.8)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
  }));
}
function texturaHumo() {
  return _texHumo || (_texHumo = texturaRedonda((x) => {
    const gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, "rgba(255,255,255,0.8)"); gr.addColorStop(0.45, "rgba(255,255,255,0.4)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
  }));
}
function texturaBurbuja() {
  return _texBurbuja || (_texBurbuja = texturaRedonda((x) => {
    const gr = x.createRadialGradient(32, 32, 18, 32, 32, 31);
    gr.addColorStop(0, "rgba(255,255,255,0.03)"); gr.addColorStop(0.75, "rgba(200,230,255,0.35)"); gr.addColorStop(0.92, "rgba(255,210,255,0.8)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
    x.fillStyle = "rgba(255,255,255,0.9)"; x.beginPath(); x.arc(24, 22, 4, 0, Math.PI * 2); x.fill();
  }));
}

// ------------------------------------------------------------- partículas

/**
 * Partículas livianas en el mundo (humo, niebla, burbujas, chispas): un solo THREE.Points con
 * tamaño y transparencia por partícula. Las partículas viven en coordenadas del salón: el
 * equipo las larga desde su boquilla y siguen solas aunque la luz se mueva.
 */
class Particulas {
  constructor(h, { max, textura, aditivo = false, color = 0xffffff }) {
    this.max = max;
    this.vivas = [];
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(max * 3), 3));
    geo.setAttribute("tam", new THREE.BufferAttribute(new Float32Array(max), 1));
    geo.setAttribute("alfa", new THREE.BufferAttribute(new Float32Array(max), 1));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uMapa: { value: textura }, uColor: { value: new THREE.Color(color) }, uEscala: { value: 600 } },
      vertexShader: `
        attribute float tam; attribute float alfa; varying float vAlfa; uniform float uEscala;
        void main() {
          vAlfa = alfa;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          gl_PointSize = tam * uEscala / max(0.2, -mv.z);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform sampler2D uMapa; uniform vec3 uColor; varying float vAlfa;
        void main() {
          vec4 t = texture2D(uMapa, gl_PointCoord);
          gl_FragColor = vec4(uColor * t.rgb, t.a * vAlfa);
        }`,
      transparent: true, depthWrite: false, blending: aditivo ? THREE.AdditiveBlending : THREE.NormalBlending,
    });
    this.puntos = new THREE.Points(geo, this.mat);
    this.puntos.frustumCulled = false;
    this.puntos.renderOrder = 3;
    h.mundo().add(this.puntos);
  }
  /** Larga una partícula: posición, velocidad (m/s), vida (s), tamaño inicial y final (m). */
  soltar(p, v, vida, tam0, tam1, alfa = 1, extra = {}) {
    if (this.vivas.length >= this.max) this.vivas.shift();
    this.vivas.push({ p: p.clone(), v: v.clone(), edad: 0, vida, tam0, tam1, alfa, ...extra });
  }
  /** Mueve todo: «paso(part, dt)» ajusta la velocidad (gravedad, freno, viento). */
  mover(dt, paso, escala) {
    const pos = this.puntos.geometry.attributes.position.array, tam = this.puntos.geometry.attributes.tam.array,
      alfa = this.puntos.geometry.attributes.alfa.array;
    this.vivas = this.vivas.filter((x) => (x.edad += dt) < x.vida);
    this.vivas.forEach((x, i) => {
      paso(x, dt);
      x.p.addScaledVector(x.v, dt);
      if (x.p.y < 0.02) { x.p.y = 0.02; x.v.y = Math.abs(x.v.y) * 0.1; }
      const f = x.edad / x.vida;
      pos[i * 3] = x.p.x; pos[i * 3 + 1] = x.p.y; pos[i * 3 + 2] = x.p.z;
      tam[i] = x.tam0 + (x.tam1 - x.tam0) * f;
      alfa[i] = x.alfa * Math.min(1, x.edad * 4) * Math.min(1, (1 - f) / 0.45) * (x.titila ? 0.65 + 0.35 * Math.sin(x.edad * 40 + i) : 1);
    });
    for (let i = this.vivas.length; i < this.max; i++) alfa[i] = 0;
    this.mat.uniforms.uEscala.value = escala;
    this.puntos.geometry.setDrawRange(0, Math.max(1, this.vivas.length));
    for (const a of ["position", "tam", "alfa"]) this.puntos.geometry.attributes[a].needsUpdate = true;
  }
}

// Humo de las máquinas (pedido 2026-12-18): cuánto humo largaron entre todas; lo suma
// escenario.js a la niebla del ambiente (más humo = haces más visibles). Se va de a poco.
const densidades = new Map();
/** Puntos de humo (0..55) que suman las máquinas a la niebla del lugar. */
export const humoExtra = () => Math.min(55, [...densidades.values()].reduce((a, b) => a + b, 0));

/** Escala de tamaño en pantalla de las partículas (alto del dibujo). */
const escalaPantalla = (h) => (h.alturaPantalla ? h.alturaPantalla() : 700) * 0.9;

/**
 * Máquinas que largan algo: «humo» (nube que sale de la boquilla y se reparte), «hazer»
 * (niebla fina, casi no se ve la nube pero sube mucho la del salón), «burbujas» (caen
 * despacio y se mecen) y «chispas» (chispero frío: columna de chispas con su resplandor).
 * El canal: «humo.salida» (o intensidad / el canal que tenga); «humo.ventilador» empuja más.
 */
function armarMaquina(g, e, m, h, forma) {
  const alta = Obj.nivelCalidad() !== "basica";
  const boquilla = new THREE.Group();
  if (forma === "chispas") {
    const base = caja(0.3, 0.16, 0.3); base.position.y = 0.08; g.add(base);
    const tapa = caja(0.26, 0.012, 0.26, M.rejilla); tapa.position.y = 0.166; g.add(tapa);
    const pico = cilindro(0.03, 0.04, 0.05, M.metal, 16); pico.position.y = 0.19; g.add(pico);
    boquilla.position.set(0, 0.22, 0);
  } else if (forma === "burbujas") {
    const base = caja(0.32, 0.2, 0.24); base.position.y = 0.1; g.add(base);
    const rueda = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.012, 8, 24), M.metal);
    rueda.position.set(0, 0.17, 0.125); g.add(rueda);
    g.userData.rueda = rueda;
    boquilla.position.set(0, 0.17, 0.14);
  } else {
    const ancho = forma === "hazer" ? 0.36 : 0.3;
    const base = caja(ancho, 0.17, 0.42); base.position.y = 0.085; g.add(base);
    const rejilla = caja(ancho + 0.002, 0.08, 0.16, M.rejilla); rejilla.position.set(0, 0.09, -0.1); g.add(rejilla);
    const asa = new THREE.Mesh(new THREE.TorusGeometry(0.08, 0.008, 6, 20, Math.PI), M.metal); asa.position.set(0, 0.17, 0); g.add(asa);
    const pico = cilindro(0.016, 0.022, 0.06, M.metal, 14); pico.rotation.x = Math.PI / 2; pico.position.set(0, 0.07, 0.24); g.add(pico);
    boquilla.position.set(0, 0.07, 0.28);
  }
  g.add(boquilla);
  const max = { humo: alta ? 170 : 55, hazer: alta ? 90 : 30, burbujas: alta ? 110 : 40, chispas: alta ? 260 : 90 }[forma];
  const sistema = new Particulas(h, {
    max, aditivo: forma === "chispas",
    textura: forma === "burbujas" ? texturaBurbuja() : forma === "chispas" ? texturaPunto() : texturaHumo(),
    color: forma === "chispas" ? 0xffc070 : forma === "burbujas" ? 0xffffff : 0xd8dbe0,
  });
  let resplandor = null;
  if (forma === "chispas") {
    resplandor = new THREE.PointLight(0xffa040, 0, 6, 1.5); resplandor.position.set(0, 0.8, 0); g.add(resplandor);
  }
  const salidaCanal = e.canales.find((c) => c.atributo === "humo.salida") ? "humo.salida"
    : e.canales.find((c) => c.atributo === "intensidad") ? "intensidad" : null;
  const pw = new THREE.Vector3(), dir = new THREE.Vector3(), vel = new THREE.Vector3(), q = new THREE.Quaternion();
  let ultimo = null, acumulado = 0, densidad = densidades.get(e.numero) || 0;
  const tasa = { humo: 55, hazer: 22, burbujas: 26, chispas: 240 }[forma] * (alta ? 1 : 0.4);
  return (t) => {
    const dt = ultimo === null ? 0 : Math.min(0.1, Math.max(0, t - ultimo)); ultimo = t;
    const r = salidaCanal ? h.leer(e, salidaCanal) : null;
    let sale = r ? (r.tipo === "apagado" ? 0 : r.n) : algunCanal(h, e);
    if (sale < 0.04) sale = 0;
    const vent = h.leer(e, "humo.ventilador");
    const empuje = vent && vent.n > 0.04 ? 1 + vent.n : 1;
    boquilla.getWorldPosition(pw);
    boquilla.getWorldQuaternion(q);
    dir.set(0, 0, 1).applyQuaternion(q);
    // niebla del salón: sube mientras sale humo y se va en ~40 s (el hazer, más y más lento)
    const aporte = forma === "hazer" ? 1.6 : forma === "humo" ? 1.2 : 0;
    densidad += (sale * aporte * 4 - densidad / (forma === "hazer" ? 70 : 40)) * dt;
    densidad = Math.max(0, densidad);
    densidades.set(e.numero, densidad);
    acumulado += sale * tasa * dt;
    while (acumulado >= 1) {
      acumulado -= 1;
      const j = () => (Math.random() - 0.5);
      if (forma === "chispas") {
        const altura = 1 + sale * 3.5;
        vel.set(j() * 0.6, Math.sqrt(2 * 9.8 * altura) * (0.75 + Math.random() * 0.3), j() * 0.6);
        sistema.soltar(pw, vel, 0.6 + Math.random() * 0.9, 0.15, 0.06, 1, { titila: true });
      } else if (forma === "burbujas") {
        vel.copy(dir).multiplyScalar(0.8 + Math.random() * 0.6).add(new THREE.Vector3(j() * 0.6, 0.3 + Math.random() * 0.3, j() * 0.6));
        const tam = 0.03 + Math.random() * 0.05;
        sistema.soltar(pw, vel, 5 + Math.random() * 5, tam, tam, 0.9, { fase: Math.random() * 6 });
      } else {
        const rapido = (forma === "hazer" ? 0.8 : 1.8) * empuje * (0.7 + Math.random() * 0.5);
        vel.copy(dir).multiplyScalar(rapido).add(new THREE.Vector3(j() * 0.35, j() * 0.2, j() * 0.35));
        sistema.soltar(pw, vel, forma === "hazer" ? 7 + Math.random() * 4 : 3.5 + Math.random() * 2.5,
          forma === "hazer" ? 0.5 : 0.25, forma === "hazer" ? 2.6 : 1.4 + Math.random() * 0.8, forma === "hazer" ? 0.22 : 0.6);
      }
    }
    sistema.mover(dt, (x, d) => {
      if (forma === "chispas") x.v.y -= 9.8 * d;
      else if (forma === "burbujas") { x.v.multiplyScalar(1 - 0.8 * d); x.v.y = Math.max(-0.25, x.v.y - 0.4 * d); x.v.x += Math.sin(x.edad * 2 + x.fase) * 0.05 * d * 10; }
      else { x.v.multiplyScalar(1 - 1.1 * d); x.v.y += 0.12 * d; }
    }, escalaPantalla(h));
    // el humo toma un poco el tono del salón (oscuro en modo show)
    if (forma === "humo" || forma === "hazer") sistema.mat.uniforms.uColor.value.setScalar(h.modoVista() === "show" ? 0.7 : 1);
    if (resplandor) resplandor.intensity = sale > 0 ? sale * (3 + Math.random() * 1.5) : 0;
    if (g.userData.rueda) g.userData.rueda.rotation.z += sale * dt * 6;
  };
}

// ------------------------------------------------------------- estrobo, blinder, uv, lámpara

/**
 * Estrobo: panel rectangular con reflector y tubo (o grilla de LED si tiene colores). El
 * destello es blanco (o el color de sus LED), corto, al ritmo del canal: obturador con su
 * tramo medido (hzEstrobo) o estimado, o «efecto.velocidad» (1 → 20 por segundo). Con cada
 * destello un foco ancho ilumina todo el salón.
 */
function armarEstrobo(g, e, m, h) {
  const conLeds = !!h.colorLuz(e);
  g.position.y = 0.12;
  const cuerpo = caja(0.46, 0.2, 0.12); g.add(cuerpo);
  const reflector = new THREE.Mesh(new THREE.PlaneGeometry(0.4, 0.15), M.reflector); reflector.position.z = 0.061; g.add(reflector);
  const brillo = basico();
  if (conLeds) {
    const geo = new THREE.PlaneGeometry(0.026, 0.026);
    for (let i = 0; i < 12; i++) for (let j = 0; j < 4; j++) {
      const led = new THREE.Mesh(geo, brillo); led.position.set(-0.17 + i * 0.031, -0.047 + j * 0.031, 0.063); g.add(led);
    }
  } else {
    const tubo = cilindro(0.012, 0.012, 0.36, brillo, 12); tubo.rotation.z = Math.PI / 2; tubo.position.z = 0.072; g.add(tubo);
    const soportes = [-0.17, 0.17].map((x) => { const s = caja(0.012, 0.03, 0.02, M.metal); s.position.set(x, 0, 0.066); return s; });
    soportes.forEach((s) => g.add(s));
  }
  const vidrio = new THREE.Mesh(new THREE.PlaneGeometry(0.42, 0.17), new THREE.MeshStandardMaterial({
    color: 0xffffff, transparent: true, opacity: 0.12, roughness: 0.1, metalness: 0 }));
  vidrio.position.z = 0.09; g.add(vidrio);
  const salida = new THREE.Group(); salida.position.z = 0.09; g.add(salida);
  const resplandor = new HazPro(salida, h, { clase: "suave", apertura: 80, boca: 0.2, largo: 4, foco: false });
  const foco = new THREE.SpotLight(0xffffff, 0, 0, 1.35, 0.9, 0); salida.add(foco, foco.target); foco.target.position.set(0, 0, 1);
  const blanco = new THREE.Color(1, 1, 1);
  return (t) => {
    const dim = h.leer(e, "intensidad"), o = h.leer(e, "obturador"), vel = h.leer(e, "efecto.velocidad");
    let nivel = dim ? h.curva(e, dim.n) : 1;
    let hz = 0;
    if (o) {
      const tipo = o.tipo || (o.v > 5 ? "estrobo" : "cerrado");
      if (tipo === "cerrado" || tipo === "apagado" || tipo === "ninguno") nivel = 0;
      else if (tipo === "estrobo") hz = h.hzEstrobo(o, h.hzEstimado(o));
    } else if (vel) {
      hz = vel.v > 5 ? h.hzEstrobo(vel, 1 + 19 * vel.n) : 0;
      if (!dim && !hz) nivel = 0;
    } else if (!dim) nivel = algunCanal(h, e) > 0.02 ? 1 : 0;
    if (hz > 0 && !h.parpadeo(t, hz, Math.min(0.5, 0.06 * Math.max(1, hz)))) nivel = 0;
    const c = (conLeds ? h.colorLuz(e) : null) || blanco.clone();
    nivel *= normalizar(c);
    brillo.color.copy(c).multiplyScalar(Math.min(1, 0.04 + nivel * 1.5));
    resplandor.poner(c, nivel * 0.6);
    foco.color.copy(c);
    foco.intensity = nivel * 45;
  };
}

/** Blinder: 2 o 4 lámparas COB cálidas (2700 K) que encandilan al público; al bajar el
 * dimmer se ponen más rojizas, como las halógenas. Celdas «Lámpara N» con su dimmer si las hay. */
function armarBlinder(g, e, m, h) {
  const celdas = [...new Set(e.canales.map((c) => c.celda).filter(Boolean))];
  const n = e.fisico?.lamparas || (celdas.length >= 2 ? Math.min(8, celdas.length) : /\b2\b|2 ?x|x ?2/.test(sinTildes(e.modelo)) ? 2 : 4);
  const cols = n <= 2 ? n : n <= 4 ? 2 : 4, filas = Math.ceil(n / cols);
  const paso = 0.17;
  g.position.y = filas * paso / 2 + 0.05;
  g.add(caja(cols * paso + 0.04, filas * paso + 0.04, 0.12));
  const lamparas = [];
  for (let i = 0; i < n; i++) {
    const x = (i % cols - (cols - 1) / 2) * paso, y = ((filas - 1) / 2 - Math.floor(i / cols)) * paso;
    const copa = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.05, 0.05, 24, 1, true), M.reflector);
    copa.rotation.x = Math.PI / 2; copa.position.set(x, y, 0.07); g.add(copa);
    const cob = disco(0.035, basico()); cob.position.set(x, y, 0.062); g.add(cob);
    const boca = new THREE.Group(); boca.position.set(x, y, 0.096); g.add(boca);
    lamparas.push({ cob, haz: new HazPro(boca, h, { clase: "suave", apertura: 55, boca: 0.07, largo: 5, foco: false }), celda: celdas[i] || "" });
  }
  const foco = new THREE.SpotLight(0xffb46b, 0, 0, 1.0, 0.8, 0); foco.position.z = 0.1; foco.target.position.set(0, 0, 1); g.add(foco, foco.target);
  const k = (nivel) => { const [r, gg, b] = window.ControlDMX.luz.kelvin(1800 + 900 * Math.sqrt(nivel)); return new THREE.Color(r, gg, b); };
  return (t) => {
    let suma = 0;
    for (const l of lamparas) {
      const nivel = nivelDe(h, e, t, l.celda, algunCanal(h, e) > 0.02 ? 1 : 0);
      const c = k(nivel);
      l.cob.material.color.copy(c).multiplyScalar(Math.min(1, nivel * 1.5));
      l.haz.poner(c, nivel * 0.7);
      suma += nivel;
    }
    foco.color.copy(k(suma / n));
    foco.intensity = suma / n * 40;
  };
}

/** Luz negra: barra o cañón con tubo violeta; ilumina en violeta (el UV real casi no se ve). */
function armarUv(g, e, m, h) {
  g.position.y = 0.07;
  g.add(caja(0.6, 0.08, 0.1));
  const tubo = cilindro(0.016, 0.016, 0.54, basico(), 12); tubo.rotation.z = Math.PI / 2; tubo.position.z = 0.055; g.add(tubo);
  const salida = new THREE.Group(); salida.position.z = 0.06; g.add(salida);
  const haz = new HazPro(salida, h, { clase: "suave", apertura: 70, boca: 0.2, largo: 6 });
  const violeta = new THREE.Color("#6a2cff");
  return (t) => {
    const uv = h.leer(e, "color.uv");
    const nivel = nivelDe(h, e, t, "", uv ? 1 : algunCanal(h, e)) * (uv ? uv.n : 1);
    tubo.material.color.copy(violeta).multiplyScalar(Math.min(1, 0.05 + nivel * 1.4));
    haz.poner(violeta, nivel * 0.8);
  };
}

/** Lámpara de un canal (dimmer, pinspot, PAR 64 halógeno): lata con lámpara cálida. */
function armarLampara(g, e, m, h) {
  const pin = /pin ?spot/.test(sinTildes(`${e.modelo} ${e.perfil}`));
  const radio = pin ? 0.05 : 0.11, largo = pin ? 0.14 : 0.3;
  g.position.y = radio + 0.06;
  const ancho = radio + 0.02;
  const base = caja(ancho * 2 + 0.02, 0.012, 0.05, M.metal); base.position.set(0, -radio - 0.04, 0); g.add(base);
  for (const s of [-1, 1]) { const b = caja(0.012, radio + 0.04, 0.04, M.metal); b.position.set(s * ancho, -(radio + 0.04) / 2, 0); g.add(b); }
  g.add(tubo(radio * 0.85, radio, -largo / 2, largo / 2, M.cuerpo, 28));
  const lampara = disco(radio * 0.9, basico()); lampara.position.z = largo / 2 + 0.002; g.add(lampara);
  const salida = new THREE.Group(); salida.position.z = largo / 2 + 0.004; g.add(salida);
  const haz = new HazPro(salida, h, { clase: pin ? "beam" : "spot", apertura: e.fisico?.apertura_grados || (pin ? 6 : 24), boca: radio * 0.6 });
  return (t) => {
    const nivel = nivelDe(h, e, t, "", algunCanal(h, e));
    const led = h.colorLuz(e);
    let c;
    if (led) { c = led; } else { const [r, gg, b] = window.ControlDMX.luz.kelvin(2000 + 1200 * Math.sqrt(nivel)); c = new THREE.Color(r, gg, b); }
    const n = nivel * (led ? normalizar(c) : 1);
    lampara.material.color.copy(c).multiplyScalar(Math.min(1, 0.03 + n * 1.5));
    haz.poner(c, n);
  };
}

// --------------------------------------------------------------- despacho

const CONSTRUCTORES = {
  spot: (g, e, m, h) => armarCabeza(g, e, m, h, "spot"),
  wash: (g, e, m, h) => armarCabeza(g, e, m, h, "wash"),
  beam: (g, e, m, h) => armarCabeza(g, e, m, h, "beam"),
  seguidor: (g, e, m, h) => armarCabeza(g, e, m, h, "seguidor"),
  escaner: armarEscaner,
  derby: (g, e, m, h) => armarMultihaz(g, e, m, h, "derby"),
  moonflower: (g, e, m, h) => armarMultihaz(g, e, m, h, "moonflower"),
  efecto: (g, e, m, h) => armarMultihaz(g, e, m, h, "efecto"),
  bola_espejada: armarBola,
  estrobo: armarEstrobo,
  blinder: armarBlinder,
  uv: armarUv,
  lampara: armarLampara,
  humo: (g, e, m, h) => armarMaquina(g, e, m, h, "humo"),
  hazer: (g, e, m, h) => armarMaquina(g, e, m, h, "hazer"),
  burbujas: (g, e, m, h) => armarMaquina(g, e, m, h, "burbujas"),
  chispas: (g, e, m, h) => armarMaquina(g, e, m, h, "chispas"),
};

/** Arma el modelo de esa forma en «g»; null si la forma no es de este archivo. */
export function armarModelo(forma, g, e, m, h) {
  const hacer = CONSTRUCTORES[forma];
  return hacer ? hacer(g, e, m || {}, h) : null;
}
