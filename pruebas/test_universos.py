"""Varios universos (hasta 8 × 512) y salidas de red por universo: Art-Net y sACN (E1.31)."""

import asyncio
import json
import socket
import sys
import time
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.escenas import limpiar_paso  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import Equipo, Patch, PatchInvalido  # noqa: E402
from controldmx.salidas import (SalidaArtNet, SalidaMultiple, SalidaNula, SalidaSacn, crear_salida,  # noqa: E402
                                crear_salidas_red, normalizar_config)
from pruebas.test_programador_tempo import consola  # noqa: E402


class Falso:
    def __init__(self):
        self.recibido = []

    async def send_str(self, t):
        self.recibido.append(json.loads(t))


def atender(c, **m):
    f = Falso()
    asyncio.run(c.atender(m, f))
    return f.recibido


def par_en_universo_2():
    """La consola del show real con el PAR 1 pasado a 2.1 (universo 2, dirección 1)."""
    c, m = consola()
    c.patch.cambiar(1, universo=2, direccion=1)
    c._actualizar_patch()
    return c, m


class PruebasPatch(unittest.TestCase):
    def setUp(self):
        self.c, _ = consola()
        self.p = self.c.patch

    def test_show_viejo_queda_en_el_universo_1_y_se_guarda_igual(self):
        self.assertTrue(all(e.universo == 1 for e in self.p.equipos))
        self.assertTrue(all("universo" not in d for d in self.p.a_dict()),
                        "los shows de un universo no cambian al guardarse")
        fila = self.p.resumen()[0]
        self.assertEqual((fila["universo"], fila["inicio"], fila["rotulo"]), (1, fila["direccion"], str(fila["direccion"])))

    def test_misma_direccion_en_otro_universo_no_choca(self):
        e = self.p.equipo(1)
        otro = Equipo(99, "PAR 99", e.perfil, e.modo, e.direccion, universo=2)
        self.p.agregar(otro)
        fila = next(f for f in self.p.resumen() if f["numero"] == 99)
        self.assertEqual((fila["inicio"], fila["rotulo"]), (512 + e.direccion, f"2.{e.direccion}"))
        self.assertEqual(fila["fin"], fila["inicio"] + fila["cantidad"] - 1)
        self.assertIn({"numero": 99, "universo": 2}, [{"numero": d["numero"], "universo": d.get("universo", 1)}
                                                     for d in self.p.a_dict()])
        with self.assertRaisesRegex(PatchInvalido, "se pisa"):
            self.p.agregar(Equipo(100, "Choca", e.perfil, e.modo, e.direccion + 1, universo=2))
        with self.assertRaisesRegex(PatchInvalido, "universo"):
            self.p.agregar(Equipo(101, "Fuera", e.perfil, e.modo, 1, universo=9))

    def test_ida_y_vuelta_por_archivo(self):
        self.p.cambiar(1, universo=3, direccion=100)
        otra = Patch.desde_dict(self.p.perfiles, json.loads(json.dumps(self.p.a_dict())))
        self.assertEqual((otra.equipo(1).universo, otra.equipo(1).direccion, otra.equipo(1).inicio),
                         (3, 100, 1024 + 100))
        self.assertEqual(otra.universos_usados(), 3)

    def test_lugar_libre_pasa_al_universo_siguiente(self):
        p = Patch(self.p.perfiles)
        clave = self.p.equipo(1).perfil
        modo = self.p.equipo(1).modo
        cant = self.p.perfiles[clave].modo(modo).cantidad
        n = 1
        while (lugar := p.lugar_libre(cant)) and lugar[0] == 1:
            p.agregar(Equipo(n, f"L{n}", clave, modo, lugar[1]))
            n += 1
        self.assertEqual(p.lugar_libre(cant), (2, 1))
        self.assertEqual(p.lugar_libre(cant, universo=4), (4, 1))

    def test_agregar_desde_la_pantalla_con_universo(self):
        e = self.p.equipo(1)
        atender(self.c, tipo="patch_agregar", perfil=e.perfil, modo=e.modo, nombre="Nueva", direccion=5, universo=2)
        nueva = next(x for x in self.p.equipos if x.nombre == "Nueva")
        self.assertEqual((nueva.universo, nueva.direccion), (2, 5))
        self.assertIn("2.005", nueva.nota)
        atender(self.c, tipo="patch_cambiar", numero=nueva.numero, universo=4, direccion=7)
        self.assertEqual((self.p.equipo(nueva.numero).universo, self.p.equipo(nueva.numero).direccion), (4, 7))
        errores = atender(self.c, tipo="patch_cambiar", numero=nueva.numero, universo=12)
        self.assertEqual(errores[0]["tipo"], "error")


