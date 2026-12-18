"""
OSC (Open Sound Control) por UDP: leer y armar paquetes, sin bibliotecas de afuera.

Un mensaje OSC es: la dirección («/dmx/blackout»), la lista de tipos («,if» = un entero y
un decimal) y los argumentos; cada texto termina en un cero y todo va rellenado a múltiplos
de 4 bytes. Un «bundle» («#bundle») junta varios mensajes (o bundles) con una hora.
Lo usan Companion / Stream Deck, TouchOSC, QLab, Chataigne y muchos más.
"""

import struct
from typing import Iterator, List, Tuple

Mensaje = Tuple[str, list]          # (dirección, argumentos)


class OSCInvalido(ValueError):
    pass


def _texto(datos: bytes, i: int) -> Tuple[str, int]:
    fin = datos.find(b"\0", i)
    if fin < 0:
        raise OSCInvalido("texto sin terminar")
    texto = datos[i:fin].decode("utf-8", errors="replace")
    return texto, (fin + 4) & ~3                # salta el cero y el relleno


def _rellenar(b: bytes) -> bytes:
    return b + b"\0" * (4 - len(b) % 4)          # siempre al menos un cero


def _argumentos(tipos: str, datos: bytes, i: int) -> list:
    args: list = []
    for t in tipos:
        if t in "ic":
            v = struct.unpack_from(">i", datos, i)[0]
            args.append(chr(v) if t == "c" else v)
            i += 4
        elif t == "f":
            args.append(struct.unpack_from(">f", datos, i)[0])
            i += 4
        elif t in "hd":
            args.append(struct.unpack_from(">q" if t == "h" else ">d", datos, i)[0])
            i += 8
        elif t == "t":                               # hora OSC: no la usamos
            i += 8
        elif t in "sS":
            s, i = _texto(datos, i)
            args.append(s)
        elif t == "b":
            largo = struct.unpack_from(">i", datos, i)[0]
            args.append(bytes(datos[i + 4:i + 4 + largo]))
            i += 4 + ((largo + 3) & ~3)
        elif t in "rm":                              # color RGBA / MIDI: 4 bytes
            args.append(bytes(datos[i:i + 4]))
            i += 4
        elif t == "T":
            args.append(True)
        elif t == "F":
            args.append(False)
        elif t == "N":
            args.append(None)
        elif t == "I":
            args.append(float("inf"))
        elif t in "[]":                              # arreglos: se aplanan
            continue
        else:
            raise OSCInvalido(f"tipo OSC desconocido «{t}»")
        if i > len(datos):
            raise OSCInvalido("mensaje cortado")
    return args


def _mensaje(datos: bytes) -> Mensaje:
    direccion, i = _texto(datos, 0)
    if not direccion.startswith("/"):
        raise OSCInvalido("la dirección OSC tiene que empezar con «/»")
    if i >= len(datos):                              # mensajes viejos sin lista de tipos
        return direccion, []
    tipos, i = _texto(datos, i)
    if not tipos.startswith(","):
        return direccion, []
    try:
        return direccion, _argumentos(tipos[1:], datos, i)
    except struct.error:
        raise OSCInvalido("mensaje cortado") from None


def _recorrer(datos: bytes, profundidad: int = 0) -> Iterator[Mensaje]:
    if profundidad > 8:
        raise OSCInvalido("bundles anidados de más")
    if datos.startswith(b"#bundle\0"):
        i = 16                                       # «#bundle\0» + hora (8 bytes)
        while i + 4 <= len(datos):
            largo = struct.unpack_from(">i", datos, i)[0]
            i += 4
            if largo <= 0 or i + largo > len(datos):
                raise OSCInvalido("bundle cortado")
            yield from _recorrer(datos[i:i + largo], profundidad + 1)
            i += largo
    else:
        yield _mensaje(datos)


def parsear(datos: bytes) -> List[Mensaje]:
    """Todos los mensajes de un paquete OSC (con los bundles abiertos, en orden)."""
    if not datos or len(datos) % 4:
        raise OSCInvalido("un paquete OSC tiene que medir múltiplos de 4 bytes")
    return list(_recorrer(bytes(datos)))


def armar(direccion: str, *args) -> bytes:
    """Arma un mensaje OSC (int → i, float → f, str → s, bool → T/F, bytes → b)."""
    tipos, cuerpo = ",", b""
    for a in args:
        if isinstance(a, bool):
            tipos += "T" if a else "F"
        elif isinstance(a, int):
            tipos += "i"
            cuerpo += struct.pack(">i", a)
        elif isinstance(a, float):
            tipos += "f"
            cuerpo += struct.pack(">f", a)
        elif isinstance(a, str):
            tipos += "s"
            cuerpo += _rellenar(a.encode("utf-8"))
        elif isinstance(a, (bytes, bytearray)):
            tipos += "b"
            cuerpo += struct.pack(">i", len(a)) + bytes(a) + b"\0" * (-len(a) % 4)
        elif a is None:
            tipos += "N"
        else:
            raise TypeError(f"no sé mandar {type(a).__name__} por OSC")
    return _rellenar(direccion.encode("utf-8")) + _rellenar(tipos.encode()) + cuerpo


def armar_bundle(*mensajes: bytes) -> bytes:
    """Bundle «ya mismo» (hora 1) con mensajes armados con ``armar``."""
    return b"#bundle\0" + struct.pack(">Q", 1) + b"".join(struct.pack(">i", len(m)) + m for m in mensajes)
