"""Control remoto: OSC, VirtualDJ (OS2L), anuncio mDNS y configuración."""

import asyncio
import json
import shutil
import socket
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import os2l, osc  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo  # noqa: E402
from controldmx.escenas import Reproductor  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.remoto import (Remoto, buscar_escena, lista_escenas, normalizar_remoto,  # noqa: E402
                               os2l_a_acciones, osc_a_acciones)
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402


def contexto(blackout=False):
    r = Reproductor(lambda: [])
    r.poner_propias([{"nombre": "Entrada novios", "pasos": []}])
    primera = next(iter(r.escenas))
    r.poner_cola([{"nombre": primera, "duracion": 60}], True)
    return SimpleNamespace(motor=SimpleNamespace(blackout=blackout), reproductor=r), primera


def puerto_libre(tipo=socket.SOCK_STREAM) -> int:
    with socket.socket(socket.AF_INET, tipo) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PruebasOSC(unittest.TestCase):
    def test_armar_y_parsear(self):
        paquete = osc.armar("/dmx/ejecutor/3", 1, 0.5, "hola", True, b"\x01\x02")
        self.assertEqual(len(paquete) % 4, 0)
        (direccion, args), = osc.parsear(paquete)
        self.assertEqual(direccion, "/dmx/ejecutor/3")
        self.assertEqual(args[0], 1)
        self.assertAlmostEqual(args[1], 0.5)
        self.assertEqual(args[2:], ["hola", True, b"\x01\x02"])

    def test_relleno_exacto(self):
        # «/abc» mide 4: lleva 4 ceros de relleno; sin argumentos la lista de tipos es «,»
        paquete = osc.armar("/abc")
        self.assertEqual(paquete, b"/abc\0\0\0\0,\0\0\0")
        self.assertEqual(osc.parsear(paquete), [("/abc", [])])

    def test_bundle_anidado(self):
        adentro = osc.armar_bundle(osc.armar("/dmx/tap"), osc.armar("/dmx/master", 0.25))
        paquete = osc.armar_bundle(osc.armar("/dmx/blackout", 1), adentro)
        self.assertEqual([d for d, _ in osc.parsear(paquete)], ["/dmx/blackout", "/dmx/tap", "/dmx/master"])

    def test_paquetes_rotos(self):
        for malo in (b"", b"/ab", b"sin barra\0\0\0", osc.armar("/x", 1)[:-4]):
            with self.assertRaises(osc.OSCInvalido, msg=repr(malo)):
                osc.parsear(malo)

    def test_traduccion(self):
        ctx, primera = contexto()
        self.assertEqual(osc_a_acciones("/dmx/blackout", [], ctx), [{"tipo": "blackout", "valor": True}])
        self.assertEqual(osc_a_acciones("/dmx/blackout", [0], ctx), [{"tipo": "blackout", "valor": False}])
        self.assertEqual(osc_a_acciones("/dmx/tap", [1.0], ctx), [{"tipo": "tempo_tap"}])
        self.assertEqual(osc_a_acciones("/dmx/tap", [0.0], ctx), [], "soltar el botón no vuelve a marcar")
        self.assertEqual(osc_a_acciones("/dmx/escena/1", [], ctx), [{"tipo": "escena_activar", "nombre": primera}])
        self.assertEqual(osc_a_acciones("/dmx/escena", ["entrada NOVIOS"], ctx),
                         [{"tipo": "escena_activar", "nombre": "Entrada novios"}])
        self.assertEqual(osc_a_acciones("/dmx/escena/parar", [], ctx), [{"tipo": "escena_detener"}])
        self.assertEqual(osc_a_acciones("/dmx/ejecutor/2", [1], ctx), [{"tipo": "ejecutor_presionar", "numero": 2}])
        self.assertEqual(osc_a_acciones("/dmx/ejecutor/2", [0], ctx), [{"tipo": "ejecutor_soltar", "numero": 2}])
        self.assertEqual(len(osc_a_acciones("/dmx/ejecutor/2", [], ctx)), 2, "sin valor: aprieta y suelta")
        self.assertEqual(osc_a_acciones("/dmx/ejecutor/4/nivel", [0.5], ctx),
                         [{"tipo": "ejecutor_nivel", "numero": 4, "nivel": 128}])
        self.assertEqual(osc_a_acciones("/dmx/master", [1.0], ctx), [{"tipo": "gran_master", "valor": 255}])
        self.assertEqual(osc_a_acciones("/dmx/master", [51], ctx), [{"tipo": "gran_master", "valor": 51}])
        self.assertEqual(osc_a_acciones("/dmx/bpm", [500], ctx), [{"tipo": "escena_ajustes", "bpm": 220.0}])
        self.assertEqual(osc_a_acciones("/dmx/cue/go", [], ctx), [{"tipo": "cue_go"}])
        self.assertEqual(osc_a_acciones("/dmx/cue/atras", [1], ctx), [{"tipo": "cue_atras"}])
        self.assertEqual(osc_a_acciones("/otra/cosa", [1], ctx), [])

    def test_lista_de_escenas(self):
        ctx, primera = contexto()
        lista = lista_escenas(ctx.reproductor)
        self.assertEqual(lista[:2], [primera, "Entrada novios"])
        self.assertEqual(len(lista), len(set(lista)), "sin repetidas")
        self.assertEqual(buscar_escena(ctx.reproductor, "2"), "Entrada novios")
        self.assertIsNone(buscar_escena(ctx.reproductor, "9999"))


