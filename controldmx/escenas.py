"""
Escenas: coreografías de luces (rediseño del 2026-12-18, a pedido del usuario:
«muy básicas, no tienen estrobo, siempre hacen lo mismo; el láser y los PAR hacen
siempre lo mismo; quiero escenas fuera de serie»).

Cada escena es una secuencia de **momentos** que se pasan solos cada tantos compases
(intro, subida, golpe, respiro…). Cada momento combina:

- color:      suave · dúo · ola · golpe · alternado · espejo · acento · unísono · arcoíris
              · fuego · blanco
- luz:        fija · respira · velas · ola · persecución · ping-pong · golpe · contratiempo
              · latido · dembow · subida · relámpago · apagón · alterna
- movimiento: quieto · ola · círculo · abanico · cruce · ballyhoo · tempo · techo-piso
- estrobo:    no · tiras fijas · tiras en acento · tiras al ritmo · subida · todo
              · relámpago · golpe final
- láser:      apagado · figura · animada · barrido · zoom · dibujo · estrobo · túnel · puntos
- cubos (doble cabeza): siguen el movimiento · giro lento · giro rápido (motor propio)

**Paletas** (segundo rediseño, 2026-12-18): cada escena tiene la suya, armada como la
armaría un iluminador para su estilo: tranquilas con blancos cálidos en Kelvin, ámbar y
pasteles; románticas en rojos, rosas y 1800–2200 K; bailables con colores saturados en
pares complementarios; electrónicas con blanco frío y luz negra; latinas con ámbar,
fucsia, verde y celeste; rock con rojo contra azul y blanco. Un color de paleta puede ser
``#rrggbb``, ``k3200`` (blanco de esa temperatura) o ``uv`` (luz negra). Todo pasa por la
mezcla central (luz.py): en una luz RGBW/RGBA/UV los blancos, naranjas y la luz negra
salen por su LED; en un PAR RGB solo se arman con R, G y B (la luz negra, violeta).

Los modos de color reparten la paleta entre las luces (pares, degradés, mitades) para que
nunca queden todas del mismo color salvo a propósito: «unísono» (subidas que se juntan
antes del golpe), «blanco» (relámpagos, techno) y el blanco de «acento» en el 1.

**Transiciones**: en las tranquilas los colores se funden despacio y al pasar de un
momento al otro se funde todo (color, nivel y posición) durante un compás; en las rápidas
el color cambia en el golpe con un fundido corto (¼ de tiempo) y el paso de momento se
suaviza un tiempo; en las bailables el color corta seco en el golpe y los momentos
cambian en el 1.

Todo se calcula por función (intensidad, color, pan, tilt, estrobo…) y se traduce
a canales con el patch, así sirve para cualquier luz de la biblioteca. El orden
izquierda → derecha sale de la posición de cada luz en la barra (escenario).
Las cabezas móviles apuntan a ``tilt_base`` del montaje corregido por su «inclinación»
(apuntar.compensar_inclinacion), igual que las dibuja el 3D.
Los faders arriba de 0 siguen mandando sobre la escena.
"""

import math
import threading
import time
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Callable, Optional

from .apuntar import compensar_inclinacion
from .luz import dmx_para_hz, hz_de_intensidad, kelvin_a_rgb, tramo_sin_efecto, valores_escena
from .pixeles import es_por_pixel, pintar_escena
from .protocolo import CANALES, CANALES_TOTALES

# ------------------------------------------------------------------ paletas

# Cómo se ve la luz negra en una luz sin LED UV (violeta profundo); con LED UV sale entera
# por el UV (luz.valores_escena).
UV_VISTO = (0.32, 0.0, 0.85)

# Paleta por escena. En las que reparten colores de a pares («golpe», «espejo», «acento»)
# el color i va con el i + n/2: el orden está pensado para que esos pares contrasten
# (complementarios o blanco contra color).
PALETAS = {
    # ---- tranquilas: Kelvin cálidos, ámbar, pasteles; fríos suaves
    "Océano profundo": ["#0a2cff", "#00a6ff", "#00e0c8", "#8fd0ff"],
    "Hora dorada": ["k2200", "#ff8a00", "#ff4a1c", "#ffb070"],
    "Bosque": ["#00c050", "#a0ff00", "#00f0a0", "#ffc850"],
    "Nebulosa": ["#6a00ff", "uv", "#ff5ad8", "#3a6bff"],
    "Brasas": ["#ff2a00", "k1800", "#1a3cff", "#ff7a00"],
    "Lounge": ["#ff2a8a", "#8a2bff", "#00c8ff", "#ffb0d8"],
    "Brisa": ["#00e08a", "#ffd040", "#40d0ff", "#ff9a50"],
    "Velas": ["k1800", "#ff6a00", "#ff2a0a", "#ff8c3a"],
    "Glaciar": ["k9000", "#a8dcff", "#4f7dff", "k6500"],
    "Aurora": ["#00ff7a", "#00d8d0", "#7a3cff", "#ff3cc8", "#2050ff"],
    # ---- rápidas
    "Corriente": ["#0040ff", "#00c8ff", "k8000", "#00ffd0"],
    "Fuego": ["#ff2000", "#ff7a00", "#ffb000", "k1800"],
    "Verde y magenta": ["#00ff40", "#a0ff00", "#ff00a0", "#ff40ff"],
    "Violeta y luz negra": ["uv", "#ff00c8", "k8000", "#7a00ff"],
    "Tormenta": ["#1a2cff", "uv", "k8000", "#5080ff"],
    "Neón": ["#ff0090", "#ffe600", "#00e5ff", "#7a00ff"],
    "Carnaval": ["#ffd000", "#ff0080", "#ff7000", "#8000ff", "#00e060", "#0090ff"],
    "Corazón": ["#ff0020", "#ff2a8a", "k2200", "#a000ff"],
    "Ventisca": ["k9000", "#3060ff", "uv", "#90c8ff"],
    "Carrusel": ["#ff0000", "#ffb000", "#00ff60", "#00c8ff", "#7a00ff", "#ff00a0"],
    # ---- bailables: saturados en pares complementarios, blanco en el golpe
    "Ola gigante": ["#0040ff", "#00e5ff", "#ff00a0", "k8000"],
    "Cumbia": ["#ffb000", "#ff2060", "#00a0ff", "#00d090"],
    "Selva": ["#00ff30", "#ffd000", "#ff00c0", "#00b0ff"],
    "Rave": ["uv", "#7a00ff", "k9000", "#00e5ff"],
    "Choque": ["#ff1000", "#ff6000", "#0030ff", "k6500"],
    "Láser": ["#00ff90", "uv", "#ff00a0", "#00a0ff"],
    "Fiesta": ["#ff7a00", "#ff2d6f", "#00e0a0", "#ffd000"],
    "Perreo": ["#ff0030", "#ff7a00", "#a000ff", "uv"],
    "Techno": ["k9000", "#3a50ff", "uv", "k6000"],
    "Festival": ["#ff0040", "#ffc000", "#7a00ff", "#00e5ff", "#0040ff", "#60ff00"],
}

ENERGIAS = ("Tranqui", "Rápida", "Bailable")


def _rgb(hex_color: str) -> tuple:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


@lru_cache(maxsize=None)
def tono(spec: str) -> tuple:
    """Color de paleta → (R, G, B, UV) de 0 a 1: «#rrggbb», «k3200» o «uv»."""
    s = str(spec).strip().lower()
    if s == "uv":
        return (*UV_VISTO, 1.0)
    if s.startswith("k"):
        return (*kelvin_a_rgb(float(s[1:])), 0.0)
    return (*_rgb(s), 0.0)


def tono_hex(spec: str) -> str:
    """Cómo se muestra en la pantalla (tarjetas de escena)."""
    return "#" + "".join(f"{round(x * 255):02x}" for x in tono(spec)[:3])


def _mezclar(a: tuple, b: tuple, f: float) -> tuple:
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _suave(f: float) -> float:
    f = max(0.0, min(1.0, f))
    return f * f * (3 - 2 * f)


def _hsl(h: float) -> tuple:
    h = h % 1.0
    k = lambda n: (n + h * 12) % 12                                # noqa: E731
    f = lambda n: 0.5 - 0.5 * max(-1, min(k(n) - 3, 9 - k(n), 1))   # noqa: E731
    return (f(0), f(8), f(4))


