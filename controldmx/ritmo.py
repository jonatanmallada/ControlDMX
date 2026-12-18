"""
«Al ritmo»: piloto automático para el DJ (pedido 2026-12-18).

- Cambia de escena cada N golpes (8 / 16 / 32), en el borde de la frase del reloj de
  golpes del reproductor, eligiendo de la cola o de una energía (Tranqui / Rápida /
  Bailable, o «según la música») sin repetir seguido.
- Escucha la energía del audio que manda la pantalla con el BPM automático (nivel
  0..1 unas cuatro veces por segundo): temas suaves → Tranqui, fuertes → Bailable, y
  la velocidad de lo que va por tiempo sube o baja un poco en cada cambio.
- Reposo en silencio: sin música por X segundos pasa a un blanco cálido tenue; cuando
  vuelve la música, vuelve a una escena.
- Latigazos: en las subidas fuertes de energía (drops) un golpe corto de blanco con
  estrobo (post-proceso del motor, sin tocar posiciones).
- Género de la noche: acota el BPM esperado (corrige el error de octava del detector)
  y sugiere una energía.
"""

import random
import threading
import time
from collections import deque
from typing import Callable, Optional

from .escenas import ENERGIAS, Aspecto, EscenaPropia, _en_rango, _rango, escribir_equipo
from .luz import dmx_para_hz, hz_de_intensidad
from .protocolo import CANALES

GOLPES = (8, 16, 32)
FUENTES = ("auto", "cola") + ENERGIAS

# género → (BPM mínimo, BPM máximo, energía sugerida)
GENEROS = {
    "": (None, None, None),
    "cumbia": (88, 115, "Bailable"),
    "cuarteto": (110, 135, "Bailable"),
    "reggaeton": (85, 105, "Bailable"),
    "electronica": (118, 135, "Bailable"),
    "rock": (100, 160, "Rápida"),
    "pop": (95, 130, "Rápida"),
    "lento": (60, 90, "Tranqui"),
}
NOMBRE_GENERO = {"": "Sin género", "cumbia": "Cumbia", "cuarteto": "Cuarteto", "reggaeton": "Reggaetón",
                 "electronica": "Electrónica", "rock": "Rock", "pop": "Pop", "lento": "Lento"}
PUNTAJE_ENERGIA = {"Tranqui": 0.2, "Rápida": 0.5, "Bailable": 0.85}

AUDIO_VIGENTE = 3.0          # s: si no llega energía en este tiempo, no hay micrófono
VENTANA_TEMA = 20.0          # s: promedio de energía del tema
UMBRAL_SILENCIO = 0.015      # nivel absoluto por debajo del cual es silencio
LATIGAZO = 0.4               # s que dura el latigazo
ENTRE_LATIGAZOS = 8.0        # s mínimos entre un latigazo y el siguiente
NOMBRE_REPOSO = "Reposo (sin música)"
COLOR_REPOSO = (1.0, 0.72, 0.42)     # blanco cálido
NIVEL_REPOSO = 0.22


def corregir_bpm(bpm: float, genero: str) -> float:
    """Lleva el BPM detectado (o su doble / mitad) al rango del género."""
    lo, hi, _ = GENEROS.get(genero, (None, None, None))
    if not lo or bpm <= 0:
        return bpm
    candidatos = [bpm * f for f in (0.25, 0.5, 1, 2, 4)]
    distancia = lambda x: 0 if lo <= x <= hi else min(abs(x - lo), abs(x - hi)) / x    # noqa: E731
    return min(candidatos, key=lambda x: (distancia(x), abs(x - bpm)))