class PruebasOS2L(unittest.TestCase):
    def test_json_pegados_y_partidos(self):
        d = os2l.Decodificador()
        a = b'{"evt":"beat","change":true,"pos":4,"bpm":128.0}{"evt":"btn","name":"tap","state":"on"}'
        self.assertEqual([e["evt"] for e in d.alimentar(a)], ["beat", "btn"])
        self.assertEqual(d.alimentar(b'\r\n{"evt":"btn","na'), [])
        self.assertEqual(d.alimentar(b'me":"go","state":"on"}\n'), [{"evt": "btn", "name": "go", "state": "on"}])
        self.assertEqual(d.alimentar(b'basura {"evt":"cmd","id":1,"param":50}'), [{"evt": "cmd", "id": 1, "param": 50}])

    def test_feedback(self):
        self.assertEqual(json.loads(os2l.feedback("blackout", True)),
                         {"evt": "feedback", "name": "blackout", "page": "", "state": "on"})

    def test_botones_y_comandos(self):
        ctx, primera = contexto()
        btn = lambda nombre, estado="on": os2l_a_acciones({"evt": "btn", "name": nombre, "state": estado}, ctx)  # noqa: E731
        self.assertEqual(btn("Blackout"), [{"tipo": "blackout", "valor": True}])
        self.assertEqual(btn("blackout", "off"), [{"tipo": "blackout", "valor": False}])
        self.assertEqual(btn("TAP"), [{"tipo": "tempo_tap"}])
        self.assertEqual(btn("tap", "off"), [])
        self.assertEqual(btn("Go"), [{"tipo": "cue_go"}])
        self.assertEqual(btn("atrás"), [{"tipo": "cue_atras"}])
        self.assertEqual(btn("ejecutor 3"), [{"tipo": "ejecutor_presionar", "numero": 3}])
        self.assertEqual(btn("ejecutor 3", "off"), [{"tipo": "ejecutor_soltar", "numero": 3}])
        self.assertEqual(btn("escena entrada novios"), [{"tipo": "escena_activar", "nombre": "Entrada novios"}])
        self.assertEqual(btn("escena 1"), [{"tipo": "escena_activar", "nombre": primera}])
        self.assertEqual(btn(primera.upper()), [{"tipo": "escena_activar", "nombre": primera}])
        self.assertEqual(btn("cualquier cosa"), [])
        cmd = lambda i, p: os2l_a_acciones({"evt": "cmd", "id": i, "param": p}, ctx)  # noqa: E731
        self.assertEqual(cmd(0, 100.0), [{"tipo": "gran_master", "valor": 255}])
        self.assertEqual(cmd(2, 50), [{"tipo": "ejecutor_nivel", "numero": 2, "nivel": 128}])
        self.assertEqual(cmd(99, 50), [])

    def test_golpe_exacto(self):
        reloj = [100.0]
        r = Reproductor(lambda: [], reloj=lambda: reloj[0])
        reloj[0] = 100.37
        self.assertTrue(r.seguir_golpe(128.0, pos=9))
        self.assertEqual(r.bpm, 128.0)
        golpe = r.golpe_en(reloj[0])
        self.assertAlmostEqual(golpe, round(golpe), places=9)
        self.assertEqual(round(golpe) % 4, 1, "el compás queda alineado con VirtualDJ")
        reloj[0] += 60 / 128 * 0.9                         # el próximo golpe llega un poco antes
        r.seguir_golpe(128.0, pos=10)
        self.assertAlmostEqual(r.golpe_en(reloj[0]) % 4, 2.0, places=9)
        self.assertFalse(r.seguir_golpe(0, pos=11), "BPM 0 (tema parado) no cambia nada")
        self.assertEqual(r.bpm, 128.0)


