"""
OS2L (Open Sound to Light): VirtualDJ le manda a la consola los golpes de la música y los
botones que se toquen en el programa (https://www.os2l.org).

- Transporte: TCP. La consola escucha (por defecto en el 7777) y VirtualDJ se conecta.
- Descubrimiento: la consola se anuncia por DNS-SD/mDNS como «_os2l._tcp»; VirtualDJ la
  encuentra sola. Si no la encuentra (firewall, otra red), en VirtualDJ se pone la
  dirección a mano: Opciones › «os2lDirectIp» = IP:puerto (p. ej. 127.0.0.1:7777).
- Mensajes: JSON cortos, uno detrás del otro, sin separador fijo:
    {"evt":"beat","change":true,"pos":123,"bpm":128.0,"strength":80.0}
    {"evt":"btn","name":"blackout","page":"","state":"on"}      (state "on" / "off")
    {"evt":"cmd","id":3,"param":75.0}                           (param 0..100 %)
  y de la consola a VirtualDJ (opcional):
    {"evt":"feedback","name":"blackout","page":"","state":"on"}
"""

import json
import logging
import socket
import struct
from typing import List, Optional

PUERTO_OS2L = 7777
SERVICIO = "_os2l._tcp.local"
MDNS_GRUPO, MDNS_PUERTO = "224.0.0.251", 5353
_A, _PTR, _TXT, _SRV, _ANY = 1, 12, 16, 33, 255
_TODOS = "_services._dns-sd._udp.local"

registro = logging.getLogger("controldmx.remoto")


class Decodificador:
    """Separa los JSON que llegan pegados (o partidos) por TCP."""

    TOPE = 64 * 1024                    # algo que no es OS2L: se descarta

    def __init__(self):
        self._resto = ""
        self._json = json.JSONDecoder()

    def alimentar(self, datos: bytes) -> List[dict]:
        self._resto += datos.decode("utf-8", errors="replace")
        eventos = []
        while True:
            texto = self._resto.lstrip(" \t\r\n\0,")
            if not texto:
                self._resto = ""
                break
            if not texto.startswith("{"):                # basura: hasta la próxima llave
                corte = texto.find("{")
                self._resto = texto[corte:] if corte >= 0 else ""
                continue
            try:
                obj, fin = self._json.raw_decode(texto)
            except json.JSONDecodeError:
                self._resto = texto if len(texto) < self.TOPE else ""
                break                                    # falta lo que sigue
            self._resto = texto[fin:]
            if isinstance(obj, dict) and "evt" in obj:
                eventos.append(obj)
        return eventos


def feedback(nombre: str, prendido: bool, pagina: str = "") -> bytes:
    return json.dumps({"evt": "feedback", "name": nombre, "page": pagina,
                       "state": "on" if prendido else "off"}).encode()


# ----------------------------------------------------------- anuncio mDNS

def _nombre_dns(nombre: str) -> bytes:
    salida = b""
    for parte in nombre.rstrip(".").split("."):
        b = parte.encode("utf-8")[:63]
        salida += bytes([len(b)]) + b
    return salida + b"\0"


def _leer_nombre(datos: bytes, i: int) -> tuple:
    """Lee un nombre DNS (con punteros de compresión). Devuelve (nombre, posición siguiente)."""
    partes, saltos, siguiente = [], 0, None
    while True:
        if i >= len(datos):
            raise ValueError("nombre DNS cortado")
        largo = datos[i]
        if largo == 0:
            i += 1
            break
        if largo & 0xC0 == 0xC0:
            if saltos > 20:
                raise ValueError("punteros DNS en bucle")
            if siguiente is None:
                siguiente = i + 2
            i = ((largo & 0x3F) << 8) | datos[i + 1]
            saltos += 1
            continue
        partes.append(datos[i + 1:i + 1 + largo].decode("utf-8", errors="replace"))
        i += 1 + largo
    return ".".join(partes), (siguiente if siguiente is not None else i)


def preguntas(datos: bytes, con_fin: bool = False):
    """[(nombre, tipo, unicast)] de una consulta DNS (vacío si es una respuesta).
    Con ``con_fin`` devuelve también dónde termina la sección de preguntas."""
    salida, i = [], 12
    if len(datos) >= 12:
        _id, banderas, cant = struct.unpack_from(">HHH", datos, 0)
        if not banderas & 0x8000:                        # una respuesta no se contesta
            for _ in range(cant):
                nombre, i = _leer_nombre(datos, i)
                tipo, clase = struct.unpack_from(">HH", datos, i)
                i += 4
                salida.append((nombre.lower(), tipo, bool(clase & 0x8000)))
    return (salida, i) if con_fin else salida


