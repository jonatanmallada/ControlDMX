"""
«Un solo punto» (pedido 2026-12-18): pan y tilt para que todas las cabezas móviles
elegidas apunten a un mismo punto del escenario.

La cuenta usa la misma geometría que dibuja el escenario 3D (web\\escenario.js), así el
haz del 3D cae donde se tocó:

- dónde está la luz: estructura (x, z, giro, altura; trípode, torre o pórtico), lugar en
  la barra, lado superior (apoyada) o inferior (colgada, dada vuelta) y el giro propio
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
- doble cabeza (cualquier otra cabeza móvil, como en el 3D): un pan para las dos y un
  tilt por cubo; cada cubo gira sobre un eje inclinado (``angulo_ejes_grados``) y tiene
  varias caras. Con los ejes inclinados no hay un pan que sirva para los dos cubos: uno
  pega en el punto y el otro queda lo más cerca posible (se avisa cuántos grados).
  Con ejes derechos (0°) pegan los dos.

Límites: la «inclinación» del montaje no se usa en las cabezas (el 3D tampoco la
aplica: es para PAR y láser) y ``tilt_base`` sólo dice adónde miran en reposo, no
cambia la cuenta. La salida es DMX de 8 bits (pasos de ~2° en una cabeza de 540°);
si el perfil tiene canales finos también se llenan.
"""

import math

LADO_TRUSS = 0.29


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


def _largo(v) -> float:
    return math.sqrt(sum(x * x for x in v))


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

def pose(escenario: dict, numero) -> tuple:
    """(posición, rotación) del cuerpo de la luz montada, igual que armarEquipo() del 3D.
    Devuelve None si la luz no está montada."""
    m = (escenario.get("montajes") or {}).get(str(numero))
    if not m:
        return None
    s = next((x for x in escenario.get("soportes", []) if x["id"] == m.get("soporte")), None)
    if not s:
        return None
    inferior = m.get("lado") == "inferior"
    giro_s = math.radians(s.get("giro", 0) or 0)
    giro_m = math.radians(m.get("giro", 0) or 0)
    if s.get("tipo") == "torre":
        local = (0.0, float(m.get("altura", s["altura"])) - 0.1, (-1 if inferior else 1) * (LADO_TRUSS / 2 + 0.05))
        rot = _ry(giro_s + giro_m + (math.pi if inferior else 0.0))
    else:
        if s.get("tipo") == "portico":
            extra = -0.02 if inferior else LADO_TRUSS + 0.02
        else:
            extra = -0.03 if inferior else 0.02
        local = (float(m.get("desplazamiento", 0)), float(s["altura"]) + extra, 0.0)
        rot = _ry(giro_s + giro_m)
        if inferior:
            rot = _mm(rot, _rz(math.pi))                    # colgada: dada vuelta
    local = _mv(_ry(giro_s), local)
    base = piso_en(escenario, s["x"], s["z"])
    return (s["x"] + local[0], base + local[1], s["z"] + local[2]), rot


# ---------------------------------------------------------------- soluciones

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


def _ejes_doble_cabeza(fisico: dict) -> tuple:
    """(x, y) del centro de cada cubo respecto del plato del pan, como armarDobleCabeza()."""
    angulo = math.radians(fisico.get("angulo_ejes_grados", 0) or 0)
    if angulo > 0.02:
        ancho, alto, lado = 0.14, 0.095, 0.1
        arriba = max(0.02, ancho - 2 * alto * math.tan(angulo))
        separacion = lado / 2 + 0.006
        return (ancho / 2 + arriba / 2) / 2 + separacion * math.cos(angulo), \
            0.015 + alto / 2 + separacion * math.sin(angulo), angulo
    return 0.085, 0.13, 0.0


