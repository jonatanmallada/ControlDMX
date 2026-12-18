"""Pruebas de las escenas automáticas, la cola en bucle y el gran master por función."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenas import ENERGIAS, PALETAS, Reproductor, aspecto, todas  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402

PATCH = Patch.desde_dict(cargar_biblioteca(),
                         json.loads((RUTA_SHOWS / "mis-luces.json").read_text(encoding="utf-8"))["patch"])
RESUMEN = PATCH.resumen()
# índice (desde 0) del primer canal del láser K800 en el show real (se movió de 51 a 101)
L = next(e["direccion"] for e in RESUMEN if e["perfil"] == "generico/laser-k800") - 1


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class PruebasEscenas(unittest.TestCase):
    def test_hay_30_escenas_en_tres_energias(self):
        lista = todas()
        self.assertEqual(len(lista), 30)
        self.assertEqual({e.energia for e in lista}, set(ENERGIAS))
        self.assertEqual(len(PALETAS), 10)

    def test_todas_las_luces_mismo_color(self):
        escena = todas()[0]
        colores = {aspecto(escena, 12.3, k, 4, 120, 1).color for k in range(4)}
        self.assertEqual(len(colores), 1, "colores iguales en todas las luces")

    def test_tranqui_se_mueve_mas_lento_que_bailable(self):
        tranqui = next(e for e in todas() if e.energia == "Tranqui")
        bailable = next(e for e in todas() if e.energia == "Bailable" and e.paleta == tranqui.paleta)
        def recorrido(e):
            return sum(abs(aspecto(e, t / 10, 0, 4, 120, 1).pan - aspecto(e, (t + 1) / 10, 0, 4, 120, 1).pan)
                       for t in range(100))
        self.assertLess(recorrido(tranqui) * 5, recorrido(bailable))

    def test_escena_escribe_los_canales_por_funcion(self):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        r.fundido = 0
        r.activar("Rojo pasión · Tranqui")
        u = r.calcular()
        self.assertGreater(u[0], 100, "PAR 1 intensidad")
        self.assertGreater(u[1], 150, "PAR 1 rojo")
        self.assertEqual(u[3], 0, "PAR 1 azul")
        self.assertEqual(u[5], 0, "PAR 1 programa interno: 0 = sin programa")
        self.assertEqual(u[L], 0, "láser apagado en escenas tranquilas")

    def test_bailable_prende_el_laser_en_manual(self):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        r.fundido = 0
        r.activar("Neón · Bailable")
        self.assertGreater(r.calcular()[L], 192)             # manual (consola), probado con la luz

    def test_fundido_entre_escenas(self):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        r.fundido = 2
        r.activar("Rojo pasión · Tranqui")
        reloj.t = 3
        r.calcular()
        r.detener()
        reloj.t = 4                      # mitad del fundido a nada
        medio = r.calcular()[1]
        reloj.t = 6
        self.assertIsNone(r.calcular())
        self.assertTrue(0 < medio < 255)

    def test_cola_en_bucle(self):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        r.poner_cola([{"nombre": "Marea", "duracion": 10},
                      {"nombre": "Corriente", "duracion": 10}], bucle=True)
        r.reproducir_cola()
        self.assertEqual(r.activa.nombre, "Marea")
        reloj.t = 10.5
        r.calcular()
        self.assertEqual(r.activa.nombre, "Corriente")
        reloj.t = 21
        r.calcular()
        self.assertEqual(r.activa.nombre, "Marea", "en bucle vuelve al principio")

    def test_nombres_viejos_de_la_cola_se_traducen(self):
        r = Reproductor(lambda: RESUMEN)
        r.poner_cola([{"nombre": "Océano · Tranqui", "duracion": 30}], bucle=True)
        self.assertEqual(r.cola[0]["nombre"], "Marea")

    # ---------------------------------------------- lo que pidió el usuario

    def _serie(self, nombre, segundos=64, paso=0.25, bpm=120):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        r.fundido = 0
        r.bpm = bpm
        r.activar(nombre)
        cuadros = []
        for i in range(int(segundos / paso)):
            reloj.t = i * paso
            cuadros.append(r.calcular())
        return cuadros

    def test_las_escenas_no_hacen_siempre_lo_mismo(self):
        for e in todas():
            self.assertGreaterEqual(len(e.momentos), 2, f"{e.nombre}: al menos dos momentos")
            self.assertGreater(len({(m.luz, m.mov, m.color) for m in e.momentos}), 1, e.nombre)

    def test_bailables_usan_estrobo(self):
        for e in (x for x in todas() if x.energia == "Bailable"):
            self.assertTrue(any(m.estrobo != "no" for m in e.momentos), f"{e.nombre} sin estrobo")
        cuadros = self._serie("Ola gigante")
        self.assertTrue(any(c[4] >= 4 for c in cuadros), "el estrobo del PAR 1 se usa en la subida")
        self.assertTrue(any(c[31] >= 10 for c in cuadros), "tiras doradas de la doble cabeza")

    def test_el_laser_cambia_de_figura(self):
        cuadros = self._serie("Láser show")
        # funciones del manual en los canales de la luz real: 1 modo, 3 figura, 4 estrobo,
        # 5 horizontal, 7 vertical, 9 zoom, 10 color/dibujo; 2, 6 y 8 no hacen nada
        con_laser = [c for c in cuadros if c[L] >= 210]
        figuras = {c[L + 2] for c in con_laser}
        self.assertGreaterEqual(len(figuras), 6, f"sólo {len(figuras)} figuras distintas")
        # nunca los programas automáticos del láser (el 3D no puede saber qué hacen)
        self.assertTrue(all(c[L + 8] <= 92 for c in cuadros), "tamaño siempre manual")
        self.assertTrue(all(c[L + 4] <= 160 for c in cuadros), "movimiento horizontal siempre manual")
        self.assertEqual(len({c[L + 6] for c in cuadros}), 1, "el láser nunca sube ni baja")
        self.assertTrue(all(c[L + 1] == c[L + 5] == c[L + 7] == c[L + 9] == 0 for c in cuadros), "sin función / sin dibujo en 0")
        self.assertGreater(len({c[L + 8] for c in cuadros}), 5, "el tamaño lo anima la consola")

    def test_los_par_hacen_cosas_distintas(self):
        cuadros = self._serie("Persecución")
        distintos = sum(1 for c in cuadros if abs(c[0] - c[10]) > 100)
        self.assertGreater(distintos, len(cuadros) // 4, "persecución: un PAR prendido y el otro no")

    def test_k800_sin_laser_queda_lo_mas_chico(self):
        # el K800 no se apaga por DMX: sin láser en la escena, tamaño mínimo, quieto y sin estrobo
        cuadros = self._serie("Marea")
        sin_laser = [c for c in cuadros if c[L] < 70]
        self.assertTrue(sin_laser, "la escena tiene momentos sin láser")
        self.assertTrue(all(c[L + 8] == 3 for c in sin_laser), "tamaño manual mínimo (0 sería el tamaño original, el más grande)")
        self.assertTrue(all(c[L + 3] == 0 for c in sin_laser), "sin estrobo")

    def test_cubos_girando_los_mueve_la_consola(self):
        # usuario 2026-12-18: el «automático» de la luz pone sus propios colores; los
        # cubos los gira la consola para que la luz real haga lo mismo que el 3D
        cuadros = self._serie("Rave", segundos=8)
        self.assertTrue(all(c[40] == 0 for c in cuadros), "nunca el movimiento automático de la luz")
        tilt1 = [c[21] for c in cuadros]
        self.assertGreater(max(tilt1) - min(tilt1), 150, "el cubo 1 da la vuelta")
        self.assertTrue(all(abs(c[21] + c[22] - 255) <= 1 for c in cuadros), "el cubo 2 gira para el otro lado")

    def test_cola_sin_bucle_termina(self):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        r.poner_cola([{"nombre": "Océano · Tranqui", "duracion": 10}], bucle=False)
        r.reproducir_cola()
        reloj.t = 11
        r.calcular()
        self.assertFalse(r.cola_activa)

    def test_tap_tempo(self):
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj)
        for i in range(4):
            reloj.t = i * 0.5
            r.tocar_tempo()
        self.assertEqual(r.bpm, 120)

    def test_cabeza_apunta_al_publico_no_al_techo(self):
        reloj = Reloj()
        montajes = {"3": {"tilt_base": 100, "invertir_pan": False, "invertir_tilt": False}}
        r = Reproductor(lambda: RESUMEN, reloj=reloj, montajes=lambda: montajes)
        r.fundido = 0
        r.activar("Océano · Tranqui")
        tilt1 = r.calcular()[21]          # canal 22: inclinación cabeza 1 de la doble cabeza
        centro = 127.5 + 100 / 360 * 255
        self.assertAlmostEqual(tilt1, centro, delta=30 / 360 * 255 + 1)
        self.assertGreater(tilt1, 170, "apunta a la pista, no a 128 (techo)")
        montajes["3"]["invertir_tilt"] = True
        self.assertLess(r.calcular()[21], 90, "invertido: el mismo ángulo para el otro lado")

    def test_no_pide_mas_de_lo_que_la_cabeza_gira(self):
        e = next(x for x in RESUMEN if x["numero"] == 3)
        angosta = {**e, "fisico": {**e["fisico"], "tilt_grados": 190}}
        from controldmx.escenas import Aspecto, escribir_equipo
        u = bytearray(512)
        escribir_equipo(u, angosta, Aspecto(tilt=1.0), True, {"tilt_base": 100})
        self.assertLessEqual(u[21], 255)
        self.assertLess(u[21], 255, "tope del recorrido, sin pasarse")

    def test_gran_master_no_mueve_las_cabezas(self):
        m = Motor()
        m.mascara_master = frozenset({0})
        m.poner_canal(1, 200)
        m.poner_canal(21, 200)           # pan de la doble cabeza
        m.poner_gran_master(0)
        s = m.salida()
        self.assertEqual((s[0], s[20]), (0, 200))

    def test_faders_mandan_sobre_la_escena(self):
        m = Motor()
        m.capa = lambda: bytes([10] * 512)
        m.poner_canal(2, 99)
        s = m.salida()
        self.assertEqual((s[0], s[1]), (10, 99))


if __name__ == "__main__":
    unittest.main()
