"""
Ejecutores (pedido 2026-12-18): una fila de faders y botones para tocar en vivo, como
los «playbacks» de las consolas profesionales. Cada ejecutor tiene:

- un fader (nivel 0..255): cuánto pesa sobre lo que ya está saliendo,
- un botón: «flash» (mientras se mantiene) o «toggle» (prende / apaga),
- un contenido:
    · acción: estrobo total, blanco a fondo, apagón, ráfaga de color, láser apagado,
      cabezas al público, cabezas al techo
    · look: valores capturados del programador (o de la salida)
    · escena: dispara una escena (automática o propia)
    · efecto: ondas de intensidad, persecuciones, círculos, arcoíris… atados al BPM

Los ejecutores activos se aplican después del programador, en orden 1 → N. Cada canal
que toca un ejecutor se mezcla: base + (objetivo − base) × nivel.
"""

import math
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional

from .escenas import _a_dmx_grados, _hsl, _rango, _rgb, azar, grados_cabeza
from .grupos import ordenar, partir
from .luz import ATRIBUTOS_COLOR, dmx_para_hz, hz_de_intensidad, mezclar, tramo_sin_efecto, valores_luz
from .protocolo import CANALES_TOTALES
from .pixeles import REPARTOS_PIXEL, elementos

CANTIDAD = 8
TIPOS = ("vacio", "accion", "look", "escena", "efecto")
MODOS = ("flash", "toggle")

ACCIONES = {
    "estrobo": "Estrobo total",
    "blanco": "Blanco a fondo",
    "apagon": "Apagón",
    "color": "Ráfaga de color",
    "laser_off": "Láser apagado",
    "cabezas_publico": "Cabezas al público",
    "cabezas_techo": "Cabezas al techo",
}

FORMAS = ("seno", "cuadrada", "sierra", "rampa_abajo", "triangulo", "pulso", "azar")
ATRIBUTOS_EFECTO = ("intensidad", "color", "pan", "tilt")
# Cómo se reparte el ciclo entre las luces (orden izquierda → derecha del escenario)
SINCRONIAS = {
    "igual": "Todas iguales",
    "ola": "En ola (una detrás de otra)",
    "mitades": "Mitades en contra",
    "pares": "Una sí, una no (alternadas en contra)",
}
# Espejo de los movimientos: quiénes van al revés
ESPEJOS = {
    "ninguno": "Sin espejo",
    "derecha": "Mitad derecha en espejo",
    "pares": "Alternadas en espejo (2.ª, 4.ª, 6.ª…)",
    "por_luz": "Elegir luz por luz",
}
EJES_ESPEJO = ("pan", "tilt", "ambos")

# Efectos listos para cargar (el usuario los ajusta después)
EFECTOS_PRESET = {
    "Ola de intensidad": {"capas": [{"atributo": "intensidad", "forma": "seno", "desfase": 0}],
                          "ciclo": 2, "tamano": 1.0, "reparto": 1.0},
    "Persecución": {"capas": [{"atributo": "intensidad", "forma": "cuadrada", "desfase": 0}],
                    "ciclo": 1, "tamano": 1.0, "reparto": 1.0},
    "Golpe al tempo": {"capas": [{"atributo": "intensidad", "forma": "pulso", "desfase": 0}],
                       "ciclo": 1, "tamano": 1.0, "reparto": 0.0},
    "Chispas al azar": {"capas": [{"atributo": "intensidad", "forma": "azar", "desfase": 0}],
                        "ciclo": 0.5, "tamano": 1.0, "reparto": 1.0},
    "Arcoíris": {"capas": [{"atributo": "color", "forma": "sierra", "desfase": 0}],
                 "ciclo": 8, "tamano": 1.0, "reparto": 0.5, "colores": []},
    "Dos colores": {"capas": [{"atributo": "color", "forma": "cuadrada", "desfase": 0}],
                    "ciclo": 2, "tamano": 1.0, "reparto": 1.0, "colores": ["#ff0040", "#0060ff"]},
    "Círculo": {"capas": [{"atributo": "pan", "forma": "seno", "desfase": 0},
                          {"atributo": "tilt", "forma": "seno", "desfase": 0.25}],
                "ciclo": 4, "tamano": 0.5, "reparto": 0.5},
    "Barrido": {"capas": [{"atributo": "pan", "forma": "triangulo", "desfase": 0}],
                "ciclo": 4, "tamano": 0.6, "reparto": 0.0},
    "Abanico": {"capas": [{"atributo": "pan", "forma": "seno", "desfase": 0}],
                "ciclo": 8, "tamano": 0.6, "reparto": 1.0},
    "Cabeceo": {"capas": [{"atributo": "tilt", "forma": "seno", "desfase": 0}],
                "ciclo": 2, "tamano": 0.4, "reparto": 0.5},
}


