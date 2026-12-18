"""Pruebas de la fase 0: motor y salida Bluetooth (con un puerto simulado)."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.motor import Motor  # noqa: E402
from controldmx.protocolo import SALUDO_CONECTAR, SALUDO_DESCONECTAR, leer_trama  # noqa: E402
from controldmx.salidas import SalidaBluetooth  # noqa: E402


class PuertoFalso:
    def __init__(self, fallar_despues=None):
        self.escrito = []
        self.cerrado = False
        self.fallar_despues = fallar_despues

    def write(self, datos):
        if self.fallar_despues is not None and len(self.escrito) >= self.fallar_despues:
            raise OSError("enlace caído")
        self.escrito.append(bytes(datos))

    def flush(self):
        pass

    def close(self):
        self.cerrado = True


class PruebasMotor(unittest.TestCase):
    def test_faders_y_salida(self):
        m = Motor()
        m.poner_canal(1, 255)
        m.poner_canal(512, 7)
        s = m.salida()
        self.assertEqual(len(s), 512)
        self.assertEqual((s[0], s[511]), (255, 7))

    def test_canal_fuera_de_rango(self):
        m = Motor()
        with self.assertRaises(ValueError):
            m.poner_canal(0, 10)
        with self.assertRaises(ValueError):
            m.poner_canal(513, 10)

    def test_valor_se_recorta(self):
        m = Motor()
        m.poner_canal(3, 999)
        m.poner_canal(4, -5)
        self.assertEqual((m.canal(3), m.canal(4)), (255, 0))

    def test_gran_master_escala(self):
        m = Motor()
        m.poner_canal(1, 255)
        m.poner_canal(2, 100)
        m.poner_gran_master(128)
        s = m.salida()
        self.assertEqual(s[0], 128)
        self.assertEqual(s[1], 50)
        self.assertEqual(m.canal(1), 255, "el fader no cambia, sólo la salida")

    def test_blackout_apaga_todo_y_vuelve(self):
        m = Motor()
        m.poner_canal(1, 200)
        m.poner_flash(2, True)
        m.poner_blackout(True)
        self.assertEqual(m.salida(), bytes(512))
        m.poner_blackout(False)
        self.assertEqual(m.salida()[0], 200)

    def test_flash_a_fondo_mientras_se_mantiene(self):
        m = Motor()
        m.poner_canal(5, 10)
        m.poner_flash(5, True)
        self.assertEqual(m.salida()[4], 255)
        m.poner_flash(5, False)
        self.assertEqual(m.salida()[4], 10)

    def test_prueba_de_fundido(self):
        ahora = [0.0]
        m = Motor(reloj=lambda: ahora[0])
        m.iniciar_prueba(1, 4, periodo=2.0)
        self.assertEqual(m.salida()[:4], bytes(4))
        ahora[0] = 1.0                      # mitad del período: a fondo
        self.assertEqual(m.salida()[:4], bytes([255] * 4))
        self.assertEqual(m.salida()[4], 0, "fuera del rango de la prueba no cambia")
        m.detener_prueba()
        self.assertEqual(m.salida()[:4], bytes(4))

    def test_todo_a_cero(self):
        m = Motor()
        m.poner_canal(10, 99)
        m.todo_a_cero()
        self.assertEqual(m.faders(), bytes(512))


class PruebasSalida(unittest.TestCase):
    def test_saludo_tramas_y_cierre(self):
        puerto = PuertoFalso()
        m = Motor()
        m.poner_canal(1, 255)
        s = SalidaBluetooth("COMX", m.salida, tasa=20, abrir_puerto=lambda _p: puerto)
        s.iniciar()
        time.sleep(0.5)
        s.cerrar()
        self.assertEqual(puerto.escrito[0], SALUDO_CONECTAR)
        cierre = SalidaBluetooth.TRAMAS_CIERRE
        tramas = [leer_trama(t) for t in puerto.escrito[1:-1 - cierre]]
        self.assertEqual(len(tramas), 1, "sin cambios (antes de REPETIR): sólo el estado inicial")
        self.assertEqual(tramas[0].universe[0], 255)
        for t in puerto.escrito[-1 - cierre:-1]:
            self.assertEqual(leer_trama(t).universe, bytes(512), "al cerrar: varias tramas en reposo")
        self.assertEqual(puerto.escrito[-1], SALUDO_DESCONECTAR)
        self.assertTrue(puerto.cerrado)

    def test_sin_cambios_no_manda_nada(self):
        puerto = PuertoFalso()
        s = SalidaBluetooth("COMX", lambda: bytes(512), tasa=20, abrir_puerto=lambda _p: puerto)
        s.iniciar()
        time.sleep(1.0)
        s.cerrar()
        tramas = len(puerto.escrito) - 2 - SalidaBluetooth.TRAMAS_CIERRE   # menos saludo, reposo y despedida
        self.assertEqual(tramas, 2, "la trama inicial al conectar y UNA repetición (por si se perdió)")

    def test_con_cambios_va_a_la_tasa_pedida(self):
        puerto = PuertoFalso()
        contador = [0]

        def cambia():
            contador[0] += 1
            return bytes([contador[0] & 0xFF]) + bytes(511)
        s = SalidaBluetooth("COMX", cambia, tasa=20, abrir_puerto=lambda _p: puerto)
        s.iniciar()
        time.sleep(1.0)
        s.cerrar()
        self.assertGreaterEqual(len(puerto.escrito) - 3, 17)

    def test_escritura_lenta_baja_la_tasa(self):
        class PuertoLento(PuertoFalso):
            def write(self, datos):
                if len(datos) > 100:
                    time.sleep(0.15)
                super().write(datos)
        s = SalidaBluetooth("COMX", lambda: bytes(512), tasa=20, abrir_puerto=lambda _p: PuertoLento())
        s.iniciar()
        time.sleep(0.6)
        estado = s.estado()
        s.cerrar()
        self.assertLess(estado["tasa_actual"], 20)
        self.assertGreaterEqual(estado["tasa_actual"], SalidaBluetooth.TASA_MINIMA)
        self.assertGreater(estado["atorones"], 0)
        self.assertEqual(estado["cortes"], 0, "un atorón no es un corte")

    def test_escrituras_vencidas_seguidas_reconectan(self):
        class PuertoMuerto(PuertoFalso):
            def write(self, datos):
                if len(datos) > 100:
                    time.sleep(0.05)
                    raise type("SerialTimeoutException", (Exception,), {})("Write timeout")
                super().write(datos)
        abiertos = []

        def abrir(_p):
            abiertos.append(1)
            return PuertoMuerto()
        s = SalidaBluetooth("COMX", lambda: bytes(512), abrir_puerto=abrir)
        s.ATASCO = 0.3
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(1.2)
        estado = s.estado()
        s.cerrar()
        self.assertGreaterEqual(estado["cortes"], 1)
        self.assertGreaterEqual(len(abiertos), 2, "tiene que reabrir el puerto")

    def test_escrituras_que_tardan_un_segundo_tambien_reconectan(self):
        class PuertoTrabado(PuertoFalso):
            def write(self, datos):
                if len(datos) > 100:
                    time.sleep(0.12)          # «exitosa» pero trabada
                super().write(datos)
        abiertos = []
        contador = [0]

        def cambia():
            contador[0] += 1
            return bytes([contador[0] & 0xFF]) + bytes(511)

        def abrir(_p):
            abiertos.append(1)
            return PuertoTrabado()
        s = SalidaBluetooth("COMX", cambia, abrir_puerto=abrir)
        s.ESCRITURA_TRABADA = 0.1
        s.ATASCO = 0.4
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(1.5)
        estado = s.estado()
        s.cerrar()
        self.assertGreaterEqual(estado["cortes"], 1)
        self.assertGreaterEqual(len(abiertos), 2)

    def test_tasa_tope(self):
        s = SalidaBluetooth("COMX", lambda: bytes(512), tasa=99, abrir_puerto=lambda _p: PuertoFalso())
        self.assertEqual(s.tasa, 20)
        s.poner_tasa(0)
        self.assertEqual(s.tasa, 1)

    def test_reconecta_si_se_corta(self):
        puertos = [PuertoFalso(fallar_despues=3), PuertoFalso()]
        contador = [0]

        def cambia():
            contador[0] += 1
            return bytes([contador[0] & 0xFF]) + bytes(511)
        s = SalidaBluetooth("COMX", cambia, tasa=20,
                            abrir_puerto=lambda _p: puertos.pop(0) if puertos else PuertoFalso())
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(0.5)
        estado = s.estado()
        s.cerrar()
        self.assertTrue(estado["conectada"])
        self.assertEqual(puertos, [], "abrió el segundo puerto después del corte")

    def test_sin_puerto_informa_error(self):
        def falla(_p):
            raise OSError("El dispositivo no está conectado.")
        s = SalidaBluetooth("COMX", lambda: bytes(512), abrir_puerto=falla)
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(0.2)
        estado = s.estado()
        s.cerrar()
        self.assertFalse(estado["conectada"])
        self.assertIn("No se pudo conectar", estado["error"])


if __name__ == "__main__":
    unittest.main()
