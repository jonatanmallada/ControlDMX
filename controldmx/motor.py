"""
Motor de la consola: calcula los universos DMX que salen a las luces.

Capas, de abajo hacia arriba: escena activa → faders (los que estén arriba de 0)
→ programador (lo que tocás por luz) → ejecutores activos → flash → prueba de fundido
→ post-procesos (latigazos de «Al ritmo», Move in Black, humo) → gran master (sólo
intensidad y colores, según el patch) → blackout (todo a 0).

Hasta 8 universos: el motor trabaja con un arreglo de 8 × 512 canales y los números de
canal son «globales» (1..4096; el canal d del universo u es (u-1)*512 + d). En el
universo 1 el canal global es el de siempre: salida() sigue dando sus 512 valores.
"""

import math
import threading
import time
from typing import Callable, Optional

from .protocolo import CANALES, CANALES_TOTALES, UNIVERSOS


def _comprobar_universo(universo: int) -> None:
    if not 1 <= universo <= UNIVERSOS:
        raise ValueError(f"el universo va de 1 a {UNIVERSOS} (llegó {universo})")


def _global(canal: int, universo: int = 1) -> int:
    """Canal (1..512) del universo (1..8) → canal global (1..4096)."""
    _comprobar_universo(universo)
    if not 1 <= canal <= CANALES:
        raise ValueError(f"el canal va de 1 a {CANALES} (llegó {canal})")
    return (universo - 1) * CANALES + canal


def _byte(valor: int) -> int:
    return max(0, min(255, int(valor)))


# Capas que pueden dar el valor final de un canal (Motor.salidas(origen=…)), con su nombre
# para las pantallas. «reposo» = sin escena: lo que queda cuando no hay nada (todo 0, salvo
# láseres que no se apagan por DMX, que quedan con su haz más chico).
NOMBRES_CAPA = {
    "reposo": "Reposo", "escena": "Escena", "canales": "Canales (faders)",
    "programador": "Programador", "ejecutores": "Ejecutores", "flash": "Flash",
    "prueba": "Prueba de velocidad", "ritmo": "Al ritmo (latigazos)",
    "move_in_black": "Move in Black", "humo": "Humo", "posproceso": "Post-proceso",
    "blackout": "Blackout",
}


def trama_reposo(resumen: list) -> bytes:
    """Los 4096 canales «en reposo»: todo a 0, salvo los láseres que no se apagan por DMX
    (fisico.apaga_por_dmx = False, el K800): a esos se les deja el haz lo más chico
    posible (tamaño en su tramo «manual» y puntos), como hace la escena sin láser. Es lo
    que se manda al cerrar la consola y lo que sale cuando no hay escena."""
    u = bytearray(CANALES_TOTALES)
    for e in resumen:
        if e.get("tipo") != "laser" or (e.get("fisico") or {}).get("apaga_por_dmx") is not False:
            continue
        rangos_equipo = e.get("rangos") or []
        for i, c in enumerate(e.get("canales", [])):
            tipo = {"haz.zoom": "manual", "laser.punto": "puntos"}.get(c.get("atributo"))
            if tipo is None:
                continue
            rangos = rangos_equipo[i] if i < len(rangos_equipo) else []
            r = next((x for x in rangos if x.get("tipo") == tipo), None)
            g = int(e.get("inicio", e.get("direccion", 1))) + i
            if r and 1 <= g <= CANALES_TOTALES:
                u[g - 1] = _byte(r["desde"])
    return bytes(u)


def contar_origenes(origen: list, valores: bytes) -> dict:
    """{capa: cantidad de canales encendidos (> 0) cuyo valor final da esa capa}."""
    cuenta: dict = {}
    for o, v in zip(origen, valores):
        if o and v:
            cuenta[o] = cuenta.get(o, 0) + 1
    return cuenta


