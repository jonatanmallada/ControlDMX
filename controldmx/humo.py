"""
Humo: botón «💨 Humo» (mientras se aprieta) y temporizador «X segundos cada Y minutos».

Todo corre en el servidor como un post-proceso del motor, así el humo nunca depende de
que la pantalla siga conectada:

- el botón lo mantiene la pantalla que lo apretó; si esa pantalla se cierra o se corta,
  el servidor lo suelta solo (como los flashes), y nunca dura más de MAXIMO_MANUAL;
- el temporizador se calcula con el reloj del servidor y arranca siempre apagado al
  abrir la consola (sólo se guardan los segundos y los minutos);
- al cerrar la consola se apaga antes de cerrar la salida (que además manda todo a 0).

Las máquinas se reconocen por el tipo «humo» del perfil o por tener un canal
«humo.salida». El canal «humo.ventilador» (si lo hay) acompaña: prendido mientras
sale humo y VENTILADOR_DESPUES segundos más, para repartirlo.
"""

import threading
import time
from typing import Callable

MAXIMO_MANUAL = 30.0          # s: tope de seguridad para el botón apretado
VENTILADOR_DESPUES = 4.0      # s: el ventilador sigue un poco después del humo


def maquinas(equipos: list) -> list:
    """Equipos del patch que tiran humo."""
    return [e for e in equipos if e.get("perfil") and (
        e.get("tipo") == "humo" or any(c["atributo"] == "humo.salida" for c in e["canales"]))]


class Humo:
    def __init__(self, equipos: Callable[[], list], reloj=time.monotonic):
        self._equipos = equipos
        self._reloj = reloj
        self._candado = threading.Lock()
        self._manual: dict = {}            # quién lo aprieta → desde cuándo
        self.temporizador = False
        self.segundos = 10.0               # X segundos de humo…
        self.minutos = 5.0                 # …cada Y minutos
        self._temporizador_desde = 0.0
        self.nivel = 255                   # cuánto humo (valor DMX del canal de salida)
        self._ultimo_humo = None           # cuándo salió humo por última vez (ventilador)

    # ------------------------------------------------------------ configuración

    def configurar(self, temporizador=None, segundos=None, minutos=None, nivel=None) -> None:
        with self._candado:
            if segundos is not None:
                self.segundos = max(1.0, min(120.0, float(segundos)))
            if minutos is not None:
                self.minutos = max(0.5, min(120.0, float(minutos)))
            if nivel is not None:
                self.nivel = max(10, min(255, int(nivel)))
            if temporizador is not None:
                nuevo = bool(temporizador)
                if nuevo and not self.temporizador:
                    self._temporizador_desde = self._reloj()   # el primer disparo es ya
                self.temporizador = nuevo
            # el ciclo nunca puede ser más corto que el humo
            self.minutos = max(self.minutos, self.segundos / 60 + 0.25)

    def a_dict(self) -> dict:
        """Lo que se guarda en el show (el temporizador arranca apagado siempre)."""
        return {"segundos": self.segundos, "minutos": self.minutos, "nivel": self.nivel}

    def cargar(self, datos: dict) -> None:
        datos = datos or {}
        self.configurar(segundos=datos.get("segundos"), minutos=datos.get("minutos"), nivel=datos.get("nivel"))

    # ------------------------------------------------------------------- botón

    def pulsar(self, quien, activo: bool) -> None:
        with self._candado:
            if activo:
                self._manual.setdefault(quien, self._reloj())
            else:
                self._manual.pop(quien, None)

    def soltar_de(self, quien) -> None:
        """La pantalla se fue (cerrada o sin conexión): su botón se suelta."""
        self.pulsar(quien, False)

    def apagar(self) -> None:
        """Todo apagado: botones sueltos y temporizador parado (al cerrar la consola)."""
        with self._candado:
            self._manual.clear()
            self.temporizador = False

    # ------------------------------------------------------------------ cálculo

    def _encendido(self, ahora: float) -> tuple:
        """(¿sale humo?, motivo, segundos hasta el próximo disparo o el fin)."""
        self._manual = {q: t for q, t in self._manual.items() if ahora - t < MAXIMO_MANUAL}
        if self._manual:
            return True, "manual", None
        if self.temporizador:
            ciclo = self.minutos * 60
            x = (ahora - self._temporizador_desde) % ciclo
            if x < self.segundos:
                return True, "temporizador", self.segundos - x
            return False, "", ciclo - x
        return False, "", None

    def aplicar(self, universo: bytearray) -> None:
        """Post-proceso del motor: pone el humo y el ventilador en sus canales."""
        ahora = self._reloj()
        with self._candado:
            sale, _, _ = self._encendido(ahora)
            if sale:
                self._ultimo_humo = ahora
            ventilador = self._ultimo_humo is not None and ahora - self._ultimo_humo < VENTILADOR_DESPUES
            nivel = self.nivel
        if not sale and not ventilador:
            return
        for e in maquinas(self._equipos()):
            for i, c in enumerate(e["canales"]):
                dmx = e.get("inicio", e["direccion"]) + i
                if dmx > len(universo):
                    break
                if c["atributo"] == "humo.salida" and sale:
                    universo[dmx - 1] = max(universo[dmx - 1], nivel)
                elif c["atributo"] == "humo.ventilador" and ventilador:
                    universo[dmx - 1] = 255

    def estado(self) -> dict:
        ahora = self._reloj()
        with self._candado:
            sale, motivo, faltan = self._encendido(ahora)
            return {"maquinas": [e["nombre"] for e in maquinas(self._equipos())],
                    "saliendo": sale, "motivo": motivo,
                    "faltan": round(faltan, 1) if faltan is not None else None,
                    "temporizador": self.temporizador, "segundos": self.segundos,
                    "minutos": self.minutos, "nivel": self.nivel}
