// Escenario 3D de ControlDMX: el lugar, los trípodes y las luces, animadas con
// los mismos valores DMX que salen a la interfaz (ver DISENO.md, sección 1 bis).
//
// Coordenadas en metros: x a la derecha (vista desde el público), y arriba,
// z hacia el público. El lugar está centrado en el origen; la tarima va al fondo.

import * as THREE from "three";
import { OrbitControls } from "/web/vendor/three/OrbitControls.js";
// estructuras de truss nuevas, objetos del salón, gobos y calidad (2026-12-18)
import * as Obj from "/web/escenario-objetos.js";
// modelos de cabezas clásicas, estrobos, humo, derby, bola espejada… (2026-12-18)
import * as Eq from "/web/escenario-equipos.js";
import * as Sala from "/web/escenario-sala.js";

const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const COLORES = ["#4cc3ff", "#ff3d7f", "#8be06a", "#b48cff", "#ffb04a", "#36d6c3", "#ff6b4a", "#e3e36a"];
const LARGO_HAZ = 11;
const ROJO = new THREE.Color("#ff2a1a"), VERDE = new THREE.Color("#22ff4a"), ORO = new THREE.Color("#ffb347");

let renderer, escena, camara, controles, mundo;
let tripodes = [];            // grupos de los trípodes (para arrastrarlos)
let elegido = null;           // id de la estructura elegida (aro en el piso, se gira con la manija)
let manijas = [];             // manijas de giro de la estructura elegida
let tarimasObj = [];          // grupos de los módulos de escenario (para elegirlos y moverlos)
/** Estructura o módulo de escenario con ese id (los dos tienen x, z y giro). */
const buscarElemento = (id) => (esc.soportes || []).find((s) => s.id === id) || (esc.tarimas || []).find((t) => t.id === id)
  || (esc.objetos || []).find((o) => o.id === id);
let esc = null, patch = [], firma = "";
let luces = [];               // un objeto por equipo con su función «actualizar(t)»
let activo = false, iniciado = false;
const reloj = new THREE.Clock();

// ----------------------------------------------------------------- lectura DMX

/** Valor y tipo de rango de un atributo del equipo; prefiere el canal de la celda pedida. */
function leer(e, atributo, celda = "") {
  let i = e.canales.findIndex((c) => c.atributo === atributo && c.celda === celda);
  if (i < 0) i = e.canales.findIndex((c) => c.atributo === atributo && c.celda === "");
  if (i < 0) return null;
  // «inicio» = canal global (universo 2 empieza en 513); la salida en pantalla trae todos los universos
  const v = C.estado.salida[(e.inicio ?? e.direccion) - 1 + i] || 0;
  const r = (e.rangos[i] || []).find((x) => x.desde <= v && v <= x.hasta);
  let n = v / 255;
  if (atributo === "posicion.pan" || atributo === "posicion.tilt") {
    // pan/tilt de 16 bits: el canal fino (misma parte de la luz) suma los decimales,
    // igual que controldmx/apuntar.py (valor = grueso + fino / 255)
    const celdaGrueso = e.canales[i].celda || "";
    const f = e.canales.findIndex((c) => c.atributo === `${atributo}_fino` && (c.celda || "") === celdaGrueso);
    if (f >= 0) n = (v + (C.estado.salida[(e.inicio ?? e.direccion) - 1 + f] || 0) / 255) / 255;
  }
  return { v, n, tipo: r ? r.tipo : "", nombre: r ? r.nombre : "",
           desde: r ? r.desde : 0, hasta: r ? r.hasta : 255, hz: r && r.hz ? r.hz : null,
           color: r && r.color ? r.color : "" };
}

/**
 * Color que se ve con todos los LED de la luz (o de una celda): rojo, verde, azul, blanco,
 * ámbar, lima y UV, con la ganancia del perfil deshecha (web/luz.js, la misma cuenta
 * que controldmx/luz.py). null si la luz no tiene canales de color.
 */
function colorLuz(e, celda = "") {
  const { rgb, hay } = C.luz.visible((a) => { const x = leer(e, a, celda); return x ? x.n : null; }, e.fisico);
  return hay ? new THREE.Color(rgb[0], rgb[1], rgb[2]) : null;
}

/** Destellos por segundo estimados de un tramo de estrobo sin medir: 1 → 20 a lo largo del
 * tramo (igual que controldmx/luz.py, así la consola pide y el 3D muestra lo mismo). */
const hzEstimado = (c) => 1 + 19 * Math.min(1, Math.max(0, (c.v - c.desde) / Math.max(1, c.hasta - c.desde)));

/**
 * Destellos por segundo del tramo en el valor actual. Si el tramo tiene puntos medidos con
 * la luz real (Biblioteca › tramo de estrobo › Medir), se interpola entre ellos; si no, se
 * usa la estimación del equipo (porDefecto).
 */
function hzEstrobo(c, porDefecto) {
  const p = c && c.hz;
  if (!p || !p.length) return porDefecto;
  if (c.v <= p[0][0]) return p[0][1];
  for (let i = 1; i < p.length; i++) {
    if (c.v <= p[i][0]) {
      const [v0, h0] = p[i - 1], [v1, h1] = p[i];
      return h0 + (h1 - h0) * (c.v - v0) / Math.max(1, v1 - v0);
    }
  }
  return p[p.length - 1][1];
}

const parpadeo = (t, hz, encendido = 0.3) => ((t * hz) % 1) < encendido;
const hsl = (h, l = 0.5) => new THREE.Color().setHSL(((h % 1) + 1) % 1, 1, l);

// Colores fijos que recorren los programas internos de los equipos LED baratos.
const PALETA = ["#ff0000", "#00ff00", "#0000ff", "#ffff00", "#ff00ff", "#00ffff", "#ffffff"].map((c) => new THREE.Color(c));
const azar = (n) => { const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };

/**
 * Simula un programa interno según el nombre del tramo («salto», «gradual», «pulso»,
 * «sonido»). Es una aproximación: el programa real lo corre la luz con su firmware.
 * Devuelve { color, nivel }.
 */
function programaInterno(nombre, t, velocidad) {
  const hz = 0.25 + velocidad * 3;              // canal de velocidad: lento → rápido
  const n = (nombre || "").toLowerCase();
  const paso = Math.floor(t * hz);
  if (n.includes("salto")) return { color: PALETA[paso % PALETA.length].clone(), nivel: 1 };
  if (n.includes("gradual") || n.includes("degrad")) return { color: hsl(t * hz / 4), nivel: 1 };
  if (n.includes("pulso")) {
    const fase = (t * hz) % 1;
    return { color: PALETA[paso % PALETA.length].clone(), nivel: Math.sin(fase * Math.PI) };
  }
  if (n.includes("sonido")) {                    // sin micrófono en el 3D: golpes a ~120 BPM
    const golpe = Math.floor(t * 2);
    const fase = (t * 2) % 1;
    return { color: PALETA[Math.floor(azar(golpe) * PALETA.length)].clone(), nivel: fase < 0.35 ? 1 : 0.15 };
  }
  return { color: hsl(t * hz / 4), nivel: 1 };
}

// --------------------------------------------------------------- materiales

const metal = new THREE.MeshStandardMaterial({ color: 0x5a5f6b, metalness: 0.6, roughness: 0.4 });
const carcasa = new THREE.MeshStandardMaterial({ color: 0x26282e, metalness: 0.3, roughness: 0.55 });

// haz volumétrico (humo, distancia, niebla que se mueve): escenario-sala.js
const materialHaz = () => Sala.materialHaz(LARGO_HAZ);

// ---------------------------------------------------------------------- haz

/** Cono de luz con su foco: el haz sale del origen hacia +z local. */
class Haz {
  /** «radioBoca»: el haz nace del tamaño de la lente (PAR) en vez de un punto. */
  constructor(padre, aperturaGrados, conFoco = true, radioBoca = 0) {
    const medio = THREE.MathUtils.degToRad(aperturaGrados / 2);
    const geo = radioBoca > 0
      ? new THREE.CylinderGeometry(radioBoca, radioBoca + Math.tan(medio) * LARGO_HAZ, LARGO_HAZ, Obj.calidad().segmentos, 1, true)
      : new THREE.ConeGeometry(Math.tan(medio) * LARGO_HAZ, LARGO_HAZ, Obj.calidad().segmentos, 1, true);
    geo.translate(0, -LARGO_HAZ / 2, 0);
    geo.rotateX(-Math.PI / 2);
    this.cono = new THREE.Mesh(geo, materialHaz());
    this.cono.renderOrder = 2;
    padre.add(this.cono);
    if (conFoco) {
      // Sin pérdida por distancia (decay 0): un haz concentrado ilumina parejo todo el óvalo
      // que proyecta en el piso, así la mancha coincide con el cono (con pérdida sólo se
      // veía la parte cercana y parecía que la mancha no seguía al haz).
      this.foco = new THREE.SpotLight(0xffffff, 0, 0, Math.min(1.2, medio * 1.05), 0.35, 0);
      // Three.js pone los focos nuevos 1 m arriba (posición por defecto 0,1,0): eso hacía
      // que la luz del piso apuntara casi para abajo y no siguiera al cono. Va en el origen.
      this.foco.position.set(0, 0, 0);
      this.foco.target.position.set(0, 0, 1);
      padre.add(this.foco, this.foco.target);
    }
    this.lente = new THREE.Mesh(new THREE.CircleGeometry(Math.max(0.03, Math.tan(medio) * 0.25), 24),
                                new THREE.MeshBasicMaterial({ color: 0x000000 }));
    this.lente.position.z = 0.002;
    padre.add(this.lente);
  }
  /** Corta el cono donde pega (piso, paredes o techo): así termina justo sobre su mancha. */
  recortar() {
    if (!esc) return;
    const p = this.cono.getWorldPosition(_origen);
    const d = _direccion.set(0, 0, 1).transformDirection(this.cono.matrixWorld);
    const { ancho, fondo, alto } = esc.lugar;
    let t = LARGO_HAZ;
    const plano = (pos, dir, limite) => { if (Math.abs(dir) > 1e-4) { const k = (limite - pos) / dir; if (k > 0.05 && k < t) t = k; } };
    plano(p.y, d.y, 0); plano(p.y, d.y, alto);
    plano(p.x, d.x, -ancho / 2); plano(p.x, d.x, ancho / 2);
    plano(p.z, d.z, -fondo / 2); plano(p.z, d.z, fondo / 2);
    const s = t / LARGO_HAZ;
    this.cono.scale.setScalar(s);
    // el desvanecido sigue siendo el de un haz de 11 m: al pegar cerca todavía llega fuerte
    this.cono.material.uniforms.uLargo.value = LARGO_HAZ / s;
  }

  poner(color, nivel) {
    const visible = nivel > 0.004;
    // el cono no se recorta: el piso, las paredes y el techo (opacos) lo tapan donde pega
    this.cono.visible = visible;
    this.cono.material.uniforms.uColor.value.copy(color);
    this.cono.material.uniforms.uFuerza.value = nivel * fuerzaHumo();
    if (this.foco) { this.foco.color.copy(color); this.foco.intensity = visible ? nivel * 30 : 0; }
    this.lente.material.color.copy(color).multiplyScalar(Math.min(1, nivel * 1.6));
  }
}

const _origen = new THREE.Vector3(), _direccion = new THREE.Vector3();
// el humo que largan las máquinas del show (escenario-equipos.js) se suma al del lugar
const fuerzaHumo = () => Sala.fuerzaHumo(Math.min(100, (esc ? esc.humo : 45) + Eq.humoExtra()));

// -------------------------------------------------------------- rayos láser