class PruebasMotor(unittest.TestCase):
    def test_universo_1_igual_que_siempre(self):
        m = Motor()
        m.poner_canal(1, 200)
        m.poner_canal(1, 50, universo=2)
        self.assertEqual(len(m.salida()), 512)
        self.assertEqual(m.salida()[0], 200)
        self.assertEqual(m.salida_universo(2)[0], 50)
        self.assertEqual(len(m.salidas()), 4096)
        self.assertEqual(m.salidas()[512], 50)
        self.assertEqual(m.faders()[0], 200)
        self.assertEqual(m.faders_todos()[512], 50)
        self.assertEqual(m.canal(1, universo=2), 50)
        with self.assertRaises(ValueError):
            m.poner_canal(1, 10, universo=9)
        with self.assertRaises(ValueError):
            m.salida_universo(0)

    def test_flash_gran_master_y_blackout_en_todos(self):
        m = Motor()
        m.poner_flash(10, True, universo=8)
        self.assertEqual(m.salida_universo(8)[9], 255)
        m.poner_gran_master(0)
        self.assertEqual(m.salida_universo(8)[9], 0, "sin patch el gran master baja todo")
        m.poner_gran_master(255)
        m.poner_blackout(True)
        self.assertEqual(m.salidas(), bytes(4096))
        m.poner_blackout(False)
        m.poner_flash(10, False, universo=8)
        self.assertEqual(max(m.salidas()), 0)

    def test_escena_corta_y_capas_globales(self):
        m = Motor()
        m.capa = lambda: bytes([9]) * 512                  # escena de un solo universo
        m.capa_programador = lambda: {1025: 77}           # universo 3, canal 1
        s = m.salidas()
        self.assertEqual((s[0], s[512], s[1024]), (9, 0, 77))

    def test_fuente_por_universo_para_las_salidas(self):
        m = Motor()
        m.poner_canal(3, 33, universo=5)
        f = m.fuente(5)
        self.assertEqual(f()[2], 33)
        self.assertEqual(len(f()), 512)

    def test_faders_de_una_vez(self):
        m = Motor()
        m.poner_faders([1] * 600)
        self.assertEqual((m.faders_todos()[511], m.faders_todos()[599], m.faders_todos()[600]), (1, 1, 0))


class PruebasConsolaMultiUniverso(unittest.TestCase):
    def test_programador_y_gran_master_en_el_universo_2(self):
        c, m = par_en_universo_2()
        c.prog_color([1], 255, 0, 0)
        u2 = m.salida_universo(2)
        self.assertEqual((u2[0], u2[1]), (255, 255), "intensidad y rojo del PAR 1 en 2.1 y 2.2")
        self.assertEqual(max(m.salida()[:7]), 0, "en el universo 1 ya no está")
        m.poner_gran_master(0)
        self.assertEqual(m.salida_universo(2)[1], 0, "el gran master baja el color en el universo 2")

    def test_ejecutor_y_escena_llegan_al_universo_2(self):
        c, m = par_en_universo_2()
        c.ejecutores.configurar(1, tipo="accion", modo="toggle", datos={"accion": "blanco"})
        c.ejecutores.presionar(1)
        self.assertEqual(m.salida_universo(2)[0], 255)
        c.ejecutores.presionar(1)
        c.reproductor.activar(next(iter(c.reproductor.escenas)))
        c.reproductor.fundido = 0
        self.assertEqual(len(c.reproductor.calcular()), 1024, "la escena calcula hasta el universo 2")

    def test_escena_propia_graba_y_carga_el_universo_2(self):
        c, m = par_en_universo_2()
        m.poner_canal(2, 200, universo=2)
        atender(c, tipo="propia_grabar", nombre="Dos", origen="faders", duracion=2, fundido=0)
        paso = c.reproductor.propia("Dos").pasos[0]
        self.assertEqual(len(paso["valores"]), 1024)
        m.todo_a_cero()
        atender(c, tipo="propia_cargar", nombre="Dos", indice=0)
        self.assertEqual(m.canal(2, universo=2), 200)
        c.reproductor.activar("Dos")
        self.assertEqual(m.salida_universo(2)[1], 200)

    def test_capturar_look_en_el_universo_2(self):
        c, m = par_en_universo_2()
        c.prog_color([1], 0, 0, 255)
        atender(c, tipo="ejecutor_capturar", numero=3, nombre="Azul")
        canales = c.ejecutores.ejecutor(3).datos["canales"]
        self.assertEqual(canales[str(512 + 4)], 255, "azul de 2.4 guardado con el canal global")

    def test_canal_y_flash_por_mensaje(self):
        c, m = consola()
        atender(c, tipo="canal", canal=7, valor=99, universo=3)
        self.assertEqual(m.salida_universo(3)[6], 99)
        atender(c, tipo="canal", canal=7, valor=11)                     # sin universo: el 1
        self.assertEqual(m.salida()[6], 11)

    def test_salida_en_vivo_para_las_pantallas(self):
        c, m = consola()
        msj = c.mensaje_salida()
        self.assertEqual(len(msj["valores"]), 512)
        self.assertNotIn("universos", msj, "con un solo universo no se manda nada de más")
        c.patch.cambiar(1, universo=2, direccion=1)
        c._actualizar_patch()
        m.poner_canal(5, 1, universo=6)
        msj = c.mensaje_salida()
        self.assertEqual(sorted(msj["universos"]), ["2", "6"])
        self.assertEqual(msj["universos"]["6"][4], 1)
        estado = c.estado_completo()
        self.assertEqual((estado["universos"], estado["universos_usados"], len(estado["faders"])), (8, 2, 4096))

    def test_limpiar_paso(self):
        self.assertEqual(len(limpiar_paso({"valores": [1] * 512})["valores"]), 512)
        self.assertEqual(len(limpiar_paso({"valores": [1] * 600})["valores"]), 1024)
        self.assertEqual(len(limpiar_paso({"valores": [1] + [0] * 4095})["valores"]), 512,
                         "los universos vacíos del final no se guardan")


