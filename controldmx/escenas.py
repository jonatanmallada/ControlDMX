"""
Escenas: coreografías de luces (rediseño del 2026-12-18, a pedido del usuario:
«muy básicas, no tienen estrobo, siempre hacen lo mismo; el láser y los PAR hacen
siempre lo mismo; quiero escenas fuera de serie»).

Cada escena es una secuencia de **momentos** que se pasan solos cada tantos compases
(intro, subida, golpe, respiro…). Cada momento combina:

- color:      suave · unísono · golpe · alternado · espejo · ola · arcoíris · fuego · blanco
- luz:        fija · respira · velas · ola · persecución · ping-pong · golpe · contratiempo
              · latido · dembow · subida · relámpago · apagón · alterna
- movimiento: quieto · ola · círculo · abanico · cruce · ballyhoo · tempo · techo-piso
- estrobo:    no · tiras fijas · tiras en acento · tiras al ritmo · subida · todo
              · relámpago · golpe final
- láser:      apagado · figura · animada · barrido · zoom · dibujo · estrobo · túnel · puntos
- cubos (doble cabeza): siguen el movimiento · giro lento · giro rápido (motor propio)

Todo se calcula por función (intensidad, color, pan, tilt, estrobo…) y se traduce
a canales con el patch, así sirve para cualquier luz de la biblioteca. El orden
izquierda → derecha sale de la posición de cada luz en la barra (escenario).
Los faders arriba de 0 siguen mandando sobre la escena.
"""

import math
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .luz import dmx_para_hz, hz_de_intensidad, tramo_sin_efecto, valores_luz
from .pixeles import es_por_pixel, pintar_escena
from .protocolo import CANALES, CANALES_TOTALES

# ------------------------------------------------------------------ paletas

PALETAS = {
    "Océano": ["#0040ff", "#00b4ff", "#00ffd0", "#0070ff"],
    "Atardecer": ["#ff3000", "#ff8000", "#ffb000", "#ff0050"],
    "Bosque": ["#00ff30", "#00ffa0", "#60ff00", "#00c080"],
    "Lavanda": ["#8000ff", "#ff00c0", "#c000ff", "#4000ff"],
    "Fuego y hielo": ["#ff2000", "#0050ff", "#ff6000", "#00c0ff"],
    "Neón": ["#ff00a0", "#00e0ff", "#a000ff", "#00ff90"],
    "Tropical": ["#00ff40", "#ffe000", "#ff7000", "#00ffc0"],
    "Rojo pasión": ["#ff0000", "#ff0040", "#c00000", "#ff2000"],
    "Hielo": ["#ffffff", "#a0e0ff", "#4080ff", "#e0f0ff"],
    "Arcoíris": ["#ff0000", "#ffa000", "#ffff00", "#00ff00", "#00a0ff", "#8000ff"],
}

ENERGIAS = ("Tranqui", "Rápida", "Bailable")


def _rgb(hex_color: str) -> tuple:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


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


@dataclass(frozen=True)
class Escena:
    nombre: str
    paleta: str
    energia: str
    descripcion: str = ""
    momentos: tuple = field(default_factory=tuple)

    @property
    def colores(self) -> list:
        return [_rgb(c) for c in PALETAS[self.paleta]]


def _E(nombre, paleta, energia, descripcion, *momentos) -> Escena:
    return Escena(nombre, paleta, energia, descripcion, tuple(momentos))


# ---------------------------------------------------------------- las 30

