"""
Escucha adaptativa de la música para «Al ritmo» (2026-12-18).

La pantalla con el BPM automático manda unas cuatro veces por segundo el nivel RMS del
micrófono o de la entrada de línea (sin recortar). Acá no hay umbrales fijos de volumen:
todo se mide contra lo que se viene escuchando, así da lo mismo que el micrófono esté
lejos o cerca, o que la ganancia de la placa esté alta o baja.

- **Ganancia automática**: el «techo» es el percentil 95 de los últimos 5 minutos (en dB);
  el nivel que se muestra y se usa va de 0 (borde del silencio) a 1 (el techo).
- **Piso de ruido**: sigue al mínimo (baja enseguida, sube despacio, 3 dB por minuto) y
  nunca queda a menos de 30 dB del techo, así una música pareja no lo arrastra hacia arriba.
- **Silencio**: por debajo del umbral durante 1 s; sale con 3 dB de histéresis. El umbral
  es piso + margen, pero lo que está a menos de 20 dB del techo es siempre música (un
  tema suave no es silencio) y lo que está a más de 26 dB, siempre silencio. Sin música escuchada todavía, el ruido de la sala cuenta como silencio
  y un nivel alto y parejo (más de −50 dBFS: se prendió con la música ya sonando), como música.
- **Energía del tema**: promedio del nivel en los últimos 30 s sin silencio. Tranquilo y
  movido se separan con histéresis (sube a movido en 0,6, vuelve a tranquilo en 0,45).
- **Subida (build-up)**: el nivel sube parejo (recta por mínimos cuadrados de los últimos
  8 s con pendiente y correlación suficientes). Termina sola o con la caída.
- **Caída (drop)**: el último medio segundo salta varios dB sobre los 1,5–8 s anteriores
  (percentil 75) y también sobre el segundo anterior (un escalón, no una rampa), cerca del
  techo y desde música (no desde silencio: que arranque la música no es un drop). Después
  de una subida alcanza con un salto menor. Entre una y otra pasan al menos 8 s.
- **Sensibilidad** (0..1, 0,5 por defecto): un solo ajuste que achica o agranda todos los
  umbrales relativos (margen de silencio, salto del drop, pendiente de la subida).

Todo es lógica pura (recibe la hora): se prueba con señales sintéticas.
"""

import math
from collections import deque
from typing import Optional

VENTANA_GANANCIA = 300.0     # s: percentiles para la ganancia automática
VENTANA_TEMA = 30.0          # s: energía de la canción actual
PISO_SUBE = 3.0 / 60         # dB por segundo que sube el piso si no hay nada más bajo
RANGO_MAXIMO = 30.0          # dB: el piso nunca queda más lejos que esto del techo
SILENCIO_BAJO_TECHO = 26.0   # dB bajo el techo que siempre cuentan como silencio
MUSICA_BAJO_TECHO = 20.0     # dB bajo el techo que siempre cuentan como música
SIN_REFERENCIA = 6.0         # dB: si entre piso y techo hay menos, no se sabe qué es música
SILENCIO_ABSOLUTO = -80.0    # dBFS: silencio digital (entrada de línea sin nada)
RUIDO_MAXIMO = -50.0         # dBFS: sin referencia todavía, más fuerte que esto no es ruido de fondo
MARGEN_SILENCIO = 5.0        # dB sobre el piso (con sensibilidad media)
HISTERESIS_SILENCIO = 3.0    # dB por encima del umbral para salir del silencio
ENTRAR_SILENCIO = 1.0        # s seguidos debajo del umbral para decir «silencio»
SALIR_SILENCIO = 0.5         # s seguidos encima para salir
MOVIDO_SUBE, MOVIDO_BAJA = 0.60, 0.45
SUBIDA_VENTANA = 8.0         # s de la recta de la subida
SUBIDA_PENDIENTE = 0.6       # dB/s (con sensibilidad media)
SUBIDA_CORRELACION = 0.75
SUBIDA_MAXIMA = 40.0         # s: una subida no dura más que esto
DROP_SALTO = 6.0             # dB sobre los segundos anteriores (con sensibilidad media)
DROP_SALTO_TRAS_SUBIDA = 4.0
DROP_BRUSCO = 2.0            # dB sobre lo más alto del segundo anterior: el drop es un escalón
DROP_SALTO_MAXIMO = 20.0     # dB: un salto más grande es la música que arranca, no un drop
DROP_CERCA_TECHO = 8.0       # dB: el drop llega cerca del techo
ENTRE_DROPS = 8.0            # s
MUESTRAS_MINIMAS = 8         # antes de esto no se opina (2 s)

