"""Pruebas de la lista de cues con GO (pedido 2026-12-18)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx.cues import APAGAR, Cues, limpiar_cue  # noqa: E402
from controldmx.ejecutores import Ejecutores  # noqa: E402
from controldmx.escenas import Reproductor  # noqa: E402
from pruebas.test_programador_tempo import consola  # noqa: E402


class Reloj:
    """Reloj de mentira: el tiempo avanza sólo cuando la prueba lo pide."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def paso(canales: dict) -> dict:
    valores = [0] * 512
    for c, v in canales.items():
        valores[c - 1] = v
    return {"valores": valores, "duracion": 60, "fundido": 0}


def armar():
    reloj = Reloj()
    r = Reproductor(lambda: [], reloj=reloj)
    r.poner_propias([{"nombre": "A", "pasos": [paso({1: 200})]},
                     {"nombre": "B", "pasos": [paso({2: 200})]}])
    ej = Ejecutores(lambda: [], lambda: 0.0)
    for n in (1, 2):
        ej.configurar(n, tipo="look", modo="toggle", datos={"canales": {str(10 + n): 255}})
    cues = Cues(r, ej, reloj=reloj)
    cues.cargar({"listas": [{"nombre": "Boda Pérez", "cues": [
        {"nombre": "Entrada de los novios", "escena": "A", "entrada": 0, "salida": 0},
        {"nombre": "Vals", "escena": "B", "ejecutores": {"1": True}, "bpm": 90, "entrada": 0, "salida": 0},
        {"nombre": "Brindis", "ejecutores": {"2": True}, "espera": 5, "nota": "Cuando levantan las copas"},
        {"nombre": "Cierre", "escena": APAGAR, "ejecutores": {"1": False, "2": False}},
    ]}]})
    return reloj, r, ej, cues


class PruebasLimpiar(unittest.TestCase):
    def test_valores_por_defecto_y_topes(self):
        c = limpiar_cue({"nombre": "  Entrada  ", "entrada": 999, "espera": 0, "bpm": "",
                         "ejecutores": {"3": 1, 1: False}}, 4)
        self.assertEqual(c["numero"], "5", "sin número: el lugar en la lista")
        self.assertEqual(c["nombre"], "Entrada")
        self.assertEqual(c["entrada"], 60)
        self.assertEqual(c["salida"], 2.0)
        self.assertIsNone(c["espera"], "espera 0 = se pasa con GO")
        self.assertIsNone(c["bpm"])
        self.assertEqual(c["ejecutores"], {"1": False, "3": True})

    def test_ejecutor_imposible(self):
        with self.assertRaises(ValueError):
            limpiar_cue({"ejecutores": {"99": True}}, 0)

    def test_cargar_descarta_lo_roto(self):
        c = Cues(None, None)
        c.cargar({"activa": "no está", "listas": [{"nombre": ""}, {"nombre": "XV Sofi", "cues": [{"ejecutores": {"0": 1}}, {}]},
                                                    {"nombre": "XV Sofi"}]})
        self.assertEqual(c.estado()["listas"], ["XV Sofi"])
        self.assertEqual(c.activa, "XV Sofi")
        self.assertEqual(len(c.cues()), 1)


class PruebasEnVivo(unittest.TestCase):
    def setUp(self):
        self.reloj, self.r, self.ej, self.cues = armar()

    def test_go_avanza_y_dispara(self):
        self.assertEqual(self.cues.estado()["siguiente"], 0)
        self.cues.go()
        self.assertEqual(self.r.activa.nombre, "A")
        self.cues.go()
        self.assertEqual(self.r.activa.nombre, "B")
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.assertEqual(self.r.bpm, 90)
        e = self.cues.estado()
        self.assertEqual((e["actual"], e["siguiente"]), (1, 2))

    def test_atras_arma_el_estado_anterior(self):
        for _ in range(3):
            self.cues.go()
        self.assertTrue(self.ej.ejecutor(2).activo)
        self.cues.atras()                                  # a «Vals»: el 2 todavía no estaba
        self.assertEqual(self.cues.actual, 1)
        self.assertFalse(self.ej.ejecutor(2).activo)
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.cues.atras()                                  # a «Entrada»: escena A, nada prendido
        self.assertEqual(self.r.activa.nombre, "A")
        self.assertFalse(self.ej.ejecutor(1).activo)
        with self.assertRaises(ValueError):
            self.cues.atras()

    def test_ir_a_y_fin_de_lista(self):
        self.cues.ir(3)
        self.assertIsNone(self.r.activa, "«Apagar escena»")
        self.assertIsNone(self.cues.estado()["siguiente"])
        with self.assertRaises(ValueError):
            self.cues.go()
        self.cues.ir(2)                                    # salto: arrastra lo de las anteriores
        self.assertEqual(self.r.activa.nombre, "B")
        self.assertTrue(self.ej.ejecutor(1).activo and self.ej.ejecutor(2).activo)
        self.cues.reiniciar()
        self.assertEqual(self.cues.estado()["siguiente"], 0)
        self.assertEqual(self.r.activa.nombre, "B", "volver al principio no toca las luces")

    def test_entra_sola_despues_de_la_espera(self):
        self.cues.go()
        self.cues.go()                                     # «Vals»; «Brindis» entra sola a los 5 s
        self.reloj.t += 3
        self.assertIsNone(self.cues.revisar())
        self.assertAlmostEqual(self.cues.estado()["espera_restante"], 2.0)
        self.reloj.t += 2.5
        self.assertEqual(self.cues.revisar(), [])
        self.assertEqual(self.cues.actual, 2)
        self.assertTrue(self.ej.ejecutor(2).activo)

    def test_atras_no_hace_correr_la_espera(self):
        self.cues.ir(2)
        self.cues.atras()                                  # en «Vals» otra vez
        self.reloj.t += 100
        self.assertIsNone(self.cues.revisar())
        self.assertEqual(self.cues.actual, 1)

    def test_avisa_escena_que_no_existe(self):
        self.cues.guardar_cues("Boda Pérez", [{"nombre": "Rota", "escena": "Ya no está"}])
        avisos = self.cues.go()
        self.assertTrue(avisos and "Ya no está" in avisos[0])
        self.assertEqual(self.cues.actual, 0, "igual avanza: el show sigue")

    def test_listas(self):
        self.cues.go()
        self.cues.crear_lista("XV Sofi")
        self.assertEqual((self.cues.activa, self.cues.actual), ("XV Sofi", -1))
        with self.assertRaises(ValueError):
            self.cues.crear_lista("Boda Pérez")
        self.cues.renombrar_lista("XV Sofi", "XV Sofía")
        self.cues.borrar_lista("XV Sofía")
        self.assertEqual(self.cues.activa, "Boda Pérez")


