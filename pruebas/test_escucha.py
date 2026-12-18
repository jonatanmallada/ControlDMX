"""Escucha adaptativa de «Al ritmo» con señales sintéticas (sin micrófono).

Cada «tramo» es una sucesión de mediciones RMS cada 0,25 s (lo que manda la pantalla), en
dBFS con un poco de vaivén de golpe a golpe. Se prueba que los estados salgan iguales con
cualquier ganancia del micrófono, que haya histéresis y que la sensibilidad mueva los umbrales.
"""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.escucha import Escucha, a_db, factor, percentil  # noqa: E402

PASO = 0.25


class Banco:
    """Hace sonar un guion de tramos y anota estados y drops por tramo."""

    def __init__(self, ganancia_db=0.0, sensibilidad=0.5, semilla=7):
        self.e = Escucha(sensibilidad)
        self.t = 0.0
        self.ganancia = ganancia_db
        self.azar = random.Random(semilla)

    def tramo(self, segundos, db, hasta=None, vaiven=2.0):
        estados, drops = {}, 0
        n = int(segundos / PASO)
        for i in range(n):
            base = db if hasta is None else db + (hasta - db) * i / max(1, n - 1)
            nivel = base + self.ganancia + self.azar.uniform(-vaiven, vaiven)
            self.t += PASO
            if self.e.muestra(10 ** (nivel / 20), self.t):
                drops += 1
            s = self.e.estado(self.t)
            estados[s] = estados.get(s, 0) + 1
        return estados, drops

    def final(self):
        return self.e.estado(self.t)


def mayoria(estados):
    return max(estados, key=estados.get)


class PruebasBasicas(unittest.TestCase):
    def test_db_y_percentiles(self):
        self.assertAlmostEqual(a_db(1.0), 0.0)
        self.assertAlmostEqual(a_db(0.1), -20.0)
        self.assertEqual(a_db(0.0), -120.0)
        self.assertEqual(percentil([1, 2, 3, 4, 5], 0.5), 3)
        self.assertAlmostEqual(percentil([0, 10], 0.95), 9.5)

    def test_sensibilidad_mueve_los_umbrales(self):
        self.assertGreater(factor(0.0), 1.5)
        self.assertAlmostEqual(factor(0.5), 1.0)
        self.assertLess(factor(1.0), 0.6)

    def test_sin_mediciones_no_opina(self):
        e = Escucha()
        self.assertEqual(e.estado(0), "sin_audio")
        e.muestra(0.1, 0.25)
        self.assertEqual(e.estado(0.25), "sin_audio")


class PruebasGanancia(unittest.TestCase):
    GUION = [("ruido", 20, -62, None, 1.5), ("fuerte", 60, -15, None, 2.0), ("suave", 60, -27, None, 2.0),
             ("silencio", 15, -62, None, 1.5), ("fuerte2", 40, -14, None, 2.0)]

    def correr(self, ganancia):
        banco = Banco(ganancia)
        return {nombre: banco.tramo(seg, a, b, v) for nombre, seg, a, b, v in self.GUION}

    def test_los_estados_no_dependen_de_la_ganancia(self):
        referencia = self.correr(0)
        # (sin música escuchada todavía rige el límite absoluto de −50 dBFS para el ruido: el
        # ruido de este guion, a −62, se puede subir hasta 8 dB y seguir siendo ruido)
        for ganancia in (-12, 8):
            otra = self.correr(ganancia)
            for nombre in referencia:
                self.assertEqual(mayoria(otra[nombre][0]), mayoria(referencia[nombre][0]),
                                 f"{nombre} con {ganancia:+} dB")

    def test_cada_tramo_se_entiende(self):
        r = self.correr(0)
        self.assertEqual(mayoria(r["ruido"][0]), "silencio", "sólo ruido de sala: silencio")
        self.assertEqual(mayoria(r["fuerte"][0]), "movido")
        self.assertEqual(mayoria(r["silencio"][0]), "silencio")
        self.assertEqual(r["fuerte"][1] + r["fuerte2"][1], 0, "que arranque la música no es un drop")
        self.assertNotIn("silencio", r["suave"][0], "un tema suave después de uno fuerte no es silencio")

    def test_tema_suave_termina_tranquilo(self):
        banco = Banco()
        banco.tramo(60, -14)
        banco.tramo(70, -27)
        self.assertEqual(banco.final(), "tranquilo")
        self.assertLess(banco.e.energia_tema, 0.45)

    def test_prendido_con_la_musica_sonando(self):
        banco = Banco()
        estados, drops = banco.tramo(20, -18)
        self.assertNotIn("silencio", estados, "un nivel alto y parejo desde el arranque es música")
        self.assertEqual(drops, 0)

    def test_silencio_digital(self):
        banco = Banco()
        banco.tramo(30, -15)
        e = banco.e
        for _ in range(8):
            banco.t += PASO
            e.muestra(0.0, banco.t)
        self.assertEqual(e.estado(banco.t), "silencio")
        self.assertIsNotNone(e.silencio_desde)


