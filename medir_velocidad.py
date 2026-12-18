"""
Mide cuántas tramas por segundo acepta escribir la interfaz Bluetooth.

Manda el universo en cero (las luces quedan apagadas) en modo «máxima» durante
unos segundos y reporta tramas/s y el tiempo de cada escritura.

    .venv\\Scripts\\python.exe medir_velocidad.py            (COM7, 6 s)
    .venv\\Scripts\\python.exe medir_velocidad.py COM7 10
"""

import statistics
import sys
import time

from controldmx.protocolo import CANALES, SALUDO_CONECTAR, SALUDO_DESCONECTAR, armar_trama
from controldmx.salidas import _abrir_serie

sys.stdout.reconfigure(encoding="utf-8")
puerto = sys.argv[1] if len(sys.argv) > 1 else "COM7"
segundos = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
tasa = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0     # 0 = sin pausa

cero = bytes(CANALES)
serie = _abrir_serie(puerto)
serie.write(SALUDO_CONECTAR)
serie.flush()

# calentamiento: la primera conexión del Bluetooth tarda en estabilizarse
for codigo in range(20):
    serie.write(armar_trama(cero, codigo))
    serie.flush()

tiempos = []
huecos = []          # tiempo entre tramas consecutivas
inicio = time.perf_counter()
proximo = inicio
anterior = None
codigo = 0
while time.perf_counter() - inicio < segundos:
    codigo = (codigo + 1) & 0xFF
    t0 = time.perf_counter()
    serie.write(armar_trama(cero, codigo))
    serie.flush()
    t1 = time.perf_counter()
    tiempos.append(t1 - t0)
    if anterior is not None:
        huecos.append(t1 - anterior)
    anterior = t1
    if tasa > 0:
        proximo += 1 / tasa
        espera = proximo - time.perf_counter()
        if espera > 0:
            time.sleep(espera)
        else:
            proximo = time.perf_counter()
total = time.perf_counter() - inicio

serie.write(SALUDO_DESCONECTAR)
serie.flush()
serie.close()

ms = [t * 1000 for t in tiempos]
trabas = sum(1 for h in huecos if h > 0.25)
print(f"Tasa pedida: {'sin pausa' if tasa <= 0 else f'{tasa:g}/s'} — "
      f"huecos > 250 ms: {trabas}, hueco máx {max(huecos) * 1000:.0f} ms")
print(f"Puerto {puerto}: {len(tiempos)} tramas en {total:.1f} s "
      f"= {len(tiempos) / total:.1f} tramas/s ({len(tiempos) * 521 / total / 1024:.1f} KB/s)")
print(f"Escritura por trama: media {statistics.mean(ms):.1f} ms, "
      f"mediana {statistics.median(ms):.1f} ms, máx {max(ms):.1f} ms")
