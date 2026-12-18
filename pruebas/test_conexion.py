"""Conexión elegida desde la pantalla: puertos, configuración y cambio de salida en caliente."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import puertos  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.salidas import (SalidaAutomatica, SalidaBluetooth, SalidaNula, crear_salida,  # noqa: E402
                                normalizar_config)
from controldmx.servidor import Consola  # noqa: E402

HW_SALIENTE = r"BTHENUM\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0002\7&170E04DA&0&29581B8C052B_C00000000"
HW_ENTRANTE = r"BTHENUM\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0000\7&36732DD8&0&000000000000_00000000"


class PruebasPuertos(unittest.TestCase):
    def test_puerto_saliente_de_la_interfaz(self):
        with mock.patch.object(puertos, "_nombre_bluetooth", return_value="RY-A1096A-8D31"):
            f = puertos.describir("COM7", "Serie estándar", HW_SALIENTE, None)
        self.assertEqual((f["tipo"], f["direccion"], f["equipo"], f["usable"], f["interfaz"]),
                         ("bluetooth", "29581B8C052B", "RY-A1096A-8D31", True, True))
        self.assertEqual(puertos.puerto_de_la_interfaz([f]), "COM7")

    def test_puerto_entrante_no_sirve(self):
        f = puertos.describir("COM8", "Serie estándar", HW_ENTRANTE, None)
        self.assertFalse(f["usable"])
        self.assertIsNone(puertos.puerto_de_la_interfaz([f]))

    def test_otro_equipo_bluetooth_no_es_la_interfaz(self):
        with mock.patch.object(puertos, "_nombre_bluetooth", return_value="NM-VOLT"):
            f = puertos.describir("COM5", "", HW_SALIENTE, None)
        self.assertFalse(f["interfaz"])
        self.assertIsNone(puertos.puerto_de_la_interfaz([f]))

    def test_usb_ftdi(self):
        f = puertos.describir("COM3", "USB Serial Port", "USB VID:PID=0403:6001", 0x0403)
        self.assertEqual((f["tipo"], f["interfaz"]), ("usb", True))


class PruebasConfig(unittest.TestCase):
    def test_por_defecto_y_normalizado(self):
        self.assertEqual(normalizar_config(None),
                         {"salida": "auto", "puerto_bt": "auto", "puerto_usb": "auto", "tasa": 8})
        self.assertEqual(normalizar_config({"puerto_bt": " com12 ", "tasa": 99, "otra": 1})["puerto_bt"], "COM12")
        self.assertEqual(normalizar_config({"tasa": 99})["tasa"], SalidaBluetooth.TASA_TOPE)

    def test_rechaza_lo_que_no_tiene_sentido(self):
        with self.assertRaises(ValueError):
            normalizar_config({"salida": "wifi"})
        with self.assertRaises(ValueError):
            normalizar_config({"puerto_bt": "/dev/ttyUSB0"})

    def test_crear_salida(self):
        fuente = lambda: bytes(512)  # noqa: E731
        self.assertIsInstance(crear_salida({"salida": "ninguna"}, fuente), SalidaNula)
        self.assertIsInstance(crear_salida({}, fuente), SalidaAutomatica)
        bt = crear_salida({"salida": "bluetooth", "puerto_bt": "COM10"}, fuente)
        self.assertEqual((bt.puerto, bt._resolver), ("COM10", None))
        bt = crear_salida({"salida": "bluetooth"}, fuente)
        self.assertIsNone(bt.puerto)
        self.assertIsNotNone(bt._resolver, "en automático busca el puerto de la interfaz")
        with mock.patch("controldmx.salidas.buscar_usb_dmx", return_value=[]):
            with self.assertRaisesRegex(ValueError, "USB-DMX"):
                crear_salida({"salida": "usb"}, fuente)

    def test_bluetooth_sin_puerto_avisa_y_lo_toma_cuando_aparece(self):
        abiertos = []

        class Serie:
            out_waiting = 0
            in_waiting = 0
            def write(self, datos): pass  # noqa: E301,E704
            def close(self): pass  # noqa: E301,E704

        def abrir(p):
            abiertos.append(p)
            return Serie()
        encontrado = [None]
        bt = SalidaBluetooth(None, lambda: bytes(512), abrir_puerto=abrir, resolver=lambda: encontrado[0])
        self.assertFalse(bt._conectar())
        self.assertIn("no tiene puerto COM", bt.error)
        encontrado[0] = "COM10"
        self.assertTrue(bt._conectar())
        self.assertEqual((abiertos, bt.nombre), (["COM10"], "Bluetooth COM10"))


class SalidaFalsa(SalidaNula):
    def __init__(self, cfg):
        self.cfg, self.iniciada, self.cerrada = cfg, False, False
        self.nombre = f"Falsa {cfg['salida']}"

    def iniciar(self):
        self.iniciada = True

    def cerrar(self):
        self.cerrada = True


class PruebasCambioEnCaliente(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        ruta = self.carpeta / "show.json"
        shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
        show = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
        show.setdefault("escenario", ejemplo())
        self.ruta_config = self.carpeta / "config.json"
        self.primera = SalidaFalsa({"salida": "ninguna"})
        self.consola = Consola(Motor(), self.primera, patch, ruta, show, fabrica_salida=SalidaFalsa,
                               config={"salida": "ninguna"}, ruta_config=self.ruta_config)
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def _esperar(self, ws, tipo):
        for _ in range(50):
            m = json.loads((await ws.receive(timeout=5)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def test_listar_y_cambiar(self):
        ws = await self.cliente.ws_connect("/ws")
        await ws.send_json({"tipo": "conexion_listar"})
        info = await self._esperar(ws, "conexion")
        self.assertTrue(info["se_puede_cambiar"])
        self.assertEqual(info["config"]["salida"], "ninguna")
        self.assertIsInstance(info["puertos"], list)

        await ws.send_json({"tipo": "conexion_cambiar", "salida": "bluetooth", "puerto_bt": "COM12"})
        info = await self._esperar(ws, "conexion")
        self.assertEqual(info["config"]["puerto_bt"], "COM12")
        self.assertTrue(self.primera.cerrada, "la salida anterior se cierra (apaga y desconecta)")
        self.assertTrue(self.consola.salida.iniciada)
        self.assertEqual(self.consola.salida.cfg["salida"], "bluetooth")
        guardada = json.loads(self.ruta_config.read_text(encoding="utf-8"))
        self.assertEqual((guardada["salida"], guardada["puerto_bt"]), ("bluetooth", "COM12"))
        await ws.close()

    async def test_pedido_invalido_no_toca_nada(self):
        ws = await self.cliente.ws_connect("/ws")
        await ws.send_json({"tipo": "conexion_cambiar", "puerto_bt": "cualquiera"})
        error = await self._esperar(ws, "error")
        self.assertIn("No se cambió la salida", error["texto"])
        self.assertIs(self.consola.salida, self.primera)
        self.assertFalse(self.ruta_config.exists())
        await ws.close()

    async def test_sin_fabrica_no_se_cambia(self):
        self.consola.fabrica_salida = None
        ws = await self.cliente.ws_connect("/ws")
        await ws.send_json({"tipo": "conexion_cambiar", "salida": "bluetooth"})
        error = await self._esperar(ws, "error")
        self.assertIn("no permite", error["texto"])
        await ws.close()


if __name__ == "__main__":
    unittest.main()