// Figuras del láser (usuario 2026-12-18: «el láser en el 3D siempre hace lo mismo»).
// Cada una es un contorno en −1..1 recorrido con u de 0 a 1. Las figuras que trae el
// láser de verdad están grabadas en él y no figuran en el manual: este catálogo da una
// forma distinta por cada valor; si se anotan las reales, van en el perfil
// (fisico.figuras = lista de estos nombres, en el orden en que salen).
const FIGURAS = {
  circulo: (u) => [Math.cos(u * 2 * Math.PI), Math.sin(u * 2 * Math.PI)],
  linea: (u) => [u * 2 - 1, 0],
  vertical: (u) => [0, u * 2 - 1],
  triangulo: (u) => poligono(3, u),
  cuadrado: (u) => poligono(4, u),
  estrella: (u) => estrella(5, u),
  cruz: (u) => (u < 0.5 ? [u * 4 - 1, 0] : [0, (u - 0.5) * 4 - 1]),
  x: (u) => (u < 0.5 ? [(u * 4 - 1) * 0.8, (u * 4 - 1) * 0.8] : [((u - 0.5) * 4 - 1) * 0.8, -((u - 0.5) * 4 - 1) * 0.8]),
  onda: (u) => [u * 2 - 1, Math.sin(u * 6 * Math.PI) * 0.45],
  infinito: (u) => { const a = u * 2 * Math.PI; return [Math.sin(a), Math.sin(2 * a) * 0.55]; },
  espiral: (u) => { const a = u * 6 * Math.PI; return [Math.cos(a) * u, Math.sin(a) * u]; },
  v: (u) => (u < 0.5 ? [-1 + u * 2, 0.8 - u * 3.2] : [(u - 0.5) * 2, -0.8 + (u - 0.5) * 3.2]),
  rombo: (u) => { const [x, y] = poligono(4, u + 0.125); return [x * 0.7, y]; },
  corazon: (u) => {
    const a = u * 2 * Math.PI;
    return [Math.pow(Math.sin(a), 3), (13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 16];
  },
  doble_circulo: (u) => (u < 0.5 ? [Math.cos(u * 4 * Math.PI) * 0.5 - 0.5, Math.sin(u * 4 * Math.PI) * 0.5]
    : [Math.cos(u * 4 * Math.PI) * 0.5 + 0.5, Math.sin(u * 4 * Math.PI) * 0.5]),
};
const NOMBRES_FIGURAS = Object.keys(FIGURAS);
const ANIMACIONES = ["gira", "late", "ola", "dibuja", "rebota"];

function poligono(n, u) {
  const lado = Math.floor(((u % 1) + 1) % 1 * n), f = (((u % 1) + 1) % 1 * n) - lado;
  const a0 = (lado / n) * 2 * Math.PI + Math.PI / 2, a1 = ((lado + 1) / n) * 2 * Math.PI + Math.PI / 2;
  return [Math.cos(a0) + (Math.cos(a1) - Math.cos(a0)) * f, Math.sin(a0) + (Math.sin(a1) - Math.sin(a0)) * f];
}
function estrella(n, u) {
  const k = Math.floor(u * n * 2), f = u * n * 2 - k;
  const p = (i) => { const r = i % 2 ? 0.4 : 1, a = (i / (n * 2)) * 2 * Math.PI + Math.PI / 2; return [Math.cos(a) * r, Math.sin(a) * r]; };
  const [x0, y0] = p(k), [x1, y1] = p(k + 1);
  return [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f];
}

// Figuras del K800 vistas con la luz (2026-12-18): 10 = una X fija; 128 = un triángulo que crece
const FIGURAS_VISTAS = {
  10: { tipo: "fijo", figura: "x" },
  128: { tipo: "animado", figura: "triangulo", animacion: "late" },
};

/** Figura y animación para un valor del canal «Figura» (tramo fijo o animado). */
function figuraDe(patron, lista) {
  const nombres = (lista && lista.length ? lista : NOMBRES_FIGURAS).filter((n) => FIGURAS[n]);
  if (!patron) return { figura: "circulo", animacion: "" };
  // figuras vistas en la luz real: valor exacto → {figura, animación}
  const vista = FIGURAS_VISTAS[patron.v] && patron.tipo === FIGURAS_VISTAS[patron.v].tipo ? FIGURAS_VISTAS[patron.v] : null;
  if (vista) return { figura: vista.figura, animacion: vista.animacion || "" };
  const paso = patron.tipo === "fijo" ? 3 : 7;          // las escenas saltan de a 3 (fijas) y de a 23 (animadas)
  const i = Math.floor((patron.v - patron.desde) / paso);
  return { figura: nombres[i % nombres.length],
           animacion: patron.tipo === "animado" ? ANIMACIONES[Math.floor(i / nombres.length + i) % ANIMACIONES.length] : "" };
}

class Laser {
  constructor(padre, rayos = 14) {
    this.rayos = rayos;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(rayos * 6), 3));
    geo.setAttribute("color", new THREE.BufferAttribute(new Float32Array(rayos * 6), 3));
    this.lineas = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({
      vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
    this.lineas.frustumCulled = false;
    padre.add(this.lineas);
  }
  /** ancho/alto en grados, giro de la figura, colores [THREE.Color], nivel 0..1;
   *  figura (nombre de FIGURAS) y animación (gira · late · ola · dibuja · rebota) con su tiempo t */
  poner({ ancho, alto, giro, centroX = 0, centroY = 0, colores, nivel, puntos = false,
          figura = "circulo", animacion = "", t = 0, parcial = 1 }) {
    this.lineas.visible = nivel > 0.01;
    if (!this.lineas.visible) return;
    const pos = this.lineas.geometry.attributes.position.array;
    const col = this.lineas.geometry.attributes.color.array;
    const largo = 14, f = nivel * (0.35 + fuerzaHumo());
    const forma = FIGURAS[figura] || FIGURAS.circulo;
    let escala = 1, giroFig = giro, recorrido = 1, desplazar = 0;
    if (animacion === "gira") giroFig += t * 2.4;
    if (animacion === "late") escala = 0.45 + 0.55 * Math.abs(Math.sin(t * 2.6));
    if (animacion === "ola") desplazar = t * 0.35;
    if (animacion === "dibuja") recorrido = 0.08 + 0.92 * ((t * 0.45) % 1);
    recorrido *= Math.max(0.02, Math.min(1, parcial));     // «dibujo gradual» manual: sólo una parte
    const rebote = animacion === "rebota" ? Math.sin(t * 2.1) * 0.35 : 0;
    const cg = Math.cos(giroFig), sg = Math.sin(giroFig);
    for (let i = 0; i < this.rayos; i++) {
      let u = (i / this.rayos) * recorrido + desplazar;
      // con «puntos» el trazo sale cortado: se saltean rayos
      const prendido = !puntos || i % 3 === 0;
      const [fx, fy] = forma(((u % 1) + 1) % 1);
      const x = (fx * cg - fy * sg) * escala, y = (fx * sg + fy * cg) * escala + rebote;
      const ax = THREE.MathUtils.degToRad(centroX + x * ancho / 2);
      const ay = THREE.MathUtils.degToRad(centroY + y * alto / 2);
      const d = new THREE.Vector3(Math.sin(ax), Math.sin(ay), Math.cos(ax)).normalize().multiplyScalar(largo);
      pos.set([0, 0, 0, d.x, d.y, d.z], i * 6);
      const c = colores[Math.floor(i * colores.length / this.rayos) % colores.length];
      const k = prendido ? f : 0;
      col.set([c.r * k, c.g * k, c.b * k, c.r * k * 0.25, c.g * k * 0.25, c.b * k * 0.25], i * 6);
    }
    this.lineas.geometry.attributes.position.needsUpdate = true;
    this.lineas.geometry.attributes.color.needsUpdate = true;
  }
}

// ------------------------------------------------------------------- lugar

// Modo de vista (pedido del usuario 2026-12-18: «modo diseño, que se vea más claro»):
// «show» = como en el evento (oscuro, se lucen los haces); «diseño» = sala iluminada para armar.
const MODOS_VISTA = {
  show:   { fondo: 0x14161b, piso: 0x2e3138, pared: 0x383b43, tarima: 0x202227, cielo: 2.1, sala: 1.1,
            grilla: [0x444852, 0x363a42], exposicion: 1.2 },
  diseno: { fondo: 0x3a3f49, piso: 0x5b6069, pared: 0x6c717b, tarima: 0x3e4148, cielo: 3.2, sala: 2.0,
            grilla: [0x7a808c, 0x6a707b], exposicion: 1.25 },
};
let modoVista = localStorage.getItem("modo-3d") === "show" ? "show" : "diseno";   // por defecto, diseño (más claro)
const lugarRefs = {};               // materiales y luces del lugar, para cambiar de modo sin rearmar

function aplicarModoVista() {
  const m = MODOS_VISTA[modoVista];
  if (escena) escena.background = new THREE.Color(m.fondo);
  if (renderer) renderer.toneMappingExposure = m.exposicion;
  if (lugarRefs.piso) {
    lugarRefs.piso.color.setHex(m.piso);
    lugarRefs.pared.color.setHex(m.pared);
    if (lugarRefs.tarima) lugarRefs.tarima.color.setHex(m.tarima);
    lugarRefs.cielo.intensity = m.cielo;
    lugarRefs.sala.intensity = m.sala;
    lugarRefs.grilla.material.color.setHex(m.grilla[0]);
  }
  document.querySelectorAll("#modo-3d [data-modo]").forEach((b) => b.classList.toggle("activo", b.dataset.modo === modoVista));
}

function armarLugar() {
  const { ancho, fondo, alto } = esc.lugar;
  const modo = MODOS_VISTA[modoVista];
  const piso = new THREE.Mesh(new THREE.PlaneGeometry(ancho, fondo),
    new THREE.MeshStandardMaterial({ color: modo.piso, roughness: 0.85, metalness: 0.05 }));
  lugarRefs.piso = piso.material;
  piso.rotation.x = -Math.PI / 2;
  mundo.add(piso);
  const grilla = new THREE.GridHelper(Math.max(ancho, fondo), Math.round(Math.max(ancho, fondo)), modo.grilla[0], modo.grilla[1]);
  grilla.position.y = 0.002;
  grilla.scale.set(ancho / Math.max(ancho, fondo), 1, fondo / Math.max(ancho, fondo));
  mundo.add(grilla);
  lugarRefs.grilla = grilla;

  const pared = new THREE.MeshStandardMaterial({ color: modo.pared, roughness: 0.95 });
  lugarRefs.pared = pared;
  if (esc.lugar.paredes !== false) {                   // al aire libre: sin paredes
    const fondoPared = new THREE.Mesh(new THREE.PlaneGeometry(ancho, alto), pared);
    fondoPared.position.set(0, alto / 2, -fondo / 2);
    mundo.add(fondoPared);
    for (const lado of [-1, 1]) {
      const p = new THREE.Mesh(new THREE.PlaneGeometry(fondo, alto), pared);
      p.position.set(lado * ancho / 2, alto / 2, 0);
      p.rotation.y = -lado * Math.PI / 2;
      mundo.add(p);
    }
  }
  // módulos de escenario: cada uno con su forma, posición y giro; se eligen y mueven como las estructuras
  const material = new THREE.MeshStandardMaterial({ color: modo.tarima, roughness: 0.7 });
  lugarRefs.tarima = material;
  tarimasObj = [];
  for (const t of modulos()) {
    const g = new THREE.Group();
    const { x, z, giro } = lugarTarima(t);
    g.position.set(x, 0, z);
    g.rotation.y = giro;
    g.userData.soporte = t.id;                         // se agarra igual que una estructura
    // la forma se dibuja en el plano y se levanta hasta la altura del módulo
    const contorno = new THREE.Shape(contornoTarima(t).map(([px, pz]) => new THREE.Vector2(px, -pz)));
    const geo = new THREE.ExtrudeGeometry(contorno, { depth: t.alto, bevelEnabled: false });
    geo.rotateX(-Math.PI / 2);
    g.add(new THREE.Mesh(geo, material));
    // borde claro arriba, para que se lea la forma y dónde termina cada módulo
    g.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(
      contornoTarima(t).map(([px, pz]) => new THREE.Vector3(px, t.alto + 0.003, pz))),
      new THREE.LineBasicMaterial({ color: 0x8b92a0, transparent: true, opacity: 0.55 })));
    if (t.id === elegido) marcarElegido(g, { ...t, tipo: "tarima" }, t.alto);
    tarimasObj.push(g);
    mundo.add(g);
  }
  // luz de sala: tenue en «show», clara en «diseño»
  lugarRefs.cielo = new THREE.HemisphereLight(0xb4bfd0, 0x303036, modo.cielo);
  mundo.add(lugarRefs.cielo);
  lugarRefs.sala = new THREE.DirectionalLight(0xd0d8e6, modo.sala);
  lugarRefs.sala.position.set(2, alto * 2, fondo);
  mundo.add(lugarRefs.sala);
}

/**
 * Contorno de la tarima en sus coordenadas (x a la derecha, z hacia el público, centro en 0),
 * según su forma (pedido 2026-12-18: escenarios que no sean cuadrados).
 */
function contornoTarima(t) {
  const a = t.ancho / 2, f = t.fondo / 2;
  const forma = t.forma || "rectangular";
  const puntos = [];
  if (forma === "redonda") {
    for (let i = 0; i < 48; i++) { const ang = (i / 48) * Math.PI * 2; puntos.push([Math.cos(ang) * a, Math.sin(ang) * f]); }
  } else if (forma === "semicirculo") {
    // lado recto atrás, curva hacia el público
    for (let i = 0; i <= 32; i++) { const ang = Math.PI - (i / 32) * Math.PI; puntos.push([Math.cos(ang) * a, -f + Math.sin(ang) * 2 * f]); }
  } else if (forma === "hexagonal" || forma === "octogonal") {
    const n = forma === "hexagonal" ? 6 : 8;
    for (let i = 0; i < n; i++) { const ang = (i / n) * Math.PI * 2 + Math.PI / n; puntos.push([Math.cos(ang) * a / Math.cos(Math.PI / n), Math.sin(ang) * f / Math.cos(Math.PI / n)]); }
  } else if (forma === "trapecio") {
    puntos.push([-a, -f], [a, -f], [a * 0.62, f], [-a * 0.62, f]);       // más angosta adelante
  } else {
    puntos.push([-a, -f], [a, -f], [a, f], [-a, f]);
  }
  return puntos;
}

/** Centro y giro de la tarima (las de antes no traían x/z: van contra la pared del fondo). */
function lugarTarima(t) {
  return { x: t.x ?? 0, z: t.z ?? (-esc.lugar.fondo / 2 + t.fondo / 2), giro: THREE.MathUtils.degToRad(t.giro || 0) };
}

/** Módulos de escenario (puede haber varios; los shows viejos tienen una sola «tarima»). */
function modulos() {
  if (!esc.tarimas) esc.tarimas = esc.tarima && esc.tarima.ancho > 0 ? [{ id: "tarima1", nombre: "Módulo 1", ...esc.tarima }] : [];
  return esc.tarimas.filter((t) => t.ancho > 0 && t.fondo > 0 && t.alto > 0);
}

/** Altura del piso en (x, z): la del módulo más alto que haya en ese punto, o el suelo. */
function pisoEn(x, z) {
  return Math.max(0, ...modulos().map((t) => alturaSobre(t, x, z)));
}

function alturaSobre(t, x, z) {
  const { x: cx, z: cz, giro } = lugarTarima(t);
  // punto en las coordenadas de la tarima (deshacer posición y giro)
  const dx = x - cx, dz = z - cz, c = Math.cos(-giro), s = Math.sin(-giro);
  const px = dx * c + dz * s, pz = -dx * s + dz * c;
  const p = contornoTarima(t);
  let dentro = false;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
    if ((p[i][1] > pz) !== (p[j][1] > pz) && px < (p[j][0] - p[i][0]) * (pz - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) dentro = !dentro;
  }
  return dentro ? t.alto : 0;
}

// --------------------------------------------------------------- estructuras

const LADO_TRUSS = 0.29;              // truss cuadrado de 29 cm (el más común)

/** Tramo de truss cuadrado: 4 caños y diagonales, a lo largo del eje Y (alto) o X (largo). */
function truss(largo, eje = "y") {
  const g = new THREE.Group();
  const caño = new THREE.CylinderGeometry(0.016, 0.016, largo, 8);
  const m = LADO_TRUSS / 2;
  for (const [a, b] of [[-m, -m], [m, -m], [-m, m], [m, m]]) {
    const c = new THREE.Mesh(caño, metal);
    c.position.set(a, largo / 2, b);
    g.add(c);
  }
  // diagonales (en zigzag, cada lado del truss)
  const puntos = [];
  const pasos = Math.max(1, Math.round(largo / LADO_TRUSS));
  for (const [a1, b1, a2, b2] of [[-m, -m, m, -m], [m, -m, m, m], [m, m, -m, m], [-m, m, -m, -m]]) {
    for (let i = 0; i < pasos; i++) {
      const y1 = i * largo / pasos, y2 = (i + 1) * largo / pasos;
      if (i % 2 === 0) puntos.push(a1, y1, b1, a2, y2, b2); else puntos.push(a2, y1, b2, a1, y2, b1);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(puntos, 3));
  g.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x6a707c })));
  if (eje === "x") { g.rotation.z = -Math.PI / 2; g.position.x = -largo / 2; }
  return g;
}

