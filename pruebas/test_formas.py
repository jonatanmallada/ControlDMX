"""Forma de cada equipo en el 3D (controldmx/formas.py), su validación en la biblioteca, la
deducción al importar, «Un solo punto» con la cabeza clásica y el montaje en el piso."""

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.apuntar import apuntar, direccion_haz, distancia_a_haz, forma_de, pose  # noqa: E402
from controldmx.biblioteca import PerfilInvalido, cargar_biblioteca, leer_perfil  # noqa: E402
from controldmx.escenario import EscenarioInvalido, validar  # noqa: E402
from controldmx.formas import FORMAS, completar_forma, deducir_forma  # noqa: E402
from controldmx.importar import desde_freestyler, desde_ofl, desde_qlc  # noqa: E402
from controldmx.patch import Patch  # noqa: E402


def perfil(tipo, modelo, atributos, fisico=None, celdas=None):
    canales = [{"n": i + 1, "atributo": a, "nombre": a, **({"celda": celdas[i]} if celdas else {})}
               for i, a in enumerate(atributos)]
    return {"fabricante": "X", "modelo": modelo, "tipo": tipo, "fisico": fisico or {},
            "modos": [{"nombre": "m", "canales": canales}]}


PT = ["posicion.pan", "posicion.tilt", "intensidad"]


class Deduccion(unittest.TestCase):
    def test_la_del_perfil_manda(self):
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Algo", PT + ["haz.gobo"], {"forma": "wash"})), "wash")

    def test_cabezas_por_canales(self):
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Mover 1", PT + ["haz.gobo", "haz.zoom"])), "spot")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Mover 2", PT + ["haz.zoom", "color.rojo"])), "wash")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Mover 3", PT + ["haz.prisma"])), "beam")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Mover 4", PT)), "spot")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Mover 5", PT, {"apertura_grados": 3})), "beam")

    def test_cabezas_por_nombre(self):
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Sharpy Beam 230", PT + ["haz.gobo"])), "beam")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Quantum Wash", PT + ["haz.gobo"])), "wash")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Robo Scanner 250", PT)), "escaner")
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Follow spot 1200", PT)), "seguidor")

    def test_doble_cabeza_sin_forma(self):
        # perfil del show del usuario sin «forma»: el nombre del perfil o las celdas lo delatan
        sin = perfil("cabeza_movil", "Doble cabeza con láser", ["posicion.pan"])
        self.assertEqual(deducir_forma(sin, "generico/doble-cabeza-laser"), "doble_cabeza")
        celdas = perfil("cabeza_movil", "Mover", ["posicion.pan", "posicion.tilt", "posicion.tilt"],
                        celdas=["", "Cabeza 1", "Cabeza 2"])
        self.assertEqual(deducir_forma(celdas), "doble_cabeza")
        cara = perfil("cabeza_movil", "Mover", ["posicion.pan", "intensidad", "intensidad"], celdas=["", "Cara 1", "Cara 2"])
        self.assertEqual(deducir_forma(cara), "doble_cara")

    def test_otros_por_nombre(self):
        casos = {"Mirror Ball Motor": "bola_espejada", "Derby-X": "derby", "Fusion FX Moon Flower": "moonflower",
                 "Hyper Gem": "derby", "Atomic 3000 Strobe": "estrobo", "Fog Fury Jett": "humo",
                 "Radiance Hazer": "hazer", "Bubble Machine": "burbujas", "Sparkular cold spark": "chispas",
                 "Molefay 9": "blinder", "Eco Bar UV": "uv", "PinSpot": "lampara", "Switch pack": "lampara"}
        for modelo, forma in casos.items():
            with self.subTest(modelo):
                self.assertEqual(deducir_forma(perfil("otro", modelo, ["efecto.velocidad"])), forma)

    def test_otros_por_canales(self):
        self.assertEqual(deducir_forma(perfil("otro", "Cosa", ["humo.salida"])), "humo")
        self.assertEqual(deducir_forma(perfil("otro", "Cosa", ["intensidad"])), "lampara")
        self.assertEqual(deducir_forma(perfil("otro", "Cosa", ["intensidad", "obturador"])), "estrobo")
        self.assertEqual(deducir_forma(perfil("otro", "Cosa", ["color.uv"])), "uv")
        self.assertEqual(deducir_forma(perfil("otro", "Cosa", ["posicion.pan", "posicion.tilt"])), "escaner")
        self.assertEqual(deducir_forma(perfil("otro", "Cosa", ["haz.gobo", "efecto.programa"])), "efecto")
        self.assertEqual(deducir_forma(perfil("estrobo", "Cosa", ["intensidad"])), "estrobo")
        self.assertEqual(deducir_forma(perfil("humo", "Cosa", ["humo.salida"])), "humo")

    def test_tipos_con_dibujo_propio_sin_forma(self):
        for tipo in ("par", "barra", "laser"):
            self.assertEqual(deducir_forma(perfil(tipo, "Strobe Fog", ["intensidad"])), "")

    def test_una_cabeza_no_se_vuelve_estrobo_por_el_nombre(self):
        self.assertEqual(deducir_forma(perfil("cabeza_movil", "Beam Strobe 7R", PT)), "beam")

    def test_completar_no_pisa(self):
        p = completar_forma(perfil("cabeza_movil", "Wash", PT, {"forma": "spot"}))
        self.assertEqual(p["fisico"]["forma"], "spot")
        self.assertEqual(completar_forma(perfil("cabeza_movil", "Wash", PT))["fisico"]["forma"], "wash")
        self.assertNotIn("forma", completar_forma(perfil("par", "PAR", ["intensidad"]))["fisico"])


