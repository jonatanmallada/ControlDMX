"""«Un solo punto» en las estructuras de truss (recto, L, aro, semiaro, techo), la
inclinación del montaje en las cabezas y la doble cabeza con ejes inclinados.

Las poses esperadas están calculadas a mano a partir de armarEquipo() de web\\escenario.js:
  · altura de la luz: apoyada = altura + 0,29 (truss) + 0,02; colgada = altura − 0,02;
  · lugar sobre la estructura = escenario.punto_montaje (x, z, giro de la posición);
  · giro total = giro de la estructura + giro del montaje + giro de la posición;
  · colgada = dada vuelta (rotación de 180° sobre z).
"""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.apuntar import (_ejes_doble_cabeza, apuntar, direccion_haz, distancia_a_haz,  # noqa: E402
                                pose, pose_cabeza)
from controldmx.escenario import validar  # noqa: E402
from pruebas.test_pixeles import consola_con_barras  # noqa: E402

R2 = math.sqrt(0.5)
LUGAR = {"ancho": 20, "fondo": 20, "alto": 8}

TRUSS = {"id": "a", "tipo": "truss", "x": 1, "z": -2, "altura": 3, "barra": 6, "posiciones": 6}
L = {"id": "l", "tipo": "truss_l", "x": 0, "z": 0, "altura": 3, "barra": 4, "brazo": 2, "posiciones": 6}
ARO = {"id": "o", "tipo": "aro", "x": 0, "z": 1, "altura": 3.6, "barra": 4, "posiciones": 4, "mirar": "afuera"}
SEMIARO = {"id": "s", "tipo": "semiaro", "x": 0, "z": 0, "altura": 3, "barra": 4, "posiciones": 2, "mirar": "afuera"}
TECHO = {"id": "t", "tipo": "techo", "x": 0, "z": -3, "altura": 3.4, "barra": 6, "brazo": 4, "posiciones": 4}

# (estructura, montaje, posición esperada, adelante esperado (0,0,1 girado), arriba esperado)
CASOS = [
    # truss recto de 6 m en 6 posiciones: centros a −2,5 −1,5 … 2,5 del medio
    ("truss p2 apoyada", TRUSS, {"posicion": 2}, (-0.5, 3.31, -2), (0, 0, 1), (0, 1, 0)),
    ("truss p5 colgada", TRUSS, {"posicion": 5, "lado": "inferior"}, (2.5, 2.98, -2), (0, 0, 1), (0, -1, 0)),
    # girado 90°: la barra queda a lo largo de z; (−1,5; 0) → (0; 1,5) y la luz mira a +x
    ("truss girado 90", {**TRUSS, "giro": 90}, {"posicion": 2}, (1, 3.31, -0.5), (1, 0, 0), (0, 1, 0)),
    # L: 4 m + brazo de 2 m = 6 m en 6 posiciones, una por metro desde la punta izquierda
    ("L tramo principal", L, {"posicion": 1}, (-1.5, 3.31, 0), (0, 0, 1), (0, 1, 0)),
    # posición 5: 4,5 m → 0,5 m sobre el brazo, en (2; 0,5), mirando hacia adentro (−x)
    ("L brazo", L, {"posicion": 5}, (2, 3.31, 0.5), (-1, 0, 0), (0, 1, 0)),
    # la misma L girada 30°: (2; 0,5) → (2·cos30 + 0,5·sen30; −2·sen30 + 0,5·cos30)
    ("L girada 30", {**L, "giro": 30}, {"posicion": 5}, (1.9820508, 3.31, -0.5669873),
     (-math.sqrt(3) / 2, 0, 0.5), (0, 1, 0)),
    ("L brazo colgada", L, {"posicion": 5, "lado": "inferior"}, (2, 2.98, 0.5), (-1, 0, 0), (0, -1, 0)),
    # aro de 4 m, 4 posiciones: la 1 a 225° (atrás a la izquierda), mirando afuera
    ("aro afuera", ARO, {"posicion": 1}, (-1.414, 3.91, 1 - 1.414), (-R2, 0, -R2), (0, 1, 0)),
    ("aro p3 afuera", ARO, {"posicion": 3}, (1.414, 3.91, 1 + 1.414), (R2, 0, R2), (0, 1, 0)),
    # adentro y colgada: mira al centro del aro
    ("aro adentro colgada", {**ARO, "mirar": "adentro"}, {"posicion": 1, "lado": "inferior"},
     (-1.414, 3.58, 1 - 1.414), (R2, 0, R2), (0, -1, 0)),
    # semiaro de 4 m, 2 posiciones a −45° y 45° (la curva hacia el público)
    ("semiaro p1", SEMIARO, {"posicion": 1}, (-1.414, 3.31, 1.414), (-R2, 0, R2), (0, 1, 0)),
    ("semiaro p2", SEMIARO, {"posicion": 2}, (1.414, 3.31, 1.414), (R2, 0, R2), (0, 1, 0)),
    # techo 6 × 4: recorrido izq. (4 m) + frente (6) + der. (4) = 14 m, 3,5 m por posición
    ("techo costado izquierdo", TECHO, {"posicion": 1}, (-3, 3.71, -3.25), (1, 0, 0), (0, 1, 0)),
    ("techo frente", TECHO, {"posicion": 2}, (-1.75, 3.71, -1), (0, 0, 1), (0, 1, 0)),
    ("techo frente derecha", TECHO, {"posicion": 3}, (1.75, 3.71, -1), (0, 0, 1), (0, 1, 0)),
    ("techo costado derecho colgada", TECHO, {"posicion": 4, "lado": "inferior"}, (3, 3.38, -3.25),
     (-1, 0, 0), (0, -1, 0)),
]


