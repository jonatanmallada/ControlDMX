"""
Salidas DMX intercambiables.

- SalidaBluetooth: interfaz USB-RDM-DMX por el puerto COM del Bluetooth (JL_SPP),
  con reconexión automática y medición de tramas por segundo reales.
- SalidaEnttecPro: interfaz USB-DMX por cable con protocolo Enttec DMX USB Pro
  (la recomendada para eventos: no depende de la radio).
- SalidaOpenDmx: cable USB-DMX sin microcontrolador (Enttec Open DMX USB y clones con
  FTDI FT232R): la PC arma la señal DMX entera (BREAK, MAB y 513 bytes a 250000 baudios).
- SalidaUdmx: interfaz uDMX (Anyma y clones, USB 16C0:05DC) por transferencias de control
  USB; necesita pyusb + libusb (opcionales) y el driver WinUSB/libusb-win32 (Zadig).
- SalidaNula: no manda nada (para programar mirando sólo el 3D).
- SalidaArtNet / SalidaSacn: un universo por la red (Art-Net o sACN E1.31); se pueden
  sumar a la principal con SalidaMultiple, una por cada universo de la consola.
"""

import logging
import threading
import time
from collections import deque
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable, Optional

from .protocolo import CANALES, UNIVERSOS, SALUDO_CONECTAR, SALUDO_DESCONECTAR, armar_trama

# Registro del enlace (conexiones, cortes, atorones) en registros\enlace.log
registro = logging.getLogger("controldmx.enlace")


def activar_registro(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "enlace.log"
    manejador = RotatingFileHandler(ruta, maxBytes=1_000_000, backupCount=3, encoding="utf-8-sig")
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s"))
    registro.addHandler(manejador)
    registro.setLevel(logging.INFO)
    # quién prendió cada escena (pantalla, MIDI, celular, OSC, VirtualDJ, cue, línea,
    # «Al ritmo», la cola): registros\escenas.log
    escenas = logging.getLogger("controldmx.escenas")
    manejador_escenas = RotatingFileHandler(carpeta / "escenas.log", maxBytes=300_000, backupCount=2,
                                            encoding="utf-8-sig")
    manejador_escenas.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    escenas.addHandler(manejador_escenas)
    escenas.setLevel(logging.INFO)
    escenas.propagate = False
    return ruta

Fuente = Callable[[], bytes]


def reposo_de(fuente) -> bytes:
    """Los 512 valores que se mandan al cerrar una salida: el «reposo» que da la fuente
    del motor (todo 0, salvo láseres que no se apagan por DMX: haz al mínimo) o todo 0.
    Las interfaces retienen lo último que reciben: por eso al cerrar se manda esto."""
    funcion = getattr(fuente, "reposo", None)
    datos = b""
    if funcion is not None:
        try:
            datos = bytes(funcion())[:CANALES]
        except Exception:
            datos = b""
    return datos.ljust(CANALES, b"\x00")


class Salida:
    """Interfaz común de las salidas."""

    nombre = "salida"

    def iniciar(self) -> None: ...
    def cerrar(self) -> None: ...

    def estado(self) -> dict:
        return {"nombre": self.nombre, "conectada": False, "tramas_s": 0.0,
                "tasa": 0, "error": None}


class SalidaNula(Salida):
    nombre = "Sin salida"


class SalidaEnttecPro(Salida):
    """Interfaz USB-DMX con protocolo Enttec DMX USB Pro (Enttec Pro, DMXking ultraDMX
    Micro, Eurolite USB-DMX512 PRO y compatibles con microcontrolador propio).

    La interfaz genera la señal DMX y repite sola el último universo, así que la PC
    sólo manda cuando cambia algo (y un refresco por segundo por las dudas).
    Paquete «Output Only Send DMX» (etiqueta 6):
        7E 06 len_lsb len_msb 00 <512 canales> E7     (len = 513: código de inicio + canales)
    """

    INICIO, FIN = 0x7E, 0xE7
    ETIQUETA_DMX = 6
    ETIQUETA_PARAMETROS = 3
    TASA_TOPE = 40
    TASA_INICIAL = 30
    MANTENER = 1.0
    ESPERA_RECONEXION = 2.0

    def __init__(self, puerto: str, fuente: Fuente, tasa: int = TASA_INICIAL,
                 abrir_puerto: Optional[Callable] = None):
        self.puerto = puerto
        self.nombre = f"USB-DMX Pro {puerto}"
        self._fuente = fuente
        self._abrir_puerto = abrir_puerto or (lambda p: _abrir_serie_usb(p))
        self.tasa = max(1, min(self.TASA_TOPE, int(tasa)))
        self._serie = None
        self._hilo: Optional[threading.Thread] = None
        self._activa = False
        self._envios = deque(maxlen=400)
        self._ultima: Optional[bytes] = None
        self._ultimo_envio = 0.0
        self.tramas_enviadas = 0
        self.cortes = 0
        self.confirmada_pro: Optional[bool] = None   # respondió como Enttec Pro
        self.error: Optional[str] = None

    @classmethod
    def paquete(cls, etiqueta: int, datos: bytes) -> bytes:
        n = len(datos)
        return bytes([cls.INICIO, etiqueta, n & 0xFF, n >> 8]) + datos + bytes([cls.FIN])

    @classmethod
    def paquete_dmx(cls, universo: bytes) -> bytes:
        return cls.paquete(cls.ETIQUETA_DMX, b"\x00" + bytes(universo[:CANALES]).ljust(CANALES, b"\x00"))

    def poner_tasa(self, tasa: int) -> None:
        self.tasa = max(1, min(self.TASA_TOPE, int(tasa)))

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name="salida-enttec", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=3)
            self._hilo = None
        if self._serie is not None:
            try:
                # en reposo (la interfaz repite sola lo último que recibe): dos por las dudas
                for _ in range(2):
                    self._serie.write(self.paquete_dmx(reposo_de(self._fuente)))
                registro.info("USB-DMX Pro %s: cerrada en reposo", self.puerto)
            except Exception:
                pass
            self._cerrar()

    def estado(self) -> dict:
        ahora = time.monotonic()
        recientes = [t for t in list(self._envios) if ahora - t <= 2.0]
        tps = (len(recientes) - 1) / (recientes[-1] - recientes[0]) if len(recientes) >= 2 else 0.0
        return {"nombre": self.nombre, "conectada": self._serie is not None, "tramas_s": round(tps, 1),
                "tasa": self.tasa, "tasa_actual": self.tasa, "cortes": self.cortes, "atorones": 0,
                "recibidos": 0, "error": self.error, "tramas_enviadas": self.tramas_enviadas,
                "tasas": [20, 30, 40], "pro": self.confirmada_pro}

    def _cerrar(self) -> None:
        try:
            self._serie.close()
        except Exception:
            pass
        self._serie = None

    def _preguntar_parametros(self) -> bool:
        """Pide los parámetros (etiqueta 3): un Enttec Pro contesta, un Open DMX no."""
        try:
            self._serie.reset_input_buffer()
            self._serie.write(self.paquete(self.ETIQUETA_PARAMETROS, b"\x00\x00"))
            limite = time.monotonic() + 0.6
            leido = b""
            while time.monotonic() < limite:
                leido += self._serie.read(64)
                if len(leido) >= 4 and leido[0] == self.INICIO and leido[1] == self.ETIQUETA_PARAMETROS:
                    return True
                time.sleep(0.02)
        except Exception:
            pass
        return False

    def _bucle(self) -> None:
        proximo = time.monotonic()
        while self._activa:
            if self._serie is None:
                try:
                    self._serie = self._abrir_puerto(self.puerto)
                    self.confirmada_pro = self._preguntar_parametros()
                    self.error = None if self.confirmada_pro else (
                        "La interfaz no contestó como Enttec DMX USB Pro: puede ser una Open DMX "
                        "(sin microcontrolador); probá eligiendo «Open DMX USB» en Conexión")
                    self._ultima = None
                    registro.info("USB-DMX Pro conectada en %s (contestó como Pro: %s)", self.puerto, self.confirmada_pro)
                except Exception as exc:
                    self.error = f"No se pudo abrir {self.puerto}: {exc}"
                    time.sleep(self.ESPERA_RECONEXION)
                    continue
            universo = bytes(self._fuente())
            ahora = time.monotonic()
            if universo != self._ultima or ahora - self._ultimo_envio >= self.MANTENER:
                try:
                    self._serie.write(self.paquete_dmx(universo))
                except Exception as exc:
                    self.cortes += 1
                    self.error = f"Se desconectó la interfaz USB: {exc}"
                    registro.error("USB-DMX Pro: corte n.º %d: %s", self.cortes, exc)
                    self._cerrar()
                    continue
                self._ultima = universo
                self._ultimo_envio = time.monotonic()
                self.tramas_enviadas += 1
                self._envios.append(self._ultimo_envio)
            proximo += 1.0 / self.tasa
            espera = proximo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            else:
                proximo = time.monotonic()


