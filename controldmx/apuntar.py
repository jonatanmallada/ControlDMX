"""
«Un solo punto» (pedido 2026-12-18): pan y tilt para que todas las cabezas móviles
elegidas apunten a un mismo punto del escenario.

La cuenta usa la misma geometría que dibuja el escenario 3D (web\\escenario.js), así el
haz del 3D cae donde se tocó:

- dónde está la luz (``colocacion``, copia de armarEquipo() del 3D): estructura (x, z,
  giro, altura) de cualquier tipo —trípode, torre, pórtico, truss recto, truss en L, aro,
  semiaro y escenario de truss con techo—, lugar en la estructura (en la L, en el aro y en
  el techo la posición también se corre hacia el público y la luz mira según el tramo o
  el ángulo del aro: ``desplazamiento_z`` y ``giro_posicion`` de escenario.punto_montaje),
  lado superior (apoyada) o inferior (colgada, dada vuelta), giro e inclinación propios
  del montaje; la base de la estructura sube si está parada sobre un módulo de escenario;
- cómo gira: pan alrededor del eje vertical de la luz y tilt de la cabeza, con los
  recorridos del perfil (``pan_grados`` / ``tilt_grados``) y ``invertir_pan/tilt`` del
  montaje. Con DMX 128 la luz está en el centro de cada recorrido.

Coordenadas en metros como en escenario.py: x a la derecha (vista desde el público),
y hacia arriba, z hacia el público.

Modelos de cabeza (los mismos del 3D):

- «doble_cara» (Double-Face): con tilt 128 la cara 1 mira al techo; tilt positivo la
  lleva hacia el público. Con 190° de tilt, parada no llega al piso con la cara 1: ahí
  apunta la cara 2 (wash), que mira para el otro lado. Cuenta exacta.
- cabeza clásica («spot», «wash», «beam», «seguidor»; base + yugo + cabeza, desde
  2026-12-18 la de cualquier cabeza móvil que no sea doble cara ni doble cabeza): misma
  cuenta que la cara 1 de la Double-Face, eje del tilt a ALTURA_EJE sobre la base, tilt 128
  al techo; recorridos por defecto 540° × 270°.
- «doble_cabeza» (el aparato de dos cubos; forma en el perfil o deducida, ver formas.py): un pan para las dos y un
  tilt por cubo («Cabeza 1» a la izquierda, «Cabeza 2» a la derecha); cada cubo gira
  sobre un eje inclinado ``angulo_ejes_grados`` sobre la horizontal y tiene varias caras.
  Un cubo sólo puede tirar haces dentro del plano perpendicular a su eje: con los ejes
  inclinados (30°) los dos planos se abren en X y casi nunca hay un pan que deje el punto
  en los dos a la vez (sólo los puntos a la altura donde se cruzan los planos, ~16 cm
  sobre los cubos en el marco de la luz). Se elige:
  si con un pan los dos haces quedan a menos de 15 cm (ejes derechos: planos paralelos a
  17 cm), se reparte; si no, un cubo pega justo y el otro cruza lo más cerca posible
  (repartir dejaría a los dos a metros del punto, sin iluminarlo ninguno). Cada cubo usa su
  tilt (canal propio) para quedar lo más cerca; el error que queda se devuelve en metros y
  se avisa. Si el perfil tiene un solo tilt para los dos cubos, se busca el tilt común.
  Con ejes a 30° ningún cubo apunta a más de 60° de la horizontal (casi debajo o encima).

La «inclinación» del montaje se aplica también a las cabezas (cuerpo inclinado hacia
adelante, como en el 3D desde 2026-12-18); ``tilt_base`` sólo dice adónde miran en reposo
(escenas automáticas, que lo corrigen por la inclinación con ``compensar_inclinacion``) y
no cambia esta cuenta. La salida es DMX de 8 bits (pasos de ~1,4°
en 360°); si el perfil tiene canales finos también se llenan. El error que se informa ya
incluye ese redondeo.
"""

import math

from .formas import CABEZAS_CLASICAS, deducir_forma

LADO_TRUSS = 0.29
CABEZAS = ("Cabeza 1", "Cabeza 2")      # nombres de los cubos en el 3D (izquierda, derecha)
LADO_CUBO = 0.1                          # arista del cubo de la doble cabeza
BOCA_CUBO = (0.0, 0.012, LADO_CUBO / 2 + 0.002)   # dónde sale el haz en cada cara (3D)
AVISO_METROS = 0.10                      # hasta cuánto se cuenta que un haz pega en el punto


