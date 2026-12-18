"""Pruebas de «luces que quedan prendidas sin nada que las habilite» (2026-12-18):
origen por canal en el motor, reposo al cerrar las salidas, repetición de la última trama
Bluetooth, registro de quién prende las escenas y el panel «¿Qué está prendido?»."""

import asyncio
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.escenas import Reproductor  # noqa: E402
from controldmx.motor import Motor, contar_origenes, trama_reposo  # noqa: E402
from controldmx.protocolo import CANALES_TOTALES, leer_trama  # noqa: E402
from controldmx.remoto import os2l_a_acciones  # noqa: E402
from controldmx.salidas import SalidaArtNet, SalidaBluetooth, reposo_de  # noqa: E402
from pruebas.test_escenas import L  # noqa: E402  (dónde empieza el láser en el show real)
from pruebas.test_fase0 import PuertoFalso  # noqa: E402
from pruebas.test_programador_tempo import consola  # noqa: E402

LASER = {"numero": 9, "tipo": "laser", "inicio": 20, "direccion": 20, "fisico": {"apaga_por_dmx": False},
         "canales": [{"atributo": "laser.modo"}, {"atributo": "haz.zoom"}, {"atributo": "laser.punto"}],
         "rangos": [[{"tipo": "apagado", "desde": 0, "hasta": 9}],
                    [{"tipo": "programa", "desde": 0, "hasta": 127}, {"tipo": "manual", "desde": 128, "hasta": 255}],
                    [{"tipo": "normal", "desde": 0, "hasta": 63}, {"tipo": "puntos", "desde": 64, "hasta": 127}]]}


class Falso:
    """Hace de pantalla para Consola.atender."""

    def __init__(self):
        self.recibido = []

    async def send_str(self, texto):
        self.recibido.append(json.loads(texto))


class PruebasOrigen(unittest.TestCase):
    def test_cada_capa_marca_sus_canales(self):
        m = Motor()
        m.capa = lambda: bytes([10, 10, 10, 10, 10, 10, 10, 10])
        m.poner_canal(2, 50)
        m.capa_programador = lambda: {3: 60}

        def ejecutores(u):
            u[3] = 70
        m.capa_ejecutores = ejecutores
        m.poner_flash(5, True)
        m.iniciar_prueba(6, 6)

        def latigazo(u):
            u[6] = 200
        m.posprocesos = [latigazo, lambda u: None]
        m.nombres_posprocesos = ["ritmo", "humo"]
        origen = []
        s = m.salidas(origen)
        self.assertEqual(len(origen), CANALES_TOTALES)
        self.assertEqual(origen[:8], ["escena", "canales", "programador", "ejecutores", "flash",
                                      "prueba", "ritmo", "escena"])
        self.assertIsNone(origen[8], "más allá de la escena nadie da valor")
        self.assertEqual(s, m.salidas(), "seguir el origen no cambia la salida")
        cuenta = contar_origenes(origen, s)
        self.assertEqual(cuenta["escena"], 2, "canales 1 y 8 (los demás los taparon otras capas)")
        self.assertEqual(cuenta["flash"], 1)
        self.assertNotIn("humo", cuenta, "un post-proceso que no cambia nada no aparece")

    def test_sin_escena_sale_el_reposo_y_el_blackout_tambien(self):
        m = Motor()
        reposo = trama_reposo([LASER])
        m.reposo = lambda: reposo
        origen = []
        s = m.salidas(origen)
        self.assertEqual(s[20], 128, "zoom del láser en su tramo manual (lo más chico)")
        self.assertEqual(s[21], 64, "puntos")
        self.assertEqual(s[19], 0, "modo: apagar el diodo")
        self.assertEqual(origen[20], "reposo")
        m.poner_canal(1, 255)
        m.poner_blackout(True)
        s = m.salidas(origen)
        self.assertEqual(s, reposo, "blackout = reposo (el láser que no se apaga queda chico)")
        self.assertEqual(set(origen), {"blackout"})

    def test_reposo_sin_laser_es_todo_cero(self):
        par = {"numero": 1, "tipo": "par", "inicio": 1, "canales": [{"atributo": "intensidad"}], "rangos": [[]],
               "fisico": {}}
        self.assertEqual(trama_reposo([par]), bytes(CANALES_TOTALES))
        con_apagado = dict(LASER, fisico={"apaga_por_dmx": True})
        self.assertEqual(trama_reposo([con_apagado]), bytes(CANALES_TOTALES))

    def test_la_fuente_de_las_salidas_trae_el_reposo(self):
        m = Motor()
        reposo = trama_reposo([dict(LASER, inicio=512 + 20)])
        m.reposo = lambda: reposo
        self.assertEqual(reposo_de(m.fuente(1)), bytes(512))
        self.assertEqual(reposo_de(m.fuente(2))[20], 128, "el láser en el universo 2")
        self.assertEqual(reposo_de(lambda: b"x"), bytes(512), "una fuente sin reposo: todo 0")


