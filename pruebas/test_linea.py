"""Pruebas de la línea de tiempo con una canción (pedido 2026-12-18)."""

import io
import json
import os
import shutil
import sys
import time
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx.cues import APAGAR, Cues  # noqa: E402
from controldmx.ejecutores import Ejecutores  # noqa: E402
from controldmx.escenas import Reproductor  # noqa: E402
from controldmx.linea import (FORMATO_EXPORTACION, Lineas, armar_zip, audio_valido,  # noqa: E402
                              leer_zip, limpiar_evento, limpiar_linea, nombre_archivo_audio,
                              nombres_de_audio)
from controldmx.motor import Motor  # noqa: E402
from pruebas.test_cues import Reloj, paso  # noqa: E402
from pruebas.test_programador_tempo import consola  # noqa: E402

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(64)          # cabecera de un WAV (contenido de mentira)


def armar():
    """Escenas A, B y C; ejecutores 1 y 2 (looks); una lista de cues; y la línea «Tema»."""
    reloj = Reloj()
    r = Reproductor(lambda: [], reloj=reloj)
    r.poner_propias([{"nombre": n, "pasos": [paso({k + 1: 200})]} for k, n in enumerate("ABC")])
    ej = Ejecutores(lambda: [], lambda: 0.0)
    for n in (1, 2):
        ej.configurar(n, tipo="look", modo="toggle", datos={"canales": {str(10 + n): 255}})
    ej.configurar(3, tipo="escena", datos={"nombre": "C"})
    cues = Cues(r, ej, reloj=reloj)
    cues.cargar({"listas": [{"nombre": "Show", "cues": [
        {"numero": "1", "escena": "A", "entrada": 0, "salida": 0},
        {"numero": "2", "escena": "B", "ejecutores": {"2": True}, "bpm": 100, "espera": 1},
    ]}]})
    motor = Motor()
    lineas = Lineas(r, ej, cues, motor, reloj=reloj)
    lineas.cargar({"lineas": [{"nombre": "Tema", "audio": "tema-abc.mp3", "duracion": 200, "eventos": [
        {"id": "e0", "t": 0, "tipo": "escena", "escena": "A"},
        {"id": "e1", "t": 10, "tipo": "ejecutor", "numero": 1, "accion": "on"},
        {"id": "e2", "t": 20, "tipo": "cue", "lista": "Show", "cue": "2"},
        {"id": "e3", "t": 30, "tipo": "ejecutor", "numero": 1, "accion": "flash", "duracion": 2},
        {"id": "e4", "t": 40, "tipo": "blackout", "valor": True},
        {"id": "e5", "t": 45, "tipo": "blackout", "valor": False},
        {"id": "e6", "t": 50, "tipo": "bpm", "bpm": 128},
        {"id": "e7", "t": 60, "tipo": "escena", "escena": APAGAR},
        {"id": "e8", "t": 70, "tipo": "ejecutor", "numero": 1, "accion": "off"},
    ]}]})
    return reloj, r, ej, cues, motor, lineas