def forma(nombre: str, fase: float, semilla: float = 0.0) -> float:
    """Valor 0..1 de la forma de onda en la fase 0..1."""
    f = fase % 1.0
    if nombre == "cuadrada":
        return 1.0 if f < 0.5 else 0.0
    if nombre == "sierra":
        return f
    if nombre == "rampa_abajo":
        return 1.0 - f
    if nombre == "triangulo":
        return 1.0 - abs(2 * f - 1)
    if nombre == "pulso":
        return math.exp(-f * 6)
    if nombre == "azar":
        return azar(math.floor(semilla) * 7.31 + 1.7)
    return 0.5 - 0.5 * math.cos(2 * math.pi * f)          # seno (empieza abajo)


@dataclass
class Ejecutor:
    numero: int
    nombre: str = ""
    tipo: str = "vacio"
    modo: str = "flash"
    nivel: int = 255
    datos: dict = field(default_factory=dict)
    activo: bool = False                                   # en vivo, no se guarda

    def a_dict(self) -> dict:
        d = asdict(self)
        d.pop("activo")
        return d


def _limpiar_datos(tipo: str, datos: dict) -> dict:
    datos = dict(datos or {})
    if tipo == "accion":
        if datos.get("accion") not in ACCIONES:
            raise ValueError("acción desconocida")
        return {"accion": datos["accion"], "color": str(datos.get("color", "#ff0000"))[:7]}
    if tipo == "look":
        return {"canales": {str(int(k)): max(0, min(255, int(v))) for k, v in dict(datos.get("canales", {})).items()
                            if 1 <= int(k) <= CANALES_TOTALES}}
    if tipo == "escena":
        return {"nombre": str(datos.get("nombre", ""))[:40]}
    if tipo == "efecto":
        capas = []
        for c in datos.get("capas", []):
            if c.get("atributo") not in ATRIBUTOS_EFECTO or c.get("forma") not in FORMAS:
                raise ValueError("capa de efecto inválida")
            capas.append({"atributo": c["atributo"], "forma": c["forma"],
                          "desfase": max(0.0, min(1.0, float(c.get("desfase", 0))))})
        if not capas:
            raise ValueError("el efecto necesita al menos una capa")
        sincronia = datos.get("sincronia", "ola")          # los efectos viejos usaban sólo «reparto»
        if sincronia not in SINCRONIAS:
            raise ValueError(f"reparto desconocido «{sincronia}»")
        espejo = datos.get("espejo", "ninguno")
        if espejo not in ESPEJOS:
            raise ValueError(f"espejo desconocido «{espejo}»")
        por_luz = {}
        for n, eje in dict(datos.get("espejo_luces", {})).items():
            if eje not in EJES_ESPEJO:
                raise ValueError(f"eje de espejo desconocido «{eje}»")
            por_luz[str(int(n))] = eje
        pixeles = datos.get("pixeles", "entera")
        if pixeles not in REPARTOS_PIXEL:
            raise ValueError(f"reparto por píxel desconocido «{pixeles}»")
        return {"capas": capas, "pixeles": pixeles,
                "ciclo": max(0.25, min(32.0, float(datos.get("ciclo", 2)))),
                "tamano": max(0.0, min(1.0, float(datos.get("tamano", 1)))),
                "reparto": max(0.0, min(1.0, float(datos.get("reparto", 1)))),
                "sincronia": sincronia, "espejo": espejo, "espejo_luces": por_luz,
                "luces": [int(n) for n in datos.get("luces", [])],
                "colores": [str(c)[:7] for c in datos.get("colores", [])][:2],
                "preset": str(datos.get("preset", ""))[:40]}
    return {}


def _inicio(equipo: dict) -> int:
    """Canal global de inicio del equipo (en el universo 1 es su dirección)."""
    return equipo.get("inicio", equipo["direccion"])