class AlRitmo:
    def __init__(self, reproductor, equipos: Callable[[], list], reloj=time.monotonic,
                 azar: Optional[random.Random] = None):
        self.r = reproductor
        self._equipos = equipos
        self._reloj = reloj
        self._azar = azar or random.Random()
        self._candado = threading.Lock()
        # configuración (se guarda en el show)
        self.activo = False
        self.golpes = 16
        self.fuente = "auto"
        self.genero = ""
        self.reposo = True
        self.reposo_segundos = 10.0
        self.latigazos = True
        # estado
        self._niveles: deque = deque()     # (hora, nivel) de los últimos VENTANA_TEMA s
        self._pico = 0.05
        self._pico_hora = None
        self._ultimo_mensaje = None
        self._silencio_desde = None
        self.en_reposo = False
        self._bloque = None
        self._recientes: deque = deque(maxlen=6)
        self._latigazo_hasta = 0.0
        self._ultimo_latigazo = -1e9
        self.ultima_energia = None         # energía con la que eligió la última escena

    # ------------------------------------------------------------ configuración

    def configurar(self, **datos) -> None:
        with self._candado:
            if "golpes" in datos and int(datos["golpes"]) in GOLPES:
                self.golpes = int(datos["golpes"])
                self._bloque = None
            if "fuente" in datos and datos["fuente"] in FUENTES:
                self.fuente = datos["fuente"]
            if "genero" in datos and datos["genero"] in GENEROS:
                self.genero = datos["genero"]
            if "reposo" in datos:
                self.reposo = bool(datos["reposo"])
            if "reposo_segundos" in datos:
                self.reposo_segundos = max(3.0, min(120.0, float(datos["reposo_segundos"])))
            if "latigazos" in datos:
                self.latigazos = bool(datos["latigazos"])
            if "activo" in datos:
                nuevo = bool(datos["activo"])
                if nuevo and not self.activo:
                    self._bloque = None        # elige ya
                    self.en_reposo = False
                if not nuevo:
                    self.en_reposo = False
                    self.r.ajuste_velocidad = 1.0
                self.activo = nuevo

    def a_dict(self) -> dict:
        return {"activo": self.activo, "golpes": self.golpes, "fuente": self.fuente, "genero": self.genero,
                "reposo": self.reposo, "reposo_segundos": self.reposo_segundos, "latigazos": self.latigazos}

    def cargar(self, datos: dict) -> None:
        # arranca apagado siempre: que la consola no cambie sola de escena al abrirla
        self.configurar(**{k: v for k, v in (datos or {}).items() if k != "activo"})

    # ------------------------------------------------------------------ audio

    def energia(self, nivel: float, ahora: Optional[float] = None) -> None:
        """Nivel de la música (0..1, ya suavizado por la pantalla)."""
        ahora = self._reloj() if ahora is None else ahora
        nivel = max(0.0, min(1.0, float(nivel)))
        with self._candado:
            self._ultimo_mensaje = ahora
            self._niveles.append((ahora, nivel))
            while self._niveles and ahora - self._niveles[0][0] > VENTANA_TEMA:
                self._niveles.popleft()
            # pico de la noche: baja despacio (vida media ~2 min) para seguir al volumen
            if self._pico_hora is not None:
                self._pico *= 0.5 ** ((ahora - self._pico_hora) / 120)
            self._pico = max(0.05, self._pico, nivel)
            self._pico_hora = ahora
            if self._es_silencio(nivel):
                if self._silencio_desde is None:
                    self._silencio_desde = ahora
            else:
                self._silencio_desde = None
            if self.activo and self.latigazos and not self.en_reposo and self._es_drop(ahora):
                self._latigazo_hasta = ahora + LATIGAZO
                self._ultimo_latigazo = ahora

    def _es_silencio(self, nivel: float) -> bool:
        return nivel < max(UMBRAL_SILENCIO, 0.06 * self._pico)

    def _promedio(self, desde: float, hasta: float, ahora: float) -> Optional[float]:
        xs = [v for t, v in self._niveles if desde <= ahora - t <= hasta]
        return sum(xs) / len(xs) if xs else None

    def _es_drop(self, ahora: float) -> bool:
        """Subida fuerte: el último medio segundo bien por encima de los 2–10 s anteriores."""
        if ahora - self._ultimo_latigazo < ENTRE_LATIGAZOS:
            return False
        rapida = self._promedio(0, 0.6, ahora)
        lenta = self._promedio(2, 10, ahora)
        if rapida is None or lenta is None:
            return False
        return rapida > 0.45 * self._pico and rapida > 1.8 * lenta + 0.02

    def hay_audio(self, ahora: Optional[float] = None) -> bool:
        ahora = self._reloj() if ahora is None else ahora
        return self._ultimo_mensaje is not None and ahora - self._ultimo_mensaje <= AUDIO_VIGENTE

    def energia_tema(self, ahora: Optional[float] = None) -> Optional[float]:
        """Energía del tema 0..1 (relativa al pico de la noche), o None sin audio."""
        ahora = self._reloj() if ahora is None else ahora
        if not self.hay_audio(ahora) or len(self._niveles) < 4:
            return None
        media = sum(v for _, v in self._niveles) / len(self._niveles)
        return max(0.0, min(1.0, media / self._pico))

    def clase_energia(self, ahora: Optional[float] = None) -> str:
        """Tranqui / Rápida / Bailable según la música y el género de la noche."""
        if self.fuente in ENERGIAS:
            return self.fuente
        puntaje = self._puntaje(ahora)
        return "Tranqui" if puntaje < 0.35 else "Rápida" if puntaje < 0.55 else "Bailable"

    def _puntaje(self, ahora=None) -> float:
        audio = self.energia_tema(ahora)
        sugerida = GENEROS.get(self.genero, (None, None, None))[2]
        genero = PUNTAJE_ENERGIA.get(sugerida) if sugerida else None
        if audio is not None and genero is not None:
            return 0.7 * audio + 0.3 * genero
        if audio is not None:
            return audio
        return genero if genero is not None else PUNTAJE_ENERGIA["Bailable"]

    def corregir_bpm(self, bpm: float) -> float:
        return corregir_bpm(bpm, self.genero)

    # ------------------------------------------------------------------ ciclo

    def tick(self, ahora: Optional[float] = None) -> bool:
        """Se llama varias veces por segundo. Devuelve True si cambió la escena."""
        ahora = self._reloj() if ahora is None else ahora
        if not self.activo:
            return False
        audio = self.hay_audio(ahora)
        silencio = (audio and self._silencio_desde is not None
                    and ahora - self._silencio_desde >= self.reposo_segundos)
        if self.en_reposo:
            if self.reposo and audio and silencio:
                return False
            self.en_reposo = False                  # volvió la música (o se apagó el reposo)
            self._bloque = int(self.r.golpe_en(ahora) // self.golpes)
            self._cambiar(ahora)
            return True
        if self.reposo and silencio:
            self.en_reposo = True
            self.r.ajuste_velocidad = 1.0
            self.r.activar_escena(self.look_reposo())
            return True
        bloque = int(self.r.golpe_en(ahora) // self.golpes)
        if self._bloque is None or bloque != self._bloque:
            self._bloque = bloque
            self._cambiar(ahora)
            return True
        return False

    def _candidatas(self, ahora) -> tuple:
        if self.fuente == "cola":
            nombres = list(dict.fromkeys(x["nombre"] for x in self.r.cola))
            if nombres:
                return nombres, None
        energia = self.clase_energia(ahora)
        return [e.nombre for e in self.r.escenas.values() if e.energia == energia], energia

    def elegir(self, ahora=None) -> str:
        candidatas, energia = self._candidatas(ahora)
        self.ultima_energia = energia
        actual = self.r.activa.nombre if self.r.activa is not None else None
        evitar = set(list(self._recientes)[-max(1, len(candidatas) // 2):]) | {actual}
        opciones = ([c for c in candidatas if c not in evitar]
                    or [c for c in candidatas if c != actual] or candidatas)
        return self._azar.choice(opciones)

    def _cambiar(self, ahora) -> None:
        nombre = self.elegir(ahora)
        self._recientes.append(nombre)
        audio = self.energia_tema(ahora)
        # un poco más rápido con temas fuertes, un poco más lento con los suaves
        self.r.ajuste_velocidad = round(0.85 + 0.3 * audio, 2) if audio is not None else 1.0
        self.r.activar(nombre)

    # ------------------------------------------------------------------ looks

    def look_reposo(self) -> EscenaPropia:
        """Blanco cálido tenue, cabezas al centro, láser apagado, humo no."""
        u = bytearray(CANALES)
        montajes = self.r._montajes() or {}
        for e in self._equipos():
            if not e["perfil"] or e.get("tipo") == "humo":
                continue
            a = Aspecto(color=COLOR_REPOSO, nivel=NIVEL_REPOSO, velocidad_motor=0.2, laser=None)
            escribir_equipo(u, e, a, e["perfil"].endswith("doble-cabeza-laser"), montajes.get(str(e["numero"])))
        return EscenaPropia(NOMBRE_REPOSO, [{"valores": list(u), "duracion": 600.0, "fundido": 0.0}])

    def aplicar(self, universo: bytearray) -> None:
        """Post-proceso del motor: el latigazo (blanco a fondo con estrobo rápido)."""
        if self._reloj() >= self._latigazo_hasta:
            return
        for e in self._equipos():
            if not e["perfil"] or e.get("tipo") in ("laser", "humo"):
                continue
            rangos = e.get("rangos") or []
            for i, c in enumerate(e["canales"]):
                dmx = e.get("inicio", e["direccion"]) + i
                if dmx > len(universo):
                    break
                atr = c["atributo"]
                if atr in ("intensidad", "color.rojo", "color.verde", "color.azul", "color.blanco"):
                    universo[dmx - 1] = 255
                elif atr in ("color.ambar", "color.lima", "color.uv"):
                    universo[dmx - 1] = 0             # blanco frío y seco: sin ámbar, lima ni UV
                elif atr == "obturador":
                    canal = {"rangos": rangos[i] if i < len(rangos) else []}
                    rr = _rango(canal, "estrobo")
                    if rr:                                # ~18 destellos por segundo (medidos si se puede)
                        universo[dmx - 1] = dmx_para_hz(rr, hz_de_intensidad(0.9))
                    else:
                        rr = _rango(canal, "abierto")
                        universo[dmx - 1] = _en_rango(rr, 0.9) if rr else 255

    def estado(self) -> dict:
        ahora = self._reloj()
        golpe = self.r.golpe_en(ahora)
        energia = self.energia_tema(ahora)
        return {**self.a_dict(), "en_reposo": self.en_reposo, "audio": self.hay_audio(ahora),
                "energia_tema": round(energia, 2) if energia is not None else None,
                "clase": self.clase_energia(ahora),
                "faltan_golpes": round(self.golpes - golpe % self.golpes, 1),
                "latigazo": ahora < self._latigazo_hasta,
                "generos": [{"clave": k, "nombre": NOMBRE_GENERO[k],
                             "bpm": f"{v[0]}–{v[1]}" if v[0] else ""} for k, v in GENEROS.items()]}
