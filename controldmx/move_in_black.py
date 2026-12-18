"""
Move in Black: que no se vea girar la rueda de color o de gobo, ni a la cabeza viajar.

Es un post-proceso sobre la salida (después de escena, faders, programador y
ejecutores), así vale venga de donde venga el cambio:

- si en una luz cambia la rueda de color (color.rueda) o el gobo (haz.gobo), o la
  posición pega un salto grande (más de UMBRAL_SALTO en pan o tilt de un cuadro al
  otro), la intensidad de ESA luz va a 0 durante «tiempo» segundos (0,3–0,5 s) y
  vuelve sola;
- con una escena propia andando, la luz que está apagada en el paso actual deja ya
  puestas la rueda, el gobo y la posición del próximo paso en que se prende
  (pre-posicionado), y en el fundido hacia ese paso no vuelve a viajar.

Se prende para todas las luces y se puede excluir luz por luz. Los láseres y las
máquinas de humo no se tocan nunca.
"""

import threading
import time
from typing import Callable, Optional

UMBRAL_SALTO = 80            # valores DMX de pan/tilt entre un cuadro y el siguiente
UMBRAL_RUEDA = 4             # valores DMX: menos que esto es ruido o un fundido mínimo
CUADRO_MAXIMO = 0.3          # s: comparaciones más espaciadas no cuentan como salto

RUEDAS = ("color.rueda", "haz.gobo")
POSICION = ("posicion.pan", "posicion.tilt")
MOVIMIENTO = RUEDAS + POSICION + ("posicion.pan_fino", "posicion.tilt_fino")
LUZ_SIN_DIMMER = ("color.rojo", "color.verde", "color.azul", "color.blanco", "color.ambar", "color.lima", "color.uv")


def _indices(e: dict, atributos) -> list:
    return [e.get("inicio", e["direccion"]) - 1 + i for i, c in enumerate(e["canales"]) if c["atributo"] in atributos]


def ficha(e: dict) -> Optional[dict]:
    """Canales que importan de una luz, o None si Move in Black no se aplica a ella."""
    if not e.get("perfil") or e.get("tipo") in ("laser", "humo"):
        return None
    atributos = {c["atributo"] for c in e["canales"]}
    if not atributos & set(RUEDAS + POSICION):
        return None
    luz = _indices(e, ("intensidad",)) or _indices(e, LUZ_SIN_DIMMER)
    if not luz:
        return None
    todos = e.get("rangos") or []
    rangos = {e.get("inicio", e["direccion"]) - 1 + i: (todos[i] if i < len(todos) else [])
              for i, c in enumerate(e["canales"]) if c["atributo"] in RUEDAS}
    return {"numero": e["numero"], "luz": luz, "ruedas": _indices(e, RUEDAS),
            "posicion": _indices(e, POSICION), "movimiento": _indices(e, MOVIMIENTO), "rangos": rangos}


def _tramo(rangos: list, v: int) -> Optional[int]:
    return next((k for k, r in enumerate(rangos) if r["desde"] <= v <= r["hasta"]), None)


def apagada(valores, f: dict) -> bool:
    return all(valores[i] == 0 for i in f["luz"] if i < len(valores))