class PruebasMDNS(unittest.TestCase):
    def consulta(self, nombre, tipo=12, unicast=False):
        cuerpo = os2l._nombre_dns(nombre) + struct.pack(">HH", tipo, 1 | (0x8000 if unicast else 0))
        return struct.pack(">HHHHHH", 7, 0, 1, 0, 0, 0) + cuerpo

    def test_pregunta_y_respuesta(self):
        anuncio = os2l.AnuncioOS2L(7777, ["192.168.1.20"], instancia="ControlDMX prueba")
        preguntas, fin = os2l.preguntas(self.consulta("_os2l._tcp.local"), con_fin=True)
        self.assertEqual(preguntas, [("_os2l._tcp.local", 12, False)])
        self.assertTrue(anuncio.nos_preguntan(preguntas))
        self.assertFalse(anuncio.nos_preguntan(os2l.preguntas(self.consulta("_http._tcp.local"))))
        r = anuncio.respuesta()
        ident, banderas, qd, an = struct.unpack_from(">HHHH", r)
        self.assertEqual((banderas, qd, an), (0x8400, 0, 4))
        self.assertEqual(os2l.preguntas(r), [], "una respuesta no se contesta")
        self.assertIn(struct.pack(">HHH", 0, 0, 7777), r)
        self.assertIn(socket.inet_aton("192.168.1.20"), r)

    def test_nombres_comprimidos(self):
        # pregunta con puntero al nombre de otra pregunta (compresión DNS)
        primera = os2l._nombre_dns("_os2l._tcp.local")
        datos = (struct.pack(">HHHHHH", 0, 0, 2, 0, 0, 0) + primera + struct.pack(">HH", 12, 1)
                 + b"\x03otr\xc0\x0c" + struct.pack(">HH", 1, 1))
        self.assertEqual([n for n, _t, _u in os2l.preguntas(datos)], ["_os2l._tcp.local", "otr._os2l._tcp.local"])


class PruebasConfig(unittest.TestCase):
    def test_normalizar(self):
        cfg = normalizar_remoto(None)
        self.assertEqual((cfg["puerto_os2l"], cfg["puerto_osc"], cfg["red"]), (7777, 9000, False))
        self.assertEqual(normalizar_remoto({"puerto_osc": "9100", "otra": 1})["puerto_osc"], 9100)
        for malo in ({"puerto_osc": 80}, {"puerto_os2l": "x"}):
            with self.assertRaises(ValueError):
                normalizar_remoto(malo)


