"""Pruebas de las barras LED / matrix por píxel y de «Un solo punto» (apuntar cabezas)."""

import asyncio
import json
import math
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.apuntar import apuntar, direccion_haz, piso_en, pose  # noqa: E402
from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.ejecutores import EFECTOS_PRESET  # noqa: E402
from controldmx.escenario import ejemplo, validar  # noqa: E402
from controldmx.escenas import _hsl, _rgb  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.pixeles import celdas_pixel, disposicion, elementos, invertida, unidades  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402

B8, B12, MX = 100, 130, 170          # direcciones de la barra de 8, la de 12 y la matrix


def consola_con_barras():
    """El show real más dos barras y una matrix montadas en el trípode:
    barra de 12 a la izquierda (posición 1 colgada), matrix (2 colgada), barra de 8 a la derecha (6)."""
    carpeta = Path(tempfile.mkdtemp())
    ruta = carpeta / "show.json"
    shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
    show = json.loads(ruta.read_text(encoding="utf-8"))
    patch = show.pop("patch")
    patch += [
        {"numero": 6, "nombre": "Barra 8", "perfil": "generico/barra-led-8-pixeles", "modo": "24 canales", "direccion": B8},
        {"numero": 7, "nombre": "Barra 12", "perfil": "generico/barra-led-12-pixeles", "modo": "36 canales", "direccion": B12},
        {"numero": 8, "nombre": "Matrix", "perfil": "generico/matrix-3x3-rgb", "modo": "27 canales", "direccion": MX},
    ]
    escenario = show.get("escenario") or ejemplo()
    escenario["montajes"].update({
        "6": {"soporte": "t", "posicion": 6, "lado": "superior"},
        "7": {"soporte": "t", "posicion": 1, "lado": "inferior"},
        "8": {"soporte": "t", "posicion": 2, "lado": "inferior"},
    })
    show["escenario"] = validar(escenario)
    show.pop("escenas", None)
    motor = Motor()
    c = Consola(motor, SalidaNula(), Patch.desde_dict(cargar_biblioteca(), patch), ruta, show)
    return c, motor


def pixel(s, direccion, n):
    """(r, g, b) del píxel n (desde 1) de una barra RGB."""
    i = direccion - 1 + (n - 1) * 3
    return tuple(s[i:i + 3])


class PruebasPerfiles(unittest.TestCase):
    def test_perfiles_genericos(self):
        b = cargar_biblioteca()
        for clave, canales, pixeles in (("generico/barra-led-8-pixeles", 24, 8),
                                        ("generico/barra-led-12-pixeles", 36, 12),
                                        ("generico/matrix-3x3-rgb", 27, 9)):
            p = b[clave]
            self.assertEqual(p.tipo, "barra")
            m = p.modos[0]
            self.assertEqual(m.cantidad, canales)
            self.assertEqual(list(m.celdas), [f"Píxel {i}" for i in range(1, pixeles + 1)])
        self.assertEqual(b["generico/matrix-3x3-rgb"].fisico["pixeles"], {"columnas": 3, "filas": 3})

    def test_unidades_de_la_matrix_por_columna(self):
        c, _ = consola_con_barras()
        mx = next(e for e in c._resumen if e["numero"] == 8)
        self.assertEqual(disposicion(mx), (3, 3))
        self.assertEqual(unidades(mx), [["Píxel 1", "Píxel 4", "Píxel 7"], ["Píxel 2", "Píxel 5", "Píxel 8"],
                                        ["Píxel 3", "Píxel 6", "Píxel 9"]])
        barra = next(e for e in c._resumen if e["numero"] == 6)
        self.assertEqual(len(celdas_pixel(barra)), 8)

    def test_barras_al_reves(self):
        self.assertFalse(invertida({"lado": "superior", "giro": 10}))
        self.assertTrue(invertida({"lado": "inferior", "giro": 0}))
        self.assertTrue(invertida({"lado": "superior", "giro": 180}))
        self.assertFalse(invertida({"lado": "inferior", "giro": -170}))
        c, _ = consola_con_barras()
        barra = next(e for e in c._resumen if e["numero"] == 6)
        self.assertEqual(unidades(barra, True)[0], ["Píxel 8"])

    def test_elementos_segun_el_reparto(self):
        c, _ = consola_con_barras()
        eq = [e for e in c._resumen if e["numero"] in (6, 7, 1)]
        self.assertEqual(len(elementos(eq, "entera")), 3)
        linea = elementos(eq, "linea")
        self.assertEqual(len(linea), 1 + 8 + 12)
        self.assertEqual({p["total"] for p in linea}, {21})
        por_barra = elementos(eq, "por_barra")
        self.assertEqual(sorted({(p["equipo"]["numero"], p["total"]) for p in por_barra}), [(1, 1), (6, 8), (7, 12)])