/**
 * Estructura elegida: aro en el piso y una manija adelante (hacia donde mira). Arrastrar la
 * manija la gira; el aro gira con la estructura, así se ve hacia dónde apunta.
 */
function marcarElegido(g, s, altura = 0) {
  const r = s.tipo === "tarima" ? Math.hypot(s.ancho, s.fondo) / 2 + 0.25
    : s.tipo === "portico" ? (s.barra || 3) / 2 + 0.5 : s.tipo === "torre" ? 0.65 : Math.max(0.75, (s.barra || 1) / 2 + 0.35);
  const arriba = altura;                             // los módulos: el aro va sobre su tapa
  const magenta = new THREE.MeshBasicMaterial({ color: 0xff3d7f, transparent: true, opacity: 0.85, side: THREE.DoubleSide, depthTest: false });
  const aro = new THREE.Mesh(new THREE.RingGeometry(r - 0.035, r, 72), magenta);
  aro.rotation.x = -Math.PI / 2; aro.position.y = arriba + 0.012; aro.renderOrder = 5;
  g.add(aro);
  // flecha hacia adelante (adonde mira la estructura) hasta la manija
  const flecha = new THREE.Mesh(new THREE.PlaneGeometry(0.03, r - 0.1), magenta);
  flecha.rotation.x = -Math.PI / 2; flecha.position.set(0, arriba + 0.013, (r - 0.1) / 2 + 0.05); flecha.renderOrder = 5;
  g.add(flecha);
  const manija = new THREE.Mesh(new THREE.SphereGeometry(0.09, 20, 14),
    new THREE.MeshBasicMaterial({ color: 0xffd0e0, depthTest: false }));
  manija.position.set(0, arriba + 0.09, r); manija.renderOrder = 6;
  manija.userData.manija = s.id;
  g.add(manija);
  manijas.push(manija);
}

function marcaPosicion(x, y, z) {
  const marca = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.03, 0.03), new THREE.MeshBasicMaterial({ color: 0xff3d7f }));
  marca.position.set(x, y, z);
  return marca;
}

/** Trípode, torre o pórtico. El grupo va girado según la estructura («giro»). */
function armarSoporte(s) {
  const g = new THREE.Group();
  const base = pisoEn(s.x, s.z);
  g.position.set(s.x, base, s.z);
  g.rotation.y = THREE.MathUtils.degToRad(s.giro || 0);
  g.userData.soporte = s.id;                       // para arrastrarlo con el mouse
  tripodes.push(g);
  if (s.id === elegido) marcarElegido(g, s);
  let ancho = 0.8;
  if (s.tipo === "torre") {
    const placa = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.02, 0.6), metal); placa.position.y = 0.01; g.add(placa);
    g.add(truss(s.altura));
    const n = s.posiciones || 1;
    for (let p = 1; p <= n; p++) g.add(marcaPosicion(0, s.altura * (p - 0.5) / n + 0.15, LADO_TRUSS / 2 + 0.02));
  } else if (s.tipo === "portico") {
    for (const lado of [-1, 1]) {
      const pata = truss(s.altura); pata.position.x = lado * s.barra / 2; g.add(pata);
      const placa = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.02, 0.6), metal); placa.position.set(lado * s.barra / 2, 0.01, 0); g.add(placa);
    }
    const arriba = truss(s.barra, "x"); arriba.position.y = s.altura + LADO_TRUSS / 2; g.add(arriba);
    const n = s.posiciones || 1;
    for (let p = 1; p <= n; p++) g.add(marcaPosicion(-s.barra / 2 + s.barra * (p - 0.5) / n, s.altura, LADO_TRUSS / 2 + 0.02));
    ancho = s.barra + 0.6;
  } else if (Obj.TIPOS_TRUSS.includes(s.tipo)) {
    // truss recto, en L, aros y techo (escenario-objetos.js), con su propia zona para agarrarlos
    Obj.armarEstructura(s, g, { truss, marcaPosicion, metal, LADO: LADO_TRUSS, lugar: esc.lugar });
    mundo.add(g);
    return { ...s, base };
  } else {
    return armarTripode(s, g, base);
  }
  const agarre = new THREE.Mesh(new THREE.BoxGeometry(ancho, s.altura, 0.6), new THREE.MeshBasicMaterial({ visible: false }));
  agarre.position.y = s.altura / 2;
  g.add(agarre);
  mundo.add(g);
  return { ...s, base };
}

function armarTripode(s, g, base) {
  const pata = new THREE.CylinderGeometry(0.012, 0.012, 1, 8);
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * Math.PI * 2 + Math.PI / 6;
    const abajo = new THREE.Vector3(Math.cos(a) * 0.55, 0, Math.sin(a) * 0.55);
    const arriba = new THREE.Vector3(0, 0.85, 0);
    const m = new THREE.Mesh(pata, metal);
    m.position.copy(abajo).add(arriba).multiplyScalar(0.5);
    m.scale.y = abajo.distanceTo(arriba);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), arriba.clone().sub(abajo).normalize());
    g.add(m);
  }
  const mastil = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.022, s.altura, 10), metal);
  mastil.position.y = s.altura / 2;
  g.add(mastil);
  if (s.barra > 0) {
    const barra = new THREE.Mesh(new THREE.BoxGeometry(s.barra, 0.04, 0.04), metal);
    barra.position.y = s.altura;
    g.add(barra);
    // marcas de las posiciones 1…N sobre la barra
    const n = s.posiciones || 1;
    for (let p = 1; p <= n; p++) {
      const marca = new THREE.Mesh(new THREE.BoxGeometry(0.012, 0.05, 0.05),
        new THREE.MeshBasicMaterial({ color: 0x8b92a0 }));
      marca.position.set(-s.barra / 2 + s.barra * (p - 0.5) / n, s.altura, 0);
      g.add(marca);
    }
  }
  // zona invisible más grande para agarrarlo con el mouse
  const agarre = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.4, s.altura, 8),
    new THREE.MeshBasicMaterial({ visible: false }));
  agarre.position.y = s.altura / 2;
  g.add(agarre);
  mundo.add(g);
  return { ...s, base };
}

// ---------------------------------------------------------------- equipos

function caja(a, b, c, mat = carcasa) { return new THREE.Mesh(new THREE.BoxGeometry(a, b, c), mat); }

/** Posiciones de «n» LED en panal (uno al centro y anillos de 6, 12, 18…), radio 1. */
function panalLeds(n) {
  let anillos = 0;
  while (1 + 3 * anillos * (anillos + 1) < n) anillos++;
  const puntos = [[0, 0]];
  for (let k = 1; k <= anillos && puntos.length < n; k++) {
    for (let j = 0; j < 6 * k && puntos.length < n; j++) {
      const a = (j / (6 * k)) * Math.PI * 2;
      puntos.push([Math.cos(a) * k / (anillos + 0.5), Math.sin(a) * k / (anillos + 0.5)]);
    }
  }
  return { puntos, paso: 1 / (anillos + 0.5) };
}

/**
 * PAR LED (mejora 2026-12-18): lata con aro y lira, lente con sus LED (la cantidad del
 * perfil, fisico.cantidad_leds o el número de fisico.leds) y un haz ancho que nace del
 * tamaño de la lente con la apertura del perfil. El color es la mezcla real de todos sus
 * LED (blanco, ámbar, lima y UV incluidos), con el dimmer y el estrobo de la luz.
 */
function armarPar(g, e) {
  const f = e.fisico || {};
  const radio = Math.max(0.06, Math.min(0.2, (f.diametro_m || 0.2) / 2));
  const largo = radio * 1.5;
  const nLeds = Math.max(1, Math.min(91, f.cantidad_leds || parseInt(f.leds, 10) || 18));
  // lira (horquilla en U) con las perillas del eje
  const ancho = radio + 0.025;
  const base = caja(ancho * 2 + 0.02, 0.012, 0.05, metal); base.position.set(0, -radio - 0.03, 0); g.add(base);
  for (const s of [-1, 1]) {
    const brazo = caja(0.012, radio + 0.03, 0.04, metal); brazo.position.set(s * ancho, -(radio + 0.03) / 2, 0); g.add(brazo);
    const perilla = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.02, 12), carcasa);
    perilla.rotation.z = Math.PI / 2; perilla.position.set(s * (ancho + 0.016), 0, 0); g.add(perilla);
  }
  // lata: un poco más angosta atrás, con aro adelante
  const lata = new THREE.Mesh(new THREE.CylinderGeometry(radio, radio * 0.82, largo, 32), carcasa);
  lata.rotation.x = Math.PI / 2; g.add(lata);
  // la boca (frente de la lata), con el eje de la lira en el medio de la lata
  const boca = new THREE.Group(); boca.position.z = largo / 2; g.add(boca);
  const aro = new THREE.Mesh(new THREE.TorusGeometry(radio, radio * 0.07, 8, 32), metal);
  aro.position.z = 0.002; boca.add(aro);
  const lente = new THREE.Mesh(new THREE.CircleGeometry(radio * 0.95, 32), new THREE.MeshStandardMaterial({ color: 0x0b0c10, roughness: 0.3, metalness: 0.2 }));
  lente.position.z = 0.003; boca.add(lente);
  // los LED: todos comparten el material (una luz = un color)
  const ledMat = new THREE.MeshBasicMaterial({ color: 0x000000 });
  const { puntos, paso } = panalLeds(nLeds);
  const ledGeo = new THREE.CircleGeometry(radio * 0.85 * paso * 0.42, 12);
  for (const [x, y] of puntos) {
    const led = new THREE.Mesh(ledGeo, ledMat);
    led.position.set(x * radio * 0.85, y * radio * 0.85, 0.005);
    boca.add(led);
  }
  const frente = new THREE.Group(); frente.position.z = 0.006; boca.add(frente);
  const haz = new Haz(frente, f.apertura_grados || 25, true, radio * 0.85);
  haz.lente.visible = false;                         // la lente con LED ya está dibujada
  const blanco = new THREE.Color(1, 1, 1);
  return (t) => {
    const dim = leer(e, "intensidad"), macro = leer(e, "color.macro");
    const prog = leer(e, "efecto.programa"), estro = leer(e, "obturador"), vel = leer(e, "efecto.velocidad");
    // sin canales de color (PAR blanco de un solo canal): luz blanca
    let color = colorLuz(e) || blanco.clone();
    let nivel = dim ? dim.n : 1;
    // macro de color con su color anotado en el perfil (tramo tipo «color»)
    if (macro && macro.tipo === "color" && macro.color) color = new THREE.Color(macro.color);
    else if (macro && macro.tipo === "programa") color = programaInterno(macro.nombre, t, vel ? vel.n : 0.5).color;
    // 0–49 del canal de programa = sin programa: la luz obedece a intensidad/colores
    if (prog && prog.tipo === "programa") {
      const p = programaInterno(prog.nombre, t, vel ? vel.n : 0.5);
      color = p.color;
      nivel = p.nivel;                     // el programa interno maneja su propio brillo
    }
    if (estro && estro.tipo === "estrobo" && !parpadeo(t, hzEstrobo(estro, hzEstimado(estro)))) nivel = 0;
    if (estro && estro.tipo === "cerrado") nivel = 0;
    const m = Math.max(color.r, color.g, color.b);
    const tono = m > 0 ? color.multiplyScalar(1 / m) : color;
    const brillo = nivel * Math.min(1, m);
    haz.poner(tono, brillo);
    ledMat.color.copy(tono).multiplyScalar(Math.min(1, brillo * 1.8));
  };
}

/** Láser: caja con abanico de rayos rojo/verde. */
function armarLaserFijo(g, e) {
  g.add(caja(0.2, 0.1, 0.22));
  const boca = new THREE.Group(); boca.position.z = 0.112; g.add(boca);
  const laser = new Laser(boca, Obj.calidad().rayosLaser);   // bastantes rayos para que se lea la figura (Básica: la mitad)
  const barrido = e.fisico.barrido_grados || 36;
  return (t) => {
    const modo = leer(e, "laser.modo");
    if (!modo || modo.tipo === "apagado") return laser.poner({ nivel: 0 });
    const patron = leer(e, "laser.patron"), estro = leer(e, "obturador"), punto = leer(e, "laser.punto");
    const pan = leer(e, "posicion.pan"), tilt = leer(e, "posicion.tilt"), zoom = leer(e, "haz.zoom");
    const automatico = modo.tipo === "programa";
    const mover = (c, hz) => {
      if (!c) return 0;
      // tramo manual: de un extremo al otro del barrido (K800 probado: 64–127)
      if (c.tipo === "posicion") return ((c.v - c.desde) / Math.max(1, c.hasta - c.desde) - 0.5) * barrido;
      if (c.tipo === "programa") return Math.sin(t * hz) * barrido / 2;
      return 0;                                           // centro (0) o tramos que no se conocen
    };
    let escala = 1;
    if (zoom && zoom.tipo === "manual") escala = 0.25 + (zoom.v - zoom.desde) / Math.max(1, zoom.hasta - zoom.desde) * 0.75;
    else if (zoom && zoom.tipo === "programa") escala = 0.6 + Math.sin(t * 1.3) * 0.4;
    // Estrobo del K800 (probado 2026-12-18): no se apaga, alterna entre la figura y los puntos,
    // más rápido cuanto más alto el valor
    // manual impreso: «8 grade speed (0-255)/30=(0-8)» → el valor ÷ 30 es la velocidad; 0 = sin estrobo
    const grado = estro ? Math.floor(estro.v / 30) : 0;
    const enEstrobo = estro && (estro.tipo ? estro.tipo === "estrobo" : true) && (estro.desde > 0 || grado > 0);
    const hzFig = enEstrobo ? hzEstrobo(estro, 1 + grado * 1.5) : 0;
    // con canal propio de puntos (tabla del manual) el estrobo prende y apaga; sin él (tabla
    // probada con la luz) alterna entre la figura y los puntos
    const conPuntos = e.canales.some((c) => c.atributo === "laser.punto");
    const enPuntos = enEstrobo && !conPuntos && parpadeo(t, hzFig, 0.5);
    const apagado = enEstrobo && conPuntos && !parpadeo(t, hzFig, 0.5);
    // en automático el láser elige solo: el 3D va cambiando de figura cada 2 s
    const fig = automatico
      ? { figura: NOMBRES_FIGURAS[Math.floor(t / 2) % NOMBRES_FIGURAS.length], animacion: ANIMACIONES[Math.floor(t / 2) % ANIMACIONES.length] }
      : figuraDe(patron, e.fisico.figuras);
    // dibujo gradual (manual impreso): manual = porcentaje dibujado; automático = dibuja y borra
    const dibujo = leer(e, "laser.dibujo");
    let parcial = 1;
    if (dibujo && dibujo.tipo === "manual") parcial = (dibujo.v - dibujo.desde + 1) / (dibujo.hasta - dibujo.desde + 1);
    else if (dibujo && dibujo.tipo === "programa") fig.animacion = "dibuja";
    laser.poner({
      parcial,
      ancho: barrido * 0.45 * escala, alto: barrido * 0.45 * escala,
      giro: 0, ...fig, t,
      centroX: automatico ? Math.sin(t * 0.7) * barrido / 3 : mover(pan, 1.1),
      centroY: automatico ? Math.cos(t * 0.5) * barrido / 5 : -mover(tilt, 0.9),
      colores: [ROJO, VERDE], nivel: apagado ? 0 : 1, puntos: (punto && punto.tipo === "puntos") || enPuntos,
    });
  };
}

