"""
«Al ritmo»: piloto automático para el DJ (pedido 2026-12-18).

- Cambia de escena cada N golpes (8 / 16 / 32), en el borde de la frase del reloj de
  golpes del reproductor, eligiendo de la cola o de una energía (Tranqui / Rápida /
  Bailable, o «según la música») sin repetir seguido.
- Escucha la energía del audio que manda la pantalla con el BPM automático (RMS unas
  cuatro veces por segundo) con umbrales adaptativos (controldmx/escucha.py: ganancia
  automática, piso de ruido, silencio, subida y drop relativos a la canción): temas
  suaves → Tranqui, fuertes → Bailable, con histéresis y un mínimo de tiempo por energía
  para no cambiar de más; la velocidad de lo que va por tiempo sube o baja un poco.
- Reposo en silencio: sin música por X segundos pasa a un blanco cálido tenue; cuando
  vuelve la música, vuelve a una escena.
- Latigazos: en los drops un golpe corto de blanco con estrobo (post-proceso del motor,
  sin tocar posiciones), y la escena cambia ahí mismo en vez de esperar el fin de la frase.
- Género de la noche: acota el BPM esperado (corrige el error de octava del detector)
  y sugiere una energía.
"""

import random
import threading
import time
from collections import deque
from typing import Callable, Optional

from .escenas import COLORES, ENERGIAS, Aspecto, EscenaPropia, _en_rango, _rango, escribir_equipo
from .escucha import Escucha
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
# Estilos de escena que van mejor con cada género (2026-12-19, 200 escenas): con un género
# elegido y sin estilo fijo, «Al ritmo» prefiere estas (si hay al menos tres en la energía)
ESTILOS_GENERO = {
    "cumbia": ("Cumbia", "Cachengue", "Fiesta", "Movida", "Carnaval"),
    "cuarteto": ("Cuarteto", "Cumbia", "Fiesta", "Pulso", "Movida"),
    "reggaeton": ("Reggaetón", "Cachengue", "Fiesta", "Color + flash", "Pulso"),
    "electronica": ("Electrónica", "Láser", "Color + flash", "Pulso", "Ola de color"),
    "rock": ("Rock", "Pulso", "Color + flash", "Movida"),
    "pop": ("Pop", "Fiesta", "Movida", "Ola de color", "XV", "Casamiento"),
    "lento": ("Romántica", "Balada", "Para cantar", "Ambiente", "Casamiento"),
}
# Estilos que sólo elige si se los pide (apagan casi todo)
SOLO_SI_SE_PIDE = ("Sólo láser",)