class PruebasValidar(unittest.TestCase):
    def test_evento_por_tipo(self):
        e = limpiar_evento({"t": -3, "tipo": "ejecutor", "numero": "2", "accion": "flash"})
        self.assertEqual((e["t"], e["numero"], e["duracion"]), (0.0, 2, 0.5))
        self.assertTrue(e["id"], "sin id: se inventa uno")
        self.assertEqual(limpiar_evento({"t": 1.23456, "tipo": "bpm", "bpm": 500})["bpm"], 220)
        self.assertEqual(limpiar_evento({"t": 1.23456, "tipo": "bpm", "bpm": 90})["t"], 1.235)
        self.assertNotIn("duracion", limpiar_evento({"tipo": "ejecutor", "numero": 1, "accion": "on"}))
        for roto in ({"tipo": "nada"}, {"tipo": "cue", "lista": "Show"}, {"tipo": "escena"},
                     {"tipo": "ejecutor", "numero": 99}, {"tipo": "ejecutor", "numero": 1, "accion": "x"},
                     {"tipo": "bpm"}):
            with self.assertRaises(ValueError, msg=roto):
                limpiar_evento(roto)

    def test_linea_ordena_y_topes(self):
        l = limpiar_linea({"bpm": 999, "division": 3, "audio": "x.mp3", "eventos": [
            {"id": "b", "t": 5, "tipo": "bpm", "bpm": 90}, {"id": "a", "t": 2, "tipo": "bpm", "bpm": 80},
            {"id": "a", "t": 9, "tipo": "bpm", "bpm": 70}]}, "Tema")
        self.assertEqual([e["t"] for e in l["eventos"]], [2, 5, 9])
        self.assertEqual(len({e["id"] for e in l["eventos"]}), 3, "ids repetidos: se cambian")
        self.assertEqual((l["bpm"], l["division"], l["compas"], l["grilla"]), (220, 1, 4, False))
        with self.assertRaises(ValueError):
            limpiar_linea({"audio": "../../config.json"}, "Tema")
        with self.assertRaises(ValueError):
            limpiar_linea({}, "  ")

    def test_cargar_descarta_lo_roto(self):
        _, _, _, _, _, lineas = armar()
        lineas.cargar({"activa": "no está", "lineas": [
            {"nombre": ""}, {"nombre": "Uno", "audio": "..\\malo.mp3", "eventos": [{"tipo": "nada"}, {"tipo": "bpm", "bpm": 90}]},
            {"nombre": "Uno"}]})
        self.assertEqual([x["nombre"] for x in lineas.estado()["lineas"]], ["Uno"])
        self.assertEqual(lineas.activa, "Uno")
        self.assertEqual(lineas.linea()["audio"], "", "un nombre de archivo raro no se usa")
        self.assertEqual(len(lineas.linea()["eventos"]), 1)

    def test_audio(self):
        self.assertTrue(audio_valido(".mp3", b"ID3\x04"))
        self.assertTrue(audio_valido(".mp3", b"\xff\xfb\x90"))
        self.assertTrue(audio_valido(".wav", WAV[:16]))
        self.assertTrue(audio_valido(".ogg", b"OggS\x00"))
        self.assertFalse(audio_valido(".mp3", b"MZ\x90\x00"))
        self.assertFalse(audio_valido(".exe", b"ID3"))
        self.assertEqual(nombre_archivo_audio("Mi Canción (Remix).MP3", "0123456789abcdef"),
                         "mi-cancion-remix-0123456789.mp3")
        with self.assertRaises(ValueError):
            nombre_archivo_audio("virus.exe", "00")

    def test_edicion(self):
        _, _, _, _, _, lineas = armar()
        lineas.crear("Otra")
        self.assertEqual(lineas.activa, "Otra")
        with self.assertRaises(ValueError):
            lineas.crear("Tema")
        lineas.guardar("Otra", {"nombre": "No cambia", "bpm": 128, "grilla": True,
                                "eventos": [{"t": 3, "tipo": "blackout"}]})
        self.assertEqual(lineas.linea("Otra")["bpm"], 128)
        self.assertIsNone(lineas.linea("No cambia"), "guardar no renombra")
        lineas.renombrar("Otra", "Segunda")
        self.assertEqual(lineas.activa, "Segunda")
        lineas.borrar("Segunda")
        self.assertEqual(lineas.activa, "Tema")