class Validacion(unittest.TestCase):
    def guardar(self, dato):
        tmp = Path(tempfile.mkdtemp()) / "p.json"
        tmp.write_text(json.dumps(dato), encoding="utf-8")
        return tmp

    def test_formas_validas(self):
        for forma in FORMAS:
            leer_perfil(self.guardar(perfil("otro", "X", ["intensidad"], {"forma": forma})))

    def test_forma_desconocida(self):
        with self.assertRaisesRegex(PerfilInvalido, "forma"):
            leer_perfil(self.guardar(perfil("otro", "X", ["intensidad"], {"forma": "platillo"})))

    def test_biblioteca_completa(self):
        b = cargar_biblioteca()
        self.assertEqual(b["generico/doble-cabeza-laser"].fisico["forma"], "doble_cabeza")
        for clave, forma in (("generico/cabeza-spot", "spot"), ("generico/cabeza-wash", "wash"),
                             ("generico/cabeza-beam", "beam"), ("generico/estrobo-led", "estrobo"),
                             ("generico/escaner", "escaner"), ("generico/derby", "derby"),
                             ("generico/bola-espejada", "bola_espejada"), ("generico/blinder-4", "blinder"),
                             ("generico/chispero-frio", "chispas")):
            self.assertEqual(b[clave].fisico["forma"], forma, clave)

    def test_el_patch_manda_la_forma(self):
        b = cargar_biblioteca()
        patch = Patch(b, [])
        from controldmx.patch import Equipo
        patch.agregar(Equipo(1, "Doble", "generico/doble-cabeza-laser", "22 canales", 1))
        patch.agregar(Equipo(2, "Humo", "generico/humo-1-canal", "1 canal", 30))
        filas = {f["numero"]: f for f in patch.resumen()}
        self.assertEqual(filas[1]["forma"], "doble_cabeza")
        self.assertEqual(filas[2]["forma"], "humo")


class Importar(unittest.TestCase):
    def test_qlc_scanner_y_ofl_categoria(self):
        xml = """<FixtureDefinition><Manufacturer>M</Manufacturer><Model>Uno</Model><Type>Scanner</Type>
          <Channel Name="Pan" Preset="PositionPan"/><Channel Name="Tilt" Preset="PositionTilt"/>
          <Mode Name="2ch"><Channel Number="0">Pan</Channel><Channel Number="1">Tilt</Channel></Mode></FixtureDefinition>"""
        self.assertEqual(desde_qlc(xml)["fisico"]["forma"], "escaner")
        ofl = {"name": "Mover", "categories": ["Moving Head"], "availableChannels": {
            "Pan": {"capability": {"type": "Pan"}}, "Zoom": {"capability": {"type": "Zoom"}}},
            "modes": [{"name": "2ch", "channels": ["Pan", "Zoom"]}]}
        self.assertEqual(desde_ofl(json.dumps(ofl))["fisico"]["forma"], "wash")
        ofl = {"name": "Haze 1", "categories": ["Hazer"], "availableChannels": {"Out": {"capability": {"type": "Intensity"}}},
               "modes": [{"name": "1ch", "channels": ["Out"]}]}
        self.assertEqual(desde_ofl(json.dumps(ofl))["fisico"]["forma"], "hazer")

    def test_freestyler(self):
        texto = "\n".join(["Acme", "Comments:", '""', "Gobo Spot 250", "6", "1", "2", "img.bmp", "0",
                           "Pan", "Tilt", "Dimmer", "Shutter", "Gobo", "Prism rotation"])
        p = desde_freestyler(texto)
        self.assertEqual(p["tipo"], "cabeza_movil")
        self.assertEqual(p["fisico"]["forma"], "spot")
        self.assertEqual(p["modos"][0]["canales"][5]["atributo"], "haz.prisma_giro")