AUDIO_VIGENTE = 3.0          # s: si no llega energía en este tiempo, no hay micrófono
LATIGAZO = 0.4               # s que dura el latigazo
# energía de la música → energía de escena, con histéresis y tiempo mínimo en cada una
LIMITES_CLASE = (("Tranqui", None, 0.40), ("Rápida", 0.40, 0.65), ("Bailable", 0.65, None))
HISTERESIS_CLASE = 0.05
CLASE_MINIMA = 20.0          # s que se queda en una energía antes de poder cambiar
DROP_MINIMO_ENTRE_CAMBIOS = 2.0   # s: un drop no cambia la escena si recién cambió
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
        self.sensibilidad = 0.5
        self.estilo = ""                   # "" = cualquiera; si no, sólo escenas de ese estilo
        self.color = ""                    # "" = cualquiera; si no, escenas con ese color
        # estado
        self.escucha = Escucha(self.sensibilidad)
        self._ultimo_mensaje = None
        self.en_reposo = False
        self._bloque = None
        self._recientes: deque = deque(maxlen=6)
        self._latigazo_hasta = 0.0
        self._cambio_por_drop = False
        self._ultimo_cambio = -1e9
        self._clase: Optional[str] = None  # energía elegida por la música (con histéresis)
        self._clase_desde = -1e9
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
            if "estilo" in datos:
                estilos = {e.estilo for e in self.r.escenas.values()}
                if datos["estilo"] in estilos or datos["estilo"] == "":
                    self.estilo = datos["estilo"]
            if "color" in datos and (datos["color"] in COLORES or datos["color"] == ""):
                self.color = datos["color"]
            if "reposo" in datos:
                self.reposo = bool(datos["reposo"])
            if "reposo_segundos" in datos:
                self.reposo_segundos = max(3.0, min(120.0, float(datos["reposo_segundos"])))
            if "latigazos" in datos:
                self.latigazos = bool(datos["latigazos"])
            if "sensibilidad" in datos:
                self.sensibilidad = round(max(0.0, min(1.0, float(datos["sensibilidad"]))), 2)
                self.escucha.sensibilidad = self.sensibilidad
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
                "estilo": self.estilo, "color": self.color,
                "reposo": self.reposo, "reposo_segundos": self.reposo_segundos, "latigazos": self.latigazos,
                "sensibilidad": self.sensibilidad}

    def cargar(self, datos: dict) -> None:
        # arranca apagado siempre: que la consola no cambie sola de escena al abrirla
        self.configurar(**{k: v for k, v in (datos or {}).items() if k != "activo"})

    # ------------------------------------------------------------------ audio

    def energia(self, nivel: Optional[float] = None, ahora: Optional[float] = None,
                rms: Optional[float] = None) -> None:
        """Una medición de la música: ``rms`` (RMS lineal sin recortar, lo que manda la
        pantalla) o, de pantallas viejas, ``nivel`` (RMS × 4 recortado a 0..1)."""
        ahora = self._reloj() if ahora is None else ahora
        if rms is None:
            rms = max(0.0, min(1.0, float(nivel or 0.0))) / 4
        rms = max(0.0, float(rms))
        with self._candado:
            if self._ultimo_mensaje is not None and ahora - self._ultimo_mensaje > 60:
                self.escucha.reiniciar()            # se cortó el micrófono un rato largo: de cero
            self._ultimo_mensaje = ahora
            drop = self.escucha.muestra(rms, ahora)
            self._actualizar_clase(ahora)
            if drop and self.activo and not self.en_reposo:
                if self.latigazos:
                    self._latigazo_hasta = ahora + LATIGAZO
                if ahora - self._ultimo_cambio >= DROP_MINIMO_ENTRE_CAMBIOS:
                    self._cambio_por_drop = True    # la escena cambia en el drop mismo

    @property
    def _silencio_desde(self) -> Optional[float]:
        return self.escucha.silencio_desde

    def hay_audio(self, ahora: Optional[float] = None) -> bool:
        ahora = self._reloj() if ahora is None else ahora
        return self._ultimo_mensaje is not None and ahora - self._ultimo_mensaje <= AUDIO_VIGENTE

    def energia_tema(self, ahora: Optional[float] = None) -> Optional[float]:
        """Energía del tema 0..1 (relativa a lo escuchado en los últimos minutos), o None."""
        ahora = self._reloj() if ahora is None else ahora
        if not self.hay_audio(ahora):
            return None
        return self.escucha.energia_tema

    @staticmethod
    def _clase_de(puntaje: float) -> str:
        return next(n for n, lo, hi in LIMITES_CLASE if (lo is None or puntaje >= lo) and (hi is None or puntaje < hi))

    def _actualizar_clase(self, ahora: float) -> None:
        """La energía que pide la música cambia sólo si el puntaje sale con margen de la
        franja actual y pasó el tiempo mínimo (así no salta de escena por un compás)."""
        if self.energia_tema(ahora) is None:
            return
        puntaje = self._puntaje(ahora)
        if self._clase is None:
            self._clase, self._clase_desde = self._clase_de(puntaje), ahora
            return
        _, lo, hi = next(x for x in LIMITES_CLASE if x[0] == self._clase)
        fuera = (lo is not None and puntaje < lo - HISTERESIS_CLASE) or (hi is not None and puntaje >= hi + HISTERESIS_CLASE)
        if fuera and ahora - self._clase_desde >= CLASE_MINIMA:
            self._clase, self._clase_desde = self._clase_de(puntaje), ahora

    def clase_energia(self, ahora: Optional[float] = None) -> str:
        """Tranqui / Rápida / Bailable según la música y el género de la noche."""
        if self.fuente in ENERGIAS:
            return self.fuente
        if self.energia_tema(ahora) is not None and self._clase is not None:
            return self._clase
        return self._clase_de(self._puntaje(ahora))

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
            self.r.activar_escena(self.look_reposo(), quien="Al ritmo (silencio)")
            return True
        bloque = int(self.r.golpe_en(ahora) // self.golpes)
        if self._bloque is None or bloque != self._bloque or self._cambio_por_drop:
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
        escenas = list(self.r.escenas.values())

        def filtro(e) -> bool:
            if self.estilo:
                if e.estilo != self.estilo:
                    return False
            elif e.estilo in SOLO_SI_SE_PIDE:
                return False
            return not self.color or self.color == e.color or self.color in getattr(e, "colores_tag", ())

        # estilo y color elegidos mandan: primero en la energía de la música, si no hay, en cualquiera
        elegidas = [e for e in escenas if filtro(e) and e.energia == energia] or \
            ([e for e in escenas if filtro(e)] if (self.estilo or self.color) else [])
        if not elegidas:
            elegidas = [e for e in escenas if e.energia == energia and e.estilo not in SOLO_SI_SE_PIDE]
        if not self.estilo and self.genero in ESTILOS_GENERO:
            preferidas = [e for e in elegidas if e.estilo in ESTILOS_GENERO[self.genero]]
            if len(preferidas) >= 3:
                elegidas = preferidas
        return [e.nombre for e in elegidas], energia

    def elegir(self, ahora=None) -> str:
        candidatas, energia = self._candidatas(ahora)
        self.ultima_energia = energia
        actual = self.r.activa.nombre if self.r.activa is not None else None
        evitar = set(list(self._recientes)[-max(1, len(candidatas) // 2):]) | {actual}
        opciones = ([c for c in candidatas if c not in evitar]
                    or [c for c in candidatas if c != actual] or candidatas)
        return self._azar.choice(opciones)

    def _cambiar(self, ahora) -> None:
        self._cambio_por_drop = False
        self._ultimo_cambio = ahora
        nombre = self.elegir(ahora)
        self._recientes.append(nombre)
        audio = self.energia_tema(ahora)
        # un poco más rápido con temas fuertes, un poco más lento con los suaves
        self.r.ajuste_velocidad = round(0.85 + 0.3 * audio, 2) if audio is not None else 1.0
        self.r.activar(nombre, quien="Al ritmo")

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
                "medidor": self.escucha.resumen(ahora) if self.hay_audio(ahora)
                else {"estado": "sin_audio", "nombre": "Sin audio", "nivel": 0, "energia_tema": None},
                "generos": [{"clave": k, "nombre": NOMBRE_GENERO[k],
                             "bpm": f"{v[0]}–{v[1]}" if v[0] else ""} for k, v in GENEROS.items()]}
