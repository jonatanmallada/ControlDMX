"""Estructuras nuevas de truss y objetos del salón (pedido 2026-12-18)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.escenario import (TIPOS_OBJETO, EscenarioInvalido, aplicar_escenografia,  # noqa: E402
                                  ejemplo, escenografias_base, punto_montaje, validar)
from controldmx.grupos import posiciones_x  # noqa: E402


def con_soporte(**s):
    e = ejemplo()
    e["soportes"].append({"id": "n", "nombre": "Nueva", "x": 0, "z": 0, "altura": 3, **s})
    return e


class PruebasEstructurasNuevas(unittest.TestCase):
    def test_truss_recto_colgado_o_con_patas(self):
        v = validar(con_soporte(tipo="truss", barra=8, posiciones=4))
        s = v["soportes"][-1]
        self.assertEqual((s["tipo"], s["barra"], s["posiciones"], s["patas"]), ("truss", 8.0, 4, False))
        self.assertEqual([punto_montaje(s, p)[0] for p in range(1, 5)], [-3.0, -1.0, 1.0, 3.0])
        self.assertTrue(validar(con_soporte(tipo="truss", barra=8, patas=True))["soportes"][-1]["patas"])

    def test_truss_en_l(self):
        s = validar(con_soporte(tipo="truss_l", barra=4, brazo=2, posiciones=6))["soportes"][-1]
        self.assertEqual(s["brazo"], 2.0)
        # 6 m de recorrido, una luz por metro: cuatro en el tramo principal, dos en el brazo
        puntos = [punto_montaje(s, p) for p in range(1, 7)]
        self.assertEqual([p[2] for p in puntos], [0, 0, 0, 0, -90, -90])
        self.assertEqual(puntos[0][:2], (-1.5, 0.0))
        self.assertEqual(puntos[-1][:2], (2.0, 1.5), "el brazo sale hacia el público desde la punta derecha")

    def test_aro_mira_afuera_o_adentro(self):
        s = validar(con_soporte(tipo="aro", barra=4, posiciones=4))["soportes"][-1]
        self.assertEqual(s["mirar"], "afuera")
        x, z, giro = punto_montaje(s, 3)            # la del frente
        self.assertAlmostEqual(x, 1.414, places=2)
        self.assertAlmostEqual(z, 1.414, places=2)
        self.assertEqual(giro, 45.0)
        s["mirar"] = "adentro"
        self.assertEqual(punto_montaje(s, 3)[2], -135.0)
        with self.assertRaisesRegex(EscenarioInvalido, "miran"):
            validar(con_soporte(tipo="aro", barra=4, mirar="arriba"))

    def test_semiaro_de_izquierda_a_derecha_por_adelante(self):
        s = validar(con_soporte(tipo="semiaro", barra=6, posiciones=3))["soportes"][-1]
        xs = [punto_montaje(s, p)[0] for p in (1, 2, 3)]
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(punto_montaje(s, 2), (0.0, 3.0, 0.0))

    def test_techo_frente_y_costados(self):
        s = validar(con_soporte(tipo="techo", barra=6, brazo=3, posiciones=4))["soportes"][-1]
        giros = [punto_montaje(s, p)[2] for p in range(1, 5)]
        self.assertEqual(giros, [90.0, 0.0, 0.0, -90.0])
        self.assertTrue(all(abs(punto_montaje(s, p)[1]) <= 1.5 for p in range(1, 5)))

    def test_montaje_en_estructura_nueva(self):
        e = con_soporte(tipo="aro", barra=4, posiciones=8, mirar="adentro")
        e["montajes"]["1"] = {"soporte": "n", "posicion": 5, "lado": "inferior", "giro": 0, "inclinacion": 30}
        m = validar(e)["montajes"]["1"]
        self.assertEqual((m["altura"], m["lado"]), (3.0, "inferior"))
        self.assertIn("desplazamiento_z", m)
        self.assertIn("giro_posicion", m)
        # el orden izquierda → derecha usa también el corrimiento hacia el público
        e2 = validar(e)
        e2["soportes"][-1]["giro"] = 90
        self.assertAlmostEqual(posiciones_x(e2)["1"], m["desplazamiento_z"], places=3)

    def test_las_de_antes_no_cambian(self):
        m = validar(ejemplo())["montajes"]["1"]
        self.assertEqual((m["desplazamiento"], m["desplazamiento_z"], m["giro_posicion"]), (-0.75, 0.0, 0.0))

    def test_limites(self):
        with self.assertRaises(EscenarioInvalido):
            validar(con_soporte(tipo="truss", barra=0.5))          # un truss necesita largo
        with self.assertRaises(EscenarioInvalido):
            validar(con_soporte(tipo="aro", barra=20))

    def test_escenografias_nuevas_validan(self):
        for nombre, base in escenografias_base().items():
            with self.subTest(nombre):
                validar(base)


class PruebasObjetos(unittest.TestCase):
    def test_todos_los_tipos(self):
        e = ejemplo()
        e["objetos"] = [{"id": f"o{i}", "tipo": t, "x": 1, "z": 2, "giro": 30} for i, t in enumerate(TIPOS_OBJETO)]
        v = validar(e)["objetos"]
        self.assertEqual([o["tipo"] for o in v], list(TIPOS_OBJETO))
        self.assertEqual((v[0]["escala"], v[0]["giro"], v[0]["nombre"]), (1.0, 30.0, "Objeto 1"))
        pista = next(o for o in v if o["tipo"] == "pista")
        self.assertEqual(pista["patron"], "salida")
        self.assertEqual(next(o for o in v if o["tipo"] == "publico")["cantidad"], 20)

    def test_sin_objetos_queda_lista_vacia(self):
        self.assertEqual(validar(ejemplo())["objetos"], [])

    def test_rechaza(self):
        casos = [{"id": "a", "tipo": "nave"}, {"id": "a", "tipo": "mesa", "x": 99},
                 {"id": "a", "tipo": "mesa", "escala": 10}, {"id": "a", "tipo": "pista", "patron": "loco"},
                 {"id": "t", "tipo": "mesa"}]                   # «t» es el id del trípode
        for o in casos:
            with self.subTest(o):
                e = ejemplo()
                e["objetos"] = [o]
                with self.assertRaises(EscenarioInvalido):
                    validar(e)
        e = ejemplo()
        e["objetos"] = [{"id": "a", "tipo": "mesa"}, {"id": "a", "tipo": "sub"}]
        with self.assertRaisesRegex(EscenarioInvalido, "repetido"):
            validar(e)

    def test_la_escenografia_de_fabrica_conserva_los_objetos(self):
        actual = validar({**ejemplo(), "objetos": [{"id": "dj", "tipo": "cabina_dj", "x": 0, "z": 0}]})
        nuevo = aplicar_escenografia(actual, escenografias_base()["Pórtico de truss"])
        self.assertEqual([o["id"] for o in nuevo["objetos"]], ["dj"])


if __name__ == "__main__":
    unittest.main()
