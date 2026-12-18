"""Pruebas del programador por luz y del reloj de tiempos (BPM automático)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo, validar  # noqa: E402
from controldmx.escenas import Reproductor  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def consola():
    carpeta = Path(tempfile.mkdtemp())
    ruta = carpeta / "show.json"
    shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
    show = json.loads(ruta.read_text(encoding="utf-8"))
    patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
    show["escenario"] = validar(show.get("escenario") or ejemplo())
    show.pop("escenas", None)
    motor = Motor()
    return Consola(motor, SalidaNula(), patch, ruta, show), motor


class PruebasProgramador(unittest.TestCase):
    def test_color_en_un_par_manda_sobre_faders(self):
        c, m = consola()
        m.poner_canal(2, 10)                       # fader del rojo del PAR 1
        c.prog_color([1], 255, 0, 128)
        s = m.salida()
        self.assertEqual((s[0], s[1], s[2], s[3]), (255, 255, 0, 128), "intensidad a fondo + color")
        self.assertEqual(s[10], 0, "el PAR 2 no se toca")

    def test_color_con_blanco_usa_el_led_blanco(self):
        c, m = consola()
        c.prog_color([3], 255, 255, 255)           # doble cabeza RGBW
        s = m.salida()
        self.assertEqual((s[26], s[27], s[28], s[29]), (0, 0, 0, 255), "blanco puro → LED blanco")
        self.assertEqual((s[33], s[34], s[35], s[36]), (0, 0, 0, 255), "las dos cabezas")

    def test_posicion_y_limpiar(self):
        c, m = consola()
        c.prog_poner([3], "posicion.pan", 200)
        c.prog_poner([3], "posicion.tilt", 50)
        s = m.salida()
        self.assertEqual((s[20], s[21], s[22]), (200, 50, 50))
        c.prog_limpiar([3])
        self.assertEqual(m.salida()[20], 0)

    def test_programador_manda_sobre_la_escena(self):
        c, m = consola()
        c.reproductor.fundido = 0
        c.reproductor.activar("Velas")
        c.prog_color([2], 0, 0, 255)
        s = m.salida()
        self.assertEqual((s[11], s[13]), (0, 255), "PAR 2 azul aunque la escena sea roja")
        self.assertGreater(s[1], 100, "PAR 1 sigue con la escena")


class PruebasRelojDeTiempos(unittest.TestCase):
    def test_cambiar_bpm_no_hace_saltar_el_tiempo(self):
        reloj = Reloj()
        r = Reproductor(lambda: [], reloj=reloj)
        reloj.t = 10.0
        antes = r.golpe_en(reloj.t)                 # 20 tiempos a 120 BPM
        r.bpm = 90
        self.assertAlmostEqual(r.golpe_en(reloj.t), antes)
        reloj.t = 12.0
        self.assertAlmostEqual(r.golpe_en(reloj.t), antes + 3.0, places=5)

    def test_sincronizar_alinea_la_fase(self):
        reloj = Reloj()
        r = Reproductor(lambda: [], reloj=reloj)
        r.bpm = 128
        golpe_real = 0.137                          # la música tiene sus golpes corridos 0,137 s
        for i in range(12):
            reloj.t = 3.0 + i * 0.5
            periodo = 60 / 128
            desde = (reloj.t - golpe_real) % periodo
            r.sincronizar(128, desde, 0.9)
        reloj.t = golpe_real + 40 * (60 / 128)      # en un golpe real…
        fase = r.golpe_en(reloj.t) % 1.0
        self.assertTrue(fase < 0.05 or fase > 0.95, f"…el reloj marca un tiempo entero (fase {fase:.2f})")

    def test_tap_apaga_el_automatico(self):
        c, _ = consola()
        c.reproductor.bpm_auto = True
        import asyncio

        class Falso:
            async def send_str(self, _):
                pass
        asyncio.run(c.atender({"tipo": "tempo_tap"}, Falso()))
        self.assertFalse(c.reproductor.bpm_auto)


if __name__ == "__main__":
    unittest.main()
