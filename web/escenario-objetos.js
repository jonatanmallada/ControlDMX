// Escenario 3D de ControlDMX: estructuras de truss nuevas, objetos del salón, gobos
// proyectados y calidad gráfica (pedido del usuario 2026-12-18: «mejorar el escenario 3D»).
//
// Va aparte de escenario.js para no mezclarlo con el dibujo de las luces: escenario.js llama
// a estas funciones desde armarSoporte, reconstruir, el panel de armado y el cuadro animado.
// Mismas coordenadas: metros, x a la derecha (vista desde el público), y arriba, z al público.

import * as THREE from "three";

const C = window.ControlDMX;
const rad = THREE.MathUtils.degToRad;

// ------------------------------------------------------------------ calidad

// Calidad del 3D (pedido 2026-12-18: notebooks lentas). «Básica» saca las sombras, baja la
// resolución y los segmentos; «Alta» los sube. El suavizado de bordes (antialias) se elige al
// crear el dibujo: cambia la próxima vez que se abre la consola.
// «Ultra» (2026-12-18, para tarjetas de video potentes): más focos con sombra, mapas de sombra
// más finos y suaves; el resplandor y el reflejo del piso los maneja escenario-sala.js.
const CALIDADES = {
  basica: { pixelRatio: 1, antialias: false, sombras: false, rayosLaser: 32, segmentos: 20, curva: 40,
            focosSombra: 0, mapaSombra: 512 },
  alta: { pixelRatio: Math.min(1.5, window.devicePixelRatio || 1), antialias: true, sombras: true,
          rayosLaser: 64, segmentos: 40, curva: 96, focosSombra: 4, mapaSombra: 512 },
  ultra: { pixelRatio: Math.min(2, window.devicePixelRatio || 1), antialias: true, sombras: true,
           rayosLaser: 96, segmentos: 48, curva: 128, focosSombra: 8, mapaSombra: 1024 },
};
export const NIVELES = ["basica", "alta", "ultra"];
let nivel = CALIDADES[localStorage.getItem("calidad-3d")] ? localStorage.getItem("calidad-3d") : "alta";
export const nivelCalidad = () => nivel;
export const calidad = () => CALIDADES[nivel];
export function ponerCalidad(n) {
  nivel = CALIDADES[n] ? n : "alta";
  localStorage.setItem("calidad-3d", nivel);
  document.querySelectorAll("#calidad-3d [data-calidad]").forEach((b) => b.classList.toggle("activo", b.dataset.calidad === nivel));
}
ponerCalidad(nivel);                                    // marca el botón aunque el 3D no esté abierto

let sombrasAntes = null;
let conSombra = [];                                     // luces con sombra del armado anterior (para liberarlas)
// cada foco con sombra es un dibujo más por cuadro: Alta 4, Ultra 8 (calidad().focosSombra)

/**
 * Después de cada armado: resolución, sombras de la sala y de algunos focos, y qué objetos
 * proyectan y reciben sombra. Los focos con gobo siempre llevan sombra (Three.js sólo
 * proyecta la textura del gobo si el foco tiene sombra).
 */
export function aplicarCalidad(renderer, mundo, lugar) {
  const q = calidad();
  if (renderer.getPixelRatio() !== q.pixelRatio) renderer.setPixelRatio(q.pixelRatio);
  for (const l of conSombra) l.shadow?.dispose?.();
  conSombra = [];
  let gobos = 0, focos = 0;
  mundo.traverse((o) => {
    if (o.isSpotLight) {
      if (o.userData.gobo) { gobos++; conSombra.push(o); return; }
      o.castShadow = q.sombras && focos < q.focosSombra && !o.userData.sinSombra;
      if (o.castShadow) {
        focos++; o.shadow.mapSize.set(q.mapaSombra, q.mapaSombra); o.shadow.bias = -0.0004;
        o.shadow.radius = nivel === "ultra" ? 3 : 1;               // borde de la sombra más suave
        conSombra.push(o);
      }
    } else if (o.isDirectionalLight) {
      o.castShadow = q.sombras;
      if (q.sombras) {
        const m = Math.max(lugar.ancho, lugar.fondo) / 2 + 2;
        Object.assign(o.shadow.camera, { left: -m, right: m, top: m, bottom: -m, near: 0.5, far: lugar.alto * 4 + lugar.fondo * 2 });
        o.shadow.camera.updateProjectionMatrix();
        o.shadow.mapSize.set(q.mapaSombra * 2, q.mapaSombra * 2);
        o.shadow.bias = -0.0005;
        conSombra.push(o);
      }
    }
  });
  const sombras = q.sombras || gobos > 0;
  renderer.shadowMap.enabled = sombras;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const cambio = sombras !== sombrasAntes;
  sombrasAntes = sombras;
  mundo.traverse((o) => {
    if (!o.isMesh) return;
    const m = o.material;
    const opaco = m && m.visible !== false && !m.transparent && !m.isMeshBasicMaterial && !m.isShaderMaterial;
    o.castShadow = sombras && opaco && !o.userData.sinSombra;
    o.receiveShadow = sombras && opaco;
    if (cambio && m) m.needsUpdate = true;                 // prender o apagar sombras cambia los sombreadores
  });
}

// ------------------------------------------------------------ estructuras

export const TIPOS_TRUSS = ["truss", "truss_l", "aro", "semiaro", "techo"];
export const NOMBRES_ESTRUCTURAS = {
  truss: "Truss recto", truss_l: "Truss en L", aro: "Aro de truss", semiaro: "Semiaro de truss",
  techo: "Escenario de truss con techo",
};

/** Estructura nueva con medidas típicas (la ubica escenario.js). */
export function nuevaEstructura(tipo, n) {
  const base = {
    truss: { nombre: `Truss ${n}`, altura: 3.2, barra: 6, posiciones: 6, patas: true },
    truss_l: { nombre: `Truss en L ${n}`, altura: 3.2, barra: 4, brazo: 2.5, posiciones: 8 },
    aro: { nombre: `Aro ${n}`, altura: 3.6, barra: 4, posiciones: 8, mirar: "adentro" },
    semiaro: { nombre: `Semiaro ${n}`, altura: 3.4, barra: 5, posiciones: 7, mirar: "afuera" },
    techo: { nombre: `Techo de truss ${n}`, altura: 3.4, barra: 6.4, brazo: 3.4, posiciones: 10 },
  }[tipo];
  return base ? { ...base } : null;
}

/** Igual que punto_montaje en controldmx/escenario.py: [x, z, giro] de la posición 1…N. */
export function puntoMontaje(s, posicion) {
  const n = Math.max(1, s.posiciones || 1), barra = Number(s.barra) || 0;
  const r3 = (v) => Math.round(v * 1000) / 1000;
  if (s.tipo === "torre") return [0, 0, 0];
  if (s.tipo === "aro" || s.tipo === "semiaro") {
    const ang = s.tipo === "aro" ? Math.PI + 2 * Math.PI * (posicion - 0.5) / n : -Math.PI / 2 + Math.PI * (posicion - 0.5) / n;
    let giro = THREE.MathUtils.radToDeg(ang) + (s.mirar === "adentro" ? 180 : 0);
    giro = ((giro + 540) % 360) - 180;
    return [r3(barra / 2 * Math.sin(ang)), r3(barra / 2 * Math.cos(ang)), Math.round(giro * 10) / 10];
  }
  if (s.tipo === "truss_l" || s.tipo === "techo") {
    const brazo = Number(s.brazo) || 0, a = barra / 2;
    const tramos = s.tipo === "techo"
      ? [[[-a, -brazo / 2], [-a, brazo / 2], 90], [[-a, brazo / 2], [a, brazo / 2], 0], [[a, brazo / 2], [a, -brazo / 2], -90]]
      : [[[-a, 0], [a, 0], 0], [[a, 0], [a, brazo], -90]];
    const largos = tramos.map(([p, q]) => Math.hypot(q[0] - p[0], q[1] - p[1]));
    const total = largos.reduce((x, y) => x + y, 0);
    if (total <= 0) return [0, 0, 0];
    let d = total * (posicion - 0.5) / n;
    for (let i = 0; i < tramos.length; i++) {
      const [p, q, giro] = tramos[i];
      if (d <= largos[i] || i === tramos.length - 1) {
        const f = largos[i] ? Math.min(1, d / largos[i]) : 0;
        return [r3(p[0] + (q[0] - p[0]) * f), r3(p[1] + (q[1] - p[1]) * f), giro];
      }
      d -= largos[i];
    }
  }
  if (n === 1 || barra <= 0) return [0, 0, 0];
  return [r3(-barra / 2 + barra * (posicion - 0.5) / n), 0, 0];
}