class PruebasEnVivo(unittest.IsolatedAsyncioTestCase):
    """OSC y OS2L de verdad en 127.0.0.1 contra una consola de prueba."""

    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        ruta = self.carpeta / "show.json"
        shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
        show = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
        show.setdefault("escenario", ejemplo())
        self.ruta_config = self.carpeta / "config.json"
        self.ruta_config.write_text(json.dumps({"salida": "ninguna", "tasa": 8}), encoding="utf-8")
        self.consola = Consola(Motor(), SalidaNula(), patch, ruta, show, config={"salida": "ninguna"},
                               ruta_config=self.ruta_config)
        self.puerto_osc, self.puerto_os2l = puerto_libre(socket.SOCK_DGRAM), puerto_libre()
        self.remoto = Remoto(self.consola, {}, ruta_config=self.ruta_config,
                             pisar={"puerto_osc": self.puerto_osc, "puerto_os2l": self.puerto_os2l})
        self.remoto.anunciar = False
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def esperar(self, condicion, segundos=3.0):
        for _ in range(int(segundos / 0.02)):
            if condicion():
                return True
            await asyncio.sleep(0.02)
        return False

    async def test_osc_por_udp(self):
        self.assertTrue(self.remoto.estado_osc["escuchando"], self.remoto.estado_osc)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(osc.armar_bundle(osc.armar("/dmx/blackout", 1), osc.armar("/dmx/master", 0.5)),
                     ("127.0.0.1", self.puerto_osc))
        self.assertTrue(await self.esperar(lambda: self.consola.motor.blackout))
        self.assertTrue(await self.esperar(lambda: self.consola.motor.gran_master == 128))
        self.assertEqual(self.remoto.estado_osc["paquetes"], 2)

    async def test_virtualdj_por_tcp(self):
        lector, escritor = await asyncio.open_connection("127.0.0.1", self.puerto_os2l)
        escritor.write(b'{"evt":"beat","change":true,"pos":8,"bpm":126.0,"strength":90}'
                       b'{"evt":"btn","name":"blackout","page":"","state":"on"}')
        await escritor.drain()
        respuesta = json.loads(await asyncio.wait_for(lector.read(200), 3))
        self.assertEqual(respuesta, {"evt": "feedback", "name": "blackout", "page": "", "state": "on"})
        self.assertTrue(await self.esperar(lambda: self.consola.motor.blackout))
        self.assertEqual(self.consola.reproductor.bpm, 126.0)
        self.assertEqual(self.remoto.estado_os2l["conexiones"], 1)
        escritor.close()
        self.assertTrue(await self.esperar(lambda: self.remoto.estado_os2l["conexiones"] == 0))

    async def test_ventana_remoto_y_config_guardada(self):
        ws = await self.cliente.ws_connect("/ws")
        await ws.send_json({"tipo": "remoto_info"})
        for _ in range(20):
            m = json.loads((await ws.receive(timeout=5)).data)
            if m["tipo"] == "remoto":
                break
        self.assertEqual(m["osc"]["puerto"], self.puerto_osc)
        self.assertTrue(any(d.startswith("/dmx/cue/go") for d, _ in m["direcciones_osc"]))
        await ws.send_json({"tipo": "remoto_config", "puerto_osc": 9123, "os2l_tempo": False})
        self.assertTrue(await self.esperar(lambda: self.remoto.config["puerto_osc"] == 9123))
        guardada = json.loads(self.ruta_config.read_text(encoding="utf-8"))
        self.assertEqual(guardada["remoto"]["puerto_osc"], 9123)
        self.assertEqual(guardada["salida"], "ninguna", "lo de Conexión sigue ahí")
        # al cambiar la tasa (Conexión) no se pierde lo del control remoto
        self.consola.guardar_config()
        self.assertEqual(json.loads(self.ruta_config.read_text(encoding="utf-8"))["remoto"]["puerto_osc"], 9123)
        await ws.close()

    async def test_pagina_del_celular(self):
        r = await self.cliente.get("/movil")
        self.assertEqual(r.status, 200)
        self.assertIn("movil.js", await r.text())


if __name__ == "__main__":
    unittest.main()
