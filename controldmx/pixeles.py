"""
Barras LED y matrix por píxel (pedido 2026-12-18).

Un equipo «por píxel» tiene celdas llamadas «Píxel 1», «Píxel 2»… (ver los perfiles
genéricos de barras y matrix). La disposición sale de ``fisico.pixeles``
({"columnas": 3, "filas": 3}); sin ese dato, los píxeles van en una sola fila.
El píxel 1 queda a la izquierda vista desde el público y, en una matrix, arriba.

- ``unidades(equipo)``: los píxeles agrupados por columna, de izquierda a derecha (en
  una barra, una columna = un píxel; en una matrix 3×3, tres columnas de tres píxeles).
  Es lo que recorren los efectos y las escenas.
- ``elementos(equipos, modo)``: cómo reparte un efecto de los ejecutores:
    · «entera»: cada barra es una luz (como antes),
    · «linea»: los píxeles de todas las barras, en orden izquierda → derecha, forman una
      sola tira larga (las otras luces quedan en su lugar dentro de esa línea),
    · «por_barra»: el efecto recorre cada barra por separado; las demás luces se reparten
      entre ellas como siempre.
- ``pintar_escena``: lo que hacen las escenas automáticas con cada barra (olas,
  cometas y rebotes por píxel según la energía), encima del color de la escena.
"""

import math
import re

from .protocolo import CANALES

REPARTOS_PIXEL = {
    "entera": "Cada barra entera (una luz)",
    "linea": "Todas en una línea",
    "por_barra": "Cada barra su línea",
}

_PIXEL = re.compile(r"^p[ií]xel\s*(\d+)$", re.IGNORECASE)


def numero_pixel(celda: str):
    m = _PIXEL.match(str(celda or "").strip())
    return int(m.group(1)) if m else None


def celdas_pixel(equipo: dict) -> list:
    """Celdas «Píxel N» del equipo, ordenadas por número (vacío si no es por píxel)."""
    vistas = {}
    for c in equipo.get("canales", []):
        n = numero_pixel(c.get("celda", ""))
        if n is not None:
            vistas.setdefault(n, c["celda"])
    return [vistas[n] for n in sorted(vistas)]


def disposicion(equipo: dict) -> tuple:
    """(columnas, filas) de los píxeles."""
    total = len(celdas_pixel(equipo))
    p = (equipo.get("fisico") or {}).get("pixeles") or {}
    columnas = int(p.get("columnas") or 0)
    filas = int(p.get("filas") or 0)
    if columnas < 1 or filas < 1 or columnas * filas < total:
        return max(1, total), 1
    return columnas, filas


def es_por_pixel(equipo: dict) -> bool:
    return len(celdas_pixel(equipo)) >= 2


def invertida(montaje: dict) -> bool:
    """La barra se ve al revés desde el público: colgada (dada vuelta) o girada de espaldas.
    Así el efecto sigue corriendo de izquierda a derecha aunque el píxel 1 quede a la derecha."""
    montaje = montaje or {}
    return (montaje.get("lado") == "inferior") != (abs(float(montaje.get("giro", 0) or 0)) > 90)


def unidades(equipo: dict, al_reves: bool = False) -> list:
    """Píxeles agrupados por columna, de izquierda a derecha: [["Píxel 1", "Píxel 4", …], …]."""
    celdas = celdas_pixel(equipo)
    columnas, _ = disposicion(equipo)
    grupos = [[] for _ in range(columnas)]
    for i, celda in enumerate(celdas):
        grupos[i % columnas].append(celda)
    grupos = [g for g in grupos if g]
    return grupos[::-1] if al_reves else grupos


def elementos(equipos: list, modo: str, montajes: dict = None) -> list:
    """Lo que recorre un efecto, ya en orden izquierda → derecha.

    Cada elemento: {"equipo", "celdas" (None = todo el equipo), "k", "total", "clave"}.
    «clave» identifica al elemento para las mitades / alternadas. Con «montajes» (del
    escenario) las barras colgadas o de espaldas se recorren al revés."""
    montajes = montajes or {}

    def unidades_de(x):
        return unidades(x, invertida(montajes.get(str(x["numero"]), {})))
    salida = []
    if modo == "linea":
        lista = []
        for x in equipos:
            if es_por_pixel(x):
                lista += [(x, set(u), f"{x['numero']}:{i}") for i, u in enumerate(unidades_de(x))]
            else:
                lista.append((x, None, str(x["numero"])))
        return [{"equipo": x, "celdas": c, "k": k, "total": len(lista), "clave": clave}
                for k, (x, c, clave) in enumerate(lista)]
    if modo == "por_barra":
        comunes = [x for x in equipos if not es_por_pixel(x)]
        for x in equipos:
            if es_por_pixel(x):
                us = unidades_de(x)
                salida += [{"equipo": x, "celdas": set(u), "k": i, "total": len(us), "clave": f"{x['numero']}:{i}"}
                           for i, u in enumerate(us)]
            else:
                salida.append({"equipo": x, "celdas": None, "k": comunes.index(x), "total": len(comunes),
                               "clave": str(x["numero"])})
        return salida
    return [{"equipo": x, "celdas": None, "k": k, "total": len(equipos), "clave": str(x["numero"])}
            for k, x in enumerate(equipos)]