# ----------------------------------------------- «Un solo punto» y uplight

def cabeza(numero, forma, pan=540, tilt=270):
    return {"numero": numero, "nombre": f"Cabeza {numero}", "tipo": "cabeza_movil", "perfil": f"generico/{forma}",
            "forma": forma, "fisico": {"pan_grados": pan, "tilt_grados": tilt},
            "canales": [{"atributo": "posicion.pan", "celda": ""}, {"atributo": "posicion.tilt", "celda": ""}]}


class ApuntarClasica(unittest.TestCase):
    def esc(self, montaje):
        return validar({"lugar": {"ancho": 14, "fondo": 12, "alto": 6}, "tarimas": [],
                        "soportes": [{"id": "p", "tipo": "portico", "x": 0, "z": -3, "altura": 3.2, "barra": 6,
                                      "posiciones": 6, "giro": 10}],
                        "montajes": {"1": {"soporte": "p", **montaje}}})

    def test_spot_wash_beam_pegan_en_el_punto(self):
        for forma in ("spot", "wash", "beam"):
            for montaje in ({"posicion": 2}, {"posicion": 3, "lado": "inferior", "inclinacion": 20},
                            {"posicion": 5, "lado": "piso", "invertir_pan": True}):
                esc = self.esc(montaje)
                e = cabeza(1, forma)
                for punto in ((0.0, 0.0, 2.0), (-4.0, 0.0, 2.0), (2.0, 4.5, -3.0)):
                    with self.subTest(forma=forma, montaje=montaje, punto=punto):
                        r = apuntar([e], esc, [1], punto)
                        self.assertIn(1, r["valores"], r["avisos"])
                        d = distancia_a_haz(punto, *direccion_haz(esc, e, r["valores"][1]))
                        self.assertLess(d, 0.12)

    def test_tilt_128_al_techo(self):
        esc = self.esc({"posicion": 2})
        o, d = direccion_haz(esc, cabeza(1, "spot"), {"posicion.pan|*": 127.5, "posicion.tilt|*": 127.5})
        self.assertAlmostEqual(d[1], 1.0, places=3)

    def test_escaner_y_efectos_avisan(self):
        e = cabeza(1, "escaner")
        r = apuntar([e], self.esc({"posicion": 2}), [1], (0.0, 0.0, 0.0))
        self.assertEqual(r["valores"], {})
        self.assertTrue(r["avisos"])

    def test_forma_de_sin_forma(self):
        e = cabeza(1, "spot")
        del e["forma"]
        e["perfil"] = "generico/doble-cabeza-laser"
        self.assertEqual(forma_de(e), "doble_cabeza")


class Uplight(unittest.TestCase):
    def test_en_el_piso_delante_de_la_posicion(self):
        esc = validar({"lugar": {"ancho": 14, "fondo": 12, "alto": 6},
                       "tarimas": [{"id": "t", "ancho": 6.5, "fondo": 2, "alto": 0.5, "x": 0, "z": -2.6}],
                       "soportes": [{"id": "p", "tipo": "portico", "x": 0, "z": -3, "altura": 3.2, "barra": 6, "posiciones": 6}],
                       "montajes": {"1": {"soporte": "p", "posicion": 1, "lado": "piso"},
                                    "2": {"soporte": "p", "posicion": 1, "lado": "superior"}}})
        (x, y, z), rot = pose(esc, 1)
        self.assertAlmostEqual(x, -2.5)
        self.assertAlmostEqual(z, -2.4)
        self.assertAlmostEqual(y, 0.5)                 # parada sobre el módulo de escenario
        self.assertAlmostEqual(rot[1][1], 1.0)         # de pie

    def test_lado_desconocido(self):
        with self.assertRaisesRegex(EscenarioInvalido, "piso"):
            validar({"lugar": {"ancho": 10, "fondo": 10, "alto": 5},
                     "soportes": [{"id": "p", "x": 0, "z": 0, "altura": 2, "barra": 1, "posiciones": 2}],
                     "montajes": {"1": {"soporte": "p", "posicion": 1, "lado": "techo"}}})


if __name__ == "__main__":
    unittest.main()