class PruebasEfectosPorPixel(unittest.TestCase):
    def setUp(self):
        self.c, self.m = consola_con_barras()
        self.ej = self.c.ejecutores

    def efecto(self, preset, luces, pixeles, **extra):
        datos = {**json.loads(json.dumps(EFECTOS_PRESET[preset])), "luces": luces, "pixeles": pixeles, **extra}
        self.ej.configurar(1, tipo="efecto", modo="toggle", datos=datos)
        self.ej.presionar(1)

    def salida_en(self, golpe):
        self.c.reproductor._golpe_base = golpe
        self.c.reproductor._t_base = time.monotonic()
        return self.m.salida()

    def test_persecucion_recorre_cada_barra(self):
        self.efecto("Persecución", [6], "por_barra")
        s = self.salida_en(0.0)
        # cuadrada, 1 ciclo repartido en 8 píxeles: la primera mitad prendida (en blanco)
        for n in range(1, 5):
            self.assertEqual(pixel(s, B8, n), (255, 255, 255), f"píxel {n}")
        for n in range(5, 9):
            self.assertEqual(pixel(s, B8, n), (0, 0, 0), f"píxel {n}")
        s = self.salida_en(0.5)                      # medio ciclo después se invierte
        self.assertEqual(pixel(s, B8, 1), (0, 0, 0))
        self.assertEqual(pixel(s, B8, 8), (255, 255, 255))

    def test_todas_en_una_linea(self):
        # barra de 12 (izquierda, colgada: su píxel 12 queda a la izquierda) + barra de 8
        # (derecha) = una tira de 20 píxeles; la primera mitad prendida
        self.efecto("Persecución", [6, 7], "linea")
        s = self.salida_en(0.0)
        prendidos = [pixel(s, B12, n) != (0, 0, 0) for n in range(12, 0, -1)] + \
                    [pixel(s, B8, n) != (0, 0, 0) for n in range(1, 9)]
        self.assertEqual(prendidos, [True] * 10 + [False] * 10)

    def test_cada_barra_entera_como_antes(self):
        self.ej.configurar(1, tipo="accion", modo="toggle", datos={"accion": "color", "color": "#ffffff"})
        self.ej.presionar(1)                         # base blanca para que se vea (va antes que el 2)
        self.ej.configurar(2, tipo="efecto", modo="toggle",
                           datos={**EFECTOS_PRESET["Persecución"], "luces": [6, 7], "pixeles": "entera"})
        self.ej.presionar(2)
        s = self.salida_en(0.0)
        b8 = {pixel(s, B8, n) for n in range(1, 9)}
        b12 = {pixel(s, B12, n) for n in range(1, 13)}
        self.assertEqual(len(b8), 1, "toda la barra igual")
        self.assertEqual(len(b12), 1, "toda la barra igual")
        self.assertNotEqual(b8, b12, "una barra prendida y la otra no")

    def test_ola_de_intensidad_por_pixel(self):
        self.efecto("Ola de intensidad", [6], "por_barra")
        s = self.salida_en(0.0)
        # seno con 2 tiempos de ciclo y golpe 0: fase = k/8 → 255 · (0,5 − 0,5·cos 2πk/8)
        for k in range(8):
            esperado = round(255 * (0.5 - 0.5 * math.cos(2 * math.pi * k / 8)))
            self.assertAlmostEqual(pixel(s, B8, k + 1)[0], esperado, delta=1, msg=f"píxel {k + 1}")

    def test_arcoiris_por_pixel(self):
        self.efecto("Arcoíris", [6], "por_barra")
        s = self.salida_en(0.0)
        for k in range(8):
            r, g, b = _hsl(k / 8 * 0.5)               # ciclo 8, reparto 0,5
            esperado = tuple(round(255 * v) for v in (r, g, b))
            for a, e in zip(pixel(s, B8, k + 1), esperado):
                self.assertAlmostEqual(a, e, delta=2)
        self.assertGreater(len({pixel(s, B8, n) for n in range(1, 9)}), 4, "colores distintos por píxel")

    def test_dos_colores_por_pixel(self):
        self.efecto("Dos colores", [7], "por_barra")
        s = self.salida_en(0.0)
        a, b = (tuple(round(255 * v) for v in _rgb(x)) for x in EFECTOS_PRESET["Dos colores"]["colores"])
        # colgada: recorre del píxel 12 al 1
        self.assertEqual([pixel(s, B12, n) for n in range(12, 0, -1)], [b] * 6 + [a] * 6)

    def test_matrix_recorre_columnas(self):
        self.efecto("Persecución", [8], "por_barra")
        s = self.salida_en(0.0)
        # 3 columnas; colgada, la de la izquierda es la de los píxeles 3, 6, 9: esa y la del
        # medio (fase 1/3) prendidas, la de 1, 4, 7 (fase 2/3) no
        for n in (3, 6, 9, 2, 5, 8):
            self.assertEqual(pixel(s, MX, n), (255, 255, 255), f"píxel {n}")
        for n in (1, 4, 7):
            self.assertEqual(pixel(s, MX, n), (0, 0, 0), f"píxel {n}")

    def test_reparto_invalido(self):
        with self.assertRaises(ValueError):
            self.ej.configurar(3, tipo="efecto", datos={**EFECTOS_PRESET["Persecución"], "pixeles": "raro"})