class PruebasSacn(unittest.TestCase):
    CID = "1b7e1a3e-35f4-4e0b-9d8c-0a1b2c3d4e5f"

    def test_paquete_segun_la_norma(self):
        s = SalidaSacn(lambda: bytes(512), universo=258, prioridad=150, cid=self.CID, enviar=lambda d: None)
        datos = bytes(range(256)) * 2
        p = s.paquete(datos)
        self.assertEqual(len(p), 638)
        # capa raíz
        self.assertEqual(p[0:2], b"\x00\x10")                         # preámbulo
        self.assertEqual(p[2:4], b"\x00\x00")                         # postámbulo
        self.assertEqual(p[4:16], b"ASC-E1.17\x00\x00\x00")
        self.assertEqual(int.from_bytes(p[16:18], "big"), 0x7000 | (638 - 16))
        self.assertEqual(p[18:22], b"\x00\x00\x00\x04")               # VECTOR_ROOT_E131_DATA
        self.assertEqual(p[22:38], uuid.UUID(self.CID).bytes)
        # capa de trama
        self.assertEqual(int.from_bytes(p[38:40], "big"), 0x7000 | (638 - 38))
        self.assertEqual(p[40:44], b"\x00\x00\x00\x02")               # VECTOR_E131_DATA_PACKET
        self.assertEqual(p[44:108], b"ControlDMX".ljust(64, b"\x00"))
        self.assertEqual(p[108], 150)                                 # prioridad
        self.assertEqual(p[109:111], b"\x00\x00")                     # sin sincronización
        self.assertEqual(p[111], 0)                                   # secuencia
        self.assertEqual(p[112], 0)                                   # opciones
        self.assertEqual(int.from_bytes(p[113:115], "big"), 258)
        # capa DMP
        self.assertEqual(int.from_bytes(p[115:117], "big"), 0x7000 | (638 - 115))
        self.assertEqual(p[117:119], b"\x02\xa1")
        self.assertEqual(p[119:123], b"\x00\x00\x00\x01")             # primera dirección 0, incremento 1
        self.assertEqual(int.from_bytes(p[123:125], "big"), 513)
        self.assertEqual(p[125], 0)                                   # código de inicio
        self.assertEqual(p[126:], datos)
        # la secuencia avanza y da la vuelta; el fin de transmisión prende el bit 6
        self.assertEqual(s.paquete(datos)[111], 1)
        s._secuencia = 255
        self.assertEqual(s.paquete(datos)[111], 255)
        self.assertEqual(s.paquete(datos, terminar=True)[111:113], b"\x00\x40")

    def test_multicast_y_unicast(self):
        self.assertEqual(SalidaSacn.multicast(1), "239.255.0.1")
        self.assertEqual(SalidaSacn.multicast(258), "239.255.1.2")
        s = SalidaSacn(lambda: bytes(512), universo=7, enviar=lambda d: None)
        self.assertEqual((s.destino, s.unicast), ("239.255.0.7", False))
        s = SalidaSacn(lambda: bytes(512), universo=7, destino="127.0.0.1", enviar=lambda d: None)
        self.assertEqual((s.destino, s.unicast), ("127.0.0.1", True))
        with self.assertRaises(ValueError):
            SalidaSacn(lambda: bytes(512), universo=0, enviar=lambda d: None)

    def test_manda_por_udp_al_cambiar_y_termina_al_cerrar(self):
        oido = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        oido.bind(("127.0.0.1", 0))
        oido.settimeout(2)
        valores = [bytes([10]) + bytes(511)]
        s = SalidaSacn(lambda: valores[0], universo=3, destino="127.0.0.1", cid=self.CID)
        s.PUERTO = oido.getsockname()[1]
        try:
            s.iniciar()
            p = oido.recv(1000)
            self.assertEqual((len(p), p[126], int.from_bytes(p[113:115], "big")), (638, 10, 3))
            valores[0] = bytes([20]) + bytes(511)
            for _ in range(20):
                p = oido.recv(1000)
                if p[126] == 20:
                    break
            self.assertEqual(p[126], 20, "el cambio sale enseguida")
        finally:
            s.cerrar()
        ultimos = []
        try:
            while True:
                ultimos.append(oido.recv(1000))
        except socket.timeout:
            pass
        oido.close()
        self.assertTrue(any(x[112] == 0 and x[126] == 0 for x in ultimos), "al cerrar apaga")
        self.assertEqual(sum(1 for x in ultimos if x[112] == 0x40), 3, "y avisa el fin 3 veces")


