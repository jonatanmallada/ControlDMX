"""Double-Face en 17 canales (19/12/2026): de 250 para arriba el canal 5 (velocidad) hace otras
cosas en la luz real, así que ninguna escena tiene que llevarlo ahí."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenas import Reproductor, todas  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402

DATOS = json.loads((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json").read_text(encoding="utf-8"))


class Reloj:
    t = 0.0

    def __call__(self):
        return self.t


class PruebasDoubleFace17(unittest.TestCase):
    def setUp(self):
        patch = [dict(e) for e in DATOS["patch"]]
        for e in patch:
            if e["perfil"] == "generico/double-face":
                e["modo"] = "17 canales"
        self.resumen = Patch.desde_dict(cargar_biblioteca(), patch).resumen()
        self.df = next(e for e in self.resumen if e["perfil"] == "generico/double-face")

    def test_la_velocidad_nunca_entra_en_el_tramo_de_otras_funciones(self):
        canal = self.df["direccion"] - 1 + 4          # canal 5 de la luz
        for escena in todas():
            reloj = Reloj()
            r = Reproductor(lambda: self.resumen, reloj=reloj)
            r.fundido = 0
            r.activar(escena.nombre)
            for i in range(0, 240):
                reloj.t = i * 0.25
                v = r.calcular()[canal]
                self.assertLessEqual(v, 249, f"{escena.nombre}: canal 5 en {v} a los {reloj.t} s")

    def test_las_escenas_no_usan_programas_ni_reset(self):
        programa, reset = self.df["direccion"] - 1 + 15, self.df["direccion"] - 1 + 16
        for escena in todas():
            reloj = Reloj()
            r = Reproductor(lambda: self.resumen, reloj=reloj)
            r.fundido = 0
            r.activar(escena.nombre)
            for i in range(0, 120):
                reloj.t = i * 0.5
                salida = r.calcular()
                self.assertLessEqual(salida[programa], 7, f"{escena.nombre}: programa interno")
                self.assertLess(salida[reset], 250, f"{escena.nombre}: reset")


if __name__ == "__main__":
    unittest.main()