/**
 * Motores de las cabezas: el 3D no salta a la posición nueva, la alcanza a la velocidad
 * del canal «Velocidad de movimiento» (0 = rápido, 255 = lento, como en las cabezas
 * comunes). Sin ese canal, a la velocidad máxima. Grados por segundo estimados;
 * se ajustan en el perfil con fisico.velocidad_max_grados_s.
 */
function motor(e) {
  const rapido = e.fisico.velocidad_max_grados_s || 240;
  const lento = rapido / 15;
  let ultimo = null;
  const actual = new Map();
  return {
    paso(t) { const dt = ultimo === null ? 0 : Math.min(0.1, Math.max(0, t - ultimo)); ultimo = t; return dt; },
    /** Mueve el eje «clave» hacia «objetivo» (grados); devuelve dónde está ahora. */
    seguir(clave, objetivo, dt) {
      const vel = leer(e, "posicion.velocidad");
      const max = (rapido - (rapido - lento) * (vel ? vel.n : 0)) * dt;
      const ahora = actual.has(clave) ? actual.get(clave) : objetivo;
      const nuevo = ahora + Math.max(-max, Math.min(max, objetivo - ahora));
      actual.set(clave, nuevo);
      return nuevo;
    },
  };
}

/**
 * Movimiento automático de la luz (programa interno, la luz lo decide sola): rápido y
 * lento cambian el ritmo; «por sonido» salta a otra posición en cada golpe (~120 BPM,
 * el 3D no oye la música). Devuelve grados de pan y de tilt para cada cabeza.
 */
function movimientoAutomatico(nombre, t, k) {
  const n = (nombre || "").toLowerCase();
  if (n.includes("sonido")) {
    const golpe = Math.floor(t * 2);
    return { pan: (azar(golpe * 3.1) - 0.5) * 300, tilt: (azar(golpe * 5.7 + k) - 0.5) * 360 };
  }
  const ritmo = n.includes("lento") ? 0.35 : n.includes("rápido") || n.includes("rapido") ? 1.4 : 0.8;
  return { pan: Math.sin(t * 0.6 * ritmo) * 150, tilt: (t * 70 * ritmo * (k ? -1 : 1)) % 360 };
}

/** Signo de pan/tilt según el montaje (luces que la fábrica arma «al revés»). */
const signo = (m, eje) => (m && m[`invertir_${eje}`] ? -1 : 1);

/**
 * Doble cabeza: base (16 × 15 cm) con un puente que gira (pan) y dos cubos que giran
 * sobre su eje (tilt continuo). Cada cubo tiene 4 caras con lente y tira de estrobo
 * (haces a 90° entre sí) y el láser sale por la cara lateral, a lo largo del eje.
 * Medidas de la foto del producto: 26 cm de alto, 2,9 kg.
 */
function armarDobleCabeza(g, e, m) {
  const base = caja(0.16, 0.085, 0.15); base.position.y = 0.0425; g.add(base);
  const giro = new THREE.Group(); giro.position.y = 0.085; g.add(giro);
  const celdas = ["Cabeza 1", "Cabeza 2"];
  const panRango = e.fisico.pan_grados || 360, tiltRango = e.fisico.tilt_grados || 360;
  const caras = e.fisico.caras_por_cabeza || 4;
  // láser de dos colores (rojo y verde, confirmado por el usuario 2026-12-18)
  const COLOR_LASER = { rojo: ROJO, verde: VERDE };
  const laserColores = (e.fisico.laser_colores || [e.fisico.laser_color || "verde"]).map((c) => COLOR_LASER[c] || VERDE);
  const lado = 0.1;                                    // arista del cubo
  // Fotos del usuario 2026-12-18: sobre el plato que gira (pan) va un cuerpo de lados
  // inclinados a 60° (un triángulo cortado arriba) y cada cubo va montado en uno de esos
  // lados, girando sobre un eje perpendicular a él. angulo_ejes_grados = cuánto sube cada
  // eje sobre la horizontal (30 = lados a 60°; 0 = ejes derechos a los costados, columna).
  const angulo = THREE.MathUtils.degToRad(e.fisico.angulo_ejes_grados ?? 0);
  let ejeX, ejeY;
  if (angulo > 0.02) {
    const plato = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.015, 28), carcasa);
    plato.position.y = 0.0075; giro.add(plato);
    const ancho = 0.14, alto = 0.095;
    const arriba = Math.max(0.02, ancho - 2 * alto * Math.tan(angulo));
    const corte = new THREE.Shape();
    corte.moveTo(-ancho / 2, 0); corte.lineTo(ancho / 2, 0); corte.lineTo(arriba / 2, alto); corte.lineTo(-arriba / 2, alto);
    corte.closePath();
    const geo = new THREE.ExtrudeGeometry(corte, { depth: 0.09, bevelEnabled: false });
    geo.translate(0, 0, -0.045);
    const cuerpo = new THREE.Mesh(geo, carcasa); cuerpo.position.y = 0.015; giro.add(cuerpo);
    // centro del cubo: en el medio de cada lado inclinado, hacia afuera por su normal
    const separacion = lado / 2 + 0.006;
    ejeX = (ancho / 2 + arriba / 2) / 2 + separacion * Math.cos(angulo);
    ejeY = 0.015 + alto / 2 + separacion * Math.sin(angulo);
  } else {
    const columna = caja(0.06, 0.09, 0.06); columna.position.y = 0.045; giro.add(columna);
    ejeX = 0.085; ejeY = 0.13;
  }
  const cabezas = celdas.map((celda, k) => {
    const s = k ? 1 : -1;
    const eje = new THREE.Group();
    eje.position.set(s * ejeX, ejeY, 0);
    eje.rotation.z = s * angulo;                       // el cubo gira sobre el eje perpendicular a su lado
    giro.add(eje);
    if (angulo <= 0.02) { const brazo = caja(0.025, 0.05, 0.05); brazo.position.set(-s * 0.04, -0.03, 0); eje.add(brazo); }
    const incl = new THREE.Group(); eje.add(incl);
    incl.add(caja(lado, lado, lado));
    const tiras = [], haces = [];
    for (let i = 0; i < caras; i++) {
      const phi = (i / caras) * Math.PI * 2;            // cara 0 al frente a tilt 128
      const cara = new THREE.Group();
      cara.rotation.x = -phi;
      incl.add(cara);
      const boca = new THREE.Group(); boca.position.set(0, 0.012, lado / 2 + 0.002); cara.add(boca);
      haces.push(new Haz(boca, e.fisico.apertura_grados || 8, false));
      const tira = caja(lado * 0.8, 0.014, 0.006, new THREE.MeshBasicMaterial({ color: 0x000000 }));
      tira.position.set(0, -0.032, lado / 2 + 0.003); cara.add(tira);
      tiras.push(tira);
    }
    // láser en la punta del cubo (probado con la luz 19/12/2026): va montado en el cubo y gira
    // con él (el tilt de cada cabeza), así los rayos barren al girar; cubo 1 rojo, cubo 2 verde
    const punta = new THREE.Group(); punta.position.set(s * (lado / 2 - 0.012), lado / 2 - 0.012, lado / 2 + 0.003);
    incl.add(punta);
    return { celda, incl, tiras, haces, laser: new Laser(punta, 8) };
  });
  const motores = motor(e);
  return (t) => {
    const dt = motores.paso(t);
    const dim = leer(e, "intensidad"), pan = leer(e, "posicion.pan"), auto = leer(e, "efecto.programa");
    const macro = leer(e, "color.macro");
    const automatico = auto && auto.tipo === "programa";
    if (automatico) {
      // el programa interno mueve con su propio ritmo (no pasa por el canal de velocidad)
      giro.rotation.y = THREE.MathUtils.degToRad(motores.seguir("pan", movimientoAutomatico(auto.nombre, t, 0).pan, dt * 3));
    } else {
      giro.rotation.y = THREE.MathUtils.degToRad(motores.seguir("pan",
        ((pan ? pan.n : 0.5) - 0.5) * panRango * signo(m, "pan"), dt));
    }
    cabezas.forEach((h, k) => {
      const tilt = leer(e, "posicion.tilt", h.celda);
      let ang;
      if (automatico) {
        const deseado = movimientoAutomatico(auto.nombre, t, k).tilt;
        // giro continuo: se sigue por el camino corto para no «desenroscar» al dar la vuelta
        const previo = motores.seguir(`tilt${k}`, deseado, 0);
        const objetivo = previo + ((((deseado - previo) % 360) + 540) % 360 - 180);
        ang = motores.seguir(`tilt${k}`, objetivo, dt * 3);
      } else {
        ang = motores.seguir(`tilt${k}`, ((tilt ? tilt.n : 0.5) - 0.5) * tiltRango * signo(m, "tilt"), dt);
      }
      h.incl.rotation.x = THREE.MathUtils.degToRad(ang);

      let color = colorLuz(e, h.celda) || new THREE.Color(0, 0, 0);
      if (macro && macro.tipo === "color" && macro.color) color = new THREE.Color(macro.color);
      else if (macro && macro.tipo === "programa") color = programaInterno(macro.nombre, t + k * 0.5, 0.4).color;
      // En automático la luz corre su programa completo: además de girar, cambia de color
      // sola y no hace caso a los colores de la consola (usuario 2026-12-18: en la escena
      // Reggaetón la cabeza real prende verde y azul mientras gira). Los colores exactos y
      // su orden los decide la luz: el 3D muestra saltos de color a un ritmo parecido.
      if (automatico) {
        const ritmo = /lento/i.test(auto.nombre) ? 0.3 : /sonido/i.test(auto.nombre) ? 0.6 : 0.9;
        color = programaInterno("salto", t + k * 0.37, ritmo).color;
      }
      let nivel = dim ? dim.n : 1;
      const estro = leer(e, "obturador", h.celda);
      if (estro && estro.tipo === "estrobo" && !parpadeo(t, hzEstrobo(estro, 1 + (estro.v - 10) / 16))) nivel = 0;
      // el haz recibe el tono normalizado y el brillo aparte (blanco + RGB puede pasar de 1)
      const pico = Math.max(color.r, color.g, color.b);
      const tono = pico > 0 ? color.multiplyScalar(1 / pico) : color;
      h.haces.forEach((haz) => haz.poner(tono, nivel * Math.min(1, pico)));   // las 4 caras, mismo color

      const las = leer(e, "laser.modo", h.celda);
      let nl = 0;
      if (las && las.tipo === "intensidad") nl = (las.v - 128) / 127;
      if (las && las.tipo === "estrobo") nl = parpadeo(t, hzEstrobo(las, 1 + (las.v - 10) / 10), 0.5) ? 1 : 0;
      if (dim && dim.n < 0.02) nl = 0;                 // sin la intensidad general el láser no prende
      // cada punta tiene su color: cabeza 1 rojo, cabeza 2 verde (fisico.laser_colores en ese orden)
      h.laser.poner({ ancho: 14, alto: 14, giro: k * 0.7, colores: [laserColores[k % laserColores.length]], nivel: nl });

      const oro = leer(e, "obturador", `Tira dorada ${k + 1}`) || leer(e, "obturador", "Tira dorada");
      let no = 0;
      if (oro && oro.tipo === "abierto") no = 1;
      if (oro && oro.tipo === "estrobo") no = parpadeo(t, hzEstrobo(oro, 1 + (oro.v - 10) / 14)) ? 1 : 0;
      h.tiras.forEach((tira) => tira.material.color.copy(ORO).multiplyScalar(no * 1.4));
    });
  };
}

/** Cabeza móvil de doble cara: un lado beam (haz angosto), el otro wash (haz abierto). */
function armarDobleCara(g, e, m) {
  const base = caja(0.26, 0.12, 0.22); base.position.y = 0.06; g.add(base);
  const giro = new THREE.Group(); giro.position.y = 0.12; g.add(giro);
  for (const s of [-1, 1]) { const brazo = caja(0.035, 0.24, 0.08); brazo.position.set(s * 0.11, 0.12, 0); giro.add(brazo); }
  const incl = new THREE.Group(); incl.position.y = 0.2; giro.add(incl);
  const cabeza = new THREE.Mesh(new THREE.SphereGeometry(0.085, 24, 16), carcasa); incl.add(cabeza);
  const lados = [["Cara 1", 1, e.fisico.apertura_grados || 6], ["Cara 2", -1, e.fisico.apertura_wash_grados || 25]]
    .map(([celda, s, apertura]) => {
      const boca = new THREE.Group(); boca.position.z = s * 0.086; if (s < 0) boca.rotation.y = Math.PI; incl.add(boca);
      return { celda, haz: new Haz(boca, apertura) };
    });
  const panRango = e.fisico.pan_grados || 540, tiltRango = e.fisico.tilt_grados || 190;
  const motores = motor(e);
  return (t) => {
    const dt = motores.paso(t);
    const pan = leer(e, "posicion.pan"), tilt = leer(e, "posicion.tilt"), dim = leer(e, "intensidad");
    const macro = leer(e, "color.macro");
    giro.rotation.y = THREE.MathUtils.degToRad(motores.seguir("pan", ((pan ? pan.n : 0.5) - 0.5) * panRango * signo(m, "pan"), dt));
    // a tilt 128 la cara 1 mira al techo; positivo = hacia el público
    incl.rotation.x = -Math.PI / 2 + THREE.MathUtils.degToRad(
      motores.seguir("tilt", ((tilt ? tilt.n : 0.5) - 0.5) * tiltRango * signo(m, "tilt"), dt));
    lados.forEach((l, k) => {
      let color = colorLuz(e, l.celda) || new THREE.Color(0, 0, 0);
      if (macro && macro.v > 10) color = programaInterno("degradado", t + k, macro.n).color;
      let nivel = dim ? dim.n : 1;
      const estro = leer(e, "obturador", l.celda);
      const enEstrobo = estro && (estro.tipo ? estro.tipo === "estrobo" : estro.v > 10);
      if (enEstrobo && !parpadeo(t, hzEstrobo(estro, 1 + estro.n * 15))) nivel = 0;
      const pico = Math.max(color.r, color.g, color.b);
      l.haz.poner(pico > 0 ? color.multiplyScalar(1 / pico) : color, nivel * Math.min(1, pico));
    });
  };
}