/** Rótulo del campo «barra» según el tipo. */
export const rotuloBarra = (tipo) => ({ truss: "Largo (m)", truss_l: "Largo del tramo principal (m)", aro: "Diámetro (m)",
  semiaro: "Diámetro (m)", techo: "Ancho (m)" }[tipo]);

/** Campos propios de las estructuras nuevas, para el panel de armado. */
export function camposEstructura(s, i, campo) {
  const r = `soportes.${i}`;
  if (s.tipo === "truss_l") return campo("Brazo hacia el público (m)", `${r}.brazo`, s.brazo ?? 2, 0.5);
  if (s.tipo === "techo") {
    const cub = s.cubierta || "dos_aguas";
    return campo("Fondo (m)", `${r}.brazo`, s.brazo ?? 3, 0.5) +
      `<label class="campo">Techo<select data-ruta="${r}.cubierta">${[["dos_aguas", "A dos aguas"], ["plano", "Plano"],
        ["arco", "De arco"], ["sin", "Sin techo"]].map(([v, n]) => `<option value="${v}" ${cub === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>`;
  }
  if (s.tipo === "aro" || s.tipo === "semiaro") {
    return `<label class="campo">Las luces miran<select data-ruta="${r}.mirar">
      <option value="afuera" ${s.mirar !== "adentro" ? "selected" : ""}>Hacia afuera</option>
      <option value="adentro" ${s.mirar === "adentro" ? "selected" : ""}>Hacia adentro (al centro)</option></select></label>`;
  }
  if (s.tipo === "truss") {
    return `<label class="campo check"><input type="checkbox" data-ruta="${r}.patas" ${s.patas ? "checked" : ""}> Apoyado en dos torres (destildar = colgado)</label>`;
  }
  return "";
}

/** Tramo de truss recto de «a» a «b» (puntos [x, z] del plano) a la altura «y» de su centro. */
function tramo(ayuda, a, b, y) {
  const dx = b[0] - a[0], dz = b[1] - a[1], largo = Math.hypot(dx, dz);
  const g = new THREE.Group();
  g.add(ayuda.truss(largo, "x"));
  g.position.set((a[0] + b[0]) / 2, y, (a[1] + b[1]) / 2);
  g.rotation.y = Math.atan2(-dz, dx);
  return g;
}

/** Cubo de esquina (donde se juntan dos tramos de truss). */
function esquina(ayuda, x, y, z) {
  const c = new THREE.Mesh(new THREE.BoxGeometry(ayuda.LADO + 0.03, ayuda.LADO + 0.03, ayuda.LADO + 0.03), ayuda.metal);
  c.position.set(x, y, z);
  return c;
}

/** Cadenas o eslingas desde el truss hasta el techo del lugar (al aire libre: un tramo corto). */
function colgar(g, puntos, desde, hasta) {
  const p = [];
  for (const [x, z] of puntos) p.push(x, desde, z, x, hasta, z);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
  g.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x3a3d44 })));
  // motor de cadena (caja chica) arriba de cada punto
  for (const [x, z] of puntos) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.22, 0.16), new THREE.MeshStandardMaterial({ color: 0x1d1f24, roughness: 0.6 }));
    m.position.set(x, hasta - 0.11, z);
    g.add(m);
  }
}

/** Aro (o medio aro) de truss: 4 caños curvos y diagonales en zigzag. */
function aroDeTruss(ayuda, r, arco, y, segmentos) {
  const g = new THREE.Group();
  const m = ayuda.LADO / 2;
  for (const [dr, dy] of [[-m, -m], [m, -m], [-m, m], [m, m]]) {
    const geo = new THREE.TorusGeometry(r + dr, 0.016, 6, segmentos, arco);
    geo.rotateX(Math.PI / 2);                        // acostado; el arco va de +x hacia el público (z+)
    const c = new THREE.Mesh(geo, ayuda.metal);
    c.position.y = y + dy;
    g.add(c);
  }
  // diagonales: en cada cara, de un caño al otro alternando
  const pasos = Math.max(4, Math.round(r * arco / ayuda.LADO));
  const caras = [[[-m, -m], [m, -m]], [[m, -m], [m, m]], [[m, m], [-m, m]], [[-m, m], [-m, -m]]];
  const p = [];
  const punto = ([dr, dy], a) => [(r + dr) * Math.cos(a), y + dy, (r + dr) * Math.sin(a)];
  for (const [c1, c2] of caras) {
    for (let i = 0; i < pasos; i++) {
      const a1 = arco * i / pasos, a2 = arco * (i + 1) / pasos;
      p.push(...(i % 2 ? [...punto(c2, a1), ...punto(c1, a2)] : [...punto(c1, a1), ...punto(c2, a2)]));
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
  g.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x6a707c })));
  return g;
}

/**
 * Dibuja una estructura nueva en el grupo «g» (ya ubicado y girado por escenario.js).
 * ayuda = { truss, marcaPosicion, metal, LADO, lugar }.
 */
export function armarEstructura(s, g, ayuda) {
  const L = ayuda.LADO, y = s.altura + L / 2, arriba = s.altura + L;
  const barra = s.barra || 4, a = barra / 2;
  // colgado de qué: con techo, cadenas hasta el techo del lugar; al aire libre no se dibujan
  // (quedaban motores flotando en el aire; ahí lo cuelga una grúa o una estructura que no se ve)
  const techoLugar = ayuda.lugar.paredes !== false ? ayuda.lugar.alto : 0;
  const placa = (x, z) => { const p = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.02, 0.6), ayuda.metal); p.position.set(x, 0.01, z); return p; };
  const pata = (x, z) => { const t = ayuda.truss(s.altura); t.position.set(x, 0, z); g.add(t, placa(x, z)); };
  let agarre;
  if (s.tipo === "truss") {
    g.add(tramo(ayuda, [-a, 0], [a, 0], y));
    if (s.patas) {
      // torres con su manga (sleeve block) arriba, donde apoya el travesaño
      for (const x of [-a, a]) { pata(x, 0); g.add(esquina(ayuda, x, y, 0)); }
    } else if (techoLugar > arriba + 0.1) colgar(g, [[-a * 0.7, 0], [a * 0.7, 0]], arriba, techoLugar);
    agarre = new THREE.BoxGeometry(barra + 0.4, s.patas ? s.altura + L : L + 0.5, 0.6);
  } else if (s.tipo === "truss_l") {
    const brazo = s.brazo || 2;
    g.add(tramo(ayuda, [-a, 0], [a, 0], y), tramo(ayuda, [a, 0], [a, brazo], y), esquina(ayuda, a, y, 0));
    if (techoLugar > arriba + 0.1) colgar(g, [[-a * 0.8, 0], [a, 0], [a, brazo * 0.9]], arriba, techoLugar);
    agarre = new THREE.BoxGeometry(barra + 0.4, L + 0.5, 0.6);
    const brazoAgarre = new THREE.Mesh(new THREE.BoxGeometry(0.6, L + 0.5, brazo), new THREE.MeshBasicMaterial({ visible: false }));
    brazoAgarre.position.set(a, y, brazo / 2);
    g.add(brazoAgarre);
  } else if (s.tipo === "aro" || s.tipo === "semiaro") {
    const r = a, completo = s.tipo === "aro";
    g.add(aroDeTruss(ayuda, r, completo ? Math.PI * 2 : Math.PI, y, calidad().curva));
    const puntos = completo ? [0, 1, 2, 3].map((k) => [r * Math.cos(k * Math.PI / 2 + Math.PI / 4), r * Math.sin(k * Math.PI / 2 + Math.PI / 4)])
      : [[-r, 0], [0, r], [r, 0]];
    if (techoLugar > arriba + 0.1) colgar(g, puntos, arriba, techoLugar);
    if (!completo) g.add(esquina(ayuda, -r, y, 0), esquina(ayuda, r, y, 0));
    // el medio aro ocupa la mitad de adelante (en el cilindro, x = sen θ y z = cos θ)
    agarre = new THREE.CylinderGeometry(r + 0.3, r + 0.3, L + 0.5, 24, 1, false, completo ? 0 : -Math.PI / 2, completo ? Math.PI * 2 : Math.PI);
  } else if (s.tipo === "techo") {
    const f = (s.brazo || 3) / 2;
    const esquinas = [[-a, -f], [a, -f], [a, f], [-a, f]];
    for (const [x, z] of esquinas) { pata(x, z); g.add(esquina(ayuda, x, y, z)); }
    for (let i = 0; i < 4; i++) g.add(tramo(ayuda, esquinas[i], esquinas[(i + 1) % 4], y));
    // techo (2026-12-18): lona a dos aguas, plano, de arco o sin techo (s.cubierta)
    const cubierta = s.cubierta || "dos_aguas";
    const lonaMat = new THREE.MeshStandardMaterial({ color: 0x24262b, roughness: 0.92, side: THREE.DoubleSide });
    if (cubierta === "dos_aguas") {
      // la cumbrera va de izquierda a derecha
      const cumbre = arriba + Math.min(1.2, f * 0.45);
      const lona = new THREE.BufferGeometry();
      const v = [-a - 0.15, arriba, -f - 0.15, a + 0.15, arriba, -f - 0.15, a + 0.15, cumbre, 0, -a - 0.15, cumbre, 0,
                 -a - 0.15, arriba, f + 0.15, a + 0.15, arriba, f + 0.15];
      lona.setAttribute("position", new THREE.Float32BufferAttribute(v, 3));
      lona.setIndex([0, 2, 1, 0, 3, 2, 4, 5, 2, 4, 2, 3]);
      lona.computeVertexNormals();
      g.add(new THREE.Mesh(lona, lonaMat));
      // cumbrera de truss y cabriadas en las puntas (el techo es de truss, no sólo lona)
      g.add(tramo(ayuda, [-a, 0], [a, 0], cumbre - L / 2 - 0.02));
      for (const x of [-a, a]) for (const lado of [-1, 1]) {
        const largo = Math.hypot(f, cumbre - arriba), c = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, largo, 8), ayuda.metal);
        c.position.set(x, (arriba + cumbre) / 2, lado * f / 2); c.rotation.x = -lado * Math.atan2(f, cumbre - arriba); g.add(c);
      }
    } else if (cubierta === "plano") {
      // grilla de truss en el plano de arriba (cada ~2 m) y lona plana encima
      const pasos = Math.max(1, Math.round(barra / 2));
      for (let i = 1; i < pasos; i++) { const x = -a + barra * i / pasos; g.add(tramo(ayuda, [x, -f], [x, f], y)); }
      const lona = new THREE.Mesh(new THREE.PlaneGeometry(barra + 0.3, f * 2 + 0.3), lonaMat);
      lona.rotation.x = -Math.PI / 2; lona.position.y = arriba + 0.02; g.add(lona);
    } else if (cubierta === "arco") {
      // arcos de truss de lado a lado (de izquierda a derecha) y lona curva encima
      // el eje del arco pasa por las esquinas del cuadro (±a, y) y sube «flecha» en el medio
      const flecha = Math.min(1.6, barra * 0.22), r = (a * a + flecha * flecha) / (2 * flecha);
      const ang = Math.asin(Math.min(1, a / r)), cy = y + flecha - r;
      const n = Math.max(8, Math.round(calidad().curva / 6));
      for (const z of [-f, 0, f]) {
        for (let i = 0; i < n; i++) {
          const a1 = -ang + 2 * ang * i / n, a2 = -ang + 2 * ang * (i + 1) / n;
          const x1 = r * Math.sin(a1), y1 = cy + r * Math.cos(a1), x2 = r * Math.sin(a2), y2 = cy + r * Math.cos(a2);
          const seg = new THREE.Group();
          seg.add(ayuda.truss(Math.hypot(x2 - x1, y2 - y1), "x"));
          seg.position.set((x1 + x2) / 2, (y1 + y2) / 2, z);
          seg.rotation.z = Math.atan2(y2 - y1, x2 - x1);
          g.add(seg);
        }
      }
      const lona = new THREE.CylinderGeometry(r + L / 2 + 0.02, r + L / 2 + 0.02, f * 2 + 0.3, calidad().segmentos, 1, true, -ang, 2 * ang);
      lona.rotateX(-Math.PI / 2);                    // de pie sobre el eje z: la curva queda arriba
      const m = new THREE.Mesh(lona, lonaMat); m.position.y = cy; g.add(m);
    }
    agarre = new THREE.BoxGeometry(barra + 0.6, s.altura + L, f * 2 + 0.6);
  }
  // marcas de las posiciones, del lado hacia donde mira cada luz
  const n = s.posiciones || 1;
  for (let p = 1; p <= n; p++) {
    const [x, z, giro] = puntoMontaje(s, p);
    const afuera = L / 2 + 0.02;
    g.add(ayuda.marcaPosicion(x + Math.sin(rad(giro)) * afuera, s.altura, z + Math.cos(rad(giro)) * afuera));
  }
  const zona = new THREE.Mesh(agarre, new THREE.MeshBasicMaterial({ visible: false }));
  if (s.tipo === "truss" && s.patas) zona.position.y = (s.altura + L) / 2;
  else if (s.tipo === "techo") zona.position.y = (s.altura + L) / 2;
  else zona.position.y = y;
  g.add(zona);
}

// ---------------------------------------------------------- objetos del salón

export const TIPOS_OBJETO = [
  ["cabina_dj", "Cabina DJ"], ["line_array", "Line array"], ["sub", "Sub"], ["pantalla_led", "Pantalla LED"],
  ["pista", "Pista"], ["escalera", "Escalera"], ["persona", "Persona"], ["musico", "Músico"],
  ["publico", "Público"], ["mesa", "Mesa con mantel"],
];
const NOMBRE_OBJETO = Object.fromEntries(TIPOS_OBJETO);
const PATRONES_PISTA = [["salida", "Color de las luces"], ["ola", "Ola"], ["ajedrez", "Ajedrez al ritmo"], ["arcoiris", "Arcoíris"]];

/** Azar repetible por objeto (la misma gente en el mismo lugar cada vez que se rearma). */
function sembrado(texto) {
  let h = 2166136261;
  for (const c of String(texto)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => { h = Math.imul(h ^ (h >>> 15), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return ((h ^= h >>> 16) >>> 0) / 4294967296; };
}

// Materiales oscuros con algo de brillo: en modo Show reflejan los haces de las luces
const mat = (color, roughness = 0.5, metalness = 0.25, extra = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness, metalness, ...extra });

const caja = (a, b, c, m) => new THREE.Mesh(new THREE.BoxGeometry(a, b, c), m);

let animadores = [];                                    // funciones (t) de los objetos que se mueven

/** Color general que están dando las luces (promedio de RGB × intensidad), para la pista. */
let patchActual = [];
let colorGeneral = new THREE.Color(), brilloGeneral = 0;
function medirSalida() {
  const salida = C.estado.salida || [];
  let r = 0, g = 0, b = 0, cuantas = 0;
  for (const e of patchActual) {
    if (!e.canales) continue;
    const val = (atributo) => {
      const i = e.canales.findIndex((c) => c.atributo === atributo);
      return i < 0 ? null : (salida[(e.inicio ?? e.direccion) - 1 + i] || 0) / 255;
    };
    // mezcla real de todos los LED (blanco, ámbar, lima, UV; web/luz.js)
    const { rgb, hay } = C.luz.visible(val, e.fisico);
    if (!hay) continue;
    const dim = val("intensidad"), k = dim === null ? 1 : dim;
    r += rgb[0] * k; g += rgb[1] * k; b += rgb[2] * k;
    cuantas++;
  }
  const m = Math.max(r, g, b);
  brilloGeneral = cuantas ? Math.min(1, m / cuantas * 1.6) : 0;
  colorGeneral.setRGB(m > 0 ? r / m : 0, m > 0 ? g / m : 0, m > 0 ? b / m : 0);
}

/** Medida del objeto: la que se cargó o la típica, por la escala. */
const medida = (o, campo, tipica) => (o[campo] > 0 ? o[campo] : tipica * (o.escala || 1));

function armarCabina(g, o) {
  const a = medida(o, "ancho", 1.8), f = medida(o, "fondo", 0.8), h = medida(o, "alto", 1.05);
  const cuerpo = mat(0x16171b, 0.35, 0.4), tapa = mat(0x0d0e10, 0.25, 0.3), equipo = mat(0x202228, 0.4, 0.5);
  const frente = caja(a, h - 0.05, f * 0.85, cuerpo); frente.position.set(0, (h - 0.05) / 2, 0.02); g.add(frente);
  const mesa = caja(a + 0.1, 0.05, f, tapa); mesa.position.y = h - 0.025; g.add(mesa);
  // tira de LED en el frente, del color de las luces
  const tira = new THREE.Mesh(new THREE.BoxGeometry(a * 0.94, 0.04, 0.01), new THREE.MeshBasicMaterial({ color: 0x223 }));
  tira.position.set(0, h * 0.72, f * 0.85 / 2 + 0.03); g.add(tira);
  // dos reproductores, mezclador y notebook (mirando hacia el DJ, que está atrás)
  for (const x of [-a * 0.3, a * 0.3]) { const r = caja(0.32, 0.07, 0.4, equipo); r.position.set(x, h + 0.035, -0.05); g.add(r);
    const plato = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.012, 24), tapa); plato.position.set(x, h + 0.076, -0.02); g.add(plato); }
  const mixer = caja(0.3, 0.09, 0.38, equipo); mixer.position.set(0, h + 0.045, -0.05); g.add(mixer);
  const pantallita = new THREE.Mesh(new THREE.PlaneGeometry(0.3, 0.2), new THREE.MeshBasicMaterial({ color: 0x1b2a40 }));
  pantallita.position.set(a * 0.3, h + 0.25, -0.3); pantallita.rotation.x = -0.25; pantallita.rotation.y = Math.PI; g.add(pantallita);
  animadores.push(() => {
    tira.material.color.copy(colorGeneral).multiplyScalar(0.25 + brilloGeneral * 1.2);
  });
  return { ancho: a + 0.1, fondo: f, alto: h + 0.3 };
}

function armarLineArray(g, o, lugar) {
  const cajas = 6, a = medida(o, "ancho", 0.9), alto = 0.26 * (o.escala || 1), f = 0.5 * (o.escala || 1);
  const arriba = o.altura > 0 ? o.altura : Math.min(lugar.alto - 0.4, 4.5);
  const m = mat(0x141518, 0.55, 0.3), rejilla = mat(0x08090a, 0.9, 0.1);
  const bumper = caja(a + 0.08, 0.06, f + 0.1, mat(0x2a2c31, 0.4, 0.7)); bumper.position.y = arriba; g.add(bumper);
  // curva en J: cada caja un poco más inclinada hacia el público (abajo)
  let y = arriba - 0.03, z = 0, angulo = 0;
  for (let i = 0; i < cajas; i++) {
    angulo += rad([0, 1, 2, 3, 5, 7][i]);
    const c = new THREE.Group();
    c.position.set(0, y, z); c.rotation.x = angulo; g.add(c);
    const cuerpo = caja(a, alto, f, m); cuerpo.position.y = -alto / 2; c.add(cuerpo);
    const frente = caja(a * 0.94, alto * 0.8, 0.01, rejilla); frente.position.set(0, -alto / 2, f / 2 + 0.006); c.add(frente);
    y -= Math.cos(angulo) * alto; z += Math.sin(angulo) * alto;
  }
  if (lugar.paredes !== false && lugar.alto > arriba + 0.05) colgar(g, [[-a / 2, 0], [a / 2, 0]], arriba, lugar.alto);
  return { ancho: a + 0.2, fondo: f + 0.6, alto: arriba, y0: y };
}

function armarSub(g, o) {
  const a = medida(o, "ancho", 0.6), h = medida(o, "alto", 0.7), f = medida(o, "fondo", 0.75);
  const cuerpo = caja(a, h, f, mat(0x131417, 0.6, 0.2)); cuerpo.position.y = h / 2; g.add(cuerpo);
  const cono = new THREE.Mesh(new THREE.CylinderGeometry(Math.min(a, h) * 0.38, Math.min(a, h) * 0.22, 0.06, 32), mat(0x070708, 0.8, 0.1));
  cono.rotation.x = Math.PI / 2; cono.position.set(0, h / 2, f / 2 - 0.02); g.add(cono);
  const aro = new THREE.Mesh(new THREE.TorusGeometry(Math.min(a, h) * 0.39, 0.012, 8, 32), mat(0x3a3c42, 0.3, 0.8));
  aro.position.set(0, h / 2, f / 2 + 0.005); g.add(aro);
  return { ancho: a, fondo: f, alto: h };
}

// Logos de las pantallas (2026-12-18): la imagen está guardada en el show y se pide aparte
// (controldmx/logos.py). Se guarda la textura y su color medio (para la luz que tira al salón).
const logos = new Map();
function logo(id) {
  if (logos.has(id)) return logos.get(id);
  const l = { textura: null, color: new THREE.Color(0.5, 0.5, 0.5), aspecto: 1, cubre: 0.5 };
  logos.set(id, l);
  new THREE.TextureLoader().load(`/escenario/logo/${encodeURIComponent(id)}`, (tex) => {
    // sin espacio de color: el sombreador de la pantalla escribe los valores tal cual (como el degradado)
    tex.anisotropy = 4;
    const img = tex.image;
    l.aspecto = img.width / Math.max(1, img.height);
    // color medio de lo que se ve (lo transparente no ilumina)
    const c = document.createElement("canvas"); c.width = c.height = 16;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.drawImage(img, 0, 0, 16, 16);
    const d = x.getImageData(0, 0, 16, 16).data;
    let r = 0, gg = 0, b = 0, a = 0;
    for (let i = 0; i < d.length; i += 4) { const k = d[i + 3] / 255; r += d[i] * k; gg += d[i + 1] * k; b += d[i + 2] * k; a += k; }
    if (a > 0) l.color.setRGB(r / a / 255, gg / a / 255, b / a / 255, THREE.SRGBColorSpace);
    l.cubre = a / 256;
    l.textura = tex;
  }, undefined, () => C.avisar?.("No se pudo cargar el logo de la pantalla LED"));
  return l;
}

function materialPantalla() {
  return new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uLogo: { value: null }, uHayLogo: { value: 0 }, uFondo: { value: 1 },
                uEscala: { value: new THREE.Vector2(1, 1) } },
    vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    // degradado que cambia despacio, con la grilla de módulos LED apenas marcada; con logo,
    // el logo entero (sin deformar) arriba del degradado oscurecido o de un fondo negro
    fragmentShader: `
      uniform float uT, uHayLogo, uFondo; uniform sampler2D uLogo; uniform vec2 uEscala; varying vec2 vUv;
      vec3 tono(float h) { return clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0); }
      void main() {
        float h = uT * 0.03 + vUv.x * 0.25 + sin(vUv.y * 3.0 + uT * 0.4) * 0.08;
        float brillo = 0.38 + 0.12 * sin(uT * 0.7 + vUv.x * 4.0);
        vec2 celda = fract(vUv * vec2(32.0, 18.0));
        float grilla = smoothstep(0.0, 0.06, celda.x) * smoothstep(0.0, 0.06, celda.y);
        vec3 color = tono(h) * brillo;
        if (uHayLogo > 0.5) {
          vec2 p = (vUv - 0.5) / uEscala + 0.5;
          vec4 l = (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0) ? vec4(0.0) : texture2D(uLogo, p);
          // brillo que pasa despacio de izquierda a derecha sobre el logo
          float pasa = smoothstep(0.12, 0.0, abs(fract(uT * 0.12) * 1.6 - 0.3 - vUv.x - vUv.y * 0.2));
          color = mix(color * 0.28 * uFondo, l.rgb * (0.95 + 0.35 * pasa), l.a);
        }
        gl_FragColor = vec4(color * (0.8 + 0.2 * grilla), 1.0);
      }`,
  });
}

function armarPantalla(g, o) {
  const a = medida(o, "ancho", 3.2), h = medida(o, "alto", 1.8), abajo = o.altura > 0 ? o.altura : 1.2;
  // marco de 4 listones (no una caja): la cámara «Desde el escenario» queda atrás de la
  // pantalla y una caja la tapaba entera; así se ve a través (la imagen es de una sola cara)
  const negro = mat(0x101114, 0.4, 0.5);
  for (const [w, hh, x, y] of [[a + 0.08, 0.04, 0, abajo + h + 0.02], [a + 0.08, 0.04, 0, abajo - 0.02],
                               [0.04, h, -a / 2 - 0.02, abajo + h / 2], [0.04, h, a / 2 + 0.02, abajo + h / 2]]) {
    const liston = caja(w, hh, 0.1, negro); liston.position.set(x, y, 0); g.add(liston);
  }
  const imagen = new THREE.Mesh(new THREE.PlaneGeometry(a, h), materialPantalla());
  imagen.position.set(0, abajo + h / 2, 0.03); g.add(imagen);
  for (const x of [-a * 0.35, a * 0.35]) {
    const pie = caja(0.06, abajo + 0.2, 0.06, mat(0x2a2c31, 0.4, 0.7)); pie.position.set(x, (abajo + 0.2) / 2, -0.08); g.add(pie);
    const base = caja(0.08, 0.04, 0.7, mat(0x2a2c31, 0.4, 0.7)); base.position.set(x, 0.02, -0.08); g.add(base);
  }
  // la pantalla ilumina un poco el salón (2026-12-18): un foco ancho y suave hacia adelante,
  // del color que está mostrando (el medio del degradado o el color medio del logo)
  const luz = new THREE.SpotLight(0xffffff, 0, Math.max(8, a * 4), 1.25, 1, 1.2);
  luz.position.set(0, abajo + h / 2, 0.15);
  luz.target.position.set(0, abajo + h / 2 - 0.6, 4);
  luz.userData.sinSombra = true;
  g.add(luz, luz.target);
  const u = imagen.material.uniforms, dibujo = o.logo ? logo(o.logo) : null, tono = new THREE.Color();
  u.uFondo.value = o.logo_fondo === false ? 0 : 1;
  animadores.push((t) => {
    u.uT.value = t;
    // color medio del degradado: el mismo tono del sombreador en el centro de la pantalla
    const hue = t * 0.03 + 0.125 + Math.sin(1.5 + t * 0.4) * 0.08;
    tono.setHSL(((hue % 1) + 1) % 1, 1, 0.5).multiplyScalar(0.38 + 0.12 * Math.sin(t * 0.7 + 2));
    if (dibujo && dibujo.textura) {
      u.uLogo.value = dibujo.textura; u.uHayLogo.value = 1;
      // el logo entra entero: se achica en el lado que sobra
      const rel = dibujo.aspecto / (a / h);
      u.uEscala.value.set(rel > 1 ? 0.9 : 0.9 * rel, rel > 1 ? 0.9 / rel : 0.9);
      const tapa = Math.min(1, dibujo.cubre * u.uEscala.value.x * u.uEscala.value.y);
      tono.multiplyScalar(0.28 * u.uFondo.value * (1 - tapa)).add(dibujo.color.clone().multiplyScalar(tapa));
    }
    luz.color.copy(tono).multiplyScalar(1 / Math.max(0.05, Math.max(tono.r, tono.g, tono.b)));
    luz.intensity = Math.max(tono.r, tono.g, tono.b) * a * h * 2.2;
  });
  return { ancho: a + 0.1, fondo: 0.8, alto: abajo + h };
}

function armarPista(g, o) {
  const a = medida(o, "ancho", 5), f = medida(o, "fondo", 5), lado = 0.5;
  const nx = Math.max(1, Math.round(a / lado)), nz = Math.max(1, Math.round(f / lado));
  const px = a / nx, pz = f / nz;
  const baldosa = new THREE.InstancedMesh(new THREE.BoxGeometry(px * 0.94, 0.03, pz * 0.94),
    new THREE.MeshBasicMaterial({ color: 0xffffff }), nx * nz);
  const m = new THREE.Matrix4();
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
    m.makeTranslation(-a / 2 + (i + 0.5) * px, 0.025, -f / 2 + (j + 0.5) * pz);
    baldosa.setMatrixAt(i * nz + j, m);
    baldosa.setColorAt(i * nz + j, new THREE.Color(0x000000));
  }
  baldosa.userData.sinSombra = true;
  g.add(baldosa);
  const base = caja(a + 0.12, 0.02, f + 0.12, mat(0x0c0d0f, 0.3, 0.6)); base.position.y = 0.01; g.add(base);
  const color = new THREE.Color(), b = new THREE.Color(), azar = sembrado(o.id);
  const fase = Array.from({ length: nx * nz }, () => azar());
  animadores.push((t) => {
    const golpe = Math.floor(t * 2);                     // ~120 BPM, como el resto del 3D sin micrófono
    for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
      const k = i * nz + j;
      if (o.patron === "arcoiris") color.setHSL(((i + j) / (nx + nz) + t * 0.08) % 1, 1, 0.45);
      else if (o.patron === "ola") {
        const onda = 0.5 + 0.5 * Math.sin((i + j) * 0.6 - t * 3);
        color.setHSL((t * 0.04 + (i - j) * 0.01 + 1) % 1, 1, 0.12 + 0.38 * onda);
      } else if (o.patron === "ajedrez") {
        color.setHSL(((golpe * 0.17) % 1), 1, 0.5);
        if ((i + j + golpe) % 2) color.multiplyScalar(0.08);
      } else {
        // salida: el color de las luces, con cuadros que laten a destiempo
        const latido = 0.35 + 0.65 * Math.max(0, Math.sin(t * 3.2 + fase[k] * 6.28));
        color.copy(colorGeneral).multiplyScalar(brilloGeneral * latido);
        b.setRGB(0.02, 0.02, 0.03); color.add(b);
      }
      baldosa.setColorAt(k, color);
    }
    baldosa.instanceColor.needsUpdate = true;
  });
  return { ancho: a, fondo: f, alto: 0.05, grande: true };
}

function armarEscalera(g, o) {
  const a = medida(o, "ancho", 1.0), h = medida(o, "alto", 0.8);
  const pasos = Math.max(2, Math.ceil(h / 0.18)), huella = 0.28, alzada = h / pasos, f = pasos * huella;
  const m = mat(0x1a1b1f, 0.6, 0.2), borde = mat(0x3d4048, 0.4, 0.5);
  // sube hacia atrás (-z): se apoya contra el borde del escenario
  for (let k = 0; k < pasos; k++) {
    const alto = (k + 1) * alzada;
    const p = caja(a, alto, huella, m); p.position.set(0, alto / 2, f / 2 - (k + 0.5) * huella); g.add(p);
    const nariz = caja(a, 0.012, 0.02, borde); nariz.position.set(0, alto + 0.006, f / 2 - k * huella - 0.01); g.add(nariz);
  }
  for (const x of [-a / 2, a / 2]) {
    const baranda = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, Math.hypot(f, h), 8), borde);
    baranda.position.set(x, h / 2 + 0.9, 0); baranda.rotation.x = -Math.atan2(f, h); g.add(baranda);
    for (const z of [f / 2 - 0.05, -f / 2 + 0.05]) {
      const altoPoste = 0.9 + (z < 0 ? h : 0);
      const poste = caja(0.03, altoPoste, 0.03, borde); poste.position.set(x, altoPoste / 2, z); g.add(poste);
    }
  }
  return { ancho: a, fondo: f, alto: h + 0.9 };
}

/** Silueta de una persona (público o músico); devuelve el grupo con los pies en 0. */
function silueta(azar, alto, m, musico = false) {
  const g = new THREE.Group();
  const s = alto / 1.75;
  const pierna = new THREE.CapsuleGeometry(0.065 * s, 0.72 * s, 4, 8);
  for (const x of [-0.09, 0.09]) { const p = new THREE.Mesh(pierna, m); p.position.set(x * s, 0.43 * s, 0); g.add(p); }
  const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.17 * s, 0.38 * s, 4, 10), m);
  torso.scale.z = 0.62; torso.position.y = 1.12 * s; g.add(torso);
  const cabeza = new THREE.Mesh(new THREE.SphereGeometry(0.11 * s, 14, 10), m); cabeza.position.y = 1.62 * s; g.add(cabeza);
  const brazo = new THREE.CapsuleGeometry(0.05 * s, 0.55 * s, 4, 8);
  const arriba = !musico && azar() < 0.4;                // algunos con las manos arriba
  for (const lado of [-1, 1]) {
    const b = new THREE.Mesh(brazo, m);
    if (arriba && (lado > 0 || azar() < 0.5)) { b.position.set(lado * 0.24 * s, 1.62 * s, 0); b.rotation.z = lado * -0.35; }
    else { b.position.set(lado * 0.23 * s, 1.08 * s, musico ? 0.12 * s : 0); b.rotation.z = lado * 0.12; if (musico) b.rotation.x = -0.9; }
    g.add(b);
  }
  if (musico) {
    // guitarra cruzada adelante
    const madera = mat(0x3a2414, 0.45, 0.1);
    const cuerpo = new THREE.Mesh(new THREE.CylinderGeometry(0.17 * s, 0.17 * s, 0.07 * s, 20), madera);
    cuerpo.rotation.x = Math.PI / 2; cuerpo.position.set(-0.05 * s, 0.95 * s, 0.16 * s); g.add(cuerpo);
    const mango = caja(0.05 * s, 0.6 * s, 0.03 * s, madera);
    mango.position.set(0.18 * s, 1.15 * s, 0.17 * s); mango.rotation.z = -1.0; g.add(mango);
  }
  return g;
}

function armarPersona(g, o, musico) {
  const azar = sembrado(o.id);
  const alto = (1.62 + azar() * 0.2) * (o.escala || 1);
  const m = mat(musico ? 0x1d1f26 : 0x17181c, 0.7, 0.05);
  const p = silueta(azar, alto, m, musico);
  g.add(p);
  if (musico) {
    // pie de micrófono adelante
    const metal = mat(0x2c2e33, 0.35, 0.8);
    const barra = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, alto * 0.88, 8), metal);
    barra.position.set(0, alto * 0.44, 0.45); g.add(barra);
    const base = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.015, 16), metal); base.position.set(0, 0.008, 0.45); g.add(base);
    const mic = new THREE.Mesh(new THREE.CapsuleGeometry(0.02, 0.08, 4, 8), metal);
    mic.position.set(0, alto * 0.9, 0.4); mic.rotation.x = 1.2; g.add(mic);
  }
  // se balancea apenas, a ~120 BPM
  const fase = azar() * Math.PI * 2;
  animadores.push((t) => { p.position.y = Math.abs(Math.sin(t * Math.PI * 2 + fase)) * (musico ? 0.01 : 0.03); });
  return { ancho: 0.6, fondo: musico ? 0.9 : 0.5, alto };
}

/** Grupo de público: muchas siluetas con InstancedMesh (cientos de personas sin trabar). */
function armarPublico(g, o) {
  const a = medida(o, "ancho", 4), f = medida(o, "fondo", 3), n = o.cantidad || 20;
  const azar = sembrado(o.id);
  const m = mat(0x15161a, 0.7, 0.05);
  const cuerpo = new THREE.InstancedMesh(new THREE.CapsuleGeometry(0.17, 1.05, 4, 8), m, n);
  const cabeza = new THREE.InstancedMesh(new THREE.SphereGeometry(0.11, 12, 8), m, n);
  const brazos = new THREE.InstancedMesh(new THREE.CapsuleGeometry(0.045, 0.55, 3, 6), m, n);
  const gente = Array.from({ length: n }, () => ({
    x: (azar() - 0.5) * a, z: (azar() - 0.5) * f, s: 0.9 + azar() * 0.16, fase: azar() * Math.PI * 2,
    manos: azar() < 0.35, lado: azar() < 0.5 ? -1 : 1,
  }));
  const mx = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), v = new THREE.Vector3(), esc = new THREE.Vector3();
  const ubicar = (t) => {
    gente.forEach((p, i) => {
      const salto = Math.abs(Math.sin(t * Math.PI * 2 + p.fase)) * 0.04;
      esc.set(p.s, p.s, p.s * 0.65);
      mx.compose(v.set(p.x, (0.17 + 0.525) * p.s + salto, p.z), q.identity(), esc); cuerpo.setMatrixAt(i, mx);
      esc.setScalar(p.s);
      mx.compose(v.set(p.x, 1.55 * p.s + salto, p.z), q.identity(), esc); cabeza.setMatrixAt(i, mx);
      if (p.manos) {
        q.setFromEuler(e.set(0, 0, -p.lado * (0.3 + 0.15 * Math.sin(t * 6 + p.fase))));
        mx.compose(v.set(p.x + p.lado * 0.22 * p.s, 1.62 * p.s + salto, p.z), q, esc);
      } else mx.compose(v.set(p.x, -5, p.z), q.identity(), esc.setScalar(0.001));      // sin brazo levantado: escondido
      brazos.setMatrixAt(i, mx);
    });
    cuerpo.instanceMatrix.needsUpdate = cabeza.instanceMatrix.needsUpdate = brazos.instanceMatrix.needsUpdate = true;
  };
  ubicar(0);
  for (const im of [cuerpo, cabeza, brazos]) { im.computeBoundingSphere(); im.frustumCulled = false; g.add(im); }
  animadores.push(ubicar);
  return { ancho: a, fondo: f, alto: 1.8, grande: true };
}

function armarMesa(g, o) {
  const d = medida(o, "ancho", 1.6), r = d / 2, h = medida(o, "alto", 0.76);
  const mantel = mat(0xe6e1d8, 0.85, 0.0, { side: THREE.DoubleSide });
  const falda = new THREE.Mesh(new THREE.CylinderGeometry(r + 0.03, r + 0.2, h, calidad().segmentos + 8, 1, true), mantel);
  falda.position.y = h / 2; g.add(falda);
  const tapa = new THREE.Mesh(new THREE.CylinderGeometry(r + 0.03, r + 0.03, 0.02, calidad().segmentos + 8), mantel);
  tapa.position.y = h; g.add(tapa);
  // centro de mesa: florero con una vela
  const florero = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.22, 16), mat(0xb8c4cc, 0.1, 0.2, { transparent: true, opacity: 0.6 }));
  florero.position.y = h + 0.12; g.add(florero);
  const flores = new THREE.Mesh(new THREE.SphereGeometry(0.11, 12, 8), mat(0xd8b0b8, 0.8, 0));
  flores.position.y = h + 0.28; g.add(flores);
  // sillas con funda alrededor
  const funda = mat(0xdcd7ce, 0.9, 0);
  const sillas = Math.max(4, Math.min(12, Math.round(Math.PI * d / 0.6)));
  for (let k = 0; k < sillas; k++) {
    const ang = (k / sillas) * Math.PI * 2, s = new THREE.Group();
    s.position.set(Math.sin(ang) * (r + 0.38), 0, Math.cos(ang) * (r + 0.38)); s.rotation.y = ang;
    const asiento = caja(0.42, 0.46, 0.42, funda); asiento.position.y = 0.23; s.add(asiento);
    const respaldo = caja(0.42, 0.5, 0.05, funda); respaldo.position.set(0, 0.7, 0.2); s.add(respaldo);
    g.add(s);
  }
  return { ancho: d + 1.0, fondo: d + 1.0, alto: h + 0.4 };
}

/**
 * Arma todos los objetos del salón. ctx = { mundo, pisoEn, elegido, marcarElegido, lugar, patch }.
 * Devuelve { chicos, grandes }: grupos para agarrar con el mouse (los grandes, como los
 * módulos de escenario, se eligen con el primer toque y se arrastran con el segundo).
 */
export function armarObjetos(objetos, ctx) {
  animadores = [];
  patchActual = ctx.patch || [];
  const chicos = [], grandes = [];
  for (const o of objetos || []) {
    const g = new THREE.Group();
    // los subs apilados van arriba del de abajo («elevacion», escenario-sala.js los apila)
    g.position.set(o.x, o.tipo === "line_array" ? 0 : ctx.pisoEn(o.x, o.z) + (o.elevacion || 0), o.z);
    g.rotation.y = rad(o.giro || 0);
    g.userData.soporte = o.id;                          // se agarra igual que una estructura
    const hacer = {
      cabina_dj: armarCabina, line_array: armarLineArray, sub: armarSub, pantalla_led: armarPantalla, pista: armarPista,
      escalera: armarEscalera, persona: (gg, oo) => armarPersona(gg, oo, false), musico: (gg, oo) => armarPersona(gg, oo, true),
      publico: armarPublico, mesa: armarMesa,
    }[o.tipo];
    if (!hacer) continue;
    const tam = hacer(g, o, ctx.lugar);
    // zona invisible para agarrarlo (las siluetas y el line array son finitos)
    const zona = new THREE.Mesh(new THREE.BoxGeometry(tam.ancho, Math.max(0.1, tam.alto - (tam.y0 || 0)), tam.fondo),
      new THREE.MeshBasicMaterial({ visible: false }));
    zona.position.y = ((tam.y0 || 0) + tam.alto) / 2;
    g.add(zona);
    if (o.id === ctx.elegido) ctx.marcarElegido(g, { ...o, tipo: "tarima", ancho: tam.ancho, fondo: tam.fondo }, 0);
    (tam.grande ? grandes : chicos).push(g);
    ctx.mundo.add(g);
  }
  return { chicos, grandes };
}

/** Un cuadro de la animación de los objetos (pista, pantalla, público, cabina). */
export function animarObjetos(t) {
  if (!animadores.length) return;
  medirSalida();
  for (const a of animadores) a(t);
}

// --------------------------------------------------------- panel de armado

/** Fichas de los objetos y botones «+ …» para el panel «Armar el lugar». */
export function panelObjetos(esc, elegido, campo, escapar) {
  const objetos = esc.objetos || [];
  const fichas = objetos.map((o, i) => {
    const r = `objetos.${i}`;
    const extra = [];
    if (["pista", "publico", "pantalla_led", "cabina_dj", "escalera"].includes(o.tipo)) extra.push(campo("Ancho (m, 0 = típico)", `${r}.ancho`, o.ancho || 0, 0.5));
    if (o.tipo === "mesa") extra.push(campo("Diámetro (m, 0 = 1,6)", `${r}.ancho`, o.ancho || 0, 0.1));
    if (["pista", "publico"].includes(o.tipo)) extra.push(campo("Fondo (m, 0 = típico)", `${r}.fondo`, o.fondo || 0, 0.5));
    if (["pantalla_led", "escalera"].includes(o.tipo)) extra.push(campo(o.tipo === "escalera" ? "Alto a subir (m)" : "Alto (m, 0 = típico)", `${r}.alto`, o.alto || 0, 0.1));
    if (["pantalla_led", "line_array"].includes(o.tipo)) extra.push(campo(o.tipo === "line_array" ? "Altura colgado (m)" : "Altura desde el piso (m)", `${r}.altura`, o.altura || 0, 0.1));
    if (o.tipo === "publico") extra.push(campo("Personas", `${r}.cantidad`, o.cantidad || 20, 1));
    if (o.tipo === "pantalla_led") {
      // logo (2026-12-18): se guarda en el show; la pantalla lo muestra y tira su color al salón
      extra.push(`<button class="tecla subir-logo" data-i="${i}" title="PNG, JPG o WebP; se achica a 1024 px">${o.logo ? "Cambiar logo…" : "Subir logo…"}</button>`);
      if (o.logo) {
        extra.push(`<button class="tecla quitar-logo" data-i="${i}">Quitar logo</button>`,
          `<label class="campo check"><input type="checkbox" data-ruta="${r}.logo_fondo" ${o.logo_fondo !== false ? "checked" : ""}> Colores detrás del logo</label>`);
      }
    }
    if (o.tipo === "pista") {
      extra.push(`<label class="campo">Cómo cambia<select data-ruta="${r}.patron">${PATRONES_PISTA.map(([v, n]) =>
        `<option value="${v}" ${(o.patron || "salida") === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>`);
    }
    return `
      <div class="item ${o.id === elegido ? "elegido" : ""}" data-soporte="${escapar(o.id)}">
        <b><input class="nombre-item" data-ruta="${r}.nombre" value="${escapar(o.nombre)}" aria-label="Nombre del objeto"></b>
        <span class="rotulo">${NOMBRE_OBJETO[o.tipo] || o.tipo}</span>
        <div class="campos">
          ${campo("Izq. ↔ der. (m)", `${r}.x`, o.x)}${campo("Fondo ↔ público (m)", `${r}.z`, o.z)}
          ${campo("Giro (°)", `${r}.giro`, o.giro || 0, 15)}${campo("Escala", `${r}.escala`, o.escala || 1, 0.1)}
          ${extra.join("")}
          <button class="tecla quitar-objeto" data-i="${i}">Quitar</button>
        </div></div>`;
  }).join("");
  return `
    <div class="grupo-armado">
      <h3>Objetos del salón</h3>
      <p class="ayuda">Sólo para que el 3D se parezca al lugar (no salen por DMX). Se eligen, mueven y giran igual
        que las estructuras; la pista cambia de color con las luces.</p>
      ${fichas}
      <div class="campos objetos-agregar">
        ${TIPOS_OBJETO.map(([v, n]) => `<button class="tecla" data-objeto="${v}">+ ${n}</button>`).join("")}
      </div>
    </div>`;
}