def azar(n: float) -> float:
    """Pseudoazar repetible (mismo valor para el mismo n)."""
    x = math.sin(n * 12.9898 + 78.233) * 43758.5453
    return x - math.floor(x)


# --------------------------------------------------------------- momentos

@dataclass(frozen=True)
class Momento:
    compases: int = 4
    color: str = "unisono"
    luz: str = "fija"
    mov: str = "quieto"
    estrobo: str = "no"
    laser: str = "apagado"
    cubos: str = "seguir"


def M(compases, color, luz, mov, estrobo="no", laser="apagado", cubos="seguir") -> Momento:
    return Momento(compases, color, luz, mov, estrobo, laser, cubos)


# Modos de color que ponen a todas las luces del mismo color a propósito
COLOR_UNICO = ("unisono", "blanco")


@dataclass(frozen=True)
class Escena:
    nombre: str
    paleta: str
    energia: str
    descripcion: str = ""
    momentos: tuple = field(default_factory=tuple)

    @property
    def tonos(self) -> list:
        """La paleta en (R, G, B, UV)."""
        return [tono(c) for c in PALETAS[self.paleta]]

    @property
    def colores(self) -> list:
        """La paleta en (R, G, B) como se ve (la luz negra, violeta): barras por píxel."""
        return [t[:3] for t in self.tonos]

    @property
    def blanco(self) -> tuple:
        """El blanco de la escena: el primer Kelvin de su paleta (neutro 6500 K si no tiene)."""
        k = next((c for c in PALETAS[self.paleta] if str(c).lower().startswith("k")), "k6500")
        return tono(k)


def _E(nombre, paleta, energia, descripcion, *momentos) -> Escena:
    return Escena(nombre, paleta, energia, descripcion, tuple(momentos))


# ---------------------------------------------------------------- las 30

ESCENAS = [
    # ------------------------------------------------ Tranqui: fundidos largos, todo lento
    _E("Marea", "Océano profundo", "Tranqui", "Azul profundo, celeste y turquesa en degradé que va y viene",
       M(8, "ola", "ola", "ola"), M(8, "duo", "respira", "circulo", cubos="lento")),
    _E("Atardecer dorado", "Hora dorada", "Tranqui", "Blanco cálido 2200 K, ámbar y coral que respiran, tiras encendidas",
       M(8, "suave", "respira", "abanico", "tiras_fijas"), M(8, "ola", "ola", "ola")),
    _E("Bosque encantado", "Bosque", "Tranqui", "Verdes y lima con luciérnagas cálidas, láser dibujando",
       M(8, "suave", "velas", "ballyhoo"), M(8, "duo", "respira", "ola", laser="dibujo")),
    _E("Nebulosa", "Nebulosa", "Tranqui", "Violeta, luz negra y rosa flotando; cubos lentos y láser de puntos",
       M(8, "duo", "respira", "circulo", cubos="lento"), M(8, "ola", "ola", "ballyhoo", laser="puntos")),
    _E("Brasas", "Brasas", "Tranqui", "Rojo brasa y 1800 K de un lado, azul profundo del otro, cruces lentos",
       M(8, "espejo", "respira", "cruce"), M(8, "suave", "velas", "ola")),
    _E("Lounge neón", "Lounge", "Tranqui", "Rosa, violeta y cian de bar con pasteles, movimientos mínimos",
       M(8, "duo", "respira", "ola"), M(8, "suave", "fija", "abanico", "tiras_fijas")),
    _E("Brisa tropical", "Brisa", "Tranqui", "Verde agua, amarillo cálido y celeste que se mecen",
       M(8, "ola", "ola", "abanico"), M(8, "duo", "respira", "ballyhoo")),
    _E("Velas", "Velas", "Tranqui", "Luz de vela: 1800 K, ámbar y rojo con parpadeo, íntimo",
       M(8, "suave", "velas", "quieto"), M(8, "duo", "respira", "ola")),
    _E("Glaciar", "Glaciar", "Tranqui", "Blanco frío 9000 K, celeste pastel y azul acero, láser zoom lento",
       M(8, "suave", "respira", "circulo"), M(8, "ola", "ola", "ola", laser="zoom")),
    _E("Aurora", "Aurora", "Tranqui", "Verde, turquesa, violeta y magenta de aurora austral pasando de luz en luz",
       M(8, "ola", "ola", "ballyhoo"), M(8, "suave", "respira", "circulo", laser="dibujo", cubos="lento")),

    # ------------------------------------------------ Rápida: cambios en el golpe con fundido corto
    _E("Corriente", "Corriente", "Rápida", "Olas rápidas de azul y turquesa con destellos de blanco frío",
       M(4, "ola", "persecucion", "ola"), M(4, "golpe", "ola", "circulo", "tiras_acento", "figura")),
    _E("Fuego", "Fuego", "Rápida", "Llamas: rojo, naranja y ámbar titilando, tiras chispeando",
       M(4, "fuego", "velas", "ballyhoo", "tiras_ritmo"), M(4, "alternado", "alterna", "cruce", laser="animada")),
    _E("Persecución", "Verde y magenta", "Rápida", "La luz corre de una punta a la otra, verde contra magenta",
       M(4, "golpe", "persecucion", "tempo"), M(4, "alternado", "pingpong", "abanico", "tiras_acento", "barrido")),
    _E("Pulso violeta", "Violeta y luz negra", "Rápida", "Luz negra y blanco frío latiendo, cubos girando",
       M(4, "golpe", "latido", "circulo", cubos="rapido"), M(4, "espejo", "contratiempo", "cruce", "tiras_ritmo", "zoom")),
    _E("Tormenta", "Tormenta", "Rápida", "Azul oscuro y luz negra con relámpagos blancos",
       M(4, "blanco", "relampago", "ballyhoo", "relampago"), M(4, "espejo", "ola", "cruce", laser="estrobo")),
    _E("Ping-pong neón", "Neón", "Rápida", "Rosa contra cian, amarillo contra violeta: la luz rebota",
       M(4, "alternado", "pingpong", "tempo", laser="animada"), M(4, "golpe", "golpe", "abanico", "tiras_acento")),
    _E("Carnaval", "Carnaval", "Rápida", "Amarillo, fucsia, naranja, violeta, verde y celeste alternados",
       M(4, "alternado", "alterna", "abanico", "tiras_ritmo"), M(4, "ola", "persecucion", "circulo", laser="figura")),
    _E("Latido", "Corazón", "Rápida", "Doble golpe como un corazón: rojo, rosa y blanco cálido",
       M(4, "duo", "latido", "quieto"), M(4, "espejo", "latido", "cruce", "golpe_final", "figura")),
    _E("Ventisca", "Ventisca", "Rápida", "Blanco helado y luz negra, rachas de estrobo",
       M(4, "suave", "ola", "ballyhoo", "tiras_acento"), M(4, "blanco", "relampago", "techo_piso", "relampago", "puntos")),
    _E("Carrusel", "Carrusel", "Rápida", "Cada luz de un color, girando como calesita",
       M(4, "arcoiris", "fija", "circulo", cubos="rapido"), M(4, "arcoiris", "persecucion", "ola", laser="tunel")),

    # ------------------------------------------------ Bailable: cortes al golpe, subidas y blanco en el 1
    _E("Ola gigante", "Ola gigante", "Bailable", "Azul y cian contra magenta; subida con estrobo y golpe en blanco",
       M(4, "golpe", "golpe", "tempo", "tiras_acento", "figura"),
       M(2, "unisono", "subida", "techo_piso", "subida", "zoom"),
       M(4, "acento", "golpe", "cruce", "todo", "tunel", "rapido"),
       M(4, "ola", "persecucion", "ola", "tiras_ritmo", "barrido")),
    _E("Cumbia", "Cumbia", "Bailable", "Ámbar contra celeste y fucsia contra verde, caderas de lado a lado",
       M(4, "alternado", "contratiempo", "cruce", "tiras_ritmo", "animada"),
       M(4, "golpe", "golpe", "tempo", "tiras_acento", "barrido"),
       M(4, "espejo", "pingpong", "abanico", laser="figura")),
    _E("Selva", "Selva", "Bailable", "Dembow en verde contra magenta y amarillo contra azul, láser en puntos",
       M(4, "golpe", "dembow", "tempo", "tiras_ritmo", "puntos"),
       M(4, "alternado", "persecucion", "ballyhoo", "tiras_acento", "animada", "lento"),
       M(4, "unisono", "subida", "techo_piso", "subida", "estrobo")),
    _E("Rave", "Rave", "Bailable", "Luz negra y blanco frío, túnel de láser, estrobos y cubos a fondo",
       M(4, "golpe", "golpe", "circulo", "tiras_ritmo", "tunel", "rapido"),
       M(2, "unisono", "subida", "techo_piso", "subida", "zoom"),
       M(4, "acento", "apagon", "cruce", "todo", "estrobo", "rapido"),
       M(4, "espejo", "contratiempo", "abanico", "tiras_acento", "animada")),
    _E("Choque", "Choque", "Bailable", "Rock: rojo contra azul, naranja contra blanco, golpes de martillo",
       M(4, "espejo", "golpe", "cruce", "tiras_acento", "figura"),
       M(4, "golpe", "alterna", "tempo", "tiras_ritmo", "barrido"),
       M(2, "blanco", "subida", "techo_piso", "subida", "estrobo"),
       M(4, "acento", "golpe", "abanico", "todo", "tunel", "rapido")),
    _E("Láser show", "Láser", "Bailable", "El láser es protagonista: figura nueva en cada compás, verde y magenta",
       M(4, "duo", "respira", "quieto", "no", "animada"),
       M(4, "golpe", "golpe", "ola", "tiras_acento", "tunel"),
       M(4, "alternado", "contratiempo", "abanico", "no", "dibujo"),
       M(4, "acento", "golpe", "cruce", "golpe_final", "puntos")),
    _E("Fiesta tropical", "Fiesta", "Bailable", "Mango contra turquesa y fucsia contra amarillo que saltan",
       M(4, "golpe", "golpe", "abanico", "tiras_ritmo", "animada"),
       M(4, "alternado", "pingpong", "tempo", "tiras_acento", "figura", "lento"),
       M(4, "arcoiris", "persecucion", "circulo", "golpe_final", "zoom")),
    _E("Reggaetón", "Perreo", "Bailable", "Dembow en rojo contra violeta y ámbar contra luz negra, cubos girando",
       M(4, "duo", "dembow", "tempo", "tiras_ritmo", "figura"),
       M(4, "espejo", "dembow", "cruce", "tiras_acento", "barrido", "rapido"),
       M(2, "unisono", "subida", "techo_piso", "subida", "estrobo"),
       M(4, "acento", "golpe", "abanico", "todo", "animada")),
    _E("Techno blanco", "Techno", "Bailable", "Blanco frío y luz negra, apagones y estrobo seco",
       M(4, "blanco", "apagon", "tempo", "tiras_acento", "estrobo"),
       M(4, "golpe", "golpe", "techo_piso", "tiras_ritmo", "tunel", "rapido"),
       M(2, "blanco", "subida", "quieto", "subida", "zoom"),
       M(4, "espejo", "persecucion", "cruce", "todo", "puntos")),
    _E("Festival", "Festival", "Bailable", "Todo junto: arcoíris, complementarios, láser, estrobo y cubos",
       M(4, "arcoiris", "golpe", "circulo", "tiras_acento", "animada", "rapido"),
       M(4, "golpe", "persecucion", "abanico", "tiras_ritmo", "tunel"),
       M(2, "unisono", "subida", "techo_piso", "subida", "zoom"),
       M(4, "acento", "golpe", "cruce", "todo", "estrobo", "rapido")),
]