class PruebasReproduccion(unittest.TestCase):
    def setUp(self):
        self.reloj, self.r, self.ej, self.cues, self.motor, self.l = armar()

    def avanzar(self, hasta, paso_s=0.5, desde=0.0):
        """Simula la página: avisa el reloj cada «paso_s» segundos."""
        disparados, t = [], desde
        while t < hasta:
            t = min(hasta, t + paso_s)
            self.reloj.t += paso_s
            disparados += self.l.tiempo("Tema", t, True)["disparados"]
        return disparados

    def test_dispara_en_orden_y_una_sola_vez(self):
        res = self.l.tiempo("Tema", 0.0, True)
        self.assertEqual(res["disparados"], ["e0"], "lo del segundo 0 se dispara al arrancar")
        self.assertEqual(self.r.activa.nombre, "A")
        self.assertEqual(self.avanzar(25), ["e1", "e2"])
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.assertEqual(self.r.activa.nombre, "B", "la cue 2 pone la escena B")
        self.assertTrue(self.ej.ejecutor(2).activo)
        self.assertEqual(self.r.bpm, 100)
        self.assertEqual((self.cues.activa, self.cues.actual), ("Show", 1))
        self.reloj.t += 5
        self.assertIsNone(self.cues.revisar(), "la línea lleva el reloj: la espera de la cue no corre")
        self.assertEqual(self.avanzar(29.5, desde=25), [])

    def test_flash_se_suelta_solo(self):
        self.l.tiempo("Tema", 29.0, True, salto=True)
        self.assertTrue(self.ej.ejecutor(1).activo, "prendido a los 10 s")
        self.ej.ejecutor(1).activo = False                       # el operador lo apagó a mano
        self.l.tiempo("Tema", 30.5, True)
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.l.tiempo("Tema", 31.5, True)
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.l.tiempo("Tema", 32.1, True)
        self.assertFalse(self.ej.ejecutor(1).activo, "a los 2 s del flash vuelve a como estaba")

    def test_flash_sobre_un_ejecutor_prendido_lo_deja_prendido(self):
        self.l.tiempo("Tema", 29.0, True, salto=True)
        self.l.tiempo("Tema", 30.5, True)
        self.l.tiempo("Tema", 32.5, True)
        self.assertTrue(self.ej.ejecutor(1).activo)

    def test_blackout_y_bpm(self):
        self.l.tiempo("Tema", 39, True, salto=True)
        res = self.l.tiempo("Tema", 40.2, True)
        self.assertTrue(self.motor.blackout)
        self.assertTrue(res["blackout"], "avisa que cambió el blackout")
        self.l.tiempo("Tema", 41, True)
        self.assertFalse(self.l.tiempo("Tema", 42, True)["blackout"])
        self.l.tiempo("Tema", 44, True)
        self.l.tiempo("Tema", 46, True)
        self.assertFalse(self.motor.blackout)
        self.l.tiempo("Tema", 47.5, True)
        self.l.tiempo("Tema", 49.5, True)
        self.l.tiempo("Tema", 50.5, True)
        self.assertEqual(self.r.bpm, 128)
        self.assertFalse(self.r.bpm_auto)

    def test_saltar_adelante_arma_el_estado_sin_disparos(self):
        self.l.tiempo("Tema", 0.0, True)
        res = self.l.tiempo("Tema", 42.0, True, salto=True)
        self.assertEqual(res["disparados"], [], "nada se dispara de golpe")
        self.assertTrue(res["cambio"])
        self.assertEqual(self.r.activa.nombre, "B", "la escena que dejó la última cue")
        self.assertTrue(self.ej.ejecutor(1).activo, "prendido a los 10 s (el flash de los 30 ya pasó)")
        self.assertTrue(self.ej.ejecutor(2).activo, "lo prendió la cue 2")
        self.assertEqual(self.r.bpm, 100)
        self.assertTrue(self.motor.blackout, "blackout de los 40 s")
        self.assertEqual((self.cues.activa, self.cues.actual), ("Show", 1), "la cue en vivo queda marcada")
        self.assertEqual(self.l.tiempo("Tema", 44.0, True)["disparados"], [])
        self.assertEqual(self.l.tiempo("Tema", 45.2, True)["disparados"], ["e5"], "y después sigue normal")

    def test_saltar_atras_apaga_lo_que_todavia_no_paso(self):
        self.l.tiempo("Tema", 0.0, True)
        self.avanzar(25)
        self.l.tiempo("Tema", 5.0, True, salto=True)
        self.assertEqual(self.r.activa.nombre, "A")
        self.assertFalse(self.ej.ejecutor(1).activo)
        self.assertFalse(self.ej.ejecutor(2).activo, "lo usa la cue de los 20 s: todavía no")
        self.assertEqual(self.l.tiempo("Tema", 5.5, True)["disparados"], [])

    def test_salto_detectado_sin_aviso(self):
        """Pestaña dormida o reloj que vuelve atrás sin decirlo: igual es un salto."""
        self.l.tiempo("Tema", 0.0, True)
        self.assertEqual(self.l.tiempo("Tema", 55.0, True)["disparados"], [], "avance de 55 s = salto")
        self.assertEqual(self.r.bpm, 128)
        self.assertEqual(self.l.tiempo("Tema", 12.0, True)["disparados"], [], "hacia atrás = salto")
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.assertEqual(self.l.tiempo("Tema", 14.0, True)["disparados"], [], "avance de 2 s: normal")
        self.assertEqual(self.l.tiempo("Tema", 20.0, True)["disparados"], [], "6 s: salto (no dispara la cue)")
        self.assertEqual(self.r.activa.nombre, "B", "pero queda el estado de la cue de los 20 s")

    def test_pausa_no_dispara_y_reanuda_sin_perder(self):
        self.l.tiempo("Tema", 0.0, True)
        self.avanzar(9.9)
        res = self.l.tiempo("Tema", 10.05, False)                 # pausa justo después del evento
        self.assertEqual(res["disparados"], [])
        self.assertIsNone(self.l.sonando)
        self.assertFalse(self.ej.ejecutor(1).activo)
        self.assertEqual(self.l.tiempo("Tema", 10.05, True)["disparados"], ["e1"],
                         "al reanudar se dispara lo que quedó entre el último aviso y la pausa")

    def test_moverse_en_pausa_y_reanudar_es_un_salto(self):
        self.l.tiempo("Tema", 0.0, True)
        self.avanzar(5)
        self.l.tiempo("Tema", 5, False)
        self.l.tiempo("Tema", 35, False)                          # cursor movido en pausa: nada
        self.assertEqual(self.r.activa.nombre, "A")
        res = self.l.tiempo("Tema", 35, True)
        self.assertEqual(res["disparados"], [])
        self.assertEqual(self.r.activa.nombre, "B")

    def test_parar_y_volver_al_principio(self):
        self.l.tiempo("Tema", 0.0, True)
        self.avanzar(25)
        self.l.tiempo("Tema", 0.0, False)                         # Parar: pausa y vuelve a 0
        res = self.l.tiempo("Tema", 0.0, True)
        self.assertEqual(res["disparados"], ["e0"])
        self.assertFalse(self.ej.ejecutor(1).activo, "lo que prendió la línea se apaga al volver a empezar")
        self.assertEqual(self.r.activa.nombre, "A")

    def test_se_para_si_la_pagina_se_calla(self):
        self.l.tiempo("Tema", 29.0, True, salto=True)
        self.ej.ejecutor(1).activo = False
        self.l.tiempo("Tema", 30.2, True)
        self.assertTrue(self.ej.ejecutor(1).activo)
        self.reloj.t += 1
        self.assertIsNone(self.l.revisar())
        self.reloj.t += 5
        res = self.l.revisar()
        self.assertTrue(res and res["sonando"])
        self.assertIsNone(self.l.sonando)
        self.assertFalse(self.ej.ejecutor(1).activo, "el flash no queda prendido")

    def test_ejecutor_de_escena_y_avisos(self):
        self.l.guardar("Tema", {"eventos": [
            {"id": "x", "t": 1, "tipo": "ejecutor", "numero": 3, "accion": "on"},
            {"id": "y", "t": 2, "tipo": "ejecutor", "numero": 5, "accion": "on"},
            {"id": "z", "t": 3, "tipo": "cue", "lista": "Show", "cue": "9"},
            {"id": "w", "t": 4, "tipo": "escena", "escena": "No existe"}]})
        self.l.tiempo("Tema", 0, True)
        res = self.l.tiempo("Tema", 2.2, True)
        self.assertEqual(self.r.activa.nombre, "C", "un ejecutor de escena pone su escena")
        self.assertIn("vacío", " ".join(res["avisos"]))
        res = self.l.tiempo("Tema", 4.2, True)
        self.assertEqual(len(res["avisos"]), 2, "cue y escena que no existen: aviso, el show sigue")


