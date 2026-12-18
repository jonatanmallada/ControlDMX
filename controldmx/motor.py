"""
Motor de la consola: calcula el universo DMX que sale a las luces.

Capas, de abajo hacia arriba: escena activa → faders (los que estén arriba de 0)
→ programador (lo que tocás por luz) → ejecutores activos → flash → prueba de fundido
→ post-procesos (latigazos de «Al ritmo», Move in Black, humo) → gran master (sólo
intensidad y colores, según el patch) → blackout (todo a 0).
"""

import math
import threading
import time
from typing import Callable, Optional

from .protocolo import CANALES


def _comprobar_canal(canal: int) -> None:
    if not 1 <= canal <= CANALES:
        raise ValueError(f"el canal va de 1 a {CANALES} (llegó {canal})")


def _byte(valor: int) -> int:
    return max(0, min(255, int(valor)))


class Motor:
    """Estado de la consola y cálculo de la salida. Se puede usar desde varios hilos."""

    def __init__(self, reloj=time.monotonic):
        self._reloj = reloj
        self._candado = threading.Lock()
        self._faders = bytearray(CANALES)   # índice 0 = canal 1
        self.gran_master = 255
        self.blackout = False
        self._flashes: set[int] = set()     # canales en flash (a fondo mientras se mantiene)
        # Capa de escena: función que devuelve el universo de la escena activa (o None).
        self.capa: Optional[Callable[[], Optional[bytes]]] = None
        # Programador: {canal (1..512): valor}. Manda sobre escena y faders (como en las consolas).
        self.capa_programador: Optional[Callable[[], dict]] = None
        # Ejecutores: función que mezcla sus looks/acciones/efectos sobre el universo.
        self.capa_ejecutores: Optional[Callable[[bytearray], None]] = None
        # Canales (índice 0..511) que baja el gran master: intensidad y colores.
        # None = todos (sin patch).
        self.mascara_master: Optional[frozenset] = None
        # Post-procesos sobre la mezcla, antes del gran master (en orden): latigazos de
        # «Al ritmo», Move in Black, humo. Cada uno recibe el universo y lo cambia en el lugar.
        self.posprocesos: list[Callable[[bytearray], None]] = []
        # Prueba de velocidad: fundido continuo 0 → 255 → 0 en los canales indicados.
        self._prueba_canales: Optional[range] = None
        self._prueba_periodo = 2.0
        self._prueba_inicio = 0.0

    # ------------------------------------------------------------------ faders

    def poner_canal(self, canal: int, valor: int) -> None:
        _comprobar_canal(canal)
        with self._candado:
            self._faders[canal - 1] = _byte(valor)

    def canal(self, canal: int) -> int:
        _comprobar_canal(canal)
        with self._candado:
            return self._faders[canal - 1]

    def faders(self) -> bytes:
        with self._candado:
            return bytes(self._faders)

    def todo_a_cero(self) -> None:
        with self._candado:
            self._faders[:] = bytes(CANALES)

    def poner_flash(self, canal: int, activo: bool) -> None:
        """Flash: el canal sale a fondo mientras se mantiene apretado."""
        _comprobar_canal(canal)
        with self._candado:
            if activo:
                self._flashes.add(canal)
            else:
                self._flashes.discard(canal)

    def flashes(self) -> list[int]:
        with self._candado:
            return sorted(self._flashes)

    def poner_gran_master(self, valor: int) -> None:
        self.gran_master = _byte(valor)

    def poner_blackout(self, activo: bool) -> None:
        self.blackout = bool(activo)

    # --------------------------------------------------------- prueba velocidad

    def iniciar_prueba(self, primero: int = 1, ultimo: int = 16, periodo: float = 2.0) -> None:
        _comprobar_canal(primero)
        _comprobar_canal(ultimo)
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

    def salida(self) -> bytes:
        """Universo de 512 valores que se manda a las luces en este instante."""
        if self.blackout:
            return bytes(CANALES)
        base = self.capa() if self.capa is not None else None
        universo = bytearray(base) if base is not None else bytearray(CANALES)
        with self._candado:
            # los faders arriba de 0 mandan sobre la escena (corrección en vivo)
            for i, v in enumerate(self._faders):
                if v:
                    universo[i] = v
            if self.capa_programador is not None:
                for canal, v in self.capa_programador().items():
                    universo[canal - 1] = v
            if self.capa_ejecutores is not None:
                self.capa_ejecutores(universo)
            for c in self._flashes:
                universo[c - 1] = 255
        canales = self._prueba_canales
        if canales is not None:
            valor = self._valor_prueba()
            for c in canales:
                universo[c - 1] = valor
        for proceso in list(self.posprocesos):
            proceso(universo)
        gm = self.gran_master
        if gm < 255:
            if self.mascara_master is None:
                universo = bytearray((v * gm + 127) // 255 for v in universo)
            else:      # sólo intensidad y colores: el movimiento de las cabezas no cambia
                for i in self.mascara_master:
                    universo[i] = (universo[i] * gm + 127) // 255
        return bytes(universo)
