"""
Catálogo local de luces (pedido 2026-12-18): miles de perfiles traídos de otras bibliotecas
con herramientas/importar_catalogo.py, en `catalogo/` (fuera del repositorio). Desde
Biblioteca se busca por marca, modelo o función y se trae una luz al editor para revisarla
y guardarla en la biblioteca propia.
"""

import json
import unicodedata
from pathlib import Path

from .formas import completar_forma

RUTA_CATALOGO = Path(__file__).resolve().parent.parent / "catalogo"
_indice = None
_firma = None

FUNCIONES = {"pan": "posicion.pan", "tilt": "posicion.tilt", "rgb": "color.rojo", "blanco": "color.blanco",
             "estrobo": "obturador", "gobo": "haz.gobo", "zoom": "haz.zoom", "prisma": "haz.prisma"}


def _normal(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def _cargar() -> list:
    global _indice, _firma
    ruta = RUTA_CATALOGO / "indice.json"
    if not ruta.exists():
        return []
    firma = ruta.stat().st_mtime
    if _indice is None or firma != _firma:
        _indice = json.loads(ruta.read_text(encoding="utf-8"))
        for e in _indice:
            e["_texto"] = _normal(f"{e['fabricante']} {e['modelo']} {e['archivo']} {e['canales']}ch {e['tipo']}")
        _firma = firma
    return _indice


def buscar_catalogo(texto: str, tipo_luz: str = "", limite: int = 60) -> dict:
    indice = _cargar()
    palabras = [p for p in _normal(texto).split() if p]
    resultados = []
    for e in indice:
        if tipo_luz and e["tipo"] != tipo_luz:
            continue
        if all(p in e["_texto"] or FUNCIONES.get(p) in e["funciones"] for p in palabras):
            resultados.append({k: v for k, v in e.items() if not k.startswith("_")})
    return {"tipo": "catalogo", "texto": texto, "total": len(resultados), "resultados": resultados[:limite],
            "en_catalogo": len(indice)}


def traer_del_catalogo(identificador: str) -> dict:
    origen, _, archivo = identificador.partition("/")
    if not origen or not archivo or ".." in identificador or "\\" in identificador:
        raise ValueError("identificador inválido")
    ruta = RUTA_CATALOGO / origen / f"{archivo}.json"
    # los traídos antes de 2026-12-18 no tienen forma en el 3D: se deduce al traerlos
    return completar_forma(json.loads(ruta.read_text(encoding="utf-8")), archivo.replace("__", "/"))
