"""Prueba de humo del servidor: arranca la consola sin luces y habla por WebSocket."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402


class PruebasServidor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        ruta = self.carpeta / "show.json"
        shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
        show = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
        show.setdefault("escenario", ejemplo())
        self.motor = Motor()
        self.consola = Consola(self.motor, SalidaNula(), patch, ruta, show)
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()
        self.ruta = ruta

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def _esperar(self, ws, tipo):
        for _ in range(50):
            m = json.loads((await ws.receive(timeout=3)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def test_estado_escena_y_cola(self):
        ws = await self.cliente.ws_connect("/ws")
        estado = await self._esperar(ws, "estado")
        self.assertEqual(len(estado["patch"]), 5)
        self.assertEqual(len(estado["escenas"]["lista"]), 200)

        await ws.send_str(json.dumps({"tipo": "escena_activar", "nombre": "Marea"}))
        m = await self._esperar(ws, "escenas")
        self.assertEqual(m["escenas"]["activa"], "Marea")
        self.assertGreater(max(self.motor.salida()), 0, "la escena sale por el motor")

        cola = [{"nombre": "Marea", "duracion": 30}, {"nombre": "Láser show", "duracion": 30}]
        await ws.send_str(json.dumps({"tipo": "cola_guardar", "cola": cola, "bucle": True}))
        await self._esperar(ws, "escenas")
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(len(guardado["escenas"]["cola"]), 2, "la cola queda guardada en el show")
        await ws.close()

    async def test_canal_y_error(self):
        ws = await self.cliente.ws_connect("/ws")
        await self._esperar(ws, "estado")
        await ws.send_str(json.dumps({"tipo": "canal", "canal": 3, "valor": 77}))
        await ws.send_str(json.dumps({"tipo": "escena_activar", "nombre": "no existe"}))
        m = await self._esperar(ws, "error")
        self.assertIn("no existe", m["texto"])
        self.assertEqual(self.motor.canal(3), 77)
        await ws.close()


class PruebasWifi(unittest.TestCase):
    def test_detecta_wifi_en_24(self):
        from controldmx.servidor import wifi_en_24
        conectado_24 = "    Estado                  : conectado\n    Banda                 : 2,4 GHz\n    Canal: 5\n"
        self.assertTrue(wifi_en_24(conectado_24))
        self.assertFalse(wifi_en_24(conectado_24.replace("2,4 GHz", "5 GHz")))
        self.assertFalse(wifi_en_24("    Estado                  : desconectado\n"))
        self.assertTrue(wifi_en_24("    State : connected\n    Band : 2.4 GHz\n"))
        self.assertFalse(wifi_en_24(""))


if __name__ == "__main__":
    unittest.main()
