"""
Acceso a la librería del protocolo JL_SPP (interfaz USB-RDM-DMX Bluetooth, app RY-AI).

La librería original queda sin tocar en terceros\\; acá sólo se la hace importable.
"""

import sys
from pathlib import Path

_RUTA_LIB = (Path(__file__).resolve().parent.parent
             / "terceros" / "JL_SPP-ProtocolLib-DMX-main" / "python" / "src")
if str(_RUTA_LIB) not in sys.path:
    sys.path.insert(0, str(_RUTA_LIB))

from jlspp_dmx.frame import (  # noqa: E402
    HANDSHAKE_CONNECT as SALUDO_CONECTAR,
    HANDSHAKE_DISCONNECT as SALUDO_DESCONECTAR,
    UNIVERSE_SIZE as CANALES,
    build_frame as armar_trama,
    decode_frame as leer_trama,
)

# Varios universos: la consola maneja hasta UNIVERSOS × 512 canales. Adentro se usa un
# número de canal «global» (1..CANALES_TOTALES): el canal d del universo u es (u-1)*512 + d,
# así que en el universo 1 el canal global es el mismo de siempre.
UNIVERSOS = 8
CANALES_TOTALES = CANALES * UNIVERSOS


def canal_global(universo: int, direccion: int) -> int:
    return (int(universo) - 1) * CANALES + int(direccion)


def universo_y_direccion(canal: int) -> tuple:
    """Del canal global (1..4096) al par (universo, dirección)."""
    return (int(canal) - 1) // CANALES + 1, (int(canal) - 1) % CANALES + 1


__all__ = ["SALUDO_CONECTAR", "SALUDO_DESCONECTAR", "CANALES", "UNIVERSOS", "CANALES_TOTALES",
           "canal_global", "universo_y_direccion", "armar_trama", "leer_trama"]