def _doble_cabeza(rel: tuple, fisico: dict, celdas: list, pan_r: float, tilt_r: float) -> tuple:
    """Pan común y tilt por cubo para la doble cabeza. rel = punto en el marco de la luz.
    Con los ejes inclinados no hay un pan que sirva exacto para los dos cubos: se elige el
    que deja a uno de los dos justo en el punto y al otro lo más cerca posible.
    Devuelve (pan, {celda: tilt}, error en grados del cubo que queda más lejos)."""
    ex, ey, angulo = _ejes_doble_cabeza(fisico)
    caras = int(fisico.get("caras_por_cabeza", 4) or 4)

    def evaluar(pan: float):
        rp = _ry(math.radians(pan))
        tilts, errores = {}, []
        for k, celda in enumerate(celdas):
            s = 1 if k else -1
            centro = _sumar((0.0, 0.085, 0.0), _mv(rp, (s * ex, ey, 0.0)))
            d_g = _restar(rel, centro)
            # al marco del eje del cubo: deshacer el pan y la inclinación del eje
            d_e = _mv(_t(_mm(rp, _rz(s * angulo))), d_g)
            largo = _largo(d_e)
            if largo < 1e-6:
                return None
            errores.append(math.degrees(math.asin(min(1.0, abs(d_e[0]) / largo))))
            theta = math.degrees(math.atan2(-d_e[1], d_e[2]))   # la cara 0 mira +z con tilt 0
            opciones = []
            for i in range(caras):
                opciones += _envolver(theta + i * 360 / caras, tilt_r)
            if not opciones:
                return None
            tilts[celda] = min(opciones, key=abs)
        return (round(min(errores), 1), sum(errores)), pan, tilts, max(errores)

    mejor = None
    paso = 1.0
    pan = -pan_r / 2
    while pan <= pan_r / 2 + 1e-9:
        r = evaluar(pan)
        if r and (mejor is None or (r[0], abs(r[1])) < (mejor[0], abs(mejor[1]))):
            mejor = r
        pan += paso
    if mejor is None:
        return None
    centro = mejor[1]
    for i in range(-40, 41):                                # afinar alrededor del mejor
        r = evaluar(max(-pan_r / 2, min(pan_r / 2, centro + i * 0.05)))
        if r and r[0] < mejor[0]:
            mejor = r
    _, pan, tilts, error = mejor
    return pan, tilts, error


def apuntar(equipos: list, escenario: dict, numeros, punto) -> dict:
    """Pan y tilt para que las cabezas «numeros» apunten al punto (x, y, z).

    Devuelve {"valores": {numero: {"atributo|celda": valor DMX}}, "avisos": [texto]}.
    Las luces que no son cabezas móviles, no están montadas o no llegan quedan en avisos."""
    pedidos = {int(n) for n in numeros}
    valores, avisos = {}, []
    for e in equipos:
        if e["numero"] not in pedidos:
            continue
        if e.get("tipo") != "cabeza_movil":
            continue
        canal_pan = next((c for c in e["canales"] if c["atributo"] == "posicion.pan"), None)
        tilts = [c for c in e["canales"] if c["atributo"] == "posicion.tilt"]
        if not canal_pan or not tilts:
            continue
        fisico = e.get("fisico") or {}
        pan_r = float(fisico.get("pan_grados") or (540 if fisico.get("forma") == "doble_cara" else 360))
        tilt_r = float(fisico.get("tilt_grados") or (190 if fisico.get("forma") == "doble_cara" else 360))
        p = pose(escenario, e["numero"])
        if p is None:
            avisos.append(f"{e['nombre']}: no está montada en el escenario")
            continue
        posicion, rot = p
        montaje = escenario["montajes"][str(e["numero"])]
        inv_pan, inv_tilt = bool(montaje.get("invertir_pan")), bool(montaje.get("invertir_tilt"))
        rel = _mv(_t(rot), _restar(punto, posicion))          # el punto visto desde la luz
        if fisico.get("forma") == "doble_cara":
            # cara 1 (beam) si llega; si no, la cara 2 (wash), que mira para el otro lado: con
            # tilt de 190° la luz parada cubre arriba con una cara y abajo con la otra
            d = _restar(rel, (0.0, 0.32, 0.0))
            r = _doble_cara(d, pan_r, tilt_r) or _doble_cara(tuple(-v for v in d), pan_r, tilt_r)
            if r is None:
                avisos.append(f"{e['nombre']}: no llega a ese punto con su recorrido")
                continue
            pan, tilt = r
            por_celda = {c.get("celda", ""): tilt for c in tilts}
        else:
            celdas = [c.get("celda", "") for c in tilts]
            if len(celdas) < 2:
                celdas = (celdas or [""]) * 2                  # una sola tilt para los dos cubos
            r = _doble_cabeza(rel, fisico, celdas[:2], pan_r, tilt_r)
            if r is None:
                avisos.append(f"{e['nombre']}: no llega a ese punto con su recorrido")
                continue
            pan, por_celda, error = r
            if error > 3:
                avisos.append(f"{e['nombre']}: con los ejes inclinados un cubo pega en el punto y el otro "
                              f"queda a ~{error:.0f}°")
        v = {}
        dmx_pan = _a_dmx(pan, pan_r, inv_pan)
        v["posicion.pan|*"] = int(round(dmx_pan))
        if any(c["atributo"] == "posicion.pan_fino" for c in e["canales"]):
            v["posicion.pan_fino|*"] = int(round((dmx_pan - math.floor(dmx_pan)) * 255))
            v["posicion.pan|*"] = int(math.floor(dmx_pan))
        for c in tilts:
            celda = c.get("celda", "")
            dmx_tilt = _a_dmx(por_celda.get(celda, next(iter(por_celda.values()))), tilt_r, inv_tilt)
            clave = f"posicion.tilt|{celda or '*'}"
            v[clave] = int(round(dmx_tilt))
            if any(x["atributo"] == "posicion.tilt_fino" and x.get("celda", "") == celda for x in e["canales"]):
                v[f"posicion.tilt_fino|{celda or '*'}"] = int(round((dmx_tilt - math.floor(dmx_tilt)) * 255))
                v[clave] = int(math.floor(dmx_tilt))
        valores[e["numero"]] = v
    return {"valores": valores, "avisos": avisos}


