"""Pruebas de las herramientas de calibración (2026-12-18): curva del dimmer en la barra
de Intensidad del programador, foto/restauración del programador que usan los asistentes
de Biblioteca (balance de blanco, medir velocidad) y pan/tilt de 16 bits con canal fino."""

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx import luz  # noqa: E402
from controldmx.biblioteca import RUTA_BIBLIOTECA, PerfilInvalido, cargar_biblioteca, leer_perfil  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import Equipo, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402

BIB = cargar_biblioteca()

CABEZA_16 = {
    "fabricante": "Prueba", "modelo": "Cabeza 16 bits", "tipo": "cabeza_movil",
    "modos": [{"nombre": "6 canales", "canales": [
        {"n": 1, "atributo": "posicion.pan", "nombre": "Pan"},
        {"n": 2, "atributo": "posicion.pan_fino", "nombre": "Pan fino"},
        {"n": 3, "atributo": "posicion.tilt", "nombre": "Tilt"},
        {"n": 4, "atributo": "posicion.tilt_fino", "nombre": "Tilt fino"},
        {"n": 5, "atributo": "intensidad", "nombre": "Intensidad"},
        {"n": 6, "atributo": "color.blanco", "nombre": "Blanco"}]}],
}


def perfil_de(dato: dict, clave: str):
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "p.json"
        ruta.write_text(json.dumps(dato, ensure_ascii=False), encoding="utf-8")
        return leer_perfil(ruta, clave)


def proton_suave():
    """El Proton con la curva del dimmer en «cuadratica» (para la prueba)."""
    dato = json.loads((RUTA_BIBLIOTECA / "onica" / "proton-18-led-rgb.json").read_text(encoding="utf-8"))
    dato["fisico"]["curva_dimmer"] = "cuadratica"
    return perfil_de(dato, "prueba/proton-suave")


def consola(filas, extra=None):
    perfiles = {**BIB, **(extra or {})}
    patch = Patch(perfiles, [Equipo(*f) for f in filas])
    motor = Motor()
    return Consola(motor, SalidaNula(), patch, None, {"nombre": "prueba", "version": 1}), motor


class Pantalla:
    def __init__(self):
        self.recibido = []

    async def send_str(self, texto):
        self.recibido.append(json.loads(texto))


class CurvaEnElProgramador(unittest.TestCase):
    def test_inversa_de_la_curva(self):
        suave = {"curva_dimmer": "cuadratica"}
        self.assertEqual(luz.dmx_de_nivel(0.5, suave), 64)
        self.assertAlmostEqual(luz.nivel_de_dmx(64, suave), 0.5, places=2)
        self.assertEqual(luz.dmx_de_nivel(0.5, {}), 128)
        self.assertAlmostEqual(luz.nivel_de_dmx(128, None), 128 / 255)

    def test_barra_de_intensidad_respeta_la_curva(self):
        c, m = consola([(1, "Proton", "prueba/proton-suave", "7 canales", 1),
                        (2, "Proton lineal", "onica/proton-18-led-rgb", "7 canales", 11)],
                       {"prueba/proton-suave": proton_suave()})
        c.prog_nivel([1, 2], 0.5)
        s = m.salida()
        self.assertEqual(s[0], 64, "curva suave: 50 % → 64")
        self.assertEqual(s[10], 128, "lineal: 50 % → 128")
        # en el programador queda el valor DMX (lo que graban paletas y looks)
        self.assertEqual(c.programador[1]["intensidad|*"], 64)

    def test_dimmer_virtual_guarda_el_nivel(self):
        c, m = consola([(1, "RGB", "generico/par-led-rgb", "3 canales", 1)])
        c.prog_color([1], 255, 255, 255)
        c.prog_nivel([1], 0.5)
        self.assertEqual(c.programador[1]["intensidad|*"], 128)
        self.assertEqual(m.salida()[0], 128, "lineal: los colores a la mitad")

    def test_mensaje_prog_nivel(self):
        c, m = consola([(1, "Proton", "onica/proton-18-led-rgb", "7 canales", 1)])
        asyncio.run(c.atender({"tipo": "prog_nivel", "numeros": [1], "nivel": 0.25}, Pantalla()))
        self.assertEqual(m.salida()[0], 64)

    def test_valores_grabados_no_cambian(self):
        # un valor DMX puesto a mano (paleta, paso de escena) sigue saliendo igual
        c, m = consola([(1, "Proton", "prueba/proton-suave", "7 canales", 1)],
                       {"prueba/proton-suave": proton_suave()})
        c.prog_poner([1], "intensidad", 200)
        self.assertEqual(m.salida()[0], 200)