class PruebasEscenasPorPixel(unittest.TestCase):
    def test_las_escenas_pintan_por_pixel(self):
        c, m = consola_con_barras()
        c.reproductor.fundido = 0
        for nombre in ("Marea", "Corriente", "Festival"):
            c.reproductor.activar(nombre)
            vistos = set()
            for i in range(12):
                c.reproductor._golpe_base = 4 + i * 0.37
                c.reproductor._t_base = time.monotonic()
                s = m.salida()
                vistos.add(len({pixel(s, B8, n) for n in range(1, 9)}))
                self.assertGreater(max(s[B8 - 1:B8 - 1 + 24]), 0, f"{nombre}: la barra prende")
            self.assertGreater(max(vistos), 2, f"{nombre}: los píxeles no son todos iguales")

    def test_las_demas_luces_siguen_igual(self):
        c, m = consola_con_barras()
        c.reproductor.fundido = 0
        c.reproductor.activar("Velas")
        self.assertGreater(m.salida()[1], 100, "el PAR 1 sigue con el rojo de la escena")


# --------------------------------------------------------------- apuntar

def cae_en(origen, d, y):
    """Dónde corta el haz el plano horizontal de altura y."""
    k = (y - origen[1]) / d[1]
    return origen[0] + d[0] * k, origen[2] + d[2] * k, k


