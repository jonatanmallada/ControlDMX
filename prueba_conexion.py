"""
Prueba de conexión con la interfaz USB-RDM-DMX (Bluetooth, app RY-AI).

Conecta por el puerto COM, pone al máximo los canales 1..N durante unos
segundos, apaga todo y desconecta.

    .venv\\Scripts\\python.exe prueba_conexion.py            (COM7, canales 1-16, 3 s)
    .venv\\Scripts\\python.exe prueba_conexion.py COM7 8 5   (puerto, último canal, segundos)
"""

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "terceros" / "JL_SPP-ProtocolLib-DMX-main" / "python" / "src"))
from jlspp_dmx import DmxLink  # noqa: E402

puerto = sys.argv[1] if len(sys.argv) > 1 else "COM7"
ultimo_canal = int(sys.argv[2]) if len(sys.argv) > 2 else 16
segundos = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0

errores = []
print(f"Conectando a {puerto}...")
with DmxLink(puerto, on_error=errores.append) as enlace:
    print("Conectado. Todo apagado 1 s.")
    time.sleep(1)
    print(f"Canales 1 a {ultimo_canal} al máximo durante {segundos} s.")
    enlace.set_channels(1, [255] * ultimo_canal)
    time.sleep(segundos)
    print("Apagando todo.")
    enlace.blackout()
    time.sleep(1)
    tramas = enlace.frames_sent

if errores:
    print("Se cortó el enlace:", errores[0])
    sys.exit(1)
print(f"Listo: {tramas} tramas enviadas y desconectado.")
