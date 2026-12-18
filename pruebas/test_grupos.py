"""Grupos, mitades, alternadas y espejo (pedido 2026-12-18: 6 cabezales iguales, por mitades o invertidos)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import puertos  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.ejecutores import Ejecutores  # noqa: E402
from controldmx.escenario import ejemplo  # noqa: E402
from controldmx.grupos import guardar_grupo, ordenar, partir, posiciones_x, validar_grupo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402


class PruebasOrdenYPartes(unittest.TestCase):
    def test_posicion_real_con_varios_soportes(self):
        esc = {"soportes": [{"id": "izq", "x": -3, "giro": 0}, {"id": "der", "x": 3, "giro": 180}],
               "montajes": {"1": {"soporte": "der", "desplazamiento": 0.5},     # girado: queda a la izquierda del soporte
                            "2": {"soporte": "izq", "desplazamiento": -0.5},
                            "3": {"soporte": "izq", "desplazamiento": 0.5}}}
        x = posiciones_x(esc)
        self.assertAlmostEqual(x["1"], 2.5)
        self.assertEqual(ordenar([1, 2, 3, 9], x), [2, 3, 1, 9], "las no montadas van al final")

    def test_seis_cabezas(self):
        o = [11, 12, 13, 14, 15, 16]
        self.assertEqual(partir(o, "izquierda"), [11, 12, 13])
        self.assertEqual(partir(o, "derecha"), [14, 15, 16])
        self.assertEqual(partir(o, "centro"), [])
        self.assertEqual(partir(o, "impares"), [11, 13, 15])
        self.assertEqual(partir(o, "pares"), [12, 14, 16])

    def test_impar_la_del_medio_no_es_de_ninguna_mitad(self):
        o = [1, 2, 3, 4, 5]
        self.assertEqual((partir(o, "izquierda"), partir(o, "centro"), partir(o, "derecha")), ([1, 2], [3], [4, 5]))
        self.assertEqual(partir([7], "derecha"), [])

    def test_grupos_validar_y_guardar(self):
        g = validar_grupo(" Cabezas ", [5, 3, 3], {3, 5, 7})
        self.assertEqual(g, {"nombre": "Cabezas", "luces": [3, 5]})
        lista = guardar_grupo([{"nombre": "cabezas", "luces": [7]}], g)
        self.assertEqual(lista, [g], "mismo nombre = se reemplaza")
        with self.assertRaisesRegex(ValueError, "no existen"):
            validar_grupo("X", [99], {3})
        with self.assertRaisesRegex(ValueError, "nombre"):
            validar_grupo("  ", [3], {3})


def _cabezas(n=6):
    return [{"numero": k + 1, "perfil": "x/y", "tipo": "cabeza_movil", "direccion": 1 + k * 2,
             "canales": [{"atributo": "posicion.pan", "celda": ""}, {"atributo": "posicion.tilt", "celda": ""}],
             "rangos": [[], []], "fisico": {}} for k in range(n)]


class PruebasEfectos(unittest.TestCase):
    def _pan(self, **datos):
        # luces montadas al revés de su número: 6 a la izquierda … 1 a la derecha
        posiciones = {str(k + 1): float(5 - k) for k in range(6)}
        ej = Ejecutores(lambda: _cabezas(), lambda: 0.75, posiciones=lambda: posiciones)
        ej.configurar(1, tipo="efecto", datos={"capas": [{"atributo": "pan", "forma": "seno", "desfase": 0}],
                                               "ciclo": 4, "tamano": 1.0, **datos})
        ej.presionar(1)
        universo = bytearray([128] * 512)
        ej.aplicar(universo)
        # de izquierda a derecha en el escenario: luz 6, 5, 4, 3, 2, 1
        return [universo[(n - 1) * 2] for n in (6, 5, 4, 3, 2, 1)]

    def test_todas_iguales(self):
        pan = self._pan(sincronia="igual")
        self.assertEqual(len(set(pan)), 1)

    def test_mitades_en_contra(self):
        pan = self._pan(sincronia="mitades")
        izq, der = pan[:3], pan[3:]
        self.assertEqual(len(set(izq)), 1)
        self.assertEqual(len(set(der)), 1)
        self.assertNotEqual(izq[0], der[0])

    def test_alternadas_en_contra(self):
        pan = self._pan(sincronia="pares")
        self.assertEqual(pan[0::2], [pan[0]] * 3)
        self.assertEqual(pan[1::2], [pan[1]] * 3)
        self.assertNotEqual(pan[0], pan[1])

    def test_espejo_mitad_derecha(self):
        pan = self._pan(sincronia="igual", espejo="derecha")
        izq, der = pan[:3], pan[3:]
        self.assertEqual(len(set(izq)), 1)
        self.assertEqual(len(set(der)), 1)
        self.assertEqual(izq[0] - 128, -(der[0] - 128), "mismo movimiento hacia el otro lado")
        self.assertNotEqual(izq[0], 128)

    def test_espejo_por_luz(self):
        pan = self._pan(sincronia="igual", espejo="por_luz", espejo_luces={"4": "pan"})
        # la 4 es la tercera desde la izquierda
        self.assertEqual(pan[2] - 128, -(pan[0] - 128))
        self.assertEqual(pan[0], pan[1])

    def test_efecto_viejo_sigue_igual(self):
        ej = Ejecutores(lambda: _cabezas(), lambda: 0.0)
        e = ej.configurar(1, tipo="efecto", datos={"capas": [{"atributo": "pan", "forma": "seno"}], "reparto": 0.5})
        self.assertEqual((e.datos["sincronia"], e.datos["espejo"]), ("ola", "ninguno"))

    def test_rechaza_valores_raros(self):
        ej = Ejecutores(lambda: [], lambda: 0.0)
        for malo in ({"sincronia": "loca"}, {"espejo": "todo"}, {"espejo_luces": {"1": "z"}}):
            with self.assertRaises(ValueError):
                ej.configurar(1, tipo="efecto", datos={"capas": [{"atributo": "pan", "forma": "seno"}], **malo})


class PruebasRadios(unittest.TestCase):
    def test_interna_y_externa(self):
        texto = "Intel(R) Wireless Bluetooth(R)|True\r\nGeneric Bluetooth Radio|False\r\n"
        self.assertEqual(puertos.leer_radios(texto), [
            {"nombre": "Intel(R) Wireless Bluetooth(R)", "interna": True},
            {"nombre": "Generic Bluetooth Radio", "interna": False}])
        self.assertEqual(puertos.leer_radios(""), [])


class PruebasGruposServidor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        ruta = self.carpeta / "show.json"
        shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
        show = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
        show.setdefault("escenario", ejemplo())
        self.consola = Consola(Motor(), SalidaNula(), patch, ruta, show)
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()
        self.ruta = ruta

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def _esperar(self, ws, tipo):
        for _ in range(50):
            m = json.loads((await ws.receive(timeout=5)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def test_guardar_y_borrar_grupo(self):
        ws = await self.cliente.ws_connect("/ws")
        inicial = await self._esperar(ws, "estado")
        self.assertEqual(sorted(inicial["orden_escenario"]), sorted(e["numero"] for e in inicial["patch"] if e["perfil"]))
        await ws.send_json({"tipo": "grupo_guardar", "nombre": "PAR", "numeros": [1, 2]})
        estado = await self._esperar(ws, "estado")
        self.assertEqual(estado["grupos"], [{"nombre": "PAR", "luces": [1, 2]}])
        self.assertEqual(json.loads(self.ruta.read_text(encoding="utf-8"))["grupos"][0]["luces"], [1, 2])
        await ws.send_json({"tipo": "grupo_guardar", "nombre": "Malo", "numeros": [999]})
        self.assertIn("No se guardó el grupo", (await self._esperar(ws, "error"))["texto"])
        await ws.send_json({"tipo": "grupo_borrar", "nombre": "par"})
        estado = await self._esperar(ws, "estado")
        self.assertEqual(estado["grupos"], [])
        await ws.close()


if __name__ == "__main__":
    unittest.main()
