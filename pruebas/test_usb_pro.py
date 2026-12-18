"""Pruebas de la salida USB-DMX Pro (protocolo Enttec) y del cambio automático de salida."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.salidas import SalidaAutomatica, SalidaEnttecPro, SalidaNula  # noqa: E402


class PuertoPro:
    """Simula una interfaz Enttec Pro: contesta la pregunta de parámetros."""

    def __init__(self, contesta=True):
        self.escrito = []
        self.contesta = contesta
        self._respuesta = b""

    def reset_input_buffer(self):
        self._respuesta = b""

    def write(self, datos):
        datos = bytes(datos)
        self.escrito.append(datos)
        if self.contesta and datos[:2] == bytes([0x7E, 3]):
            self._respuesta = bytes([0x7E, 3, 5, 0, 0x2C, 0x01, 9, 1, 40, 0xE7])

    def read(self, n):
        r, self._respuesta = self._respuesta[:n], self._respuesta[n:]
        return r

    def close(self):
        pass


class PruebasEnttecPro(unittest.TestCase):
    def test_formato_del_paquete(self):
        u = bytes([255, 128]) + bytes(510)
        p = SalidaEnttecPro.paquete_dmx(u)
        self.assertEqual(len(p), 4 + 513 + 1)
        self.assertEqual(p[:5], bytes([0x7E, 6, 0x01, 0x02, 0x00]), "inicio, etiqueta 6, largo 513, código 0")
        self.assertEqual(p[5:7], bytes([255, 128]))
        self.assertEqual(p[-1], 0xE7)

    def test_manda_cambios_y_confirma_pro(self):
        puerto = PuertoPro()
        valores = [bytes(512)]
        s = SalidaEnttecPro("COMX", lambda: valores[0], abrir_puerto=lambda _p: puerto)
        s.iniciar()
        time.sleep(0.25)
        valores[0] = bytes([200]) + bytes(511)
        time.sleep(0.25)
        estado = s.estado()
        s.cerrar()
        self.assertTrue(estado["pro"])
        dmx = [x for x in puerto.escrito if x[1] == 6]
        self.assertGreaterEqual(len(dmx), 2)
        self.assertEqual(dmx[1][5], 200)
        self.assertEqual(dmx[-1][5], 0, "al cerrar apaga las luces")

    def test_avisa_si_no_contesta_como_pro(self):
        s = SalidaEnttecPro("COMX", lambda: bytes(512), abrir_puerto=lambda _p: PuertoPro(contesta=False))
        s.iniciar()
        time.sleep(1.0)
        estado = s.estado()
        s.cerrar()
        self.assertFalse(estado["pro"])
        self.assertIn("Open DMX", estado["error"])


class PruebasAutomatica(unittest.TestCase):
    def test_cambia_a_usb_al_enchufar_y_vuelve(self):
        hay_usb = []
        creadas = []

        def crear(tipo):
            s = SalidaNula()
            s.nombre = tipo
            creadas.append(tipo)
            return s
        a = SalidaAutomatica(lambda: bytes(512), "COM7", buscar=lambda: list(hay_usb),
                             crear_usb=lambda p: crear(f"USB {p}"), crear_bluetooth=lambda: crear("Bluetooth"))
        a.REVISAR_CADA = 0.05
        a.iniciar()
        time.sleep(0.15)
        self.assertEqual(a.nombre, "Bluetooth")
        hay_usb.append("COM9")
        time.sleep(0.2)
        self.assertEqual(a.nombre, "USB COM9")
        hay_usb.clear()
        time.sleep(0.2)
        a.cerrar()
        self.assertEqual(a.nombre, "Bluetooth", "si se desenchufa vuelve a la Bluetooth")
        self.assertEqual(creadas, ["Bluetooth", "USB COM9", "Bluetooth"])


if __name__ == "__main__":
    unittest.main()
