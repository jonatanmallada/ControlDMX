"""Pruebas del patch y del show «Mis luces»."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Equipo, Patch, PatchInvalido, guardar_json  # noqa: E402

PERFILES = cargar_biblioteca()


def par(numero, direccion, nombre=None):
    return Equipo(numero, nombre or f"PAR {numero}", "onica/proton-18-led-rgb", "7 canales", direccion)


class PruebasPatch(unittest.TestCase):
    def test_show_mis_luces(self):
        datos = json.loads(((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json")).read_text(encoding="utf-8"))
        p = Patch.desde_dict(PERFILES, datos["patch"])
        rangos = {e.nombre: (e.direccion, e.ultimo_canal(PERFILES)) for e in p.equipos}
        self.assertEqual(rangos["PAR 1"], (1, 7))
        self.assertEqual(rangos["PAR 2"], (11, 17))
        self.assertEqual(rangos["Doble cabeza"], (21, 42))
        # láser K800: 10 canales; el 2026-12-18 pasó de 51 a 101 (se pisaba con la Double-Face)
        inicio, fin = rangos["Láser"]
        self.assertEqual(fin - inicio, 9)
        self.assertEqual(p.dueño_de(inicio + 4).nombre, "Láser")
        # Double-Face: 61–81 reservados hasta mapearla; mapeada en 15 canales = 61–75
        self.assertEqual(rangos["Double-Face"][0], 61)
        self.assertIn(rangos["Double-Face"][1], (75, 81))
        self.assertIsNone(p.dueño_de(8))

    def test_rechaza_superposicion(self):
        p = Patch(PERFILES, [par(1, 1)])
        with self.assertRaisesRegex(PatchInvalido, "se pisa"):
            p.agregar(par(2, 7))

    def test_rechaza_fuera_del_universo(self):
        p = Patch(PERFILES)
        with self.assertRaisesRegex(PatchInvalido, "fuera"):
            p.agregar(par(1, 510))

    def test_rechaza_numero_repetido_y_modo_inexistente(self):
        p = Patch(PERFILES, [par(1, 1)])
        with self.assertRaisesRegex(PatchInvalido, "número 1"):
            p.agregar(par(1, 20))
        with self.assertRaisesRegex(PatchInvalido, "modo"):
            p.agregar(Equipo(2, "X", "onica/proton-18-led-rgb", "99 canales", 30))

    def test_reservado_necesita_cantidad(self):
        p = Patch(PERFILES)
        with self.assertRaises(PatchInvalido):
            p.agregar(Equipo(1, "Sin tabla", "", "", 1))

    def test_cambiar_direccion_valida_y_ordena(self):
        p = Patch(PERFILES, [par(1, 1), par(2, 11)])
        p.cambiar(1, direccion=20)
        self.assertEqual([e.numero for e in p.equipos], [2, 1])
        with self.assertRaises(PatchInvalido):
            p.cambiar(2, direccion=18)
        self.assertEqual(p.equipo(2).direccion, 11, "un cambio inválido no toca nada")

    def test_libre_desde(self):
        p = Patch(PERFILES, [par(1, 1), par(2, 11)])
        self.assertEqual(p.libre_desde(7), 18)
        self.assertEqual(p.libre_desde(3), 8)

    def test_guardar_y_leer(self):
        p = Patch(PERFILES, [par(1, 1)])
        ruta = Path(tempfile.mkdtemp()) / "show.json"
        guardar_json(ruta, {"patch": p.a_dict()})
        leido = Patch.desde_dict(PERFILES, json.loads(ruta.read_text(encoding="utf-8"))["patch"])
        self.assertEqual(leido.a_dict(), p.a_dict())


class PruebasEscenario(unittest.TestCase):
    def test_ejemplo_es_valido(self):
        from controldmx.escenario import ejemplo, validar
        esc = validar(ejemplo())
        self.assertEqual(len(esc["soportes"]), 1, "todo va en una sola barra T")
        self.assertEqual({m["soporte"] for m in esc["montajes"].values()}, {"t"})
        self.assertEqual(len(esc["montajes"]), 5)

    def test_rechaza_soporte_inexistente_y_fuera_del_lugar(self):
        from controldmx.escenario import EscenarioInvalido, ejemplo, validar
        esc = ejemplo()
        esc["montajes"]["1"]["soporte"] = "nada"   # noqa: el ejemplo usa el soporte «t»
        with self.assertRaisesRegex(EscenarioInvalido, "no existe"):
            validar(esc)
        esc = ejemplo()
        esc["soportes"][0]["x"] = 50
        with self.assertRaisesRegex(EscenarioInvalido, "fuera"):
            validar(esc)


if __name__ == "__main__":
    unittest.main()