def escenario(soporte, montaje, numero=5):
    return validar({"lugar": LUGAR, "tarimas": [], "soportes": [soporte],
                    "montajes": {str(numero): {"soporte": soporte["id"], **montaje}}})


def girar(rot, v):
    return tuple(sum(rot[i][k] * v[k] for k in range(3)) for i in range(3))


class PoseEnEstructuras(unittest.TestCase):
    def test_poses_calculadas_a_mano(self):
        for nombre, soporte, montaje, lugar, adelante, arriba in CASOS:
            with self.subTest(nombre):
                p, rot = pose(escenario(soporte, montaje), 5)
                for a, b in zip(p, lugar):
                    self.assertAlmostEqual(a, b, places=3, msg=f"{nombre}: posición {p}")
                for a, b in zip(girar(rot, (0, 0, 1)), adelante):
                    self.assertAlmostEqual(a, b, places=3, msg=f"{nombre}: hacia dónde mira")
                for a, b in zip(girar(rot, (0, 1, 0)), arriba):
                    self.assertAlmostEqual(a, b, places=3, msg=f"{nombre}: arriba")

    def test_giro_del_montaje_se_suma(self):
        # en el brazo de la L (−90°) con 20° más del montaje mira a −70°
        _, rot = pose(escenario(L, {"posicion": 5, "giro": 20}), 5)
        a = math.radians(-70)
        for x, y in zip(girar(rot, (0, 0, 1)), (math.sin(a), 0, math.cos(a))):
            self.assertAlmostEqual(x, y, places=6)

    def test_inclinacion_en_cabezas(self):
        # 20° de inclinación: el cuerpo se va hacia adelante y abajo (como el PAR en el 3D)
        esc = escenario(TRUSS, {"posicion": 2, "inclinacion": 20})
        p0, _ = pose(esc, 5)
        p, rot = pose_cabeza(esc, 5)
        self.assertEqual(p, p0, "la inclinación no mueve el punto de montaje")
        a = math.radians(20)
        for x, y in zip(girar(rot, (0, 0, 1)), (0, -math.sin(a), math.cos(a))):
            self.assertAlmostEqual(x, y, places=6)
        for x, y in zip(girar(rot, (0, 1, 0)), (0, math.cos(a), math.sin(a))):
            self.assertAlmostEqual(x, y, places=6)