def _abrir_serie_usb(puerto: str):
    import serial
    # USB real (FTDI): la velocidad no importa, el chip la ignora; 57600 por costumbre.
    return serial.Serial(puerto, 57600, timeout=0, write_timeout=1)


def buscar_usb_dmx() -> list[str]:
    """Puertos COM con chip FTDI (VID 0403), el que usan las interfaces Enttec y compatibles."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [p.device for p in list_ports.comports() if p.vid == 0x0403]


def _esperar_exacto(segundos: float) -> None:
    """Espera corta con precisión de microsegundos (time.sleep en Windows no baja de ~1 ms)."""
    fin = time.perf_counter() + segundos
    while time.perf_counter() < fin:
        pass


def _abrir_serie_open_dmx(puerto: str):
    import serial
    # DMX512: 250000 baudios, 8 bits, sin paridad, 2 bits de parada (8N2).
    return serial.Serial(puerto, 250000, bytesize=serial.EIGHTBITS, parity=serial.PARITY_NONE,
                         stopbits=serial.STOPBITS_TWO, timeout=0, write_timeout=1)


class SalidaOpenDmx(Salida):
    """Cable USB-DMX sin microcontrolador: Enttec Open DMX USB y clones con FTDI FT232R.

    El chip sólo convierte USB a serie, así que la PC tiene que generar la señal DMX
    completa y repetirla todo el tiempo (si se deja de mandar, muchas luces se apagan):
        BREAK (línea en 0, ~176 µs) · MAB (línea en 1, ~16 µs) ·
        código de inicio 0x00 + 512 canales, a 250000 baudios 8N2 (44 µs por byte).
    Una trama completa tarda 513 × 11 bits / 250000 = 22,6 ms: no se arranca el BREAK
    siguiente hasta que la anterior terminó de salir, por eso el tope es 40 por segundo.

    Depende de la PC: si Windows o el programa se traban, la señal se corta o se demora
    y las luces pueden parpadear. Para eventos conviene una interfaz con microcontrolador
    (Enttec Pro y compatibles).

    No se distingue de una Enttec Pro por el USB (las dos son FTDI 0403:6001): esta salida
    se usa sólo si se la elige en Conexión; «Automática» sigue suponiendo Enttec Pro.
    """

    BAUDIOS = 250000
    BREAK = 0.000176
    MAB = 0.000016
    DURACION_TRAMA = (1 + CANALES) * 11 / BAUDIOS      # 22,6 ms
    TASA_TOPE = 40
    TASA_INICIAL = 30
    ESPERA_RECONEXION = 2.0

    def __init__(self, puerto: Optional[str], fuente: Fuente, tasa: int = TASA_INICIAL,
                 abrir_puerto: Optional[Callable] = None, buscar: Optional[Callable[[], list]] = None,
                 esperar: Callable[[float], None] = _esperar_exacto):
        """``puerto`` None = el primer FTDI enchufado (se busca de nuevo en cada reintento)."""
        self.puerto_fijo = puerto
        self.puerto = puerto
        self._fuente = fuente
        self._abrir_puerto = abrir_puerto or _abrir_serie_open_dmx
        self._buscar = buscar or buscar_usb_dmx
        self._esperar = esperar
        self.tasa = max(1, min(self.TASA_TOPE, int(tasa)))
        self._serie = None
        self._hilo: Optional[threading.Thread] = None
        self._activa = False
        self._envios = deque(maxlen=400)
        self.tramas_enviadas = 0
        self.cortes = 0
        self.error: Optional[str] = None

    @property
    def nombre(self) -> str:
        return f"Open DMX USB {self.puerto}" if self.puerto else "Open DMX USB (buscando la interfaz)"

    @staticmethod
    def trama(universo: bytes) -> bytes:
        """Lo que sale después del BREAK y el MAB: código de inicio 0 + 512 canales."""
        return b"\x00" + bytes(universo[:CANALES]).ljust(CANALES, b"\x00")

    def mandar_trama(self, serie, universo: bytes) -> None:
        """Una trama DMX completa: BREAK, MAB y los 513 bytes."""
        serie.break_condition = True
        self._esperar(self.BREAK)
        serie.break_condition = False
        self._esperar(self.MAB)
        serie.write(self.trama(universo))

    def poner_tasa(self, tasa: int) -> None:
        self.tasa = max(1, min(self.TASA_TOPE, int(tasa)))

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name="salida-opendmx", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=3)
            self._hilo = None
        if self._serie is not None:
            try:
                for _ in range(5):                                  # en reposo, varias tramas
                    self.mandar_trama(self._serie, reposo_de(self._fuente))
                    time.sleep(self.DURACION_TRAMA + 0.005)         # que termine de salir
                registro.info("Open DMX USB %s: cerrada en reposo", self.puerto)
            except Exception:
                pass
            self._cerrar()

    def estado(self) -> dict:
        ahora = time.perf_counter()
        recientes = [t for t in list(self._envios) if ahora - t <= 2.0]
        tps = (len(recientes) - 1) / (recientes[-1] - recientes[0]) if len(recientes) >= 2 else 0.0
        return {"nombre": self.nombre, "conectada": self._serie is not None, "tramas_s": round(tps, 1),
                "tasa": self.tasa, "tasa_actual": self.tasa, "cortes": self.cortes, "atorones": 0,
                "recibidos": 0, "error": self.error, "tramas_enviadas": self.tramas_enviadas,
                "tasas": [20, 30, 40]}

    def _cerrar(self) -> None:
        try:
            self._serie.break_condition = False
        except Exception:
            pass
        try:
            self._serie.close()
        except Exception:
            pass
        self._serie = None

    def _conectar(self) -> bool:
        puerto = self.puerto_fijo
        if puerto is None:
            encontrados = self._buscar()
            if not encontrados:
                self.error = ("No hay ninguna interfaz Open DMX enchufada (chip FTDI): "
                              "enchufala y se conecta sola")
                return False
            puerto = encontrados[0]
        self.puerto = puerto
        try:
            self._serie = self._abrir_puerto(puerto)
        except Exception as exc:
            self.error = f"No se pudo abrir {puerto}: {exc}"
            return False
        self.error = None
        registro.info("Open DMX USB conectada en %s", puerto)
        return True

    def _bucle(self) -> None:
        # perf_counter y no monotonic: en Windows monotonic salta de a 15,6 ms y no alcanza
        # para respetar los 22,6 ms de cada trama.
        reloj = time.perf_counter
        proximo = reloj()
        while self._activa:
            if self._serie is None and not self._conectar():
                time.sleep(self.ESPERA_RECONEXION)
                proximo = reloj()
                continue
            try:
                self.mandar_trama(self._serie, bytes(self._fuente()))
            except Exception as exc:
                self.cortes += 1
                self.error = f"Se desconectó la interfaz Open DMX: {exc}"
                registro.error("Open DMX USB: corte n.º %d: %s", self.cortes, exc)
                self._cerrar()
                continue
            ahora = reloj()
            self.tramas_enviadas += 1
            self._envios.append(ahora)
            # El BREAK siguiente no puede pisar la trama que todavía está saliendo.
            listo = ahora + self.DURACION_TRAMA + 0.001
            proximo = max(proximo + 1.0 / self.tasa, listo)
            espera = proximo - reloj()
            if espera > 0.002:
                time.sleep(espera - 0.001)
            _esperar_exacto(proximo - reloj())      # el último milisegundo, exacto
            if reloj() - proximo > 0.05:            # la PC se trabó: no acumular atraso
                proximo = reloj()


# uDMX (www.anyma.ch y clones): ATmega con V-USB; la PID es la compartida de obdev, que
# también usan otros aparatos (p. ej. el programador USBasp): se mira el nombre si se puede.
VID_UDMX, PID_UDMX = 0x16C0, 0x05DC
UDMX_CLONES = ((0x03EB, 0x8888),)          # clon «AVLDIY D512» (lo acepta QLC+)
UDMX_TIPO_PEDIDO = 0x40                     # vendor · dispositivo · de la PC al aparato
UDMX_SET_CHANNEL_RANGE = 2                  # cmd_SetChannelRange: wValue = cantidad, wIndex = primer canal (0)

AYUDA_PYUSB = ("Para usar el uDMX falta pyusb: instalá «pip install pyusb libusb-package» en el "
               ".venv de la consola y, en Windows, poné el driver WinUSB (o libusb-win32) al uDMX con Zadig")
AYUDA_LIBUSB = ("pyusb no encuentra libusb: instalá «pip install libusb-package» en el .venv de la "
                "consola y poné el driver WinUSB (o libusb-win32) al uDMX con Zadig")
AYUDA_DRIVER = ("¿tiene puesto el driver WinUSB o libusb-win32? En Windows se pone una sola vez con "
                "Zadig (zadig.akeo.ie: Options › List All Devices › uDMX › WinUSB › Install Driver)")


class ErrorUdmx(Exception):
    """Algo impide usar el uDMX; el texto explica qué hacer."""


def _backend_usb():
    """El libusb que trae el paquete «libusb-package», si está; si no, el que encuentre pyusb."""
    try:
        import libusb_package
        return libusb_package.get_libusb1_backend()
    except Exception:
        return None


def _texto_usb(dispositivo, campo: str) -> str:
    try:
        return str(getattr(dispositivo, campo) or "")
    except Exception:          # sin driver o sin permiso no se pueden leer los textos
        return ""


def buscar_udmx():
    """El primer uDMX enchufado (objeto de pyusb). ErrorUdmx con la explicación si no se puede."""
    try:
        import usb.core
    except ImportError:
        raise ErrorUdmx(AYUDA_PYUSB) from None
    backend = _backend_usb()
    candidatos = []
    try:
        for vid, pid in ((VID_UDMX, PID_UDMX), *UDMX_CLONES):
            candidatos += list(usb.core.find(find_all=True, idVendor=vid, idProduct=pid, backend=backend))
    except usb.core.NoBackendError:
        raise ErrorUdmx(AYUDA_LIBUSB) from None
    for d in candidatos:
        producto = _texto_usb(d, "product")
        if d.idVendor == VID_UDMX and producto and "udmx" not in producto.lower():
            continue           # otro aparato con la PID compartida (p. ej. USBasp)
        return d
    raise ErrorUdmx("No hay ningún uDMX enchufado: enchufalo y se conecta solo")


class SalidaUdmx(Salida):
    """Interfaz uDMX (Anyma, Lixada y clones): tiene microcontrolador, genera sola la
    señal DMX y repite el último universo. La PC le pasa los valores con una transferencia
    de control USB «vendor» (cmd_SetChannelRange, el mismo pedido que usa QLC+):
        bmRequestType 0x40 · bRequest 2 · wValue = 512 (cantidad) · wIndex = 0 (primer canal)
        · datos = los 512 valores
    Manda cuando cambia algo y una vez por segundo por las dudas, como la Enttec Pro.

    Necesita pyusb y un libusb (opcionales: «pip install pyusb libusb-package») y, en
    Windows, el driver WinUSB o libusb-win32 puesto con Zadig. Si falta algo, la salida
    queda sin conectar con el aviso de qué instalar y la consola sigue andando.
    """

    TASA_TOPE = 40
    TASA_INICIAL = 30
    MANTENER = 1.0
    ESPERA_RECONEXION = 2.0
    TIEMPO_LIMITE_MS = 500

    def __init__(self, fuente: Fuente, tasa: int = TASA_INICIAL, buscar: Optional[Callable] = None,
                 soltar: Optional[Callable] = None):
        self._fuente = fuente
        self._buscar = buscar or buscar_udmx
        self._soltar = soltar or _soltar_usb
        self.tasa = max(1, min(self.TASA_TOPE, int(tasa)))
        self.nombre = "uDMX USB"
        self._dispositivo = None
        self._hilo: Optional[threading.Thread] = None
        self._activa = False
        self._envios = deque(maxlen=400)
        self._ultima: Optional[bytes] = None
        self._ultimo_envio = 0.0
        self.tramas_enviadas = 0
        self.cortes = 0
        self.error: Optional[str] = None

    @staticmethod
    def comando(universo: bytes) -> tuple:
        """Argumentos de ctrl_transfer para mandar los 512 canales desde el primero."""
        datos = bytes(universo[:CANALES]).ljust(CANALES, b"\x00")
        return (UDMX_TIPO_PEDIDO, UDMX_SET_CHANNEL_RANGE, len(datos), 0, datos)

    def _mandar(self, universo: bytes) -> None:
        self._dispositivo.ctrl_transfer(*self.comando(universo), timeout=self.TIEMPO_LIMITE_MS)

    def poner_tasa(self, tasa: int) -> None:
        self.tasa = max(1, min(self.TASA_TOPE, int(tasa)))

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name="salida-udmx", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=3)
            self._hilo = None
        if self._dispositivo is not None:
            try:
                self._mandar(reposo_de(self._fuente))        # en reposo (el uDMX lo repite solo)
                registro.info("uDMX: cerrado en reposo")
            except Exception:
                pass
            self._cerrar()

    def estado(self) -> dict:
        ahora = time.monotonic()
        recientes = [t for t in list(self._envios) if ahora - t <= 2.0]
        tps = (len(recientes) - 1) / (recientes[-1] - recientes[0]) if len(recientes) >= 2 else 0.0
        return {"nombre": self.nombre, "conectada": self._dispositivo is not None, "tramas_s": round(tps, 1),
                "tasa": self.tasa, "tasa_actual": self.tasa, "cortes": self.cortes, "atorones": 0,
                "recibidos": 0, "error": self.error, "tramas_enviadas": self.tramas_enviadas,
                "tasas": [20, 30, 40]}

    def _cerrar(self) -> None:
        try:
            self._soltar(self._dispositivo)
        except Exception:
            pass
        self._dispositivo = None

    def _conectar(self) -> bool:
        try:
            self._dispositivo = self._buscar()
        except ErrorUdmx as exc:
            self.error = str(exc)
            return False
        except Exception as exc:
            self.error = f"No se pudo buscar el uDMX: {exc}"
            return False
        self._ultima = None
        self.error = None
        registro.info("uDMX conectado")
        return True

    def _bucle(self) -> None:
        proximo = time.monotonic()
        while self._activa:
            if self._dispositivo is None and not self._conectar():
                time.sleep(self.ESPERA_RECONEXION)
                proximo = time.monotonic()
                continue
            universo = bytes(self._fuente())
            ahora = time.monotonic()
            if universo != self._ultima or ahora - self._ultimo_envio >= self.MANTENER:
                try:
                    self._mandar(universo)
                except Exception as exc:
                    self.cortes += 1
                    texto = str(exc)
                    # sin el driver de Zadig, libusb contesta «not supported» / «access denied»
                    pista = AYUDA_DRIVER if any(p in texto.lower() for p in
                                                ("not supported", "access", "unimplemented", "entity not found")) else ""
                    self.error = f"El uDMX no aceptó los datos: {texto}" + (f". {pista}" if pista else "")
                    registro.error("uDMX: corte n.º %d: %s", self.cortes, exc)
                    self._cerrar()
                    time.sleep(self.ESPERA_RECONEXION)
                    continue
                self._ultima = universo
                self._ultimo_envio = time.monotonic()
                self.tramas_enviadas += 1
                self._envios.append(self._ultimo_envio)
            proximo += 1.0 / self.tasa
            espera = proximo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            else:
                proximo = time.monotonic()


def _soltar_usb(dispositivo) -> None:
    import usb.util
    usb.util.dispose_resources(dispositivo)


class SalidaAutomatica(Salida):
    """Usa la interfaz USB-DMX Pro si está enchufada; si no, la Bluetooth.
    Revisa cada pocos segundos: enchufar o desenchufar el USB cambia la salida sola."""

    REVISAR_CADA = 3.0

    def __init__(self, fuente: Fuente, puerto_bluetooth: Optional[str], buscar: Callable[[], list] = None,
                 crear_usb: Callable = None, crear_bluetooth: Callable = None,
                 tasa: Optional[int] = None, resolver: Optional[Callable[[], Optional[str]]] = None):
        self._fuente = fuente
        self._buscar = buscar or buscar_usb_dmx
        self._crear_usb = crear_usb or (lambda p: SalidaEnttecPro(p, fuente))
        self._crear_bt = crear_bluetooth or (lambda: SalidaBluetooth(
            puerto_bluetooth, fuente, tasa=tasa or SalidaBluetooth.TASA_INICIAL, resolver=resolver))
        self.actual: Optional[Salida] = None
        self._puerto_usb: Optional[str] = None
        self._activa = False
        self._hilo: Optional[threading.Thread] = None
        self._candado = threading.Lock()

    @property
    def nombre(self) -> str:
        return self.actual.nombre if self.actual else "Buscando interfaz…"

    def _elegir(self) -> None:
        usb = self._buscar()
        deseado = usb[0] if usb else None
        if self.actual is not None and deseado == self._puerto_usb:
            return
        anterior = self.actual
        if anterior is not None:
            anterior.cerrar()
        nueva = self._crear_usb(deseado) if deseado else self._crear_bt()
        registro.info("salida: %s", nueva.nombre)
        nueva.iniciar()
        with self._candado:
            self.actual, self._puerto_usb = nueva, deseado

    def _vigilar(self) -> None:
        while self._activa:
            try:
                self._elegir()
            except Exception:
                registro.exception("no se pudo cambiar de salida")
            time.sleep(self.REVISAR_CADA)

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._elegir()
        self._hilo = threading.Thread(target=self._vigilar, name="salida-automatica", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=self.REVISAR_CADA + 1)
        if self.actual is not None:
            self.actual.cerrar()

    def poner_tasa(self, tasa: int) -> None:
        if self.actual is not None and hasattr(self.actual, "poner_tasa"):
            self.actual.poner_tasa(tasa)

    def estado(self) -> dict:
        with self._candado:
            actual = self.actual
        if actual is None:
            return super().estado()
        return {**actual.estado(), "automatica": True}


class SalidaArtNet(Salida):
    """Art-Net (UDP 6454) para nodos de red: manda el universo al cambiar y una vez por
    segundo aunque no cambie (los nodos esperan refresco). Puede ir junto con otra salida."""

    PUERTO = 6454

    def __init__(self, destino: str, fuente: Fuente, universo: int = 0, tasa: int = 30, enviar=None):
        import socket
        self.destino = destino
        self.universo = int(universo)
        self.nombre = f"Art-Net {destino} (universo {self.universo})"
        self._fuente = fuente
        self.tasa = max(1, min(44, int(tasa)))
        self._sock = None
        if enviar is None:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            enviar = lambda datos: self._sock.sendto(datos, (self.destino, self.PUERTO))  # noqa: E731
        self._enviar = enviar
        self._secuencia = 0
        self._hilo: Optional[threading.Thread] = None
        self._activa = False
        self.tramas_enviadas = 0
        self.error: Optional[str] = None

    def paquete(self, universo_dmx: bytes) -> bytes:
        self._secuencia = self._secuencia % 255 + 1
        datos = bytes(universo_dmx[:CANALES]).ljust(CANALES, b"\x00")
        return (b"Art-Net\x00" + (0x5000).to_bytes(2, "little") + (14).to_bytes(2, "big")
                + bytes([self._secuencia, 0]) + self.universo.to_bytes(2, "little")
                + len(datos).to_bytes(2, "big") + datos)

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name="salida-artnet", daemon=True)
        self._hilo.start()

    def _bucle(self) -> None:
        ultima, ultimo_envio = None, 0.0
        while self._activa:
            u = bytes(self._fuente())
            ahora = time.monotonic()
            if u != ultima or ahora - ultimo_envio >= 1.0:
                try:
                    self._enviar(self.paquete(u))
                    self.tramas_enviadas += 1
                    self.error = None
                except OSError as exc:
                    self.error = f"Art-Net: {exc}"
                ultima, ultimo_envio = u, ahora
            time.sleep(1 / self.tasa)

    def cerrar(self) -> None:
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=2)
        try:
            for _ in range(3):                    # UDP puede perder uno: en reposo, tres veces
                self._enviar(self.paquete(reposo_de(self._fuente)))
        except OSError:
            pass
        if self._sock is not None:
            self._sock.close()

    def estado(self) -> dict:
        return {"nombre": self.nombre, "conectada": self.error is None, "tramas_s": float(self.tasa),
                "tasa": self.tasa, "error": self.error, "tramas_enviadas": self.tramas_enviadas}


class SalidaSacn(Salida):
    """sACN (ANSI E1.31, «Streaming ACN»): DMX por la red, UDP 5568. Por defecto va por
    multicast a 239.255.{alto}.{bajo} del universo (lo escuchan todos los nodos de ese
    universo); con una IP va sólo a ese nodo (unicast). Como Art-Net, manda al cambiar y
    una vez por segundo aunque no cambie (los nodos sueltan la fuente a los 2,5 s).

    Paquete de datos (638 bytes con 512 canales), todo en orden de red (big-endian):
      Capa raíz (0–37):     tamaño del preámbulo 0x0010 · postámbulo 0x0000 ·
                            «ASC-E1.17\\0\\0\\0» · banderas+largo (0x7000 | 622) ·
                            vector 0x00000004 (VECTOR_ROOT_E131_DATA) · CID (16 bytes, UUID)
      Capa de trama (38–114): banderas+largo (0x7000 | 600) · vector 0x00000002
                            (VECTOR_E131_DATA_PACKET) · nombre de origen (64 bytes UTF-8,
                            terminado en 0) · prioridad (0–200, 100 por defecto) ·
                            dirección de sincronización (0 = sin sincronizar) · secuencia ·
                            opciones (bit 6 = fin de la transmisión) · universo (1–63999)
      Capa DMP (115–637):   banderas+largo (0x7000 | 523) · vector 0x02 (SET_PROPERTY) ·
                            tipo de dirección y dato 0xA1 · primera dirección 0x0000 ·
                            incremento 0x0001 · cantidad 513 · código de inicio 0x00 + 512 canales
    """

    PUERTO = 5568
    IDENTIFICADOR = b"ASC-E1.17\x00\x00\x00"
    VECTOR_RAIZ = 0x00000004
    VECTOR_TRAMA = 0x00000002
    VECTOR_DMP = 0x02
    OPCION_FIN = 0x40
    MANTENER = 1.0

    def __init__(self, fuente: Fuente, universo: int = 1, destino: str = "", prioridad: int = 100,
                 cid: Optional[str] = None, origen: str = "ControlDMX", tasa: int = 30, enviar=None):
        import socket
        import uuid
        if not 1 <= int(universo) <= 63999:
            raise ValueError("el universo sACN va de 1 a 63999")
        self.universo = int(universo)
        self.destino = destino or self.multicast(self.universo)
        self.unicast = bool(destino)
        self.prioridad = max(0, min(200, int(prioridad)))
        self.cid = uuid.UUID(str(cid)) if cid else uuid.uuid4()
        self.origen = origen
        self.nombre = f"sACN {self.universo} → {destino or 'multicast'}"
        self._fuente = fuente
        self.tasa = max(1, min(44, int(tasa)))
        self._sock = None
        if enviar is None:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            if not self.unicast:
                self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 8)
            enviar = lambda datos: self._sock.sendto(datos, (self.destino, self.PUERTO))  # noqa: E731
        self._enviar = enviar
        self._secuencia = 0
        self._hilo: Optional[threading.Thread] = None
        self._activa = False
        self.tramas_enviadas = 0
        self.error: Optional[str] = None

    @staticmethod
    def multicast(universo: int) -> str:
        """Dirección multicast del universo: 239.255.{byte alto}.{byte bajo}."""
        return f"239.255.{(int(universo) >> 8) & 0xFF}.{int(universo) & 0xFF}"

    def paquete(self, universo_dmx: bytes, terminar: bool = False) -> bytes:
        datos = bytes(universo_dmx[:CANALES]).ljust(CANALES, b"\x00")
        n = len(datos) + 1                                   # + código de inicio
        dmp = (bytes([self.VECTOR_DMP, 0xA1]) + (0).to_bytes(2, "big") + (1).to_bytes(2, "big")
               + n.to_bytes(2, "big") + b"\x00" + datos)
        dmp = (0x7000 | (len(dmp) + 2)).to_bytes(2, "big") + dmp
        # 63 bytes UTF-8 como mucho + el cero final, sin cortar una letra a la mitad
        nombre = self.origen.encode("utf-8")[:63].decode("utf-8", "ignore").encode("utf-8").ljust(64, b"\x00")
        trama = (self.VECTOR_TRAMA.to_bytes(4, "big") + nombre + bytes([self.prioridad])
                 + (0).to_bytes(2, "big") + bytes([self._secuencia, self.OPCION_FIN if terminar else 0])
                 + self.universo.to_bytes(2, "big") + dmp)
        trama = (0x7000 | (len(trama) + 2)).to_bytes(2, "big") + trama
        raiz = self.VECTOR_RAIZ.to_bytes(4, "big") + self.cid.bytes + trama
        raiz = (0x7000 | (len(raiz) + 2)).to_bytes(2, "big") + raiz
        self._secuencia = (self._secuencia + 1) & 0xFF
        return (0x0010).to_bytes(2, "big") + (0).to_bytes(2, "big") + self.IDENTIFICADOR + raiz

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name=f"salida-sacn-{self.universo}", daemon=True)
        self._hilo.start()

    def _bucle(self) -> None:
        ultima, ultimo_envio = None, 0.0
        while self._activa:
            u = bytes(self._fuente())
            ahora = time.monotonic()
            if u != ultima or ahora - ultimo_envio >= self.MANTENER:
                try:
                    self._enviar(self.paquete(u))
                    self.tramas_enviadas += 1
                    self.error = None
                except OSError as exc:
                    self.error = f"sACN: {exc}"
                ultima, ultimo_envio = u, ahora
            time.sleep(1 / self.tasa)

    def cerrar(self) -> None:
        """Apaga (todo a 0) y avisa el fin de la transmisión (3 paquetes, como pide la norma)."""
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=2)
        try:
            reposo = reposo_de(self._fuente)
            for _ in range(2):
                self._enviar(self.paquete(reposo))
            for _ in range(3):
                self._enviar(self.paquete(reposo, terminar=True))
        except OSError:
            pass
        if self._sock is not None:
            self._sock.close()

    def estado(self) -> dict:
        return {"nombre": self.nombre, "conectada": self.error is None, "tramas_s": float(self.tasa),
                "tasa": self.tasa, "error": self.error, "tramas_enviadas": self.tramas_enviadas}


class SalidaMultiple(Salida):
    """Varias salidas a la vez (p. ej. Bluetooth/USB + Art-Net). El estado es el de la principal."""

    def __init__(self, principal: Salida, *extra: Salida):
        self.principal, self.extra = principal, list(extra)

    @property
    def nombre(self) -> str:
        return " + ".join([self.principal.nombre] + [e.nombre for e in self.extra])

    def iniciar(self) -> None:
        for s in [self.principal, *self.extra]:
            s.iniciar()

    def cerrar(self) -> None:
        for s in [self.principal, *self.extra]:
            s.cerrar()

    def poner_tasa(self, tasa: int) -> None:
        if hasattr(self.principal, "poner_tasa"):
            self.principal.poner_tasa(tasa)

    def estado(self) -> dict:
        e = self.principal.estado()
        return {**e, "nombre": self.nombre,
                "extra": [{**x.estado(), "universo_consola": getattr(x, "universo_consola", 1)}
                          for x in self.extra]}


def _abrir_serie(puerto: str):
    import serial
    # Una escritura que no sale en 1 s se suelta (atorón); recién 3 s sin salir es un corte.
    return serial.Serial(puerto, 9600, timeout=0, write_timeout=1)


class SalidaBluetooth(Salida):
    """Manda el universo a la interfaz Bluetooth a ``tasa`` tramas por segundo.

    Medido el 2026-12-17 (medir_velocidad.py): hasta 20 tramas/s el enlace va parejo
    (hueco máximo 165 ms); a 25/s o sin pausa la interfaz se satura y se traba
    hasta 2 s. Por eso el tope es 20: un cambio llega a las luces en ≤ 50 ms.
    """

    TASA_TOPE = 20
    TASA_INICIAL = 8             # pedido del usuario: más lento si hace falta para que no se tilde
    TASA_MINIMA = 5
    ESCRITURA_TRABADA = 0.8      # una escritura que tarda esto o más cuenta como atasco
    # Sin cambios no se manda nada (pedido del usuario 2026-12-17: no saturar el Bluetooth).
    # Si alguna luz se apagara por falta de señal, poner acá un refresco lento (p. ej. 2.0 s).
    MANTENER: Optional[float] = None
    # Una trama Bluetooth puede perderse aunque write() diga que salió (la interfaz se
    # queda con la anterior: luces «colgadas» prendidas). Por eso, cuando las luces dejan
    # de cambiar, la última trama se repite UNA vez a los REPETIR s (no satura el enlace).
    REPETIR: Optional[float] = 0.6
    TRAMAS_CIERRE = 3            # al cerrar: el reposo varias veces (puede perderse una)
    ESCRITURA_LENTA = 0.12      # una escritura más lenta que esto = el enlace se está atorando
    ESTABLE_PARA_SUBIR = 20.0    # segundos sin atorarse antes de volver a subir la tasa
    ESPERA_RECONEXION = 2.0      # tope de la espera entre reintentos (empieza en 0,25 s)
    ATASCO = 3.0                 # segundos con datos sin salir = enlace atascado, se reabre

    def __init__(self, puerto: Optional[str], fuente: Fuente, tasa: Optional[int] = None,
                 abrir_puerto: Callable = _abrir_serie, resolver: Optional[Callable[[], Optional[str]]] = None):
        """``resolver``: si se da, en cada intento de conexión se pregunta de nuevo cuál es
        el puerto de la interfaz (vincularla o cambiar de adaptador le cambia el COM)."""
        if tasa is None:
            tasa = self.TASA_INICIAL
        self._resolver = resolver
        self.puerto = puerto
        self.nombre = f"Bluetooth {puerto}" if puerto else "Bluetooth (buscando la interfaz)"
        self._fuente = fuente
        self._abrir_puerto = abrir_puerto
        self.tasa = self._limitar_tasa(tasa)       # la que pide el usuario
        self.tasa_actual = self.tasa               # la que se usa (baja sola si el enlace se atora)
        self._serie = None
        self._hilo: Optional[threading.Thread] = None
        self._activa = False
        self._contador = 0
        self._envios = deque(maxlen=200)    # instantes de las últimas tramas
        self.tramas_enviadas = 0
        self.cortes = 0
        self.atorones = 0
        self.bytes_recibidos = 0
        self._avisos_recibidos = 0
        self.error: Optional[str] = None
        self._ultima_trama: Optional[bytes] = None
        self._repetida = True                # la última trama ya se mandó dos veces
        self._error_registrado: Optional[str] = None
        self._pendiente_desde: Optional[float] = None
        self._ultimo_envio = 0.0
        self._ultimo_atoron = time.monotonic()

    # ------------------------------------------------------------------ control

    @classmethod
    def _limitar_tasa(cls, tasa: int) -> int:
        return max(1, min(cls.TASA_TOPE, int(tasa)))

    def poner_tasa(self, tasa: int) -> None:
        self.tasa = self._limitar_tasa(tasa)
        self.tasa_actual = self.tasa

    def iniciar(self) -> None:
        if self._activa:
            return
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name="salida-bluetooth", daemon=True)
        self._hilo.start()

    def cerrar(self) -> None:
        """Deja las luces en reposo (varias tramas: la interfaz retiene la última que
        recibe), manda el saludo de desconexión y cierra el puerto."""
        self._activa = False
        if self._hilo is not None:
            self._hilo.join(timeout=3)
            self._hilo = None
        if self._serie is not None:
            reposo = reposo_de(self._fuente)
            enviadas = 0
            for k in range(self.TRAMAS_CIERRE):
                try:
                    self._escribir(armar_trama(reposo, self._siguiente_codigo()))
                    enviadas += 1
                except Exception:
                    break
                if k < self.TRAMAS_CIERRE - 1:
                    time.sleep(0.1)
            try:
                self._escribir(SALUDO_DESCONECTAR)
            except Exception:
                pass
            registro.info("cerrando %s: %d tramas de reposo enviadas", self.puerto, enviadas)
            self._cerrar_puerto()
        else:
            registro.warning("cerrando %s sin enlace: la interfaz queda con lo último que recibió", self.puerto)

    def estado(self) -> dict:
        return {"nombre": self.nombre, "conectada": self._serie is not None,
                "tramas_s": round(self.tramas_por_segundo(), 1), "tasa": self.tasa,
                "tasa_actual": self.tasa_actual, "cortes": self.cortes, "atorones": self.atorones,
                "recibidos": self.bytes_recibidos, "tasas": [5, 8, 10, 15],
                "error": self.error, "tramas_enviadas": self.tramas_enviadas}

    def tramas_por_segundo(self, ventana: float = 2.0) -> float:
        ahora = time.monotonic()
        recientes = [t for t in list(self._envios) if ahora - t <= ventana]
        if len(recientes) < 2:
            return 0.0
        return (len(recientes) - 1) / (recientes[-1] - recientes[0])

    # ---------------------------------------------------------------- internos

    def _siguiente_codigo(self) -> int:
        self._contador = (self._contador + 1) & 0xFF
        return self._contador

    def _escribir(self, datos: bytes) -> None:
        # Sin flush(): en el puerto Bluetooth de Windows flush() espera a que el driver
        # informe la cola vacía y puede quedarse esperando para siempre (visto el
        # 2026-12-17: la salida se congeló a los 4 min con «conectada» en verdadero).
        # write() ya respeta write_timeout.
        self._serie.write(datos)

    def _leer_entrante(self) -> None:
        """Vacía lo que manda la interfaz. Si nadie lo lee, el buffer de entrada se
        llena y el Bluetooth deja de aceptar escrituras (sospecha del 2026-12-17:
        bloqueos de ~20 s cada 60–80 s)."""
        try:
            n = int(getattr(self._serie, "in_waiting", 0) or 0)
            if n:
                datos = self._serie.read(n)
                self.bytes_recibidos += len(datos)
                if self._avisos_recibidos < 20:
                    self._avisos_recibidos += 1
                    registro.info("la interfaz mandó %d bytes: %s", len(datos), datos[:32].hex(" "))
        except Exception:
            pass

    def _pendiente(self) -> int:
        """Bytes que el driver todavía no mandó (0 si no se puede saber)."""
        try:
            return int(getattr(self._serie, "out_waiting", 0) or 0)
        except Exception:
            return 0

    def _cerrar_puerto(self) -> None:
        try:
            if hasattr(self._serie, "cancel_write"):
                self._serie.cancel_write()
        except Exception:
            pass
        try:
            self._serie.close()
        except Exception:
            pass
        self._serie = None

    def _conectar(self) -> bool:
        if self._resolver is not None:
            try:
                encontrado = self._resolver()
            except Exception:
                encontrado = None
            if encontrado and encontrado != self.puerto:
                registro.info("la interfaz está en %s", encontrado)
                self.puerto, self.nombre = encontrado, f"Bluetooth {encontrado}"
            elif not encontrado and not self.puerto:
                self.error = ("La interfaz Bluetooth no tiene puerto COM: vinculala en Windows "
                              "o agregale un puerto saliente (botón Conexión)")
                return False
        try:
            self._serie = self._abrir_puerto(self.puerto)
            self._escribir(SALUDO_CONECTAR)
            self._ultima_trama = None           # mandar el estado actual enseguida
            self.error = None
            self._error_registrado = None
            registro.info("conectado a %s", self.puerto)
            return True
        except Exception as exc:
            self.error = f"No se pudo conectar a {self.puerto}: {exc}"
            # al registro sólo cuando cambia el motivo (si no, una línea cada 2 s)
            if self.error != self._error_registrado:
                self._error_registrado = self.error
                registro.warning("%s (las luces quedan con lo último que recibió la interfaz)", self.error)
            if self._serie is not None:
                self._cerrar_puerto()
            return False

    def _atoron(self, segundos: float) -> None:
        """La escritura tardó: bajar la tasa para no llenar el buffer del Bluetooth."""
        self.atorones += 1
        self._ultimo_atoron = time.monotonic()
        anterior = self.tasa_actual
        self.tasa_actual = max(self.TASA_MINIMA, self.tasa_actual - 4)
        registro.warning("escritura lenta (%.0f ms): tasa %d → %d", segundos * 1000, anterior, self.tasa_actual)

    def _bucle(self) -> None:
        espera_reintento = 0.25
        proximo = time.monotonic()
        while self._activa:
            if self._serie is None:
                if not self._conectar():
                    time.sleep(espera_reintento)
                    espera_reintento = min(self.ESPERA_RECONEXION, espera_reintento * 2)
                    proximo = time.monotonic()
                    continue
                espera_reintento = 0.25

            self._leer_entrante()
            universo = bytes(self._fuente())
            ahora = time.monotonic()
            # Si la trama anterior todavía no salió, no se encola otra: se espera.
            # Atascado más de ATASCO segundos = corte: se reabre el puerto.
            if self._pendiente() > 0:
                if self._pendiente_desde is None:
                    self._pendiente_desde = ahora
                if ahora - self._pendiente_desde > self.ATASCO:
                    self._pendiente_desde = None
                    self.cortes += 1
                    self.error = "El enlace Bluetooth quedó atascado: reconectando"
                    registro.error("corte n.º %d: %d bytes atascados %.1f s", self.cortes,
                                   self._pendiente(), self.ATASCO)
                    self._cerrar_puerto()
                    continue
                if ahora - self._ultimo_atoron > 1.0:
                    self._atoron(ahora - self._pendiente_desde)
                time.sleep(0.01)
                continue
            # Sólo se manda si cambió algo (o, si está configurado, para refrescar).
            # «_pendiente_desde» se limpia recién con una escritura exitosa: si las
            # escrituras se vencen una tras otra, a los ATASCO s se reconecta.
            refrescar = self.MANTENER is not None and ahora - self._ultimo_envio >= self.MANTENER
            cambio = universo != self._ultima_trama
            # quieto desde hace REPETIR s y la última trama salió una sola vez: repetirla
            repetir = (not cambio and not self._repetida and self.REPETIR is not None
                       and ahora - self._ultimo_envio >= self.REPETIR)
            if cambio or refrescar or repetir:
                try:
                    t0 = time.monotonic()
                    self._escribir(armar_trama(universo, self._siguiente_codigo()))
                    duracion = time.monotonic() - t0
                except Exception as exc:
                    if type(exc).__name__ == "SerialTimeoutException":
                        if self._pendiente_desde is None:
                            self._pendiente_desde = t0
                        if time.monotonic() - self._pendiente_desde < self.ATASCO:
                            self._atoron(time.monotonic() - t0)
                            continue
                    self._pendiente_desde = None
                    self.cortes += 1
                    self.error = f"Se cortó el enlace: {exc}"
                    registro.error("corte n.º %d: %s", self.cortes, exc)
                    self._cerrar_puerto()
                    continue
                # Windows a veces da por buena una escritura que tardó ~1 s (el write_timeout):
                # eso también es atasco. Varias seguidas durante ATASCO s = reconectar.
                if duracion >= self.ESCRITURA_TRABADA:
                    if self._pendiente_desde is None:
                        self._pendiente_desde = t0
                    if time.monotonic() - self._pendiente_desde >= self.ATASCO:
                        self._pendiente_desde = None
                        self.cortes += 1
                        self.error = "El enlace Bluetooth quedó trabado: reconectando"
                        registro.error("corte n.º %d: escrituras trabadas más de %.0f s", self.cortes, self.ATASCO)
                        self._cerrar_puerto()
                        continue
                else:
                    self._pendiente_desde = None
                self._repetida = not cambio
                self._ultima_trama = universo
                self._ultimo_envio = time.monotonic()
                self.tramas_enviadas += 1
                self._envios.append(self._ultimo_envio)
                if duracion > self.ESCRITURA_LENTA:
                    self._atoron(duracion)
                elif (self.tasa_actual < self.tasa
                      and self._ultimo_envio - self._ultimo_atoron > self.ESTABLE_PARA_SUBIR):
                    self.tasa_actual = min(self.tasa, self.tasa_actual + 2)
                    self._ultimo_atoron = self._ultimo_envio
                    registro.info("enlace estable: tasa → %d", self.tasa_actual)

            proximo += 1.0 / self.tasa_actual
            espera = proximo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            else:                      # el puerto no da abasto: no acumular atraso
                proximo = time.monotonic()


# ------------------------------------------------------------- configuración

# Qué salida usar, guardada en config.json (se elige en la pantalla, botón Conexión).
#   salida:     auto (USB-DMX Pro si está, si no Bluetooth) · bluetooth · usb (Enttec Pro) ·
#               opendmx (Open DMX USB, FTDI sin microcontrolador) · udmx (uDMX por USB) · ninguna
#   puerto_bt:  "auto" (el COM de la interfaz RY-…, se busca solo) o un COM fijo
#   puerto_usb: "auto" (el primer FTDI) o un COM fijo; lo usan «usb» y «opendmx»
#               (el uDMX no tiene puerto COM: se busca por USB)
CONFIG_POR_DEFECTO = {"salida": "auto", "puerto_bt": "auto", "puerto_usb": "auto", "tasa": 8}
SALIDAS = ("auto", "bluetooth", "usb", "opendmx", "udmx", "ninguna")

# Salidas de red por universo de la consola (opcional, en config.json):
#   "universos": {"2": {"artnet": true, "artnet_ip": "192.168.1.50", "artnet_universo": 1,
#                       "sacn": true, "sacn_ip": "", "sacn_universo": 2, "sacn_prioridad": 100}, …}
#   "sacn_cid": UUID fijo de esta instalación (lo identifica ante los nodos sACN)
# La interfaz principal (Bluetooth/USB) maneja un solo universo: siempre el 1.
UNIVERSO_RED_POR_DEFECTO = {"artnet": False, "artnet_ip": "255.255.255.255", "artnet_universo": None,
                            "sacn": False, "sacn_ip": "", "sacn_universo": None, "sacn_prioridad": 100}


def _ip(valor, vacio_vale: bool) -> str:
    import ipaddress
    texto = str(valor or "").strip()
    if not texto and vacio_vale:
        return ""
    try:
        return str(ipaddress.IPv4Address(texto))
    except ValueError:
        raise ValueError(f"«{texto}» no es una dirección IP") from None


def _normalizar_universos(datos) -> dict:
    if not isinstance(datos, dict):
        raise ValueError("«universos» tiene que ser un diccionario por universo")
    limpio = {}
    for clave, valores in datos.items():
        u = int(clave)
        if not 1 <= u <= UNIVERSOS:
            raise ValueError(f"el universo va de 1 a {UNIVERSOS} (llegó {clave})")
        d = {**UNIVERSO_RED_POR_DEFECTO,
             **{k: v for k, v in dict(valores or {}).items() if k in UNIVERSO_RED_POR_DEFECTO}}
        an = d["artnet_universo"]
        sa = d["sacn_universo"]
        d = {"artnet": bool(d["artnet"]), "artnet_ip": _ip(d["artnet_ip"], False),
             "artnet_universo": max(0, min(32767, int(u - 1 if an is None else an))),
             "sacn": bool(d["sacn"]), "sacn_ip": _ip(d["sacn_ip"], True),
             "sacn_universo": int(u if sa is None else sa),
             "sacn_prioridad": max(0, min(200, int(d["sacn_prioridad"])))}
        if not 1 <= d["sacn_universo"] <= 63999:
            raise ValueError("el universo sACN va de 1 a 63999")
        limpio[str(u)] = d
    return dict(sorted(limpio.items(), key=lambda kv: int(kv[0])))


def normalizar_config(cfg: Optional[dict]) -> dict:
    """Completa y valida la configuración (ValueError si algo no tiene sentido)."""
    import uuid
    cfg = cfg or {}
    limpio = {**CONFIG_POR_DEFECTO, **{k: v for k, v in cfg.items() if k in CONFIG_POR_DEFECTO}}
    if limpio["salida"] not in SALIDAS:
        raise ValueError(f"salida desconocida «{limpio['salida']}»")
    for clave in ("puerto_bt", "puerto_usb"):
        valor = str(limpio[clave] or "auto").strip().upper()
        if valor != "AUTO" and not (valor.startswith("COM") and valor[3:].isdigit()):
            raise ValueError(f"«{limpio[clave]}» no es un puerto COM")
        limpio[clave] = "auto" if valor == "AUTO" else valor
    limpio["tasa"] = SalidaBluetooth._limitar_tasa(limpio["tasa"])
    # salidas de red por universo y CID de sACN: sólo si están (la config vieja queda igual)
    if cfg.get("universos"):
        limpio["universos"] = _normalizar_universos(cfg["universos"])
    if cfg.get("sacn_cid"):
        try:
            limpio["sacn_cid"] = str(uuid.UUID(str(cfg["sacn_cid"])))
        except ValueError:
            raise ValueError("«sacn_cid» no es un UUID") from None
    elif any(u["sacn"] for u in limpio.get("universos", {}).values()):
        limpio["sacn_cid"] = str(uuid.uuid4())
    return limpio


def crear_salidas_red(cfg: dict, fuentes: Callable[[int], Fuente]) -> list:
    """Art-Net y sACN de cada universo según la configuración (sin iniciarlas).
    ``fuentes(u)`` da la función con los 512 valores del universo u de la consola."""
    cfg = normalizar_config(cfg)
    red = []
    for clave, d in cfg.get("universos", {}).items():
        u = int(clave)
        if d["artnet"]:
            s = SalidaArtNet(d["artnet_ip"], fuentes(u), d["artnet_universo"])
            s.universo_consola = u
            red.append(s)
        if d["sacn"]:
            s = SalidaSacn(fuentes(u), d["sacn_universo"], d["sacn_ip"], d["sacn_prioridad"], cfg.get("sacn_cid"))
            s.universo_consola = u
            red.append(s)
    return red


def crear_salida(cfg: dict, fuente: Fuente, fuentes: Optional[Callable[[int], Fuente]] = None) -> Salida:
    """Arma la salida que pide la configuración (sin iniciarla): la interfaz principal
    (universo 1) y, si se dan ``fuentes`` y hay en la configuración, Art-Net/sACN por universo."""
    principal = _crear_principal(cfg, fuente)
    red = crear_salidas_red(cfg, fuentes) if fuentes is not None else []
    return SalidaMultiple(principal, *red) if red else principal


def _crear_principal(cfg: dict, fuente: Fuente) -> Salida:
    from . import puertos
    cfg = normalizar_config(cfg)
    fijo_bt = None if cfg["puerto_bt"] == "auto" else cfg["puerto_bt"]
    resolver = None if fijo_bt else puertos.puerto_de_la_interfaz
    if cfg["salida"] == "ninguna":
        return SalidaNula()
    if cfg["salida"] == "bluetooth":
        return SalidaBluetooth(fijo_bt, fuente, cfg["tasa"], resolver=resolver)
    fijo_usb = None if cfg["puerto_usb"] == "auto" else cfg["puerto_usb"]
    # Open DMX y uDMX no fallan si el aparato no está: quedan reintentando solas.
    if cfg["salida"] == "opendmx":
        return SalidaOpenDmx(fijo_usb, fuente)
    if cfg["salida"] == "udmx":
        return SalidaUdmx(fuente)
    buscar = (lambda: [fijo_usb]) if fijo_usb else None
    if cfg["salida"] == "usb":
        usb = (buscar or buscar_usb_dmx)()
        if not usb:
            raise ValueError("no hay ninguna interfaz USB-DMX enchufada (chip FTDI)")
        return SalidaEnttecPro(usb[0], fuente)
    return SalidaAutomatica(fuente, fijo_bt, buscar=buscar, tasa=cfg["tasa"], resolver=resolver)
