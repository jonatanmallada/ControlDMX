"""Salón del 3D (pedido 2026-12-18): techo del lugar, techos de truss, subs apilados y logos."""

import base64
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import logos  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import EscenarioInvalido, ejemplo, validar  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402

# PNG de 1×1 (rojo)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")


def con_objeto(**o):
    e = ejemplo()
    e["objetos"] = [{"id": "o1", "nombre": "Objeto", "x": 0, "z": 0, **o}]
    return e


class PruebasEscenario(unittest.TestCase):
    def test_techo_del_lugar(self):
        self.assertTrue(validar(ejemplo())["lugar"]["techo"], "los shows de antes tienen techo")
        e = ejemplo()
        e["lugar"]["techo"] = False
        self.assertFalse(validar(e)["lugar"]["techo"])

    def test_cubierta_del_techo_de_truss(self):
        e = ejemplo()
        e["soportes"].append({"id": "t2", "nombre": "Techo", "tipo": "techo", "x": 0, "z": 0, "altura": 3,
                              "barra": 6, "brazo": 3})
        self.assertEqual(validar(e)["soportes"][-1]["cubierta"], "dos_aguas")
        for cubierta in ("plano", "arco", "sin"):
            e["soportes"][-1]["cubierta"] = cubierta
            self.assertEqual(validar(e)["soportes"][-1]["cubierta"], cubierta)
        e["soportes"][-1]["cubierta"] = "cúpula"
        with self.assertRaisesRegex(EscenarioInvalido, "techo desconocido"):
            validar(e)
        # las demás estructuras no llevan cubierta
        self.assertNotIn("cubierta", validar(ejemplo())["soportes"][0])

    def test_sub_apilado(self):
        o = validar(con_objeto(tipo="sub", elevacion=0.7))["objetos"][0]
        self.assertEqual(o["elevacion"], 0.7)
        self.assertEqual(validar(con_objeto(tipo="sub"))["objetos"][0]["elevacion"], 0)
        with self.assertRaisesRegex(EscenarioInvalido, "elevación"):
            validar(con_objeto(tipo="sub", elevacion=50))
        self.assertNotIn("elevacion", validar(con_objeto(tipo="mesa", elevacion=1))["objetos"][0])

    def test_logo_de_la_pantalla(self):
        o = validar(con_objeto(tipo="pantalla_led"))["objetos"][0]
        self.assertEqual((o["logo"], o["logo_fondo"]), ("", True))
        ident = logos.id_logo(PNG)
        o = validar(con_objeto(tipo="pantalla_led", logo=ident, logo_fondo=False))["objetos"][0]
        self.assertEqual((o["logo"], o["logo_fondo"]), (ident, False))
        for malo in ("../show.json", "ABC", "x" * 20):
            with self.assertRaisesRegex(EscenarioInvalido, "logo desconocido"):
                validar(con_objeto(tipo="pantalla_led", logo=malo))


class PruebasLogos(unittest.TestCase):
    def test_tipos_por_firma(self):
        self.assertEqual(logos.tipo_imagen(PNG), "image/png")
        self.assertEqual(logos.tipo_imagen(b"\xff\xd8\xff\xe0" + b"0" * 20), "image/jpeg")
        self.assertEqual(logos.tipo_imagen(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "image/webp")
        self.assertEqual(logos.tipo_imagen(b"GIF89a" + b"0" * 10), "image/gif")
        for malo in (b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"MZ\x90\x00", b"%PDF-1.7"):
            with self.assertRaises(logos.LogoInvalido):
                logos.tipo_imagen(malo)

    def test_tamano_y_vacio(self):
        with self.assertRaisesRegex(logos.LogoInvalido, "vacío"):
            logos.validar_logo(b"")
        with self.assertRaisesRegex(logos.LogoInvalido, "pesa más"):
            logos.validar_logo(PNG + b"0" * logos.MAX_LOGO)

    def test_guardar_leer_y_limpiar(self):
        show = {"escenario": {"objetos": []}}
        ident = logos.guardar(show, PNG)
        self.assertEqual(logos.guardar(show, PNG), ident, "la misma imagen es un solo logo")
        self.assertEqual(logos.leer(show, ident), (PNG, "image/png"))
        self.assertIsNone(logos.leer(show, "../../secreto"))
        # nadie lo usa: al subir otro, el primero se va
        otro = PNG + b"\x00"
        show["escenario"]["objetos"].append({"tipo": "pantalla_led", "logo": logos.id_logo(otro)})
        logos.guardar(show, otro)
        self.assertNotIn(ident, show["logos"])
        self.assertIn(logos.id_logo(otro), show["logos"])


class PruebasRutaLogo(unittest.IsolatedAsyncioTestCase):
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

    async def test_subir_y_bajar(self):
        r = await self.cliente.post("/escenario/logo", data=PNG)
        self.assertEqual(r.status, 200)
        ident = (await r.json())["id"]
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertIn(ident, guardado["logos"], "el logo queda guardado en el show")
        r = await self.cliente.get(f"/escenario/logo/{ident}")
        self.assertEqual((r.status, r.content_type), (200, "image/png"))
        self.assertEqual(await r.read(), PNG)
        self.assertEqual((await self.cliente.get("/escenario/logo/0123456789abcdef0123")).status, 404)

    async def test_rechaza_lo_que_no_es_imagen(self):
        r = await self.cliente.post("/escenario/logo", data=b"<script>alert(1)</script>")
        self.assertEqual(r.status, 400)
        self.assertIn("PNG", (await r.json())["error"])
        r = await self.cliente.post("/escenario/logo", data=PNG + b"0" * (logos.MAX_LOGO + 10))
        self.assertEqual(r.status, 413)


if __name__ == "__main__":
    unittest.main()