class ApuntarEnEstructuras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c, _ = consola_con_barras()
        cls.equipos = {e["numero"]: e for e in c._resumen}
        cls.lista = list(cls.equipos.values())

    def medir(self, esc, numero, valores, punto, celda="", caras=4):
        return min(distancia_a_haz(punto, *direccion_haz(esc, self.equipos[numero], valores, celda, cara))
                   for cara in range(caras))

    def test_double_face_pega_en_todas_las_estructuras(self):
        puntos = ((0.0, 0.0, 2.0), (-2.0, 0.0, -1.0), (2.5, 0.0, 0.5))
        for nombre, soporte, montaje, *_ in CASOS:
            for incl in (0, 25):
                esc = escenario(soporte, {**montaje, "inclinacion": incl})
                for punto in puntos:
                    with self.subTest(nombre, inclinacion=incl, punto=punto):
                        r = apuntar(self.lista, esc, [5], punto)
                        self.assertIn(5, r["valores"], r["avisos"])
                        medido = self.medir(esc, 5, r["valores"][5], punto, caras=2)
                        # redondeo DMX: 540°/255 ≈ 2,1° de pan → unos cm a 5 m
                        self.assertLess(medido, 0.2)
                        self.assertAlmostEqual(r["errores"][5][""], medido, places=3)

    def test_doble_cabeza_un_cubo_pega_y_se_informa_el_otro(self):
        for nombre, soporte, montaje, *_ in CASOS:
            esc = escenario(soporte, montaje, numero=3)
            for punto in ((0.0, 0.0, 4.0), (-4.0, 0.0, 2.0)):
                with self.subTest(nombre, punto=punto):
                    r = apuntar(self.lista, esc, [3], punto)
                    self.assertIn(3, r["valores"], r["avisos"])
                    v = r["valores"][3]
                    medidos = {c: self.medir(esc, 3, v, punto, c) for c in ("Cabeza 1", "Cabeza 2")}
                    for c, m in medidos.items():
                        self.assertAlmostEqual(r["errores"][3][c], m, places=3)
                    # un cubo pega, salvo que el punto quede a más de 60° de la horizontal
                    # (casi debajo: con ejes a 30° ningún cubo llega) y entonces se dice eso
                    p, _ = pose(esc, 3)
                    caida = math.degrees(math.atan2(p[1] - punto[1], math.hypot(p[0] - punto[0], p[2] - punto[2])))
                    if caida < 58:
                        self.assertLess(min(medidos.values()), 0.2, "un cubo pega en el punto")
                    elif min(medidos.values()) > 0.2:
                        self.assertTrue(any("vertical" in a for a in r["avisos"]), r["avisos"])
                    if max(medidos.values()) > 0.2:
                        self.assertTrue(any("m del punto" in a for a in r["avisos"]), "se avisa en metros")

    def test_doble_cabeza_pegan_los_dos_donde_se_cruzan_los_planos(self):
        # Con ejes a 30° los dos planos de giro se cortan en una recta horizontal a
        # ex·cot(30°) por encima de los centros de los cubos: ahí pegan los dos.
        ex, ey, ang = _ejes_doble_cabeza(self.equipos[3]["fisico"])
        esc = escenario(TRUSS, {"posicion": 2}, numero=3)
        p, _ = pose(esc, 3)
        y = p[1] + 0.085 + ey + ex / math.tan(ang)
        punto = (p[0] + 2.0, y, p[2] + 3.0)
        r = apuntar(self.lista, esc, [3], punto)
        self.assertEqual(r["avisos"], [])
        self.assertLess(max(r["errores"][3].values()), 0.15)

    def test_doble_cabeza_ejes_derechos_reparte(self):
        # ejes derechos: planos paralelos a 2·ex; los dos quedan cerca (se reparte)
        equipos = dict(self.equipos)
        equipos[3] = {**equipos[3], "fisico": {**equipos[3]["fisico"], "angulo_ejes_grados": 0}}
        esc = escenario(L, {"posicion": 5}, numero=3)
        r = apuntar(list(equipos.values()), esc, [3], (-1.0, 0.0, 3.0))
        self.assertEqual(r["avisos"], [])
        self.assertLess(max(r["errores"][3].values()), 0.2)

    def test_punto_debajo_avisa_que_no_llega_tan_vertical(self):
        esc = escenario(TRUSS, {"posicion": 2}, numero=3)
        p, _ = pose(esc, 3)
        r = apuntar(self.lista, esc, [3], (p[0] + 0.3, 0.0, p[2] + 0.3))
        self.assertTrue(any("vertical" in a for a in r["avisos"]), r["avisos"])


if __name__ == "__main__":
    unittest.main()