assert len(ESCENAS) == 30

# Nombres de la primera versión («Océano · Tranqui»): paleta vieja × energía → escena.
# Las escenas guardan su lugar: la i-ésima tranquila, rápida y bailable eran de la paleta i.
_PALETAS_VIEJAS = ("Océano", "Atardecer", "Bosque", "Lavanda", "Fuego y hielo", "Neón",
                   "Tropical", "Rojo pasión", "Hielo", "Arcoíris")
NOMBRES_VIEJOS = {f"{p} · {energia}": ESCENAS[j * 10 + i].nombre
                  for j, energia in enumerate(ENERGIAS) for i, p in enumerate(_PALETAS_VIEJAS)}


def todas() -> list[Escena]:
    return list(ESCENAS)


# ------------------------------------------------------- estado por equipo

@dataclass
class Aspecto:
    """Lo que la escena le pide a un equipo en un instante (valores 0..1 / −1..1)."""
    color: tuple = (0.0, 0.0, 0.0)
    nivel: float = 0.0
    pan: float = 0.0              # −1..1 alrededor del centro
    tilt: float = 0.0
    velocidad_motor: float = 0.5  # 0 = lento, 1 = rápido
    estrobo: float = 0.0          # estrobo principal: 0 = no, 0..1 = velocidad
    tira: str = "apagada"         # tiras doradas: apagada · fija · estrobo
    tira_tasa: float = 0.0
    laser: Optional[dict] = None  # None = láser apagado
    cubos: str = "seguir"         # seguir · lento · rapido
    cubos_fase: float = 0.0       # con cubos girando: 0..1 de la vuelta (ida y vuelta)
    uv: float = 0.0               # luz negra pedida (al LED UV si la luz lo tiene)


@dataclass
class Contexto:
    t: float
    golpe: float          # tiempos (beats) desde el arranque
    fase: float           # 0..1 dentro del tiempo actual
    compas: int
    momento: Momento
    indice_momento: int
    avance: float         # 0..1 dentro del momento
    pos: float            # 0 = izquierda … 1 = derecha
    orden: int
    total: int
    energia: str
    velocidad: float


def _decay(fase: float, k: float = 5.0) -> float:
    return math.exp(-max(0.0, fase) * k)


def _triangulo(vueltas: float) -> float:
    """0 → 1 → 0 en cada vuelta (ida y vuelta pareja)."""
    f = vueltas % 1.0
    return 1.0 - abs(2 * f - 1)


# Cuánto tarda el cambio de color, en tiempos (golpes): None = fundido durante todo el paso
# (tranquilas), ¼ de tiempo en las rápidas, corte seco en el golpe en las bailables.
FUNDIDO_COLOR = {"Tranqui": None, "Rápida": 0.25, "Bailable": 0.0}


def _paso(C: list, x: float, tiempos_por_paso: float, energia: str, i_extra: int = 0) -> tuple:
    """Color de la paleta en el paso x (un paso cada «tiempos_por_paso» golpes), fundido desde
    el color anterior según la energía. «i_extra» corre el índice (pares, luces)."""
    n = len(C)
    i = math.floor(x)
    actual = C[(i + i_extra) % n]
    fundido = FUNDIDO_COLOR.get(energia, 0.0)
    if fundido is None:
        parte = 1.0
    else:
        parte = fundido / max(1e-6, tiempos_por_paso)
    f = x - i
    if parte <= 0 or f >= parte:
        return actual
    return _mezclar(C[(i - 1 + i_extra) % n], actual, _suave(f / parte))