class PruebasSalidasAlCerrar(unittest.TestCase):
    def test_bluetooth_cierra_con_varias_tramas_de_reposo(self):
        puerto = PuertoFalso()
        m = Motor()
        reposo = trama_reposo([LASER])
        m.reposo = lambda: reposo
        m.poner_canal(1, 255)
        s = SalidaBluetooth("COMX", m.fuente(1), tasa=20, abrir_puerto=lambda _p: puerto)
        s.iniciar()
        time.sleep(0.3)
        s.cerrar()
        cierre = [leer_trama(t).universe for t in puerto.escrito[-1 - SalidaBluetooth.TRAMAS_CIERRE:-1]]
        self.assertEqual(len(cierre), SalidaBluetooth.TRAMAS_CIERRE)
        for u in cierre:
            self.assertEqual(u, reposo[:512], "reposo, no la última escena")
            self.assertEqual(u[0], 0)

    def test_bluetooth_repite_una_vez_la_ultima_trama(self):
        puerto = PuertoFalso()
        valores = [bytes([255]) + bytes(511)]
        s = SalidaBluetooth("COMX", lambda: valores[0], tasa=20, abrir_puerto=lambda _p: puerto)
        s.REPETIR = 0.2
        s.iniciar()
        time.sleep(0.5)
        valores[0] = bytes(512)               # se apaga: esa trama no puede perderse
        time.sleep(0.6)
        s.cerrar()
        tramas = [leer_trama(t).universe for t in puerto.escrito[1:-1 - SalidaBluetooth.TRAMAS_CIERRE]]
        self.assertEqual(tramas, [bytes([255]) + bytes(511)] * 2 + [bytes(512)] * 2,
                         "cada estado: una vez al cambiar y una repetición; después nada")

    def test_bluetooth_al_reconectar_manda_el_estado_enseguida(self):
        puertos = [PuertoFalso(fallar_despues=2), PuertoFalso()]
        abiertos = []

        def abrir(_p):
            abiertos.append(1)
            return puertos[min(len(abiertos), 2) - 1]
        valores = [bytes([77]) + bytes(511)]
        s = SalidaBluetooth("COMX", lambda: valores[0], tasa=20, abrir_puerto=abrir)
        s.REPETIR = 0.1                        # la repetición choca con el corte del primer puerto
        s.iniciar()
        time.sleep(1.2)
        s.cerrar()
        self.assertGreaterEqual(len(abiertos), 2, "se reconectó")
        segunda = [leer_trama(t).universe for t in puertos[1].escrito[1:2]]
        self.assertEqual(segunda, [valores[0]], "lo primero al reconectar es el estado actual")

    def test_artnet_cierra_en_reposo(self):
        enviados = []
        m = Motor()
        reposo = trama_reposo([LASER])
        m.reposo = lambda: reposo
        m.poner_canal(1, 200)
        a = SalidaArtNet("127.0.0.1", m.fuente(1), enviar=enviados.append)
        a.iniciar()
        time.sleep(0.1)
        a.cerrar()
        finales = [p[18:] for p in enviados[-3:]]
        self.assertEqual(finales, [reposo[:512]] * 3)


class PruebasQuienPrendio(unittest.TestCase):
    def test_reproductor_avisa_quien_y_la_cola(self):
        ahora = [0.0]
        r = Reproductor(lambda: [], reloj=lambda: ahora[0])
        cambios = []
        r.al_cambiar = lambda ev, nombre, quien: cambios.append((ev, nombre, quien))
        nombres = list(r.escenas)[:2]
        r.quien = "MIDI (pantalla)"
        r.activar(nombres[0])
        r.poner_cola([{"nombre": nombres[0], "duracion": 5}, {"nombre": nombres[1], "duracion": 5}], True)
        r.quien = "celular"
        r.reproducir_cola()
        ahora[0] = 6.0
        r.calcular()                       # pasa sola a la siguiente
        r.detener_cola(quien="pantalla")
        r.detener(quien="pantalla")
        self.assertEqual(cambios[0], ("escena", nombres[0], "MIDI (pantalla)"))
        self.assertEqual(cambios[1], ("cola", None, "celular"))
        self.assertEqual(cambios[2], ("escena", nombres[0], "la cola (la arrancó: celular)"))
        self.assertEqual(cambios[3], ("escena", nombres[1], "la cola en bucle"))
        self.assertEqual(cambios[4], ("cola_detenida", None, "pantalla"))
        self.assertEqual(cambios[5], ("detener", nombres[1], "pantalla"))

    def test_os2l_play_suelto_no_arranca_la_cola(self):
        c, _ = consola()
        self.assertEqual(os2l_a_acciones({"evt": "btn", "name": "play", "state": "on"}, c), [])
        self.assertEqual(os2l_a_acciones({"evt": "btn", "name": "cola play", "state": "on"}, c),
                         [{"tipo": "cola_reproducir"}])