ESCENAS = [
    # ------------------------------------------------ Tranqui: colores iguales, todo lento
    _E("Marea", "Océano", "Tranqui", "Azules que van y vienen como olas",
       M(8, "suave", "ola", "ola"), M(8, "suave", "respira", "circulo", cubos="lento")),
    _E("Atardecer dorado", "Atardecer", "Tranqui", "Naranjas cálidos que respiran, tiras encendidas",
       M(8, "suave", "respira", "abanico", "tiras_fijas"), M(8, "ola", "ola", "ola")),
    _E("Bosque encantado", "Bosque", "Tranqui", "Verdes que titilan como luciérnagas, láser dibujando",
       M(8, "suave", "velas", "ballyhoo"), M(8, "suave", "respira", "ola", laser="dibujo")),
    _E("Nebulosa", "Lavanda", "Tranqui", "Violetas flotando, cubos girando despacio, láser de puntos",
       M(8, "suave", "respira", "circulo", cubos="lento"), M(8, "ola", "ola", "ballyhoo", laser="puntos")),
    _E("Brasas", "Fuego y hielo", "Tranqui", "Rojo y azul que se cruzan lento",
       M(8, "espejo", "respira", "cruce"), M(8, "suave", "velas", "ola")),
    _E("Lounge neón", "Neón", "Tranqui", "Rosa y cian de bar, movimientos mínimos",
       M(8, "suave", "respira", "ola"), M(8, "suave", "fija", "abanico", "tiras_fijas")),
    _E("Brisa tropical", "Tropical", "Tranqui", "Verdes y amarillos que se mecen",
       M(8, "ola", "ola", "abanico"), M(8, "suave", "respira", "ballyhoo")),
    _E("Velas", "Rojo pasión", "Tranqui", "Rojos con parpadeo de vela, íntimo",
       M(8, "suave", "velas", "quieto"), M(8, "suave", "respira", "ola")),
    _E("Glaciar", "Hielo", "Tranqui", "Blancos y celestes fríos, láser zoom lento",
       M(8, "suave", "respira", "circulo"), M(8, "suave", "ola", "ola", laser="zoom")),
    _E("Aurora", "Arcoíris", "Tranqui", "Los colores pasan despacio de una luz a la otra",
       M(8, "ola", "ola", "ballyhoo"), M(8, "suave", "respira", "circulo", laser="dibujo", cubos="lento")),

    # ------------------------------------------------ Rápida: mismos colores, más energía
    _E("Corriente", "Océano", "Rápida", "Olas rápidas de azul con persecución",
       M(4, "ola", "persecucion", "ola"), M(4, "golpe", "ola", "circulo", "tiras_acento", "figura")),
    _E("Fuego", "Atardecer", "Rápida", "Llamas: parpadeo naranja y tiras chispeando",
       M(4, "fuego", "velas", "ballyhoo", "tiras_ritmo"), M(4, "alternado", "alterna", "cruce", laser="animada")),
    _E("Persecución", "Bosque", "Rápida", "La luz corre de una punta a la otra",
       M(4, "unisono", "persecucion", "tempo"), M(4, "alternado", "pingpong", "abanico", "tiras_acento", "barrido")),
    _E("Pulso violeta", "Lavanda", "Rápida", "Latidos violetas y cubos girando",
       M(4, "golpe", "latido", "circulo", cubos="rapido"), M(4, "espejo", "contratiempo", "cruce", "tiras_ritmo", "zoom")),
    _E("Tormenta", "Fuego y hielo", "Rápida", "Oscuro con relámpagos de estrobo",
       M(4, "blanco", "relampago", "ballyhoo", "relampago"), M(4, "espejo", "ola", "cruce", laser="estrobo")),
    _E("Ping-pong neón", "Neón", "Rápida", "La luz rebota de izquierda a derecha",
       M(4, "alternado", "pingpong", "tempo", laser="animada"), M(4, "golpe", "golpe", "abanico", "tiras_acento")),
    _E("Carnaval", "Tropical", "Rápida", "Colores alternados y abanicos",
       M(4, "alternado", "alterna", "abanico", "tiras_ritmo"), M(4, "ola", "persecucion", "circulo", laser="figura")),
    _E("Latido", "Rojo pasión", "Rápida", "Doble golpe como un corazón",
       M(4, "unisono", "latido", "quieto"), M(4, "espejo", "latido", "cruce", "golpe_final", "figura")),
    _E("Ventisca", "Hielo", "Rápida", "Blanco helado, rachas de estrobo",
       M(4, "suave", "ola", "ballyhoo", "tiras_acento"), M(4, "blanco", "relampago", "techo_piso", "relampago", "puntos")),
    _E("Carrusel", "Arcoíris", "Rápida", "Cada luz de un color, girando como calesita",
       M(4, "arcoiris", "fija", "circulo", cubos="rapido"), M(4, "arcoiris", "persecucion", "ola", laser="tunel")),

    # ------------------------------------------------ Bailable: al tempo, con subidas y golpes
    _E("Ola gigante", "Océano", "Bailable", "Subida con estrobo creciente y explosión",
       M(4, "unisono", "golpe", "tempo", "tiras_acento", "figura"),
       M(2, "golpe", "subida", "techo_piso", "subida", "zoom"),
       M(4, "alternado", "golpe", "cruce", "todo", "tunel", "rapido"),
       M(4, "ola", "persecucion", "ola", "tiras_ritmo", "barrido")),
    _E("Cumbia", "Atardecer", "Bailable", "Contratiempo y caderas: barridos de lado a lado",
       M(4, "alternado", "contratiempo", "cruce", "tiras_ritmo", "animada"),
       M(4, "golpe", "golpe", "tempo", "tiras_acento", "barrido"),
       M(4, "espejo", "pingpong", "abanico", laser="figura")),
    _E("Selva", "Bosque", "Bailable", "Ritmo dembow, verdes salvajes y láser en puntos",
       M(4, "golpe", "dembow", "tempo", "tiras_ritmo", "puntos"),
       M(4, "alternado", "persecucion", "ballyhoo", "tiras_acento", "animada", "lento"),
       M(4, "unisono", "subida", "techo_piso", "subida", "estrobo")),
    _E("Rave", "Lavanda", "Bailable", "Túnel de láser, estrobos y cubos a fondo",
       M(4, "golpe", "golpe", "circulo", "tiras_ritmo", "tunel", "rapido"),
       M(2, "unisono", "subida", "techo_piso", "subida", "zoom"),
       M(4, "alternado", "apagon", "cruce", "todo", "estrobo", "rapido"),
       M(4, "espejo", "contratiempo", "abanico", "tiras_acento", "animada")),
    _E("Choque", "Fuego y hielo", "Bailable", "Rojo contra azul, golpes de martillo",
       M(4, "espejo", "golpe", "cruce", "tiras_acento", "figura"),
       M(4, "espejo", "alterna", "tempo", "tiras_ritmo", "barrido"),
       M(2, "blanco", "subida", "techo_piso", "subida", "estrobo"),
       M(4, "alternado", "golpe", "abanico", "todo", "tunel", "rapido")),
    _E("Láser show", "Neón", "Bailable", "El láser es protagonista: figura nueva en cada compás",
       M(4, "unisono", "respira", "quieto", "no", "animada"),
       M(4, "golpe", "golpe", "ola", "tiras_acento", "tunel"),
       M(4, "alternado", "contratiempo", "abanico", "no", "dibujo"),
       M(4, "golpe", "golpe", "cruce", "golpe_final", "puntos")),
    _E("Fiesta tropical", "Tropical", "Bailable", "Alegre: colores que saltan y abanicos",
       M(4, "golpe", "golpe", "abanico", "tiras_ritmo", "animada"),
       M(4, "alternado", "pingpong", "tempo", "tiras_acento", "figura", "lento"),
       M(4, "arcoiris", "persecucion", "circulo", "golpe_final", "zoom")),
    _E("Reggaetón", "Rojo pasión", "Bailable", "Golpes en dembow, rojos y cubos girando",
       M(4, "unisono", "dembow", "tempo", "tiras_ritmo", "figura"),
       M(4, "espejo", "dembow", "cruce", "tiras_acento", "barrido", "rapido"),
       M(2, "golpe", "subida", "techo_piso", "subida", "estrobo"),
       M(4, "alternado", "golpe", "abanico", "todo", "animada")),
    _E("Techno blanco", "Hielo", "Bailable", "Blanco duro, apagones y estrobo seco",
       M(4, "blanco", "apagon", "tempo", "tiras_acento", "estrobo"),
       M(4, "blanco", "golpe", "techo_piso", "tiras_ritmo", "tunel", "rapido"),
       M(2, "blanco", "subida", "quieto", "subida", "zoom"),
       M(4, "suave", "persecucion", "cruce", "todo", "puntos")),
    _E("Festival", "Arcoíris", "Bailable", "Todo junto: arcoíris, láser, estrobo y cubos",
       M(4, "arcoiris", "golpe", "circulo", "tiras_acento", "animada", "rapido"),
       M(4, "golpe", "persecucion", "abanico", "tiras_ritmo", "tunel"),
       M(2, "unisono", "subida", "techo_piso", "subida", "zoom"),
       M(4, "arcoiris", "golpe", "cruce", "todo", "estrobo", "rapido")),
]

