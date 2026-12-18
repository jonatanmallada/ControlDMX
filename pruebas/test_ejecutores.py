"""Pruebas de los ejecutores (acciones, looks, escenas) y de los efectos."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.ejecutores import EFECTOS_PRESET, Ejecutores, forma  # noqa: E402
from pruebas.test_programador_tempo import consola  # noqa: E402
from pruebas.test_escenas import L  # noqa: E402  (dónde empieza el láser en el show real)


class PruebasFormas(unittest.TestCase):
    def test_formas_basicas(self):
        self.assertAlmostEqual(forma("seno", 0.0), 0.0)
        self.assertAlmostEqual(forma("seno", 0.5), 1.0)
        self.assertEqual((forma("cuadrada", 0.2), forma("cuadrada", 0.7)), (1.0, 0.0))
        self.assertAlmostEqual(forma("triangulo", 0.5), 1.0)
        self.assertAlmostEqual(forma("sierra", 0.25), 0.25)


class PruebasEjecutores(unittest.TestCase):
    def setUp(self):
        self.c, self.m = consola()
        self.ej = self.c.ejecutores

    def test_flash_de_estrobo_solo_mientras_se_aprieta(self):
        self.ej.configurar(1, tipo="accion", modo="flash", datos={"accion": "estrobo"}, nombre="Estrobo")
        self.ej.presionar(1)
        s = self.m.salida()
        self.assertGreaterEqual(s[4], 200, "PAR 1 con estrobo rápido")
        self.assertEqual(s[0], 255, "a fondo")
        self.ej.soltar(1)
        self.assertEqual(self.m.salida()[4], 0)

    def test_toggle_y_fader_mezclan(self):
        self.ej.configurar(2, tipo="accion", modo="toggle", datos={"accion": "color", "color": "#0000ff"})
        self.ej.configurar(2, nivel=128)
        self.ej.presionar(2)
        s = self.m.salida()
        self.assertTrue(120 <= s[3] <= 135, "azul del PAR 1 a medio fader")
        self.ej.presionar(2)
        self.assertEqual(self.m.salida()[3], 0, "segundo toque apaga")

    def test_apagon_corta_tambien_el_laser(self):
        self.c.reproductor.fundido = 0
        self.c.reproductor.activar("Láser show")
        self.assertGreater(self.m.salida()[L], 192)          # manual (consola), probado con la luz
        self.ej.configurar(3, tipo="accion", datos={"accion": "apagon"})
        self.ej.presionar(3)
        s = self.m.salida()
        self.assertEqual((s[0], s[10], s[L]), (0, 0, 0))

    def test_look_capturado_del_programador(self):
        self.c.prog_color([1, 2], 255, 0, 0)
        import asyncio

        class Falso:
            async def send_str(self, _):
                pass
        asyncio.run(self.c.atender({"tipo": "ejecutor_capturar", "numero": 4}, Falso()))
        self.c.prog_limpiar()
        self.assertEqual(self.m.salida()[1], 0)
        self.ej.presionar(4)
        self.assertEqual((self.m.salida()[1], self.m.salida()[11]), (255, 255))

    def test_efecto_persecucion_reparte_entre_luces(self):
        datos = dict(EFECTOS_PRESET["Persecución"])
        datos["luces"] = [1, 2]
        self.ej.configurar(5, tipo="efecto", modo="toggle", datos=datos)
        self.ej.presionar(5)
        prendidos = set()
        for i in range(8):
            self.c.reproductor._golpe_base = i * 0.25
            self.c.reproductor._t_base = __import__("time").monotonic()
            s = self.m.salida()
            prendidos.add((s[0] > 128, s[10] > 128))
        self.assertIn((True, False), prendidos)
        self.assertIn((False, True), prendidos)

    def test_efecto_circulo_mueve_las_cabezas_no_el_laser(self):
        self.ej.configurar(6, tipo="efecto", modo="toggle", datos=EFECTOS_PRESET["Círculo"])
        self.ej.presionar(6)
        pans = set()
        for i in range(6):
            self.c.reproductor._golpe_base = i * 0.7
            self.c.reproductor._t_base = __import__("time").monotonic()
            s = self.m.salida()
            pans.add(s[20])
            self.assertEqual(s[L + 4], 0, "el pan del láser no se toca")
        self.assertGreater(len(pans), 3)

    def test_vacio_no_hace_nada(self):
        self.ej.presionar(8)
        # nada encendido: sólo el reposo (el láser K800 no se apaga por DMX: haz al mínimo)
        self.assertEqual(self.m.salida(), self.m.trama_reposo()[:512])

    def test_mapa_midi_se_guarda_limpio(self):
        import asyncio
        import json

        class Falso:
            async def send_str(self, _):
                pass
        mapa = [{"tipo": "cc", "canal": 0, "numero": 48, "destino": "ejecutor_nivel:1"},
                {"tipo": "raro", "canal": 0, "numero": 1, "destino": "x"},
                {"tipo": "nota", "canal": 99, "numero": 300, "destino": "blackout"}]
        asyncio.run(self.c.atender({"tipo": "midi_guardar", "mapa": mapa, "plantilla": "apc-mk2"}, Falso()))
        guardado = json.loads(self.c.ruta_show.read_text(encoding="utf-8"))["midi"]
        self.assertEqual(len(guardado["mapa"]), 2, "el tipo desconocido se descarta")
        self.assertEqual((guardado["mapa"][1]["canal"], guardado["mapa"][1]["numero"]), (15, 127))
        self.assertEqual(guardado["plantilla"], "apc-mk2")

    def test_guardar_y_cargar(self):
        self.ej.configurar(1, tipo="accion", datos={"accion": "blanco"}, nombre="Blanco")
        otro = Ejecutores(lambda: [], lambda: 0.0)
        otro.cargar(self.ej.a_lista())
        self.assertEqual((otro.lista[0].nombre, otro.lista[0].datos["accion"]), ("Blanco", "blanco"))


if __name__ == "__main__":
    unittest.main()
