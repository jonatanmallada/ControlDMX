"""
Patch: qué equipo está en qué dirección DMX.

El patch es parte del show (shows\\*.json). Cada equipo tiene un número, un nombre,
el perfil de la biblioteca, el modo y la dirección de inicio. Los equipos
«reservados» ocupan canales pero todavía no tienen perfil (por ejemplo, una luz
de la que falta la tabla de canales).

Hasta 8 universos: cada equipo tiene universo (1..8, por defecto 1) y dirección (1..512).
En pantalla se escribe «universo.dirección» (2.1 = universo 2, canal 1). Los shows viejos
(sin «universo») quedan todos en el universo 1, igual que antes.
"""

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from .biblioteca import Modo, Perfil
from .formas import deducir_forma
from .protocolo import CANALES, UNIVERSOS, canal_global

RUTA_SHOWS = Path(__file__).resolve().parent.parent / "shows"


class PatchInvalido(ValueError):
    pass


@dataclass
class Equipo:
    numero: int
    nombre: str
    perfil: str                     # clave de la biblioteca; vacío si está reservado
    modo: str
    direccion: int                  # canal DMX de inicio (1..512)
    reservado_canales: int = 0      # sólo para equipos sin perfil
    nota: str = ""
    universo: int = 1               # 1..8

    @property
    def inicio(self) -> int:
        """Canal global de inicio (1..4096): en el universo 1 es la dirección."""
        return canal_global(self.universo, self.direccion)

    @property
    def rotulo(self) -> str:
        """«1» … «512» en el universo 1; «2.1» (universo.dirección) en los demás."""
        return str(self.direccion) if self.universo == 1 else f"{self.universo}.{self.direccion}"

    def cantidad(self, perfiles: dict) -> int:
        if not self.perfil:
            return self.reservado_canales
        return perfiles[self.perfil].modo(self.modo).cantidad

    def ultimo_canal(self, perfiles: dict) -> int:
        return self.direccion + self.cantidad(perfiles) - 1


