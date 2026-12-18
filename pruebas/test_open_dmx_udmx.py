"""Pruebas de las salidas Open DMX USB (FTDI sin microcontrolador) y uDMX, sin hardware:
el puerto serie y el dispositivo USB son objetos falsos."""

import builtins
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx import salidas  # noqa: E402
from controldmx.salidas import (AYUDA_LIBUSB, AYUDA_PYUSB, ErrorUdmx, SalidaEnttecPro,  # noqa: E402
                                SalidaOpenDmx, SalidaUdmx, crear_salida, normalizar_config)


class PuertoOpenDmx:
    """Simula el puerto serie de un FTDI: anota el BREAK y lo escrito, en orden."""

    def __init__(self, falla_en=None):
        self.eventos = []
        self._break = False
        self.cerrado = False
        self.falla_en = falla_en

    @property
    def break_condition(self):
        return self._break

    @break_condition.setter
    def break_condition(self, valor):
        self._break = bool(valor)
        self.eventos.append(("break", self._break))

    def write(self, datos):
        escritas = sum(1 for e in self.eventos if e[0] == "datos")
        if self.falla_en is not None and escritas >= self.falla_en:
            raise OSError("se desenchufó")
        self.eventos.append(("datos", bytes(datos)))

    def close(self):
        self.cerrado = True

    def tramas(self):
        return [e[1] for e in self.eventos if e[0] == "datos"]


class PruebasOpenDmx(unittest.TestCase):
    def test_trama(self):
        t = SalidaOpenDmx.trama(bytes([255, 7]))
        self.assertEqual(len(t), 513)
        self.assertEqual(t[0], 0, "código de inicio 0")
        self.assertEqual(t[1:3], bytes([255, 7]))
        self.assertEqual(t[3:], bytes(510))
        self.assertAlmostEqual(SalidaOpenDmx.DURACION_TRAMA, 513 * 44e-6, places=4)

    def test_break_mab_y_datos_en_orden(self):
        puerto = PuertoOpenDmx()
        esperas = []
        s = SalidaOpenDmx("COM5", lambda: bytes(512), esperar=esperas.append)
        s.mandar_trama(puerto, bytes([10]) + bytes(511))
        self.assertEqual([e[0] for e in puerto.eventos], ["break", "break", "datos"])
        self.assertEqual([e[1] for e in puerto.eventos[:2]], [True, False], "BREAK y después MAB")
        self.assertEqual(puerto.eventos[2][1][:2], bytes([0, 10]))
        self.assertGreaterEqual(esperas[0], 88e-6, "BREAK de al menos 88 µs")
        self.assertGreaterEqual(esperas[1], 8e-6, "MAB de al menos 8 µs")
        self.assertLess(esperas[0], 0.001)

    def test_manda_siempre_y_apaga_al_cerrar(self):
        puerto = PuertoOpenDmx()
        valores = [bytes([200]) + bytes(511)]
        abiertos = []
        s = SalidaOpenDmx(None, lambda: valores[0], buscar=lambda: ["COM9"],
                          abrir_puerto=lambda p: abiertos.append(p) or puerto)
        s.iniciar()
        time.sleep(0.35)
        estado = s.estado()
        s.cerrar()
        self.assertEqual(abiertos, ["COM9"], "en automático usa el primer FTDI")
        self.assertEqual(estado["nombre"], "Open DMX USB COM9")
        self.assertTrue(estado["conectada"])
        tramas = puerto.tramas()
        # aunque los valores no cambian, la señal se repite (~30 por segundo)
        self.assertGreaterEqual(len(tramas), 6)
        self.assertTrue(all(t[:2] == bytes([0, 200]) for t in tramas[:-5]))
        self.assertEqual(tramas[-5:], [bytes(513)] * 5, "al cerrar manda varias tramas en reposo (todo en 0)")
        self.assertTrue(puerto.cerrado)
        # cada trama va precedida de BREAK (True) y MAB (False)
        for i, e in enumerate(puerto.eventos):
            if e[0] == "datos":
                self.assertEqual(puerto.eventos[i - 2:i], [("break", True), ("break", False)])

    def test_no_pisa_la_trama_anterior(self):
        """Aun pidiendo 40 por segundo, entre tramas pasa al menos lo que tarda en salir una."""
        instantes = []

        class Puerto(PuertoOpenDmx):
            def write(self, datos):
                instantes.append(time.perf_counter())
                super().write(datos)
        s = SalidaOpenDmx("COM3", lambda: bytes(512), tasa=40, abrir_puerto=lambda _p: Puerto())
        s.iniciar()
        time.sleep(0.4)
        s._activa = False
        s._hilo.join(2)
        huecos = [b - a for a, b in zip(instantes, instantes[1:])]
        self.assertGreater(len(huecos), 4)
        self.assertGreaterEqual(min(huecos), SalidaOpenDmx.DURACION_TRAMA)

    def test_reintenta_si_no_esta_y_si_se_desenchufa(self):
        puertos = []
        hay = []

        def abrir(_p):
            puertos.append(PuertoOpenDmx(falla_en=3 if len(puertos) == 0 else None))
            return puertos[-1]
        s = SalidaOpenDmx(None, lambda: bytes(512), buscar=lambda: list(hay), abrir_puerto=abrir)
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(0.15)
        estado = s.estado()
        self.assertFalse(estado["conectada"])
        self.assertIn("No hay ninguna interfaz Open DMX", estado["error"])
        self.assertEqual(estado["nombre"], "Open DMX USB (buscando la interfaz)")
        hay.append("COM4")
        time.sleep(0.5)
        estado = s.estado()
        s.cerrar()
        self.assertEqual(estado["cortes"], 1, "el primer puerto se cortó")
        self.assertGreaterEqual(len(puertos), 2, "y se volvió a abrir solo")
        self.assertTrue(puertos[0].cerrado)

    def test_abre_a_250000_8n2(self):
        serial = types.ModuleType("serial")
        serial.EIGHTBITS, serial.PARITY_NONE, serial.STOPBITS_TWO = 8, "N", 2
        serial.Serial = mock.MagicMock(name="Serial")
        with mock.patch.dict(sys.modules, {"serial": serial}):
            salidas._abrir_serie_open_dmx("COM6")
        args, kwargs = serial.Serial.call_args
        self.assertEqual(args, ("COM6", 250000))
        self.assertEqual((kwargs["bytesize"], kwargs["parity"], kwargs["stopbits"]), (8, "N", 2))


