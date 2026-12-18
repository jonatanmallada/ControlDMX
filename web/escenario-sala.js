// Escenario 3D de ControlDMX: el salón, la luz y la cámara (pedido 2026-12-18, comparando con
// DMX Total-Pro). Va aparte de escenario.js (que dibuja las luces) y de escenario-objetos.js
// (estructuras y objetos) para chocar lo menos posible con los otros trabajos:
//
//   · haces volumétricos: el cono del haz con un sombreador aditivo cuya densidad depende del
//     humo del salón, del espesor atravesado (centro del haz) y de la distancia, con niebla que
//     se mueve despacio. Sin humo, los haces casi no se ven en el aire: sólo donde pegan;
//   · piso brillante: reflejo plano (Alta: a media resolución; Ultra: entero) y, en Básica, un
//     piso más satinado que devuelve el brillo de los focos; techo del lugar donde también pegan;
//   · calidad Básica / Alta / Ultra elegida sola por la tarjeta de video y una prueba de cuadros
//     por segundo; recordada; si el 3D se pone lento baja sola y avisa;
//   · resplandor en las lentes (halo aditivo; no hay UnrealBloomPass en web/vendor);
//   · ventana aparte (y a la otra pantalla), pantalla completa (Esc vuelve);
//   · doble clic: marca la luz (contorno naranja) o vuelve a la vista del público; rueda sobre
//     lo elegido = altura; al arrastrar se pega a la línea de los otros (Alt no); imán de puntas
//     del truss; subs que se apilan o se alinean; mantener apretado 1 s el piso = apuntar ahí.
//
// Mismas coordenadas que escenario.js: metros, x a la derecha, y arriba, z hacia el público.

import * as THREE from "three";
import * as Obj from "/web/escenario-objetos.js";

const C = window.ControlDMX;
const $ = (id) => document.getElementById(id);
const rad = THREE.MathUtils.degToRad;
const solo3d = () => document.body.classList.contains("solo-3d");

let ctx = null;                       // lo que escenario.js presta (ver iniciar)

// ------------------------------------------------------------- por calidad

const AJUSTES = {
  // reflejo: 0 = sin reflejo (piso satinado), si no, fracción de la resolución del reflejo
  basica: { reflejo: 0, ruido: 0, halo: 0, nucleo: 0 },
  alta: { reflejo: 0.5, ruido: 1, halo: 0.6, nucleo: 0 },
  ultra: { reflejo: 1, ruido: 1, halo: 0.95, nucleo: 0.6 },
};
const ajuste = () => AJUSTES[Obj.nivelCalidad()] || AJUSTES.alta;

// uniformes compartidos por todos los haces (un solo valor para todos, se cambia una vez por cuadro)
const U = { uT: { value: 0 }, uDensidad: { value: 0.35 }, uRuido: { value: 1 }, uNucleo: { value: 0 } };

// ------------------------------------------------------------------ haces

/**
 * Cuánto se ve un haz en el aire según el humo (0…100). Sin humo casi nada (sólo cerca de la
 * lente, ver el sombreador); con mucho humo, entero. La curva sube despacio al principio,
 * como en la realidad: un poco de humo ya marca los haces, pero no los llena.
 */
export const fuerzaHumo = (humo) => 0.015 + Math.pow(Math.max(0, Math.min(100, humo)) / 100, 1.3) * 0.95;

/**
 * Material del cono de un haz (escenario.js, clase Haz). El cono va de la lente (z = 0) hacia
 * +z; «uLargo» es el largo con el que se desvanece (escenario.js lo estira cuando el cono se
 * recorta donde pega) y «uFuerza» = nivel de la luz × fuerzaHumo.
 */
export function materialHaz(largo) {
  const m = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color() }, uFuerza: { value: 0 }, uLargo: { value: largo },
                uLargoHaz: { value: largo }, ...U },
    vertexShader: `
      varying float vZ; varying vec3 vNormal; varying vec3 vVista; varying vec3 vMundo;
      void main() {
        vZ = position.z;
        vec4 mundo = modelMatrix * vec4(position, 1.0);
        vMundo = mundo.xyz;
        vec4 mv = viewMatrix * mundo;
        vNormal = normalize(normalMatrix * normal);
        vVista = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      uniform vec3 uColor; uniform float uFuerza, uLargo, uLargoHaz, uT, uDensidad, uRuido, uNucleo;
      varying float vZ; varying vec3 vNormal; varying vec3 vVista; varying vec3 vMundo;
      float azar3(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
      float ruido(vec3 x) {
        vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(mix(azar3(i), azar3(i + vec3(1, 0, 0)), f.x), mix(azar3(i + vec3(0, 1, 0)), azar3(i + vec3(1, 1, 0)), f.x), f.y),
                   mix(mix(azar3(i + vec3(0, 0, 1)), azar3(i + vec3(1, 0, 1)), f.x), mix(azar3(i + vec3(0, 1, 1)), azar3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
      }
      void main() {
        float d = clamp(vZ / uLargo, 0.0, 1.0);             // 0 en la lente, 1 a ~11 m
        float metros = d * uLargoHaz;
        // la luz se abre: la misma potencia en más superficie, más el humo que se la come
        float caida = pow(1.0 - d, 1.4) / (1.0 + metros * 0.16);
        // por el medio del cono se atraviesa más humo que por el borde
        float centro = abs(dot(normalize(vNormal), normalize(vVista)));
        float espesor = pow(centro, 1.3);
        float niebla = 1.0;
        if (uRuido > 0.5) {                                 // niebla que se mueve despacio
          vec3 p = vMundo * 0.8 + vec3(uT * 0.06, -uT * 0.025, uT * 0.045);
          float n = ruido(p) * 0.6 + ruido(p * 2.7 + vec3(4.1, 1.7, 9.3)) * 0.4;
          niebla = 0.4 + 1.2 * n;
        }
        float nivel = uFuerza / max(uDensidad, 0.001);      // la luz sin el humo
        float boca = exp(-metros * 2.4) * 0.16 * nivel;     // junto a la lente se ve aunque no haya humo
        float nucleo = uNucleo * pow(centro, 10.0) * caida * uFuerza;
        // la punta del cono (donde se recorta al pegar) se desvanece: sin borde de caño cortado
        float punta = smoothstep(1.0, 0.9, vZ / uLargoHaz);
        gl_FragColor = vec4(uColor * (uFuerza * caida * (0.1 + 0.9 * espesor) * niebla + boca * espesor + nucleo) * punta, 1.0);
      }`,
    transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
  });
  m.userData.haz = true;
  return m;
}