class PruebasApuntar(unittest.TestCase):
    def setUp(self):
        self.c, _ = consola_con_barras()
        self.esc = self.c.show["escenario"]
        self.equipos = {e["numero"]: e for e in self.c._resumen}

    def verificar(self, esc, numero, punto, tolerancia=0.15, celdas=("",)):
        r = apuntar(list(self.equipos.values()), esc, [numero], punto)
        self.assertIn(numero, r["valores"], r["avisos"])
        v = r["valores"][numero]
        for celda in celdas:
            mejor = None
            for cara in range(4):                    # doble cabeza: 4 caras · Double-Face: 2
                o, d = direccion_haz(esc, self.equipos[numero], v, celda, cara)
                if abs(d[1]) < 1e-6:
                    continue
                x, z, k = cae_en(o, d, punto[1])
                if k > 0:
                    dist = math.hypot(x - punto[0], z - punto[2])
                    mejor = dist if mejor is None else min(mejor, dist)
            self.assertIsNotNone(mejor, "el haz no va hacia el punto")
            self.assertLess(mejor, tolerancia, f"luz {numero} {celda}: cae a {mejor:.2f} m del punto")
        return r

    def test_pose_con_estructura_girada(self):
        esc = validar({"lugar": {"ancho": 12, "fondo": 10, "alto": 5}, "tarimas": [],
                       "soportes": [{"id": "a", "x": 1, "z": 0, "altura": 2, "barra": 1.2, "posiciones": 2, "giro": 90}],
                       "montajes": {"5": {"soporte": "a", "posicion": 2}}})
        p, _ = pose(esc, 5)
        for a, b in zip(p, (1.0, 2.02, -0.3)):
            self.assertAlmostEqual(a, b, places=3)

    def test_piso_sobre_la_tarima(self):
        # el trípode del show está parado sobre el módulo (1,75 m de alto)
        self.assertAlmostEqual(piso_en(self.esc, 3.85, -6.35), 1.75)
        self.assertEqual(piso_en(self.esc, 0, 3), 0.0)

    def test_double_face_cae_en_el_punto(self):
        for punto in ((2.0, 0.0, -2.0), (-3.0, 0.0, 1.5), (3.85, 1.75, -8.5), (6.0, 0.0, -6.0)):
            self.verificar(self.esc, 5, punto)

    def test_double_face_con_montajes_raros(self):
        base = {"lugar": {"ancho": 14, "fondo": 12, "alto": 6}, "tarimas": [
            {"id": "m", "ancho": 6, "fondo": 3, "alto": 1, "x": 0, "z": -4.5}]}
        casos = [
            ({"id": "p", "tipo": "portico", "x": 0, "z": -4, "altura": 3.5, "barra": 4, "posiciones": 4, "giro": 15},
             {"soporte": "p", "posicion": 3, "lado": "inferior", "giro": 30, "invertir_pan": True}),
            ({"id": "t", "tipo": "torre", "x": -4, "z": -2, "altura": 3, "posiciones": 4, "giro": -40},
             {"soporte": "t", "posicion": 3, "lado": "superior", "giro": 10, "invertir_tilt": True}),
            ({"id": "t", "tipo": "torre", "x": 4, "z": -2, "altura": 3, "posiciones": 4, "giro": 160},
             {"soporte": "t", "posicion": 4, "lado": "inferior"}),
            ({"id": "s", "tipo": "tripode", "x": 1, "z": -4, "altura": 2, "barra": 1.2, "posiciones": 4, "giro": -70},
             {"soporte": "s", "posicion": 1, "lado": "inferior", "giro": 45}),
        ]
        for soporte, montaje in casos:
            esc = validar({**base, "soportes": [soporte], "montajes": {"5": montaje}})
            for punto in ((0.0, 0.0, 2.0), (-2.0, 0.0, 0.0), (1.0, 1.0, -4.0)):
                with self.subTest(soporte=soporte["tipo"], lado=montaje["lado"], punto=punto):
                    self.verificar(esc, 5, punto, tolerancia=0.2)

    def test_doble_cabeza_con_ejes_derechos(self):
        self.equipos[3] = {**self.equipos[3], "fisico": {**self.equipos[3]["fisico"], "angulo_ejes_grados": 0}}
        for punto in ((2.0, 0.0, -2.0), (-2.0, 0.0, 0.0)):
            r = self.verificar(self.esc, 3, punto, tolerancia=0.25, celdas=("Cabeza 1", "Cabeza 2"))
            self.assertEqual(r["avisos"], [])

    def test_doble_cabeza_con_ejes_inclinados_avisa(self):
        r = apuntar(list(self.equipos.values()), self.esc, [3], (2.0, 0.0, 0.0))
        self.assertIn(3, r["valores"])
        self.assertIn("posicion.tilt|Cabeza 1", r["valores"][3])
        self.assertTrue(r["avisos"], "con ejes a 30° los cubos no pegan exacto: se avisa")
        # pero uno de los dos cubos sí cae en el punto
        cerca = []
        for celda in ("Cabeza 1", "Cabeza 2"):
            for cara in range(4):
                o, d = direccion_haz(self.esc, self.equipos[3], r["valores"][3], celda, cara)
                if d[1] < -1e-3:
                    x, z, _ = cae_en(o, d, 0.0)
                    cerca.append(math.hypot(x - 2.0, z))
        self.assertLess(min(cerca), 0.3)

    def test_solo_cabezas_moviles(self):
        r = apuntar(list(self.equipos.values()), self.esc, [1, 4, 6, 5], (0.0, 0.0, 0.0))
        self.assertEqual(list(r["valores"]), [5])

    def test_mensaje_pone_el_programador(self):
        class Falso:
            textos = []

            async def send_str(self, t):
                self.textos.append(t)
        asyncio.run(self.c.atender({"tipo": "prog_apuntar", "numeros": [5], "x": 2, "y": 0, "z": -2}, Falso()))
        prog = self.c.programador[5]
        self.assertIn("posicion.pan|*", prog)
        s = self.c.motor.salida()
        self.assertEqual(s[61 - 1], prog["posicion.pan|*"])
        self.assertEqual(s[62 - 1], prog["posicion.tilt|*"])
        # el pad (prog_poner sin celda) vuelve a mandar después de «Un solo punto»
        self.c.prog_poner([5], "posicion.tilt", 10)
        self.assertEqual(self.c.motor.salida()[62 - 1], 10)


if __name__ == "__main__":
    unittest.main()