/**
 * Barra LED o matrix por píxel: cada celda «Píxel N» es un LED con su haz y su color
 * (píxel 1 a la izquierda vista desde el público; en la matrix, por filas desde arriba).
 * La disposición sale de fisico.pixeles {columnas, filas}. Un solo foco con el color
 * promedio ilumina el piso (un foco por píxel sería muy pesado para la placa de video).
 */
function armarBarra(g, e) {
  const numero = (c) => Number((/(\d+)\s*$/.exec(c) || [0, 0])[1]);
  const celdas = [...new Set(e.canales.map((c) => c.celda).filter((c) => /^p[ií]xel\s*\d+$/i.test(c || "")))]
    .sort((a, b) => numero(a) - numero(b));
  if (!celdas.length) celdas.push("");                 // barra sin píxeles: una sola luz
  const disp = e.fisico.pixeles || {};
  let columnas = disp.columnas || 0, filas = disp.filas || 0;
  if (columnas < 1 || filas < 1 || columnas * filas < celdas.length) { columnas = celdas.length; filas = 1; }
  const largo = e.fisico.largo_m || (filas > 1 ? 0.32 : 1.0);
  const alto = e.fisico.alto_m || (filas > 1 ? largo * filas / columnas : 0.05);
  const pasoX = largo / columnas, pasoY = alto / filas;
  g.position.y = alto / 2 + 0.03;
  g.add(caja(largo + 0.03, alto + 0.03, 0.06));
  const apertura = e.fisico.apertura_grados || 25;
  const pixeles = celdas.map((celda, i) => {
    const col = i % columnas, fila = Math.floor(i / columnas);
    const x = -largo / 2 + pasoX * (col + 0.5), y = alto / 2 - pasoY * (fila + 0.5);
    const led = new THREE.Mesh(new THREE.PlaneGeometry(pasoX * 0.8, pasoY * 0.8), new THREE.MeshBasicMaterial({ color: 0x000000 }));
    led.position.set(x, y, 0.031);
    g.add(led);
    const boca = new THREE.Group(); boca.position.set(x, y, 0.032); g.add(boca);
    const haz = new Haz(boca, apertura, false);
    haz.lente.visible = false;                          // el LED ya se ve
    return { celda, led, haz };
  });
  const foco = new THREE.SpotLight(0xffffff, 0, 0, Math.min(1.2, THREE.MathUtils.degToRad(apertura / 2) * 1.2), 0.4, 0);
  foco.position.set(0, 0, 0.04); foco.target.position.set(0, 0, 1);
  g.add(foco, foco.target);
  const suma = new THREE.Color();
  return (t) => {
    const dimGeneral = leer(e, "intensidad");
    const estro = leer(e, "obturador");
    const corte = estro && estro.tipo === "estrobo" && !parpadeo(t, hzEstrobo(estro, hzEstimado(estro)));
    suma.setRGB(0, 0, 0);
    let brillo = 0;
    for (const p of pixeles) {
      const dim = leer(e, "intensidad", p.celda) || dimGeneral;
      // mezcla real de los LED del píxel (blanco, ámbar, UV… si los tiene)
      const color = colorLuz(e, p.celda) || new THREE.Color(0, 0, 0);
      const nivel = corte ? 0 : (dim ? dim.n : 1);
      const pico = Math.max(color.r, color.g, color.b);
      const tono = pico > 0 ? color.multiplyScalar(1 / pico) : color;
      const n = nivel * Math.min(1, pico);
      p.haz.poner(tono, n * 0.7);                        // muchos haces juntos: un poco más tenues
      p.led.material.color.copy(tono).multiplyScalar(Math.min(1, n * 1.6));
      suma.add(tono.clone().multiplyScalar(n));
      brillo += n;
    }
    const m = Math.max(suma.r, suma.g, suma.b);
    foco.color.copy(m > 0 ? suma.multiplyScalar(1 / m) : suma);
    foco.intensity = brillo / pixeles.length * 30;
  };
}

/** Equipo sin perfil (canales reservados): sólo el cuerpo, sin luz. */
function armarSinPerfil(g) {
  const base = caja(0.26, 0.12, 0.22); base.position.y = 0.06; g.add(base);
  const cabeza = caja(0.16, 0.16, 0.16); cabeza.position.y = 0.26; g.add(cabeza);
  for (const s of [-1, 1]) { const b = caja(0.03, 0.2, 0.06); b.position.set(s * 0.1, 0.2, 0); g.add(b); }
  return () => {};
}

// Ayudas que usan los modelos de escenario-equipos.js (lectura DMX, estrobo medido, color…)
const ayudas = {
  leer, colorLuz, hzEstrobo, hzEstimado, parpadeo, programaInterno, movimientoAutomatico, motor, signo, fuerzaHumo,
  curva: (e, n) => (e.fisico && e.fisico.curva_dimmer === "cuadratica" ? n * n : n),
  mundo: () => mundo, lugar: () => esc.lugar, modoVista: () => modoVista,
  alturaPantalla: () => (renderer ? renderer.domElement.height : 700) / (2 * Math.tan(THREE.MathUtils.degToRad((camara ? camara.fov : 55) / 2))),
};
const SEPARACION_PISO = 0.6;                         // uplight: delante de la posición (escenario.py)

function armarEquipo(e, k, soportes) {
  const m = esc.montajes[String(e.numero)];
  const s = m && soportes.find((x) => x.id === m.soporte);
  if (!s) return null;
  const g = new THREE.Group();
  g.userData.numero = e.numero;                     // para elegirla tocándola
  const inferior = m.lado === "inferior";
  const giroSoporte = THREE.MathUtils.degToRad(s.giro || 0);
  let local;
  g.rotation.order = "YXZ";
  if (m.lado === "piso") {
    // uplight (pedido 2026-12-18): apoyada en el piso, delante de la posición, de pie;
    // controldmx\apuntar.py (colocacion) repite esta cuenta
    const gp = s.tipo === "torre" ? 0 : THREE.MathUtils.degToRad(m.giro_posicion || 0);
    const dx = s.tipo === "torre" ? 0 : m.desplazamiento, dz = s.tipo === "torre" ? 0 : (m.desplazamiento_z || 0);
    local = new THREE.Vector3(dx + SEPARACION_PISO * Math.sin(gp), 0, dz + SEPARACION_PISO * Math.cos(gp));
    local.applyAxisAngle(new THREE.Vector3(0, 1, 0), giroSoporte);
    g.position.set(s.x + local.x, pisoEn(s.x + local.x, s.z + local.z), s.z + local.z);
    g.rotation.y = giroSoporte + gp + THREE.MathUtils.degToRad(m.giro || 0);
    local = null;
  } else if (s.tipo === "torre") {
    // torre: frente (superior) o dorso (inferior), a la altura de su nivel; la luz va de pie
    local = new THREE.Vector3(0, (m.altura ?? s.altura) - 0.1, (inferior ? -1 : 1) * (LADO_TRUSS / 2 + 0.05));
    g.rotation.y = giroSoporte + THREE.MathUtils.degToRad(m.giro) + (inferior ? Math.PI : 0);
  } else {
    // trípode / pórtico / truss: arriba de la barra o colgada abajo; en L, aros y techo la
    // posición también se corre hacia el público y la luz mira según el tramo (giro_posicion).
    // controldmx\apuntar.py (colocacion) repite esta misma cuenta: si cambia acá, cambiar allá.
    const extra = s.tipo && s.tipo !== "tripode" ? (inferior ? -0.02 : LADO_TRUSS + 0.02) : (inferior ? -0.03 : 0.02);
    local = new THREE.Vector3(m.desplazamiento, s.altura + extra, m.desplazamiento_z || 0);
    g.rotation.y = giroSoporte + THREE.MathUtils.degToRad(m.giro + (m.giro_posicion || 0));
    if (inferior) g.rotation.z = Math.PI;
  }
  if (local) {
    local.applyAxisAngle(new THREE.Vector3(0, 1, 0), giroSoporte);
    g.position.set(s.x + local.x, s.base + local.y, s.z + local.z);
  }
  const cuerpo = new THREE.Group(); g.add(cuerpo);
  let actualizar;
  // Forma en el 3D (2026-12-18): la del perfil o la deducida (controldmx/formas.py, el servidor
  // la manda en el patch; Eq.formaDe es el respaldo). La doble cabeza de dos cubos se dibuja
  // sólo si el perfil lo dice (o es el perfil doble-cabeza-laser); las demás cabezas móviles
  // son clásicas (spot / wash / beam).
  const forma = e.perfil ? Eq.formaDe(e) : "";
  if (forma === "doble_cara") { cuerpo.rotation.x = THREE.MathUtils.degToRad(m.inclinacion || 0); actualizar = armarDobleCara(cuerpo, e, m); }
  else if (forma === "doble_cabeza") { cuerpo.rotation.x = THREE.MathUtils.degToRad(m.inclinacion || 0); actualizar = armarDobleCabeza(cuerpo, e, m); }
  else if ((actualizar = Eq.armarModelo(forma, cuerpo, e, m, ayudas))) {
    // la «inclinación» del montaje inclina todo el cuerpo (cabezas: «Un solo punto» cuenta con esto)
    cuerpo.rotation.x = THREE.MathUtils.degToRad(m.inclinacion || 0);
  }
  else if (e.tipo === "par") { cuerpo.position.y = 0.16; cuerpo.rotation.x = THREE.MathUtils.degToRad(m.inclinacion); actualizar = armarPar(cuerpo, e); }
  else if (e.tipo === "laser") { cuerpo.position.y = 0.06; cuerpo.rotation.x = THREE.MathUtils.degToRad(m.inclinacion); actualizar = armarLaserFijo(cuerpo, e); }
  // cabezas móviles: la «inclinación» del montaje inclina todo el cuerpo (soporte en ángulo);
  // «Un solo punto» (controldmx\apuntar.py, pose_cabeza) cuenta con lo mismo
  else if (e.tipo === "barra") { cuerpo.rotation.x = THREE.MathUtils.degToRad(m.inclinacion); actualizar = armarBarra(cuerpo, e); }
  else actualizar = armarSinPerfil(cuerpo);
  mundo.add(g);
  const rotulo = document.createElement("div");
  rotulo.className = "rotulo-3d";
  rotulo.style.setProperty("--c", COLORES[k % COLORES.length]);
  rotulo.textContent = e.perfil ? e.nombre : `${e.nombre} · sin perfil`;
  $("rotulos-3d").appendChild(rotulo);
  // zona invisible para tocar la luz con el mouse (los cuerpos son chicos)
  const toque = new THREE.Mesh(new THREE.SphereGeometry(0.22, 8, 6), new THREE.MeshBasicMaterial({ visible: false }));
  toque.position.y = 0.15;
  g.add(toque);
  rotulo.classList.toggle("elegida", (C.programador?.seleccion() || []).includes(e.numero));
  // rótulos escalonados en dos alturas: en una barra T las luces quedan muy juntas
  return { g, actualizar, rotulo, numero: e.numero, alturaRotulo: 0.45 + (k % 2) * 0.32 };
}

// ---------------------------------------------------------------- armado

function reconstruir() {
  if (!iniciado || !esc) return;
  if (mundo) {
    escena.remove(mundo);
    // las luces con sombra guardan su mapa en la placa de video: sin dispose() se acumulaban
    mundo.traverse((o) => { if (o.isLight) o.dispose?.(); o.geometry?.dispose();if (o.material && o.material !== metal && o.material !== carcasa && !Eq.MATERIALES_COMPARTIDOS.has(o.material)) o.material.dispose?.(); });
  }
  $("rotulos-3d").innerHTML = "";
  mundo = new THREE.Group();
  escena.add(mundo);
  tripodes = [];
  manijas = [];
  armarLugar();
  const soportes = esc.soportes.map(armarSoporte);
  // objetos del salón: los chicos se agarran como las estructuras; los grandes (pista,
  // público) como los módulos de escenario (primer toque elige, después se arrastran)
  const objetos = Obj.armarObjetos(esc.objetos, { mundo, pisoEn, elegido, marcarElegido, lugar: esc.lugar, patch });
  tripodes.push(...objetos.chicos);
  tarimasObj.push(...objetos.grandes);
  luces = patch.map((e, k) => armarEquipo(e, k, soportes)).filter(Boolean);
  Obj.prepararGobos(luces, patch, leer);
  Obj.aplicarCalidad(renderer, mundo, esc.lugar);
  Sala.alArmar();                                       // techo, piso, reflejo, halos, contornos
}

function iniciar() {
  if (iniciado) return;
  iniciado = true;
  const lienzo = $("lienzo");
  Sala.detectarCalidad();                               // calidad automática según la tarjeta de video
  renderer = new THREE.WebGLRenderer({ antialias: Obj.calidad().antialias, powerPreference: "high-performance" });
  renderer.setPixelRatio(Obj.calidad().pixelRatio);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;
  lienzo.prepend(renderer.domElement);
  escena = new THREE.Scene();
  escena.background = new THREE.Color(MODOS_VISTA[modoVista].fondo);
  camara = new THREE.PerspectiveCamera(55, 1, 0.05, 200);
  controles = new OrbitControls(camara, renderer.domElement);
  controles.enableDamping = true;
  controles.maxPolarAngle = Math.PI * 0.495;
  activarArrastre();
  Sala.iniciar({
    renderer, escena, camara, controles, rayo, lugarRefs,
    esc: () => esc, mundo: () => mundo, luces: () => luces, tripodes: () => tripodes, tarimasObj: () => tarimasObj,
    elegido: () => elegido, buscarElemento, reconstruir, pintarArmado, guardarPronto, ponerCamara, apuntarA,
    apuntando: () => apuntando, punteroA, mostrarPanel, recalcularDesplazamientos, pisoEn, modoVista: () => modoVista,
  });
  window.ControlDMX._3d ={ escena: () => escena, luces: () => luces, camara: () => camara, controles: () => controles, THREE };   // para diagnóstico
  new ResizeObserver(ajustar).observe(lienzo);
  ajustar();
  reconstruir();
  aplicarModoVista();
  ponerCamara(localStorage.getItem("camara-3d") || "publico");
  $("escena-cargando").hidden = true;
  renderer.setAnimationLoop(cuadro);
}

