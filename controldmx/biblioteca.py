"""
Biblioteca de equipos: lee y valida los perfiles JSON de biblioteca\\ (ver biblioteca\\LEEME.md).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

RUTA_BIBLIOTECA = Path(__file__).resolve().parent.parent / "biblioteca"

ATRIBUTOS = {
    "intensidad",
    "color.rojo", "color.verde", "color.azul", "color.blanco", "color.ambar", "color.uv", "color.rueda",
    "color.macro",
    "posicion.pan", "posicion.pan_fino", "posicion.tilt", "posicion.tilt_fino", "posicion.velocidad",
    "obturador",
    "haz.gobo", "haz.gobo_giro", "haz.prisma", "haz.foco", "haz.zoom",
    "efecto.programa", "efecto.velocidad",
    "laser.modo", "laser.patron", "laser.punto", "laser.dibujo",
    "humo.salida", "humo.ventilador",
    "control", "otro",
}
TIPOS = {"par", "cabeza_movil", "barra", "estrobo", "laser", "humo", "otro"}


class PerfilInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Rango:
    desde: int
    hasta: int
    nombre: str
    tipo: str = ""
    # velocidad real medida con la luz: ((valor DMX, destellos por segundo), …) ordenada por valor
    hz: tuple = ()


@dataclass(frozen=True)
class Canal:
    n: int
    atributo: str
    nombre: str
    rangos: tuple = ()
    celda: str = ""        # parte del equipo (cabeza 1, cabeza 2, tira…); vacío = todo el equipo

    def rango_de(self, valor: int) -> Optional[Rango]:
        return next((r for r in self.rangos if r.desde <= valor <= r.hasta), None)


@dataclass(frozen=True)
class Modo:
    nombre: str
    canales: tuple

    @property
    def cantidad(self) -> int:
        return len(self.canales)

    def canal(self, atributo: str, celda: Optional[str] = None) -> Optional[Canal]:
        """Primer canal con ese atributo (de esa celda, si se indica)."""
        return next((c for c in self.canales
                     if c.atributo == atributo and (celda is None or c.celda == celda)), None)

    @property
    def celdas(self) -> tuple:
        """Partes del equipo, en el orden en que aparecen."""
        return tuple(dict.fromkeys(c.celda for c in self.canales if c.celda))


@dataclass(frozen=True)
class Perfil:
    clave: str                    # «onica/proton-18-led-rgb»
    fabricante: str
    modelo: str
    codigo: str
    tipo: str
    modos: tuple
    fisico: dict = field(default_factory=dict)
    notas: tuple = ()
    fuente: str = ""

    def modo(self, nombre: str) -> Modo:
        for m in self.modos:
            if m.nombre == nombre:
                return m
        raise KeyError(f"{self.modelo} no tiene el modo «{nombre}»")


def _exigir(condicion: bool, donde: str, texto: str) -> None:
    if not condicion:
        raise PerfilInvalido(f"{donde}: {texto}")


def _leer_canal(dato: dict, donde: str) -> Canal:
    _exigir(isinstance(dato.get("n"), int) and dato["n"] >= 1, donde, "«n» tiene que ser un entero ≥ 1")
    _exigir(dato.get("atributo") in ATRIBUTOS, donde, f"atributo desconocido «{dato.get('atributo')}»")
    rangos = []
    for i, r in enumerate(dato.get("rangos", [])):
        d = f"{donde}, rango {i + 1}"
        _exigir(0 <= r.get("desde", -1) <= r.get("hasta", -1) <= 255, d, "desde/hasta fuera de 0–255")
        hz = []
        for p in r.get("hz", []):
            _exigir(isinstance(p, (list, tuple)) and len(p) == 2, d, "cada punto de «hz» es [valor, destellos por segundo]")
            _exigir(r["desde"] <= p[0] <= r["hasta"], d, f"el punto medido en {p[0]} queda fuera del tramo")
            _exigir(isinstance(p[1], (int, float)) and 0 < p[1] <= 60, d, "los destellos por segundo van de 0 a 60")
            hz.append((int(p[0]), float(p[1])))
        rangos.append(Rango(r["desde"], r["hasta"], r.get("nombre", ""), r.get("tipo", ""),
                            tuple(sorted(dict(hz).items()))))
    rangos.sort(key=lambda r: r.desde)
    for a, b in zip(rangos, rangos[1:]):
        _exigir(a.hasta < b.desde, donde, f"los rangos {a.nombre!r} y {b.nombre!r} se pisan")
    return Canal(dato["n"], dato["atributo"], dato.get("nombre", dato["atributo"]), tuple(rangos),
                 dato.get("celda", ""))


def leer_perfil(ruta: Path, clave: str = "") -> Perfil:
    donde = ruta.name
    try:
        dato = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PerfilInvalido(f"{donde}: JSON mal formado ({exc})") from exc
    for campo in ("fabricante", "modelo", "tipo", "modos"):
        _exigir(campo in dato, donde, f"falta «{campo}»")
    _exigir(dato["tipo"] in TIPOS, donde, f"tipo desconocido «{dato['tipo']}»")
    _exigir(len(dato["modos"]) > 0, donde, "no tiene modos")
    modos = []
    for m in dato["modos"]:
        dm = f"{donde}, modo «{m.get('nombre')}»"
        canales = tuple(_leer_canal(c, f"{dm}, canal {c.get('n')}") for c in m.get("canales", []))
        _exigir(len(canales) > 0, dm, "no tiene canales")
        _exigir([c.n for c in canales] == list(range(1, len(canales) + 1)), dm,
                "los canales tienen que ir 1, 2, 3… sin saltos")
        modos.append(Modo(m["nombre"], canales))
    return Perfil(clave or ruta.stem, dato["fabricante"], dato["modelo"], dato.get("codigo", ""),
                  dato["tipo"], tuple(modos), dato.get("fisico", {}), tuple(dato.get("notas", [])),
                  dato.get("fuente", ""))


def cargar_biblioteca(ruta: Path = RUTA_BIBLIOTECA) -> dict:
    """Todos los perfiles, por clave «fabricante/modelo». Un perfil roto frena la carga con su error."""
    perfiles = {}
    for archivo in sorted(ruta.glob("*/*.json")):
        clave = f"{archivo.parent.name}/{archivo.stem}"
        perfiles[clave] = leer_perfil(archivo, clave)
    return perfiles