class PruebasServidorLinea(unittest.IsolatedAsyncioTestCase):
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

    async def test_armar_subir_guardar_y_reproducir(self):
        ws = await self.cliente.ws_connect("/ws")
        estado = await self._esperar(ws, "estado")
        self.assertEqual(estado["lineas"]["lineas"], [])
        await ws.send_str(json.dumps({"tipo": "linea_crear", "nombre": "Tema 1"}))
        m = await self._esperar(ws, "lineas")
        self.assertEqual(m["lineas"]["activa"], "Tema 1")

        # subir la canción por HTTP: queda en la carpeta del show y en la línea
        r = await self.cliente.post("/linea/cancion", params={"linea": "Tema 1", "archivo": "Mi Tema.wav",
                                                               "duracion": "180.5"}, data=WAV)
        self.assertEqual(r.status, 200, await r.text())
        archivo = (await r.json())["archivo"]
        self.assertTrue((self.ruta.parent / "canciones" / archivo).is_file())
        m = await self._esperar(ws, "lineas")
        self.assertEqual((m["lineas"]["linea"]["audio"], m["lineas"]["linea"]["duracion"]), (archivo, 180.5))
        r = await self.cliente.get(f"/linea/cancion/{archivo}")
        self.assertEqual(await r.read(), WAV)
        r = await self.cliente.get(f"/linea/cancion/{archivo}", headers={"Range": "bytes=4-7"})
        self.assertEqual((r.status, await r.read()), (206, WAV[4:8]), "se puede pedir un tramo (saltar)")

        # guardar eventos: quedan en el archivo del show
        eventos = [{"id": "a", "t": 0, "tipo": "escena", "escena": "Marea"},
                   {"id": "b", "t": 1, "tipo": "escena", "escena": "Aurora"}]
        await ws.send_str(json.dumps({"tipo": "linea_guardar", "nombre": "Tema 1",
                                      "linea": {"eventos": eventos, "bpm": 128, "grilla": True}}))
        m = await self._esperar(ws, "lineas")
        self.assertEqual(len(m["lineas"]["linea"]["eventos"]), 2)
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(guardado["lineas"]["lineas"][0]["bpm"], 128)
        self.assertEqual(guardado["lineas"]["lineas"][0]["audio"], archivo)

        # reproducir: el reloj de la página dispara los eventos
        await ws.send_str(json.dumps({"tipo": "linea_tiempo", "nombre": "Tema 1", "t": 0, "reproduciendo": True}))
        m = await self._esperar(ws, "escenas")
        self.assertEqual(m["escenas"]["activa"], "Marea")
        m = await self._esperar(ws, "linea_vivo")
        self.assertEqual((m["sonando"], m["disparados"]), ("Tema 1", ["a"]))
        await ws.send_str(json.dumps({"tipo": "linea_tiempo", "nombre": "Tema 1", "t": 1.1, "reproduciendo": True}))
        m = await self._esperar(ws, "linea_vivo")
        self.assertEqual(m["disparados"], ["b"])
        self.assertEqual(self.c.reproductor.activa.nombre, "Aurora")
        await ws.send_str(json.dumps({"tipo": "linea_tiempo", "nombre": "Tema 1", "t": 1.2, "reproduciendo": False}))
        m = await self._esperar(ws, "linea_vivo")
        self.assertIsNone(m["sonando"])

        # errores: van sólo a quien los causó
        await ws.send_str(json.dumps({"tipo": "linea_guardar", "nombre": "Tema 1",
                                      "linea": {"eventos": [{"tipo": "ejecutor", "numero": 99}]}}))
        m = await self._esperar(ws, "error")
        self.assertIn("ejecutor", m["texto"])
        await ws.close()

    async def test_subida_rechazada(self):
        self.c.lineas.crear("Tema")
        r = await self.cliente.post("/linea/cancion", params={"linea": "Tema", "archivo": "x.exe"}, data=b"MZ")
        self.assertEqual(r.status, 400)
        r = await self.cliente.post("/linea/cancion", params={"linea": "Tema", "archivo": "x.mp3"}, data=b"MZ\x90")
        self.assertEqual(r.status, 400, "no es un mp3 de verdad")
        r = await self.cliente.post("/linea/cancion", params={"linea": "No hay", "archivo": "x.mp3"}, data=b"ID3")
        self.assertEqual(r.status, 404)
        r = await self.cliente.get("/linea/cancion/..%5Cconfig.json")
        self.assertEqual(r.status, 404)
        self.assertFalse((self.ruta.parent / "canciones").exists(), "nada rechazado quedó guardado")

    async def test_deshacer_vuelve_la_linea(self):
        self.c.lineas.crear("Tema")
        self.c.show["lineas"] = self.c.lineas.a_dict()
        self.c.guardar_show()
        self.c._ultima_version = None
        self.c.lineas.guardar("Tema", {"bpm": 90})
        self.c.show["lineas"] = self.c.lineas.a_dict()
        self.c.guardar_show()
        self.c.deshacer()
        self.assertEqual(self.c.lineas.linea("Tema")["bpm"], 120)


