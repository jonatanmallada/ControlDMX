"""Grupos de escenas en bucle (pedido 2026-12-19: armarlos en el celular, cargarlos en la cola
en bucle y elegir de 10 a 120 s por escena)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import grupos_escenas as ge  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo  # noqa: E402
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


def reproductor():
    reloj = Reloj()
    return Reproductor(lambda: [], reloj=reloj), reloj


class PruebasValidacion(unittest.TestCase):
    def test_segundos_de_10_a_120(self):
        self.assertEqual(ge.validar_segundos(10), 10)
        self.assertEqual(ge.validar_segundos("120"), 120)
        self.assertEqual(ge.validar_segundos(42.6), 43)
        for malo in (9, 121, 0, -5, "mucho", None, True, float("nan")):
            with self.assertRaises(ValueError, msg=repr(malo)):
                ge.validar_segundos(malo)

    def test_crear_valida_todo(self):
        r, _ = reproductor()
        g = ge.crear(r, "  Fiesta   fuerte ", ["Marea", "Fuego"], 45)
        self.assertEqual(g, {"nombre": "Fiesta fuerte", "segundos": 45, "escenas": ["Marea", "Fuego"]})
        with self.assertRaises(ValueError):
            ge.crear(r, "fiesta FUERTE")                       # nombre repetido (sin mayúsculas)
        with self.assertRaises(ValueError):
            ge.crear(r, "Otro", ["No existe"])
        with self.assertRaises(ValueError):
            ge.crear(r, "Otro", ["Marea"], 5)
        self.assertEqual(len(r.grupos), 1, "lo inválido no deja nada a medias")
        self.assertEqual(ge.crear(r).get("nombre"), "Grupo 1", "sin nombre se numera solo")
        self.assertEqual(ge.crear(r, "").get("nombre"), "Grupo 2")

    def test_nombres_viejos_de_escenas(self):
        r, _ = reproductor()
        g = ge.crear(r, "Viejo", ["Océano · Tranqui"])
        self.assertTrue(all(n in r.escenas for n in g["escenas"]))

    def test_limpiar_al_leer_un_show(self):
        r, _ = reproductor()
        grupos = ge.limpiar([{"nombre": "A", "segundos": 500, "escenas": ["Marea", "Borrada"]},
                             {"nombre": "a", "escenas": []}, {"nombre": ""}, "basura",
                             {"nombre": "B", "segundos": 20}], r)
        self.assertEqual(grupos, [{"nombre": "A", "segundos": ge.SEGUNDOS_POR_DEFECTO, "escenas": ["Marea"]},
                                  {"nombre": "B", "segundos": 20, "escenas": []}])
        self.assertEqual(ge.limpiar(None, r), [])


class PruebasReproducir(unittest.TestCase):
    def test_reproducir_carga_la_cola_en_bucle(self):
        r, reloj = reproductor()
        r.bucle = False
        ge.crear(r, "Tranquis", ["Marea", "Brasas", "Velas"], 20)
        ge.reproducir(r, "tranquis")
        self.assertTrue(r.cola_activa and r.bucle)
        self.assertEqual(r.cola, [{"nombre": n, "duracion": 20.0} for n in ("Marea", "Brasas", "Velas")])
        self.assertEqual(r.activa.nombre, "Marea")
        e = r.estado(lista=False)
        self.assertEqual((e["grupo"], e["grupo_sonando"]), ("Tranquis", "Tranquis"))
        self.assertEqual(e["grupos"][0]["nombre"], "Tranquis")
        for esperada in ("Brasas", "Velas", "Marea", "Brasas"):      # vuelve a empezar
            reloj.t += 20
            r.calcular()
            self.assertEqual(r.activa.nombre, esperada)
        r.detener_cola()
        self.assertIsNone(r.estado(lista=False)["grupo_sonando"])

    def test_grupo_vacio_no_arranca(self):
        r, _ = reproductor()
        ge.crear(r, "Nada")
        with self.assertRaises(ValueError):
            ge.reproducir(r, "Nada")

    def test_editar_el_que_suena_no_corta_la_escena(self):
        r, reloj = reproductor()
        ge.crear(r, "G", ["Marea", "Brasas", "Velas"], 30)
        ge.reproducir(r, "G")
        reloj.t = 30
        r.calcular()
        reloj.t = 35                                   # ya va por Brasas, 5 s adentro
        self.assertEqual(r.activa.nombre, "Brasas")
        # se agrega una escena adelante, se reordena y cambian los segundos
        ge.editar(r, "G", escenas=["Fuego", "Velas", "Brasas", "Marea"], segundos=60)
        self.assertEqual(r.activa.nombre, "Brasas", "la escena que anda no se corta")
        self.assertEqual(r.cola[r._cola_indice]["nombre"], "Brasas")
        self.assertAlmostEqual(r.estado(lista=False)["cola_restante"], 55)
        reloj.t = 30 + 60
        r.calcular()
        self.assertEqual(r.activa.nombre, "Marea", "sigue el orden nuevo")
        # se quita la que suena: sigue hasta terminar y después va la que quedó en su lugar
        ge.editar(r, "G", escenas=["Fuego", "Velas", "Brasas"])
        self.assertEqual(r.activa.nombre, "Marea")
        reloj.t += 60
        r.calcular()
        self.assertEqual(r.activa.nombre, "Fuego", "al final de la lista vuelve a empezar")
        # vaciar el grupo que suena para la cola
        ge.editar(r, "G", escenas=[])
        self.assertFalse(r.cola_activa)

    def test_agregar_renombrar_y_borrar(self):
        r, _ = reproductor()
        ge.crear(r, "G", ["Marea"], 30)
        ge.reproducir(r, "G")
        ge.editar(r, "G", agregar=["Fuego", "Rave"])
        self.assertEqual([x["nombre"] for x in r.cola], ["Marea", "Fuego", "Rave"])
        ge.renombrar(r, "g", "Bailables")
        self.assertEqual(r.grupo, "Bailables")
        ge.crear(r, "Otro")
        with self.assertRaises(ValueError):
            ge.renombrar(r, "Bailables", "OTRO")
        ge.borrar(r, "Bailables")
        self.assertIsNone(r.grupo)
        self.assertTrue(r.cola_activa, "borrar el grupo no apaga las luces")
        with self.assertRaises(ValueError):
            ge.editar(r, "Bailables", segundos=20)

    def test_cola_a_mano_ya_no_es_el_grupo(self):
        r, _ = reproductor()
        ge.crear(r, "G", ["Marea"], 30)
        ge.reproducir(r, "G")
        r.poner_cola([{"nombre": "Fuego", "duracion": 60}], True)
        self.assertIsNone(r.grupo)


class PruebasServidor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.ruta = self.carpeta / "show.json"
        shutil.copy(RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json", self.ruta)
        self.consola = self._consola()
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()
        self.ws = await self.cliente.ws_connect("/ws?desde=celular")
        await self._esperar("estado")

    def _consola(self):
        show = json.loads(self.ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
        show.setdefault("escenario", ejemplo())
        return Consola(Motor(), SalidaNula(), patch, self.ruta, show)

    async def asyncTearDown(self):
        await self.ws.close()
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def _esperar(self, tipo):
        for _ in range(50):
            m = json.loads((await self.ws.receive(timeout=5)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def test_todo_el_recorrido(self):
        await self.ws.send_json({"tipo": "grupo_escenas_crear", "escenas": ["Marea", "Fuego"], "segundos": 25})
        self.assertEqual((await self._esperar("grupo_escenas_creado"))["nombre"], "Grupo 1")
        e = (await self._esperar("escenas"))["escenas"]
        self.assertEqual(e["grupos"], [{"nombre": "Grupo 1", "segundos": 25, "escenas": ["Marea", "Fuego"]}])
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(guardado["grupos_escenas"][0]["escenas"], ["Marea", "Fuego"], "queda en el show")
        self.assertEqual(guardado.get("grupos", []), [], "no se mezcla con los grupos de luces")

        await self.ws.send_json({"tipo": "grupo_escenas_editar", "nombre": "Grupo 1", "segundos": 200})
        self.assertIn("10 a 120", (await self._esperar("error"))["texto"])

        await self.ws.send_json({"tipo": "grupo_escenas_renombrar", "nombre": "Grupo 1", "nuevo": "Previa"})
        await self._esperar("grupo_escenas_renombrado")
        await self._esperar("escenas")
        await self.ws.send_json({"tipo": "grupo_escenas_reproducir", "nombre": "Previa"})
        e = (await self._esperar("escenas"))["escenas"]
        self.assertEqual((e["grupo_sonando"], e["activa"], e["bucle"]), ("Previa", "Marea", True))
        self.assertEqual([x["duracion"] for x in e["cola"]], [25, 25])
        prendido = self.consola.que_esta_prendido()
        self.assertIn("«Previa»", prendido["fuentes"][0]["detalle"])

        await self.ws.send_json({"tipo": "grupo_escenas_editar", "nombre": "Previa",
                                 "escenas": ["Rave", "Marea"], "segundos": 90})
        e = (await self._esperar("escenas"))["escenas"]
        self.assertEqual((e["activa"], e["cola_indice"]), ("Marea", 1), "no se cortó la escena")
        self.assertEqual(e["cola"][0], {"nombre": "Rave", "duracion": 90.0})

        await self.ws.send_json({"tipo": "cola_siguiente"})
        self.assertEqual((await self._esperar("escenas"))["escenas"]["activa"], "Rave")
        await self.ws.send_json({"tipo": "cola_detener"})
        self.assertIsNone((await self._esperar("escenas"))["escenas"]["grupo_sonando"])

        # al volver a abrir el show siguen los grupos y cuál estaba cargado
        otra = self._consola()
        self.assertEqual(otra.reproductor.grupos[0]["escenas"], ["Rave", "Marea"])
        self.assertEqual(otra.reproductor.grupo, "Previa")

        # deshacer vuelve atrás la edición
        self.consola._ultima_version = None
        await self.ws.send_json({"tipo": "grupo_escenas_borrar", "nombre": "Previa"})
        self.assertEqual((await self._esperar("escenas"))["escenas"]["grupos"], [])
        self.consola._ultima_version = None
        self.consola.deshacer()
        self.assertEqual([g["nombre"] for g in self.consola.reproductor.grupos], ["Previa"])

    async def test_borrar_una_escena_propia_la_saca_de_los_grupos(self):
        r = self.consola.reproductor
        r.propia("Entrada", crear=True).pasos.append({"valores": [255], "duracion": 2, "fundido": 0})
        ge.crear(r, "Con propia", ["Entrada", "Marea"], 30)
        await self.ws.send_json({"tipo": "propia_borrar", "nombre": "Entrada"})
        await self._esperar("escenas")
        self.assertEqual(r.grupos[0]["escenas"], ["Marea"])


if __name__ == "__main__":
    unittest.main()