# ------------------------------------------------------------------ escenas

def _mezclar(a: tuple, b: tuple, f: float) -> tuple:
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _poner_color(universo: bytearray, equipo: dict, celdas, rgb: tuple, nivel: float) -> None:
    """Color y nivel en los canales de esas celdas (la parte blanca al LED blanco si hay)."""
    tiene_blanco = any(c["atributo"] == "color.blanco" and c.get("celda") in celdas for c in equipo["canales"])
    tiene_dimmer = any(c["atributo"] == "intensidad" and c.get("celda") in celdas for c in equipo["canales"])
    r, g, b = rgb
    blanco = min(r, g, b) if tiene_blanco else 0.0
    nivel_color = 1.0 if tiene_dimmer else nivel
    valores = {"color.rojo": (r - blanco) * nivel_color, "color.verde": (g - blanco) * nivel_color,
               "color.azul": (b - blanco) * nivel_color, "color.blanco": blanco * nivel_color,
               "intensidad": nivel}
    for i, c in enumerate(equipo["canales"]):
        dmx = equipo.get("inicio", equipo["direccion"]) + i
        if dmx > CANALES or c.get("celda") not in celdas or c["atributo"] not in valores:
            continue
        universo[dmx - 1] = max(0, min(255, int(round(valores[c["atributo"]] * 255))))


def nivel_pixel(energia: str, i: int, n: int, t: float, golpe: float, orden: int = 0) -> float:
    """Brillo 0..1 del píxel i de n según la energía de la escena.

    Tranqui: ola suave que cruza la barra · Rápida: cometa con cola, una pasada cada 2
    tiempos · Bailable: rebote de ida y vuelta al tempo con un golpe de toda la barra en el 1."""
    x = i / max(1, n - 1)
    if energia == "Tranqui":
        return 0.3 + 0.7 * (0.5 + 0.5 * math.sin(2 * math.pi * (t / 6.0 - x + orden * 0.15)))
    if energia == "Rápida":
        cabeza = ((golpe / 2.0 + orden * 0.25) % 1.0) * (n + 3) - 1.5
        d = cabeza - i
        if d < -0.5:
            return 0.06
        return max(0.06, math.exp(-max(0.0, d) * 0.9))
    ida = 1.0 - abs(2 * ((golpe / 2.0) % 1.0) - 1)          # 0 → 1 → 0 en dos tiempos
    p = ida * (n - 1)
    rebote = max(0.08, 1.0 - abs(i - p) / 1.6)
    golpe_uno = math.exp(-(golpe % 4.0) * 5)                # el 1 de cada compás: toda la barra
    return min(1.0, max(rebote, golpe_uno))


def pintar_escena(universo: bytearray, equipo: dict, aspecto, colores: list, energia: str,
                  t: float, golpe: float, orden: int = 0, montaje: dict = None) -> None:
    """Pinta una barra por píxel encima de lo que escribió escribir_equipo: el color de la
    escena degradado hacia el siguiente de la paleta a lo largo de la barra y un brillo que
    corre por los píxeles. El nivel de la escena (golpes, apagones, relámpagos) manda."""
    us = unidades(equipo, invertida(montaje))
    n = len(us)
    if n < 2:
        return
    base = tuple(aspecto.color)
    otro = base
    if colores:
        # el color de la paleta que sigue al actual (el más parecido al de la escena)
        cerca = min(range(len(colores)), key=lambda j: sum((p - q) ** 2 for p, q in zip(colores[j], base)))
        otro = colores[(cerca + 1) % len(colores)]
    for i, celdas in enumerate(us):
        x = i / (n - 1)
        rgb = _mezclar(base, otro, 0.6 * x)
        nivel = aspecto.nivel * nivel_pixel(energia, i, n, t, golpe, orden)
        _poner_color(universo, equipo, set(celdas), rgb, max(0.0, min(1.0, nivel)))