class Motor:
    """Estado de la consola y cálculo de la salida. Se puede usar desde varios hilos."""

    def __init__(self, reloj=time.monotonic):
        self._reloj = reloj
        self._candado = threading.Lock()
        self._faders = bytearray(CANALES_TOTALES)   # índice 0 = canal global 1
        self.gran_master = 255
        self.blackout = False
        self._flashes: set[int] = set()     # canales en flash (a fondo mientras se mantiene)
        # Capa de escena: función que devuelve los valores de la escena activa (o None).
        # Puede devolver menos de 4096 (sólo los universos que usa): el resto queda en 0.
        self.capa: Optional[Callable[[], Optional[bytes]]] = None
        # Programador: {canal global: valor}. Manda sobre escena y faders (como en las consolas).
        self.capa_programador: Optional[Callable[[], dict]] = None
        # Ejecutores: función que mezcla sus looks/acciones/efectos sobre los 4096 canales.
        self.capa_ejecutores: Optional[Callable[[bytearray], None]] = None
        # Canales (índice global 0..4095) que baja el gran master: intensidad y colores.
        # None = todos (sin patch).
        self.mascara_master: Optional[frozenset] = None
        # Post-procesos sobre la mezcla, antes del gran master (en orden): latigazos de
        # «Al ritmo», Move in Black, humo. Cada uno recibe el universo y lo cambia en el lugar.
        self.posprocesos: list[Callable[[bytearray], None]] = []
        # Nombre de cada post-proceso (para saber qué capa dio el valor de un canal).
        self.nombres_posprocesos: list[str] = []
        # Reposo: los 4096 canales cuando no hay nada (ver trama_reposo). None = todo 0.
        self.reposo: Optional[Callable[[], bytes]] = None
        # Prueba de velocidad: fundido continuo 0 → 255 → 0 en los canales indicados.
        self._prueba_canales: Optional[range] = None
        self._prueba_periodo = 2.0
        self._prueba_inicio = 0.0
        # Las salidas de red (un hilo por universo) piden seguido: se reparte un cálculo
        self._cache: Optional[tuple] = None          # (instante real, 4096 bytes)
        self._candado_cache = threading.Lock()

    # ------------------------------------------------------------------ faders

    def poner_canal(self, canal: int, valor: int, universo: int = 1) -> None:
        g = _global(canal, universo)
        with self._candado:
            self._faders[g - 1] = _byte(valor)

    def canal(self, canal: int, universo: int = 1) -> int:
        g = _global(canal, universo)
        with self._candado:
            return self._faders[g - 1]

    def poner_faders(self, valores) -> None:
        """Todos los faders de una vez, en orden de canal global (lo que falte queda en 0)."""
        nuevos = bytearray(_byte(v) for v in list(valores)[:CANALES_TOTALES])
        nuevos += bytes(CANALES_TOTALES - len(nuevos))
        with self._candado:
            self._faders[:] = nuevos

    def faders(self) -> bytes:
        """Faders del universo 1 (512), como siempre."""
        with self._candado:
            return bytes(self._faders[:CANALES])

    def faders_todos(self) -> bytes:
        """Faders de los 8 universos (4096, en orden de canal global)."""
        with self._candado:
            return bytes(self._faders)

    def todo_a_cero(self) -> None:
        with self._candado:
            self._faders[:] = bytes(CANALES_TOTALES)

    def poner_flash(self, canal: int, activo: bool, universo: int = 1) -> None:
        """Flash: el canal sale a fondo mientras se mantiene apretado."""
        g = _global(canal, universo)
        with self._candado:
            if activo:
                self._flashes.add(g)
            else:
                self._flashes.discard(g)

    def flashes(self) -> list[int]:
        """Canales globales en flash (en el universo 1 son los de siempre)."""
        with self._candado:
            return sorted(self._flashes)

    def soltar_flashes(self) -> int:
        """Suelta todos los flashes (p. ej. un «soltar» que se perdió). Devuelve cuántos había."""
        with self._candado:
            n = len(self._flashes)
            self._flashes.clear()
            return n

    def faders_arriba(self) -> int:
        """Cuántos faders de Canales están arriba de 0 (en los 8 universos)."""
        with self._candado:
            return CANALES_TOTALES - self._faders.count(0)

    def trama_reposo(self) -> bytes:
        """Los 4096 canales en reposo (todo 0 si no hay función de reposo)."""
        datos = b""
        if self.reposo is not None:
            try:
                datos = bytes(self.reposo())[:CANALES_TOTALES]
            except Exception:
                datos = b""
        return datos.ljust(CANALES_TOTALES, b"\x00")

    def poner_gran_master(self, valor: int) -> None:
        self.gran_master = _byte(valor)

    def poner_blackout(self, activo: bool) -> None:
        self.blackout = bool(activo)

    # --------------------------------------------------------- prueba velocidad

    def iniciar_prueba(self, primero: int = 1, ultimo: int = 16, periodo: float = 2.0) -> None:
        _global(primero)
        _global(ultimo)
        if ultimo < primero:
            raise ValueError("el último canal no puede ser menor que el primero")
        self._prueba_periodo = max(0.2, float(periodo))
        self._prueba_inicio = self._reloj()
        self._prueba_canales = range(primero, ultimo + 1)

    def detener_prueba(self) -> None:
        self._prueba_canales = None

    @property
    def prueba_activa(self) -> bool:
        return self._prueba_canales is not None

    def _valor_prueba(self) -> int:
        fase = ((self._reloj() - self._prueba_inicio) / self._prueba_periodo) % 1.0
        # triángulo suave (coseno): 0 → 255 → 0 en un período
        return round(127.5 * (1 - math.cos(2 * math.pi * fase)))

    # ------------------------------------------------------------------ salida

    def salidas(self, origen: Optional[list] = None) -> bytes:
        """Los 8 universos (4096 valores, canal global) que salen en este instante.

        Si se da ``origen`` (una lista), se llena con 4096 claves de NOMBRES_CAPA: qué capa
        dio el valor final de cada canal (None = nadie: sale 0). Lo usa el panel
        «¿Qué está prendido?» y el Monitor."""
        seguir = origen is not None
        if seguir:
            origen[:] = [None] * CANALES_TOTALES
        if self.blackout:
            # blackout: el reposo (los láseres que no se apagan, con el haz más chico)
            if seguir:
                origen[:] = ["blackout"] * CANALES_TOTALES
            return self.trama_reposo()
        base = self.capa() if self.capa is not None else None
        if base is not None:
            base = bytes(base[:CANALES_TOTALES])
            universo = bytearray(CANALES_TOTALES)
            universo[:len(base)] = base
            if seguir:
                origen[:len(base)] = ["escena"] * len(base)
        else:
            universo = bytearray(self.trama_reposo())
            if seguir:
                for i, v in enumerate(universo):
                    if v:
                        origen[i] = "reposo"

        def marcar(antes: bytes, capa: str) -> None:
            for i, (a, b) in enumerate(zip(antes, universo)):
                if a != b:
                    origen[i] = capa

        with self._candado:
            # los faders arriba de 0 mandan sobre la escena (corrección en vivo)
            if self._faders.count(0) != CANALES_TOTALES:
                for i, v in enumerate(self._faders):
                    if v:
                        universo[i] = v
                        if seguir:
                            origen[i] = "canales"
            if self.capa_programador is not None:
                for canal, v in self.capa_programador().items():
                    if 1 <= canal <= CANALES_TOTALES:
                        universo[canal - 1] = v
                        if seguir:
                            origen[canal - 1] = "programador"
            if self.capa_ejecutores is not None:
                antes = bytes(universo) if seguir else None
                self.capa_ejecutores(universo)
                if seguir:
                    marcar(antes, "ejecutores")
            for c in self._flashes:
                universo[c - 1] = 255
                if seguir:
                    origen[c - 1] = "flash"
        canales = self._prueba_canales
        if canales is not None:
            valor = self._valor_prueba()
            for c in canales:
                universo[c - 1] = valor
                if seguir:
                    origen[c - 1] = "prueba"
        nombres = list(self.nombres_posprocesos)
        for k, proceso in enumerate(list(self.posprocesos)):
            antes = bytes(universo) if seguir else None
            proceso(universo)
            if seguir:
                marcar(antes, nombres[k] if k < len(nombres) else "posproceso")
        gm = self.gran_master
        if gm < 255:
            if self.mascara_master is None:
                universo = universo.translate(bytes((v * gm + 127) // 255 for v in range(256)))
            else:      # sólo intensidad y colores: el movimiento de las cabezas no cambia
                for i in self.mascara_master:
                    if i < CANALES_TOTALES:
                        universo[i] = (universo[i] * gm + 127) // 255
        return bytes(universo)

    def salida(self) -> bytes:
        """Universo 1 (512 valores) que se manda a las luces en este instante."""
        return self.salidas()[:CANALES]

    def salida_universo(self, universo: int) -> bytes:
        """Los 512 valores del universo pedido (1..8)."""
        _comprobar_universo(universo)
        return self.salidas()[(universo - 1) * CANALES:universo * CANALES]

    def salidas_recientes(self, edad: float = 0.015) -> bytes:
        """Como salidas(), pero reusa el cálculo si tiene menos de «edad» segundos (reales).
        Lo usan las salidas de red: cada universo tiene su hilo y así no se calcula
        la escena una vez por universo."""
        with self._candado_cache:
            ahora = time.monotonic()
            if self._cache is None or ahora - self._cache[0] > edad:
                self._cache = (ahora, self.salidas())
            return self._cache[1]

    def fuente(self, universo: int) -> Callable[[], bytes]:
        """Función que da los 512 valores del universo (para las salidas). Tiene además
        ``.reposo()``: los 512 valores en reposo, lo que la salida manda al cerrarse."""
        _comprobar_universo(universo)
        return _Fuente(self, universo)


class _Fuente:
    """Lo que leen las salidas: llamarla da el universo en vivo; ``reposo()``, el de cierre."""

    def __init__(self, motor: Motor, universo: int):
        self._motor = motor
        self.universo = universo
        self._desde = (universo - 1) * CANALES

    def __call__(self) -> bytes:
        return self._motor.salidas_recientes()[self._desde:self._desde + CANALES]

    def reposo(self) -> bytes:
        return self._motor.trama_reposo()[self._desde:self._desde + CANALES]