assert len(ESCENAS) == 30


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


def _color(esc: Escena, c: Contexto) -> tuple:
    C, n, modo = esc.colores, len(esc.colores), c.momento.color
    periodo = {"Tranqui": 18.0, "Rápida": 5.0}.get(c.energia, 4.0) / c.velocidad
    if modo == "suave":
        x = c.t / periodo
        i = int(x) % n
        return _mezclar(C[i], C[(i + 1) % n], _suave(x - int(x)))
    if modo == "ola":
        x = c.t / periodo + c.pos * 0.8
        i = int(x) % n
        return _mezclar(C[i], C[(i + 1) % n], _suave(x - int(x)))
    if modo == "golpe":
        return C[int(c.golpe) % n]
    if modo == "alternado":
        return C[(c.compas + c.orden) % n]
    if modo == "espejo":
        lado = 0 if c.pos < 0.5 else 1
        return C[(lado + int(c.golpe / 2)) % 2 % n]
    if modo == "arcoiris":
        return _hsl(c.pos * 0.8 + c.t * 0.08 * c.velocidad)
    if modo == "fuego":
        return _mezclar(C[0], C[min(1, n - 1)], azar(int(c.t * 6) + c.orden * 17))
    if modo == "blanco":
        return (1.0, 1.0, 1.0)
    return C[c.compas % n]          # unísono: cambia en cada compás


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
    avance = (resto + (golpe / 4) % 1.0) / m.compases
    c = Contexto(t=t, golpe=golpe, fase=golpe % 1.0, compas=compas, momento=m, indice_momento=i,
                 avance=avance, pos=pos if pos is not None else (k / max(1, total - 1)),
                 orden=k, total=total, energia=escena.energia, velocidad=velocidad)
    a = Aspecto()
    a.color = _color(escena, c)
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
        a.cubos_fase = _triangulo(golpe / (16 if m.cubos == "lento" else 8))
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
    luz = valores_luz({c["atributo"] for c in equipo["canales"]}, fisico, a.color, a.nivel, uv_auto=True)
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
                if atr == "posicion.pan":
                    v = _a_dmx_grados(x * AMPLITUD_PAN, recorrido, montaje.get("invertir_pan", False))
                else:
                    grados = montaje.get("tilt_base", 100) + x * AMPLITUD_TILT
                    tope = recorrido / 2 - 2          # nunca más de lo que la cabeza puede inclinar
                    grados = max(-tope, min(tope, grados))
                    v = _a_dmx_grados(grados, recorrido, montaje.get("invertir_tilt", False))
            else:
                v = 127.5 + 127.5 * x
        elif atr == "posicion.velocidad":
            # con los cubos girando el motor va a fondo para seguir la vuelta
            rapidez = 1.0 if a.cubos in ("lento", "rapido") else a.velocidad_motor
            v = (1 - rapidez) * 255 if invertir_velocidad else rapidez * 255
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
        paleta, _, energia = str(nombre).partition(" · ")
        return next((e.nombre for e in self.escenas.values()
                     if e.paleta == paleta and e.energia == energia), nombre)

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

    def reproducir_cola(self, desde: int = 0) -> None:
        if not self.cola:
            raise ValueError("la cola está vacía")
        self._cola_indice = max(0, min(desde, len(self.cola) - 1))
        self.cola_activa = True
        self._cola_desde = self._reloj()
        self.activar(self.cola[self._cola_indice]["nombre"])

    def detener_cola(self) -> None:
        self.cola_activa = False

    def siguiente(self) -> None:
        """Pasa a la próxima escena de la cola (o termina si no hay bucle)."""
        if not self.cola_activa or not self.cola:
            return
        proximo = self._cola_indice + 1
        if proximo >= len(self.cola):
            if not self.bucle:
                self.cola_activa = False
                return
            proximo = 0
        self._cola_indice = proximo
        self._cola_desde = self._reloj()
        self.activar(self.cola[proximo]["nombre"])

    def _avanzar_cola(self) -> None:
        if self.cola_activa and self.cola:
            if self._reloj() - self._cola_desde >= self.cola[self._cola_indice]["duracion"]:
                self.siguiente()

    # ------------------------------------------------------------ escenas

    def activar(self, nombre: str, entrada: Optional[float] = None, salida: Optional[float] = None) -> None:
        """«entrada» / «salida»: tiempos propios de la lista de cues (pedido 2026-12-18): lo que
        sube tarda «entrada» y lo que baja tarda «salida». Sin ellos se usa el fundido general."""
        escena = self._buscar(nombre)
        if escena is None:
            raise ValueError(f"no existe la escena «{nombre}»")
        self.activar_escena(escena, entrada, salida)

    def activar_escena(self, escena, entrada: Optional[float] = None, salida: Optional[float] = None) -> None:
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

    def detener(self, entrada: Optional[float] = None, salida: Optional[float] = None) -> None:
        with self._candado:
            self._anterior = self.activa
            self.activa = None
            self._fundido_inicio = self._reloj()
            self._tiempos = (entrada, salida)
            self._desde_negro = False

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
                           "colores": PALETAS[e.paleta]} for e in self.escenas.values()],
                "propias": [{"nombre": e.nombre, "pasos": [
                    {"duracion": p["duracion"], "fundido": p["fundido"],
                     "colores": self.vista_previa(p["valores"]) if self.vista_previa else []}
                    for p in e.pasos]} for e in self.propias.values()]}
