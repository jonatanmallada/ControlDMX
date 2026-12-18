"""Pruebas de integración sin equipos, todo en 127.0.0.1 (2026-12-18).

- sACN (ANSI E1.31-2018): paquetes reales por UDP, validados byte a byte contra la norma
  con un lector independiente del que los arma (preámbulo, vectores, CID, prioridad,
  secuencia, universo, DMP, fin de transmisión) y la dirección multicast 239.255.alto.bajo.
- Art-Net 4 (ArtDmx): ídem contra la especificación de Artistic Licence.
- OSC 1.0: paquetes reales por UDP como los mandan TouchOSC, Companion y QLab.
- OS2L (os2l.org): un VirtualDJ falso por TCP que manda golpes, botones y comandos.
"""

import asyncio
import json
import shutil
import socket
import struct
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx import osc  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.remoto import Remoto  # noqa: E402
from controldmx.salidas import SalidaArtNet, SalidaNula, SalidaSacn, crear_salidas_red  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402

LOCAL = "127.0.0.1"


def receptor_udp(timeout=2.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((LOCAL, 0))
    s.settimeout(timeout)
    return s, s.getsockname()[1]


def recibir(s, cantidad, tope=3.0):
    paquetes, fin = [], time.monotonic() + tope
    while len(paquetes) < cantidad and time.monotonic() < fin:
        try:
            paquetes.append(s.recvfrom(2048))
        except socket.timeout:
            break
    return paquetes


# --------------------------------------------------------------------- sACN

def leer_e131(p: bytes) -> dict:
    """Lector E1.31-2018 (tabla 4-1, paquete de datos), escrito aparte a partir de la norma."""
    assert len(p) >= 126, "paquete corto"
    preambulo, postambulo = struct.unpack_from(">HH", p, 0)
    ident = p[4:16]
    fl_raiz, vector_raiz = struct.unpack_from(">HI", p, 16)
    cid = uuid.UUID(bytes=p[22:38])
    fl_trama, vector_trama = struct.unpack_from(">HI", p, 38)
    nombre = p[44:108]
    prioridad, sincro, secuencia, opciones, universo = struct.unpack_from(">BHBBH", p, 108)
    fl_dmp, vector_dmp, tipo_dir, primera, incremento, cantidad = struct.unpack_from(">HBBHHH", p, 115)
    return {
        "preambulo": preambulo, "postambulo": postambulo, "ident": ident,
        "fl_raiz": fl_raiz, "vector_raiz": vector_raiz, "cid": cid,
        "fl_trama": fl_trama, "vector_trama": vector_trama,
        "nombre": nombre, "prioridad": prioridad, "sincro": sincro, "secuencia": secuencia,
        "opciones": opciones, "universo": universo,
        "fl_dmp": fl_dmp, "vector_dmp": vector_dmp, "tipo_dir": tipo_dir, "primera": primera,
        "incremento": incremento, "cantidad": cantidad, "codigo_inicio": p[125], "datos": p[126:],
    }


class PruebasSacnPorRed(unittest.TestCase):
    CID = "5e1a7b3c-1234-4cde-8f00-0123456789ab"

    def salida(self, valores, universo=7, **extra):
        s, puerto = receptor_udp()
        self.addCleanup(s.close)
        sacn = SalidaSacn(lambda: valores[0], universo=universo, destino=LOCAL, cid=self.CID, tasa=40, **extra)
        sacn.PUERTO = puerto                          # el 5568 real no se toca en las pruebas
        return sacn, s

    def validar(self, p: bytes, universo: int, prioridad=100, nombre="ControlDMX"):
        d = leer_e131(p)
        n = len(p)
        self.assertEqual(n, 638, "512 canales: 638 bytes")
        self.assertEqual((d["preambulo"], d["postambulo"]), (0x0010, 0x0000))
        self.assertEqual(d["ident"], b"ASC-E1.17\x00\x00\x00")
        # banderas 0x7 en el nibble alto; el largo cuenta desde el byte de banderas de cada capa
        self.assertEqual(d["fl_raiz"], 0x7000 | (n - 16))
        self.assertEqual(d["vector_raiz"], 0x00000004, "VECTOR_ROOT_E131_DATA")
        self.assertEqual(d["cid"], uuid.UUID(self.CID))
        self.assertEqual(d["fl_trama"], 0x7000 | (n - 38))
        self.assertEqual(d["vector_trama"], 0x00000002, "VECTOR_E131_DATA_PACKET")
        self.assertEqual(d["nombre"].split(b"\0")[0].decode("utf-8"), nombre)
        self.assertEqual(d["nombre"][-1], 0, "el nombre de origen termina en cero")
        self.assertEqual(d["prioridad"], prioridad)
        self.assertEqual(d["sincro"], 0, "sin sincronización")
        self.assertEqual(d["universo"], universo)
        self.assertEqual(d["fl_dmp"], 0x7000 | (n - 115))
        self.assertEqual(d["vector_dmp"], 0x02, "VECTOR_DMP_SET_PROPERTY")
        self.assertEqual(d["tipo_dir"], 0xA1)
        self.assertEqual((d["primera"], d["incremento"]), (0x0000, 0x0001))
        self.assertEqual(d["cantidad"], 513, "código de inicio + 512")
        self.assertEqual(d["codigo_inicio"], 0x00)
        return d

    def test_paquetes_reales_y_fin_de_transmision(self):
        valores = [bytes([255, 1, 2]) + bytes(509)]
        sacn, s = self.salida(valores, universo=7, prioridad=150)
        sacn.iniciar()
        try:
            primeros = recibir(s, 1)
            valores[0] = bytes([10, 20, 30]) + bytes(509)        # cambia: sale enseguida
            segundos = recibir(s, 1)
        finally:
            sacn.cerrar()
        finales = recibir(s, 5)
        paquetes = [p for p, _ in primeros + segundos + finales]
        self.assertGreaterEqual(len(paquetes), 6)
        datos = [self.validar(p, 7, prioridad=150) for p in paquetes]
        self.assertEqual(datos[0]["datos"][:3], bytes([255, 1, 2]))
        self.assertEqual(datos[1]["datos"][:3], bytes([10, 20, 30]))
        secuencias = [d["secuencia"] for d in datos]
        self.assertTrue(all((b - a) % 256 == 1 for a, b in zip(secuencias, secuencias[1:])), secuencias)
        # al cerrar: todo a cero y tres paquetes con «Stream_Terminated» (bit 6 de las opciones)
        self.assertEqual([d["opciones"] & 0x40 for d in datos[-3:]], [0x40] * 3)
        self.assertEqual(datos[-4]["opciones"] & 0x40, 0)
        self.assertEqual(datos[-4]["datos"], bytes(512))
        self.assertTrue(all(d["opciones"] & 0x80 == 0 for d in datos), "nunca «preview»")

    def test_mantiene_vivo_sin_cambios(self):
        valores = [bytes(512)]
        sacn, s = self.salida(valores)
        sacn.MANTENER = 0.2
        sacn.iniciar()
        try:
            paquetes = recibir(s, 3, tope=2.0)
        finally:
            sacn.cerrar()
        self.assertEqual(len(paquetes), 3, "sin cambios igual manda (los nodos sueltan a los 2,5 s)")

    def test_secuencia_da_la_vuelta(self):
        sacn = SalidaSacn(lambda: bytes(512), universo=1, cid=self.CID, enviar=lambda d: None)
        sacn._secuencia = 254
        seq = [leer_e131(sacn.paquete(bytes(512)))["secuencia"] for _ in range(4)]
        self.assertEqual(seq, [254, 255, 0, 1])

    def test_nombre_de_origen_largo_y_con_acentos(self):
        sacn = SalidaSacn(lambda: bytes(512), universo=1, cid=self.CID, enviar=lambda d: None,
                          origen="Consola " + "ñ" * 40)
        nombre = leer_e131(sacn.paquete(bytes(512)))["nombre"]
        self.assertEqual(nombre[-1], 0)
        nombre.split(b"\0")[0].decode("utf-8")              # no queda una letra cortada a la mitad

    def test_multicast_del_universo(self):
        for universo, ip in ((1, "239.255.0.1"), (255, "239.255.0.255"), (256, "239.255.1.0"),
                             (63999, "239.255.249.255")):
            self.assertEqual(SalidaSacn.multicast(universo), ip)
        enviados = []
        sacn = SalidaSacn(lambda: bytes(512), universo=258, cid=self.CID)
        sacn._sock.close()
        sacn._sock = type("S", (), {"sendto": lambda _s, d, a: enviados.append(a), "close": lambda _s: None})()
        sacn._enviar(sacn.paquete(bytes(512)))
        self.assertEqual(enviados, [("239.255.1.2", 5568)])

    def test_multicast_de_verdad_en_loopback(self):
        """Grupo 239.255.0.9 sólo por la placa de loopback (no sale a la red)."""
        libre, puerto = receptor_udp()
        libre.close()
        r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(r.close)
        r.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        r.settimeout(1.0)
        try:
            r.bind((LOCAL, puerto))
            r.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                         socket.inet_aton("239.255.0.9") + socket.inet_aton(LOCAL))
        except OSError as exc:
            self.skipTest(f"sin multicast en loopback: {exc}")
        sacn = SalidaSacn(lambda: bytes([7]) + bytes(511), universo=9, cid=self.CID)
        sacn._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(LOCAL))
        sacn._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        sacn.PUERTO = puerto
        try:
            sacn._enviar(sacn.paquete(bytes([7]) + bytes(511)))
            p, _ = r.recvfrom(2048)
        except (OSError, socket.timeout) as exc:
            self.skipTest(f"este Windows no entrega multicast por loopback: {exc}")
        finally:
            sacn._sock.close()
        self.assertEqual(self.validar(p, 9)["datos"][0], 7)

    def test_desde_la_configuracion(self):
        s, puerto = receptor_udp()
        self.addCleanup(s.close)
        cfg = {"universos": {"2": {"sacn": True, "sacn_ip": LOCAL, "sacn_universo": 300, "sacn_prioridad": 120}},
               "sacn_cid": self.CID}
        red = crear_salidas_red(cfg, lambda u: (lambda: bytes([u]) + bytes(511)))
        self.assertEqual(len(red), 1)
        red[0].PUERTO = puerto
        red[0].iniciar()
        try:
            (p, _), = recibir(s, 1)
        finally:
            red[0].cerrar()
        d = self.validar(p, 300, prioridad=120)
        self.assertEqual(d["datos"][0], 2, "sale el universo 2 de la consola")