class PruebasExportar(unittest.TestCase):
    def test_nombres_de_audio_a_cualquier_profundidad(self):
        datos = {"lineas": {"lineas": [{"audio": "a-1.mp3"}]}, "montajes": {"x": {"show": {"lineas": [{"audio": "b-2.wav"}]}}},
                 "otra": ["c-3.ogg", "no es audio.mp3", "../d.mp3", 5]}
        self.assertEqual(nombres_de_audio(datos), {"a-1.mp3", "b-2.wav", "c-3.ogg"})

    def test_zip_ida_y_vuelta(self):
        linea = limpiar_linea({"audio": "tema-0123456789.wav", "audio_nombre": "Tema.wav", "bpm": 128,
                               "eventos": [{"t": 1, "tipo": "blackout"}]}, "Tema")
        datos = armar_zip(linea, WAV)
        vuelta, sonido = leer_zip(datos)
        self.assertEqual(vuelta, linea)
        self.assertEqual(sonido, ("tema-0123456789.wav", WAV))
        sin_audio, nada = leer_zip(armar_zip({**linea, "audio": ""}, None))
        self.assertIsNone(nada)
        self.assertEqual(sin_audio["bpm"], 128)

    def test_zip_roto_o_ajeno(self):
        def zip_con(archivos):
            salida = io.BytesIO()
            with zipfile.ZipFile(salida, "w") as zf:
                for nombre, contenido in archivos.items():
                    zf.writestr(nombre, contenido)
            return salida.getvalue()
        meta = lambda linea: json.dumps({"formato": FORMATO_EXPORTACION, "linea": linea})  # noqa: E731
        casos = {
            "no es zip": b"esto no es un zip",
            "sin json": zip_con({"otra.txt": "x"}),
            "json roto": zip_con({"linea.json": "{roto"}),
            "otro formato": zip_con({"linea.json": json.dumps({"formato": "otro", "linea": {}})}),
            "falta el audio": zip_con({"linea.json": meta({"nombre": "T", "audio": "t-1.mp3"})}),
            "audio falso": zip_con({"linea.json": meta({"nombre": "T", "audio": "t-1.mp3"}), "canciones/t-1.mp3": b"MZ\x90"}),
            "nombre con ruta": zip_con({"linea.json": meta({"nombre": "T", "audio": "../t.mp3"}), "../t.mp3": b"ID3"}),
        }
        for caso, datos in casos.items():
            with self.assertRaises(ValueError, msg=caso):
                leer_zip(datos)

    def test_importar_numera_si_ya_existe(self):
        _, _, _, _, _, lineas = armar()
        self.assertEqual(lineas.importar({"nombre": "Tema", "bpm": 90}), "Tema (2)")
        self.assertEqual(lineas.importar({"nombre": "Tema", "bpm": 90}), "Tema (3)")
        self.assertEqual(lineas.activa, "Tema (3)")
        largo = "x" * 40
        lineas.importar({"nombre": largo})
        self.assertEqual(lineas.importar({"nombre": largo}), "x" * 36 + " (2)", "sin pasarse de 40 letras")
        with self.assertRaises(ValueError):
            lineas.importar({"nombre": "Mala", "eventos": [{"tipo": "nada"}]})