/** Dónde aparece un objeto nuevo: cerca del escenario o de la pista, según qué es. */
function lugarNuevo(tipo, esc, cuantos) {
  const { ancho, fondo } = esc.lugar;
  const t = (esc.tarimas || []).find((x) => x.ancho > 0) || null;
  const tx = t ? (t.x ?? 0) : 0, tz = t ? (t.z ?? -fondo / 2 + t.fondo / 2) : -fondo / 2 + 1.5;
  const frente = t ? tz + t.fondo / 2 : -fondo / 2 + 2, lado = cuantos % 2 ? 1 : -1;
  const borde = t ? t.ancho / 2 : 3;
  const p = {
    cabina_dj: [tx, t ? tz + t.fondo / 2 - 0.8 : -fondo / 2 + 2],
    line_array: [tx + lado * (borde + 0.8), frente - 0.3],
    sub: [tx + lado * (borde * 0.6), frente + 0.5],
    pantalla_led: [tx, t ? tz - t.fondo / 2 + 0.3 : -fondo / 2 + 0.4],
    pista: [0, frente + 3.2],
    escalera: [tx + lado * (borde - 0.8), frente + 0.6],
    persona: [lado * (0.4 + cuantos * 0.3), frente + 2.5],
    musico: [tx + lado * 1.2, t ? tz : frente - 1],
    publico: [0, frente + 4],
    mesa: [-ancho / 2 + 1.6 + (cuantos * 2.4) % Math.max(2.4, ancho - 3.2), fondo / 2 - 1.6 - Math.floor(cuantos * 2.4 / Math.max(2.4, ancho - 3.2)) * 2.4],
  }[tipo] || [0, 0];
  return {
    x: Math.round(Math.max(-ancho / 2 + 0.3, Math.min(ancho / 2 - 0.3, p[0])) * 100) / 100,
    z: Math.round(Math.max(-fondo / 2 + 0.3, Math.min(fondo / 2 - 0.3, p[1])) * 100) / 100,
  };
}