def _registro_dns(nombre: str, tipo: int, datos: bytes, ttl: int, unico: bool) -> bytes:
    clase = 1 | (0x8000 if unico else 0)                 # «cache flush» en los registros propios
    return _nombre_dns(nombre) + struct.pack(">HHIH", tipo, clase, ttl, len(datos)) + datos


class AnuncioOS2L:
    """Respondedor mDNS mínimo: hace que VirtualDJ encuentre la consola solo."""

    def __init__(self, puerto: int, ips: list, instancia: Optional[str] = None, placas: Optional[list] = None):
        """``ips``: a dónde se conecta VirtualDJ (registros A); ``placas``: IP de las placas de
        red donde se escuchan las preguntas (aunque la consola atienda sólo en 127.0.0.1,
        VirtualDJ en la misma PC pregunta por la placa de red)."""
        self.puerto = puerto
        self.ips = [ip for ip in ips if ip] or ["127.0.0.1"]
        self.placas = [ip for ip in (placas if placas is not None else self.ips) if not ip.startswith("127.")]
        host = (socket.gethostname() or "controldmx").split(".")[0]
        self.instancia = f"{instancia or 'ControlDMX ' + host}.{SERVICIO}"
        self.host = f"{host}.local"
        self._transporte = None

    def respuesta(self, ttl: int = 120, ident: int = 0, pregunta: bytes = b"", cant_preguntas: int = 0) -> bytes:
        registros = [
            _registro_dns(SERVICIO, _PTR, _nombre_dns(self.instancia), ttl, False),
            _registro_dns(self.instancia, _SRV, struct.pack(">HHH", 0, 0, self.puerto) + _nombre_dns(self.host), ttl, True),
            _registro_dns(self.instancia, _TXT, b"\0", ttl, True),
        ] + [_registro_dns(self.host, _A, socket.inet_aton(ip), ttl, True) for ip in self.ips]
        cabecera = struct.pack(">HHHHHH", ident, 0x8400, cant_preguntas if pregunta else 0, len(registros), 0, 0)
        return cabecera + pregunta + b"".join(registros)

    def nos_preguntan(self, consulta: list) -> bool:
        mios = {SERVICIO, _TODOS, self.instancia.lower(), self.host.lower()}
        return any(n in mios and t in (_PTR, _SRV, _TXT, _A, _ANY) for n, t, _u in consulta)

    # -- red

    def _socket(self) -> socket.socket:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", MDNS_PUERTO))
        for ip in self.placas + ["0.0.0.0"]:
            try:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                             socket.inet_aton(MDNS_GRUPO) + socket.inet_aton(ip))
            except OSError:
                pass                                     # ya unido por esa placa, o sin multicast
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        s.setblocking(False)
        return s

    async def iniciar(self, bucle) -> None:
        anuncio = self

        class Protocolo:
            def connection_made(self, transporte):
                pass

            def datagram_received(self, datos, origen):
                try:
                    consulta, fin = preguntas(datos, con_fin=True)
                except (ValueError, struct.error, IndexError):
                    return
                if not consulta or not anuncio.nos_preguntan(consulta):
                    return
                if origen[1] != MDNS_PUERTO:             # consulta «simple» (unicast, p. ej. dns-sd.exe)
                    anuncio._transporte.sendto(anuncio.respuesta(10, struct.unpack_from(">H", datos)[0],
                                                                 datos[12:fin], len(consulta)), origen)
                    return
                anuncio._mandar()
                if any(u for _n, _t, u in consulta):
                    anuncio._transporte.sendto(anuncio.respuesta(), origen)

            def error_received(self, exc):
                pass

            def connection_lost(self, exc):
                pass

        self._transporte, _ = await bucle.create_datagram_endpoint(Protocolo, sock=self._socket())
        self._mandar()
        bucle.call_later(1.0, self._mandar)               # el anuncio se repite una vez

    def _mandar(self, ttl: int = 120) -> None:
        if self._transporte is None:
            return
        paquete = self.respuesta(ttl)
        sock = self._transporte.get_extra_info("socket")
        for placa in self.placas or ["0.0.0.0"]:           # por cada placa de red
            try:
                if sock is not None:
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(placa))
                self._transporte.sendto(paquete, (MDNS_GRUPO, MDNS_PUERTO))
            except OSError as exc:
                registro.debug("mDNS: no se pudo anunciar por %s (%s)", placa, exc)

    def cerrar(self) -> None:
        if self._transporte is not None:
            self._mandar(0)                               # «adiós»: TTL 0
            self._transporte.close()
            self._transporte = None