function ajustar() {
  const r = $("lienzo").getBoundingClientRect();
  if (!r.width || !r.height) return;
  renderer.setSize(r.width, r.height, false);
  camara.aspect = r.width / r.height;
  camara.updateProjectionMatrix();
}

/** Vista desde el público encuadrada sobre las estructuras (que entren todas, con aire). */
function encuadrePublico() {
  const { fondo } = esc.lugar;
  const sop = esc.soportes || [];
  if (!sop.length) return [[0, 1.7, fondo / 2 - 0.6], [0, 1.6, -fondo / 4]];
  const xs = sop.map((s) => s.x), zs = sop.map((s) => s.z);
  const mitadBarra = Math.max(...sop.map((s) => (s.barra || 0) / 2));
  const izq = Math.min(...xs) - mitadBarra, der = Math.max(...xs) + mitadBarra;
  const alto = Math.max(...sop.map((s) => s.altura)) + 0.6;
  const cx = (izq + der) / 2, cz = zs.reduce((a, b) => a + b, 0) / zs.length;
  const medioV = THREE.MathUtils.degToRad(camara.fov / 2);
  const medioH = Math.atan(Math.tan(medioV) * (camara.aspect || 1.6));
  const ancho = der - izq + 3;                         // 1,5 m de aire a cada lado (haces y piso)
  const distancia = Math.max(4, ancho / 2 / Math.tan(medioH), alto / Math.tan(medioV) * 0.8);
  const z = Math.min(cz + distancia, fondo / 2 - 0.3);  // nunca atrás de la pared
  // la estructura puede estar arriba de un escenario alto: la cámara mira desde un poco más
  // arriba que el escenario y apunta a la altura de las luces (si no, el frente lo tapa todo)
  const base = Math.max(0, ...sop.map((s) => pisoEn(s.x, s.z)));
  return [[cx, base + 1.7, z], [cx, base + alto * 0.62, cz]];
}

function ponerCamara(cual) {
  const { ancho, fondo } = esc.lugar;
  const vistas = {
    publico: encuadrePublico(),
    planta: [[0, Math.max(ancho, fondo) * 1.05, 0.01], [0, 0, 0]],
    escenario: [[0, 2.6, -fondo / 2 + 0.4], [0, 1.0, fondo / 4]],
  };
  const [p, o] = vistas[cual] || vistas.publico;
  camara.position.set(...p);
  controles.target.set(...o);
  controles.update();
  localStorage.setItem("camara-3d", cual);
  [...$("camaras").children].forEach((b) => b.classList.toggle("activo", b.dataset.c === cual));
}

const proyectado = new THREE.Vector3();
function cuadro() {
  if (!activo) return;
  const t = reloj.getElapsedTime();
  controles.update();
  const r = renderer.domElement.getBoundingClientRect();
  for (const l of luces) {
    l.actualizar(t);
    proyectado.setFromMatrixPosition(l.g.matrixWorld);
    proyectado.y += l.alturaRotulo;
    proyectado.project(camara);
    const visible = proyectado.z < 1 && Math.abs(proyectado.x) < 1.1 && Math.abs(proyectado.y) < 1.1;
    l.rotulo.style.display = visible ? "" : "none";
    if (visible) {
      l.rotulo.style.left = `${(proyectado.x + 1) / 2 * r.width}px`;
      l.rotulo.style.top = `${(1 - proyectado.y) / 2 * r.height}px`;
    }
  }
  Obj.animarObjetos(t);                                // pista, pantalla LED, público
  Sala.dibujar(t);                                     // reflejo del piso, halos y el cuadro
}

// ------------------------------------------------------- panel de armado

let guardarPendiente = null;
function guardarPronto() {
  $("guardado").textContent = "Guardando…";
  clearTimeout(guardarPendiente);
  guardarPendiente = setTimeout(() => {
    C.enviar({ tipo: "escenario_guardar", escenario: esc });
    $("guardado").textContent = "Guardado en el show";
  }, 600);
}

// formas de tarima: valor, nombre y dibujito (SVG 40×28)
const FORMAS = [
  ["rectangular", "Rectangular", "M4 5h32v18H4z"],
  ["trapecio", "Proscenio", "M4 5h32l-6 18H10z"],
  ["semicirculo", "Semicírculo", "M4 5h32a16 18 0 0 1-32 0z"],
  ["redonda", "Redonda", "M20 4a16 10 0 1 0 0.01 0z"],
  ["hexagonal", "Hexágono", "M12 4h16l8 10-8 10H12L4 14z"],
  ["octogonal", "Octógono", "M13 4h14l7 6v8l-7 6H13l-7-6v-8z"],
];

const campo = (rotulo, ruta, valor, paso = 0.1) =>
  `<label class="campo">${rotulo}<input type="number" step="${paso}" value="${valor}" data-ruta="${ruta}"></label>`;
const escapar = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function pintarArmado() {
  const L = esc.lugar, T = esc.tarima;
  const opciones = (sel) => esc.soportes.map((s) =>
    `<option value="${escapar(s.id)}" ${s.id === sel ? "selected" : ""}>${escapar(s.nombre)}</option>`).join("");
  const escgs = C.ultimoEstado?.escenografias || { base: [], guardadas: [] };
  const NOMBRE_TIPO_SOP = { tripode: "Trípode T", torre: "Torre de truss", portico: "Pórtico de truss", ...Obj.NOMBRES_ESTRUCTURAS };
  const montajeActual = C.ultimoEstado?.montajes?.actual;
  $("armado-contenido").innerHTML = `
    <div class="grupo-armado">
      <h3>Montaje del salón</h3>
      <p class="ayuda">Luces, 3D y grupos de cada lugar. En uso: <b>${montajeActual ? escapar(montajeActual) : "sin guardar"}</b>.</p>
      <button class="tecla" type="button" data-abrir-montajes>Montajes…</button>
    </div>
    <div class="grupo-armado">
      <h3>Escenografía</h3>
      <p class="ayuda">Cargá un armado completo; tus luces se reubican solas en los lugares libres.</p>
      <div class="campos">
        <label class="campo">Armado<select id="escg-elegir">
          ${escgs.guardadas.map((n) => `<option value="${escapar(n)}">★ ${escapar(n)}</option>`).join("")}
          ${escgs.base.map((n) => `<option value="${escapar(n)}">${escapar(n)}</option>`).join("")}</select></label>
        <button class="tecla" id="escg-cargar">Cargar</button>
        <label class="campo">Guardar el actual como<input id="escg-nombre" maxlength="40" placeholder="Ej.: Casamiento"></label>
        <button class="tecla" id="escg-guardar">Guardar</button>
      </div>
    </div>
    <div class="grupo-armado">
      <h3>Lugar</h3>
      <div class="campos">
        ${campo("Ancho (m)", "lugar.ancho", L.ancho, 0.5)}${campo("Fondo (m)", "lugar.fondo", L.fondo, 0.5)}
        ${campo("Alto (m)", "lugar.alto", L.alto, 0.1)}
        <label class="campo check"><input type="checkbox" data-ruta="lugar.paredes" ${L.paredes !== false ? "checked" : ""}> Con paredes (destildar = al aire libre)</label>
        <label class="campo check"><input type="checkbox" data-ruta="lugar.techo" ${L.techo !== false ? "checked" : ""} ${L.paredes === false ? "disabled" : ""}> Con techo (las luces pegan en él)</label>
      </div>
    </div>
    <div class="grupo-armado">
      <h3>Escenario</h3>
      <p class="ayuda">Armalo con uno o varios <b>módulos</b> (tarimas) de cualquier forma. En el 3D: tocá un módulo
        para elegirlo y después arrastralo; la bolita lo gira. <kbd>D</kbd> duplica pegado al costado.</p>
      ${modulos().length === 0 && esc.tarimas.length === 0 ? `<p class="ayuda">Sin escenario: las luces van al piso.</p>` : ""}
      ${esc.tarimas.map((t, i) => `
        <div class="item ${t.id === elegido ? "elegido" : ""}" data-soporte="${escapar(t.id)}">
          <b><input class="nombre-item" data-ruta="tarimas.${i}.nombre" value="${escapar(t.nombre || `Módulo ${i + 1}`)}" aria-label="Nombre del módulo"></b>
          <div class="formas-tarima">${FORMAS.map(([v, nombre, icono]) => `
            <button class="forma-tarima ${(t.forma || "rectangular") === v ? "activo" : ""}" data-forma="${v}" data-i="${i}" title="${nombre}">
              <svg viewBox="0 0 40 28" aria-hidden="true"><path d="${icono}"/></svg><span>${nombre}</span></button>`).join("")}
          </div>
          <div class="campos">
            ${campo("Ancho (m)", `tarimas.${i}.ancho`, t.ancho, 0.5)}${campo("Fondo (m)", `tarimas.${i}.fondo`, t.fondo, 0.5)}
            ${campo("Alto (m)", `tarimas.${i}.alto`, t.alto, 0.05)}${campo("Giro (°)", `tarimas.${i}.giro`, t.giro || 0, 5)}
            ${campo("Izq. ↔ der. (m)", `tarimas.${i}.x`, t.x ?? 0, 0.1)}${campo("Fondo ↔ público (m)", `tarimas.${i}.z`, t.z ?? Math.round((-L.fondo / 2 + t.fondo / 2) * 100) / 100, 0.1)}
            <button class="tecla quitar-modulo" data-i="${i}">Quitar</button>
          </div></div>`).join("")}
      <div class="campos">
        <button class="tecla" data-modulo="tarima" title="Tarima de 2 × 1 m">+ Módulo 2×1</button>
        <button class="tecla" data-modulo="grande" title="Escenario de 6 × 3 m">+ Escenario 6×3</button>
      </div>
    </div>
    <div class="grupo-armado">
      <h3>Estructuras</h3>
      <p class="ayuda">En el 3D: <b>tocá</b> una para elegirla y <b>arrastrala</b> para moverla; la <b>bolita del aro</b>
        la gira (de a 15°, con Shift libre). Con una elegida: <kbd>Q</kbd>/<kbd>E</kbd> giran, flechas mueven 10 cm
        (Shift 1 m), <kbd>D</kbd> duplica, <kbd>Supr</kbd> quita, <kbd>Esc</kbd> suelta.</p>
      <div class="campos acomodar">
        <span class="rotulo">Acomodar todas</span>
        <button class="tecla chica" data-acomodar="linea" title="Una al lado de la otra, mirando al público">En línea</button>
        <button class="tecla chica" data-acomodar="arco" title="En arco, mirando al centro">En arco</button>
        <button class="tecla chica" data-acomodar="v" title="En V abierta hacia el público">En V</button>
        <button class="tecla chica" data-acomodar="circulo" title="Alrededor de la pista, mirando al centro">En círculo</button>
        <button class="tecla chica" data-acomodar="publico" title="Sin moverlas, que miren al público">Mirar al público</button>
      </div>
      ${esc.soportes.map((s, i) => `
        <div class="item ${s.id === elegido ? "elegido" : ""}" data-soporte="${escapar(s.id)}"><b><input class="nombre-item" data-ruta="soportes.${i}.nombre" value="${escapar(s.nombre)}" aria-label="Nombre de la estructura"></b>
          <span class="rotulo">${NOMBRE_TIPO_SOP[s.tipo || "tripode"]}</span>
          <div class="campos">
            ${campo("Izq. ↔ der. (m)", `soportes.${i}.x`, s.x)}${campo("Fondo ↔ público (m)", `soportes.${i}.z`, s.z)}
            ${campo("Altura (m)", `soportes.${i}.altura`, s.altura)}${campo("Giro (°)", `soportes.${i}.giro`, s.giro || 0, 5)}
            ${s.tipo === "torre" ? "" : campo(Obj.rotuloBarra(s.tipo) || (s.tipo === "portico" ? "Ancho del pórtico (m)" : "Barra T (m)"), `soportes.${i}.barra`, s.barra)}
            ${campo(s.tipo === "torre" ? "Niveles" : "Posiciones", `soportes.${i}.posiciones`, s.posiciones || 1, 1)}
            ${Obj.camposEstructura(s, i, campo)}
            <button class="tecla quitar-soporte" data-i="${i}" ${Object.values(esc.montajes).some((m) => m.soporte === s.id) ? "disabled title=\"Tiene luces montadas\"" : ""}>Quitar</button>
          </div></div>`).join("")}
      <div class="campos">
        <button class="tecla" data-agregar="tripode">+ Trípode T</button>
        <button class="tecla" data-agregar="torre">+ Torre</button>
        <button class="tecla" data-agregar="portico">+ Pórtico</button>
        <button class="tecla" data-agregar="truss" title="Travesaño de truss apoyado en dos torres o colgado">+ Truss recto</button>
        <button class="tecla" data-agregar="truss_l">+ Truss en L</button>
        <button class="tecla" data-agregar="aro" title="Aro de truss colgado">+ Aro</button>
        <button class="tecla" data-agregar="semiaro" title="Medio aro colgado, con la curva hacia el público">+ Semiaro</button>
        <button class="tecla" data-agregar="techo" title="4 patas y un cuadro de truss arriba, con techo de lona">+ Escenario con techo</button>
      </div>
    </div>
    ${Obj.panelObjetos(esc, elegido, campo, escapar)}
    <div class="grupo-armado">
      <h3>Luces</h3>
      ${patch.map((e, k) => {
        const m = esc.montajes[String(e.numero)];
        if (!m) return "";
        const r = `montajes.${e.numero}`;
        const s = esc.soportes.find((x) => x.id === m.soporte) || { posiciones: 1 };
        const torre = s.tipo === "torre";
        const posiciones = Array.from({ length: s.posiciones || 1 }, (_, p) =>
          `<option value="${p + 1}" ${m.posicion === p + 1 ? "selected" : ""}>${torre ? `Nivel ${p + 1}` : p + 1}</option>`).join("");
        return `
        <div class="item" style="--c:${COLORES[k % COLORES.length]}"><b>${escapar(e.nombre)}</b>
          <div class="campos">
            <label class="campo">Estructura<select data-ruta="${r}.soporte">${opciones(m.soporte)}</select></label>
            <label class="campo">${torre ? "Nivel (1 = abajo)" : "Posición"}<select data-ruta="${r}.posicion" data-numero="1">${posiciones}</select></label>
            <label class="campo">Lado<select data-ruta="${r}.lado">
              <option value="superior" ${m.lado !== "inferior" ? "selected" : ""}>${torre ? "Frente" : "Superior (arriba)"}</option>
              <option value="inferior" ${m.lado === "inferior" ? "selected" : ""}>${torre ? "Dorso" : "Inferior (colgada)"}</option>
              <option value="piso" ${m.lado === "piso" ? "selected" : ""} title="Apoyada en el piso delante de la posición, mirando hacia arriba">En el piso (uplight)</option></select></label>
            ${campo("Giro (°)", `${r}.giro`, m.giro, 5)}${campo("Inclinación (°)", `${r}.inclinacion`, m.inclinacion, 5)}
            ${e.tipo === "cabeza_movil" ? `
            ${campo("Inclinación base (0 techo · 90 horizontal)", `${r}.tilt_base`, m.tilt_base ?? 100, 5)}
            <label class="campo check"><input type="checkbox" data-ruta="${r}.invertir_pan" ${m.invertir_pan ? "checked" : ""}> Invertir pan</label>
            <label class="campo check"><input type="checkbox" data-ruta="${r}.invertir_tilt" ${m.invertir_tilt ? "checked" : ""}> Invertir tilt</label>` : ""}
          </div></div>`;
      }).join("")}
    </div>
    <div class="guardado" id="guardado"></div>`;
  $("armado-contenido").querySelectorAll("[data-ruta]").forEach((el) => el.addEventListener("change", () => {
    const partes = el.dataset.ruta.split(".");
    let o = esc;
    for (const p of partes.slice(0, -1)) o = o[p];
    const ultimo = partes[partes.length - 1];
    o[ultimo] = el.type === "number" || el.dataset.numero ? Number(el.value)
      : el.type === "checkbox" ? el.checked : el.value;
    recalcularDesplazamientos();
    reconstruir();
    guardarPronto();
    if (ultimo === "soporte" || ultimo === "posiciones") pintarArmado();   // cambian las posiciones posibles
  }));
  $("armado-contenido").querySelectorAll(".quitar-soporte").forEach((b) => b.onclick = () => {
    esc.soportes.splice(Number(b.dataset.i), 1);
    reconstruir(); pintarArmado(); guardarPronto();
  });
  $("armado-contenido").querySelectorAll("[data-agregar]").forEach((b) => b.onclick = () => {
    const tipo = b.dataset.agregar;
    let n = esc.soportes.length + 1;
    while (esc.soportes.some((s) => s.id === `${tipo}${n}`)) n++;
    const x = Math.max(-esc.lugar.ancho / 2 + 0.5, Math.min(esc.lugar.ancho / 2 - 0.5, (n % 2 ? -1 : 1) * Math.ceil(n / 2) * 1.6));
    const z = -esc.lugar.fondo / 2 + 2;
    const nuevo = Obj.nuevaEstructura(tipo, n) || (tipo === "torre" ? { nombre: `Torre ${n}`, altura: 3.0, barra: 0, posiciones: 4 }
      : tipo === "portico" ? { nombre: `Pórtico ${n}`, altura: 3.0, barra: 4.0, posiciones: 8 }
      : { nombre: `Trípode ${n}`, altura: 2.0, barra: 1.2, posiciones: 4 });
    // las estructuras grandes de truss arrancan centradas (el aro, sobre la pista)
    const centrada = tipo === "portico" || Obj.TIPOS_TRUSS.includes(tipo);
    const zNueva = tipo === "aro" ? Math.min(esc.lugar.fondo / 2 - 2.5, 1) : tipo === "techo" ? -esc.lugar.fondo / 2 + (nuevo.brazo || 3) / 2 + 0.4 : z;
    nuevo.altura = Math.min(nuevo.altura, esc.lugar.alto - 0.4);
    esc.soportes.push({ id: `${tipo}${n}`, tipo, x: centrada ? 0 : x, z: zNueva, giro: 0, ...nuevo });
    elegido = `${tipo}${n}`;
    reconstruir(); pintarArmado(); guardarPronto();
  });
  $("armado-contenido").querySelectorAll("[data-forma]").forEach((b) => b.onclick = () => {
    const t = esc.tarimas[Number(b.dataset.i)];
    t.forma = b.dataset.forma;
    if (!(t.ancho > 0 && t.fondo > 0 && t.alto > 0)) Object.assign(t, { ancho: 2, fondo: 1, alto: 0.4 });
    reconstruir(); pintarArmado(); guardarPronto();
  });
  $("armado-contenido").querySelectorAll(".quitar-modulo").forEach((b) => b.onclick = () => {
    const [quitado] = esc.tarimas.splice(Number(b.dataset.i), 1);
    if (quitado && quitado.id === elegido) elegido = null;
    reconstruir(); pintarArmado(); guardarPronto();
  });
  $("armado-contenido").querySelectorAll("[data-modulo]").forEach((b) => b.onclick = () => {
    let n = esc.tarimas.length + 1;
    while (buscarElemento(`tarima${n}`)) n++;
    const grande = b.dataset.modulo === "grande";
    const ancho = grande ? 6 : 2, fondo = grande ? 3 : 1;
    // al lado del último módulo (o contra el fondo si es el primero)
    const ultimo = esc.tarimas[esc.tarimas.length - 1];
    const x = ultimo ? Math.min(esc.lugar.ancho / 2 - ancho / 2, (ultimo.x ?? 0) + ultimo.ancho / 2 + ancho / 2) : 0;
    const z = ultimo ? (ultimo.z ?? 0) : -esc.lugar.fondo / 2 + fondo / 2;
    const nuevo = { id: `tarima${n}`, nombre: grande ? `Escenario ${n}` : `Módulo ${n}`, forma: "rectangular",
                    ancho, fondo, alto: ultimo ? ultimo.alto : 0.4, x: Math.round(x * 100) / 100, z: Math.round(z * 100) / 100, giro: 0 };
    esc.tarimas.push(nuevo);
    elegido = nuevo.id;
    reconstruir(); pintarArmado(); guardarPronto();
  });
  $("armado-contenido").querySelectorAll("[data-acomodar]").forEach((b) => b.onclick = () => acomodar(b.dataset.acomodar));
  Obj.enlazarObjetos($("armado-contenido"), esc, (id) => { elegido = id; reconstruir(); pintarArmado(); guardarPronto(); });
  // tocar la ficha de una estructura la elige en el 3D
  $("armado-contenido").querySelectorAll(".item[data-soporte]").forEach((el) => el.addEventListener("pointerdown", (ev) => {
    if (ev.target.closest("input, select, button")) return;
    elegir(el.dataset.soporte);
  }));
  $("escg-cargar").onclick = () => C.enviar({ tipo: "escenografia_aplicar", nombre: $("escg-elegir").value });
  $("escg-guardar").onclick = () => {
    const nombre = $("escg-nombre").value.trim();
    if (!nombre) { $("escg-nombre").focus(); return; }
    C.enviar({ tipo: "escenografia_guardar", nombre });
    $("guardado").textContent = `Armado «${nombre}» guardado`;
  };
}