# ------------------------------------------------------------------ Art-Net

def leer_artdmx(p: bytes) -> dict:
    """Art-Net 4, ArtDmx (OpCode 0x5000), leído según la especificación."""
    ident = p[0:8]
    opcode = struct.unpack_from("<H", p, 8)[0]           # OpCode va en little-endian
    ver_hi, ver_lo, secuencia, fisico, sub_uni, net = struct.unpack_from("BBBBBB", p, 10)
    largo = struct.unpack_from(">H", p, 16)[0]           # Length va en big-endian
    return {"ident": ident, "opcode": opcode, "version": (ver_hi << 8) | ver_lo, "secuencia": secuencia,
            "fisico": fisico, "puerto_direccion": ((net & 0x7F) << 8) | sub_uni, "net": net,
            "largo": largo, "datos": p[18:18 + largo], "total": len(p)}


class PruebasArtNetPorRed(unittest.TestCase):
    def test_artdmx_real(self):
        s, puerto = receptor_udp()
        self.addCleanup(s.close)
        valores = [bytes([1, 2, 3]) + bytes(509)]
        an = SalidaArtNet(LOCAL, lambda: valores[0], universo=0x1234, tasa=40)
        an.PUERTO = puerto
        an.iniciar()
        try:
            uno = recibir(s, 1)
            valores[0] = bytes([9]) + bytes(511)
            dos = recibir(s, 1)
        finally:
            an.cerrar()
        ultimo = recibir(s, 1)
        datos = [leer_artdmx(p) for p, _ in uno + dos + ultimo]
        self.assertEqual(len(datos), 3)
        for d in datos:
            self.assertEqual(d["ident"], b"Art-Net\x00")
            self.assertEqual(d["opcode"], 0x5000)
            self.assertEqual(d["version"], 14)
            self.assertEqual(d["fisico"], 0)
            self.assertEqual(d["puerto_direccion"], 0x1234, "Net 0x12, SubUni 0x34")
            self.assertEqual(d["net"] & 0x80, 0, "Net usa 7 bits")
            self.assertEqual(d["largo"], 512)
            self.assertEqual(d["largo"] % 2, 0, "el largo tiene que ser par")
            self.assertEqual(d["total"], 18 + 512)
            self.assertNotEqual(d["secuencia"], 0, "0 desactiva el reordenamiento: se usa 1..255")
        self.assertEqual(datos[0]["datos"][:3], bytes([1, 2, 3]))
        self.assertEqual(datos[1]["datos"][0], 9)
        self.assertEqual(datos[2]["datos"], bytes(512), "al cerrar, a negro")

    def test_secuencia_1_a_255(self):
        an = SalidaArtNet(LOCAL, lambda: bytes(512), enviar=lambda d: None)
        an._secuencia = 254
        seq = [leer_artdmx(an.paquete(bytes(512)))["secuencia"] for _ in range(3)]
        self.assertEqual(seq, [255, 1, 2])

    def test_universo_tope_15_bits(self):
        cfg = {"universos": {"1": {"artnet": True, "artnet_ip": LOCAL, "artnet_universo": 99999}}}
        an, = crear_salidas_red(cfg, lambda u: (lambda: bytes(512)))
        an._sock.close()
        self.assertEqual(leer_artdmx(an.paquete(bytes(512)))["puerto_direccion"], 32767)