class PruebasServidorExportar(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.c, self.motor = consola()
        self.ruta = self.c.ruta_show
        self.cliente = TestClient(TestServer(self.c.aplicacion()))
        await self.cliente.start_server()

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.ruta.parent, ignore_errors=True)

    async def _subir(self, linea, nombre="Tema.wav", datos=WAV):
        self.c._ultima_version = None                 # cada subida, su propia versión del show
        r = await self.cliente.post("/linea/cancion", params={"linea": linea, "archivo": nombre, "duracion": "60"}, data=datos)
        self.assertEqual(r.status, 200, await r.text())
        return (await r.json())["archivo"]

    async def test_exportar_e_importar(self):
        self.c.lineas.crear("Vals")
        archivo = await self._subir("Vals")
        self.c.lineas.guardar("Vals", {"bpm": 96, "eventos": [
            {"t": 1, "tipo": "escena", "escena": "Marea"}, {"t": 2, "tipo": "escena", "escena": "No existe"},
            {"t": 3, "tipo": "cue", "lista": "Otra lista", "cue": "1"}]})
        r = await self.cliente.get("/linea/exportar", params={"linea": "Vals"})
        self.assertEqual(r.status, 200)
        self.assertIn("Vals.zip", r.headers["Content-Disposition"])
        datos = await r.read()
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            self.assertEqual(sorted(zf.namelist()), ["canciones/" + archivo, "linea.json"])

        # en «otra PC»: sin la canción en la carpeta
        (self.ruta.parent / "canciones" / archivo).unlink()
        r = await self.cliente.post("/linea/importar", data=datos)
        self.assertEqual(r.status, 200, await r.text())
        res = await r.json()
        self.assertEqual(res["nombre"], "Vals (2)")
        self.assertEqual(res["avisos"], ["la escena «No existe»", "la lista de cues «Otra lista»"])
        self.assertEqual((self.ruta.parent / "canciones" / archivo).read_bytes(), WAV)
        importada = self.c.lineas.linea("Vals (2)")
        self.assertEqual((importada["audio"], importada["bpm"], len(importada["eventos"])), (archivo, 96, 3))
        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(guardado["lineas"]["activa"], "Vals (2)", "queda guardada en el show")

        # mismo nombre de archivo pero otro contenido: no se pisa, se guarda con su propia huella
        otro = WAV + b"distinto"
        (self.ruta.parent / "canciones" / archivo).write_bytes(otro)
        r = await self.cliente.post("/linea/importar", data=datos)
        nuevo = self.c.lineas.linea((await r.json())["nombre"])["audio"]
        self.assertNotEqual(nuevo, archivo)
        self.assertEqual((self.ruta.parent / "canciones" / archivo).read_bytes(), otro)
        self.assertEqual((self.ruta.parent / "canciones" / nuevo).read_bytes(), WAV)

        r = await self.cliente.get("/linea/exportar", params={"linea": "No hay"})
        self.assertEqual(r.status, 404)
        r = await self.cliente.post("/linea/importar", data=b"basura")
        self.assertEqual(r.status, 400)

    async def test_limpiar_canciones_sin_usar(self):
        canciones = self.ruta.parent / "canciones"
        self.c.lineas.crear("Uno")
        en_uso = await self._subir("Uno", "uno.wav", WAV + b"1")
        de_version = await self._subir("Uno", "vieja.wav", WAV + b"2")       # pisa a «uno»: queda en versiones
        await self._subir("Uno", "uno.wav", WAV + b"1")
        de_otro_show = "otro-0000000000.mp3"
        (canciones / de_otro_show).write_bytes(b"ID3")
        (self.ruta.parent / "otro show.json").write_text(json.dumps({"lineas": {"lineas": [{"audio": de_otro_show}]}}),
                                                         encoding="utf-8")
        suelta = "suelta-1111111111.ogg"
        (canciones / suelta).write_bytes(b"OggS")
        (canciones / "a-medias.wav.subiendo").write_bytes(b"x")              # subida en curso: no se toca
        vieja = canciones / "rota.wav.subiendo"
        vieja.write_bytes(b"x")
        os.utime(vieja, (time.time() - 7200, time.time() - 7200))

        r = await self.cliente.get("/linea/canciones/sin-usar")
        res = await r.json()
        self.assertEqual([a["archivo"] for a in res["archivos"]], ["rota.wav.subiendo", suelta])
        self.assertEqual(res["bytes"], 5)
        r = await self.cliente.post("/linea/canciones/limpiar")
        res = await r.json()
        self.assertEqual(sorted(res["movidas"]), ["rota.wav.subiendo", suelta])
        self.assertTrue((canciones / "papelera" / suelta).is_file(), "se mueve, no se borra")
        for queda in (en_uso, de_version, de_otro_show, "a-medias.wav.subiendo"):
            self.assertTrue((canciones / queda).is_file(), queda)
        r = await self.cliente.get("/linea/canciones/sin-usar")
        self.assertEqual((await r.json())["archivos"], [])


if __name__ == "__main__":
    unittest.main()