class PruebasConfigRed(unittest.TestCase):
    def test_config_vieja_no_cambia(self):
        self.assertNotIn("universos", normalizar_config({"salida": "ninguna"}))
        self.assertNotIn("sacn_cid", normalizar_config({"salida": "ninguna"}))

    def test_universos_y_cid(self):
        cfg = normalizar_config({"universos": {"2": {"sacn": True}, "1": {"artnet": True, "artnet_ip": "10.0.0.5"}}})
        self.assertEqual(list(cfg["universos"]), ["1", "2"])
        self.assertEqual(cfg["universos"]["1"]["artnet_universo"], 0, "Art-Net cuenta desde 0")
        self.assertEqual(cfg["universos"]["2"]["sacn_universo"], 2)
        self.assertEqual(cfg["universos"]["2"]["sacn_ip"], "", "vacío = multicast")
        uuid.UUID(cfg["sacn_cid"])
        self.assertEqual(normalizar_config(cfg)["sacn_cid"], cfg["sacn_cid"], "el CID no cambia una vez puesto")
        for malo in ({"1": {"artnet": True, "artnet_ip": "no-ip"}}, {"9": {}}, {"1": {"sacn_universo": 70000}}):
            with self.assertRaises(ValueError):
                normalizar_config({"universos": malo})

    def test_crear_salidas_por_universo(self):
        m = Motor()
        m.poner_canal(1, 42, universo=2)
        cfg = normalizar_config({"salida": "ninguna", "universos": {
            "2": {"sacn": True, "sacn_ip": "127.0.0.1", "artnet": True, "artnet_ip": "127.0.0.1"}}})
        red = crear_salidas_red(cfg, m.fuente)
        self.assertEqual([type(x) for x in red], [SalidaArtNet, SalidaSacn])
        self.assertEqual([x.universo_consola for x in red], [2, 2])
        self.assertEqual(red[1]._fuente()[0], 42, "cada salida lee su universo")
        self.assertEqual(str(red[1].cid), cfg["sacn_cid"])
        for x in red:
            x._sock.close()
        todo = crear_salida(cfg, m.fuente(1), fuentes=m.fuente)
        self.assertIsInstance(todo, SalidaMultiple)
        self.assertIsInstance(todo.principal, SalidaNula)
        self.assertEqual([e["universo_consola"] for e in todo.estado()["extra"]], [2, 2])
        for x in todo.extra:
            x._sock.close()
        self.assertIsInstance(crear_salida({"salida": "ninguna"}, m.fuente(1), fuentes=m.fuente), SalidaNula)

    def test_cambiar_desde_la_pantalla(self):
        c, m = consola()
        armadas = []

        def fabrica(cfg):
            armadas.append(cfg)
            return SalidaNula()
        c.fabrica_salida = fabrica
        atender(c, tipo="conexion_cambiar", universos={"3": {"sacn": True, "sacn_prioridad": 180}})
        self.assertEqual(armadas[-1]["universos"]["3"]["sacn_prioridad"], 180)
        self.assertIn("sacn_cid", c.config)


if __name__ == "__main__":
    unittest.main()
