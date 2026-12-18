"""
Cómo se traduce lo que se pide a una luz (color, nivel, estrobo) a sus canales DMX.
Mejora de los PAR LED del 2026-12-18 («tenemos que mejorar los PAR LED»).

Todo lo que pone color pasa por acá: escenas, barras por píxel, ejecutores, «Al ritmo»
y el programador. Así un mismo color se ve igual en un PAR RGB, uno RGBW o uno
RGBWA+UV, y el 3D (web/luz.js, la misma cuenta al revés) muestra lo que da la luz real.

Mezcla de color (``valores_luz``):
    1. el color pedido (R, G, B de 0 a 1) se reparte entre los LED que tenga la luz:
       primero el **blanco** (la parte común de R, G y B; con ``fisico.blanco_k`` el
       blanco tiene esa temperatura), después el **ámbar** (naranjas y amarillos cálidos)
       y la **lima** (amarillos verdosos); lo que sobra va a rojo, verde y azul;
    2. **UV**: se pide aparte (programador) o sale solo de los violetas (escenas). En
       una luz sin LED UV el pedido explícito se simula con violeta;
    3. **corrección por tipo de luz** (``fisico.ganancia``): cada canal se multiplica
       por su ganancia (0 a 1), para que distintos PAR den el mismo blanco/color;
    4. **nivel**: con canal de intensidad va al dimmer (con la curva del perfil,
       ``fisico.curva_dimmer``: «lineal» o «cuadratica»); sin canal de intensidad los
       colores se escalan (**dimmer virtual**). La barra de Intensidad del programador
       también pasa por la curva (``dmx_de_nivel``; ver ``Consola.prog_nivel``).

Estrobo (``dmx_para_hz``): las escenas piden destellos por segundo; si el tramo de
estrobo tiene velocidades medidas (Biblioteca › Medir) se usa la medición, si no se
estima de 1 a 20 destellos por segundo a lo largo del tramo (lo mismo que dibuja el 3D).
"""

import math
from typing import Iterable, Optional

# ----------------------------------------------------------------- colores

ATRIBUTOS_COLOR = ("color.rojo", "color.verde", "color.azul", "color.blanco",
                   "color.ambar", "color.lima", "color.uv")

# nombre corto de cada LED (claves de fisico.ganancia)
CORTO = {"color.rojo": "rojo", "color.verde": "verde", "color.azul": "azul", "color.blanco": "blanco",
         "color.ambar": "ambar", "color.lima": "lima", "color.uv": "uv"}

# Lo que se ve de cada LED a fondo, en R, G, B (0..1). Valores típicos: ámbar ~590 nm,
# lima ~565 nm (con fósforo), UV ~400 nm (se ve un violeta tenue).
EMISOR = {
    "color.rojo": (1.0, 0.0, 0.0),
    "color.verde": (0.0, 1.0, 0.0),
    "color.azul": (0.0, 0.0, 1.0),
    "color.blanco": (1.0, 1.0, 1.0),
    "color.ambar": (1.0, 0.65, 0.0),
    "color.lima": (0.75, 1.0, 0.0),
    "color.uv": (0.25, 0.0, 0.5),
}

# Orden en que se extraen los LED «compuestos» del color pedido
EXTRAER = ("color.blanco", "color.ambar", "color.lima")

CURVAS = {"lineal": "Lineal", "cuadratica": "Suave (cuadrática)"}

KELVIN_MIN, KELVIN_MAX = 1500, 12000


