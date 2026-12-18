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

__all__ = ["SALUDO_CONECTAR", "SALUDO_DESCONECTAR", "CANALES", "armar_trama", "leer_trama"]