def _color(esc: Escena, c: Contexto) -> tuple:
    """(R, G, B, UV) del equipo según el modo de color del momento."""
    C, n, modo, en = esc.tonos, len(esc.tonos), c.momento.color, c.energia
    par = n // 2 if n > 1 else 0                  # el contraste del color i es el i + n/2
    impar = c.orden % 2
    lento = en == "Tranqui"
    if modo == "suave":
        # degradé de un paso de paleta de izquierda a derecha, que avanza despacio
        x = (c.t / (18.0 / c.velocidad) if lento else c.golpe / 8) + c.pos
        i = math.floor(x)
        return _mezclar(C[i % n], C[(i + 1) % n], _suave(x - i))
    if modo == "duo":
        # dos colores vecinos (armonía), pares e impares, que se intercambian despacio
        if lento:
            x = c.t / (14.0 / c.velocidad)
            i = math.floor(x)
            return _mezclar(C[(i + impar) % n], C[(i + 1 + impar) % n], _suave(x - i))
        return _paso(C, c.golpe / 8, 8, en, impar)
    if modo == "ola":
        # los colores viajan por las luces: media paleta a lo ancho
        if lento:
            x = c.t / (12.0 / c.velocidad) - c.pos * n / 2
            i = math.floor(x)
            return _mezclar(C[i % n], C[(i + 1) % n], _suave(x - i))
        return _paso(C, c.golpe / 2 - c.pos * n / 2, 2, en)
    if modo == "golpe":
        # en cada tiempo cambia el par; pares e impares en colores que contrastan
        return _paso(C, c.golpe, 1, en, impar * par)
    if modo == "alternado":
        return _paso(C, c.golpe / 4, 4, en, c.orden)
    if modo == "espejo":
        lado = 0 if c.pos < 0.5 else 1
        return _paso(C, c.golpe / (4 if lento else 2), 4 if lento else 2, en, lado * par)
    if modo == "acento":
        # pares que contrastan, cambian en cada compás; el 1 entra en blanco y cae al color
        base = _paso(C, c.golpe / 4, 4, en, impar * par)
        if int(c.golpe) % 4 == 0:
            return _mezclar(base, esc.blanco, _decay(c.fase, 4))
        return base
    if modo == "arcoiris":
        return (*_hsl(c.pos * 0.8 + c.t * 0.08 * c.velocidad), 0.0)
    if modo == "fuego":
        chispa = azar(int(c.t * 6) + c.orden * 17)
        brasa = C[min(2, n - 1)] if azar(int(c.t * 2) + c.orden * 5) > 0.7 else C[0]
        return _mezclar(brasa, C[min(1, n - 1)], chispa)
    if modo == "blanco":
        return esc.blanco
    return _paso(C, c.golpe / 4, 4, en)            # unísono: todas juntas, cambia en cada compás


def _luz(c: Contexto) -> float:
    modo, f, g = c.momento.luz, c.fase, c.golpe
    if modo == "fija":
        return 1.0
    if modo == "respira":
        return 0.62 + 0.38 * math.sin(2 * math.pi * c.t / (8 / c.velocidad) + c.pos * 1.6)
    if modo == "velas":
        return 0.5 + 0.5 * azar(int(c.t * 9) * 7 + c.orden * 13) ** 0.6
    if modo == "ola":
        x = math.sin(2 * math.pi * (c.t / (6 / c.velocidad) - c.pos))
        return 0.12 + 0.88 * max(0.0, x) ** 2
    if modo == "persecucion":
        paso = int(g * 2) % max(1, c.total)
        return 1.0 if paso == c.orden else 0.06
    if modo == "pingpong":
        ciclo = max(1, 2 * (c.total - 1))
        paso = int(g * 2) % ciclo
        actual = paso if paso < c.total else ciclo - paso
        return 1.0 if actual == c.orden else 0.05
    if modo == "golpe":
        return 0.22 + 0.78 * _decay(f)
    if modo == "contratiempo":
        return 0.2 + 0.8 * _decay((f + 0.5) % 1.0)
    if modo == "latido":
        return 0.18 + 0.82 * max(_decay(f, 7), _decay(f - 0.28, 7) * 0.8 if f >= 0.28 else 0)
    if modo == "dembow":
        x = g % 2.0                                  # patrón de 2 tiempos: 0, 0.75, 1, 1.5
        ultimo = max(h for h in (0.0, 0.75, 1.0, 1.5) if h <= x)
        return 0.15 + 0.85 * _decay(x - ultimo, 6)
    if modo == "subida":                             # pulsos cada vez más rápidos
        pulsos = 1 if c.avance < 0.5 else 2 if c.avance < 0.75 else 4
        return (0.25 + 0.6 * c.avance) * (0.3 + 0.7 * _decay((g * pulsos) % 1.0, 4))
    if modo == "relampago":
        bloque = int(c.t * 8)
        return 1.0 if azar(bloque * 3 + c.orden) > 0.86 else 0.06
    if modo == "apagon":                             # todo negro salvo el 1 y el 3
        return _decay(f, 6) if int(g) % 2 == 0 else 0.0
    if modo == "alterna":
        return 1.0 if (int(g) + c.orden) % 2 == 0 else 0.08
    return 1.0