# ------------------------------------------------------- OSC y OS2L en vivo

class ConConsola(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        ruta = self.carpeta / "show.json"
        shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
        show = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
        show.setdefault("escenario", ejemplo())
        ruta_config = self.carpeta / "config.json"
        ruta_config.write_text(json.dumps({"salida": "ninguna"}), encoding="utf-8")
        self.consola = Consola(Motor(), SalidaNula(), patch, ruta, show, config={"salida": "ninguna"},
                               ruta_config=ruta_config)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u, socket.socket() as t:
            u.bind((LOCAL, 0))
            t.bind((LOCAL, 0))
            self.puerto_osc, self.puerto_os2l = u.getsockname()[1], t.getsockname()[1]
        self.remoto = Remoto(self.consola, {}, ruta_config=ruta_config,
                             pisar={"puerto_osc": self.puerto_osc, "puerto_os2l": self.puerto_os2l})
        self.remoto.anunciar = False                  # sin mDNS: no se anuncia nada en la red
        from aiohttp.test_utils import TestClient, TestServer
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()
        self.consola.ejecutores.configurar(2, tipo="accion", modo="flash", datos={"accion": "estrobo"})

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def esperar(self, condicion, segundos=3.0):
        for _ in range(int(segundos / 0.02)):
            if condicion():
                return True
            await asyncio.sleep(0.02)
        return False


class PruebasOSCPorUDP(ConConsola):
    def mandar(self, *paquetes):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for p in paquetes:
                s.sendto(p, (LOCAL, self.puerto_osc))

    async def test_el_servidor_escucha_solo_en_loopback(self):
        sock = self.remoto._osc.get_extra_info("socket")
        self.assertEqual(sock.getsockname()[0], LOCAL)

    async def test_touchosc_boton_flash(self):
        ej = self.consola.ejecutores.ejecutor(2)
        self.mandar(osc.armar("/dmx/ejecutor/2", 1.0))
        self.assertTrue(await self.esperar(lambda: ej.activo))
        self.mandar(osc.armar("/dmx/ejecutor/2", 0.0))
        self.assertTrue(await self.esperar(lambda: not ej.activo))

    async def test_companion_tipos_variados(self):
        # Companion manda enteros; QLab, textos; algunos mandan T/F
        self.mandar(osc.armar("/dmx/master", 64), osc.armar("/dmx/blackout", True))
        self.assertTrue(await self.esperar(lambda: self.consola.motor.gran_master == 64))
        self.assertTrue(await self.esperar(lambda: self.consola.motor.blackout))
        self.mandar(osc.armar("/dmx/blackout", False))
        self.assertTrue(await self.esperar(lambda: not self.consola.motor.blackout))
        self.mandar(osc.armar("/dmx/bpm", "126,5"))
        self.assertTrue(await self.esperar(lambda: abs(self.consola.reproductor.bpm - 126.5) < 0.01))

    async def test_escena_por_nombre_e_indice(self):
        nombre = next(iter(self.consola.reproductor.escenas))
        self.mandar(osc.armar("/dmx/escena", nombre.upper()))
        self.assertTrue(await self.esperar(
            lambda: self.consola.reproductor.activa is not None and self.consola.reproductor.activa.nombre == nombre))
        self.mandar(osc.armar("/dmx/escena/parar"))
        self.assertTrue(await self.esperar(lambda: self.consola.reproductor.activa is None))

    async def test_mensaje_sin_lista_de_tipos_y_bundle_con_hora(self):
        # OSC 1.0 viejo: sin «,»; y un bundle con hora real (se ejecuta al llegar)
        viejo = b"/dmx/tap\0\0\0\0"
        hora = struct.pack(">II", int(time.time()) + 2208988800, 0)
        bundle = b"#bundle\0" + hora + struct.pack(">i", len(m := osc.armar("/dmx/master", 1.0))) + m
        antes = self.remoto.estado_osc["paquetes"]
        self.mandar(viejo, bundle)
        self.assertTrue(await self.esperar(lambda: self.consola.motor.gran_master == 255))
        self.assertTrue(await self.esperar(lambda: self.remoto.estado_osc["paquetes"] == antes + 2))

    async def test_paquete_roto_no_frena_nada(self):
        self.mandar(b"/dmx/blackout\0\0\0,i\0\0\0\0", osc.armar("/dmx/master", 0.5))
        self.assertTrue(await self.esperar(lambda: self.consola.motor.gran_master == 128))
        self.assertIn("inválido", self.remoto.estado_osc["error"])
        self.assertFalse(self.consola.motor.blackout)


class PruebasVirtualDJFalso(ConConsola):
    """Un cliente que se porta como VirtualDJ: se conecta por TCP y manda JSON sueltos,
    sin separador, con los campos de os2l.org (beat: change/pos/bpm/strength; btn:
    name/page/state; cmd: id/param en %)."""

    async def conectar(self):
        lector, escritor = await asyncio.open_connection(LOCAL, self.puerto_os2l)
        self.addAsyncCleanup(self.cerrar, escritor)
        await self.esperar(lambda: self.remoto.estado_os2l["conexiones"] == 1)
        return lector, escritor

    @staticmethod
    async def cerrar(escritor):
        escritor.close()
        try:
            await escritor.wait_closed()
        except (ConnectionError, OSError):
            pass

    @staticmethod
    async def mandar(escritor, *eventos, pegados=True):
        datos = [json.dumps(e, separators=(",", ":")).encode() for e in eventos]
        escritor.write(b"".join(datos) if pegados else b"\r\n".join(datos) + b"\r\n")
        await escritor.drain()

    async def test_golpes_a_128_y_frase_alineada(self):
        _, escritor = await self.conectar()
        r = self.consola.reproductor
        periodo = 60 / 128
        for pos in range(29, 34):                       # cruza el borde de frase del golpe 32
            await self.mandar(escritor, {"evt": "beat", "change": pos == 29, "pos": pos, "bpm": 128.0,
                                         "strength": 80.0})
            await asyncio.sleep(periodo)
        await asyncio.sleep(0.05)
        self.assertEqual(r.bpm, 128.0)
        golpe = r.golpe_en(time.monotonic() - 0.05 - periodo)     # cuando llegó el pos 33
        self.assertAlmostEqual(golpe % 16, 1.0, delta=0.15, msg="pos 33 cae en el tiempo 2 de la frase")
        self.assertFalse(r.bpm_auto, "con VirtualDJ el micrófono se apaga")
        self.assertEqual(self.remoto.estado_os2l["bpm"], 128.0)

    async def test_tema_parado_no_rompe_el_tempo(self):
        _, escritor = await self.conectar()
        await self.mandar(escritor, {"evt": "beat", "change": True, "pos": 0, "bpm": 124.0})
        self.assertTrue(await self.esperar(lambda: self.consola.reproductor.bpm == 124.0))
        await self.mandar(escritor, {"evt": "beat", "change": True, "pos": 0, "bpm": 0.0})
        await asyncio.sleep(0.1)
        self.assertEqual(self.consola.reproductor.bpm, 124.0)

    async def test_botones_con_feedback_y_paginas(self):
        lector, escritor = await self.conectar()
        ej = self.consola.ejecutores.ejecutor(2)
        await self.mandar(escritor, {"evt": "btn", "name": "ejecutor 2", "page": "*", "state": "on"}, pegados=False)
        respuesta = json.loads((await asyncio.wait_for(lector.readuntil(b"}"), 3)).decode())
        self.assertEqual(respuesta, {"evt": "feedback", "name": "ejecutor 2", "page": "*", "state": "on"})
        self.assertTrue(await self.esperar(lambda: ej.activo))
        await self.mandar(escritor, {"evt": "btn", "name": "ejecutor 2", "page": "*", "state": "off"})
        respuesta = json.loads((await asyncio.wait_for(lector.readuntil(b"}"), 3)).decode())
        self.assertEqual(respuesta["state"], "off")
        self.assertTrue(await self.esperar(lambda: not ej.activo))

    async def test_botones_sin_pagina(self):
        _, escritor = await self.conectar()
        await self.mandar(escritor, {"evt": "btn", "name": "Blackout", "state": "on"})
        self.assertTrue(await self.esperar(lambda: self.consola.motor.blackout))

    async def test_comandos_en_porcentaje(self):
        _, escritor = await self.conectar()
        await self.mandar(escritor, {"evt": "cmd", "id": 0, "param": 50.0}, {"evt": "cmd", "id": 3, "param": 100})
        self.assertTrue(await self.esperar(lambda: self.consola.motor.gran_master == 128))
        self.assertTrue(await self.esperar(lambda: self.consola.ejecutores.ejecutor(3).nivel == 255))

    async def test_mensaje_partido_en_dos_envios(self):
        _, escritor = await self.conectar()
        escritor.write(b'{"evt":"btn","name":"black')
        await escritor.drain()
        await asyncio.sleep(0.05)
        escritor.write(b'out","state":"on"}')
        await escritor.drain()
        self.assertTrue(await self.esperar(lambda: self.consola.motor.blackout))

    async def test_se_corta_con_el_flash_apretado(self):
        _, escritor = await self.conectar()
        ej = self.consola.ejecutores.ejecutor(2)
        await self.mandar(escritor, {"evt": "btn", "name": "ejecutor 2", "state": "on"})
        self.assertTrue(await self.esperar(lambda: ej.activo))
        escritor.close()
        self.assertTrue(await self.esperar(lambda: self.remoto.estado_os2l["conexiones"] == 0))
        self.assertFalse(ej.activo, "si VirtualDJ se cierra, el flash se suelta")

    async def test_el_servidor_escucha_solo_en_loopback(self):
        direcciones = {s.getsockname()[0] for s in self.remoto._os2l.sockets}
        self.assertEqual(direcciones, {LOCAL})


if __name__ == "__main__":
    unittest.main()