/** Achica la imagen a 1024 px como mucho (PNG si tiene transparencia, si no JPG): el show no se infla. */
async function achicarLogo(archivo) {
  const img = await createImageBitmap(archivo);
  const k = Math.min(1, 1024 / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
  const x = c.getContext("2d", { willReadFrequently: true });
  x.drawImage(img, 0, 0, c.width, c.height);
  const d = x.getImageData(0, 0, c.width, c.height).data;
  let transparente = false;
  for (let i = 3; i < d.length; i += 16) if (d[i] < 250) { transparente = true; break; }
  let blob = await new Promise((ok) => c.toBlob(ok, transparente ? "image/png" : "image/jpeg", 0.9));
  if (blob.size > 1000 * 1024) blob = await new Promise((ok) => c.toBlob(ok, "image/webp", 0.85));
  return blob;
}

/**
 * Botones del panel de objetos. «listo(id)» rearma, repinta y guarda (con ese objeto elegido,
 * o null). Los demás campos los atiende el manejador general de [data-ruta] de escenario.js.
 */
export function enlazarObjetos(raiz, esc, listo) {
  esc.objetos ||= [];
  raiz.querySelectorAll(".quitar-logo").forEach((b) => b.onclick = () => {
    const o = esc.objetos[Number(b.dataset.i)];
    o.logo = "";
    listo(o.id);
  });
  raiz.querySelectorAll(".subir-logo").forEach((b) => b.onclick = () => {
    const o = esc.objetos[Number(b.dataset.i)];
    const entrada = Object.assign(document.createElement("input"), { type: "file", accept: "image/png,image/jpeg,image/webp,image/gif" });
    entrada.onchange = async () => {
      const archivo = entrada.files[0];
      if (!archivo) return;
      try {
        b.disabled = true; b.textContent = "Subiendo…";
        const r = await fetch("/escenario/logo", { method: "POST", body: await achicarLogo(archivo) });
        const res = await r.json();
        if (!r.ok) throw new Error(res.error || r.statusText);
        o.logo = res.id;
        if (o.logo_fondo === undefined) o.logo_fondo = true;
        listo(o.id);
        C.avisar?.(`Logo puesto en «${o.nombre}»`);
      } catch (err) {
        C.avisar?.(`No se subió el logo: ${err.message}`);
        b.disabled = false; b.textContent = "Subir logo…";
      }
    };
    entrada.click();
  });
  raiz.querySelectorAll(".quitar-objeto").forEach((b) => b.onclick = () => {
    esc.objetos.splice(Number(b.dataset.i), 1);
    listo(null);
  });
  raiz.querySelectorAll("[data-objeto]").forEach((b) => b.onclick = () => {
    const tipo = b.dataset.objeto;
    const usados = new Set([...(esc.soportes || []), ...(esc.tarimas || []), ...esc.objetos].map((x) => x.id));
    let n = esc.objetos.filter((o) => o.tipo === tipo).length + 1;
    while (usados.has(`${tipo}${n}`)) n++;
    const cuantos = esc.objetos.filter((o) => o.tipo === tipo).length;
    const nuevo = { id: `${tipo}${n}`, tipo, nombre: `${NOMBRE_OBJETO[tipo]} ${n}`, ...lugarNuevo(tipo, esc, cuantos),
                    giro: 0, escala: 1, ancho: 0, fondo: 0, alto: 0, altura: 0 };
    if (tipo === "pista") nuevo.patron = "salida";
    if (tipo === "publico") nuevo.cantidad = 24;
    esc.objetos.push(nuevo);
    listo(nuevo.id);
  });
}

// ------------------------------------------------------------------- gobos

// Gobos (pedido 2026-12-18): si el tipo de luz tiene canal «haz.gobo», el foco proyecta un
// dibujo en el piso y las paredes. Los dibujos son genéricos (el gobo real de cada luz no figura
// en el perfil): uno distinto por tramo del canal, en el orden en que aparecen.
const DIBUJOS_GOBO = ["puntos", "estrella", "rayas", "triangulos", "flor", "anillos", "espiral", "rejilla", "astillas"];
const texturasGobo = new Map();

function texturaGobo(nombre) {
  if (texturasGobo.has(nombre)) return texturasGobo.get(nombre);
  const lado = 256, c = document.createElement("canvas");
  c.width = c.height = lado;
  const x = c.getContext("2d");
  x.fillStyle = "#000"; x.fillRect(0, 0, lado, lado);
  x.save();
  x.translate(lado / 2, lado / 2);
  // todo dentro del círculo del haz, con el borde suave
  x.beginPath(); x.arc(0, 0, lado * 0.47, 0, Math.PI * 2); x.clip();
  x.fillStyle = "#fff"; x.strokeStyle = "#fff";
  const R = lado * 0.47;
  if (nombre === "abierto") { x.fillRect(-R, -R, 2 * R, 2 * R); }
  else if (nombre === "puntos") {
    for (const [r, k] of [[0, 1], [0.38, 6], [0.75, 12]]) for (let i = 0; i < k; i++) {
      const a = i / k * Math.PI * 2; x.beginPath(); x.arc(Math.cos(a) * r * R, Math.sin(a) * r * R, R * 0.11, 0, Math.PI * 2); x.fill();
    }
  } else if (nombre === "estrella") {
    x.beginPath();
    for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2 - Math.PI / 2, r = i % 2 ? R * 0.38 : R * 0.95; x.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
    x.closePath(); x.fill();
  } else if (nombre === "rayas") {
    for (let i = -5; i <= 5; i += 2) x.fillRect(i * R / 5.5, -R, R / 6, 2 * R);
  } else if (nombre === "triangulos") {
    for (let i = 0; i < 6; i++) {
      x.save(); x.rotate(i / 6 * Math.PI * 2); x.beginPath();
      x.moveTo(0, -R * 0.2); x.lineTo(-R * 0.22, -R * 0.85); x.lineTo(R * 0.22, -R * 0.85); x.closePath(); x.fill(); x.restore();
    }
  } else if (nombre === "flor") {
    for (let i = 0; i < 8; i++) { x.save(); x.rotate(i / 8 * Math.PI * 2); x.beginPath(); x.ellipse(0, -R * 0.5, R * 0.16, R * 0.42, 0, 0, Math.PI * 2); x.fill(); x.restore(); }
  } else if (nombre === "anillos") {
    x.lineWidth = R * 0.12;
    for (const r of [0.25, 0.55, 0.85]) { x.beginPath(); x.arc(0, 0, r * R, 0, Math.PI * 2); x.stroke(); }
  } else if (nombre === "espiral") {
    x.lineWidth = R * 0.1; x.beginPath();
    for (let a = 0; a < Math.PI * 7; a += 0.05) x.lineTo(Math.cos(a) * a / (Math.PI * 7) * R, Math.sin(a) * a / (Math.PI * 7) * R);
    x.stroke();
  } else if (nombre === "rejilla") {
    for (let i = -4; i <= 4; i++) for (let j = -4; j <= 4; j++) if ((i + j) % 2 === 0) x.fillRect(i * R / 4.5 - R / 10, j * R / 4.5 - R / 10, R / 5, R / 5);
  } else {                                              // astillas (breakup): manchas irregulares
    const azar = sembrado(nombre);
    for (let i = 0; i < 26; i++) { x.beginPath(); x.ellipse((azar() - 0.5) * 2 * R, (azar() - 0.5) * 2 * R, R * (0.05 + azar() * 0.12), R * (0.03 + azar() * 0.07), azar() * 3, 0, Math.PI * 2); x.fill(); }
  }
  x.restore();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  texturasGobo.set(nombre, tex);
  return tex;
}

/** Qué dibujo corresponde al valor del canal de gobo (tramo «abierto» = sin dibujo). */
function goboDe(e, g) {
  if (!g) return "abierto";
  if (g.tipo === "abierto" || /abierto|open|sin gobo|blanco/i.test(g.nombre || "")) return "abierto";
  const i = e.canales.findIndex((c) => c.atributo === "haz.gobo");
  const tramos = (e.rangos[i] || []).filter((r) => r.tipo !== "abierto" && !/abierto|open|sin gobo|blanco/i.test(r.nombre || ""));
  if (tramos.length) {
    const k = tramos.findIndex((r) => r.desde === g.desde);
    return DIBUJOS_GOBO[Math.max(0, k) % DIBUJOS_GOBO.length];
  }
  // canal sin tramos: 0–15 abierto y después uno cada 16 valores
  return g.v < 16 ? "abierto" : DIBUJOS_GOBO[Math.floor((g.v - 16) / 16) % DIBUJOS_GOBO.length];
}

/** Velocidad de giro del gobo (vueltas por segundo, con signo) o ángulo fijo. */
function giroGobo(r) {
  if (!r) return { vel: 0 };
  if (r.tipo === "posicion" || r.tipo === "manual" || /índice|indice|index/i.test(r.nombre || "")) {
    return { fijo: (r.v - r.desde) / Math.max(1, r.hasta - r.desde) * Math.PI * 2 };
  }
  if (r.tipo === "abierto" || r.tipo === "ninguno" || /stop|quieto|sin giro/i.test(r.nombre || "")) return { vel: 0 };
  // lo más común: 0–4 quieto, después un sentido y desde 128 el otro, más rápido hacia los extremos
  if (r.v < 5) return { vel: 0 };
  return { vel: r.v < 128 ? 0.05 + (r.v / 127) * 0.9 : -(0.05 + ((r.v - 128) / 127) * 0.9) };
}

const _pos = new THREE.Vector3(), _obj = new THREE.Vector3(), _dir = new THREE.Vector3(),
  _u = new THREE.Vector3(), _v = new THREE.Vector3();

/**
 * A las luces con canal de gobo: sombra en sus focos (para que Three.js proyecte la textura) y
 * cada cuadro el dibujo del tramo elegido, girando si el canal de giro lo pide. El giro se hace
 * rotando la cámara de sombra del foco sobre su eje (el mapa del foco no acepta rotación).
 */
export function prepararGobos(luces, patch, leer) {
  for (const l of luces) {
    const e = patch.find((x) => x.numero === l.numero);
    if (!e || !e.canales || !e.canales.some((c) => c.atributo === "haz.gobo")) continue;
    const focos = [];
    l.g.traverse((o) => { if (o.isSpotLight) focos.push(o); });
    if (!focos.length) continue;
    for (const f of focos) {
      f.userData.gobo = true;
      f.castShadow = true;
      f.shadow.mapSize.set(512, 512);
      f.shadow.bias = -0.0004;
      f.map = texturaGobo("abierto");
    }
    const previo = l.actualizar;
    let angulo = 0, ultimo = null;
    l.actualizar = (t) => {
      previo(t);
      const dt = ultimo === null ? 0 : Math.min(0.1, Math.max(0, t - ultimo));
      ultimo = t;
      const g = leer(e, "haz.gobo"), giro = giroGobo(leer(e, "haz.gobo_giro"));
      const dibujo = goboDe(e, g);
      const sacude = g && /shake|sacud|tiembl/i.test(g.nombre || "");
      if (giro.fijo !== undefined) angulo = giro.fijo; else angulo += giro.vel * Math.PI * 2 * dt;
      const a = angulo + (sacude ? Math.sin(t * 14) * 0.25 : 0);
      for (const f of focos) {
        f.map = texturaGobo(dibujo);
        // «arriba» de la cámara de sombra girado alrededor del eje del haz
        f.getWorldPosition(_pos); f.target.getWorldPosition(_obj);
        _dir.subVectors(_obj, _pos).normalize();
        _u.set(0, 1, 0); if (Math.abs(_dir.y) > 0.95) _u.set(1, 0, 0);
        _u.cross(_dir).normalize(); _v.crossVectors(_dir, _u);
        f.shadow.camera.up.copy(_u.multiplyScalar(Math.cos(a))).addScaledVector(_v, Math.sin(a));
      }
    };
  }
}