class PruebasPanel(unittest.TestCase):
    def test_que_esta_prendido_y_liberar_todo(self):
        c, m = consola()
        escena = list(c.reproductor.escenas)[0]
        pantalla = Falso()
        asyncio.run(c.atender({"tipo": "escena_activar", "nombre": escena, "via": "MIDI"}, pantalla))
        m.poner_canal(1, 255)
        c.prog_poner([1], "intensidad", 200)
        prog = next(f for f in c.que_esta_prendido()["fuentes"] if f["clave"] == "programador")
        self.assertEqual(prog["luces"], 1, "cuántas luces toca")
        m.poner_flash(3, True)
        c.ejecutores.configurar(1, tipo="accion", modo="toggle", datos={"accion": "estrobo"})
        c.ejecutores.presionar(1)
        p = c.que_esta_prendido()
        claves = [f["clave"] for f in p["fuentes"]]
        for clave in ("escena", "canales", "programador", "flash", "ejecutores"):
            self.assertIn(clave, claves)
        self.assertEqual(p["fuera_de_escena"], 4)
        fila = next(f for f in p["fuentes"] if f["clave"] == "escena")
        self.assertIn("MIDI (pantalla)", fila["detalle"], "dice quién la puso")
        self.assertEqual(p["cambios"][0]["quien"], "MIDI (pantalla)")
        asyncio.run(c.atender({"tipo": "prendido_liberar", "fuente": "todo"}, pantalla))
        p = c.que_esta_prendido()
        self.assertEqual([f["clave"] for f in p["fuentes"] if f["clave"] not in ("reposo", "interfaz")], ["escena"],
                         "liberar todo deja sólo la escena")
        self.assertEqual(m.faders_arriba(), 0)
        self.assertEqual(c.programador, {})
        self.assertEqual(m.flashes(), [])
        self.assertFalse(any(e.activo for e in c.ejecutores.lista))
        asyncio.run(c.atender({"tipo": "prendido_liberar", "fuente": "escena"}, pantalla))
        self.assertIsNone(c.reproductor.activa)

    def test_cola_en_otra_pestana_se_ve_en_el_panel(self):
        c, _ = consola()
        nombres = list(c.reproductor.escenas)[:2]
        c.reproductor.poner_cola([{"nombre": n, "duracion": 60} for n in nombres], True)
        asyncio.run(c.atender({"tipo": "cola_reproducir"}, Falso()))
        fila = next(f for f in c.que_esta_prendido()["fuentes"] if f["clave"] == "escena")
        self.assertIn("la cola de escenas en bucle", fila["detalle"])
        self.assertEqual(fila["liberar"], "Detener")

    def test_origen_por_canal_para_el_monitor(self):
        c, m = consola()
        m.poner_canal(5, 100)
        pantalla = Falso()
        asyncio.run(c.atender({"tipo": "origen_pedir", "universo": 1}, pantalla))
        r = pantalla.recibido[-1]
        self.assertEqual(r["tipo"], "origen")
        self.assertEqual(len(r["origen"]), 512)
        self.assertEqual(r["origen"][4], "canales")
        self.assertIn("canales", r["nombres"])

    def test_el_laser_del_show_queda_chico_sin_escena(self):
        c, m = consola()
        self.assertIsNone(c.reproductor.activa)
        s = m.salida()
        laser = next(e for e in c._resumen if e["direccion"] - 1 == L)
        zoom = next(i for i, ch in enumerate(laser["canales"]) if ch["atributo"] == "haz.zoom")
        self.assertGreater(s[L + zoom], 0, "el K800 no se apaga por DMX: sin escena, haz al mínimo (no 0 = el más grande)")


if __name__ == "__main__":
    unittest.main()