# ------------------------------------------------------------- matrices 3×3

def _ry(a: float) -> tuple:
    c, s = math.cos(a), math.sin(a)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def _rx(a: float) -> tuple:
    c, s = math.cos(a), math.sin(a)
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def _rz(a: float) -> tuple:
    c, s = math.cos(a), math.sin(a)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def _mm(a: tuple, b: tuple) -> tuple:
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _mv(m: tuple, v) -> tuple:
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def _t(m: tuple) -> tuple:
    return tuple(tuple(m[j][i] for j in range(3)) for i in range(3))


def _sumar(a, b) -> tuple:
    return tuple(x + y for x, y in zip(a, b))


def _restar(a, b) -> tuple:
    return tuple(x - y for x, y in zip(a, b))


def _escalar(v, k: float) -> tuple:
    return tuple(x * k for x in v)


def _punto(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def _largo(v) -> float:
    return math.sqrt(sum(x * x for x in v))


def distancia_a_haz(punto, origen, direccion) -> float:
    """Metros entre el punto y el haz (semirrecta desde origen); si queda detrás, al origen."""
    u = _escalar(direccion, 1 / _largo(direccion))
    d = _restar(punto, origen)
    t = max(0.0, _punto(d, u))
    return _largo(_restar(d, _escalar(u, t)))


# ------------------------------------------------------------ piso y tarimas

def _contorno(t: dict) -> list:
    """Mismo contorno que contornoTarima() del 3D (x a la derecha, z hacia el público)."""
    a, f = t["ancho"] / 2, t["fondo"] / 2
    forma = t.get("forma") or "rectangular"
    if forma == "redonda":
        return [(math.cos(i / 48 * 2 * math.pi) * a, math.sin(i / 48 * 2 * math.pi) * f) for i in range(48)]
    if forma == "semicirculo":
        return [(math.cos(math.pi - i / 32 * math.pi) * a, -f + math.sin(math.pi - i / 32 * math.pi) * 2 * f)
                for i in range(33)]
    if forma in ("hexagonal", "octogonal"):
        n = 6 if forma == "hexagonal" else 8
        k = math.cos(math.pi / n)
        return [(math.cos(i / n * 2 * math.pi + math.pi / n) * a / k, math.sin(i / n * 2 * math.pi + math.pi / n) * f / k)
                for i in range(n)]
    if forma == "trapecio":
        return [(-a, -f), (a, -f), (a * 0.62, f), (-a * 0.62, f)]
    return [(-a, -f), (a, -f), (a, f), (-a, f)]


def _dentro(px: float, pz: float, p: list) -> bool:
    dentro = False
    j = len(p) - 1
    for i in range(len(p)):
        if (p[i][1] > pz) != (p[j][1] > pz) and \
                px < (p[j][0] - p[i][0]) * (pz - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]:
            dentro = not dentro
        j = i
    return dentro


def piso_en(escenario: dict, x: float, z: float) -> float:
    """Altura del piso en (x, z): la del módulo de escenario más alto que haya ahí, o 0."""
    alto = 0.0
    lugar = escenario.get("lugar", {})
    for t in escenario.get("tarimas") or []:
        if not (t.get("ancho", 0) > 0 and t.get("fondo", 0) > 0 and t.get("alto", 0) > 0):
            continue
        cx = t.get("x", 0.0)
        cz = t.get("z", -lugar.get("fondo", 0) / 2 + t["fondo"] / 2)
        giro = math.radians(t.get("giro", 0) or 0)
        dx, dz = x - cx, z - cz
        c, s = math.cos(-giro), math.sin(-giro)
        if _dentro(dx * c + dz * s, -dx * s + dz * c, _contorno(t)):
            alto = max(alto, float(t["alto"]))
    return alto


# --------------------------------------------------------- pose de cada luz

def colocacion(soporte: dict, montaje: dict, base: float = 0.0) -> tuple:
    """(posición, rotación) del grupo de la luz, copia de armarEquipo() en web\\escenario.js.

    Sirve para todas las estructuras: torre (frente/dorso, por nivel), trípode, pórtico y
    las de truss (recto, L, aro, semiaro, techo). En las de truss la luz va arriba del
    cordón (altura + lado del truss) o colgada abajo, corrida hacia el público
    «desplazamiento_z» y girada «giro_posicion» según el tramo o el ángulo del aro.
    «base» = altura del piso donde está parada la estructura."""
    from .escenario import SEPARACION_PISO, punto_montaje
    s, m = soporte, montaje
    inferior = m.get("lado") == "inferior"
    giro_s = math.radians(s.get("giro", 0) or 0)
    giro_m = float(m.get("giro", 0) or 0)
    tipo = s.get("tipo") or "tripode"
    if m.get("lado") == "piso":
        # uplight: en el piso (altura «base»; pose() la corrige con el piso de ese punto),
        # SEPARACION_PISO delante de la posición, hacia donde mira ella
        if tipo == "torre":
            dx, dz, giro_p = 0.0, 0.0, 0.0
        elif "desplazamiento" in m and "desplazamiento_z" in m and "giro_posicion" in m:
            dx, dz, giro_p = m["desplazamiento"], m["desplazamiento_z"] or 0, m["giro_posicion"] or 0
        else:
            dx, dz, giro_p = punto_montaje(s, int(m.get("posicion", 1) or 1))
        gp = math.radians(float(giro_p))
        local = _mv(_ry(giro_s), (float(dx) + SEPARACION_PISO * math.sin(gp), 0.0,
                                  float(dz) + SEPARACION_PISO * math.cos(gp)))
        return (s["x"] + local[0], base, s["z"] + local[2]), _ry(giro_s + math.radians(giro_m + float(giro_p)))
    if tipo == "torre":
        local = (0.0, float(m.get("altura", s["altura"])) - 0.1, (-1 if inferior else 1) * (LADO_TRUSS / 2 + 0.05))
        rot = _ry(giro_s + math.radians(giro_m) + (math.pi if inferior else 0.0))
    else:
        if "desplazamiento" in m and "desplazamiento_z" in m and "giro_posicion" in m:
            dx, dz, giro_p = m["desplazamiento"], m["desplazamiento_z"] or 0, m["giro_posicion"] or 0
        else:                                       # montaje sin los derivados: se calculan
            dx, dz, giro_p = punto_montaje(s, int(m.get("posicion", 1) or 1))
            dx = m.get("desplazamiento", dx)
        extra = (-0.02 if inferior else LADO_TRUSS + 0.02) if tipo != "tripode" else (-0.03 if inferior else 0.02)
        local = (float(dx), float(s["altura"]) + extra, float(dz))
        rot = _ry(giro_s + math.radians(giro_m + float(giro_p)))
        if inferior:
            rot = _mm(rot, _rz(math.pi))                    # colgada: dada vuelta
    local = _mv(_ry(giro_s), local)
    return (s["x"] + local[0], base + local[1], s["z"] + local[2]), rot


def pose(escenario: dict, numero) -> tuple:
    """(posición, rotación) del grupo de la luz montada, igual que armarEquipo() del 3D.
    Devuelve None si la luz no está montada."""
    m = (escenario.get("montajes") or {}).get(str(numero))
    if not m:
        return None
    s = next((x for x in escenario.get("soportes", []) if x["id"] == m.get("soporte")), None)
    if not s:
        return None
    if m.get("lado") == "piso":                         # uplight: el piso de donde está la luz
        (x, _, z), rot = colocacion(s, m, 0.0)
        return (x, piso_en(escenario, x, z), z), rot
    return colocacion(s, m, piso_en(escenario, s["x"], s["z"]))


def pose_cabeza(escenario: dict, numero) -> tuple:
    """Como pose() pero con la «inclinación» del montaje: el cuerpo de la cabeza móvil va
    girado sobre x (positivo = hacia adelante y abajo), igual que en el 3D."""
    p = pose(escenario, numero)
    if p is None:
        return None
    posicion, rot = p
    incl = float(escenario["montajes"][str(numero)].get("inclinacion", 0) or 0)
    return posicion, _mm(rot, _rx(math.radians(incl)))


# ------------------------------------------------- inclinación del montaje

def compensar_inclinacion(pan: float, tilt: float, inclinacion: float) -> tuple:
    """(pan, tilt) en grados a mandar a una cabeza con el cuerpo inclinado «inclinacion»
    (positivo = hacia adelante y abajo, como pose_cabeza) para que el haz quede donde
    quedaría con (pan, tilt) en la misma cabeza derecha.

    Es lo que usan las escenas automáticas con ``tilt_base`` (0 techo, 90 horizontal hacia
    el público): el haz de referencia es Ry(pan)·(0, cos tilt, sen tilt), el de la cara 1
    de la Double-Face y el de la cara que mira a tilt − 90° en la doble cabeza (mismo
    modelo que direccion_haz). Es exacta para la Double-Face y para la doble cabeza con
    ejes derechos; con los ejes del cubo inclinados (``angulo_ejes_grados``) el plano de
    cada cubo gira con el cuerpo y queda un error que ningún pan/tilt corrige (con 25° de
    inclinación y ejes a 30°, ~12° en vez de los ~25° sin compensar).

    De las dos soluciones (tilt y −tilt con el pan dado vuelta) se elige la más cercana a
    lo pedido, así el movimiento de la escena no salta de lado."""
    if not inclinacion:
        return float(pan), float(tilt)
    p, t = math.radians(pan), math.radians(tilt)
    d = (math.sin(p) * math.sin(t), math.cos(t), math.cos(p) * math.sin(t))
    lx, ly, lz = _mv(_rx(-math.radians(inclinacion)), d)       # visto desde el cuerpo inclinado
    tau = math.degrees(math.acos(max(-1.0, min(1.0, ly))))
    phi = math.degrees(math.atan2(lx, lz)) if math.hypot(lx, lz) > 1e-9 else float(pan)
    mejor = None
    for t_, p_ in ((tau, phi), (-tau, phi + 180.0)):
        p_ += 360.0 * round((pan - p_) / 360.0)                  # la vuelta más cercana a lo pedido
        nota = abs(p_ - pan) + abs(t_ - tilt)
        if mejor is None or nota < mejor[0]:
            mejor = (nota, p_, t_)
    return mejor[1], mejor[2]


# ---------------------------------------------------------------- recorridos

ALTURA_EJE = 0.32          # eje del tilt de la Double-Face y de la cabeza clásica sobre la base (3D)
# recorridos por defecto según la forma (los mismos de web\\escenario-equipos.js)
RECORRIDOS = {"doble_cara": (540, 190), "doble_cabeza": (360, 360)}
RECORRIDO_CLASICA = (540, 270)


def forma_de(equipo: dict) -> str:
    """Forma del 3D de una fila del patch: la que trae (``forma``) o la deducida."""
    return equipo.get("forma") or deducir_forma(equipo, equipo.get("perfil", ""))


def _recorridos(fisico: dict, forma: str = "") -> tuple:
    forma = forma or fisico.get("forma") or ""
    pan_d, tilt_d = RECORRIDOS.get(forma, RECORRIDO_CLASICA)
    return (float(fisico.get("pan_grados") or pan_d), float(fisico.get("tilt_grados") or tilt_d))


def _envolver(grados: float, recorrido: float) -> list:
    """Las vueltas de un ángulo que entran en el recorrido (centrado en 0)."""
    medio = recorrido / 2 + 1e-6
    salida = []
    for k in range(-3, 4):
        g = grados + 360 * k
        if -medio <= g <= medio:
            salida.append(g)
    return salida


def _a_dmx(grados: float, recorrido: float, invertir: bool) -> float:
    """Ángulo desde el centro del recorrido → valor DMX 0..255 con decimales (128 ≈ centro)."""
    if invertir:
        grados = -grados
    return max(0.0, min(255.0, 127.5 + grados / recorrido * 255))


def _de_dmx(valor: float, recorrido: float, invertir: bool) -> float:
    """Lo contrario: valor DMX (con decimales si hay fino) → ángulo como lo mueve el 3D."""
    return (valor / 255 - 0.5) * recorrido * (-1 if invertir else 1)


def _poner(v: dict, atributo: str, celda: str, dmx: float, fino: bool) -> None:
    clave = f"{atributo}|{celda or '*'}"
    if fino:
        v[clave] = int(math.floor(dmx))
        v[f"{atributo}_fino|{celda or '*'}"] = int(round((dmx - math.floor(dmx)) * 255))
    else:
        v[clave] = int(round(dmx))


def _leer(valores: dict, atributo: str, celda: str = "") -> float:
    """Valor DMX (con el fino como decimales) de un atributo; la celda vacía es «*»."""
    for c in ([celda, "*"] if celda else ["*"]):
        if f"{atributo}|{c}" in valores:
            fino = valores.get(f"{atributo}_fino|{c}")
            return valores[f"{atributo}|{c}"] + (fino / 255 if fino is not None else 0.0)
    return 128.0


# ------------------------------------------------------------- Double-Face

def _doble_cara(d_local: tuple, pan_r: float, tilt_r: float) -> tuple:
    """Pan y tilt (grados) para que la cara 1 apunte en la dirección d_local; None si no llega."""
    largo = _largo(d_local)
    if largo < 1e-6:
        return None
    dx, dy, dz = (v / largo for v in d_local)
    tau = math.degrees(math.acos(max(-1.0, min(1.0, dy))))
    phi = math.degrees(math.atan2(dx, dz))
    candidatos = []
    for t_, p_ in ((tau, phi), (-tau, phi + 180)):
        if abs(t_) > tilt_r / 2 + 1e-6:
            continue
        for p in _envolver(p_, pan_r):
            candidatos.append((abs(p) + abs(t_) * 0.01, p, t_))
    if not candidatos:
        return None
    _, p, t_ = min(candidatos)
    return p, t_


# ------------------------------------------------------------- doble cabeza

def _ejes_doble_cabeza(fisico: dict) -> tuple:
    """(x, y) del centro de cada cubo respecto del plato del pan, como armarDobleCabeza()."""
    angulo = math.radians(fisico.get("angulo_ejes_grados", 0) or 0)
    if angulo > 0.02:
        ancho, alto = 0.14, 0.095
        arriba = max(0.02, ancho - 2 * alto * math.tan(angulo))
        separacion = LADO_CUBO / 2 + 0.006
        return (ancho / 2 + arriba / 2) / 2 + separacion * math.cos(angulo), \
            0.015 + alto / 2 + separacion * math.sin(angulo), angulo
    return 0.085, 0.13, 0.0


def _cubo(fisico: dict, pan: float, lado: int) -> tuple:
    """(centro, ejes) del cubo «lado» (-1 = Cabeza 1, izquierda; +1 = Cabeza 2) con ese pan,
    en el marco de la luz. ejes = rotación del grupo del eje (su x = eje de giro del cubo)."""
    ex, ey, angulo = _ejes_doble_cabeza(fisico)
    rp = _ry(math.radians(pan))
    return _sumar((0.0, 0.085, 0.0), _mv(rp, (lado * ex, ey, 0.0))), _mm(rp, _rz(lado * angulo))


def _haces_cubo(fisico: dict, pan: float, lado: int, tilt: float) -> list:
    """(origen, dirección) del haz de cada cara del cubo, en el marco de la luz (como el 3D:
    cara i girada -i·360/caras sobre el eje, boca corrida 12 mm del centro de la cara)."""
    centro, ejes = _cubo(fisico, pan, lado)
    caras = int(fisico.get("caras_por_cabeza", 4) or 4)
    haces = []
    for i in range(caras):
        r = _mm(ejes, _rx(math.radians(tilt - i * 360 / caras)))
        haces.append((_sumar(centro, _mv(r, BOCA_CUBO)), _mv(r, (0.0, 0.0, 1.0))))
    return haces


def _error_cubo(fisico: dict, rel: tuple, pan: float, lado: int, tilt: float) -> float:
    """Metros entre el punto y el haz más cercano del cubo."""
    return min(distancia_a_haz(rel, o, d) for o, d in _haces_cubo(fisico, pan, lado, tilt))


def _tilt_cubo(fisico: dict, rel: tuple, pan: float, lado: int, tilt_r: float) -> tuple:
    """(tilt, error en metros) para que el cubo apunte lo mejor posible al punto con ese pan.

    El cubo tira haces sólo en el plano perpendicular a su eje: el error es la distancia
    del punto a ese plano. Dentro del plano el tilt es exacto, contando que la boca está
    corrida BOCA_CUBO[1] del centro de la cara. None si el recorrido no alcanza."""
    centro, ejes = _cubo(fisico, pan, lado)
    d = _mv(_t(ejes), _restar(rel, centro))         # el punto en el marco del eje del cubo
    qy, qz = d[1], d[2]
    rho = math.hypot(qy, qz)
    corrida = BOCA_CUBO[1]
    if rho <= corrida + 1e-6:
        return None
    # haz de la cara con giro β: pasa por corrida·(0, cos β, sin β) en dirección (0, -sen β, cos β)
    beta = math.degrees(math.atan2(qz, qy) - math.acos(corrida / rho))
    caras = int(fisico.get("caras_por_cabeza", 4) or 4)
    opciones = []
    for i in range(caras):
        opciones += _envolver(beta + i * 360 / caras, tilt_r)
    if not opciones:
        return None
    return min(opciones, key=abs), abs(d[0])


def _evaluar_doble_cabeza(fisico, rel, pan, tilt_r, compartido: bool, criterio=None):
    """Para un pan: ({lado: tilt}, {lado: error en metros}) o None si no llega."""
    if not compartido:
        tilts, errores = {}, {}
        for lado in (-1, 1):
            r = _tilt_cubo(fisico, rel, pan, lado, tilt_r)
            if r is None:
                return None
            tilts[lado], errores[lado] = r
        return tilts, errores
    # un solo canal de tilt para los dos cubos: el que mejor sirve a los dos
    criterio = criterio or CRITERIOS["uno"]
    mejor = None
    for lado in (-1, 1):
        r = _tilt_cubo(fisico, rel, pan, lado, tilt_r)
        if r is None:
            continue
        errores = {k: _error_cubo(fisico, rel, pan, k, r[0]) for k in (-1, 1)}
        if mejor is None or criterio(list(errores.values())) < criterio(list(mejor[1].values())):
            mejor = ({-1: r[0], 1: r[0]}, errores)
    return mejor


# Cómo se reparte el error entre los dos cubos (errores = metros de cada haz al punto):
#   «parejo»: el mayor de los dos lo más chico posible (los dos haces cerca);
#   «uno»: primero que un cubo pegue (al mm) y después el otro lo más cerca posible.
CRITERIOS = {
    "parejo": lambda e: (round(max(e), 4), round(min(e), 4)),
    "uno": lambda e: (round(min(e), 3), round(max(e), 4)),
}
PAREJO_HASTA = 0.15          # parejo si así los dos quedan a menos de esto (dentro de la mancha)


def _doble_cabeza(rel: tuple, fisico: dict, pan_r: float, tilt_r: float, compartido: bool) -> tuple:
    """Pan común y tilt de cada cubo. Devuelve (criterio, pan, {lado: tilt}, {lado: error en
    metros}) o None.

    Si con un pan los dos haces pueden quedar a menos de PAREJO_HASTA del punto (ejes
    derechos: los cubos tiran en planos paralelos separados 17 cm, cada uno queda a ~8 cm),
    se reparte («parejo»). Si no (ejes a 30°: los planos de los cubos se abren en X; para un
    punto a 7 m, 31° por debajo, cada cubo necesita el pan ~40° corrido del otro y repartir
    deja a los dos a ~2 m, sin que ninguno lo ilumine), un cubo pega justo y el otro cruza lo
    más cerca posible («uno»)."""
    def nota(pan, criterio):
        r = _evaluar_doble_cabeza(fisico, rel, pan, tilt_r, compartido, criterio)
        if r is None:
            return None
        return (*criterio(list(r[1].values())), abs(pan)), pan

    medio = pan_r / 2
    barrido = []
    pan = -medio
    while pan <= medio + 1e-9:                     # barrido de a 1°
        barrido.append(pan)
        pan += 1.0

    def buscar(criterio):
        gruesos = sorted(r for r in (nota(p, criterio) for p in barrido) if r)
        if not gruesos:
            return None
        mejor = gruesos[0]
        for _, centro in gruesos[:6]:              # afinar alrededor de los mejores
            for i in range(-75, 76):
                p = centro + i * 0.02
                if -medio <= p <= medio:
                    r = nota(p, criterio)
                    if r and r < mejor:
                        mejor = r
        return mejor[1]

    for nombre in ("parejo", "uno"):
        pan = buscar(CRITERIOS[nombre])
        if pan is None:
            return None
        tilts, errores = _evaluar_doble_cabeza(fisico, rel, pan, tilt_r, compartido, CRITERIOS[nombre])
        if nombre == "uno" or max(errores.values()) <= PAREJO_HASTA:
            return nombre, pan, tilts, errores


def _canal_tilt(tilts: list, nombre: str, indice: int):
    """El canal de tilt que mueve ese cubo en el 3D: el de su celda; si no hay, el común
    (celda vacía); si tampoco, el que esté en ese orden."""
    return (next((c for c in tilts if c.get("celda", "") == nombre), None)
            or next((c for c in tilts if not c.get("celda", "")), None)
            or tilts[min(indice, len(tilts) - 1)])


# ------------------------------------------------------------------ apuntar

def _metros(m: float) -> str:
    return f"{m:.2f}".replace(".", ",")


def apuntar(equipos: list, escenario: dict, numeros, punto) -> dict:
    """Pan y tilt para que las cabezas «numeros» apunten al punto (x, y, z).

    Devuelve {"valores": {numero: {"atributo|celda": valor DMX}},
              "errores": {numero: {"": m} o {"Cabeza 1": m, "Cabeza 2": m}},
              "avisos": [texto]}.
    «errores» = a cuántos metros del punto pasa cada haz con los valores DMX que salen.
    Las luces que no son cabezas móviles, no están montadas o no llegan quedan en avisos."""
    pedidos = {int(n) for n in numeros}
    valores, errores, avisos = {}, {}, []
    for e in equipos:
        if e["numero"] not in pedidos or e.get("tipo") != "cabeza_movil":
            continue
        canal_pan = next((c for c in e["canales"] if c["atributo"] == "posicion.pan"), None)
        tilts = [c for c in e["canales"] if c["atributo"] == "posicion.tilt"]
        if not canal_pan or not tilts:
            continue
        fisico = e.get("fisico") or {}
        forma = forma_de(e)
        if forma not in ("doble_cara", "doble_cabeza") + CABEZAS_CLASICAS:
            avisos.append(f"{e['nombre']}: «Un solo punto» no sabe apuntar esta luz (forma {forma or 'sin forma'})")
            continue
        pan_r, tilt_r = _recorridos(fisico, forma)
        p = pose_cabeza(escenario, e["numero"])
        if p is None:
            avisos.append(f"{e['nombre']}: no está montada en el escenario")
            continue
        posicion, rot = p
        montaje = escenario["montajes"][str(e["numero"])]
        inv_pan, inv_tilt = bool(montaje.get("invertir_pan")), bool(montaje.get("invertir_tilt"))
        fino_pan = any(c["atributo"] == "posicion.pan_fino" for c in e["canales"])

        def tiene_fino(celda):
            return any(x["atributo"] == "posicion.tilt_fino" and x.get("celda", "") == celda for x in e["canales"])

        rel = _mv(_t(rot), _restar(punto, posicion))          # el punto visto desde la luz
        v = {}
        if forma == "doble_cara" or forma in CABEZAS_CLASICAS:
            # cara 1 (beam) si llega; si no, la cara 2 (wash), que mira para el otro lado: con
            # tilt de 190° la luz parada cubre arriba con una cara y abajo con la otra.
            # La cabeza clásica (spot/wash/beam) es la misma cuenta con una sola cara.
            d = _restar(rel, (0.0, ALTURA_EJE, 0.0))
            r = _doble_cara(d, pan_r, tilt_r)
            if r is None and forma == "doble_cara":
                r = _doble_cara(tuple(-x for x in d), pan_r, tilt_r)
            if r is None:
                avisos.append(f"{e['nombre']}: no llega a ese punto con su recorrido")
                continue
            pan, tilt = r
            _poner(v, "posicion.pan", "", _a_dmx(pan, pan_r, inv_pan), fino_pan)
            for c in tilts:
                _poner(v, "posicion.tilt", c.get("celda", ""), _a_dmx(tilt, tilt_r, inv_tilt), tiene_fino(c.get("celda", "")))
            mide = [""]
        else:
            canales = [_canal_tilt(tilts, nombre, i) for i, nombre in enumerate(CABEZAS)]
            compartido = canales[0] is canales[1]
            r = _doble_cabeza(rel, fisico, pan_r, tilt_r, compartido)
            if r is None:
                avisos.append(f"{e['nombre']}: no llega a ese punto con su recorrido")
                continue
            nombre_criterio, pan, _, geometrico = r
            criterio = CRITERIOS[nombre_criterio]
            # La salida va en pasos DMX: se prueba el paso de abajo y el de arriba del pan y,
            # con el pan que queda de verdad, se recalcula el tilt de cada cubo y se prueban
            # también sus dos pasos. Gana la combinación con menos error medido.
            mejor = None
            for paso in _pasos(_a_dmx(pan, pan_r, inv_pan), fino_pan):
                ev = _evaluar_doble_cabeza(fisico, rel, _de_dmx(paso, pan_r, inv_pan), tilt_r, compartido, criterio)
                if ev is None:
                    continue
                opciones = [[]]
                for lado, c in zip((-1, 1), canales):
                    celda = c.get("celda", "")
                    if compartido and lado == 1:
                        break
                    opciones = [o + [(celda, t)] for o in opciones
                                for t in _pasos(_a_dmx(ev[0][lado], tilt_r, inv_tilt), tiene_fino(celda))]
                for opcion in opciones:
                    prueba = {}
                    _poner(prueba, "posicion.pan", "", paso, fino_pan)
                    for celda, t in opcion:
                        _poner(prueba, "posicion.tilt", celda, t, tiene_fino(celda))
                    nota = criterio(list(_errores_haz(escenario, e, prueba, punto).values()))
                    if mejor is None or nota < mejor[0]:
                        mejor = (nota, prueba)
            if mejor is None:
                avisos.append(f"{e['nombre']}: no llega a ese punto con su recorrido")
                continue
            v = mejor[1]
            mide = list(CABEZAS)
        errores_luz = _errores_haz(escenario, e, v, punto)
        valores[e["numero"]] = v
        errores[e["numero"]] = {k: round(errores_luz[k], 3) for k in mide}
        # Se avisa sólo cuando la geometría no deja llegar (el redondeo DMX, unos cm, lo
        # muestra el 3D aparte con «errores»).
        if mide != [""] and max(geometrico.values()) > PAREJO_HASTA:
            e1, e2 = errores_luz[CABEZAS[0]], errores_luz[CABEZAS[1]]
            inclinados = bool(_ejes_doble_cabeza(fisico)[2])
            if min(geometrico.values()) > AVISO_METROS:
                motivo = ("con los ejes inclinados ningún cubo apunta tan vertical: el punto queda casi "
                          f"{'debajo' if rel[1] < 0 else 'encima'} de la luz"
                          if inclinados else "el recorrido no alcanza")
            elif inclinados:
                motivo = "con los ejes inclinados y un solo giro para las dos, una pega y la otra cruza al lado"
            else:
                motivo = "con un solo tilt para las dos no pueden pegar juntas"
            avisos.append(f"{e['nombre']}: la cabeza 1 pasa a {_metros(e1)} m del punto y la cabeza 2 "
                          f"a {_metros(e2)} m ({motivo})")
    return {"valores": valores, "errores": errores, "avisos": avisos}


def _pasos(dmx: float, fino: bool) -> list:
    """Valores DMX que se pueden mandar alrededor de dmx: con canal fino, el más cercano
    (en 1/255); sin fino, el paso de abajo y el de arriba."""
    if fino:
        return [max(0.0, min(255.0, round(dmx * 255) / 255))]
    return sorted({max(0, min(255, math.floor(dmx))), max(0, min(255, math.ceil(dmx)))})


def _errores_haz(escenario: dict, equipo: dict, valores: dict, punto) -> dict:
    """Metros entre el punto y el haz más cercano de cada cubo (o de la luz) con esos valores."""
    fisico = equipo.get("fisico") or {}
    forma = forma_de(equipo)
    if forma == "doble_cara" or forma in CABEZAS_CLASICAS:
        return {"": min(distancia_a_haz(punto, *direccion_haz(escenario, equipo, valores, "", cara))
                        for cara in ((0, 1) if forma == "doble_cara" else (0,)))}
    caras = int(fisico.get("caras_por_cabeza", 4) or 4)
    return {celda: min(distancia_a_haz(punto, *direccion_haz(escenario, equipo, valores, celda, cara))
                       for cara in range(caras)) for celda in CABEZAS}


# ------------------------------------------------- para verificar (pruebas)

def direccion_haz(escenario: dict, equipo: dict, valores: dict, celda: str = "", cara: int = 0) -> tuple:
    """(origen, dirección) del haz con esos valores DMX, con el modelo del 3D (en la doble
    cabeza, celda «Cabeza 1» = cubo izquierdo, «Cabeza 2» = derecho; el tilt de cada cubo
    sale del canal de su celda o, si no hay, del común, como leer() del 3D)."""
    fisico = equipo.get("fisico") or {}
    posicion, rot = pose_cabeza(escenario, equipo["numero"])
    montaje = escenario["montajes"][str(equipo["numero"])]
    forma = forma_de(equipo)
    pan_r, tilt_r = _recorridos(fisico, forma)
    inv_pan, inv_tilt = bool(montaje.get("invertir_pan")), bool(montaje.get("invertir_tilt"))
    pan = _de_dmx(_leer(valores, "posicion.pan"), pan_r, inv_pan)
    tilt = _de_dmx(_leer(valores, "posicion.tilt", celda), tilt_r, inv_tilt)
    if forma == "doble_cara" or forma in CABEZAS_CLASICAS:
        # cabeza clásica: como la cara 1 de la Double-Face (tilt 128 = al techo)
        rp = _ry(math.radians(pan))
        origen_l = (0.0, ALTURA_EJE, 0.0)
        d_l = _mv(_mm(rp, _rx(-math.pi / 2 + math.radians(tilt))), (0.0, 0.0, 1.0 if cara % 2 == 0 else -1.0))
    else:
        lado = 1 if celda.endswith("2") else -1
        origen_l, d_l = _haces_cubo(fisico, pan, lado, tilt)[cara]
    return _sumar(posicion, _mv(rot, origen_l)), _mv(rot, d_l)
