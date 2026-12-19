"""Pruebas de las escenas automáticas, la cola en bucle y el gran master por función."""

import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.apuntar import compensar_inclinacion, direccion_haz  # noqa: E402
from controldmx.escenario import validar  # noqa: E402
from controldmx.escenas import (COLOR_UNICO, ENERGIAS, PALETAS, UV_VISTO, Aspecto,  # noqa: E402
                                Reproductor, aspecto, escribir_equipo, todas)
from controldmx.patch import Equipo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402

PATCH = Patch.desde_dict(cargar_biblioteca(),
                         json.loads(((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json")).read_text(encoding="utf-8"))["patch"])
RESUMEN = PATCH.resumen()
# índice (desde 0) del primer canal del láser K800 en el show real (se movió de 51 a 101)
L = next(e["direccion"] for e in RESUMEN if e["perfil"] == "generico/laser-k800") - 1

# las 30 escenas, en su orden (no se pierde ninguna al rediseñar)
NOMBRES = ["Marea", "Atardecer dorado", "Bosque encantado", "Nebulosa", "Brasas", "Lounge neón",
           "Brisa tropical", "Velas", "Glaciar", "Aurora",
           "Corriente", "Fuego", "Persecución", "Pulso violeta", "Tormenta", "Ping-pong neón",
           "Carnaval", "Latido", "Ventisca", "Carrusel",
           "Ola gigante", "Cumbia", "Selva", "Rave", "Choque", "Láser show", "Fiesta tropical",
           "Reggaetón", "Techno blanco", "Festival"]


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class PruebasEscenas(unittest.TestCase):
    def test_hay_200_escenas_en_tres_energias(self):
        lista = todas()
        # tercera tanda (2026-12-19): 200 escenas; las 30 primeras siguen con su nombre y su
        # orden (colas guardadas, nombres viejos, MIDI)
        self.assertEqual(len(lista), 200)
        self.assertEqual({e.energia for e in lista}, set(ENERGIAS))
        # rediseño de paletas (2026-12-18): cada escena tiene la suya (antes eran 10
        # compartidas por energía); se conservan los nombres y el orden de las 30
        self.assertEqual([e.nombre for e in lista[:30]], NOMBRES)
        for e in lista:
            self.assertIn(e.paleta, PALETAS, e.nombre)
            self.assertGreaterEqual(len(e.tonos), 4, e.nombre)

    def test_las_luces_no_quedan_todas_del_mismo_color(self):
        # antes «suave» ponía a todas las luces del mismo color; ahora sólo los modos que lo
        # hacen a propósito (subidas en unísono, blanco) dejan un color único
        for e in todas():
            for i, m in enumerate(e.momentos):
                if m.color in COLOR_UNICO:
                    continue
                antes = sum(x.compases for x in e.momentos[:i]) * 4
                escala = 2 if e.energia == "Tranqui" else 1         # el reloj de las tranquilas va a la mitad
                iguales = 0
                muestras = [antes + m.compases * 4 * f for f in (0.35, 0.5, 0.62, 0.8, 0.93)]
                for g in muestras:
                    colores = {tuple(round(x, 2) for x in aspecto(e, g / 2 * escala, k, 5, 120, 1, golpe=g * escala).color)
                               for k in range(5)}
                    iguales += len(colores) == 1
                with self.subTest(e.nombre, momento=i):
                    self.assertLessEqual(iguales, 1, f"{e.nombre}, momento {i + 1} ({m.color}): todas iguales")

    def test_paletas_por_estilo(self):
        tonos = {e.nombre: e.tonos for e in todas()}
        # electrónicas: blanco frío y luz negra
        for nombre in ("Rave", "Techno blanco", "Pulso violeta", "Ventisca"):
            self.assertTrue(any(t[3] == 1 for t in tonos[nombre]), f"{nombre}: luz negra")
            self.assertTrue(any(t[2] >= 0.99 and t[0] > 0.7 and t[1] > 0.7 for t in tonos[nombre]), f"{nombre}: blanco frío")
        # tranquilas cálidas y románticas: blancos en Kelvin cálidos (azul bajo)
        for nombre in ("Atardecer dorado", "Velas", "Brasas"):
            self.assertTrue(any(t[0] == 1 and 0.3 < t[1] < 0.9 and t[2] < 0.5 for t in tonos[nombre]), nombre)
        # bailables: los pares que se reparten (i, i + n/2) son colores distintos de verdad
        for e in (x for x in todas() if x.energia == "Bailable"):
            n = len(e.tonos)
            for i in range(n):
                a, b = e.tonos[i], e.tonos[(i + n // 2) % n]
                self.assertGreater(sum(abs(x - y) for x, y in zip(a, b)), 0.6, f"{e.nombre}: par {i}")

    def test_transiciones_segun_el_tempo(self):
        escenas = {e.nombre: e for e in todas()}
        # tranquila: el color se funde, nunca salta de un cuadro al otro (25 cuadros/s)
        marea = escenas["Marea"]
        previo = None
        for i in range(25 * 60):
            t = i / 25
            c = aspecto(marea, t, 2, 5, 120, 1).color
            if previo:
                self.assertLess(max(abs(x - y) for x, y in zip(c, previo)), 0.08, f"Marea salta en t={t}")
            previo = c
        # bailable: corte seco en el golpe (el color no cambia dentro del tiempo)
        cumbia = escenas["Cumbia"]                       # momento 2 (golpe): tiempos 16 a 31
        for g in range(17, 31):
            a = aspecto(cumbia, 0, 0, 5, 120, 1, golpe=g + 0.02).color
            b = aspecto(cumbia, 0, 0, 5, 120, 1, golpe=g + 0.97).color
            siguiente = aspecto(cumbia, 0, 0, 5, 120, 1, golpe=g + 1.02).color
            self.assertEqual(a, b, f"golpe {g}: estable dentro del tiempo")
            self.assertNotEqual(b, siguiente, f"golpe {g}: cambia en el golpe")
        # rápida: cambia en el golpe con un fundido corto (¼ de tiempo)
        pp = escenas["Ping-pong neón"]                   # momento 2 (golpe): tiempos 16 a 31
        g = 21
        quieto = aspecto(pp, 0, 0, 5, 120, 1, golpe=g + 0.4).color
        self.assertEqual(quieto, aspecto(pp, 0, 0, 5, 120, 1, golpe=g + 0.95).color)
        medio = aspecto(pp, 0, 0, 5, 120, 1, golpe=g + 0.12).color
        anterior = aspecto(pp, 0, 0, 5, 120, 1, golpe=g - 0.05).color
        self.assertNotIn(medio, (quieto, anterior), "a mitad del fundido corto")

    def test_cambio_de_momento_fundido_en_tranquilas_y_seco_en_bailables(self):
        e = next(x for x in todas() if x.nombre == "Marea")
        # Marea: 8 compases de «ola» y 8 de «duo» (reloj a la mitad: tiempo 32 de la escena = 64)
        justo = aspecto(e, 0, 1, 5, 120, 1, golpe=64.0)
        antes = aspecto(e, 0, 1, 5, 120, 1, golpe=63.98)
        self.assertLess(abs(justo.nivel - antes.nivel), 0.05, "sin salto de nivel al cambiar de momento")
        self.assertLess(abs(justo.pan - antes.pan), 0.02, "sin salto de posición")
        b = next(x for x in todas() if x.nombre == "Rave")
        # Rave: del momento 1 (cubos rápido) al 2 (subida en unísono) en el tiempo 16, sin fundido
        colores = {aspecto(b, 0, k, 5, 120, 1, golpe=16.05).color for k in range(5)}
        self.assertEqual(len(colores), 1, "la subida entra en unísono enseguida")

    def test_tranqui_se_mueve_mas_lento_que_bailable(self):
        tranqui = next(e for e in todas() if e.energia == "Tranqui")
        bailable = next(e for e in todas() if e.energia == "Bailable")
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

    def test_nombres_viejos_siguen_cada_escena(self):
        r = Reproductor(lambda: RESUMEN)
        self.assertEqual(r._nombre_actual("Neón · Bailable"), "Láser show")
        self.assertEqual(r._nombre_actual("Rojo pasión · Tranqui"), "Velas")
        self.assertEqual(r._nombre_actual("Arcoíris · Rápida"), "Carrusel")

    def test_estado_muestra_la_paleta_en_hex(self):
        lista = Reproductor(lambda: RESUMEN).estado()["lista"]
        for x in lista:
            for c in x["colores"]:
                self.assertRegex(c, r"^#[0-9a-f]{6}$", x["nombre"])

    # ------------------------------------------- luz negra y blancos por LED

    def _luz(self, perfil, modo):
        return Patch(cargar_biblioteca(), [Equipo(1, "PAR", perfil, modo, 1)]).resumen()[0]

    def test_luz_negra_va_al_uv_y_en_rgb_se_ve_violeta(self):
        a = Aspecto(color=UV_VISTO, uv=1.0, nivel=1.0)
        uv = self._luz("generico/par-led-rgbwa-uv", "10 canales")
        u = bytearray(512)
        escribir_equipo(u, uv, a, False)
        v = {c["atributo"]: u[i] for i, c in enumerate(uv["canales"])}
        self.assertEqual(v["color.uv"], 255, "luz negra al LED UV")
        self.assertEqual((v["color.rojo"], v["color.verde"], v["color.azul"]), (0, 0, 0), "sin violeta por RGB")
        par = next(e for e in RESUMEN if e["numero"] == 1)                 # Onica Proton RGB
        u = bytearray(512)
        escribir_equipo(u, par, a, False)
        self.assertGreater(u[3], 200, "PAR RGB: azul")
        self.assertTrue(40 < u[1] < u[3], "PAR RGB: algo de rojo (violeta)")
        self.assertEqual(u[2], 0, "PAR RGB: sin verde")

    def test_blanco_calido_usa_el_led_blanco(self):
        e = next(x for x in todas() if x.nombre == "Velas")
        kelvin = e.tonos[0]                                  # 1800 K
        cabeza = next(x for x in RESUMEN if x["numero"] == 5)  # Double-Face RGBW
        u = bytearray(512)
        escribir_equipo(u, cabeza, Aspecto(color=kelvin[:3], nivel=1.0), False)
        v = {c["atributo"]: u[cabeza["inicio"] - 1 + i] for i, c in enumerate(cabeza["canales"])}
        self.assertEqual(v["color.azul"], 0)
        self.assertGreater(v["color.rojo"], 150)
        # 1800 K no tiene azul: sin LED blanco posible; con 9000 K (Glaciar) sí
        frio = next(x for x in todas() if x.nombre == "Glaciar").tonos[0]
        escribir_equipo(u, cabeza, Aspecto(color=frio[:3], nivel=1.0), False)
        v = {c["atributo"]: u[cabeza["inicio"] - 1 + i] for i, c in enumerate(cabeza["canales"])}
        self.assertGreater(v["color.blanco"], 180, "blanco frío por el LED blanco")

    # ------------------------------------------- inclinación del montaje

    def _haz(self, numero, montaje, a, celda="", cara=0):
        """Dirección del haz (como el 3D) con lo que escribe la escena para esa cabeza montada
        en un truss con ese montaje."""
        soporte = {"id": "a", "tipo": "truss", "x": 0, "z": -2, "altura": 3, "barra": 6, "posiciones": 6}
        esc = validar({"lugar": {"ancho": 20, "fondo": 20, "alto": 8}, "tarimas": [], "soportes": [soporte],
                       "montajes": {str(numero): {"soporte": "a", "posicion": 3, **montaje}}})
        e = next(x for x in RESUMEN if x["numero"] == numero)
        u = bytearray(512)
        escribir_equipo(u, e, a, False, esc["montajes"][str(numero)])
        valores = {}
        for i, c in enumerate(e["canales"]):
            if c["atributo"] in ("posicion.pan", "posicion.tilt"):
                valores[f"{c['atributo']}|{c.get('celda') or '*'}"] = u[e["inicio"] - 1 + i]
        return direccion_haz(esc, e, valores, celda, cara)[1]

    @staticmethod
    def _angulo(a, b):
        p = sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
        return math.degrees(math.acos(max(-1.0, min(1.0, p))))

    def test_compensar_inclinacion_sin_inclinacion_no_cambia(self):
        self.assertEqual(compensar_inclinacion(12.0, 100.0, 0), (12.0, 100.0))
        p, t = compensar_inclinacion(0.0, 100.0, 25)
        self.assertAlmostEqual(p, 0.0, places=6)
        self.assertAlmostEqual(t, 75.0, places=6, msg="de frente sólo se resta la inclinación")

    def test_double_face_inclinada_apunta_igual_que_derecha(self):
        # Double-Face (cara 1): el haz de la escena tiene que quedar donde quedaría con la
        # cabeza derecha, con cualquier inclinación y en cualquier punto del movimiento
        for incl in (8, 25, -15):
            # (0.3, 0.6): con el recorrido medido de la luz real (170°, 19/12/2026) el tilt alto
            # con −15° de inclinación queda fuera del recorrido y se recorta
            for pan, tilt in ((0, 0), (0.6, -0.5), (-0.8, 0.4), (0.3, 0.6)):
                a = Aspecto(pan=pan, tilt=tilt)
                derecha = self._haz(5, {"tilt_base": 50}, a)
                inclinada = self._haz(5, {"tilt_base": 50, "inclinacion": incl}, a)
                with self.subTest(inclinacion=incl, pan=pan, tilt=tilt):
                    # redondeo DMX: 540°/255 de pan y el recorrido de tilt del perfil /255
                    self.assertLess(self._angulo(derecha, inclinada), 2.0)

    def test_tilt_base_descuenta_la_inclinacion(self):
        # antes tilt_base no miraba la inclinación y el haz quedaba 25° más abajo que en
        # «Un solo punto» y en el 3D
        a = Aspecto()
        derecha = self._haz(5, {"tilt_base": 50}, a)
        u = bytearray(512)
        e = next(x for x in RESUMEN if x["numero"] == 5)
        escribir_equipo(u, e, a, False, {"tilt_base": 50, "inclinacion": 25})
        tilt = next(u[e["inicio"] - 1 + i] for i, c in enumerate(e["canales"]) if c["atributo"] == "posicion.tilt")
        recorrido = e["fisico"].get("tilt_grados", 190)     # 170° medidos con la luz (19/12/2026)
        self.assertAlmostEqual(tilt, 127.5 + 25 / recorrido * 255, delta=1, msg="tilt 25° (50 − 25)")
        self.assertLess(self._angulo(derecha, self._haz(5, {"tilt_base": 50, "inclinacion": 25}, a)), 1.0)

    def test_doble_cabeza_inclinada_se_acerca(self):
        # doble cabeza con ejes a 30°: el plano de cada cubo gira con el cuerpo y no se puede
        # corregir del todo; la compensación tiene que dejar el haz bastante más cerca
        a = Aspecto(pan=0.2, tilt=0.1)
        for incl in (8, 25):
            for celda in ("Cabeza 1", "Cabeza 2"):
                ref = self._haz(3, {"tilt_base": 100}, a, celda, 1)
                con = min(self._angulo(ref, self._haz(3, {"tilt_base": 100, "inclinacion": incl}, a, celda, k))
                          for k in range(4))
                with self.subTest(inclinacion=incl, celda=celda):
                    self.assertLess(con, incl * 0.6, "compensada: menos de la mitad del error")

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