def _movimiento(c: Contexto) -> tuple:
    modo = c.momento.mov
    if c.energia == "Bailable":
        w, tiempo = 2 * math.pi / 4, c.golpe         # un ciclo por compás, atado al tempo
    else:                                            # tranqui ~29 s por vuelta, rápida ~7 s
        w, tiempo = 2 * math.pi * (0.035 if c.energia == "Tranqui" else 0.15) * c.velocidad, c.t
    lado = -1 if c.orden % 2 == 0 else 1
    if modo == "ola":
        return 0.35 * math.sin(w * tiempo + c.pos * 2), 0.25 * math.sin(w * 0.7 * tiempo + c.pos * 2.4)
    if modo == "circulo":
        return 0.45 * math.cos(w * tiempo + c.pos * math.pi), 0.35 * math.sin(w * tiempo + c.pos * math.pi)
    if modo == "abanico":
        apertura = 0.5 + 0.5 * math.sin(w * 0.5 * tiempo)
        return (c.pos - 0.5) * 1.3 * apertura, 0.15 * math.sin(w * tiempo)
    if modo == "cruce":
        return 0.5 * lado * math.sin(w * tiempo), 0.2 * math.cos(w * tiempo)
    if modo == "ballyhoo":
        s = c.orden * 1.7
        return (0.4 * math.sin(w * 0.9 * tiempo + s) * math.cos(w * 0.37 * tiempo + s),
                0.3 * math.sin(w * 0.61 * tiempo + s * 2))
    if modo == "tempo":
        n = int(c.golpe)
        return 0.55 * lado * (1 if (n // 2) % 2 == 0 else -1), 0.2 * (1 if n % 2 == 0 else -1)
    if modo == "techo_piso":
        return 0.0, 0.8 * (1 if int(c.golpe) % 2 == 0 else -1)
    return 0.0, 0.0


def _estrobo(c: Contexto) -> tuple:
    """(estrobo principal 0..1, modo de tiras, tasa de tiras)."""
    modo, g = c.momento.estrobo, c.golpe
    if modo == "tiras_fijas":
        return 0.0, "fija", 0.0
    if modo == "tiras_acento":                       # últimos 2 tiempos de cada 2 compases
        return 0.0, ("estrobo" if int(g) % 8 in (6, 7) else "apagada"), 0.85
    if modo == "tiras_ritmo":                        # en el contratiempo
        return 0.0, ("fija" if (g % 1.0) >= 0.5 and (g % 1.0) < 0.7 else "apagada"), 0.0
    if modo == "subida":
        if c.avance > 0.5:
            return 0.3 + 0.7 * (c.avance - 0.5) * 2, "estrobo", c.avance
        return 0.0, "apagada", 0.0
    if modo == "todo":
        return 0.85, "estrobo", 0.9
    if modo == "relampago":
        rafaga = azar(int(c.t * 3) * 11) > 0.75
        return (0.95 if rafaga else 0.0), ("estrobo" if rafaga else "apagada"), 1.0
    if modo == "golpe_final":
        final = c.avance > 1 - 1 / max(1, c.momento.compases * 4)
        return (0.95 if final else 0.0), ("estrobo" if final else "apagada"), 0.95
    return 0.0, "apagada", 0.0


def _laser(c: Contexto) -> Optional[dict]:
    """Pedido para el láser: figura, tamaño, barrido, dibujo y estrobo, cambiando por frase."""
    modo = c.momento.laser
    if modo == "apagado":
        return None
    figura = c.compas + c.indice_momento * 7          # cambia en cada compás
    pulso = _decay(c.fase, 3)
    # Sin los programas automáticos del láser (barridos, «crece y achica», dibujo): los
    # mueve la consola, así la luz hace exactamente lo que muestra el 3D (pedido del
    # usuario 2026-12-18: «que mantenga igual a lo que dice el 3D»).
    ida_vuelta = _triangulo(c.golpe / 4)               # 0 → 1 → 0 en dos compases
    pedido = {"patron": ("animado", figura), "zoom": ("manual", 0.5), "pan": ("posicion", 0.0),
              "tilt": ("posicion", 0.0), "estrobo": 0, "dibujo": ("ninguno", 0), "puntos": False}
    if modo == "figura":
        pedido.update(patron=("fijo", c.compas // 2 + c.indice_momento * 3), zoom=("manual", 0.35 + 0.6 * pulso))
    elif modo == "animada":
        pedido.update(zoom=("manual", 0.6))
    elif modo == "barrido":
        pedido.update(patron=("fijo", c.compas), pan=("barrido", ida_vuelta * 2 - 1))
    elif modo == "zoom":
        pedido.update(patron=("fijo", c.compas // 2), zoom=("manual", 0.15 + 0.85 * ida_vuelta))
    elif modo == "dibujo":
        # el «dibujo gradual» del láser es un programa suyo: en su lugar la figura se arma
        # creciendo desde un punto en cada compás
        pedido.update(patron=("fijo", c.compas // 2), zoom=("manual", 0.1 + 0.9 * ((c.golpe / 4) % 1.0)))
    elif modo == "estrobo":
        pedido.update(estrobo=6)
    elif modo == "tunel":
        pedido.update(zoom=("manual", 0.1 + 0.9 * ida_vuelta))       # la altura no cambia nunca
    elif modo == "puntos":
        pedido.update(puntos=True)
    return pedido


def _calcular(escena: Escena, c: Contexto) -> Aspecto:
    m = c.momento
    a = Aspecto()
    r, g, b, uv = _color(escena, c)
    a.color, a.uv = (r, g, b), uv
    a.nivel = max(0.0, min(1.0, _luz(c)))
    a.pan, a.tilt = _movimiento(c)
    a.velocidad_motor = {"Tranqui": 0.25, "Rápida": 0.7}.get(escena.energia, 1.0)
    a.estrobo, a.tira, a.tira_tasa = _estrobo(c)
    a.laser = _laser(c)
    a.cubos = m.cubos
    if m.cubos in ("lento", "rapido"):
        # vueltas de los cubos movidas por la consola (no el «automático» de la luz, que
        # además pone sus propios colores): una vuelta entera de ida y otra de vuelta
        # una vuelta (360°) en 8 tiempos lento / 4 tiempos rápido: ~90°/s y ~180°/s a 120 BPM
        a.cubos_fase = _triangulo(c.golpe / (16 if m.cubos == "lento" else 8))
    return a


# Fundido al pasar de un momento al siguiente, en tiempos de la escena (en las tranquilas el
# reloj va a la mitad: 4 = un compás de 8 tiempos de la música). Las bailables cortan en el 1.
FUNDIDO_MOMENTO = {"Tranqui": 4.0, "Rápida": 1.0}


def aspecto(escena: Escena, t: float, k: int, total: int, bpm: float, velocidad: float,
            pos: Optional[float] = None, golpe: Optional[float] = None) -> Aspecto:
    """Cálculo puro de la escena para el equipo en el lugar k (izq → der) de «total».
    «golpe» viene del reloj de tiempos del reproductor (sincronizado con la música);
    si no se pasa, se calcula desde t."""
    if golpe is None:
        golpe = t * bpm / 60 * velocidad
    if escena.energia == "Tranqui":
        golpe *= 0.5                                  # las tranquilas cambian de momento a la mitad
    compas = int(golpe // 4)
    largo = sum(m.compases for m in escena.momentos) or 1
    resto = compas % largo
    for i, m in enumerate(escena.momentos):
        if resto < m.compases:
            break
        resto -= m.compases
    dentro = resto * 4 + golpe % 4.0                  # tiempos desde que empezó el momento
    avance = dentro / (4 * m.compases)
    c = Contexto(t=t, golpe=golpe, fase=golpe % 1.0, compas=compas, momento=m, indice_momento=i,
                 avance=avance, pos=pos if pos is not None else (k / max(1, total - 1)),
                 orden=k, total=total, energia=escena.energia, velocidad=velocidad)
    a = _calcular(escena, c)
    ventana = FUNDIDO_MOMENTO.get(escena.energia, 0.0)
    if ventana and dentro < ventana and len(escena.momentos) > 1:
        # transición: el momento anterior (como terminó) se funde en el nuevo
        j = (i - 1) % len(escena.momentos)
        b = _calcular(escena, replace(c, momento=escena.momentos[j], indice_momento=j, avance=1.0))
        f = _suave(dentro / ventana)
        a.color = _mezclar(b.color, a.color, f)
        a.uv = b.uv + (a.uv - b.uv) * f
        a.nivel = b.nivel + (a.nivel - b.nivel) * f
        a.pan = b.pan + (a.pan - b.pan) * f
        a.tilt = b.tilt + (a.tilt - b.tilt) * f
    return a


# --------------------------------------------------- traducción a canales

AMPLITUD_PAN = 60.0      # grados de barrido a cada lado con pan = ±1
AMPLITUD_TILT = 30.0     # grados de cabeceo a cada lado con tilt = ±1


def _rango(canal: dict, tipo: str) -> Optional[dict]:
    return next((r for r in canal.get("rangos", []) if r["tipo"] == tipo), None)


def _rango_nombre(canal: dict, texto: str) -> Optional[dict]:
    texto = texto.lower()
    return next((r for r in canal.get("rangos", []) if texto in r.get("nombre", "").lower()), None)


def _en_rango(r: dict, f: float) -> int:
    return round(r["desde"] + (r["hasta"] - r["desde"]) * max(0.0, min(1.0, f)))


def _a_dmx_grados(grados: float, recorrido: float, invertir: bool) -> float:
    """Ángulo respecto del centro del recorrido → valor DMX (128 = centro)."""
    if invertir:
        grados = -grados
    return 127.5 + grados / recorrido * 255


def _valor_laser(atr: str, canal: dict, pedido: dict, x_pos: float) -> Optional[float]:
    """Canales propios del láser (K800 y similares) según el pedido de la escena."""
    if atr == "laser.patron":
        tipo, n = pedido["patron"]
        r = _rango(canal, tipo)
        if not r:
            return 0
        ancho = r["hasta"] - r["desde"] + 1
        paso = 3 if tipo == "fijo" else 23            # saltos para que cada figura sea distinta
        return r["desde"] + (n * paso) % ancho
    if atr == "haz.zoom":
        tipo, valor = pedido["zoom"]
        if tipo == "programa":
            r = _rango_nombre(canal, valor)
            return (r["desde"] + 10) if r else 0
        r = _rango(canal, "manual")
        return _en_rango(r, valor) if r else 0
    if atr in ("posicion.pan", "posicion.tilt"):
        tipo, valor = pedido["pan" if atr == "posicion.pan" else "tilt"]
        if tipo == "barrido" and atr == "posicion.pan":
            # barrido hecho por la consola, chico (seguridad: el láser se mueve poco)
            r = _rango(canal, "posicion")
            return _en_rango(r, 0.5 + valor * 0.35 / 2) if r else None
        if tipo == "programa":
            r = _rango_nombre(canal, valor)
            return (r["desde"] + 5) if r else None
        return None                                    # posición: la calcula el caso general
    if atr == "laser.dibujo":
        tipo, _ = pedido["dibujo"]
        r = _rango(canal, "programa") if tipo == "programa" else None
        return (r["desde"] + 40) if r else 0
    if atr == "laser.punto":
        r = _rango(canal, "puntos" if pedido["puntos"] else "normal")
        return r["desde"] if r else 0
    if atr == "obturador":
        return pedido["estrobo"] * 30 + 5 if pedido["estrobo"] else 0
    return None


def grados_cabeza(montaje: Optional[dict], pan: float, tilt: float) -> tuple:
    """(pan, tilt) en grados desde el centro del recorrido para una cabeza móvil: el movimiento
    de la escena (pan, tilt de −1 a 1) alrededor de «tilt_base» del montaje (0 techo · 90
    horizontal), corregido por la «inclinación» del cuerpo como la dibuja el 3D, así una
    cabeza inclinada apunta adonde apuntaría derecha (apuntar.compensar_inclinacion)."""
    montaje = montaje or {}
    return compensar_inclinacion(pan * AMPLITUD_PAN, float(montaje.get("tilt_base", 100)) + tilt * AMPLITUD_TILT,
                                 float(montaje.get("inclinacion", 0) or 0))


def escribir_equipo(universo: bytearray, equipo: dict, a: Aspecto, invertir_velocidad: bool,
                    montaje: Optional[dict] = None) -> None:
    """Pone en el universo los canales del equipo según el aspecto pedido.
    «equipo» es una fila de Patch.resumen() (canales con atributo, celda y rangos).
    «montaje» (del escenario) da la inclinación base y si pan/tilt van invertidos."""
    montaje = montaje or {}
    fisico = equipo.get("fisico", {})
    es_laser = equipo["tipo"] == "laser"
    # color y nivel: mezcla central (blanco, ámbar, lima y UV si los tiene, ganancia,
    # curva del dimmer y dimmer virtual sin canal de intensidad; ver luz.py)
    luz = valores_escena({c["atributo"] for c in equipo["canales"]}, fisico, a.color, a.nivel, a.uv)
    # cabezas móviles: el movimiento alrededor de tilt_base, corregido por la inclinación
    pan_g, tilt_g = grados_cabeza(montaje, a.pan, a.tilt)
    inicio = equipo.get("inicio", equipo["direccion"])       # canal global (universo 1 = dirección)
    for i, c in enumerate(equipo["canales"]):
        dmx = inicio + i
        if dmx > len(universo):
            break
        canal = {**c, "rangos": equipo["rangos"][i] if i < len(equipo["rangos"]) else []}
        atr, celda = c["atributo"], c.get("celda", "")
        v = 0

        # --- láser (equipo láser propio): todo sale del pedido de la escena
        if es_laser and a.laser is not None and atr != "laser.modo":
            especial = _valor_laser(atr, canal, a.laser, 0)
            if especial is not None:
                universo[dmx - 1] = max(0, min(255, int(round(especial))))
                continue
        if es_laser and a.laser is None and atr != "laser.modo" and atr not in ("posicion.pan", "posicion.tilt"):
            v = 0
            if fisico.get("apaga_por_dmx") is False:
                # Láser que no se apaga por DMX (K800, probado 2026-12-18): lo más chico y
                # tenue posible, quieto en el centro (el valor 0 de tamaño es el más grande)
                if atr == "haz.zoom":
                    rr = _rango(canal, "manual")
                    v = rr["desde"] if rr else 0
                elif atr == "laser.punto":
                    rr = _rango(canal, "puntos")
                    v = rr["desde"] if rr else 0
            universo[dmx - 1] = v
            continue

        if atr in luz:
            v = luz[atr]
        elif atr == "color.macro":
            v = tramo_sin_efecto(canal["rangos"])       # nunca una macro: el color lo da la mezcla
        elif atr == "posicion.tilt" and celda and a.cubos in ("lento", "rapido") and equipo["tipo"] == "cabeza_movil":
            # cubos girando: recorren todo su giro (360° en la doble cabeza) de ida y vuelta,
            # cada uno para su lado
            vuelta = a.cubos_fase if not celda.endswith("2") else 1.0 - a.cubos_fase
            v = vuelta * 255
        elif atr in ("posicion.pan", "posicion.tilt"):
            x = a.pan if atr == "posicion.pan" else a.tilt
            if es_laser:
                # seguridad: el láser se mueve poco y no cambia de altura (que no baje al público)
                x = x * 0.35 if atr == "posicion.pan" else 0.0
                centro = _rango(canal, "centro")
                if centro:
                    # K800 (probado 2026-12-18): 0 = quieto en el centro; fuera del barrido de la
                    # escena no se mueve (su tramo manual no tiene un centro conocido)
                    universo[dmx - 1] = centro["desde"]
                    continue
            manual = _rango(canal, "posicion")
            recorrido = fisico.get("pan_grados" if atr == "posicion.pan" else "tilt_grados")
            if manual:
                v = _en_rango(manual, 0.5 + x / 2)
            elif recorrido and equipo["tipo"] == "cabeza_movil":
                tope = recorrido / 2 - 2              # nunca más de lo que la cabeza puede girar
                if atr == "posicion.pan":
                    v = _a_dmx_grados(max(-tope, min(tope, pan_g)), recorrido, montaje.get("invertir_pan", False))
                else:
                    v = _a_dmx_grados(max(-tope, min(tope, tilt_g)), recorrido, montaje.get("invertir_tilt", False))
            else:
                v = 127.5 + 127.5 * x
        elif atr == "posicion.velocidad":
            # con los cubos girando el motor va a fondo para seguir la vuelta
            rapidez = 1.0 if a.cubos in ("lento", "rapido") else a.velocidad_motor
            v = (1 - rapidez) * 255 if invertir_velocidad else rapidez * 255
            # si el perfil marca el tramo de velocidad (p. ej. la Double-Face: de 250 para arriba
            # el canal hace otras cosas), la escena se queda adentro de ese tramo
            tramo = _rango(canal, "velocidad")
            if tramo:
                v = tramo["desde"] + (tramo["hasta"] - tramo["desde"]) * v / 255
        elif atr == "obturador":
            if celda.startswith("Tira"):
                if a.tira == "fija":
                    rr = _rango(canal, "abierto")
                    v = rr["desde"] if rr else 255
                elif a.tira == "estrobo":
                    rr = _rango(canal, "estrobo")
                    v = _en_rango(rr, a.tira_tasa) if rr else 0
                else:
                    rr = _rango(canal, "cerrado")
                    v = rr["desde"] if rr else 0
            elif a.estrobo > 0:
                # destellos por segundo pedidos → valor del tramo (con la velocidad medida
                # de la luz si la tiene: todas las luces destellan igual de rápido)
                rr = _rango(canal, "estrobo")
                v = dmx_para_hz(rr, hz_de_intensidad(a.estrobo)) if rr else 10 + a.estrobo * 245
            else:
                rr = _rango(canal, "abierto")
                v = rr["desde"] if rr else 0
        elif atr == "efecto.programa":
            # Nunca el programa automático de la luz: decide sus propios colores y
            # movimientos y el 3D no puede saber cuáles (usuario 2026-12-18)
            v = tramo_sin_efecto(canal["rangos"])
        elif atr == "laser.modo" and not celda:
            # Láser propio (K800): 210+ manual con la escena, 0 = apagado. El láser de
            # la doble cabeza (con celda) queda en 0 hasta confirmar qué hace «0-9 Abrir».
            manual = _rango(canal, "manual")
            v = manual["desde"] if (a.laser is not None and manual) else 0
        universo[dmx - 1] = max(0, min(255, int(round(v))))


# --------------------------------------------------------- escenas propias

@dataclass
class EscenaPropia:
    """Escena armada por el usuario grabando pasos (pedido 2026-12-18).
    Cada paso guarda los canales (512 por universo usado), cuánto dura y cuánto tarda en
    fundirse desde el anterior."""
    nombre: str
    pasos: list = field(default_factory=list)   # [{"valores": [512], "duracion": s, "fundido": s}]
    energia: str = "Mis escenas"
    paleta: str = ""
    descripcion: str = ""

    def paso_en(self, t: float) -> tuple:
        """(índice del paso, segundos dentro del paso) en el instante t; (0, 0) sin pasos."""
        if not self.pasos:
            return 0, 0.0
        x = t % sum(max(0.1, p["duracion"]) for p in self.pasos)
        for i, p in enumerate(self.pasos):
            d = max(0.1, p["duracion"])
            if x < d:
                return i, x
            x -= d
        return len(self.pasos) - 1, 0.0

    def universo(self, t: float) -> Optional[bytes]:
        """Valores en el instante t (segundos desde que se activó); vuelve a empezar al final."""
        if not self.pasos:
            return None
        total = sum(max(0.1, p["duracion"]) for p in self.pasos)
        x = t % total
        for i, p in enumerate(self.pasos):
            d = max(0.1, p["duracion"])
            if x < d:
                actual = p["valores"]
                fundido = min(max(0.0, p.get("fundido", 0.0)), d)
                if fundido > 0 and x < fundido and len(self.pasos) > 1:
                    previo, actual = _igualar(self.pasos[i - 1]["valores"], actual)
                    f = _suave(x / fundido)
                    return bytes(round(a + (b - a) * f) for a, b in zip(previo, actual))
                return bytes(actual)
            x -= d
        return bytes(self.pasos[-1]["valores"])

    def a_dict(self) -> dict:
        return {"nombre": self.nombre, "pasos": self.pasos}


def _igualar(a, b) -> tuple:
    """Dos listas de canales del mismo largo (la más corta se completa con ceros)."""
    largo = max(len(a), len(b))
    return (bytes(a) + bytes(largo - len(a)), bytes(b) + bytes(largo - len(b)))


def limpiar_paso(paso: dict) -> dict:
    """Valores de 512 en 512 (un universo entero); los universos de más que estén en 0
    no se guardan, así un show de un universo sigue guardando 512."""
    valores = [max(0, min(255, int(v))) for v in list(paso.get("valores", []))[:CANALES_TOTALES]]
    largo = max(CANALES, -(-len(valores) // CANALES) * CANALES)
    valores += [0] * (largo - len(valores))
    while len(valores) > CANALES and not any(valores[-CANALES:]):
        del valores[-CANALES:]
    return {"valores": valores,
            "duracion": max(0.1, min(600.0, float(paso.get("duracion", 2.0)))),
            "fundido": max(0.0, min(60.0, float(paso.get("fundido", 0.0))))}


# -------------------------------------------------------------- reproductor

class Reproductor:
    """Corre la escena activa con fundido entre escenas y la cola. Se consulta desde el motor."""

    def __init__(self, patch_resumen: Callable[[], list], reloj=time.monotonic,
                 montajes: Callable[[], dict] = lambda: {}):
        self._patch = patch_resumen
        self._montajes = montajes
        self._reloj = reloj
        self._candado = threading.Lock()
        self.escenas = {e.nombre: e for e in todas()}
        self.activa: Optional[Escena] = None
        self._anterior: Optional[Escena] = None
        self._fundido_inicio = 0.0
        self.fundido = 2.0
        self._tiempos = (None, None)        # (entrada, salida) del último cambio; None = fundido general
        self._desde_negro = False
        # Reloj de tiempos (golpes): continuo aunque cambien el BPM o la velocidad, y
        # ajustable en fase con los golpes que detecta el BPM automático.
        self._inicio = reloj()
        self._bpm = 120.0
        self._velocidad = 1.0
        # «Al ritmo» acompaña la energía de la música: sólo cambia lo que va por tiempo
        # (colores, respiración, movimientos lentos), nunca el reloj de golpes
        self.ajuste_velocidad = 1.0
        self._golpe_base = 0.0
        self._t_base = self._inicio
        self.bpm_auto = False
        self.bpm_confianza = 0.0
        self._toques: list = []
        # Cola: escenas que se pasan solas, cada una «duracion» segundos; en bucle vuelve al principio.
        self.cola: list[dict] = []          # [{"nombre": ..., "duracion": s}]
        self.bucle = True
        self.cola_activa = False
        self._cola_indice = 0
        self._cola_desde = 0.0
        self._activada_en = reloj()
        self.propias: dict[str, EscenaPropia] = {}
        self.vista_previa: Optional[Callable[[list], list]] = None   # colores por luz de un paso
        # Quién pide los cambios (lo pone el servidor antes de atender cada mensaje:
        # «pantalla», «MIDI», «celular», «OSC», «VirtualDJ»…) y aviso de cada cambio:
        # al_cambiar(evento, nombre de la escena o None, quién). Eventos: «escena»,
        # «detener», «cola», «cola_detenida».
        self.quien = "consola"
        self.al_cambiar: Optional[Callable[[str, Optional[str], str], None]] = None

    def _avisar(self, evento: str, nombre: Optional[str], quien: Optional[str]) -> None:
        if self.al_cambiar is not None:
            try:
                self.al_cambiar(evento, nombre, quien or self.quien)
            except Exception:
                pass                     # el registro nunca frena las luces

    # ------------------------------------------------------- reloj de tiempos

    def golpe_en(self, t_abs: float) -> float:
        """Tiempos (golpes) transcurridos en el instante absoluto t_abs."""
        return self._golpe_base + (t_abs - self._t_base) * self._bpm / 60 * self._velocidad

    def _rebasar(self) -> None:
        ahora = self._reloj()
        self._golpe_base = self.golpe_en(ahora)
        self._t_base = ahora

    @property
    def bpm(self) -> float:
        return self._bpm

    @bpm.setter
    def bpm(self, valor: float) -> None:
        self._rebasar()
        self._bpm = max(40.0, min(220.0, float(valor)))

    @property
    def velocidad(self) -> float:
        return self._velocidad

    @velocidad.setter
    def velocidad(self, valor: float) -> None:
        self._rebasar()
        self._velocidad = float(valor)

    def sincronizar(self, bpm: float, desde_golpe: float, confianza: float = 1.0) -> None:
        """BPM automático: fija el tempo detectado y corre la fase para que el último
        golpe detectado (hace «desde_golpe» segundos) caiga en un tiempo entero."""
        if not 40 <= bpm <= 220:
            return
        self.bpm_confianza = float(confianza)
        if abs(bpm - self._bpm) > 0.3:
            self.bpm = round(bpm, 1)
        golpe = self.golpe_en(self._reloj() - max(0.0, float(desde_golpe)))
        error = golpe - round(golpe)
        self._golpe_base -= error * 0.6                 # corrección suave, sin saltos bruscos

    def seguir_golpe(self, bpm: float, pos: Optional[int] = None) -> bool:
        """Tempo externo exacto (VirtualDJ por OS2L): se llama justo cuando suena un golpe.
        El BPM queda el que manda el programa y ese instante cae en un tiempo entero; con
        «pos» (número de golpe de la canción) los compases y las frases también quedan
        alineados: según os2l.org, pos % 4 == 0 es el primer tiempo del compás y
        pos % 16 == 0 el borde de una frase de 16 golpes (ahí cambia «Al ritmo»).
        False si el BPM no sirve."""
        try:
            bpm = float(bpm)
        except (TypeError, ValueError):
            return False
        if not 40 <= bpm <= 220:                         # 0 = tema parado
            return False
        self.bpm_confianza = 1.0
        if abs(bpm - self._bpm) > 0.005:
            self.bpm = round(bpm, 2)
        golpe = self.golpe_en(self._reloj())
        if pos is None:
            destino = round(golpe)
        else:
            # el instante más cercano que está en el mismo lugar de la frase de 16 que «pos»
            destino = golpe + ((int(pos) - golpe + 8) % 16) - 8
        self._golpe_base += destino - golpe
        return True

    # --------------------------------------------------------- escenas propias

    def poner_propias(self, lista: list) -> None:
        with self._candado:
            self.propias = {}
            for d in lista:
                nombre = str(d.get("nombre", "")).strip()[:40]
                if nombre and nombre not in self.escenas:
                    self.propias[nombre] = EscenaPropia(nombre, [limpiar_paso(p) for p in d.get("pasos", [])])

    def propias_a_dict(self) -> list:
        return [e.a_dict() for e in self.propias.values()]

    def propia(self, nombre: str, crear: bool = False) -> EscenaPropia:
        nombre = str(nombre).strip()[:40]
        if not nombre:
            raise ValueError("la escena necesita un nombre")
        if nombre in self.escenas:
            raise ValueError(f"«{nombre}» es el nombre de una escena automática: elegí otro")
        if nombre not in self.propias:
            if not crear:
                raise ValueError(f"no existe la escena «{nombre}»")
            self.propias[nombre] = EscenaPropia(nombre)
        return self.propias[nombre]

    def _buscar(self, nombre: str):
        nombre = self._nombre_actual(nombre)
        return self.escenas.get(nombre) or self.propias.get(nombre)

    # -------------------------------------------------------------- cola

    def _nombre_actual(self, nombre: str) -> str:
        """Acepta los nombres de la primera versión («Océano · Tranqui») y los traduce."""
        if nombre in self.escenas or " · " not in str(nombre):
            return nombre
        return NOMBRES_VIEJOS.get(str(nombre), nombre)

    def poner_cola(self, cola: list, bucle: bool) -> None:
        limpia = []
        for item in cola:
            nombre = self._nombre_actual(item.get("nombre"))
            if nombre not in self.escenas and nombre not in self.propias:
                raise ValueError(f"no existe la escena «{item.get('nombre')}»")
            limpia.append({"nombre": nombre, "duracion": max(5.0, min(3600.0, float(item.get("duracion", 60))))})
        with self._candado:
            self.cola = limpia
            self.bucle = bool(bucle)
            if not limpia:
                self.cola_activa = False
            self._cola_indice = min(self._cola_indice, max(0, len(limpia) - 1))

    def reproducir_cola(self, desde: int = 0, quien: Optional[str] = None) -> None:
        if not self.cola:
            raise ValueError("la cola está vacía")
        self._cola_indice = max(0, min(desde, len(self.cola) - 1))
        self.cola_activa = True
        self._cola_desde = self._reloj()
        quien = quien or self.quien
        self._avisar("cola", None, quien)
        self.activar(self.cola[self._cola_indice]["nombre"], quien=f"la cola (la arrancó: {quien})")

    def detener_cola(self, quien: Optional[str] = None) -> None:
        if self.cola_activa:
            self._avisar("cola_detenida", None, quien)
        self.cola_activa = False

    def siguiente(self, quien: Optional[str] = None) -> None:
        """Pasa a la próxima escena de la cola (o termina si no hay bucle)."""
        if not self.cola_activa or not self.cola:
            return
        proximo = self._cola_indice + 1
        if proximo >= len(self.cola):
            if not self.bucle:
                self.cola_activa = False
                self._avisar("cola_detenida", None, "la cola (terminó)")
                return
            proximo = 0
        self._cola_indice = proximo
        self._cola_desde = self._reloj()
        self.activar(self.cola[proximo]["nombre"], quien=quien or "la cola")

    def _avanzar_cola(self) -> None:
        if self.cola_activa and self.cola:
            if self._reloj() - self._cola_desde >= self.cola[self._cola_indice]["duracion"]:
                self.siguiente("la cola" + (" en bucle" if self.bucle else ""))

    # ------------------------------------------------------------ escenas

    def activar(self, nombre: str, entrada: Optional[float] = None, salida: Optional[float] = None,
                quien: Optional[str] = None) -> None:
        """«entrada» / «salida»: tiempos propios de la lista de cues (pedido 2026-12-18): lo que
        sube tarda «entrada» y lo que baja tarda «salida». Sin ellos se usa el fundido general.
        «quien»: quién la pide (para el registro); si no, self.quien."""
        escena = self._buscar(nombre)
        if escena is None:
            raise ValueError(f"no existe la escena «{nombre}»")
        self.activar_escena(escena, entrada, salida, quien=quien)

    def activar_escena(self, escena, entrada: Optional[float] = None, salida: Optional[float] = None,
                       quien: Optional[str] = None) -> None:
        """Pone una escena (automática o propia, aunque no esté guardada, p. ej. el
        reposo de «Al ritmo») con fundido desde la actual."""
        with self._candado:
            self._anterior = self.activa
            self.activa = escena
            self._fundido_inicio = self._reloj()
            self._activada_en = self._fundido_inicio
            self._tiempos = (entrada, salida)
            # una cue entra desde negro aunque no hubiera escena antes (si no, aparece de golpe)
            self._desde_negro = entrada is not None
        self._avisar("escena", getattr(escena, "nombre", None), quien)

    def detener(self, entrada: Optional[float] = None, salida: Optional[float] = None,
                quien: Optional[str] = None) -> None:
        with self._candado:
            self._anterior = self.activa
            self.activa = None
            self._fundido_inicio = self._reloj()
            self._tiempos = (entrada, salida)
            self._desde_negro = False
        anterior = self._anterior
        if anterior is not None:
            self._avisar("detener", getattr(anterior, "nombre", None), quien)

    def propia_en_curso(self) -> Optional[tuple]:
        """(escena propia, segundos desde que se activó) si hay una andando sin fundido
        entre escenas en curso (lo usa Move in Black para pre-posicionar)."""
        with self._candado:
            activa, anterior, desde = self.activa, self._anterior, self._activada_en
        if isinstance(activa, EscenaPropia) and anterior is None:
            return activa, self._reloj() - desde
        return None

    def tocar_tempo(self) -> float:
        """Tap tempo: el promedio de los últimos toques fija el BPM."""
        ahora = self._reloj()
        self._toques = [x for x in self._toques if ahora - x < 3.0] + [ahora]
        if len(self._toques) >= 2:
            pasos = [b - a for a, b in zip(self._toques, self._toques[1:])]
            self.bpm = round(max(40.0, min(220.0, 60 / (sum(pasos) / len(pasos)))), 1)
        return self.bpm

    def _universo(self, escena, t: float, equipos: list) -> Optional[bytearray]:
        if escena is None:
            return None
        if isinstance(escena, EscenaPropia):
            valores = escena.universo(self._reloj() - self._activada_en)
            return bytearray(valores) if valores is not None else bytearray(CANALES)
        # 512 por universo, hasta el último universo con equipos
        u = bytearray(max([CANALES] + [-(-e.get("fin", 0) // CANALES) * CANALES for e in equipos]))
        montajes = self._montajes() or {}
        # las máquinas de humo no son luces: las maneja el botón de humo
        con_perfil = [e for e in equipos if e["perfil"] and e.get("tipo") != "humo"]
        # orden izquierda → derecha según la posición en la barra (escenario)
        con_perfil.sort(key=lambda e: (montajes.get(str(e["numero"]), {}).get("desplazamiento", 0), e["numero"]))
        total = len(con_perfil)
        golpe = self.golpe_en(self._reloj())
        for k, e in enumerate(con_perfil):
            a = aspecto(escena, t, k, total, self.bpm, self.velocidad * self.ajuste_velocidad, golpe=golpe)
            invertir = e["perfil"].endswith("doble-cabeza-laser")       # su canal 4: 0 = rápido
            escribir_equipo(u, e, a, invertir, montajes.get(str(e["numero"])))
            if es_por_pixel(e):                 # barras / matrix: olas y cometas por píxel
                pintar_escena(u, e, a, escena.colores, escena.energia, t, golpe, k, montajes.get(str(e["numero"])))
        return u

    def calcular(self) -> Optional[bytes]:
        """Universo de la escena (con fundido), o None si no hay escena ni fundido en curso."""
        self._avanzar_cola()
        with self._candado:
            activa, anterior, inicio = self.activa, self._anterior, self._fundido_inicio
        ahora = self._reloj()
        t = ahora - self._inicio
        equipos = self._patch()
        nueva = self._universo(activa, t, equipos)
        entrada, salida = (self.fundido if x is None else x for x in self._tiempos)
        sube = min(1.0, (ahora - inicio) / entrada) if entrada > 0 else 1.0
        baja = min(1.0, (ahora - inicio) / salida) if salida > 0 else 1.0
        terminado = sube >= 1.0 and baja >= 1.0
        if terminado or (anterior is None and not self._desde_negro):
            if terminado:
                with self._candado:
                    self._anterior = None
                    self._desde_negro = False
            return bytes(nueva) if nueva is not None else None
        vieja = self._universo(anterior, t, equipos) or bytearray(CANALES)
        # universos de distinto largo (varios universos): se igualan
        vieja, nueva = _igualar(vieja, nueva or bytearray(CANALES))
        if sube == baja:
            return bytes(round(a + (b - a) * sube) for a, b in zip(vieja, nueva))
        # fundido partido (como en las consolas de teatro): cada canal con su tiempo
        return bytes(round(a + (b - a) * (sube if b >= a else baja)) for a, b in zip(vieja, nueva))

    def estado(self) -> dict:
        restante = None
        if self.cola_activa and self.cola:
            restante = max(0.0, self.cola[self._cola_indice]["duracion"] - (self._reloj() - self._cola_desde))
        return {"activa": self.activa.nombre if self.activa else None, "bpm": self.bpm,
                "bpm_auto": self.bpm_auto, "bpm_confianza": round(self.bpm_confianza, 2),
                "velocidad": self.velocidad, "fundido": self.fundido,
                "cola": self.cola, "bucle": self.bucle, "cola_activa": self.cola_activa,
                "cola_indice": self._cola_indice, "cola_restante": restante,
                "lista": [{"nombre": e.nombre, "paleta": e.paleta, "energia": e.energia,
                           "descripcion": e.descripcion, "momentos": len(e.momentos),
                           "colores": [tono_hex(x) for x in PALETAS[e.paleta]]} for e in self.escenas.values()],
                "propias": [{"nombre": e.nombre, "pasos": [
                    {"duracion": p["duracion"], "fundido": p["fundido"],
                     "colores": self.vista_previa(p["valores"]) if self.vista_previa else []}
                    for p in e.pasos]} for e in self.propias.values()]}