class DispositivoUdmx:
    """Simula un uDMX de pyusb: anota las transferencias de control."""

    def __init__(self, falla=None):
        self.pedidos = []
        self.falla = falla

    def ctrl_transfer(self, tipo, pedido, valor, indice, datos, timeout=None):
        if self.falla:
            raise self.falla
        self.pedidos.append((tipo, pedido, valor, indice, bytes(datos), timeout))
        return len(datos)


class PruebasUdmx(unittest.TestCase):
    def test_comando_set_channel_range(self):
        tipo, pedido, valor, indice, datos = SalidaUdmx.comando(bytes([1, 2, 3]))
        self.assertEqual(tipo, 0x40, "vendor, al dispositivo, de la PC al aparato")
        self.assertEqual(pedido, 2, "cmd_SetChannelRange")
        self.assertEqual(valor, 512, "wValue = cantidad de canales")
        self.assertEqual(indice, 0, "wIndex = primer canal")
        self.assertEqual(datos, bytes([1, 2, 3]) + bytes(509))

    def test_manda_cambios_y_apaga_al_cerrar(self):
        disp = DispositivoUdmx()
        soltados = []
        valores = [bytes(512)]
        s = SalidaUdmx(lambda: valores[0], buscar=lambda: disp, soltar=soltados.append)
        s.iniciar()
        time.sleep(0.2)
        valores[0] = bytes([0, 99]) + bytes(510)
        time.sleep(0.2)
        estado = s.estado()
        s.cerrar()
        self.assertTrue(estado["conectada"])
        self.assertIsNone(estado["error"])
        self.assertLessEqual(len(disp.pedidos), 4, "sin cambios no repite (salvo el refresco de 1 s)")
        self.assertEqual(disp.pedidos[1][:4], (0x40, 2, 512, 0))
        self.assertEqual(disp.pedidos[1][4][1], 99)
        self.assertEqual(disp.pedidos[-1][4], bytes(512), "al cerrar apaga")
        self.assertEqual(soltados, [disp])

    def test_sin_pyusb_avisa_como_instalar(self):
        real = builtins.__import__

        def sin_usb(nombre, *a, **k):
            if nombre == "usb" or nombre.startswith("usb."):
                raise ImportError("no hay pyusb")
            return real(nombre, *a, **k)
        with mock.patch.dict(sys.modules), mock.patch("builtins.__import__", sin_usb):
            for m in [m for m in sys.modules if m == "usb" or m.startswith("usb.")]:
                del sys.modules[m]
            with self.assertRaises(ErrorUdmx) as ctx:
                salidas.buscar_udmx()
        self.assertEqual(str(ctx.exception), AYUDA_PYUSB)
        self.assertIn("pip install pyusb libusb-package", AYUDA_PYUSB)
        self.assertIn("Zadig", AYUDA_PYUSB)

    def _usb_falso(self, encontrados=None, sin_backend=False):
        core = types.ModuleType("usb.core")

        class NoBackendError(Exception):
            pass
        core.NoBackendError = NoBackendError

        def find(find_all=True, idVendor=None, idProduct=None, backend=None):
            if sin_backend:
                raise NoBackendError("No backend available")
            return [d for d in encontrados or [] if (d.idVendor, d.idProduct) == (idVendor, idProduct)]
        core.find = find
        usb = types.ModuleType("usb")
        usb.core = core
        return {"usb": usb, "usb.core": core}

    def test_sin_libusb_avisa(self):
        with mock.patch.dict(sys.modules, self._usb_falso(sin_backend=True)), \
                mock.patch.object(salidas, "_backend_usb", return_value=None):
            with self.assertRaises(ErrorUdmx) as ctx:
                salidas.buscar_udmx()
        self.assertEqual(str(ctx.exception), AYUDA_LIBUSB)

    def test_busca_el_udmx_y_salta_otros_con_la_pid_compartida(self):
        usbasp = types.SimpleNamespace(idVendor=0x16C0, idProduct=0x05DC, product="USBasp")
        udmx = types.SimpleNamespace(idVendor=0x16C0, idProduct=0x05DC, product="uDMX")
        with mock.patch.dict(sys.modules, self._usb_falso([usbasp, udmx])), \
                mock.patch.object(salidas, "_backend_usb", return_value=None):
            self.assertIs(salidas.buscar_udmx(), udmx)
        with mock.patch.dict(sys.modules, self._usb_falso([usbasp])), \
                mock.patch.object(salidas, "_backend_usb", return_value=None):
            with self.assertRaises(ErrorUdmx) as ctx:
                salidas.buscar_udmx()
        self.assertIn("No hay ningún uDMX", str(ctx.exception))

    def test_sin_aparato_reintenta_sin_romper(self):
        intentos = []
        disp = DispositivoUdmx()

        def buscar():
            intentos.append(1)
            if len(intentos) < 3:
                raise ErrorUdmx(AYUDA_PYUSB)
            return disp
        s = SalidaUdmx(lambda: bytes(512), buscar=buscar, soltar=lambda _d: None)
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(0.03)
        self.assertEqual(s.estado()["error"], AYUDA_PYUSB)
        self.assertFalse(s.estado()["conectada"])
        time.sleep(0.3)
        estado = s.estado()
        s.cerrar()
        self.assertTrue(estado["conectada"])
        self.assertGreaterEqual(len(intentos), 3)
        self.assertTrue(disp.pedidos)

    def test_sin_driver_explica_zadig(self):
        disp = DispositivoUdmx(falla=OSError("[Errno 40] Operation not supported or unimplemented on this platform"))
        s = SalidaUdmx(lambda: bytes(512), buscar=lambda: disp, soltar=lambda _d: None)
        s.ESPERA_RECONEXION = 0.05
        s.iniciar()
        time.sleep(0.1)
        estado = s.estado()
        s.cerrar()
        self.assertGreaterEqual(estado["cortes"], 1)
        self.assertIn("Zadig", estado["error"])


class PruebasConfiguracion(unittest.TestCase):
    def test_salidas_nuevas_en_la_config(self):
        self.assertEqual(normalizar_config({"salida": "opendmx"})["salida"], "opendmx")
        self.assertEqual(normalizar_config({"salida": "udmx"})["salida"], "udmx")

    def test_crear_sin_aparato_no_falla(self):
        fuente = lambda: bytes(512)  # noqa: E731
        s = crear_salida({"salida": "opendmx"}, fuente)
        self.assertIsInstance(s, SalidaOpenDmx)
        self.assertIsNone(s.puerto_fijo, "puerto automático: se busca en cada reintento")
        s = crear_salida({"salida": "opendmx", "puerto_usb": "com8"}, fuente)
        self.assertEqual(s.puerto_fijo, "COM8")
        self.assertIsInstance(crear_salida({"salida": "udmx"}, fuente), SalidaUdmx)

    def test_automatica_sigue_suponiendo_pro(self):
        a = crear_salida({}, lambda: bytes(512))
        with mock.patch.object(salidas, "SalidaBluetooth"):
            usb = a._crear_usb("COM9")
        self.assertIsInstance(usb, SalidaEnttecPro)


if __name__ == "__main__":
    unittest.main()
