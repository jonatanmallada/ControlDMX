"""Tarimas con forma, posición y giro, y lugar al aire libre (pedido 2026-12-18)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.escenario import FORMAS_TARIMA, EscenarioInvalido, ejemplo, validar  # noqa: E402


class PruebasTarima(unittest.TestCase):
    def test_las_de_antes_siguen_contra_el_fondo(self):
        e = ejemplo()
        t = validar(e)["tarima"]
        self.assertEqual((t["forma"], t["x"], t["giro"]), ("rectangular", 0.0, 0.0))
        self.assertEqual(t["z"], -e["lugar"]["fondo"] / 2 + e["tarima"]["fondo"] / 2)
        self.assertTrue(validar(e)["lugar"]["paredes"])

    def test_todas_las_formas_con_posicion_y_giro(self):
        for forma in FORMAS_TARIMA:
            e = ejemplo()
            e["tarima"].update(forma=forma, x=-2, z=1, giro=45)
            t = validar(e)["tarima"]
            self.assertEqual((t["forma"], t["x"], t["z"], t["giro"]), (forma, -2.0, 1.0, 45.0))

    def test_rechaza_forma_desconocida_y_fuera_del_lugar(self):
        e = ejemplo()
        e["tarima"]["forma"] = "estrella"
        with self.assertRaisesRegex(EscenarioInvalido, "forma"):
            validar(e)
        e = ejemplo()
        e["tarima"]["x"] = 99
        with self.assertRaises(EscenarioInvalido):
            validar(e)

    def test_varios_modulos(self):
        e = ejemplo()
        e["tarimas"] = [{"id": "a", "nombre": "Central", "ancho": 6, "fondo": 3, "alto": 0.6},
                        {"id": "b", "forma": "semicirculo", "ancho": 2, "fondo": 1, "alto": 0.4, "x": 4, "z": -2, "giro": 90}]
        v = validar(e)
        self.assertEqual([t["id"] for t in v["tarimas"]], ["a", "b"])
        self.assertEqual(v["tarima"]["id"], "a", "«tarima» sigue siendo el primer módulo")
        self.assertEqual(v["tarimas"][1]["nombre"], "Módulo 2", "sin nombre: se numera")
        e["tarimas"][1]["id"] = "a"
        with self.assertRaisesRegex(EscenarioInvalido, "repetido"):
            validar(e)

    def test_show_viejo_con_una_tarima_pasa_a_modulo(self):
        e = ejemplo()
        v = validar(e)
        self.assertEqual(len(v["tarimas"]), 1)
        self.assertEqual(v["tarimas"][0]["ancho"], e["tarima"]["ancho"])
        e = ejemplo()
        e["tarimas"] = []
        self.assertEqual(validar(e)["tarimas"], [], "se puede quedar sin escenario")

    def test_al_aire_libre(self):
        e = ejemplo()
        e["lugar"]["paredes"] = False
        self.assertFalse(validar(e)["lugar"]["paredes"])


if __name__ == "__main__":
    unittest.main()