class FotoDelProgramador(unittest.TestCase):
    def test_restaurar_deja_todo_como_estaba(self):
        c, m = consola([(1, "Proton", "onica/proton-18-led-rgb", "7 canales", 1),
                        (2, "Proton 2", "onica/proton-18-led-rgb", "7 canales", 11)])
        c.prog_color([1], 255, 0, 0)
        foto = json.loads(json.dumps({1: c.programador.get(1), 2: c.programador.get(2)}))
        # el asistente pone blanco de prueba en las dos
        c.prog_color([1, 2], 255, 255, 255)
        c.prog_poner([1, 2], "color.verde", 200)
        asyncio.run(c.atender({"tipo": "prog_restaurar", "luces": foto}, Pantalla()))
        s = m.salida()
        self.assertEqual((s[1], s[2], s[3]), (255, 0, 0), "la 1 vuelve a rojo")
        self.assertNotIn(2, c.programador, "la 2 no tenía nada en el programador")
        self.assertEqual(s[11], 0)

    def test_restaurar_ignora_basura(self):
        c, _ = consola([(1, "Proton", "onica/proton-18-led-rgb", "7 canales", 1)])
        c.prog_restaurar({"1": {"no.existe|*": 3, "intensidad|*": 999}, "99": {"intensidad|*": 1}})
        self.assertEqual(c.programador, {1: {"intensidad|*": 255}})


class PanTiltDe16Bits(unittest.TestCase):
    def setUp(self):
        self.c, self.m = consola([(1, "Cabeza", "prueba/cabeza-16", "6 canales", 1)],
                                 {"prueba/cabeza-16": perfil_de(CABEZA_16, "prueba/cabeza-16")})

    def test_los_decimales_del_pad_van_al_fino(self):
        self.c.prog_poner([1], "posicion.pan", 127.5)
        self.c.prog_poner([1], "posicion.tilt", 63.25)
        s = self.m.salida()
        self.assertEqual((s[0], s[1]), (127, 128))
        self.assertEqual((s[2], s[3]), (63, 64))

    def test_valor_entero_deja_el_fino_en_cero(self):
        self.c.prog_poner([1], "posicion.pan", 127.5)
        self.c.prog_poner([1], "posicion.pan", 200)
        s = self.m.salida()
        self.assertEqual((s[0], s[1]), (200, 0))

    def test_sin_fino_redondea_como_antes(self):
        c, m = consola([(1, "Proton", "onica/proton-18-led-rgb", "7 canales", 1)])
        c.prog_poner([1], "intensidad", 127.6)
        self.assertEqual(m.salida()[0], 128)


class GananciaDelPerfil(unittest.TestCase):
    def test_ganancia_fuera_de_rango_no_se_guarda(self):
        dato = json.loads((RUTA_BIBLIOTECA / "onica" / "proton-18-led-rgb.json").read_text(encoding="utf-8"))
        dato["fisico"]["ganancia"] = {"verde": 0}
        with self.assertRaises(PerfilInvalido):
            perfil_de(dato, "onica/proton-18-led-rgb")
        dato["fisico"]["ganancia"] = {"verde": 0.82, "azul": 0.9}
        p = perfil_de(dato, "onica/proton-18-led-rgb")
        self.assertEqual(luz.mezclar((1, 1, 1), {"color.rojo", "color.verde", "color.azul"}, p.fisico),
                         {"color.rojo": 1.0, "color.verde": 0.82, "color.azul": 0.9})


if __name__ == "__main__":
    unittest.main()