/** Igual que en el servidor: posiciones repartidas sobre la barra; en torres, por altura. */
function recalcularDesplazamientos() {
  for (const m of Object.values(esc.montajes)) {
    const s = esc.soportes.find((x) => x.id === m.soporte);
    if (!s) continue;
    const n = Math.max(1, s.posiciones || 1);
    m.posicion = Math.min(Math.max(1, m.posicion || 1), n);
    if (s.tipo === "torre") {
      m.desplazamiento = 0;
      m.altura = s.altura * (m.posicion - 0.5) / n + 0.15;
    } else {
      // recto: sobre la barra; L, aros y techo: también corrida hacia el público y con su giro
      [m.desplazamiento, m.desplazamiento_z, m.giro_posicion] = Obj.puntoMontaje(s, m.posicion);
      m.altura = s.altura;
    }
  }
}

// ------------------------------------------------------ arrastrar trípodes

const raton = new THREE.Vector2(), rayo = new THREE.Raycaster();
const pisoPlano = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
let arrastrando = null, pendienteArrastre = false;
let modoArrastre = "mover", agarreDesde = { dx: 0, dz: 0 };

// Mientras se arrastra no se rearma el salón (rearmarlo en cada movimiento del mouse creaba
// luces y sombras nuevas por cuadro y tildaba Chrome): se corren y giran los objetos ya
// dibujados de esa estructura y sus luces; al soltar se rearma una sola vez.
let arrastreVisual = null;
function empezarArrastreVisual(s) {
  const objetos = [];
  mundo.children.forEach((o) => { if (o.userData.soporte === s.id) objetos.push(o); });
  luces.forEach((l) => { if (esc.montajes[String(l.numero)]?.soporte === s.id) objetos.push(l.g); });
  arrastreVisual = {
    x0: s.x, z0: s.z, giro0: s.giro || 0,
    objetos: objetos.map((o) => ({ o, pos: o.position.clone(), giro: o.rotation.y })),
  };
}
function moverArrastreVisual(s) {
  const a = arrastreVisual;
  if (!a) return;
  const d = THREE.MathUtils.degToRad((s.giro || 0) - a.giro0);
  const cos = Math.cos(d), sin = Math.sin(d);
  for (const { o, pos, giro } of a.objetos) {
    const rx = pos.x - a.x0, rz = pos.z - a.z0;
    // giro alrededor del eje vertical de la estructura (mismo sentido que rotation.y)
    o.position.set(a.x0 + rx * cos + rz * sin + (s.x - a.x0), pos.y, a.z0 - rx * sin + rz * cos + (s.z - a.z0));
    o.rotation.y = giro + d;
  }
}