ESTADOS = ("sin_audio", "silencio", "tranquilo", "movido", "subida", "caida")
NOMBRE_ESTADO = {"sin_audio": "Sin audio", "silencio": "Silencio", "tranquilo": "Tranquilo",
                 "movido": "Movido", "subida": "Subida", "caida": "¡Drop!"}


def a_db(rms: float) -> float:
    return 20 * math.log10(max(float(rms), 1e-6))          # piso de -120 dBFS


def percentil(ordenados: list, p: float) -> float:
    if not ordenados:
        return 0.0
    i = (len(ordenados) - 1) * p
    a, b = int(math.floor(i)), int(math.ceil(i))
    return ordenados[a] + (ordenados[b] - ordenados[a]) * (i - a)


def factor(sensibilidad: float) -> float:
    """Multiplicador de los umbrales: 1,74 con sensibilidad 0, 1 en 0,5 y 0,57 en 1."""
    return 2 ** ((0.5 - max(0.0, min(1.0, sensibilidad))) * 1.6)


class Escucha:
    def __init__(self, sensibilidad: float = 0.5):
        self.sensibilidad = sensibilidad
        self.reiniciar()

    def reiniciar(self) -> None:
        self._historia: deque = deque()          # (hora, dB) de la ventana de ganancia
        self._ultima_hora: Optional[float] = None
        self.db: Optional[float] = None
        self.piso: Optional[float] = None
        self.techo: Optional[float] = None
        self.umbral: Optional[float] = None
        self.nivel = 0.0                          # 0..1 del último medio segundo
        self.silencio = False
        self.silencio_desde: Optional[float] = None
        self._debajo_desde: Optional[float] = None
        self._encima_desde: Optional[float] = None
        self._tema: deque = deque()               # (hora, nivel) sin silencio
        self.energia_tema: Optional[float] = None
        self.movido = False
        self.subida = False
        self._subida_desde: Optional[float] = None
        self._fin_subida: float = -1e9
        self._ultimo_drop: float = -1e9
        self.caida_hasta: float = -1e9

    # ------------------------------------------------------------------ entrada

    def muestra(self, rms: float, ahora: float) -> bool:
        """Suma una medición. Devuelve True si en este momento hubo un drop."""
        db = a_db(rms)
        dt = 0.25 if self._ultima_hora is None else max(0.0, min(5.0, ahora - self._ultima_hora))
        self._ultima_hora = ahora
        self.db = db
        self._historia.append((ahora, db))
        while self._historia and ahora - self._historia[0][0] > VENTANA_GANANCIA:
            self._historia.popleft()
        ordenados = sorted(v for _, v in self._historia)
        self.techo = percentil(ordenados, 0.95)
        # piso: baja enseguida, sube despacio, y nunca más lejos que RANGO_MAXIMO del techo
        if self.piso is None or db < self.piso:
            self.piso = db
        else:
            self.piso += PISO_SUBE * dt
        self.piso = max(min(self.piso, percentil(ordenados, 0.5)), self.techo - RANGO_MAXIMO)
        k = factor(self.sensibilidad)
        # hasta MUSICA_BAJO_TECHO bajo el techo siempre es música (un tema suave después de uno
        # fuerte no es silencio aunque sea lo más bajo que se oyó); más de SILENCIO_BAJO_TECHO,
        # siempre silencio; en el medio decide el piso de ruido
        raiz = math.sqrt(k)
        if self.techo - self.piso > SIN_REFERENCIA:
            self.umbral = max(min(self.piso + MARGEN_SILENCIO * k, self.techo - MUSICA_BAJO_TECHO / raiz),
                              self.techo - SILENCIO_BAJO_TECHO / raiz)
        else:
            # sin referencia todavía (todo parejo): el ruido de la sala es silencio, pero si
            # se prendió con la música ya sonando, un nivel alto y parejo es música
            self.umbral = min(self.piso + MARGEN_SILENCIO * k, RUIDO_MAXIMO)
        self.nivel = max(0.0, min(1.0, (db - self.umbral) / max(3.0, self.techo + 1.0 - self.umbral)))
        self._actualizar_silencio(db, ahora)
        if not self.silencio:
            self._tema.append((ahora, self.nivel))
        while self._tema and ahora - self._tema[0][0] > VENTANA_TEMA:
            self._tema.popleft()
        if len(self._tema) >= MUESTRAS_MINIMAS:
            self.energia_tema = sum(v for _, v in self._tema) / len(self._tema)
            if self.energia_tema >= MOVIDO_SUBE:
                self.movido = True
            elif self.energia_tema <= MOVIDO_BAJA:
                self.movido = False
        elif self.silencio:
            self.energia_tema = None
        self._actualizar_subida(ahora, k)
        return self._buscar_drop(ahora, k)

    def _actualizar_silencio(self, db: float, ahora: float) -> None:
        debajo = db < self.umbral or db < SILENCIO_ABSOLUTO
        encima = db > self.umbral + HISTERESIS_SILENCIO and db >= SILENCIO_ABSOLUTO
        self._debajo_desde = (self._debajo_desde if self._debajo_desde is not None else ahora) if debajo else None
        self._encima_desde = (self._encima_desde if self._encima_desde is not None else ahora) if encima else None
        if not self.silencio and self._debajo_desde is not None and ahora - self._debajo_desde >= ENTRAR_SILENCIO:
            self.silencio = True
            self.silencio_desde = self._debajo_desde
        elif self.silencio and self._encima_desde is not None and ahora - self._encima_desde >= SALIR_SILENCIO:
            self.silencio = False
            self.silencio_desde = None
        if self.silencio:
            self.subida = False

    def _ventana(self, desde: float, hasta: float, ahora: float) -> list:
        return [(t, v) for t, v in self._historia if desde <= ahora - t <= hasta]

    def _actualizar_subida(self, ahora: float, k: float) -> None:
        # sólo lo que es música: que arranque después de un silencio no es una subida
        puntos = [(t, v) for t, v in self._ventana(0, SUBIDA_VENTANA, ahora) if v >= self.umbral]
        pendiente, r = 0.0, 0.0
        if len(puntos) >= 12 and not self.silencio:
            ts = [t - ahora for t, _ in puntos]
            vs = [v for _, v in puntos]
            mt, mv = sum(ts) / len(ts), sum(vs) / len(vs)
            sxx = sum((t - mt) ** 2 for t in ts)
            syy = sum((v - mv) ** 2 for v in vs)
            sxy = sum((t - mt) * (v - mv) for t, v in zip(ts, vs))
            if sxx > 0 and syy > 0:
                pendiente = sxy / sxx
                r = sxy / math.sqrt(sxx * syy)
        if self.subida:
            if (pendiente < 0.25 * SUBIDA_PENDIENTE * k or ahora - self._subida_desde > SUBIDA_MAXIMA
                    or self.silencio):
                self.subida = False
                self._fin_subida = ahora
        elif (pendiente >= SUBIDA_PENDIENTE * k and r >= SUBIDA_CORRELACION and not self.silencio
              and ahora - self._ultimo_drop > SUBIDA_VENTANA       # el escalón del drop no es subida
              and self._rampa_pareja(puntos, ahora)):
            self.subida = True
            self._subida_desde = ahora

    @staticmethod
    def _rampa_pareja(puntos: list, ahora: float) -> bool:
        """Sube de a poco, no de un escalón: así un cambio de tema más fuerte o un golpe de
        volumen no cuentan como subida."""
        # una recta tiene que explicar los puntos mejor que el mejor escalón (dos niveles)
        ts = [t for t, _ in puntos]
        vs = [v for _, v in puntos]
        n = len(vs)
        mt, mv = sum(ts) / n, sum(vs) / n
        sxx = sum((t - mt) ** 2 for t in ts)
        pendiente = sum((t - mt) * (v - mv) for t, v in zip(ts, vs)) / sxx
        error_recta = sum((v - (mv + pendiente * (t - mt))) ** 2 for t, v in zip(ts, vs))
        error_escalon = float("inf")
        for corte in range(3, n - 2):
            a, b = vs[:corte], vs[corte:]
            ma, mb = sum(a) / len(a), sum(b) / len(b)
            error_escalon = min(error_escalon, sum((x - ma) ** 2 for x in a) + sum((x - mb) ** 2 for x in b))
        return error_recta < 0.85 * error_escalon

    def _buscar_drop(self, ahora: float, k: float) -> bool:
        if ahora - self._ultimo_drop < ENTRE_DROPS or self.silencio or len(self._historia) < MUESTRAS_MINIMAS:
            return False
        rapida = [v for _, v in self._ventana(0, 0.3, ahora)]           # las dos últimas
        recien = [v for _, v in self._ventana(0.75, 1.75, ahora)]
        antes = sorted(v for _, v in self._ventana(1.5, 8.0, ahora))
        if not rapida or not recien or len(antes) < 4:
            return False
        # venía de silencio (aunque sea en parte): arrancó la música, no es un drop
        if sum(1 for v in antes if v < self.umbral) > 0.1 * len(antes):
            return False
        if percentil(antes, 0.9) - percentil(antes, 0.1) > 12.0:   # mezcla de silencio y música
            return False
        tras_subida = self.subida or ahora - self._fin_subida <= 4.0
        # en una subida lo de antes viene creciendo: se compara con lo más alto, no con el medio
        base = percentil(antes, 0.9 if tras_subida else 0.75)
        ahora_db = sum(rapida) / len(rapida)
        salto = (DROP_SALTO_TRAS_SUBIDA if tras_subida else DROP_SALTO) * k
        # un escalón, no una rampa: las últimas dos por encima de todo el segundo anterior
        brusco = ahora_db - max(recien) >= DROP_BRUSCO * k and min(rapida) > max(recien)
        sostenido = min(rapida) - base >= 0.5 * salto        # no es un golpe suelto
        if (ahora_db - base >= salto and max(rapida) - base <= DROP_SALTO_MAXIMO and brusco and sostenido
                and ahora_db >= self.techo - DROP_CERCA_TECHO):
            self._ultimo_drop = ahora
            self.caida_hasta = ahora + 2.0
            if self.subida:
                self.subida = False
                self._fin_subida = ahora
            return True
        return False

    # ------------------------------------------------------------------ salida

    def estado(self, ahora: float) -> str:
        if self.db is None or len(self._historia) < MUESTRAS_MINIMAS:
            return "sin_audio"
        if self.silencio:
            return "silencio"
        if ahora < self.caida_hasta:
            return "caida"
        if self.subida:
            return "subida"
        return "movido" if self.movido else "tranquilo"

    def resumen(self, ahora: float) -> dict:
        r = lambda x, n=1: None if x is None else round(x, n)    # noqa: E731
        estado = self.estado(ahora)
        return {"estado": estado, "nombre": NOMBRE_ESTADO[estado], "nivel": r(self.nivel, 2),
                "energia_tema": r(self.energia_tema, 2), "db": r(self.db), "piso": r(self.piso),
                "techo": r(self.techo), "umbral": r(self.umbral), "sensibilidad": self.sensibilidad}
