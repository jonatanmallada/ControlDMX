"""Pruebas de lo configurable desde la pantalla: posiciones en la barra T, agregar/quitar
luces, editar tipos de luz (biblioteca) y escenas propias grabadas paso a paso."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import servidor as srv  # noqa: E402
from controldmx.biblioteca import RUTA_BIBLIOTECA, cargar_biblioteca  # noqa: E402
from controldmx.escenario import EscenarioInvalido, desplazamiento, ejemplo, validar  # noqa: E402
from controldmx.escenas import EscenaPropia  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402


class PruebasPosiciones(unittest.TestCase):
    def test_seis_posiciones_parejas(self):
        s = {"barra": 1.8, "posiciones": 6}
        self.assertEqual([desplazamiento(s, p) for p in range(1, 7)], [-0.75, -0.45, -0.15, 0.15, 0.45, 0.75])

    def test_superior_e_inferior_en_la_misma_posicion(self):
        esc = ejemplo()
        esc["montajes"]["2"] = {"soporte": "t", "posicion": 1, "lado": "inferior"}
        limpio = validar(esc)
        self.assertEqual(limpio["montajes"]["2"]["lado"], "inferior")
        self.assertEqual(limpio["montajes"]["2"]["desplazamiento"], -0.75)

    def test_no_dos_luces_en_el_mismo_lugar(self):
        esc = ejemplo()
        esc["montajes"]["2"] = {"soporte": "t", "posicion": 1, "lado": "superior"}
        with self.assertRaisesRegex(EscenarioInvalido, "ya la ocupa"):
            validar(esc)

    def test_posicion_inexistente(self):
        esc = ejemplo()
        esc["montajes"]["2"]["posicion"] = 9
        with self.assertRaisesRegex(EscenarioInvalido, "no existe"):
            validar(esc)

    def test_formato_viejo_se_convierte(self):
        esc = ejemplo()
        esc["montajes"] = {"1": {"soporte": "t", "desplazamiento": -0.85, "posicion": "colgado"}}
        m = validar(esc)["montajes"]["1"]
        self.assertEqual((m["posicion"], m["lado"]), (1, "inferior"))


class PruebasEstructuras(unittest.TestCase):
    def test_torre_posiciones_por_altura(self):
        from controldmx.escenario import altura_montaje
        torre = {"tipo": "torre", "altura": 3.0, "posiciones": 4}
        alturas = [altura_montaje(torre, p) for p in range(1, 5)]
        self.assertEqual(alturas, sorted(alturas))
        self.assertTrue(alturas[0] < 1 and alturas[-1] > 2.5)

    def test_escenografia_reubica_las_luces(self):
        from controldmx.escenario import aplicar_escenografia, escenografias_base
        actual = validar(ejemplo())
        nuevo = aplicar_escenografia(actual, escenografias_base()["Dos torres laterales"])
        self.assertEqual({s["tipo"] for s in nuevo["soportes"]}, {"torre"})
        self.assertEqual(len(nuevo["montajes"]), 5, "las 5 luces quedan montadas")
        self.assertEqual(nuevo["montajes"]["3"]["tilt_base"], 45, "se conserva la inclinación base")

    def test_todas_las_escenografias_son_validas(self):
        from controldmx.escenario import aplicar_escenografia, escenografias_base
        for nombre, base in escenografias_base().items():
            aplicar_escenografia(validar(ejemplo()), base)

    def test_tipo_de_estructura_desconocido(self):
        esc = ejemplo()
        esc["soportes"][0]["tipo"] = "grúa"
        with self.assertRaisesRegex(EscenarioInvalido, "tipo de estructura"):
            validar(esc)


class PruebasEscenaPropia(unittest.TestCase):
    def test_pasos_con_fundido_y_bucle(self):
        e = EscenaPropia("Mía", [{"valores": [0] * 512, "duracion": 2, "fundido": 0},
                                 {"valores": [200] * 512, "duracion": 2, "fundido": 1}])
        self.assertEqual(e.universo(1.0)[0], 0)
        medio = e.universo(2.5)[0]
        self.assertTrue(0 < medio < 200, "fundiéndose al paso 2")
        self.assertEqual(e.universo(3.5)[0], 200)
        self.assertEqual(e.universo(5.0)[0], 0, "vuelve a empezar")


class PruebasServidorConfigurable(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.biblio = self.carpeta / "biblioteca"
        shutil.copytree(RUTA_BIBLIOTECA, self.biblio)
        ruta = self.carpeta / "show.json"
        shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
        self.parches = [mock.patch.object(srv, "RUTA_BIBLIOTECA", self.biblio),
                        mock.patch.object(srv, "cargar_biblioteca", lambda: cargar_biblioteca(self.biblio))]
        for p in self.parches:
            p.start()
        show = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(self.biblio), show.pop("patch"))
        show["escenario"] = validar(show.get("escenario") or ejemplo())
        self.motor = Motor()
        self.consola = srv.Consola(self.motor, SalidaNula(), patch, ruta, show)
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()
        self.ws = await self.cliente.ws_connect("/ws")
        await self._esperar("estado")
        self.ruta = ruta

    async def asyncTearDown(self):
        await self.ws.close()
        await self.cliente.close()
        for p in self.parches:
            p.stop()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def _esperar(self, tipo):
        for _ in range(80):
            m = json.loads((await self.ws.receive(timeout=3)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def _enviar(self, **m):
        await self.ws.send_str(json.dumps(m))

    async def test_agregar_y_quitar_luz(self):
        await self._enviar(tipo="patch_agregar", nombre="PAR 3", perfil="onica/proton-18-led-rgb", modo="7 canales")
        e = await self._esperar("estado")
        nueva = next(x for x in e["patch"] if x["nombre"] == "PAR 3")
        self.assertGreaterEqual(nueva["direccion"], 1)
        self.assertIn(str(nueva["numero"]), e["escenario"]["montajes"], "se monta sola en un lugar libre")
        await self._enviar(tipo="patch_quitar", numero=nueva["numero"])
        e = await self._esperar("estado")
        self.assertFalse(any(x["nombre"] == "PAR 3" for x in e["patch"]))

    async def test_editar_canales_de_un_tipo_de_luz(self):
        await self._enviar(tipo="perfil_leer", clave="onica/proton-18-led-rgb")
        crudo = (await self._esperar("perfil"))["perfil"]
        crudo["modos"][0]["canales"][6]["nombre"] = "Velocidad (editado)"
        await self._enviar(tipo="perfil_guardar", clave="onica/proton-18-led-rgb", perfil=crudo)
        await self._esperar("aviso")
        guardado = json.loads((self.biblio / "onica" / "proton-18-led-rgb.json").read_text(encoding="utf-8"))
        self.assertEqual(guardado["modos"][0]["canales"][6]["nombre"], "Velocidad (editado)")

    async def test_no_guarda_un_perfil_que_rompe_el_patch(self):
        await self._enviar(tipo="perfil_leer", clave="onica/proton-18-led-rgb")
        crudo = (await self._esperar("perfil"))["perfil"]
        for n in range(8, 13):                       # 12 canales: el PAR 1 (1–12) pisaría al PAR 2 (11)
            crudo["modos"][0]["canales"].append({"n": n, "atributo": "otro", "nombre": f"Extra {n}"})
        await self._enviar(tipo="perfil_guardar", clave="onica/proton-18-led-rgb", perfil=crudo)
        m = await self._esperar("error")
        self.assertIn("patch", m["texto"])

    async def test_nuevo_tipo_de_luz(self):
        perfil = {"fabricante": "Genérico", "modelo": "Barra LED 4", "tipo": "barra",
                  "modos": [{"nombre": "4 canales", "canales": [
                      {"n": 1, "atributo": "intensidad", "nombre": "Intensidad"},
                      {"n": 2, "atributo": "color.rojo", "nombre": "Rojo"},
                      {"n": 3, "atributo": "color.verde", "nombre": "Verde"},
                      {"n": 4, "atributo": "color.azul", "nombre": "Azul"}]}]}
        await self._enviar(tipo="perfil_guardar", clave="generico/barra-led-4", perfil=perfil)
        await self._esperar("aviso")
        e = await self._esperar("estado")
        self.assertIn("generico/barra-led-4", [b["clave"] for b in e["biblioteca"]])

    async def test_grabar_escena_propia(self):
        self.motor.poner_canal(1, 255)
        self.motor.poner_canal(2, 255)
        await self._enviar(tipo="propia_grabar", nombre="Mi rojo", origen="faders", duracion=3, fundido=1)
        e = (await self._esperar("escenas"))["escenas"]
        self.assertEqual(e["propias"][0]["nombre"], "Mi rojo")
        self.assertEqual(len(e["propias"][0]["pasos"]), 1)
        await self._enviar(tipo="propia_grabar", nombre="Mi rojo", origen="salida", duracion=2, fundido=0)
        await self._esperar("escenas")
        await self._enviar(tipo="cola_guardar", cola=[{"nombre": "Mi rojo", "duracion": 20}], bucle=True)
        await self._esperar("escenas")
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(len(guardado["mis_escenas"][0]["pasos"]), 2, "queda guardada en el show")
        self.motor.todo_a_cero()
        await self._enviar(tipo="escena_activar", nombre="Mi rojo")
        await self._esperar("escenas")
        self.assertEqual(self.motor.salida()[1], 255, "la escena propia sale por el motor")


if __name__ == "__main__":
    unittest.main()