class MoveInBlack:
    def __init__(self, equipos: Callable[[], list], reloj=time.monotonic):
        self._equipos = equipos
        self._reloj = reloj
        self._candado = threading.Lock()
        self.activo = False
        self.tiempo = 0.4                  # s a oscuras durante el cambio
        self.posicion = True               # también en los saltos grandes de posición
        self.excluir: set = set()          # números de luz a las que no se aplica
        self._ref_rueda: dict = {}         # canal → último valor estable de la rueda/gobo
        self._previo: dict = {}            # canal → (valor, hora) del cuadro anterior (pan/tilt)
        self._oscura_hasta: dict = {}      # número de luz → hasta cuándo va a oscuras

    # ------------------------------------------------------------ configuración

    def configurar(self, activo=None, tiempo=None, posicion=None, excluir=None) -> None:
        with self._candado:
            if activo is not None:
                self.activo = bool(activo)
            if tiempo is not None:
                self.tiempo = max(0.3, min(0.5, float(tiempo)))
            if posicion is not None:
                self.posicion = bool(posicion)
            if excluir is not None:
                self.excluir = {int(n) for n in excluir}
            if not self.activo:                 # al volver a prender se arranca de cero
                self._oscura_hasta.clear()
                self._ref_rueda.clear()
                self._previo.clear()

    def a_dict(self) -> dict:
        return {"activo": self.activo, "tiempo": self.tiempo, "posicion": self.posicion,
                "excluir": sorted(self.excluir)}

    def cargar(self, datos: dict) -> None:
        datos = datos or {}
        self.configurar(activo=datos.get("activo", False), tiempo=datos.get("tiempo", 0.4),
                        posicion=datos.get("posicion", True), excluir=datos.get("excluir", []))

    def fichas(self) -> list:
        return [f for f in (ficha(e) for e in self._equipos()) if f]

    def estado(self) -> dict:
        ahora = self._reloj()
        luces = [{"numero": e["numero"], "nombre": e["nombre"]} for e in self._equipos() if ficha(e)]
        return {**self.a_dict(), "luces": luces,
                "a_oscuras": sorted(n for n, h in self._oscura_hasta.items() if h > ahora)}

    # ---------------------------------------------------------- post-proceso

    def aplicar(self, universo: bytearray) -> None:
        """Detecta los cambios de rueda/gobo/posición y apaga esa luz mientras cambia."""
        if not self.activo:
            return
        ahora = self._reloj()
        with self._candado:
            for f in self.fichas():
                if f["numero"] in self.excluir:
                    continue
                if self._cambio(f, universo, ahora):
                    self._oscura_hasta[f["numero"]] = ahora + self.tiempo
                if self._oscura_hasta.get(f["numero"], 0) > ahora:
                    for i in f["luz"]:
                        universo[i] = 0

    def _cambio(self, f: dict, u: bytearray, ahora: float) -> bool:
        cambio = False
        for i in f["ruedas"]:
            v, ref = u[i], self._ref_rueda.get(i)
            rangos = f["rangos"].get(i) or []
            if ref is None:
                self._ref_rueda[i] = v
                continue
            if rangos:
                # con los tramos del perfil: cambia cuando pasa a otro color/gobo (moverse
                # dentro de un tramo de giro continuo no es un cambio)
                distinto = _tramo(rangos, v) != _tramo(rangos, ref)
            else:
                distinto = abs(v - ref) >= UMBRAL_RUEDA
            if distinto:
                cambio = True
                self._ref_rueda[i] = v
        if self.posicion:
            for i in f["posicion"]:
                v = u[i]
                previo = self._previo.get(i)
                self._previo[i] = (v, ahora)
                if previo and ahora - previo[1] <= CUADRO_MAXIMO and abs(v - previo[0]) >= UMBRAL_SALTO:
                    cambio = True
        return cambio

    # -------------------------------------------------------- pre-posicionado

    def preposicionar(self, universo: Optional[bytes], reproductor) -> Optional[bytes]:
        """Capa de escena: con una escena propia andando, la luz apagada deja puesta la
        rueda/gobo/posición del próximo paso en que se prende."""
        if not self.activo or universo is None:
            return universo
        en_curso = reproductor.propia_en_curso()
        if en_curso is None:
            return universo
        escena, t = en_curso
        pasos = escena.pasos
        n = len(pasos)
        if n < 2:
            return universo
        i, x = escena.paso_en(t)
        actual, previo = pasos[i], pasos[i - 1]
        fundido = min(max(0.0, actual.get("fundido", 0.0)), max(0.1, actual["duracion"]))
        u = bytearray(universo)
        for f in self.fichas():
            if f["numero"] in self.excluir:
                continue
            # en el fundido hacia este paso: si venía apagada, ya está en su lugar
            if fundido > 0 and x < fundido and apagada(previo["valores"], f):
                for c in f["movimiento"]:
                    u[c] = actual["valores"][c]
            if apagada(u, f):
                for k in range(1, n):
                    proximo = pasos[(i + k) % n]["valores"]
                    if not apagada(proximo, f):
                        for c in f["movimiento"]:
                            u[c] = proximo[c]
                        break
        return bytes(u)
