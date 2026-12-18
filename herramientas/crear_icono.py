"""
Dibuja el ícono de ControlDMX (el foco con su haz, como la marca de la barra) sin
librerías de imágenes: rasterizado propio con suavizado por supermuestreo.

Genera:
  ControlDMX.ico      (16, 24, 32, 48, 64, 128 y 256 px, PNG adentro: Windows Vista en adelante)
  web/icono.png       (256 px, para la pestaña y la ventana de la consola)
  web/icono-192.png y web/icono-512.png (para instalar la app desde Chrome o Edge)

    .venv\\Scripts\\python.exe herramientas\\crear_icono.py
"""

import math
import struct
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MUESTRAS = 4                      # supermuestreo por eje (16 muestras por píxel)


def _mezclar(abajo, arriba):
    """Composición «over» de dos colores RGBA (0..1)."""
    ar, ag, ab, aa = arriba
    br, bg, bb, ba = abajo
    a = aa + ba * (1 - aa)
    if a <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    return ((ar * aa + br * ba * (1 - aa)) / a, (ag * aa + bg * ba * (1 - aa)) / a,
            (ab * aa + bb * ba * (1 - aa)) / a, a)


def _hex(c, alfa=1.0):
    c = c.lstrip("#")
    return (int(c[0:2], 16) / 255, int(c[2:4], 16) / 255, int(c[4:6], 16) / 255, alfa)


def _dentro_redondeado(x, y, x0, y0, x1, y1, r):
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r and x0 <= x <= x1 and y0 <= y <= y1


def _dentro_poligono(x, y, puntos):
    dentro = False
    for i in range(len(puntos)):
        (xa, ya), (xb, yb) = puntos[i], puntos[(i + 1) % len(puntos)]
        if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
            dentro = not dentro
    return dentro


def color_en(x, y):
    """Color del ícono en el punto (x, y) de un lienzo de 0..1."""
    c = (0.0, 0.0, 0.0, 0.0)
    # fondo: placa redondeada grafito con un leve degradé
    if _dentro_redondeado(x, y, 0.03, 0.03, 0.97, 0.97, 0.2):
        t = y
        c = _mezclar(c, (0.11 + 0.04 * (1 - t), 0.12 + 0.04 * (1 - t), 0.15 + 0.05 * (1 - t), 1.0))
        # borde sutil
        if not _dentro_redondeado(x, y, 0.045, 0.045, 0.955, 0.955, 0.19):
            c = _mezclar(c, (0.30, 0.32, 0.37, 0.9))
    else:
        return c
    # haz: cuña que se abre hacia la derecha, se desvanece y tiene un poco de magenta en el borde
    haz = [(0.40, 0.42), (0.93, 0.16), (0.93, 0.84), (0.40, 0.58)]
    if _dentro_poligono(x, y, haz):
        avance = (x - 0.40) / 0.53
        centro = 1 - min(1.0, abs(y - 0.5) / (0.08 + 0.34 * avance))
        alfa = (1 - avance) ** 1.3 * (0.35 + 0.55 * centro)
        tono = _hex("#ffe2b8", alfa)
        c = _mezclar(c, tono)
        if centro < 0.18:
            c = _mezclar(c, _hex("#ff3d7f", 0.25 * (1 - avance)))
    # cuerpo del foco
    if _dentro_redondeado(x, y, 0.12, 0.30, 0.43, 0.70, 0.07):
        c = _mezclar(c, _hex("#2b2f38"))
        if not _dentro_redondeado(x, y, 0.135, 0.315, 0.415, 0.685, 0.06):
            c = _mezclar(c, _hex("#5a6170"))
    # lente encendida con halo
    d = math.hypot(x - 0.42, y - 0.5)
    if d < 0.2:
        c = _mezclar(c, _hex("#ffc37a", 0.45 * (1 - d / 0.2) ** 2))
    if d < 0.085:
        borde = min(1.0, (0.085 - d) / 0.012)
        c = _mezclar(c, _hex("#ffd39c", borde))
        if d < 0.04:
            c = _mezclar(c, _hex("#fff6e8", min(1.0, (0.04 - d) / 0.01)))
    return c


def dibujar(lado):
    filas = []
    for py in range(lado):
        fila = bytearray([0])                        # filtro PNG «ninguno»
        for px in range(lado):
            r = g = b = a = 0.0
            for sy in range(MUESTRAS):
                for sx in range(MUESTRAS):
                    cr, cg, cb, ca = color_en((px + (sx + 0.5) / MUESTRAS) / lado, (py + (sy + 0.5) / MUESTRAS) / lado)
                    r += cr * ca; g += cg * ca; b += cb * ca; a += ca
            n = MUESTRAS * MUESTRAS
            if a > 0:
                fila += bytes((round(r / a * 255), round(g / a * 255), round(b / a * 255), round(a / n * 255)))
            else:
                fila += b"\0\0\0\0"
        filas.append(bytes(fila))
    return png(lado, b"".join(filas))


def png(lado, crudo):
    def bloque(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)
    cabecera = struct.pack(">IIBBBBB", lado, lado, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", cabecera) + bloque(b"IDAT", zlib.compress(crudo, 9)) + bloque(b"IEND", b"")


def ico(imagenes):
    """Archivo .ico con imágenes PNG adentro: [(lado, bytes_png), …]."""
    salida = struct.pack("<HHH", 0, 1, len(imagenes))
    desplazamiento = 6 + 16 * len(imagenes)
    cuerpo = b""
    for lado, datos in imagenes:
        salida += struct.pack("<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(datos), desplazamiento + len(cuerpo))
        cuerpo += datos
    return salida + cuerpo


def main():
    tamanos = [16, 24, 32, 48, 64, 128, 256]
    imagenes = [(t, dibujar(t)) for t in tamanos]
    (RAIZ / "ControlDMX.ico").write_bytes(ico(imagenes))
    (RAIZ / "web" / "icono.png").write_bytes(imagenes[-1][1])
    # app instalable de Chrome / Edge (web/app.webmanifest pide 192 y 512 px)
    for lado in (192, 512):
        (RAIZ / "web" / f"icono-{lado}.png").write_bytes(dibujar(lado))
    print("listo:", RAIZ / "ControlDMX.ico", "web/icono.png y web/icono-192/512.png")


if __name__ == "__main__":
    main()