class PruebasHisteresis(unittest.TestCase):
    def test_un_bache_corto_no_es_silencio(self):
        banco = Banco()
        banco.tramo(60, -15)
        estados, _ = banco.tramo(0.5, -70, vaiven=0.5)       # medio segundo de hueco
        self.assertNotIn("silencio", estados)
        banco.tramo(5, -15)
        self.assertNotEqual(banco.final(), "silencio")

    def test_salir_del_silencio_pide_un_poco_mas_que_el_umbral(self):
        banco = Banco()
        banco.tramo(60, -15)
        banco.tramo(5, -62, vaiven=1)
        self.assertEqual(banco.final(), "silencio")
        umbral = banco.e.umbral
        # justo encima del umbral (dentro de la histéresis): sigue en silencio
        for _ in range(8):
            banco.t += PASO
            banco.e.muestra(10 ** ((umbral + 1) / 20), banco.t)
        self.assertEqual(banco.e.estado(banco.t), "silencio")
        banco.tramo(1, -15, vaiven=0.5)
        self.assertNotEqual(banco.final(), "silencio")

    def test_movido_y_tranquilo_no_titilan(self):
        banco = Banco()
        banco.tramo(60, -14)
        cambios, antes = 0, None
        for i in range(24):                                  # 2 min alternando cada 5 s
            estados, _ = banco.tramo(5, -14 if i % 2 else -19)
            ahora = banco.final()
            if antes is not None and ahora != antes:
                cambios += 1
            antes = ahora
        self.assertLessEqual(cambios, 1, "un vaivén de 5 dB cada 5 s no cambia de movido a tranquilo")


class PruebasSubidaYDrop(unittest.TestCase):
    def armar(self, sensibilidad=0.5, ganancia=0.0):
        banco = Banco(ganancia, sensibilidad)
        banco.tramo(20, -62, vaiven=1.5)
        banco.tramo(60, -14)
        return banco

    def test_subida_y_drop(self):
        banco = self.armar()
        banco.tramo(12, -24)                                 # breakdown
        estados, drops = banco.tramo(12, -24, -15)           # build-up
        self.assertIn("subida", estados)
        self.assertEqual(drops, 0, "la rampa no es el drop")
        estados, drops = banco.tramo(10, -10)                # drop: 5 dB sobre lo más alto de la subida
        self.assertEqual(drops, 1)
        self.assertIn("caida", estados)

    def test_drop_sin_subida(self):
        banco = self.armar()
        banco.tramo(12, -25)
        _, drops = banco.tramo(10, -11)
        self.assertEqual(drops, 1)

    def test_dos_drops_seguidos_no(self):
        banco = self.armar()
        banco.tramo(10, -25)
        _, d1 = banco.tramo(2, -11)
        banco.tramo(2, -25)
        _, d2 = banco.tramo(3, -11)
        self.assertEqual((d1, d2), (1, 0), "entre drops pasan al menos 8 s")

    def test_musica_pareja_sin_drops_ni_subidas(self):
        banco = self.armar()
        estados, drops = banco.tramo(120, -14, vaiven=3)
        self.assertEqual(drops, 0)
        self.assertNotIn("subida", estados)

    def test_drop_igual_con_otra_ganancia(self):
        for ganancia in (-15, 15):
            banco = self.armar(ganancia=ganancia)
            banco.tramo(12, -25)
            _, drops = banco.tramo(10, -11)
            self.assertEqual(drops, 1, f"{ganancia:+} dB")

    def test_la_sensibilidad_decide_los_drops_chicos(self):
        resultados = {}
        for s in (0.0, 1.0):
            banco = self.armar(sensibilidad=s)
            banco.tramo(12, -18)
            _, resultados[s] = banco.tramo(10, -12)          # salto de 6 dB
        self.assertEqual(resultados, {0.0: 0, 1.0: 1})

    def test_resumen_para_la_pantalla(self):
        banco = self.armar()
        r = banco.e.resumen(banco.t)
        self.assertEqual(r["estado"], "movido")
        self.assertEqual(r["nombre"], "Movido")
        self.assertTrue(0 <= r["nivel"] <= 1)
        self.assertLess(r["piso"], r["umbral"])
        self.assertLess(r["umbral"], r["techo"])


if __name__ == "__main__":
    unittest.main()