class PruebasFundido(unittest.TestCase):
    def test_entrada_y_salida_distintas(self):
        reloj, r, _, _ = armar()
        r.activar("A")
        reloj.t += 10
        self.assertEqual(r.calcular()[0], 200)
        r.activar("B", entrada=4, salida=1)
        reloj.t += 0.5
        u = r.calcular()
        self.assertEqual(u[0], 100, "lo que baja usa la salida (1 s): va por la mitad")
        self.assertEqual(u[1], 25, "lo que sube usa la entrada (4 s): va por un octavo")
        reloj.t += 4
        u = r.calcular()
        self.assertEqual((u[0], u[1]), (0, 200))

    def test_la_primera_cue_entra_desde_negro(self):
        reloj, r, _, cues = armar()
        cues.guardar_cues("Boda Pérez", [{"escena": "A", "entrada": 2, "salida": 2}])
        cues.go()
        reloj.t += 1
        self.assertEqual(r.calcular()[0], 100)

    def test_sin_tiempos_sigue_igual_que_antes(self):
        reloj, r, _, _ = armar()
        r.activar("A")
        self.assertEqual(r.calcular()[0], 200, "una escena tocada a mano aparece de una")


class PruebasConsola(unittest.TestCase):
    def test_go_no_toca_programador_ni_faders(self):
        c, m = consola()
        m.poner_canal(100, 77)
        c.prog_poner([1], "intensidad", 123)
        c.cues.cargar({"listas": [{"nombre": "Obra", "cues": [{"escena": "Marea"}, {"escena": APAGAR}]}]})
        c.cues.go()
        c.cues.go()
        self.assertEqual(m.canal(100), 77)
        self.assertEqual(c.programador[1]["intensidad|*"], 123)
        self.assertEqual(m.salida()[99], 77)


class PruebasServidorCues(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.c, self.motor = consola()
        self.ruta = self.c.ruta_show
        self.cliente = TestClient(TestServer(self.c.aplicacion()))
        await self.cliente.start_server()

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.ruta.parent, ignore_errors=True)

    async def _esperar(self, ws, tipo):
        for _ in range(80):
            m = json.loads((await ws.receive(timeout=3)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def test_armar_guardar_y_go(self):
        ws = await self.cliente.ws_connect("/ws")
        estado = await self._esperar(ws, "estado")
        self.assertIn("cues", estado)
        await ws.send_str(json.dumps({"tipo": "cue_lista_crear", "nombre": "Boda Pérez"}))
        await self._esperar(ws, "cues")
        cues = [{"nombre": "Entrada", "escena": "Marea"}, {"nombre": "Vals", "escena": "Aurora", "bpm": 80}]
        await ws.send_str(json.dumps({"tipo": "cues_guardar", "lista": "Boda Pérez", "cues": cues}))
        m = await self._esperar(ws, "cues")
        self.assertEqual([x["nombre"] for x in m["cues"]["cues"]], ["Entrada", "Vals"])
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(guardado["cues"]["activa"], "Boda Pérez")
        self.assertEqual(len(guardado["cues"]["listas"][0]["cues"]), 2)

        await ws.send_str(json.dumps({"tipo": "cue_go"}))
        m = await self._esperar(ws, "cues")
        self.assertEqual(m["cues"]["actual"], 0)
        m = await self._esperar(ws, "escenas")
        self.assertEqual(m["escenas"]["activa"], "Marea")

        await ws.send_str(json.dumps({"tipo": "cue_atras"}))
        m = await self._esperar(ws, "error")
        self.assertIn("primera", m["texto"])
        await ws.close()


if __name__ == "__main__":
    unittest.main()
