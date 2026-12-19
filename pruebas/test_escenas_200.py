"""Las 200 escenas (tercera tanda, 2026-12-19) con las luces reales del usuario: Double-Face en 17
canales colgada, doble cabeza de 22 canales con los láseres de las puntas, K800 y dos PAR RGB,
con los montajes del show real (barra T a 2 m).

Cada escena se corre 64 s una sola vez (a 120 BPM, cuadros cada 0,25 s) y sobre esos cuadros
se verifica todo: tramos prohibidos, nada de programas internos, que no quede quieta, que
haya variedad y que cada familia haga lo que se pidió."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenas import (COLORES, ENERGIAS, MODOS, NOMBRES_VIEJOS, VELOCIDADES,  # noqa: E402
                                Reproductor, todas)
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402

DATOS = json.loads((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json").read_text(encoding="utf-8"))
# montajes del show real (shows/mis-luces.json, 19/12/2026)
MONTAJES = {
    "1": {"desplazamiento": -0.375, "inclinacion": 10.0, "tilt_base": 100.0},
    "2": {"desplazamiento": 0.375, "inclinacion": 10.0, "tilt_base": 100.0},
    "3": {"desplazamiento": 0.675, "inclinacion": 0.0, "tilt_base": 45.0},
    "4": {"desplazamiento": 0.375, "inclinacion": 0.0, "tilt_base": 100.0},
    "5": {"desplazamiento": -0.675, "inclinacion": 0.0, "tilt_base": 100.0, "giro": -90.0, "invertir_pan": True},
}


class Reloj:
    t = 0.0

    def __call__(self):
        return self.t


def _resumen():
    patch = [dict(e) for e in DATOS["patch"]]
    for e in patch:
        if e["perfil"] == "generico/double-face":
            e["modo"] = "17 canales"
    return Patch.desde_dict(cargar_biblioteca(), patch).resumen()


RESUMEN = _resumen()


def _canal(perfil, atributo, celda=""):
    """Índice (desde 0) en el universo del canal con ese atributo (y celda) de la luz."""
    e = next(x for x in RESUMEN if x["perfil"] == perfil)
    i = next(i for i, c in enumerate(e["canales"]) if c["atributo"] == atributo and (c.get("celda") or "") == celda)
    return e["direccion"] - 1 + i


DF, DC, K8, PAR = "generico/double-face", "generico/doble-cabeza-laser", "generico/laser-k800", "onica/proton-18-led-rgb"
PAR1 = next(x for x in RESUMEN if x["numero"] == 1)["direccion"] - 1
PAR2 = next(x for x in RESUMEN if x["numero"] == 2)["direccion"] - 1
DF0 = next(x for x in RESUMEN if x["perfil"] == DF)["direccion"] - 1
DC0 = next(x for x in RESUMEN if x["perfil"] == DC)["direccion"] - 1
K0 = next(x for x in RESUMEN if x["perfil"] == K8)["direccion"] - 1
PUNTA1, PUNTA2 = _canal(DC, "laser.modo", "Cabeza 1"), _canal(DC, "laser.modo", "Cabeza 2")

_CACHE = {}


def serie(nombre, segundos=64, paso=0.25, bpm=120):
    if nombre not in _CACHE:
        reloj = Reloj()
        r = Reproductor(lambda: RESUMEN, reloj=reloj, montajes=lambda: MONTAJES)
        r.fundido = 0
        r.bpm = bpm
        r.activar(nombre)
        cuadros = []
        for i in range(int(segundos / paso)):
            reloj.t = i * paso
            cuadros.append(bytes(r.calcular()))
        _CACHE[nombre] = cuadros
    return _CACHE[nombre]


def rgb(u, base, desde):
    return tuple(u[base + desde + k] for k in range(3))


class PruebasEscenas200(unittest.TestCase):
    def test_datos_de_cada_escena(self):
        lista = todas()
        self.assertEqual(len(lista), 200)
        self.assertEqual(len({e.nombre for e in lista}), 200, "nombres únicos")
        for e in lista:
            with self.subTest(e.nombre):
                self.assertIn(e.energia, ENERGIAS)
                self.assertTrue(e.estilo, "tiene estilo")
                self.assertIn(e.color, COLORES)
                self.assertTrue(set(e.colores_tag) <= set(COLORES) - {"dos", "multicolor"})
                self.assertIn(e.velocidad, VELOCIDADES)
                self.assertTrue(e.descripcion)
                self.assertGreaterEqual(len(e.momentos), 2)
                for m in e.momentos:
                    for campo, modos in MODOS.items():
                        self.assertIn(getattr(m, campo), modos, campo)
        # los nombres viejos siguen apuntando a las 30 de siempre
        self.assertTrue(all(v in {e.nombre for e in lista[:30]} for v in NOMBRES_VIEJOS.values()))

    def test_filtros_cubren_colores_y_velocidades(self):
        lista = todas()
        for c in ("rojo", "naranja", "amarillo", "verde", "cian", "azul", "violeta", "rosa", "blanco"):
            self.assertGreaterEqual(sum(c in e.colores_tag for e in lista), 8, c)
        for v in VELOCIDADES:
            self.assertGreaterEqual(sum(e.velocidad == v for e in lista), 30, v)
        estilos = {e.estilo for e in lista}
        for s in ("Para cantar", "Color + flash", "Sólo láser", "Casamiento", "XV", "Cumbia", "Cuarteto",
                  "Reggaetón", "Electrónica", "Rock", "Pop", "Carnaval", "Cierre", "Ambiente", "Romántica"):
            self.assertIn(s, estilos)
        self.assertGreaterEqual(sum(e.estilo == "Color + flash" for e in lista), 12)
        self.assertGreaterEqual(sum(e.estilo == "Sólo láser" for e in lista), 4)

    def test_tramos_prohibidos_y_sin_programas(self):
        # Double-Face: canal 5 (velocidad) ≤ 249, 16 (auto/sonido) ≤ 7, 17 (reset) < 250, tilt en
        # posición (≤ 127, de 128 para arriba gira solo); doble cabeza: macro de color y
        # automático en «ninguno», reset < 250; PAR: programa < 50; K800: nunca los programas
        # (modo 70–209, barridos > 160, tamaño automático > 92, dibujo gradual)
        for e in todas():
            for i, u in enumerate(serie(e.nombre)):
                with self.subTest(e.nombre, cuadro=i):
                    self.assertLessEqual(u[DF0 + 4], 249)
                    self.assertLessEqual(u[DF0 + 15], 7)
                    self.assertLess(u[DF0 + 16], 250)
                    self.assertLessEqual(u[DF0 + 2], 127)
                    self.assertLess(u[DC0 + 19], 64, "macro de color de la doble cabeza")
                    self.assertLess(u[DC0 + 20], 30, "automático de la doble cabeza")
                    self.assertLess(u[DC0 + 21], 250)
                    self.assertLess(u[DC0 + 3], 250)
                    for p in (PAR1, PAR2):
                        self.assertLess(u[p + 5], 50, "programa del PAR")
                    self.assertFalse(70 <= u[K0] <= 209, "programas del K800")
                    self.assertLessEqual(u[K0 + 4], 160)
                    self.assertLessEqual(u[K0 + 6], 160)
                    self.assertLessEqual(u[K0 + 8], 92)
                    self.assertEqual(u[K0 + 9], 0)

    def test_ninguna_escena_queda_quieta(self):
        pan_df, pan_dc = DF0, DC0
        for e in todas():
            cuadros = serie(e.nombre)
            with self.subTest(e.nombre):
                self.assertGreater(len(set(cuadros)), 40, "el DMX cambia a lo largo de 64 s")
                # las cabezas se mueven (salvo «Sólo láser», donde la Double-Face está apagada)
                self.assertGreater(max(c[pan_dc] for c in cuadros) - min(c[pan_dc] for c in cuadros), 8,
                                   "la doble cabeza se mueve")
                if e.estilo != "Sólo láser":
                    self.assertGreater(max(c[pan_df] for c in cuadros) - min(c[pan_df] for c in cuadros), 4,
                                       "la Double-Face se mueve")
                    # el color o el nivel de los PAR cambian (no queda una foto)
                    self.assertGreater(len({c[PAR1:PAR1 + 5] for c in cuadros}), 2)

    def test_variedad_entre_escenas(self):
        lista = todas()
        movs = {tuple(m.mov for m in e.momentos) for e in lista}
        self.assertGreater(len(movs), 120, "combinaciones de movimiento distintas")
        coreos = {tuple((m.color, m.luz, m.mov, m.estrobo, m.laser, m.cubos) for m in e.momentos) for e in lista}
        self.assertGreater(len(coreos), 180, "coreografías distintas (no copias con otro nombre)")
        # las familias por color comparten la paleta de su color: 58 propias + 30 + 14 colores
        self.assertGreaterEqual(len({tuple(e.tonos) for e in lista}), 95, "paletas distintas")
        for campo in ("mov", "luz", "color", "estrobo", "laser", "cubos", "caras"):
            usados = {getattr(m, campo) for e in lista for m in e.momentos}
            self.assertGreaterEqual(len(usados), len(MODOS[campo]) - 2, f"se usan casi todos los modos de {campo}")
        # las rápidas y bailables usan al menos dos movimientos distintos
        for e in lista:
            if e.energia != "Tranqui":
                self.assertGreater(len({m.mov for m in e.momentos}), 1, e.nombre)

    def test_para_cantar_un_color_en_todas_y_despacio(self):
        for e in (x for x in todas() if x.estilo == "Para cantar"):
            cuadros = serie(e.nombre)
            dos = e.color == "dos"
            with self.subTest(e.nombre):
                self.assertEqual(e.energia, "Tranqui")
                for u in cuadros[8:]:
                    self.assertTrue(u[PAR1 + 4] <= 3 and u[DF0 + 6] <= 7, "sin flash")
                    self.assertTrue(u[PUNTA1] <= 9 and u[PUNTA2] <= 9, "láseres de las puntas apagados")
                    if not dos:
                        # las dos caras de la Double-Face del mismo color, los dos cubos iguales
                        self.assertEqual(u[DF0 + 7:DF0 + 11], u[DF0 + 11:DF0 + 15])
                        self.assertEqual(u[DC0 + 6:DC0 + 10], u[DC0 + 13:DC0 + 17])
                # el color no salta: entre cuadros (0,25 s) el rojo/verde/azul de los PAR cambian poco
                saltos = max(max(abs(a - b) for a, b in zip(x[PAR1 + 1:PAR1 + 4], y[PAR1 + 1:PAR1 + 4]))
                             for x, y in zip(cuadros, cuadros[1:]))
                self.assertLess(saltos, 40)
                # las cabezas recorren mucho, despacio
                pan = [c[DF0] for c in cuadros]
                self.assertGreater(max(pan) - min(pan), 20, "muchos lados")
                self.assertLess(max(abs(a - b) for a, b in zip(pan, pan[1:])), 12, "despacio")

    def test_color_y_flash(self):
        for e in (x for x in todas() if x.estilo == "Color + flash"):
            cuadros = serie(e.nombre)
            with self.subTest(e.nombre):
                # frase de color sólido: los dos PAR del mismo color (o los dos de la pareja), sin estrobo
                solidos = [c for c in cuadros[2:30] if c[PAR1 + 4] <= 3 and c[PAR1] > 200]
                self.assertTrue(solidos, "hay color sólido")
                # frase de flash: estrobo del PAR y de la Double-Face y flash de los láseres de las puntas
                self.assertTrue(any(c[PAR1 + 4] >= 4 for c in cuadros), "estrobo de los PAR")
                self.assertTrue(any(c[DF0 + 6] >= 8 for c in cuadros), "estrobo de la Double-Face")
                self.assertTrue(any(10 <= c[PUNTA1] <= 127 for c in cuadros), "flash del láser de la punta")
                # mucho movimiento: la Double-Face y la doble cabeza barren mucho
                for base, minimo in ((DF0, 30), (DC0, 40)):
                    pan = [c[base] for c in cuadros]
                    self.assertGreater(max(pan) - min(pan), minimo)
                tilt1 = [c[DC0 + 1] for c in cuadros]
                tilt2 = [c[DC0 + 2] for c in cuadros]
                self.assertTrue(any(a != b for a, b in zip(tilt1, tilt2)), "cada cubo para su lado")

    def test_solo_laser(self):
        for e in (x for x in todas() if x.estilo == "Sólo láser"):
            cuadros = serie(e.nombre)
            with self.subTest(e.nombre):
                for u in cuadros:
                    for p in (PAR1, PAR2):
                        self.assertEqual(u[p:p + 4], b"\0\0\0\0", "PAR apagado")
                    self.assertEqual(u[DF0 + 5], 0, "Double-Face sin intensidad")
                    self.assertEqual(u[DF0 + 7:DF0 + 15], bytes(8), "Double-Face sin color")
                    self.assertEqual(u[DC0 + 6:DC0 + 10] + u[DC0 + 13:DC0 + 17], bytes(8), "LED de la doble cabeza en 0")
                    self.assertGreater(u[DC0 + 4], 200, "intensidad general arriba para los láseres")
                    self.assertGreaterEqual(u[K0], 210, "K800 en manual")
                self.assertTrue(any(c[PUNTA1] >= 10 for c in cuadros) and any(c[PUNTA2] >= 10 for c in cuadros),
                                "prenden el láser rojo y el verde")
                tilt = [c[DC0 + 1] for c in cuadros]
                self.assertGreater(max(tilt) - min(tilt), 60, "los cubos giran y los rayos barren")

    def test_laseres_de_las_puntas(self):
        # tramos probados con la luz: 0–9 apagado, 10–127 flash, 128–255 intensidad
        tranqui = serie("Marea")
        self.assertTrue(all(c[PUNTA1] <= 9 and c[PUNTA2] <= 9 for c in tranqui), "apagados en las tranquilas")
        bailable = serie("Láser total")
        self.assertTrue(any(c[PUNTA1] >= 128 for c in bailable), "rojo a intensidad")
        self.assertTrue(any(c[PUNTA2] >= 128 for c in bailable), "verde a intensidad")
        self.assertTrue(any(c[PUNTA1] >= 128 and c[PUNTA2] <= 9 for c in bailable), "rojo y verde se turnan")
        flash = serie("Rojo · Color y flash")
        self.assertTrue(any(10 <= c[PUNTA1] <= 127 for c in flash), "flash del láser en los flashes")

    def test_dos_caras_y_dos_cubos_por_separado(self):
        distintas = cubos = 0
        for e in todas():
            cuadros = serie(e.nombre)
            distintas += any(c[DF0 + 7:DF0 + 10] != c[DF0 + 11:DF0 + 14] and c[DF0 + 5] > 50 for c in cuadros)
            cubos += any(abs(c[DC0 + 1] - c[DC0 + 2]) > 20 for c in cuadros)
        self.assertGreater(distintas, 100, "escenas con las caras de la Double-Face en colores distintos")
        self.assertGreater(cubos, 100, "escenas con los cubos moviéndose cada uno a su lado")


if __name__ == "__main__":
    unittest.main()