class Patch:
    def __init__(self, perfiles: dict, equipos: Optional[list] = None):
        self.perfiles = perfiles
        self.equipos: list[Equipo] = []
        for e in equipos or []:
            self.agregar(e)

    # --------------------------------------------------------------- consultas

    def perfil_de(self, equipo: Equipo) -> Optional[Perfil]:
        return self.perfiles.get(equipo.perfil) if equipo.perfil else None

    def modo_de(self, equipo: Equipo) -> Optional[Modo]:
        p = self.perfil_de(equipo)
        return p.modo(equipo.modo) if p else None

    def equipo(self, numero: int) -> Equipo:
        for e in self.equipos:
            if e.numero == numero:
                return e
        raise KeyError(f"no hay equipo número {numero}")

    def dueño_de(self, canal: int, universo: int = 1) -> Optional[Equipo]:
        """Equipo que ocupa el canal (dirección 1..512) del universo."""
        for e in self.equipos:
            if e.universo == universo and e.direccion <= canal <= e.ultimo_canal(self.perfiles):
                return e
        return None

    def libre_desde(self, cantidad: int, desde: int = 1, universo: int = 1) -> Optional[int]:
        """Primera dirección a partir de «desde» con «cantidad» canales libres seguidos."""
        inicio = desde
        while inicio + cantidad - 1 <= CANALES:
            ocupado = next((c for c in range(inicio, inicio + cantidad) if self.dueño_de(c, universo)), None)
            if ocupado is None:
                return inicio
            inicio = self.dueño_de(ocupado, universo).ultimo_canal(self.perfiles) + 1
        return None

    def lugar_libre(self, cantidad: int, universo: Optional[int] = None) -> Optional[tuple]:
        """(universo, dirección) libre: en el universo pedido o, si no se pide, en el
        primero que tenga lugar (1, 2, …)."""
        for u in ([universo] if universo else range(1, UNIVERSOS + 1)):
            d = self.libre_desde(cantidad, universo=u)
            if d is not None:
                return u, d
        return None

    def universos_usados(self) -> int:
        """Hasta qué universo hay equipos (1 si no hay ninguno)."""
        return max((e.universo for e in self.equipos), default=1)

    # ------------------------------------------------------------- cambios

    def _validar(self, nuevo: Equipo, ignorar: Optional[Equipo] = None) -> None:
        if nuevo.perfil:
            if nuevo.perfil not in self.perfiles:
                raise PatchInvalido(f"«{nuevo.nombre}»: no existe el perfil «{nuevo.perfil}» en la biblioteca")
            try:
                self.perfiles[nuevo.perfil].modo(nuevo.modo)
            except KeyError as exc:
                raise PatchInvalido(f"«{nuevo.nombre}»: {exc.args[0]}") from exc
        elif nuevo.reservado_canales < 1:
            raise PatchInvalido(f"«{nuevo.nombre}»: sin perfil hay que indicar cuántos canales reservar")
        if not isinstance(nuevo.universo, int) or not 1 <= nuevo.universo <= UNIVERSOS:
            raise PatchInvalido(f"«{nuevo.nombre}»: el universo va de 1 a {UNIVERSOS} (llegó {nuevo.universo})")
        ultimo = nuevo.ultimo_canal(self.perfiles)
        pre = "" if nuevo.universo == 1 else f"universo {nuevo.universo}, "
        if not (1 <= nuevo.direccion and ultimo <= CANALES):
            raise PatchInvalido(f"«{nuevo.nombre}»: ocupa {pre}{nuevo.direccion}–{ultimo}, fuera de 1–{CANALES}")
        for e in self.equipos:
            if e is ignorar:
                continue
            if e.numero == nuevo.numero:
                raise PatchInvalido(f"el número {nuevo.numero} ya lo tiene «{e.nombre}»")
            if (e.universo == nuevo.universo and nuevo.direccion <= e.ultimo_canal(self.perfiles)
                    and e.direccion <= ultimo):
                raise PatchInvalido(
                    f"«{nuevo.nombre}» ({pre}{nuevo.direccion}–{ultimo}) se pisa con «{e.nombre}» "
                    f"({e.direccion}–{e.ultimo_canal(self.perfiles)})")

    def agregar(self, equipo: Equipo) -> Equipo:
        self._validar(equipo)
        self.equipos.append(equipo)
        self.equipos.sort(key=lambda e: e.inicio)
        return equipo

    def cambiar(self, numero: int, **cambios) -> Equipo:
        actual = self.equipo(numero)
        nuevo = Equipo(**{**asdict(actual), **cambios})
        self._validar(nuevo, ignorar=actual)
        self.equipos[self.equipos.index(actual)] = nuevo
        self.equipos.sort(key=lambda e: e.inicio)
        return nuevo

    def quitar(self, numero: int) -> None:
        self.equipos.remove(self.equipo(numero))

    # --------------------------------------------------------- para pantallas

    def resumen(self) -> list[dict]:
        filas = []
        for e in self.equipos:
            p, m = self.perfil_de(e), self.modo_de(e)
            filas.append({
                **asdict(e),
                "ultimo": e.ultimo_canal(self.perfiles),
                # canal global (1..4096) de inicio y de fin: con esto se lee la salida
                "inicio": e.inicio,
                "fin": e.inicio + e.cantidad(self.perfiles) - 1,
                "rotulo": e.rotulo,
                "cantidad": e.cantidad(self.perfiles),
                "tipo": p.tipo if p else "reservado",
                "modelo": f"{p.fabricante} {p.modelo}".replace("Genérico ", "") if p else "Sin perfil",
                "canales": [{"n": c.n, "nombre": c.nombre, "atributo": c.atributo, "celda": c.celda}
                            for c in (m.canales if m else ())],
                "notas": list(p.notas) if p else [],
                "fisico": dict(p.fisico) if p else {},
                # forma en el 3D: la del perfil o la deducida (controldmx/formas.py)
                "forma": deducir_forma({"tipo": p.tipo, "fabricante": p.fabricante, "modelo": p.modelo,
                                        "fisico": p.fisico,
                                        "canales": [{"atributo": c.atributo, "celda": c.celda}
                                                    for c in (m.canales if m else ())]}, e.perfil) if p else "",
                "rangos": [[{"desde": r.desde, "hasta": r.hasta, "tipo": r.tipo, "nombre": r.nombre,  # el 3D usa el nombre
                             **({"hz": [list(p) for p in r.hz]} if r.hz else {}),
                             **({"color": r.color} if r.color else {})}
                            for r in c.rangos]
                           for c in (m.canales if m else ())],
            })
        return filas

    # ------------------------------------------------------------- archivo

    def a_dict(self) -> list[dict]:
        # «universo» sólo se escribe si no es 1: los shows de un solo universo quedan igual
        return [{k: v for k, v in asdict(e).items() if k != "universo" or v != 1} for e in self.equipos]

    @classmethod
    def desde_dict(cls, perfiles: dict, datos: list[dict]) -> "Patch":
        return cls(perfiles, [Equipo(**{**d, "universo": int(d.get("universo", 1))}) for d in datos])


def guardar_json(ruta: Path, datos) -> None:
    """Escritura atómica: primero a un temporal y después se reemplaza, nunca queda a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ruta)
