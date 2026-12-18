"""Pruebas de los PAR LED (mejora 2026-12-18): mezcla de color central, temperatura,
ganancia, curva del dimmer, dimmer virtual, estrobo en Hz y los perfiles genéricos."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx import luz  # noqa: E402
from controldmx.biblioteca import PerfilInvalido, cargar_biblioteca, leer_perfil  # noqa: E402
from controldmx.ejecutores import Ejecutores  # noqa: E402
from controldmx.escenas import Aspecto, escribir_equipo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import Equipo, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402

BIB = cargar_biblioteca()
RGB = {"color.rojo", "color.verde", "color.azul"}
RGBW = RGB | {"color.blanco"}
RGBA = RGB | {"color.ambar"}
TODO = RGB | {"color.blanco", "color.ambar", "color.uv"}


def equipo(perfil: str, modo: str, direccion: int = 1, numero: int = 1) -> dict:
    p = Patch(BIB, [Equipo(numero, "PAR", perfil, modo, direccion)])
    return p.resumen()[0]


def canales(e: dict, universo) -> dict:
    """{atributo: valor} de la luz (sin celdas)."""
    return {c["atributo"]: universo[e["inicio"] - 1 + i] for i, c in enumerate(e["canales"])}


class Mezcla(unittest.TestCase):
    def test_blanco_en_un_par_rgb_sale_de_rgb(self):
        # antes las escenas restaban el blanco aunque la luz no tuviera LED blanco: negro
        m = luz.mezclar((1, 1, 1), RGB)
        self.assertEqual(m, {"color.rojo": 1, "color.verde": 1, "color.azul": 1})

    def test_rgbw_usa_el_led_blanco(self):
        self.assertEqual(luz.mezclar((1, 1, 1), RGBW),
                         {"color.blanco": 1, "color.rojo": 0, "color.verde": 0, "color.azul": 0})
        m = luz.mezclar((1, 0.5, 0.5), RGBW)              # rosa pastel: mitad blanco
        self.assertAlmostEqual(m["color.blanco"], 0.5)
        self.assertAlmostEqual(m["color.rojo"], 0.5)
        self.assertAlmostEqual(m["color.verde"], 0.0)

    def test_ambar_para_los_calidos(self):
        m = luz.mezclar((1, 0.5, 0), RGBA)                # naranja
        self.assertGreater(m["color.ambar"], 0.7)
        self.assertAlmostEqual(m["color.verde"], 0.0)
        self.assertLess(m["color.rojo"], 0.3)
        self.assertEqual(luz.mezclar((0, 0, 1), RGBA)["color.ambar"], 0, "el azul no usa ámbar")

    def test_lima_para_amarillos_verdosos(self):
        m = luz.mezclar((0.75, 1, 0), RGB | {"color.lima"})
        self.assertAlmostEqual(m["color.lima"], 1.0)
        self.assertAlmostEqual(m["color.rojo"], 0.0)

    def test_uv(self):
        violeta = (0.5, 0, 1)
        self.assertGreater(luz.mezclar(violeta, TODO, uv_auto=True)["color.uv"], 0.5, "las escenas suman UV a los violetas")
        self.assertEqual(luz.mezclar((1, 0, 0), TODO, uv_auto=True)["color.uv"], 0, "rojo sin UV")
        self.assertEqual(luz.mezclar((0, 0, 0), TODO, uv=1)["color.uv"], 1, "UV pedido a mano")
        simulado = luz.mezclar((0, 0, 0), RGB, uv=1)       # sin LED UV: violeta
        self.assertGreater(simulado["color.azul"], simulado["color.rojo"])
        self.assertEqual(simulado["color.verde"], 0)

    def test_blanco_calido_del_perfil(self):
        fisico = {"blanco_k": 3000}
        m = luz.mezclar((1, 1, 1), RGBW, fisico)          # blanco neutro con LED cálido
        self.assertEqual(m["color.blanco"], 1.0)
        self.assertEqual(m["color.rojo"], 0.0)
        self.assertGreater(m["color.azul"], m["color.verde"], "verde y azul compensan lo cálido del LED")
        self.assertGreater(m["color.verde"], 0.1)

    def test_ida_y_vuelta_con_visible(self):
        """Lo que se ve (lo que dibuja el 3D) es el color pedido, en cualquier luz."""
        for atributos, fisico in ((RGB, {}), (RGBW, {}), (RGBA, {}), (TODO, {}),
                                  (TODO, {"ganancia": {"verde": 0.8, "azul": 0.9}}),
                                  (RGBW, {"blanco_k": 4000})):
            for pedido in ((1, 0, 0), (1, 0.5, 0), (1, 1, 0), (0.2, 0.6, 1), (1, 1, 1), (1, 0.8, 0.6)):
                dmx = {a: round(v * 255) for a, v in luz.mezclar(pedido, atributos, fisico).items()}
                visto = luz.visible(dmx, fisico)
                for a, b in zip(visto, pedido):
                    self.assertAlmostEqual(a, b, delta=0.03, msg=f"{sorted(atributos)} {fisico} {pedido} → {visto}")


class Temperatura(unittest.TestCase):
    def test_kelvin(self):
        calido, frio = luz.kelvin_a_rgb(2700), luz.kelvin_a_rgb(10000)
        self.assertEqual(calido[0], 1.0)
        self.assertLess(calido[2], calido[1])
        self.assertLess(calido[1], 1.0)
        self.assertEqual(frio[2], 1.0)
        self.assertLess(frio[0], 1.0)
        neutro = luz.kelvin_a_rgb(6600)
        self.assertTrue(all(x > 0.95 for x in neutro))

    def test_calido_en_rgbwa_usa_blanco_y_ambar(self):
        m = luz.mezclar(luz.kelvin_a_rgb(2700), TODO)
        self.assertGreater(m["color.blanco"], 0.2)
        self.assertGreater(m["color.ambar"], 0.2)
        self.assertLess(m["color.azul"], 0.05)


class GananciaYDimmer(unittest.TestCase):
    def test_ganancia(self):
        m = luz.mezclar((1, 1, 1), RGB, {"ganancia": {"verde": 0.8}})
        self.assertAlmostEqual(m["color.verde"], 0.8)
        self.assertAlmostEqual(m["color.rojo"], 1.0)

    def test_curva(self):
        self.assertAlmostEqual(luz.curva(0.5), 0.5)
        self.assertAlmostEqual(luz.curva(0.5, {"curva_dimmer": "cuadratica"}), 0.25)
        self.assertEqual(luz.curva(1, {"curva_dimmer": "cuadratica"}), 1)

    def test_con_dimmer_el_nivel_va_al_dimmer(self):
        v = luz.valores_luz(RGB | {"intensidad"}, {"curva_dimmer": "cuadratica"}, (1, 0, 0), 0.5)
        self.assertEqual(v["intensidad"], 64)
        self.assertEqual(v["color.rojo"], 255)

    def test_dimmer_virtual(self):
        v = luz.valores_luz(RGB, {}, (1, 0.5, 0), 0.5)
        self.assertNotIn("intensidad", v)
        self.assertEqual((v["color.rojo"], v["color.verde"]), (128, 64))


class Estrobo(unittest.TestCase):
    def test_sin_medir_es_lineal(self):
        r = {"desde": 10, "hasta": 255}
        self.assertEqual(luz.dmx_para_hz(r, luz.HZ_MIN), 10)
        self.assertEqual(luz.dmx_para_hz(r, luz.HZ_MAX), 255)
        self.assertAlmostEqual(luz.hz_de_dmx(r, luz.dmx_para_hz(r, 8)), 8, delta=0.1)

    def test_medido_se_invierte(self):
        r = {"desde": 10, "hasta": 255, "hz": [[10, 1.0], [100, 4.0], [255, 16.0]]}
        self.assertEqual(luz.dmx_para_hz(r, 4.0), 100)
        self.assertEqual(luz.dmx_para_hz(r, 10.0), 178)
        self.assertEqual(luz.dmx_para_hz(r, 40.0), 255, "más de lo que da: lo más rápido")
        rapido_a_lento = {"desde": 10, "hasta": 255, "hz": [[10, 20.0], [255, 2.0]]}
        self.assertLess(luz.dmx_para_hz(rapido_a_lento, 15), luz.dmx_para_hz(rapido_a_lento, 5))

    def test_escena_pide_hz_medidos(self):
        e = equipo("generico/par-led-rgbw", "8 canales")
        i = next(i for i, c in enumerate(e["canales"]) if c["atributo"] == "obturador")
        tramo = next(r for r in e["rangos"][i] if r["tipo"] == "estrobo")
        tramo["hz"] = [[10, 2.0], [255, 12.0]]          # luz medida: más lenta que la estimación
        u = bytearray(512)
        escribir_equipo(u, e, Aspecto(color=(1, 0, 0), nivel=1, estrobo=0.5), False)
        pedido = luz.hz_de_intensidad(0.5)               # 10,5 destellos por segundo
        self.assertAlmostEqual(luz.hz_de_dmx(tramo, u[i]), pedido, delta=0.1)


class Perfiles(unittest.TestCase):
    def test_pares_genericos(self):
        for clave, modos in (("generico/par-led-rgb", ("3 canales", "7 canales")),
                             ("generico/par-led-rgbw", ("4 canales", "8 canales")),
                             ("generico/par-led-rgba", ("4 canales", "8 canales")),
                             ("generico/par-led-rgbwa-uv", ("6 canales", "10 canales", "11 canales"))):
            p = BIB[clave]
            self.assertEqual(p.tipo, "par")
            self.assertEqual(tuple(m.nombre for m in p.modos), modos)
            self.assertIn("apertura_grados", p.fisico)
            for m in p.modos:
                for c in m.canales:
                    if c.rangos:          # los tramos cubren 0–255 sin huecos
                        self.assertEqual(c.rangos[0].desde, 0, f"{clave} {c.nombre}")
                        self.assertEqual(c.rangos[-1].hasta, 255, f"{clave} {c.nombre}")
                        for a, b in zip(c.rangos, c.rangos[1:]):
                            self.assertEqual(a.hasta + 1, b.desde, f"{clave} {c.nombre}")
        macro = BIB["generico/par-led-rgbwa-uv"].modo("10 canales").canal("color.macro")
        self.assertTrue(all(r.color for r in macro.rangos if r.tipo == "color"))

    def _perfil(self, fisico):
        carpeta = Path(tempfile.mkdtemp())
        ruta = carpeta / "x.json"
        ruta.write_text(json.dumps({"fabricante": "X", "modelo": "Y", "tipo": "par", "fisico": fisico,
                                    "modos": [{"nombre": "3", "canales": [
                                        {"n": 1, "atributo": "color.rojo"}, {"n": 2, "atributo": "color.verde"},
                                        {"n": 3, "atributo": "color.lima"}]}]}), encoding="utf-8")
        try:
            return leer_perfil(ruta)
        finally:
            shutil.rmtree(carpeta)

    def test_validacion_de_color(self):
        self.assertEqual(self._perfil({"ganancia": {"verde": 0.8}, "curva_dimmer": "cuadratica",
                                       "blanco_k": 3200}).fisico["blanco_k"], 3200)
        for malo in ({"ganancia": {"verde": 1.5}}, {"ganancia": {"violeta": 0.5}},
                     {"curva_dimmer": "rara"}, {"blanco_k": 100}):
            with self.assertRaises(PerfilInvalido, msg=str(malo)):
                self._perfil(malo)


class EscenasYConsola(unittest.TestCase):
    def test_escena_blanca_en_el_proton(self):
        e = equipo("onica/proton-18-led-rgb", "7 canales")
        u = bytearray(512)
        escribir_equipo(u, e, Aspecto(color=(1, 1, 1), nivel=0.6), False)
        v = canales(e, u)
        self.assertEqual((v["color.rojo"], v["color.verde"], v["color.azul"]), (255, 255, 255))
        self.assertEqual(v["intensidad"], 153)
        self.assertEqual(v["efecto.programa"], 0, "nunca el programa interno")

    def test_escena_en_rgbwa_uv(self):
        e = equipo("generico/par-led-rgbwa-uv", "10 canales")
        u = bytearray(512)
        escribir_equipo(u, e, Aspecto(color=(0.5, 0, 1), nivel=1), False)
        v = canales(e, u)
        self.assertGreater(v["color.uv"], 100, "violeta con UV")
        self.assertEqual(v["color.macro"], 0, "sin macro")
        escribir_equipo(u, e, Aspecto(color=(1, 0.55, 0), nivel=1), False)
        self.assertGreater(canales(e, u)["color.ambar"], 200, "naranja con ámbar")

    def test_escena_sin_dimmer(self):
        e = equipo("generico/par-led-rgb", "3 canales")
        u = bytearray(512)
        escribir_equipo(u, e, Aspecto(color=(1, 0, 0), nivel=0.5), False)
        self.assertEqual(canales(e, u)["color.rojo"], 128, "dimmer virtual")

    def _consola(self, filas):
        patch = Patch(BIB, [Equipo(*f) for f in filas])
        motor = Motor()
        return Consola(motor, SalidaNula(), patch, None, {"nombre": "prueba", "version": 1}), motor

    def test_programador_dimmer_virtual_y_temperatura(self):
        c, m = self._consola([(1, "RGB", "generico/par-led-rgb", "3 canales", 1),
                              (2, "Todo", "generico/par-led-rgbwa-uv", "10 canales", 11)])
        c.prog_color([1], 255, 128, 0)
        c.prog_poner([1], "intensidad", 128)              # la luz no tiene dimmer
        s = m.salida()
        self.assertEqual((s[0], s[1], s[2]), (128, 64, 0))
        c.prog_poner([1], "intensidad", 255)
        self.assertEqual(m.salida()[0], 255)
        c.prog_color([2], 0, 0, 0, kelvin=2700)           # blanco cálido
        s = m.salida()
        self.assertGreater(s[14], 50, "LED blanco")
        self.assertGreater(s[15], 50, "LED ámbar")
        self.assertEqual(s[10], 255, "dimmer a fondo")
        c.prog_color([2], 0, 0, 0, uv=200)
        self.assertEqual(m.salida()[16], 200, "UV a mano")

    def test_vista_previa_ve_el_ambar(self):
        c, _ = self._consola([(1, "Todo", "generico/par-led-rgbwa-uv", "6 canales", 1)])
        valores = [0] * 512
        valores[4] = 255                                    # sólo ámbar
        self.assertEqual(c.vista_previa(valores), ["#ffa500"])

    def test_ejecutor_color_con_ambar(self):
        e = equipo("generico/par-led-rgbwa-uv", "10 canales")
        ej = Ejecutores(lambda: [e], lambda: 0.0)
        ej.configurar(1, tipo="accion", modo="toggle", datos={"accion": "color", "color": "#ff8000"})
        ej.presionar(1)
        u = bytearray(512)
        ej.aplicar(u)
        v = canales(e, u)
        self.assertGreater(v["color.ambar"], 150)
        self.assertEqual(v["intensidad"], 255)


if __name__ == "__main__":
    unittest.main()