# ------------------------------------------------- para verificar (pruebas)

def direccion_haz(escenario: dict, equipo: dict, valores: dict, celda: str = "", cara: int = 0) -> tuple:
    """(origen, dirección) del haz con esos valores DMX, con el modelo del 3D. Sirve para
    comprobar que el haz cae en el punto (pruebas)."""
    fisico = equipo.get("fisico") or {}
    posicion, rot = pose(escenario, equipo["numero"])
    montaje = escenario["montajes"][str(equipo["numero"])]
    pan_r = float(fisico.get("pan_grados") or (540 if fisico.get("forma") == "doble_cara" else 360))
    tilt_r = float(fisico.get("tilt_grados") or (190 if fisico.get("forma") == "doble_cara" else 360))
    sp = -1 if montaje.get("invertir_pan") else 1
    st = -1 if montaje.get("invertir_tilt") else 1
    pan = (valores["posicion.pan|*"] / 255 - 0.5) * pan_r * sp
    clave = f"posicion.tilt|{celda or '*'}"
    tilt = (valores.get(clave, valores.get("posicion.tilt|*", 128)) / 255 - 0.5) * tilt_r * st
    rp = _ry(math.radians(pan))
    if fisico.get("forma") == "doble_cara":
        origen_l = (0.0, 0.32, 0.0)
        d_l = _mv(_mm(rp, _rx(-math.pi / 2 + math.radians(tilt))), (0.0, 0.0, 1.0 if cara % 2 == 0 else -1.0))
    else:
        ex, ey, angulo = _ejes_doble_cabeza(fisico)
        s = 1 if celda.endswith("2") else -1
        origen_l = _sumar((0.0, 0.085, 0.0), _mv(rp, (s * ex, ey, 0.0)))
        caras = int(fisico.get("caras_por_cabeza", 4) or 4)
        d_l = _mv(_mm(_mm(rp, _rz(s * angulo)), _rx(math.radians(tilt - cara * 360 / caras))), (0.0, 0.0, 1.0))
    return _sumar(posicion, _mv(rot, origen_l)), _mv(rot, d_l)