/** Elige una estructura (o ninguna): aro y manija en el 3D, resaltada en el panel. */
function elegir(id) {
  elegido = id;
  reconstruir();
  document.querySelectorAll("#armado-contenido .item[data-soporte]").forEach((el) => {
    const es = el.dataset.soporte === id;
    el.classList.toggle("elegido", es);
    if (es) el.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  mostrarMedida(null);
}

/** Cartelito con la posición y el giro mientras se arrastra. */
function mostrarMedida(s) {
  const caja = $("medida-3d");
  if (!caja) return;
  caja.hidden = !s;
  if (s) caja.textContent = `${s.nombre} · x ${s.x.toFixed(2)} m · z ${s.z.toFixed(2)} m · giro ${Math.round(s.giro || 0)}°`;
}

function punteroA(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  raton.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  rayo.setFromCamera(raton, camara);
}

// «Un solo punto»: tocar el piso o la tarima apunta ahí todas las cabezas elegidas (la cuenta
// la hace el servidor con la posición real de cada luz: controldmx\apuntar.py).
let apuntando = false, tocadoEn = null, marcaPunto = null, textoPunto = "";

function modoPunto(si) {
  apuntando = si;
  $("un-punto").classList.toggle("activo", si);
  if (renderer) renderer.domElement.style.cursor = si ? "crosshair" : "";
  C.avisar(si ? "Un solo punto: tocá el piso o la tarima donde querés que apunten las cabezas elegidas (Esc para salir)" : "");
  if (!si && marcaPunto) marcaPunto.visible = false;
}

/** Las cabezas móviles elegidas en el programador (montadas); sin ninguna elegida, todas. */
function cabezasParaApuntar() {
  const sel = C.programador?.seleccion() || [];
  const cabezas = patch.filter((e) => e.perfil && e.tipo === "cabeza_movil" && esc.montajes[String(e.numero)]);
  const elegidas = cabezas.filter((e) => sel.includes(e.numero));
  return { numeros: (elegidas.length ? elegidas : cabezas).map((e) => e.numero), todas: !elegidas.length };
}

function apuntarA(ev) {
  punteroA(ev);
  const p = new THREE.Vector3();
  const toque = rayo.intersectObjects(tarimasObj, true)[0];
  if (toque) p.copy(toque.point);
  else if (!rayo.ray.intersectPlane(pisoPlano, p)) return;
  const { numeros, todas } = cabezasParaApuntar();
  if (!numeros.length) { C.avisar("No hay cabezas móviles montadas en el escenario"); return; }
  C.enviar({ tipo: "prog_apuntar", numeros, x: Math.round(p.x * 1000) / 1000, y: Math.round(p.y * 1000) / 1000, z: Math.round(p.z * 1000) / 1000 });
  if (!marcaPunto) {
    marcaPunto = new THREE.Mesh(new THREE.RingGeometry(0.12, 0.18, 32), new THREE.MeshBasicMaterial({ color: 0xff3d7f, side: THREE.DoubleSide, depthTest: false }));
    marcaPunto.rotation.x = -Math.PI / 2;
    marcaPunto.renderOrder = 5;
    escena.add(marcaPunto);
  }
  marcaPunto.position.set(p.x, p.y + 0.01, p.z);
  marcaPunto.visible = true;
  textoPunto = `${todas ? "Todas las cabezas" : `${numeros.length === 1 ? "La cabeza elegida" : `Las ${numeros.length} cabezas elegidas`}`} al punto x ${p.x.toFixed(2)} · z ${p.z.toFixed(2)} m (altura ${p.y.toFixed(2)} m)`;
  C.avisar(textoPunto);
}

// Respuesta del servidor: a cuántos metros del punto pasa cada haz (redondeo DMX y, en la
// doble cabeza con ejes inclinados, lo que la geometría no deja). Se suma al aviso.
window.addEventListener("dmx-apuntado", (ev) => {
  const m = ev.detail;
  const errores = Object.values(m.errores || {}).flatMap((e) => Object.values(e));
  const peor = errores.length ? Math.max(...errores) : 0;
  const cm = (x) => `${Math.max(1, Math.round(x * 100))} cm`;
  const resto = m.avisos && m.avisos.length ? m.avisos.join(" · ")
    : errores.length ? `todos los haces pasan a menos de ${cm(peor)} del punto` : "";
  C.avisar([textoPunto, resto].filter(Boolean).join(" · "));
});

$("un-punto").onclick = () => modoPunto(!apuntando);
document.addEventListener("keydown", (ev) => { if (apuntando && ev.key === "Escape") modoPunto(false); });

/** Haces, resplandores y partículas (todo lo que se suma con luz): no se tocan con el mouse. */
const esHaz = (o) => !!o.material && (o.material.blending === THREE.AdditiveBlending || o.isPoints || o.isSprite);

function activarArrastre() {
  const lienzo = renderer.domElement;
  // con «Un solo punto»: un toque (sin arrastrar) apunta; arrastrar sigue girando la cámara
  lienzo.addEventListener("pointerup", (ev) => {
    if (!apuntando || !tocadoEn) return;
    if (Math.hypot(ev.clientX - tocadoEn.x, ev.clientY - tocadoEn.y) < 6) apuntarA(ev);
    tocadoEn = null;
  });
  lienzo.addEventListener("pointerdown", (ev) => {
    if (apuntando) { tocadoEn = { x: ev.clientX, y: ev.clientY }; return; }
    if (document.body.classList.contains("solo-3d")) return;
    punteroA(ev);
    // la manija de giro manda sobre las luces (si no, el haz de una luz que pasa por encima
    // se quedaba con el toque); los haces tampoco cuentan como «tocar la luz»
    const manijaPrimero = rayo.intersectObjects(manijas, false)[0];
    const luz = manijaPrimero ? null
      : rayo.intersectObjects(luces.map((l) => l.g), true).find((t) => !esHaz(t.object));
    if (luz) {
      let g = luz.object;
      while (g && g.userData.numero === undefined) g = g.parent;
      if (g && C.programador) {
        C.programador.seleccionar(g.userData.numero, ev.shiftKey || ev.ctrlKey);
        mostrarPanel("programar");
        return;
      }
    }
    // la manija de giro de la estructura elegida
    const manija = rayo.intersectObjects(manijas, false)[0];
    if (manija) {
      arrastrando = buscarElemento(manija.object.userData.manija);
      modoArrastre = "girar";
    } else {
      const toqueEstructura = rayo.intersectObjects(tripodes, true)[0];
      const toque = toqueEstructura || rayo.intersectObjects(tarimasObj, true)[0];
      if (!toque) return;
      let g = toque.object;
      while (g && !g.userData.soporte) g = g.parent;
      if (!g) return;
      // un módulo de escenario ocupa mucho piso: el primer toque sólo lo elige (así arrastrar
      // sobre el escenario sigue girando la cámara); ya elegido, se arrastra
      if (!toqueEstructura && elegido !== g.userData.soporte) { elegir(g.userData.soporte); return; }
      arrastrando = buscarElemento(g.userData.soporte);
      modoArrastre = "mover";
      // agarrarla de donde se tocó (no saltar el centro al puntero)
      const p = new THREE.Vector3();
      agarreDesde = rayo.ray.intersectPlane(pisoPlano, p) ? { dx: arrastrando.x - p.x, dz: arrastrando.z - p.z } : { dx: 0, dz: 0 };
      if (elegido !== arrastrando.id) { elegir(arrastrando.id); }
    }
    empezarArrastreVisual(arrastrando);
    controles.enabled = false;
    lienzo.setPointerCapture(ev.pointerId);
    lienzo.style.cursor = modoArrastre === "girar" ? "alias" : "grabbing";
  });
  lienzo.addEventListener("pointermove", (ev) => {
    punteroA(ev);
    if (!arrastrando) {
      lienzo.style.cursor = apuntando ? "crosshair" : rayo.intersectObjects(manijas, false).length ? "alias"
        : rayo.intersectObjects(tripodes, true).length ? "grab"
        : (elegido && rayo.intersectObjects(tarimasObj.filter((g) => g.userData.soporte === elegido), true).length) ? "grab" : "";
      return;
    }
    const p = new THREE.Vector3();
    if (!rayo.ray.intersectPlane(pisoPlano, p)) return;
    if (modoArrastre === "girar") {
      // giro = hacia dónde queda el puntero visto desde la estructura (0 = mira al público)
      let grados = THREE.MathUtils.radToDeg(Math.atan2(p.x - arrastrando.x, p.z - arrastrando.z));
      if (!ev.shiftKey) grados = Math.round(grados / 15) * 15;          // de a 15°; Shift = libre
      arrastrando.giro = Math.round(((grados + 540) % 360) - 180);
    } else {
      const { ancho, fondo } = esc.lugar;
      const paso = ev.shiftKey ? 100 : 20;                             // 5 cm; Shift = 1 cm
      arrastrando.x = Math.round(Math.max(-ancho / 2 + 0.3, Math.min(ancho / 2 - 0.3, p.x + agarreDesde.dx)) * paso) / paso;
      arrastrando.z = Math.round(Math.max(-fondo / 2 + 0.3, Math.min(fondo / 2 - 0.3, p.z + agarreDesde.dz)) * paso) / paso;
      Sala.imantar(arrastrando, ev.altKey);            // pegarse a los otros (Alt = libre)
    }
    mostrarMedida(arrastrando);
    if (!pendienteArrastre) {
      pendienteArrastre = true;
      const s = arrastrando;
      requestAnimationFrame(() => { pendienteArrastre = false; moverArrastreVisual(s); });
    }
  });
  const soltar = () => {
    if (!arrastrando) return;
    arrastrando = null;
    arrastreVisual = null;
    reconstruir();                                   // una sola vez, con la altura del piso exacta
    Sala.soltarArrastre();
    controles.enabled = true;
    renderer.domElement.style.cursor = "";
    mostrarMedida(null);
    pintarArmado();
    guardarPronto();
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
}

// Teclado con una estructura elegida: Q/E giran 15°, flechas mueven 10 cm (Shift = 1 m),
// D duplica, Supr la quita (si no tiene luces), Esc la suelta.
document.addEventListener("keydown", (ev) => {
  if (!activo || !elegido || !esc || ev.ctrlKey || ev.altKey || ev.metaKey) return;
  if (/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) return;
  const s = buscarElemento(elegido);
  if (!s) return;
  const esModulo = esc.tarimas.includes(s);
  const lista = esModulo ? esc.tarimas : (esc.objetos || []).includes(s) ? esc.objetos : esc.soportes;
  const { ancho, fondo } = esc.lugar;
  const paso = ev.shiftKey ? 1 : 0.1;
  const limitar = () => {
    s.x = Math.round(Math.max(-ancho / 2 + 0.3, Math.min(ancho / 2 - 0.3, s.x)) * 100) / 100;
    s.z = Math.round(Math.max(-fondo / 2 + 0.3, Math.min(fondo / 2 - 0.3, s.z)) * 100) / 100;
  };
  const tecla = ev.key.toLowerCase();
  let cambio = true;
  if (tecla === "q" || tecla === "e") s.giro = ((Math.round((s.giro || 0) + (tecla === "e" ? 15 : -15)) + 540) % 360) - 180;
  else if (ev.key === "ArrowLeft") s.x -= paso;
  else if (ev.key === "ArrowRight") s.x += paso;
  else if (ev.key === "ArrowUp") s.z -= paso;        // hacia el fondo
  else if (ev.key === "ArrowDown") s.z += paso;      // hacia el público
  else if (tecla === "d") {
    const prefijo = esModulo ? "tarima" : (s.tipo || "tripode");
    let n = lista.length + 1;
    while (buscarElemento(`${prefijo}${n}`)) n++;
    // los módulos se duplican pegados al costado (como tarimas que se juntan)
    const corrimiento = esModulo ? s.ancho : lista === esc.objetos ? Math.max(1.2, (s.ancho || 1.6) + 1) : 1.2;
    const copia = { ...structuredClone(s), id: `${prefijo}${n}`, nombre: esModulo ? `Módulo ${n}` : `${s.nombre} (copia)`, x: s.x + corrimiento };
    lista.push(copia);
    elegido = copia.id;
  } else if (ev.key === "Delete") {
    if (!esModulo && Object.values(esc.montajes).some((m) => m.soporte === s.id)) { C.avisar(`«${s.nombre}» tiene luces montadas: pasalas a otra estructura antes de quitarla`); return; }
    lista.splice(lista.indexOf(s), 1);
    elegido = null;
  } else if (ev.key === "Escape") { elegir(null); return; }
  else cambio = false;
  if (!cambio) return;
  ev.preventDefault();
  limitar();
  reconstruir(); pintarArmado(); guardarPronto();
});

/**
 * Acomodar todas las estructuras de un toque (pedido 2026-12-18: armar escenarios que no
 * sean cuadrados). Todas quedan mirando hacia el público o hacia el centro de la figura.
 */
function acomodar(como) {
  const sop = esc.soportes;
  const n = sop.length;
  if (!n) return;
  const { ancho, fondo } = esc.lugar;
  const separacion = Math.max(1.6, ...sop.map((s) => (s.barra || 0.6) + 0.8));
  const zMedia = sop.reduce((a, s) => a + s.z, 0) / n;
  const publico = { x: 0, z: fondo / 2 - 1 };            // dónde está la gente (adelante, al centro)
  const mirarA = (s, x, z) => { s.giro = Math.round(THREE.MathUtils.radToDeg(Math.atan2(x - s.x, z - s.z))); };
  // orden de izquierda a derecha, para no cruzarlas
  const orden = [...sop].sort((a, b) => a.x - b.x);
  orden.forEach((s, i) => {
    const k = i - (n - 1) / 2;                           // −…0…+ desde el centro
    if (como === "linea") { s.x = k * separacion; s.z = zMedia; s.giro = 0; }
    else if (como === "arco") {
      const radio = Math.max(4, (n * separacion) / 2);
      const ang = n > 1 ? (k / ((n - 1) / 2)) * Math.min(Math.PI / 3, (n * separacion) / radio / 2) : 0;
      s.x = Math.sin(ang) * radio; s.z = zMedia + (1 - Math.cos(ang)) * radio;
      mirarA(s, 0, zMedia + radio);                      // al centro del arco
    } else if (como === "v") {
      const lado = Math.sign(k) || 0, paso = Math.abs(k);
      s.x = lado * paso * separacion * 0.85; s.z = zMedia + paso * separacion * 0.6;
      s.giro = -lado * 25;
    } else if (como === "circulo") {
      const radio = Math.max(2.2, (n * separacion) / (2 * Math.PI));
      const ang = (i / n) * Math.PI * 2;
      s.x = Math.sin(ang) * radio; s.z = Math.cos(ang) * radio;
      mirarA(s, 0, 0);                                   // todas al centro (pista)
    } else if (como === "publico") {
      mirarA(s, publico.x, publico.z);
    }
    s.x = Math.round(Math.max(-ancho / 2 + 0.3, Math.min(ancho / 2 - 0.3, s.x)) * 100) / 100;
    s.z = Math.round(Math.max(-fondo / 2 + 0.3, Math.min(fondo / 2 - 0.3, s.z)) * 100) / 100;
    s.giro = ((Math.round(s.giro) + 540) % 360) - 180;
  });
  reconstruir(); pintarArmado(); guardarPronto();
}

// ----------------------------------------------------------------- eventos

function recibirEstado(m) {
  if (!m.escenario) return;
  // los canales, tramos (con su velocidad medida) y medidas del tipo de luz también cuentan:
  // si se edita el tipo en Biblioteca, el 3D se rearma
  const nueva = JSON.stringify([m.escenario, m.escenografias, m.montajes?.actual,
    m.patch.map((e) => [e.numero, e.nombre, e.direccion, e.universo, e.perfil, e.modo, e.canales, e.rangos, e.fisico])]);
  if (nueva === firma) return;
  firma = nueva;
  esc = structuredClone(m.escenario);
  patch = m.patch;
  $("humo").value = esc.humo;
  pintarArmado();
  if (activo) { iniciar(); reconstruir(); }
}
window.addEventListener("dmx-estado", (ev) => recibirEstado(ev.detail));
// si el servidor rechaza un cambio (p. ej. dos luces en el mismo lugar), volver a lo guardado
window.addEventListener("dmx-error", () => {
  if (!C.ultimoEstado || !$("guardado")) return;
  firma = "";
  recibirEstado(C.ultimoEstado);
  $("guardado").textContent = "No se guardó: mirá el aviso arriba";
});

window.addEventListener("dmx-vista", (ev) => {
  activo = ev.detail === "escenario";
  if (activo && esc) { iniciar(); ajustar(); }
});

// panel lateral: programar luces o armar el lugar
function mostrarPanel(cual) {
  localStorage.setItem("panel-3d", cual);
  $("prog-3d").hidden = cual !== "programar";
  $("armado-contenido").hidden = cual !== "armar";
  [...$("panel-3d").children].forEach((b) => b.classList.toggle("activo", b.dataset.p === cual));
}
[...$("panel-3d").children].forEach((b) => b.onclick = () => mostrarPanel(b.dataset.p));
mostrarPanel(localStorage.getItem("panel-3d") || "programar");
window.addEventListener("dmx-seleccion", (ev) => {
  for (const l of luces) l.rotulo.classList.toggle("elegida", ev.detail.includes(l.numero));
});

$("humo").addEventListener("input", () => { if (esc) { esc.humo = Number($("humo").value); guardarPronto(); } });
[...$("camaras").children].forEach((b) => b.onclick = () => ponerCamara(b.dataset.c));
document.querySelectorAll("#modo-3d [data-modo]").forEach((b) => b.onclick = () => {
  modoVista = b.dataset.modo;
  localStorage.setItem("modo-3d", modoVista);
  aplicarModoVista();
});
aplicarModoVista();                                     // marca el botón aunque el 3D no esté abierto
// calidad (2026-12-18): sombras, segmentos, rayos del láser y resolución; se rearma al toque
document.querySelectorAll("#calidad-3d [data-calidad]").forEach((b) => b.onclick = () => {
  Obj.ponerCalidad(b.dataset.calidad);
  if (!iniciado) return;
  reconstruir();
  if (renderer.getContextAttributes().antialias !== Obj.calidad().antialias) {
    C.avisar?.("Calidad cambiada; el suavizado de bordes se aplica la próxima vez que abras la consola");
  }
});
$("ventana-3d").onclick = () => Sala.abrirVentana();

activo = C.estado.vista === "escenario";
if (C.ultimoEstado) recibirEstado(C.ultimoEstado);
