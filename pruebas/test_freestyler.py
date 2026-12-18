"""Lector de perfiles de Freestyler (.fxt y paquetes .pff) y catálogo local (2026-12-18)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx import catalogo  # noqa: E402
from controldmx.importar import desde_freestyler, importar, leer_pff  # noqa: E402

# un .fxt real de PAR LED de 7 canales (estructura de Freestyler, recortado)
PAR = "\r\n".join(["JLPR", "Comments:", '""', "ParLED36_7ch", "7", " 0 ", " 0 ", "circa-7.gif",
                   "0", "0", "0", "0", "0", "0", "0", " 1 ", "2", "3", "4",
                   "Dimmer", "Red", "Green", "Blue", "Strobe", "Programa Aut.", "Vel. Programa",
                   "5", "190", "205", "228", "1", "", "Macros", " 0 "])
# láser con comentario de varias líneas y canales en otro idioma
LASER = "\r\n".join(["Big Dipper", "Comments:", '"Creado por alguien', "sin probar\"", "K800", "4", "3", "4",
                     "F01.gif", "2", "255", "0", "ATC003.bmp", "1", "1.bmp",
                     "Mode", "Pattern", "Horizontal", "Vertical", "", "Macros"])


class PruebasFreestyler(unittest.TestCase):
    def test_par_led(self):
        p = desde_freestyler(PAR)
        canales = p["modos"][0]["canales"]
        self.assertEqual((p["fabricante"], p["modelo"], p["tipo"]), ("JLPR", "ParLED36_7ch", "par"))
        self.assertEqual([c["atributo"] for c in canales],
                         ["intensidad", "color.rojo", "color.verde", "color.azul", "obturador",
                          "efecto.programa", "efecto.velocidad"])

    def test_laser_con_comentario_largo(self):
        p = desde_freestyler(LASER)
        self.assertEqual((p["modelo"], p["tipo"]), ("K800", "laser"))
        self.assertEqual([c["atributo"] for c in p["modos"][0]["canales"]],
                         ["laser.modo", "laser.patron", "posicion.pan", "posicion.tilt"])

    def test_paquete_pff(self):
        fxt = PAR.encode("cp1252")
        gif = b"GIF89a....."
        paquete = b"par.fxt\0" + str(len(fxt)).encode() + b"\0" + fxt + b"circa-7.gif\0" + str(len(gif)).encode() + b"\0" + gif
        nombre, texto = leer_pff(paquete)
        self.assertEqual(nombre, "par.fxt")
        self.assertEqual(importar("par.pff", paquete)["modelo"], "ParLED36_7ch")

    def test_no_es_freestyler(self):
        with self.assertRaises(ValueError):
            desde_freestyler("hola\nmundo")


class PruebasCatalogo(unittest.TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        (self.carpeta / "prueba").mkdir()
        perfil = desde_freestyler(PAR)
        (self.carpeta / "prueba" / "jlpr__parled-7ch.json").write_text(json.dumps(perfil), encoding="utf-8")
        indice = [{"id": "prueba/jlpr__parled-7ch", "origen": "prueba", "fabricante": "JLPR", "modelo": "ParLED36_7ch",
                   "tipo": "par", "canales": 7, "funciones": ["color.rojo", "intensidad", "obturador"], "archivo": "p.fxt"}]
        (self.carpeta / "indice.json").write_text(json.dumps(indice), encoding="utf-8")
        self.parche = mock.patch.object(catalogo, "RUTA_CATALOGO", self.carpeta)
        self.parche.start()
        catalogo._indice = None

    def tearDown(self):
        self.parche.stop()
        catalogo._indice = None
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_buscar_y_traer(self):
        r = catalogo.buscar_catalogo("jlpr rgb")
        self.assertEqual((r["total"], r["en_catalogo"]), (1, 1))
        self.assertEqual(catalogo.buscar_catalogo("chauvet")["total"], 0)
        self.assertEqual(catalogo.buscar_catalogo("", "laser")["total"], 0)
        perfil = catalogo.traer_del_catalogo("prueba/jlpr__parled-7ch")
        self.assertEqual(perfil["modelo"], "ParLED36_7ch")
        with self.assertRaises(ValueError):
            catalogo.traer_del_catalogo("../config")


if __name__ == "__main__":
    unittest.main()
