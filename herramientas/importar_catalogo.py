"""
Trae una biblioteca de luces de otro programa al CATÁLOGO local de ControlDMX
(pedido 2026-12-18). El catálogo no es la biblioteca: es un depósito para buscar y
agregar con un toque desde Biblioteca › Buscar en el catálogo. Queda en `catalogo/`,
fuera del repositorio público (cada biblioteca tiene su propia licencia).

Lee los formatos que entiende `controldmx/importar.py`: Freestyler (.fxt/.pff),
QLC+ (.qxf) y Open Fixture Library (.json). Nunca ejecuta nada del otro programa.

    .venv\\Scripts\\python.exe herramientas\\importar_catalogo.py CARPETA [NOMBRE_DEL_ORIGEN]

Ej.: herramientas\\importar_catalogo.py "%LOCALAPPDATA%\\DMXTotalPro\\biblioteca\\Fixtures" freestyler
"""

import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from controldmx.biblioteca import PerfilInvalido, leer_perfil  # noqa: E402
from controldmx.formas import completar_forma  # noqa: E402
from controldmx.importar import desde_freestyler, desde_ofl, desde_qlc, leer_pff  # noqa: E402

CATALOGO = RAIZ / "catalogo"


def slug(t: str) -> str:
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "sin-nombre"


def leer(archivo: Path) -> dict:
    ext = archivo.suffix.lower()
    if ext == ".pff":
        _, texto = leer_pff(archivo.read_bytes())
        return desde_freestyler(texto, archivo.stem)
    if ext == ".fxt":
        return desde_freestyler(archivo.read_text(encoding="cp1252", errors="replace"), archivo.stem)
    if ext == ".qxf":
        return desde_qlc(archivo.read_text(encoding="utf-8", errors="replace"))
    if ext == ".json":
        return desde_ofl(archivo.read_text(encoding="utf-8", errors="replace"))
    raise ValueError("formato no soportado")


def main():
    origen_dir = Path(sys.argv[1])
    origen = sys.argv[2] if len(sys.argv) > 2 else slug(origen_dir.name)
    destino = CATALOGO / origen
    destino.mkdir(parents=True, exist_ok=True)
    indice_ruta = CATALOGO / "indice.json"
    indice = [e for e in (json.loads(indice_ruta.read_text(encoding="utf-8")) if indice_ruta.exists() else [])
              if e["origen"] != origen]
    bien = mal = 0
    vistos = set()
    for archivo in sorted(origen_dir.rglob("*")):
        if archivo.suffix.lower() not in (".pff", ".fxt", ".qxf", ".json") or not archivo.is_file():
            continue
        try:
            perfil = leer(archivo)
            # la carpeta suele ser la marca: mejor que el «fabricante» del archivo cuando falta
            if perfil["fabricante"] in ("", "Importado"):
                perfil["fabricante"] = archivo.parent.name.replace("_", " ")
            completar_forma(perfil, archivo.stem)          # forma en el 3D (ya la pone importar; por las dudas)
            perfil["fuente"] = f"Catálogo «{origen}»: {archivo.name} (importado automáticamente; revisar antes de usar)"
            clave = f"{slug(perfil['fabricante'])}/{slug(perfil['modelo'])}-{len(perfil['modos'][0]['canales'])}ch"
            while clave in vistos:
                clave += "-b"
            vistos.add(clave)
            with tempfile.TemporaryDirectory() as tmp:          # que la biblioteca lo acepte tal cual
                prueba = Path(tmp) / "p.json"
                prueba.write_text(json.dumps(perfil, ensure_ascii=False), encoding="utf-8")
                leer_perfil(prueba, clave)
            ruta = destino / f"{clave.replace('/', '__')}.json"
            ruta.write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding="utf-8")
            modo = perfil["modos"][0]
            indice.append({"id": f"{origen}/{ruta.stem}", "origen": origen, "fabricante": perfil["fabricante"],
                           "modelo": perfil["modelo"], "tipo": perfil["tipo"], "canales": len(modo["canales"]),
                           "funciones": sorted({c["atributo"] for c in modo["canales"]} - {"otro"}),
                           "archivo": archivo.name})
            bien += 1
        except (ValueError, KeyError, IndexError, PerfilInvalido, UnicodeDecodeError) as exc:
            mal += 1
            if mal <= 5:
                print(f"  sin importar: {archivo.name}: {str(exc)[:80]}")
    indice.sort(key=lambda e: (e["fabricante"].lower(), e["modelo"].lower()))
    indice_ruta.write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8")
    print(f"catálogo «{origen}»: {bien} luces importadas, {mal} sin importar; total en el catálogo: {len(indice)}")


if __name__ == "__main__":
    main()