// ------------------------------------------------------------ halos (Alta / Ultra)

let texturaHalo = null;
function halo() {
  if (!texturaHalo) {
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d");
    const g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(0.12, "rgba(255,255,255,0.75)");
    g.addColorStop(0.35, "rgba(255,255,255,0.18)"); g.addColorStop(1, "rgba(255,255,255,0)");
    x.fillStyle = g; x.fillRect(0, 0, 128, 128);
    texturaHalo = new THREE.CanvasTexture(c);
  }
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: texturaHalo, color: 0x000000, blending: THREE.AdditiveBlending,
    transparent: true, depthWrite: false }));
  s.renderOrder = 3;
  s.userData.halo = true;
  s.raycast = () => {};
  return s;
}
let halos = [];                        // { sprite, cono }

// --------------------------------------------------------- reflejo del piso

/** Reflejo plano del piso (y = 0): la escena dibujada desde una cámara espejada, sumada al piso. */
class Espejo {
  constructor() {
    this.rt = new THREE.WebGLRenderTarget(2, 2);
    this.camara = new THREE.PerspectiveCamera();
    this.matriz = new THREE.Matrix4();
    this.malla = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({
      uniforms: { tEspejo: { value: this.rt.texture }, uMatriz: { value: this.matriz }, uFuerza: { value: 0.3 },
                  uTexel: { value: new THREE.Vector2(0.001, 0.001) }, uDifuso: { value: 1.5 } },
      vertexShader: `
        uniform mat4 uMatriz; varying vec4 vUv; varying vec3 vMundo;
        void main() {
          vUv = uMatriz * vec4(position, 1.0);
          vMundo = (modelMatrix * vec4(position, 1.0)).xyz;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      // piso de escenario: brilla más mirado de costado (Fresnel) y el reflejo sale apenas borroso
      fragmentShader: `
        uniform sampler2D tEspejo; uniform float uFuerza, uDifuso; uniform vec2 uTexel; varying vec4 vUv; varying vec3 vMundo;
        void main() {
          vec2 uv = vUv.xy / vUv.w, o = uTexel * uDifuso;
          vec3 c = texture2D(tEspejo, uv).rgb * 0.36
                 + (texture2D(tEspejo, uv + vec2(o.x, 0.0)).rgb + texture2D(tEspejo, uv - vec2(o.x, 0.0)).rgb
                 +  texture2D(tEspejo, uv + vec2(0.0, o.y * 2.0)).rgb + texture2D(tEspejo, uv - vec2(0.0, o.y * 2.0)).rgb) * 0.16;
          float vertical = normalize(cameraPosition - vMundo).y;
          float fresnel = 0.35 + 0.65 * pow(1.0 - clamp(vertical, 0.0, 1.0), 3.0);
          gl_FragColor = vec4(max(c - 0.01, 0.0) * uFuerza * fresnel, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    this.malla.rotation.x = -Math.PI / 2;
    this.malla.position.y = 0.003;
    this.malla.renderOrder = 1;
    this.malla.userData.espejo = true;
    this._v = new THREE.Vector3(); this._m = new THREE.Matrix4(); this._q = new THREE.Vector4();
    this._plano = new THREE.Plane(); this._clip = new THREE.Vector4(); this._tam = new THREE.Vector2();
    this._fondo = new THREE.Color();
  }
  medida(ancho, fondo) { this.malla.scale.set(ancho, fondo, 1); }

  /** Dibuja el reflejo (antes del cuadro). «ocultar»: lo que no se refleja (el piso, la grilla). */
  actualizar(renderer, escena, camara, escala, ocultar) {
    renderer.getDrawingBufferSize(this._tam);
    const w = Math.max(2, Math.round(this._tam.x * escala)), h = Math.max(2, Math.round(this._tam.y * escala));
    if (this.rt.width !== w || this.rt.height !== h) {
      this.rt.setSize(w, h);
      this.malla.material.uniforms.uTexel.value.set(1 / w, 1 / h);
    }
    camara.updateMatrixWorld();
    const cam = this._v.setFromMatrixPosition(camara.matrixWorld);
    if (cam.y <= 0.02) return;                                  // desde abajo del piso no hay reflejo
    // cámara espejada: misma posición con y invertida, mirando al punto espejado
    const virtual = this.camara;
    virtual.position.set(cam.x, -cam.y, cam.z);
    const rot = this._m.extractRotation(camara.matrixWorld);
    const adelante = new THREE.Vector3(0, 0, -1).applyMatrix4(rot).add(cam);
    virtual.up.set(0, 1, 0).applyMatrix4(rot); virtual.up.y = -virtual.up.y;
    virtual.lookAt(adelante.x, -adelante.y, adelante.z);
    virtual.far = camara.far;
    virtual.updateMatrixWorld();
    virtual.projectionMatrix.copy(camara.projectionMatrix);
    // plano de corte oblicuo: nada de lo que está bajo el piso entra en el reflejo
    this._plano.set(new THREE.Vector3(0, 1, 0), 0).applyMatrix4(virtual.matrixWorldInverse);
    const clip = this._clip.set(this._plano.normal.x, this._plano.normal.y, this._plano.normal.z, this._plano.constant);
    const p = virtual.projectionMatrix.elements, q = this._q;
    q.x = (Math.sign(clip.x) + p[8]) / p[0];
    q.y = (Math.sign(clip.y) + p[9]) / p[5];
    q.z = -1.0;
    q.w = (1.0 + p[10]) / p[14];
    clip.multiplyScalar(2.0 / clip.dot(q));
    p[2] = clip.x; p[6] = clip.y; p[10] = clip.z + 1.0 - 0.003; p[14] = clip.w;
    virtual.projectionMatrixInverse.copy(virtual.projectionMatrix).invert();
    this.malla.updateWorldMatrix(true, false);
    this.matriz.set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1)
      .multiply(virtual.projectionMatrix).multiply(virtual.matrixWorldInverse).multiply(this.malla.matrixWorld);
    // sin fondo (negro: no suma nada), sin volver a calcular sombras
    const visibles = ocultar.map((o) => o.visible);
    ocultar.forEach((o) => { o.visible = false; });
    this.malla.visible = false;
    const fondo = escena.background, previo = renderer.getRenderTarget(), auto = renderer.shadowMap.autoUpdate;
    renderer.getClearColor(this._fondo); const alfa = renderer.getClearAlpha();
    escena.background = null;
    renderer.shadowMap.autoUpdate = false;
    renderer.setRenderTarget(this.rt);
    renderer.setClearColor(0x000000, 1);
    renderer.clear();
    renderer.render(escena, virtual);
    renderer.setRenderTarget(previo);
    renderer.setClearColor(this._fondo, alfa);
    renderer.shadowMap.autoUpdate = auto;
    escena.background = fondo;
    this.malla.visible = true;
    ocultar.forEach((o, i) => { o.visible = visibles[i]; });
  }
}
let espejo = null;

// ---------------------------------------------------------- calidad automática

const CLAVE = "calidad-3d", ORIGEN = "calidad-3d-origen", GPU = "calidad-3d-gpu", PROBADA = "calidad-3d-probada";
let gpu = localStorage.getItem(GPU) || "";

/** Nombre de la tarjeta de video (WEBGL_debug_renderer_info) y nivel que le corresponde. */
export function clasificarGPU(nombre) {
  const t = String(nombre || "").toLowerCase();
  if (!t) return "alta";
  if (/swiftshader|llvmpipe|softpipe|software|basic render/.test(t)) return "basica";
  if (/arc\(tm\) a\d|arc a\d/.test(t)) return "alta";                       // Intel Arc dedicada
  if (/intel|uhd|iris|hd graphics|mali|adreno|powervr|videocore/.test(t)) return "basica";
  if (/radeon\(tm\) (graphics|vega)|radeon graphics|vega \d+ graphics|radeon\(tm\) \d{3}m/.test(t)) return "basica";   // AMD integrada
  if (/apple m\d+ (pro|max|ultra)/.test(t)) return "ultra";
  if (/apple/.test(t)) return "alta";
  if (/rtx\s*(20[6-9]0|30[6-9]0|40[6-9]0|50[6-9]0)|rtx\s*a[4-6]000|rx\s*(6[7-9]\d0|7[7-9]\d0|9\d{3})|titan/.test(t)) return "ultra";
  if (/nvidia|geforce|quadro|rtx|gtx|radeon|rx\s*\d/.test(t)) return "alta";
  return "alta";
}

function leerGPU() {
  try {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2") || c.getContext("webgl");
    if (!gl) return "";
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    const nombre = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return String(nombre || "");
  } catch { return ""; }
}

const esAuto = () => {
  const origen = localStorage.getItem(ORIGEN);
  if (origen) return origen === "auto";
  // de antes de la calidad automática: «Básica» se había elegido a mano (respetarla)
  return localStorage.getItem(CLAVE) !== "basica";
};

/** Antes de crear el dibujo: con calidad automática, el nivel que corresponde a la tarjeta. */
export function detectarCalidad(forzar = false) {
  gpu = leerGPU() || gpu;
  localStorage.setItem(GPU, gpu);
  if (!esAuto() && !forzar) return;
  const probada = localStorage.getItem(PROBADA);
  // ya probada en esta tarjeta: queda lo que dio la prueba (la prueba pudo haber bajado el nivel)
  if (!forzar && probada === gpu && Obj.NIVELES.includes(localStorage.getItem(CLAVE))) return;
  Obj.ponerCalidad(clasificarGPU(gpu));
  localStorage.setItem(ORIGEN, "auto");
  localStorage.removeItem(PROBADA);
  prueba = { desde: null, cuadros: 0 };
  marcarBotones();
}

// Cuadros por segundo: ventanas de 2 s; la prueba de los primeros segundos y el vigía. Se usa
// la MEDIANA del tiempo entre cuadros, no el promedio: un tirón suelto (el navegador ocupado,
// una captura de pantalla, guardar el show) no es lentitud de la tarjeta y no debe bajar nada.
let fps = 0, ventana = { desde: 0, pasos: [] }, lentas = 0, prueba = null, esperaVigia = 0;
const porSegundo = (pasos) => { const o = [...pasos].sort((a, b) => a - b); return 1000 / Math.max(1, o[o.length >> 1] || 1000); };

function medirCuadro(ahora) {
  // sólo se mide con la ventana a la vista y en uso: Chrome frena el dibujo de las ventanas de
  // atrás o tapadas y eso no es lentitud de la tarjeta
  const mirando = document.visibilityState === "visible" && document.hasFocus();
  if (!mirando || ventana.desde === 0 || ahora - ventana.ultimo > 500) {     // primer cuadro o volvió de una pausa
    ventana = { desde: ahora, pasos: [], ultimo: ahora };
    if (prueba) prueba.desde = null;
    return;
  }
  const paso = ahora - ventana.ultimo;
  ventana.pasos.push(paso); ventana.ultimo = ahora;
  if (prueba) {
    if (prueba.desde === null) prueba = { desde: ahora + 3000, pasos: [] };    // 3 s para calentar (sombreadores, texturas)
    else if (ahora >= prueba.desde) {
      prueba.pasos.push(paso);
      if (ahora - prueba.desde >= 4000) {
        const medido = porSegundo(prueba.pasos);
        prueba = null;
        const nivel = Obj.nivelCalidad();
        const minimo = nivel === "ultra" ? 45 : 28;
        if (nivel !== "basica" && medido < minimo) {
          bajarCalidad(`la prueba dio ${Math.round(medido)} cuadros por segundo`);
          prueba = { desde: null, pasos: [] };                       // probar de nuevo en el nivel nuevo
        } else {
          localStorage.setItem(PROBADA, gpu);
          C.avisar?.(`Calidad del 3D: ${NOMBRES[nivel]} (${resumirGPU()}, ${Math.round(medido)} cuadros/s)`);
        }
      }
    }
  }
  if (ahora - ventana.desde >= 2000) {
    fps = porSegundo(ventana.pasos);
    ventana = { desde: ahora, pasos: [], ultimo: ahora };
    // vigía: si anda muy lento 6 s seguidos (3 ventanas), baja solo y avisa
    if (!prueba && ahora > esperaVigia && Obj.nivelCalidad() !== "basica") {
      lentas = fps < 20 ? lentas + 1 : 0;
      if (lentas >= 3) bajarCalidad(`andaba a ${Math.round(fps)} cuadros por segundo`);
    }
  }
}

const NOMBRES = { basica: "Básica", alta: "Alta", ultra: "Ultra" };
const resumirGPU = () => (gpu.match(/ANGLE \([^,]*, (.*?)(?: \(0x[0-9a-f]+\))?(?: Direct3D| OpenGL| Vulkan|,|\)$)/i)?.[1]
  || gpu || "tarjeta desconocida").trim();

function bajarCalidad(motivo) {
  const i = Obj.NIVELES.indexOf(Obj.nivelCalidad());
  if (i <= 0) return;
  const nuevo = Obj.NIVELES[i - 1];
  Obj.ponerCalidad(nuevo);
  marcarBotones();
  lentas = 0;
  esperaVigia = performance.now() + 6000;
  C.avisar?.(`El 3D ${motivo}: la calidad bajó sola a ${NOMBRES[nuevo]}`);
  ctx?.reconstruir();
}

function marcarBotones() {
  const auto = esAuto();
  document.querySelectorAll("#calidad-3d [data-auto]").forEach((b) => {
    b.classList.toggle("activo", auto);
    b.title = `Elegir sola según la tarjeta de video${gpu ? ` (${resumirGPU()})` : ""} y los cuadros por segundo`;
  });
}

// ------------------------------------------------------------ contorno naranja

let contornos = [];
const naranja = new THREE.MeshBasicMaterial({ color: 0xff8a1f, side: THREE.BackSide });
const _caja = new THREE.Box3(), _tam = new THREE.Vector3(), _centro = new THREE.Vector3();

/** Contorno naranja alrededor de las luces elegidas en el programador (doble clic, o la lista). */
function marcarContornos(numeros) {
  for (const c of contornos) c.parent?.remove(c);
  contornos = [];
  if (!ctx) return;
  for (const l of ctx.luces()) {
    if (!numeros.includes(l.numero)) continue;
    const mallas = [];
    l.g.traverse((o) => {
      const m = o.material;
      if (!o.isMesh || o.isSprite || o.userData.contorno || !m || m.visible === false || m.transparent || m.isShaderMaterial) return;
      mallas.push(o);
    });
    for (const o of mallas) {
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      o.geometry.boundingBox.getSize(_tam);
      if (Math.min(_tam.x, _tam.y, _tam.z) < 0.002) continue;   // discos y planos: no tienen volumen
      o.geometry.boundingBox.getCenter(_centro);
      // un poco más grande que la pieza (2 cm de cada lado) y del revés: se ve sólo el borde
      const e = 0.018, k = new THREE.Vector3(1 + 2 * e / _tam.x, 1 + 2 * e / _tam.y, 1 + 2 * e / _tam.z);
      const c = new THREE.Mesh(o.geometry, naranja);
      c.scale.copy(k);
      c.position.set(_centro.x * (1 - k.x), _centro.y * (1 - k.y), _centro.z * (1 - k.z));
      c.userData.contorno = true;
      c.castShadow = c.receiveShadow = false;
      c.raycast = () => {};
      o.add(c);
      contornos.push(c);
    }
  }
}

// ----------------------------------------------------------------- armado

let techoMalla = null, pisoMalla = null;

/** Después de cada armado (escenario.js, reconstruir): techo, piso, reflejo, halos, contornos. */
export function alArmar() {
  if (!ctx) return;
  const esc = ctx.esc(), mundo = ctx.mundo(), lugar = esc.lugar, refs = ctx.lugarRefs;
  const q = ajuste();
  // techo del lugar: las luces pegan en él como en el piso (sólo con paredes)
  techoMalla = null;
  if (lugar.paredes !== false && lugar.techo !== false && refs.pared) {
    techoMalla = new THREE.Mesh(new THREE.PlaneGeometry(lugar.ancho, lugar.fondo), refs.pared);
    techoMalla.rotation.x = Math.PI / 2;                    // mira hacia abajo: desde arriba (planta) no tapa
    techoMalla.position.y = lugar.alto;
    techoMalla.receiveShadow = ctx.renderer.shadowMap.enabled;
    techoMalla.castShadow = false;
    mundo.add(techoMalla);
  }
  // piso de escenario: con reflejo, mate (el brillo lo pone el reflejo); sin reflejo, satinado
  // para que devuelva el brillo de los focos (la aproximación barata de Básica)
  pisoMalla = null;
  if (refs.piso) {
    refs.piso.roughness = q.reflejo ? 0.7 : 0.38;
    refs.piso.metalness = q.reflejo ? 0.05 : 0.22;
    pisoMalla = mundo.children.find((o) => o.isMesh && o.material === refs.piso) || null;
  }
  if (q.reflejo) {
    espejo ||= new Espejo();
    espejo.medida(lugar.ancho, lugar.fondo);
    if (!espejo.malla.parent) ctx.escena.add(espejo.malla);
  } else if (espejo?.malla.parent) espejo.malla.parent.remove(espejo.malla);
  // halos en las lentes
  halos = [];
  const conos = [];
  mundo.traverse((o) => { if (o.isMesh && o.material?.userData?.haz) conos.push(o); });
  // los haces cruzan medio salón: tocarlos no es tocar la luz (ni tapan lo que hay detrás)
  for (const cono of conos) cono.raycast = () => {};
  if (q.halo) {
    for (const cono of conos) {
      const s = halo();
      s.position.copy(cono.position);
      cono.parent.add(s);
      halos.push({ sprite: s, cono });
    }
  }
  marcarContornos(C.programador?.seleccion() || []);
}

// ------------------------------------------------------------------ cuadro

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _dir = new THREE.Vector3(), _hacia = new THREE.Vector3();

/** Un cuadro: reflejo, halos, niebla y el dibujo (reemplaza renderer.render de escenario.js). */
export function dibujar(t) {
  const { renderer, escena, camara } = ctx;
  const q = ajuste(), esc = ctx.esc();
  medirCuadro(performance.now());
  U.uT.value = t;
  U.uDensidad.value = fuerzaHumo(esc ? esc.humo : 45);
  U.uRuido.value = q.ruido;
  U.uNucleo.value = q.nucleo;
  if (halos.length) {
    camara.getWorldPosition(_b);
    for (const { sprite, cono } of halos) {
      const u = cono.material.uniforms;
      const nivel = cono.visible ? u.uFuerza.value / Math.max(0.001, U.uDensidad.value) : 0;
      sprite.visible = nivel > 0.01 && cono.parent.visible !== false;
      if (!sprite.visible) continue;
      // brilla más mirado de frente a la lente
      cono.getWorldPosition(_a);
      _dir.set(0, 0, 1).transformDirection(cono.matrixWorld);
      const frente = Math.max(0, _dir.dot(_hacia.subVectors(_b, _a).normalize()));
      const k = (0.25 + 0.75 * frente * frente * frente) * Math.min(1.4, nivel);
      sprite.material.color.copy(u.uColor.value).multiplyScalar(k * (1 + q.nucleo));
      sprite.scale.setScalar(q.halo * (0.55 + 0.45 * Math.min(1, nivel)));
    }
  }
  if (espejo && espejo.malla.parent) {
    const refs = ctx.lugarRefs;
    espejo.malla.material.uniforms.uFuerza.value = ctx.modoVista() === "show" ? 0.42 : 0.2;
    const ocultar = [refs.grilla, pisoMalla].filter(Boolean);
    espejo.actualizar(renderer, escena, camara, q.reflejo, ocultar);
  }
  if (sosteniendo && anillo) {
    const f = Math.min(1, (performance.now() - sosteniendo.desde) / ESPERA_SOSTENER);
    anillo.scale.setScalar(0.2 + 0.8 * f);
    anillo.material.opacity = 0.35 + 0.6 * f;
  }
  renderer.render(escena, camara);
}

// ------------------------------------------------------- imán y alineación

const PUNTAS = {
  truss: (s) => [[-s.barra / 2, 0], [s.barra / 2, 0]],
  portico: (s) => [[-s.barra / 2, 0], [s.barra / 2, 0]],
  truss_l: (s) => [[-s.barra / 2, 0], [s.barra / 2, s.brazo || 2]],
  semiaro: (s) => [[-s.barra / 2, 0], [s.barra / 2, 0]],
};
const IMAN = 0.6, LINEA = 0.15;

/** Punta local [x, z] de una estructura → mundo (giro como en escenario.js: rotation.y). */
function aMundo(s, [lx, lz]) {
  const g = rad(s.giro || 0), c = Math.cos(g), sn = Math.sin(g);
  return [s.x + lx * c + lz * sn, s.z - lx * sn + lz * c];
}

let guias = null, pila = null;

function limpiarGuias() {
  if (guias) { guias.parent?.remove(guias); guias.traverse((o) => { o.geometry?.dispose(); }); }
  guias = null;
}

function guia(puntos, color = 0x36d6c3) {
  guias ||= new THREE.Group();
  if (!guias.parent) ctx.escena.add(guias);
  const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(puntos.map(([x, z]) => new THREE.Vector3(x, 0.02, z))),
    new THREE.LineDashedMaterial({ color, dashSize: 0.2, gapSize: 0.12, depthTest: false, transparent: true }));
  l.computeLineDistances();
  l.renderOrder = 6;
  guias.add(l);
}

function marcaUnion(x, y, z) {
  guias ||= new THREE.Group();
  if (!guias.parent) ctx.escena.add(guias);
  const m = new THREE.Mesh(new THREE.SphereGeometry(0.12, 16, 10), new THREE.MeshBasicMaterial({ color: 0x36d6c3, transparent: true, opacity: 0.7, depthTest: false }));
  m.position.set(x, y, z); m.renderOrder = 6;
  guias.add(m);
}

/** Imán de puntas: el truss que se arrastra se engancha en la punta de otro (y toma su altura). */
function imanTruss(el, soportes) {
  let mejor = null;
  for (const o of soportes) {
    if (o === el || !PUNTAS[o.tipo]) continue;
    PUNTAS[el.tipo](el).forEach((pm, i) => {
      const [mx, mz] = aMundo(el, pm);
      for (const po of PUNTAS[o.tipo](o)) {
        const [ox, oz] = aMundo(o, po);
        const d = Math.hypot(ox - mx, oz - mz);
        if (d < IMAN && (!mejor || d < mejor.d)) mejor = { d, o, i, ox, oz };
      }
    });
  }
  if (!mejor) return false;
  const { o, i, ox, oz } = mejor;
  // a escuadra o en línea con el otro si está cerca (12°)
  const rel = ((((el.giro || 0) - (o.giro || 0)) % 360) + 540) % 360 - 180;
  const escuadra = Math.round(rel / 90) * 90;
  if (Math.abs(rel - escuadra) < 12) el.giro = ((Math.round((o.giro || 0) + escuadra) + 540) % 360) - 180;
  const [mx, mz] = aMundo(el, PUNTAS[el.tipo](el)[i]);
  el.x = Math.round((el.x + ox - mx) * 1000) / 1000;
  el.z = Math.round((el.z + oz - mz) * 1000) / 1000;
  if (el.tipo !== "portico" && o.tipo !== "portico") el.altura = o.altura;    // mismo nivel para que encastren
  marcaUnion(ox, (o.altura || 0) + 0.15, oz);
  return true;
}

// subs: medidas como en escenario-objetos.js (armarSub)
const medidaSub = (o) => ({ a: o.ancho > 0 ? o.ancho : 0.6 * (o.escala || 1), h: o.alto > 0 ? o.alto : 0.7 * (o.escala || 1),
                            f: o.fondo > 0 ? o.fondo : 0.75 * (o.escala || 1) });
const mismaPila = (a, b) => Math.abs(a.x - b.x) < 0.02 && Math.abs(a.z - b.z) < 0.02;

/** Subs: arriba de otro (se apila) o al costado, pegado y alineado. */
function imanSub(el, objetos) {
  const yo = medidaSub(el);
  for (const b of objetos) {
    if (b === el || b.tipo !== "sub" || pila?.subs.includes(b)) continue;
    const mb = medidaSub(b);
    const g = rad(b.giro || 0), c = Math.cos(g), s = Math.sin(g);
    const dx = el.x - b.x, dz = el.z - b.z;
    const lx = dx * c - dz * s, lz = dx * s + dz * c;         // en las coordenadas del sub «b»
    if (Math.abs(lx) < mb.a * 0.45 && Math.abs(lz) < mb.f * 0.45) {
      // arriba: misma huella, sobre el más alto de esa pila
      const tope = Math.max(...objetos.filter((o) => o.tipo === "sub" && o !== el && !pila?.subs.includes(o) && mismaPila(o, b))
        .map((o) => (o.elevacion || 0) + medidaSub(o).h));
      Object.assign(el, { x: b.x, z: b.z, giro: b.giro || 0, elevacion: Math.round(tope * 1000) / 1000 });
      marcaUnion(b.x, tope, b.z);
      return true;
    }
    const lado = (yo.a + mb.a) / 2;
    if (Math.abs(lz) < 0.25 && Math.abs(Math.abs(lx) - lado) < 0.25) {
      const nx = Math.sign(lx) * lado;                          // al costado, misma línea de frente
      el.x = Math.round((b.x + nx * c) * 1000) / 1000;
      el.z = Math.round((b.z - nx * s) * 1000) / 1000;
      el.giro = b.giro || 0;
      el.elevacion = b.elevacion || 0;
      guia([[b.x - c * 4, b.z + s * 4], [b.x + c * 4, b.z - s * 4]]);
      return true;
    }
  }
  el.elevacion = 0;
  return false;
}

/** Que se pegue a la línea (x o z) de otra cosa cercana, con una guía punteada. */
function alinear(el, otros) {
  const { ancho, fondo } = ctx.esc().lugar;
  let mx = null, mz = null;
  for (const o of otros) {
    if (typeof o.x !== "number") continue;
    const ox = o.x, oz = o.z ?? 0;
    const dx = Math.abs(el.x - ox), dz = Math.abs(el.z - oz);
    if (dx < LINEA && (!mx || dx < mx.d)) mx = { d: dx, v: ox, z: oz };
    if (dz < LINEA && (!mz || dz < mz.d)) mz = { d: dz, v: oz, x: ox };
  }
  if (mx) { el.x = mx.v; guia([[mx.v, -fondo / 2], [mx.v, fondo / 2]]); }
  if (mz) { el.z = mz.v; guia([[-ancho / 2, mz.v], [ancho / 2, mz.v]]); }
}

/**
 * Mientras se arrastra (escenario.js, modo «mover»), después de calcular x/z con el mouse:
 * imán de puntas del truss, subs apilados o alineados, o la línea de los otros. Alt = libre.
 */
export function imantar(el, alt) {
  if (!ctx || !el) return;
  limpiarGuias();
  const esc = ctx.esc();
  const objetos = esc.objetos || [];
  // al arrastrar un sub, los que tiene encima van con él
  if (!pila || pila.id !== el.id) {
    pila = { id: el.id, subs: [] };
    // dónde estaba antes de arrastrar: lo último guardado (el mouse ya lo movió en este cuadro)
    const antes = C.ultimoEstado?.escenario?.objetos?.find((o) => o.id === el.id);
    if (el.tipo === "sub" && objetos.includes(el) && antes) {
      pila.subs = objetos.filter((o) => o !== el && o.tipo === "sub" && mismaPila(o, antes) && (o.elevacion || 0) > (antes.elevacion || 0))
        .map((o) => Object.assign(o, { _dy: (o.elevacion || 0) - (antes.elevacion || 0) }));
    }
  }
  if (!alt) {
    let listo = false;
    if (esc.soportes.includes(el) && PUNTAS[el.tipo]) listo = imanTruss(el, esc.soportes);
    if (!listo && el.tipo === "sub" && objetos.includes(el)) listo = imanSub(el, objetos);
    if (!listo) alinear(el, [...esc.soportes, ...objetos, ...(esc.tarimas || [])].filter((o) => o !== el && !pila.subs.includes(o)));
  } else if (el.tipo === "sub") el.elevacion = 0;
  for (const o of pila.subs) Object.assign(o, { x: el.x, z: el.z, giro: el.giro || 0, elevacion: (el.elevacion || 0) + o._dy });
}

/** Al soltar: sacar las guías. */
export function soltarArrastre() {
  limpiarGuias();
  if (pila) for (const o of pila.subs) delete o._dy;
  pila = null;
}

// ---------------------------------------------------------------- ratón

const ESPERA_SOSTENER = 1000;
let sosteniendo = null, siguiendo = false, anillo = null;
let ultimoEnvio = 0, envioPendiente = null;

/** Lo que hay bajo el puntero: { luz } o { elemento } (estructura, módulo u objeto) o null. */
function bajoPuntero(ev) {
  ctx.punteroA(ev);
  const rayo = ctx.rayo;
  // el cuerpo de la luz, no sus haces, halos ni rayos de láser (cruzan medio salón)
  const luz = rayo.intersectObjects(ctx.luces().map((l) => l.g), true)
    .find((h) => !h.object.isSprite && !h.object.isLine && !h.object.material?.userData?.haz);
  if (luz) {
    let g = luz.object;
    while (g && g.userData.numero === undefined) g = g.parent;
    if (g) return { luz: g.userData.numero };
  }
  // todo lo que hay en esa línea (el truss se toca con un margen grande: puede haber varios)
  const elementos = [];
  for (const h of [...rayo.intersectObjects(ctx.tripodes(), true), ...rayo.intersectObjects(ctx.tarimasObj(), true)]) {
    let g = h.object;
    while (g && !g.userData.soporte) g = g.parent;
    if (g && !elementos.includes(g.userData.soporte)) elementos.push(g.userData.soporte);
  }
  return elementos.length ? { elemento: elementos[0], elementos } : null;
}

function apuntarLimitado(ev) {
  const punto = { clientX: ev.clientX, clientY: ev.clientY };
  const resto = 120 - (performance.now() - ultimoEnvio);      // como mucho ~8 por segundo
  clearTimeout(envioPendiente);
  if (resto <= 0) { ultimoEnvio = performance.now(); ctx.apuntarA(punto); }
  else envioPendiente = setTimeout(() => { ultimoEnvio = performance.now(); ctx.apuntarA(punto); }, resto);
}

function cancelarSostener() {
  if (sosteniendo) clearTimeout(sosteniendo.reloj);
  sosteniendo = null;
  if (anillo) anillo.visible = false;
}

function enlazarRaton() {
  const lienzo = ctx.renderer.domElement, controles = ctx.controles;
  // ---- doble clic: marcar la luz o volver a la vista del público
  lienzo.addEventListener("dblclick", (ev) => {
    if (ctx.apuntando()) return;
    const algo = bajoPuntero(ev);
    if (algo?.luz !== undefined) {
      if (solo3d()) return;
      C.programador?.seleccionar(algo.luz, false);
      ctx.mostrarPanel("programar");
      const e = (C.ultimoEstado?.patch || []).find((x) => x.numero === algo.luz);
      C.avisar?.(`${e ? `«${e.nombre}»` : `Luz ${algo.luz}`} marcada y elegida en el programador`);
    } else if (!algo) {
      ctx.ponerCamara("publico");
    }
  });
  // ---- mantener apretado 1 s el piso: las cabezas elegidas apuntan ahí y siguen al mouse
  lienzo.addEventListener("pointerdown", (ev) => {
    cancelarSostener();
    if (ev.button !== 0 || solo3d() || ctx.apuntando() || !controles.enabled) return;   // arrastrando algo: no
    const algo = bajoPuntero(ev);
    if (algo?.luz !== undefined || (algo?.elemento && !ctx.tarimasObj().some((g) => g.userData.soporte === algo.elemento))) return;
    const p = new THREE.Vector3();
    if (!ctx.rayo.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), p)) return;
    if (!anillo) {
      anillo = new THREE.Mesh(new THREE.RingGeometry(0.16, 0.22, 40),
        new THREE.MeshBasicMaterial({ color: 0xff8a1f, side: THREE.DoubleSide, depthTest: false, transparent: true }));
      anillo.rotation.x = -Math.PI / 2; anillo.renderOrder = 6;
      ctx.escena.add(anillo);
    }
    anillo.position.set(p.x, ctx.pisoEn(p.x, p.z) + 0.02, p.z);
    anillo.visible = true;
    sosteniendo = { x: ev.clientX, y: ev.clientY, desde: performance.now(), id: ev.pointerId };
    sosteniendo.reloj = setTimeout(() => {
      if (!sosteniendo) return;
      const { x, y, id } = sosteniendo;
      cancelarSostener();
      siguiendo = true;
      controles.enabled = false;                              // la cámara queda quieta mientras se apunta
      try { lienzo.setPointerCapture(id); } catch { /* ya se soltó */ }
      lienzo.style.cursor = "crosshair";
      ultimoEnvio = 0;
      apuntarLimitado({ clientX: x, clientY: y });
    }, ESPERA_SOSTENER);
  });
  lienzo.addEventListener("pointermove", (ev) => {
    if (sosteniendo && Math.hypot(ev.clientX - sosteniendo.x, ev.clientY - sosteniendo.y) > 7) cancelarSostener();
    if (siguiendo) apuntarLimitado(ev);
  });
  const soltar = () => {
    cancelarSostener();
    if (!siguiendo) return;
    siguiendo = false;
    controles.enabled = true;
    lienzo.style.cursor = "";
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
  // ---- rueda sobre lo elegido (o sobre una luz marcada): cambia la altura
  let repintar = null, ocultarMedida = null;
  lienzo.parentElement.addEventListener("wheel", (ev) => {
    if (solo3d() || ev.target !== lienzo || !ctx.esc()) return;
    const algo = bajoPuntero(ev);
    if (!algo) return;
    const esc = ctx.esc();
    let el = null;
    if (algo.luz !== undefined && (C.programador?.seleccion() || []).includes(algo.luz)) {
      const m = esc.montajes[String(algo.luz)];
      el = m && esc.soportes.find((s) => s.id === m.soporte);
    } else if (algo.elementos?.includes(ctx.elegido())) el = ctx.buscarElemento(ctx.elegido());
    if (!el) return;
    const delta = -Math.sign(ev.deltaY || ev.deltaX);
    if (!delta) return;
    const paso = ev.shiftKey ? 0.02 : 0.1;
    const r = (v) => Math.round(v * 100) / 100;
    const alto = esc.lugar.alto;
    let texto;
    if (esc.tarimas.includes(el)) {
      el.alto = r(Math.max(0.05, Math.min(2, el.alto + delta * paso / 2)));
      texto = `${el.nombre} · alto ${el.alto.toFixed(2)} m`;
    } else if ((esc.objetos || []).includes(el)) {
      if (el.tipo === "pantalla_led") {
        el.altura = r(Math.max(0, Math.min(alto - 0.5, (el.altura > 0 ? el.altura : 1.2) + delta * paso)));
      } else if (el.tipo === "line_array") {
        el.altura = r(Math.max(1.5, Math.min(alto - 0.1, (el.altura > 0 ? el.altura : Math.min(alto - 0.4, 4.5)) + delta * paso)));
      } else return;                                          // lo demás va en el piso: la rueda acerca
      texto = `${el.nombre} · altura ${el.altura.toFixed(2)} m`;
    } else {
      el.altura = r(Math.max(0.3, Math.min(alto - 0.05, el.altura + delta * paso)));
      ctx.recalcularDesplazamientos();
      texto = `${el.nombre} · altura ${el.altura.toFixed(2)} m${algo.luz !== undefined ? " (la estructura de la luz)" : ""}`;
    }
    ev.preventDefault();
    ev.stopPropagation();                                     // que la cámara no se acerque
    ctx.reconstruir();
    ctx.guardarPronto();
    const caja = $("medida-3d");
    if (caja) { caja.hidden = false; caja.textContent = `${texto} · rueda: ±10 cm (Shift ±2 cm)`; }
    clearTimeout(ocultarMedida); ocultarMedida = setTimeout(() => { if (caja) caja.hidden = true; }, 1600);
    clearTimeout(repintar); repintar = setTimeout(() => ctx.pintarArmado(), 400);
  }, { capture: true, passive: false });
}

// ------------------------------------------- ventana aparte y pantalla completa

/** El 3D solo en otra ventana (proyector o 2.º monitor); si ya hay permiso, en la otra pantalla. */
export async function abrirVentana() {
  let opciones = "width=1280,height=760";
  try {
    const permiso = await navigator.permissions?.query({ name: "window-management" });
    if (permiso?.state === "granted" && window.getScreenDetails) {
      const d = await window.getScreenDetails();
      const otra = d.screens.find((s) => s !== d.currentScreen);
      if (otra) opciones = `left=${otra.availLeft},top=${otra.availTop},width=${otra.availWidth},height=${otra.availHeight}`;
    }
  } catch { /* navegador sin el permiso: ventana común */ }
  const w = window.open("/#solo-3d", "controldmx-3d", opciones);
  if (!w) C.avisar?.("El navegador bloqueó la ventana: permití las ventanas emergentes para esta página");
}

async function pantallaCompleta(enOtra = false) {
  const lienzo = $("lienzo");
  if (document.fullscreenElement && !enOtra) { await document.exitFullscreen(); return; }
  try {
    let opciones = {};
    if (enOtra && window.getScreenDetails) {
      const d = await window.getScreenDetails();             // pide el permiso la primera vez
      const otra = d.screens.find((s) => s !== d.currentScreen);
      if (!otra) { C.avisar?.("No hay otra pantalla conectada"); return; }
      opciones = { screen: otra };
    }
    await lienzo.requestFullscreen(opciones);
  } catch (err) {
    C.avisar?.(enOtra ? "No se pudo pasar a la otra pantalla: tocá el botón de nuevo (el navegador pide permiso la primera vez)"
      : `No se pudo poner en pantalla completa: ${err.message}`);
  }
}

// la barra de arriba se esconde sola en la ventana aparte y en pantalla completa
let dormir = null;
function despertarBarra() {
  const lienzo = $("lienzo");
  if (!lienzo) return;
  lienzo.classList.remove("barra-dormida");
  clearTimeout(dormir);
  if (solo3d() || document.fullscreenElement === lienzo) dormir = setTimeout(() => lienzo.classList.add("barra-dormida"), 2500);
}

function enlazarBotones() {
  $("completa-3d")?.addEventListener("click", () => pantallaCompleta(false));
  $("otra-pantalla-3d")?.addEventListener("click", () => pantallaCompleta(true));
  if ($("otra-pantalla-3d")) $("otra-pantalla-3d").hidden = !(window.screen.isExtended && window.getScreenDetails);
  document.addEventListener("fullscreenchange", () => {
    const en = document.fullscreenElement === $("lienzo");
    if ($("completa-3d")) $("completa-3d").textContent = en ? "Salir de pantalla completa" : "Pantalla completa";
    despertarBarra();
  });
  $("lienzo")?.addEventListener("pointermove", despertarBarra);
  despertarBarra();
  // calidad: elegir a mano deja de ser automática; «Auto» vuelve a detectar y probar
  document.querySelectorAll("#calidad-3d [data-calidad]").forEach((b) => b.addEventListener("click", () => {
    localStorage.setItem(ORIGEN, "manual");
    prueba = null;
    marcarBotones();
  }));
  document.querySelectorAll("#calidad-3d [data-auto]").forEach((b) => b.addEventListener("click", () => {
    localStorage.setItem(ORIGEN, "auto");
    detectarCalidad(true);
    C.avisar?.(`Calidad automática: ${NOMBRES[Obj.nivelCalidad()]} para ${resumirGPU()}; probando cuadros por segundo…`);
    ctx?.reconstruir();
  }));
  marcarBotones();
}
enlazarBotones();

// ------------------------------------------------------------------ inicio

/**
 * Lo llama escenario.js al crear el dibujo. ctx: renderer, escena, camara, controles, rayo,
 * lugarRefs y funciones: esc, mundo, luces, tripodes, tarimasObj, elegido, buscarElemento,
 * reconstruir, pintarArmado, guardarPronto, ponerCamara, apuntarA, apuntando, punteroA,
 * mostrarPanel, recalcularDesplazamientos, pisoEn, modoVista.
 */
export function iniciar(c) {
  ctx = c;
  enlazarRaton();
  window.addEventListener("dmx-seleccion", (ev) => marcarContornos(ev.detail));
  if (esAuto() && localStorage.getItem(PROBADA) !== gpu) prueba = { desde: null, cuadros: 0 };
  window.ControlDMX._sala = {
    fps: () => fps, nivel: () => Obj.nivelCalidad(), gpu: () => gpu, clasificarGPU, espejo: () => espejo, esc: () => ctx.esc(),
    // para diagnóstico: ms por cuadro dibujando «n» cuadros seguidos y esperando a la tarjeta
    medir(n = 60) {
      const gl = ctx.renderer.getContext(), t0 = performance.now();
      for (let i = 0; i < n; i++) { dibujar(U.uT.value + 1 / 60); gl.finish(); }
      return (performance.now() - t0) / n;
    },
  };
}