class Ejecutores:
    def __init__(self, resumen: Callable[[], list], golpe: Callable[[], float],
                 montajes: Callable[[], dict] = lambda: {}, posiciones: Callable[[], dict] = None):
        """``posiciones``: metros de cada luz de izquierda a derecha (grupos.posiciones_x);
        si no se da, el orden sale del lugar en la barra."""
        self._resumen = resumen
        self._golpe = golpe
        self._montajes = montajes
        self._posiciones = posiciones
        self.lista = [Ejecutor(i + 1) for i in range(CANTIDAD)]

    # ------------------------------------------------------------ guardar / leer

    def a_lista(self) -> list:
        return [e.a_dict() for e in self.lista]

    def cargar(self, datos: list) -> None:
        for d in datos or []:
            try:
                n = int(d["numero"])
                if 1 <= n <= CANTIDAD:
                    self.configurar(n, nombre=d.get("nombre", ""), tipo=d.get("tipo", "vacio"),
                                    modo=d.get("modo", "flash"), datos=d.get("datos", {}), nivel=d.get("nivel", 255))
            except (KeyError, ValueError, TypeError):
                continue

    def estado(self) -> list:
        return [{**e.a_dict(), "activo": e.activo} for e in self.lista]

    def ejecutor(self, numero: int) -> Ejecutor:
        if not 1 <= int(numero) <= CANTIDAD:
            raise ValueError(f"no existe el ejecutor {numero}")
        return self.lista[int(numero) - 1]

    def configurar(self, numero: int, *, nombre=None, tipo=None, modo=None, datos=None, nivel=None) -> Ejecutor:
        e = self.ejecutor(numero)
        tipo = e.tipo if tipo is None else str(tipo)
        if tipo not in TIPOS:
            raise ValueError(f"tipo de ejecutor desconocido «{tipo}»")
        if modo is not None:
            if modo not in MODOS:
                raise ValueError("el modo tiene que ser flash o toggle")
            e.modo = modo
        if datos is not None or tipo != e.tipo:
            e.datos = _limpiar_datos(tipo, datos if datos is not None else e.datos)
        e.tipo = tipo
        if nombre is not None:
            e.nombre = str(nombre).strip()[:24]
        if nivel is not None:
            e.nivel = max(0, min(255, int(nivel)))
        if e.tipo == "vacio":
            e.activo = False
        return e

    def vaciar(self, numero: int) -> None:
        self.lista[int(numero) - 1] = Ejecutor(int(numero))

    # ----------------------------------------------------------------- botones

    def presionar(self, numero: int) -> Ejecutor:
        e = self.ejecutor(numero)
        if e.tipo == "vacio":
            return e
        e.activo = (not e.activo) if e.modo == "toggle" else True
        return e

    def soltar(self, numero: int) -> Ejecutor:
        e = self.ejecutor(numero)
        if e.modo == "flash":
            e.activo = False
        return e

    # ------------------------------------------------------------------ salida

    def aplicar(self, universo: bytearray) -> None:
        """Mezcla los ejecutores activos sobre el universo (en orden 1 → N)."""
        activos = [e for e in self.lista if e.activo and e.nivel > 0 and e.tipo in ("accion", "look", "efecto")]
        if not activos:
            return
        equipos = [x for x in self._resumen() if x["perfil"]]
        montajes = self._montajes() or {}
        if self._posiciones is not None:
            orden = {n: k for k, n in enumerate(ordenar([x["numero"] for x in equipos], self._posiciones() or {}))}
            equipos.sort(key=lambda x: orden[x["numero"]])
        else:
            equipos.sort(key=lambda x: (montajes.get(str(x["numero"]), {}).get("desplazamiento", 0), x["numero"]))
        golpe = self._golpe()
        for e in activos:
            objetivo = self._objetivo(e, equipos, montajes, golpe, universo)
            f = e.nivel / 255
            for canal, v in objetivo.items():
                if not 1 <= canal <= len(universo):
                    continue
                base = universo[canal - 1]
                universo[canal - 1] = max(0, min(255, round(base + (v - base) * f)))

    def _objetivo(self, e: Ejecutor, equipos: list, montajes: dict, golpe: float, universo: bytearray) -> dict:
        if e.tipo == "look":
            return {int(k): v for k, v in e.datos.get("canales", {}).items()}
        if e.tipo == "accion":
            return self._accion(e.datos, equipos, montajes)
        return self._efecto(e.datos, equipos, golpe, universo)

    # -------------------------------------------------------------- acciones

    def _accion(self, datos: dict, equipos: list, montajes: dict) -> dict:
        accion = datos.get("accion")
        objetivo = {}
        rgb = _rgb(datos.get("color", "#ff0000")) if accion == "color" else (1.0, 1.0, 1.0)
        for x in equipos:
            # mezcla central: blanco puro → LED blanco; cálidos con ámbar; ganancia del perfil
            luz = valores_luz({c["atributo"] for c in x["canales"]}, x.get("fisico") or {}, rgb, 1.0)
            for i, c in enumerate(x["canales"]):
                canal = {**c, "rangos": x["rangos"][i] if i < len(x["rangos"]) else []}
                atr, celda, dmx = c["atributo"], c.get("celda", ""), _inicio(x) + i
                v = None
                if accion == "apagon":
                    if atr == "intensidad" or atr.startswith("color.") and atr not in ("color.macro", "color.rueda"):
                        v = 0
                    elif atr == "laser.modo" and not celda:
                        v = 0
                    elif atr == "obturador" and celda.startswith("Tira"):
                        rr = _rango(canal, "cerrado")
                        v = rr["desde"] if rr else 0
                elif accion in ("blanco", "color", "estrobo"):
                    if atr == "intensidad":
                        v = 255
                    elif atr in ATRIBUTOS_COLOR:
                        v = luz.get(atr, 0)
                    elif atr in ("efecto.programa", "color.macro"):
                        v = tramo_sin_efecto(canal["rangos"])
                    elif atr == "obturador":
                        if accion == "estrobo":
                            rr = _rango(canal, "estrobo")
                            v = dmx_para_hz(rr, hz_de_intensidad(0.92)) if rr else 230
                        elif not celda.startswith("Tira"):
                            rr = _rango(canal, "abierto")
                            v = rr["desde"] if rr else 0
                elif accion == "laser_off" and atr == "laser.modo" and not celda:
                    v = 0
                if (accion in ("laser_off", "apagon") and x["tipo"] == "laser"
                        and x.get("fisico", {}).get("apaga_por_dmx") is False and atr == "haz.zoom"):
                    # no se apaga por DMX (K800): por lo menos lo más chico posible
                    rr = _rango(canal, "manual")
                    v = rr["desde"] if rr else v
                elif accion in ("cabezas_publico", "cabezas_techo") and x["tipo"] == "cabeza_movil":
                    m = montajes.get(str(x["numero"]), {})
                    recorrido = x.get("fisico", {}).get("pan_grados" if atr == "posicion.pan" else "tilt_grados")
                    # al público (tilt_base) o al techo (0), corregido por la inclinación del montaje
                    pan_g, tilt_g = grados_cabeza(m if accion == "cabezas_publico" else {**m, "tilt_base": 0}, 0.0, 0.0)
                    tope = (recorrido or 0) / 2 - 2
                    if atr == "posicion.pan" and recorrido:
                        v = _a_dmx_grados(max(-tope, min(tope, pan_g)), recorrido, m.get("invertir_pan", False))
                    elif atr == "posicion.tilt" and recorrido:
                        v = _a_dmx_grados(max(-tope, min(tope, tilt_g)), recorrido, m.get("invertir_tilt", False))
                if v is not None:
                    objetivo[dmx] = max(0, min(255, int(round(v))))
        return objetivo

    # --------------------------------------------------------------- efectos

    def _efecto(self, datos: dict, equipos: list, golpe: float, universo: bytearray) -> dict:
        elegidos = [x for x in equipos if not datos.get("luces") or x["numero"] in datos["luces"]]
        objetivo = {}
        ciclo, tamano, reparto = datos.get("ciclo", 2), datos.get("tamano", 1.0), datos.get("reparto", 1.0)
        colores = [_rgb(c) for c in datos.get("colores", [])]
        orden = [x["numero"] for x in elegidos]                # ya vienen de izquierda a derecha
        # barras por píxel: cada píxel (o columna de una matrix) puede ser un paso del efecto
        partes = elementos(elegidos, datos.get("pixeles", "entera"), self._montajes() or {})
        claves = [p["clave"] for p in partes]
        sincronia = datos.get("sincronia", "ola")
        en_contra = set(partir(claves, "derecha" if sincronia == "mitades" else "pares")) \
            if sincronia in ("mitades", "pares") else set()
        espejo = datos.get("espejo", "ninguno")
        if espejo == "por_luz":
            invertidas = {int(n): eje for n, eje in datos.get("espejo_luces", {}).items()}
        elif espejo in ("derecha", "pares"):
            invertidas = {n: "pan" for n in partir(orden, espejo)}
        else:
            invertidas = {}
        for parte in partes:
            x, k, total, celdas = parte["equipo"], parte["k"], parte["total"], parte["celdas"]
            eje_espejo = invertidas.get(x["numero"], "")
            for capa in datos.get("capas", []):
                atr = capa["atributo"]
                if sincronia == "igual":
                    fase_luz = 0.0
                elif sincronia in ("mitades", "pares"):
                    fase_luz = 0.5 if parte["clave"] in en_contra else 0.0
                else:
                    fase_luz = (k / total * reparto) if total > 1 else 0.0
                vueltas = golpe / ciclo + capa.get("desfase", 0) + fase_luz
                w = forma(capa["forma"], vueltas, semilla=vueltas * 2 + k * 13)
                mezcla = {}
                if atr == "color":
                    if len(colores) >= 2:
                        rgb = tuple(p + (q - p) * w for p, q in zip(colores[0], colores[1]))
                    else:
                        rgb = _hsl(vueltas % 1.0)
                    # mezcla central: los colores del efecto usan blanco/ámbar/UV si la luz los tiene
                    mezcla = mezclar(rgb, {c["atributo"] for c in x["canales"]
                                           if celdas is None or c.get("celda", "") in celdas}, x.get("fisico") or {})
                for i, c in enumerate(x["canales"]):
                    if celdas is not None and c.get("celda", "") not in celdas:
                        continue                           # otro píxel de la misma barra
                    dmx = _inicio(x) + i
                    a = c["atributo"]
                    if atr == "intensidad" and a == "intensidad":
                        objetivo[dmx] = round(255 * (1 - tamano + tamano * w))
                    elif atr == "color" and a in ATRIBUTOS_COLOR:
                        objetivo[dmx] = round(255 * mezcla.get(a, 0.0))
                    elif (atr == "pan" and a == "posicion.pan") or (atr == "tilt" and a == "posicion.tilt"):
                        if x["tipo"] == "laser":
                            continue                       # el láser no se mueve con efectos (seguridad)
                        base = universo[dmx - 1] or 128
                        # espejo: el mismo movimiento hacia el otro lado (alrededor de donde apunta)
                        signo = -1 if eje_espejo in (atr, "ambos") else 1
                        objetivo[dmx] = max(0, min(255, round(base + signo * (w - 0.5) * 2 * tamano * 90)))
                # sin dimmer: la intensidad del efecto escala los colores
                propios = [(i, c) for i, c in enumerate(x["canales"])
                           if celdas is None or c.get("celda", "") in celdas]
                if atr == "intensidad" and not any(c["atributo"] == "intensidad" for _, c in propios):
                    color = [(_inicio(x) + i) for i, c in propios if c["atributo"] in ATRIBUTOS_COLOR]
                    # un píxel apagado no se vería correr: la persecución lo prende en blanco
                    # (si otra capa del efecto ya puso color, se escala ese color)
                    actual = {d: objetivo.get(d, universo[d - 1]) for d in color}
                    base = 255 if celdas is not None and not any(actual.values()) else None
                    for dmx in color:
                        valor = actual[dmx] if base is None else base
                        objetivo[dmx] = round(valor * (1 - tamano + tamano * w))
        return objetivo


def info() -> dict:
    """Listas para las pantallas."""
    return {"acciones": ACCIONES, "formas": list(FORMAS), "atributos": list(ATRIBUTOS_EFECTO),
            "presets": EFECTOS_PRESET, "cantidad": CANTIDAD,
            "sincronias": SINCRONIAS, "espejos": ESPEJOS, "ejes_espejo": list(EJES_ESPEJO),
            "repartos_pixel": REPARTOS_PIXEL}