def _recortar(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else b if x > b else x


def kelvin_a_rgb(kelvin: float) -> tuple:
    """Color de un blanco de esa temperatura (aproximación de Tanner Helland), en R, G, B
    de 0 a 1 con el canal más alto en 1. 6600 K ≈ blanco neutro; menos = cálido."""
    t = _recortar(float(kelvin), KELVIN_MIN, KELVIN_MAX) / 100
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * (t - 60) ** -0.1332047592
        g = 288.1221695283 * (t - 60) ** -0.0755148492
        b = 255.0
    rgb = tuple(_recortar(x / 255) for x in (r, g, b))
    pico = max(rgb) or 1.0
    return tuple(x / pico for x in rgb)


def emisor(atributo: str, fisico: Optional[dict] = None) -> tuple:
    """Color que da el LED de ese atributo en esta luz (el blanco según su temperatura)."""
    if atributo == "color.blanco" and fisico and fisico.get("blanco_k"):
        return kelvin_a_rgb(fisico["blanco_k"])
    return EMISOR[atributo]


def uv_de_violeta(rgb: tuple) -> float:
    """Cuánto UV suma un color de escena: sólo los violetas / azules con algo de rojo."""
    r, g, b = rgb
    if b < r:
        return 0.0
    return _recortar(min(r * 2, b) - g) * 0.8


def mezclar(rgb: tuple, atributos: Iterable[str], fisico: Optional[dict] = None,
            uv: float = 0.0, uv_auto: bool = False) -> dict:
    """Reparte el color pedido (R, G, B 0..1) entre los LED de la luz.
    Devuelve {atributo de color: 0..1} sólo para los colores que la luz tiene, ya con
    la corrección de ganancia del perfil."""
    atributos = set(atributos)
    resto = [_recortar(float(x)) for x in rgb]
    salida = {}
    hay_rgb = any(a in atributos for a in ("color.rojo", "color.verde", "color.azul"))
    if not hay_rgb:
        # luz de un solo color (blanca, ámbar o UV sola): da su color con el brillo pedido
        for a in ("color.blanco", "color.ambar", "color.lima"):
            if a in atributos:
                salida[a] = max(resto)
    else:
        for a in EXTRAER:
            if a not in atributos:
                continue
            e = emisor(a, fisico)
            k = _recortar(min(resto[i] / e[i] for i in range(3) if e[i] > 0.05))
            salida[a] = k
            resto = [max(0.0, resto[i] - k * e[i]) for i in range(3)]
    pedido_uv = _recortar(float(uv)) + (uv_de_violeta(rgb) if uv_auto else 0.0)
    if "color.uv" in atributos:
        salida["color.uv"] = _recortar(pedido_uv)
    elif uv > 0 and hay_rgb:
        # sin LED UV: la luz negra pedida a mano se simula con violeta
        resto = [_recortar(resto[i] + EMISOR["color.uv"][i] * float(uv)) for i in range(3)]
    for a, x in zip(("color.rojo", "color.verde", "color.azul"), resto):
        if a in atributos:
            salida[a] = x
    return corregir(salida, fisico)


def corregir(valores: dict, fisico: Optional[dict] = None) -> dict:
    """Corrección de color por tipo de luz: cada canal × su ganancia (fisico.ganancia)."""
    ganancia = (fisico or {}).get("ganancia") or {}
    if not ganancia:
        return valores
    return {a: _recortar(v * float(ganancia.get(CORTO.get(a, ""), 1.0))) for a, v in valores.items()}


def curva(nivel: float, fisico: Optional[dict] = None) -> float:
    """Nivel pedido 0..1 → nivel a mandar según la curva del dimmer del perfil.
    «cuadratica» (suave): más recorrido abajo, los fundidos lentos no se ven a saltos."""
    nivel = _recortar(float(nivel))
    nombre = (fisico or {}).get("curva_dimmer", "lineal")
    if nombre in ("cuadratica", "suave"):
        return nivel * nivel
    return nivel


def nivel_de_dmx(valor: float, fisico: Optional[dict] = None) -> float:
    """Lo contrario de ``curva``: valor DMX de un dimmer real (0..255) → nivel pedido 0..1.
    Lo usa el programador para mostrar el % de un valor ya grabado (escenas, paletas)."""
    x = _recortar(float(valor) / 255)
    if (fisico or {}).get("curva_dimmer") in ("cuadratica", "suave"):
        return math.sqrt(x)
    return x


def dmx_de_nivel(nivel: float, fisico: Optional[dict] = None) -> int:
    """Nivel pedido 0..1 → valor DMX del canal de intensidad, con la curva del perfil."""
    return int(round(curva(nivel, fisico) * 255))


def valores_luz(atributos: Iterable[str], fisico: Optional[dict], rgb: tuple, nivel: float,
                uv: float = 0.0, uv_auto: bool = False) -> dict:
    """{atributo: valor DMX 0..255} para «intensidad» y los colores que tenga la luz.
    Con dimmer: colores a pleno y el nivel en el dimmer; sin dimmer: dimmer virtual."""
    atributos = set(atributos)
    colores = mezclar(rgb, atributos, fisico, uv, uv_auto)
    n = curva(nivel, fisico)
    tiene_dimmer = "intensidad" in atributos
    salida = {a: int(round(v * (1.0 if tiene_dimmer else n) * 255)) for a, v in colores.items()}
    if tiene_dimmer:
        salida["intensidad"] = int(round(n * 255))
    return salida


def valores_escena(atributos: Iterable[str], fisico: Optional[dict], rgb: tuple, nivel: float,
                   uv: float = 0.0) -> dict:
    """Como valores_luz para las escenas automáticas, que piden además «luz negra» (uv 0..1)
    en sus paletas. El color de la escena ya trae el violeta que la simula en una luz sin
    LED UV (un PAR RGB solo la muestra violeta); con LED UV esa parte deja de salir por
    R, G, B y va entera al UV. Los violetas de la escena suman UV como siempre."""
    atributos = set(atributos)
    uv = _recortar(float(uv))
    if uv > 0 and "color.uv" in atributos:
        rgb = tuple(x * (1.0 - uv) for x in rgb)
        return valores_luz(atributos, fisico, rgb, nivel, uv=uv, uv_auto=True)
    return valores_luz(atributos, fisico, rgb, nivel, uv_auto=True)


def visible(valores: dict, fisico: Optional[dict] = None) -> tuple:
    """Lo contrario: color que se ve (R, G, B, puede pasar de 1) con esos canales
    {atributo: 0..255}, sin el dimmer. Es la misma cuenta que hace el 3D."""
    ganancia = (fisico or {}).get("ganancia") or {}
    r = g = b = 0.0
    for a in ATRIBUTOS_COLOR:
        if a not in valores:
            continue
        k = float(ganancia.get(CORTO[a], 1.0)) or 1.0
        x = valores[a] / 255 / k
        e = emisor(a, fisico)
        r, g, b = r + x * e[0], g + x * e[1], b + x * e[2]
    return r, g, b


def hex_a_rgb(texto: str) -> tuple:
    h = str(texto).lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# ----------------------------------------------------------------- estrobo

HZ_MIN, HZ_MAX = 1.0, 20.0     # estimación de un tramo de estrobo sin medir


def hz_de_dmx(rango: dict, valor: float) -> float:
    """Destellos por segundo de un tramo de estrobo en ese valor (medidos o estimados)."""
    puntos = [tuple(p) for p in rango.get("hz") or []]
    if puntos:
        if valor <= puntos[0][0]:
            return puntos[0][1]
        for (v0, h0), (v1, h1) in zip(puntos, puntos[1:]):
            if valor <= v1:
                return h0 + (h1 - h0) * (valor - v0) / max(1, v1 - v0)
        return puntos[-1][1]
    ancho = max(1, rango["hasta"] - rango["desde"])
    return HZ_MIN + (HZ_MAX - HZ_MIN) * _recortar((valor - rango["desde"]) / ancho)


def dmx_para_hz(rango: dict, hz: float) -> int:
    """Valor DMX del tramo de estrobo que da esos destellos por segundo. Con velocidades
    medidas se busca en la medición (sirve aunque la luz vaya de rápido a lento)."""
    puntos = [tuple(p) for p in rango.get("hz") or []]
    if len(puntos) >= 2:
        for (v0, h0), (v1, h1) in zip(puntos, puntos[1:]):
            if min(h0, h1) <= hz <= max(h0, h1):
                f = 0.0 if h1 == h0 else (hz - h0) / (h1 - h0)
                return int(round(v0 + (v1 - v0) * f))
        # fuera de lo medido: el punto más cercano
        mejor = min(puntos, key=lambda p: abs(p[1] - hz))
        return int(mejor[0])
    if len(puntos) == 1:
        return int(puntos[0][0])
    f = _recortar((hz - HZ_MIN) / (HZ_MAX - HZ_MIN))
    return int(round(rango["desde"] + (rango["hasta"] - rango["desde"]) * f))


def hz_de_intensidad(estrobo: float) -> float:
    """Pedido de estrobo de las escenas (0..1) → destellos por segundo."""
    return HZ_MIN + (HZ_MAX - HZ_MIN) * _recortar(estrobo)


def tramo_sin_efecto(rangos: list) -> int:
    """Valor de «sin programa / sin macro» de un canal de programa o macro de color:
    el comienzo del tramo «ninguno» (0 si no está marcado)."""
    r = next((x for x in rangos or [] if x.get("tipo") == "ninguno"), None)
    return int(r["desde"]) if r else 0
