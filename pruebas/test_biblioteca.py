"""Pruebas de la biblioteca de equipos."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import PerfilInvalido, cargar_biblioteca, leer_perfil  # noqa: E402


class PruebasBiblioteca(unittest.TestCase):
    def test_carga_toda_la_biblioteca(self):
        perfiles = cargar_biblioteca()
        self.assertIn("onica/proton-18-led-rgb", perfiles)

    def test_onica_proton_segun_el_manual(self):
        p = cargar_biblioteca()["onica/proton-18-led-rgb"]
        modo = p.modo("7 canales")
        self.assertEqual(modo.cantidad, 7)
        self.assertEqual([c.atributo for c in modo.canales],
                         ["intensidad", "color.rojo", "color.verde", "color.azul",
                          "obturador", "efecto.programa", "efecto.velocidad"])
        estrobo = modo.canal("obturador")
        self.assertEqual(estrobo.rango_de(3).tipo, "abierto")
        self.assertEqual(estrobo.rango_de(4).tipo, "estrobo")
        programa = modo.canal("efecto.programa")
        self.assertEqual(programa.rango_de(49).tipo, "ninguno")
        self.assertEqual(programa.rango_de(200).nombre, "Ritmo por sonido")
        self.assertEqual(p.fisico["apertura_grados"], 25)

    def test_laser_k800_segun_el_manual(self):
        p = cargar_biblioteca()["generico/laser-k800"]
        modo = p.modo("10 canales")
        self.assertEqual(modo.cantidad, 10)
        laser = modo.canal("laser.modo")
        # modo «10 canales» = funciones, nombres y tramos del manual (en español) en los canales
        # donde están en la luz real (probado 2026-12-18; usuario: «el nueve es el zoom»)
        self.assertEqual([c.nombre for c in modo.canales],
                         ["1- Modo de control", "2- Sin función", "3- Figura", "4- Estrobo", "5- Movimiento horizontal",
                          "6- Sin función", "7- Movimiento vertical", "8- Color", "9- Tamaño (zoom)", "10- Color"])
        self.assertEqual([c.atributo for c in modo.canales],
                         ["laser.modo", "otro", "laser.patron", "obturador", "posicion.pan",
                          "otro", "posicion.tilt", "otro", "haz.zoom", "laser.dibujo"])
        self.assertEqual(laser.rango_de(0).nombre, "Apaga el diodo del láser")
        self.assertEqual(laser.rango_de(210).nombre, "Modo manual")
        self.assertEqual(modo.canal("posicion.pan").rango_de(221).tipo, "programa")
        self.assertEqual(modo.canal("haz.zoom").rango_de(50).nombre, "Tamaño manual")
        self.assertIs(p.fisico["apaga_por_dmx"], False)       # probado: no se apaga por DMX (aviso en pantalla)
        impreso = p.modo("10 canales (tabla del manual impreso)")
        self.assertEqual(impreso.canal("control").nombre, "9- Reinicio")

    def test_doble_cabeza_dos_modos_y_celdas(self):
        p = cargar_biblioteca()["generico/doble-cabeza-laser"]
        m15, m22 = p.modo("15 canales"), p.modo("22 canales")
        self.assertEqual((m15.cantidad, m22.cantidad), (15, 22))
        self.assertEqual(m15.canal("posicion.tilt", "Cabeza 2").n, 3)
        self.assertEqual(m22.canal("color.rojo", "Cabeza 2").n, 14)
        self.assertEqual(m22.canal("laser.modo", "Cabeza 2").n, 18)
        self.assertEqual(m22.canal("obturador", "Tira dorada 2").rango_de(250).tipo, "abierto")
        self.assertEqual(m22.celdas, ("Cabeza 1", "Cabeza 2", "Tira dorada 1", "Tira dorada 2"))
        self.assertEqual(m15.canal("control").rango_de(250).tipo, "reinicio")

    def _perfil(self, modos):
        dato = {"fabricante": "X", "modelo": "Y", "tipo": "par", "modos": modos}
        d = Path(tempfile.mkdtemp())
        ruta = d / "y.json"
        ruta.write_text(json.dumps(dato), encoding="utf-8")
        return ruta

    def test_rechaza_canales_salteados(self):
        ruta = self._perfil([{"nombre": "2", "canales": [
            {"n": 1, "atributo": "intensidad"}, {"n": 3, "atributo": "color.rojo"}]}])
        with self.assertRaises(PerfilInvalido):
            leer_perfil(ruta)

    def test_rechaza_atributo_desconocido(self):
        ruta = self._perfil([{"nombre": "1", "canales": [{"n": 1, "atributo": "brillo"}]}])
        with self.assertRaisesRegex(PerfilInvalido, "brillo"):
            leer_perfil(ruta)

    def test_rechaza_rangos_que_se_pisan(self):
        ruta = self._perfil([{"nombre": "1", "canales": [{"n": 1, "atributo": "obturador", "rangos": [
            {"desde": 0, "hasta": 10, "nombre": "a"}, {"desde": 10, "hasta": 255, "nombre": "b"}]}]}])
        with self.assertRaisesRegex(PerfilInvalido, "se pisan"):
            leer_perfil(ruta)

    def _estrobo(self, hz):
        return self._perfil([{"nombre": "1", "canales": [{"n": 1, "atributo": "obturador", "rangos": [
            {"desde": 0, "hasta": 9, "nombre": "abierto", "tipo": "abierto"},
            {"desde": 10, "hasta": 255, "nombre": "estrobo", "tipo": "estrobo", "hz": hz}]}]}])

    def test_velocidad_medida_del_estrobo(self):
        p = leer_perfil(self._estrobo([[255, 18.5], [10, 1.2], [128, 6]]))
        r = p.modos[0].canal("obturador").rango_de(100)
        self.assertEqual(r.hz, ((10, 1.2), (128, 6.0), (255, 18.5)), "ordenados por valor")
        self.assertEqual(p.modos[0].canal("obturador").rango_de(0).hz, ())

    def test_velocidad_medida_fuera_del_tramo(self):
        with self.assertRaisesRegex(PerfilInvalido, "fuera del tramo"):
            leer_perfil(self._estrobo([[5, 2]]))
        with self.assertRaisesRegex(PerfilInvalido, "0 a 60"):
            leer_perfil(self._estrobo([[20, 0]]))

    def test_patch_manda_la_velocidad_al_3d(self):
        from controldmx.patch import Equipo, Patch
        perfiles = {"x/y": leer_perfil(self._estrobo([[10, 1], [255, 20]]), "x/y")}
        patch = Patch(perfiles, [Equipo(1, "Luz", "x/y", "1", 1)])
        rangos = patch.resumen()[0]["rangos"][0]
        self.assertNotIn("hz", rangos[0])
        self.assertEqual(rangos[1]["hz"], [[10, 1.0], [255, 20.0]])

    def test_estrobo_medible_en_laser_y_double_face(self):
        b = cargar_biblioteca()
        self.assertEqual(b["generico/laser-k800"].modo("10 canales").canal("obturador").rango_de(30).tipo, "estrobo")
        self.assertEqual(b["generico/laser-k800"].modo("10 canales").canal("obturador").rango_de(255).tipo, "estrobo")
        df = b["generico/double-face"]
        self.assertEqual(df.modos[0].canal("obturador").rango_de(200).tipo, "estrobo")


if __name__ == "__main__":
    unittest.main()
