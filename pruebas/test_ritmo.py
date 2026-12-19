"""Pruebas de «Al ritmo», el botón de humo con temporizador y Move in Black."""

import asyncio
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import cargar_biblioteca  # noqa: E402
from controldmx.escenario import ejemplo, validar  # noqa: E402
from controldmx.escenas import EscenaPropia, Reproductor  # noqa: E402
from controldmx.humo import MAXIMO_MANUAL, Humo  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.move_in_black import MoveInBlack  # noqa: E402
from controldmx.patch import RUTA_SHOWS, Patch  # noqa: E402
from controldmx.protocolo import CANALES  # noqa: E402
from controldmx.ritmo import NOMBRE_REPOSO, AlRitmo, corregir_bpm  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402


class Reloj:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


class Pantalla:
    """Pantalla falsa: junta lo que le manda el servidor."""
    def __init__(self):
        self.recibido = []
        self.closed = False

    async def send_str(self, texto):
        self.recibido.append(json.loads(texto))


def consola():
    carpeta = Path(tempfile.mkdtemp())
    ruta = carpeta / "show.json"
    shutil.copy((RUTA_SHOWS.parent / "pruebas" / "datos" / "mis-luces.json"), ruta)
    show = json.loads(ruta.read_text(encoding="utf-8"))
    patch = Patch.desde_dict(cargar_biblioteca(), show.pop("patch"))
    show["escenario"] = validar(show.get("escenario") or ejemplo())
    show.pop("escenas", None)
    motor = Motor()
    return Consola(motor, SalidaNula(), patch, ruta, show), motor, ruta


def spot(numero=1, direccion=1):
    """Cabeza móvil de prueba: pan, tilt, dimmer, rueda de color (con tramos) y gobo."""
    atributos = ["posicion.pan", "posicion.tilt", "intensidad", "color.rueda", "haz.gobo"]
    rueda = [{"desde": 0, "hasta": 9, "nombre": "Blanco", "tipo": "color"},
             {"desde": 10, "hasta": 19, "nombre": "Rojo", "tipo": "color"},
             {"desde": 128, "hasta": 255, "nombre": "Giro continuo", "tipo": "giro"}]
    return {"numero": numero, "nombre": f"Spot {numero}", "perfil": "prueba/spot", "tipo": "cabeza_movil",
            "direccion": direccion, "fisico": {},
            "canales": [{"n": i + 1, "atributo": a, "nombre": a, "celda": ""} for i, a in enumerate(atributos)],
            "rangos": [[], [], [], rueda, []]}


# ------------------------------------------------------------------- Al ritmo

class PruebasGenero(unittest.TestCase):
    def test_corrige_la_octava_segun_el_genero(self):
        self.assertAlmostEqual(corregir_bpm(184, "reggaeton"), 92)
        self.assertAlmostEqual(corregir_bpm(64, "electronica"), 128)
        self.assertAlmostEqual(corregir_bpm(150, "lento"), 75)
        self.assertAlmostEqual(corregir_bpm(126, "electronica"), 126, msg="dentro del rango no se toca")
        self.assertAlmostEqual(corregir_bpm(184, ""), 184, msg="sin género no se corrige")

    def test_tempo_automatico_usa_el_genero(self):
        c, _, _ = consola()
        c.reproductor.bpm_auto = True
        asyncio.run(c.atender({"tipo": "ritmo_config", "genero": "reggaeton"}, Pantalla()))
        asyncio.run(c.atender({"tipo": "tempo_auto", "bpm": 186, "desde_golpe": 0, "confianza": 0.9}, Pantalla()))
        self.assertAlmostEqual(c.reproductor.bpm, 93, places=0)


class PruebasAlRitmo(unittest.TestCase):
    def armar(self, **config):
        reloj = Reloj()
        r = Reproductor(lambda: [], reloj=reloj)
        r.bpm = 120                                     # 2 golpes por segundo
        ritmo = AlRitmo(r, lambda: [], reloj=reloj, azar=random.Random(1))
        ritmo.configurar(activo=True, **config)
        return reloj, r, ritmo

    def test_cambia_cada_n_golpes_sin_repetir(self):
        reloj, r, ritmo = self.armar(golpes=8, fuente="Bailable")
        self.assertTrue(ritmo.tick())
        nombres = [r.activa.nombre]
        for _ in range(45):                             # 0,1 s por vuelta durante 4,5 s = 9 golpes
            reloj.t += 0.1
            if ritmo.tick():
                nombres.append(r.activa.nombre)
        self.assertEqual(len(nombres), 2, "un solo cambio en 8 golpes")
        for _ in range(400):
            reloj.t += 0.1
            if ritmo.tick():
                nombres.append(r.activa.nombre)
        energias = {r.escenas[n].energia for n in nombres}
        self.assertEqual(energias, {"Bailable"})
        self.assertTrue(all(a != b for a, b in zip(nombres, nombres[1:])), "nunca la misma dos veces seguidas")

    def test_filtra_por_estilo_y_color(self):
        # 200 escenas (2026-12-19): estilo y color elegidos mandan; si no hay en la energía de
        # la música, se buscan en cualquiera
        reloj, r, ritmo = self.armar(golpes=8, fuente="Bailable")
        ritmo.configurar(estilo="Color + flash", color="rojo")
        for _ in range(6):
            nombre = ritmo.elegir()
            self.assertEqual(r.escenas[nombre].estilo, "Color + flash")
            self.assertIn("rojo", r.escenas[nombre].colores_tag)
        ritmo.configurar(estilo="Para cantar", color="")
        self.assertEqual(r.escenas[ritmo.elegir()].estilo, "Para cantar", "aunque sean tranquilas")
        self.assertEqual(ritmo.a_dict()["estilo"], "Para cantar")
        ritmo.configurar(estilo="no existe")
        self.assertEqual(ritmo.estilo, "Para cantar", "estilo desconocido: no cambia")

    def test_genero_prefiere_sus_estilos_y_no_elige_solo_laser(self):
        reloj, r, ritmo = self.armar(golpes=8, fuente="Bailable", genero="cumbia")
        estilos = {r.escenas[ritmo.elegir()].estilo for _ in range(40)}
        self.assertTrue(estilos <= {"Cumbia", "Cachengue", "Fiesta", "Movida", "Carnaval"}, estilos)
        ritmo.configurar(genero="")
        self.assertNotIn("Sólo láser", {r.escenas[ritmo.elegir()].estilo for _ in range(200)})

    def test_elige_de_la_cola(self):
        reloj, r, ritmo = self.armar(golpes=8, fuente="cola")
        r.poner_cola([{"nombre": "Marea", "duracion": 60}, {"nombre": "Rave", "duracion": 60}], True)
        vistos = set()
        for _ in range(200):
            reloj.t += 0.1
            ritmo.tick()
            vistos.add(r.activa.nombre)
        self.assertEqual(vistos, {"Marea", "Rave"})

    def sonar(self, reloj, ritmo, segundos, db, vaiven=1.5, azar=None, tick=False):
        """Mediciones RMS cada 0,25 s (como las manda la pantalla), en dBFS."""
        azar = azar or random.Random(3)
        cambios = 0
        for _ in range(int(segundos * 4)):
            reloj.t += 0.25
            ritmo.energia(rms=10 ** ((db + azar.uniform(-vaiven, vaiven)) / 20))
            if tick and ritmo.tick():
                cambios += 1
        return cambios

    def test_la_energia_del_audio_elige_la_energia(self):
        reloj, r, ritmo = self.armar(fuente="auto")
        self.sonar(reloj, ritmo, 60, -14)               # tema fuerte y parejo: bailable
        self.assertEqual(ritmo.clase_energia(), "Bailable")
        self.sonar(reloj, ritmo, 90, -28)               # después un tema suave
        self.assertEqual(ritmo.clase_energia(), "Tranqui")
        ritmo.tick()
        self.assertEqual(r.activa.energia, "Tranqui")
        self.assertLess(r.ajuste_velocidad, 1.0, "tema suave: un poco más lento")

    def test_sin_audio_usa_el_genero(self):
        _, _, ritmo = self.armar(fuente="auto", genero="lento")
        self.assertEqual(ritmo.clase_energia(), "Tranqui")

    def test_la_energia_no_salta_por_un_vaiven(self):
        reloj, r, ritmo = self.armar(fuente="auto")
        self.sonar(reloj, ritmo, 60, -14)
        clases = set()
        for i in range(24):                             # 2 min con vaivenes de 5 dB cada 5 s
            self.sonar(reloj, ritmo, 5, -14 if i % 2 else -19)
            clases.add(ritmo.clase_energia())
        self.assertEqual(len(clases), 1, clases)

    def test_reposo_en_silencio_y_vuelve_con_la_musica(self):
        reloj, r, ritmo = self.armar(fuente="Rápida", reposo=True, reposo_segundos=5)
        for _ in range(20):
            reloj.t += 0.25
            ritmo.energia(0.6)                          # pantalla vieja: «nivel» 0..1
            ritmo.tick()
        self.assertEqual(r.activa.energia, "Rápida")
        for _ in range(28):                             # 7 s de silencio
            reloj.t += 0.25
            ritmo.energia(0.0)
            ritmo.tick()
        self.assertTrue(ritmo.en_reposo)
        self.assertEqual(r.activa.nombre, NOMBRE_REPOSO)
        self.assertEqual(ritmo.estado()["medidor"]["estado"], "silencio")
        for _ in range(3):                              # vuelve la música (medio segundo)
            reloj.t += 0.25
            ritmo.energia(0.6)
            ritmo.tick()
        self.assertFalse(ritmo.en_reposo)
        self.assertEqual(r.activa.energia, "Rápida")

    def test_reposo_con_silencio_relativo_y_cualquier_ganancia(self):
        for ganancia in (-20, 0, 15):
            reloj, r, ritmo = self.armar(fuente="Rápida", reposo=True, reposo_segundos=5)
            self.sonar(reloj, ritmo, 60, -20 + ganancia, tick=True)
            self.assertFalse(ritmo.en_reposo)
            # se corta la música: queda el ruido de la sala, 35 dB abajo (no es silencio digital)
            self.sonar(reloj, ritmo, 8, -55 + ganancia, tick=True)
            self.assertTrue(ritmo.en_reposo, f"{ganancia:+} dB")

    def test_sin_microfono_no_entra_en_reposo(self):
        reloj, r, ritmo = self.armar(fuente="Rápida", reposo=True, reposo_segundos=5)
        for _ in range(100):
            reloj.t += 0.25
            ritmo.tick()
        self.assertFalse(ritmo.en_reposo)

    def test_look_de_reposo_tenue_y_calido(self):
        c, m, _ = consola()
        c.reproductor.fundido = 0
        c.reproductor.activar_escena(c.ritmo.look_reposo())
        s = m.salida()
        self.assertEqual(s[0], round(0.22 * 255), "PAR 1 tenue")
        self.assertGreater(s[1], s[3], "más rojo que azul: cálido")

    def test_latigazo_en_el_drop(self):
        c, m, _ = consola()
        reloj = Reloj(100.0)
        c.ritmo._reloj = reloj
        c.ritmo.configurar(activo=True, latigazos=True)
        for _ in range(40):                             # 10 s tranquilos
            reloj.t += 0.25
            c.ritmo.energia(0.15)
        reloj.t += 0.25
        c.ritmo.energia(0.9)
        reloj.t += 0.25
        c.ritmo.energia(0.95)
        self.assertTrue(c.ritmo.estado()["latigazo"])
        self.assertEqual(c.ritmo.estado()["medidor"]["estado"], "caida")
        s = m.salida()
        self.assertEqual((s[0], s[1], s[2], s[3]), (255, 255, 255, 255), "PAR 1 a fondo en blanco")
        reloj.t += 1
        self.assertFalse(c.ritmo.estado()["latigazo"])

    def test_sin_latigazos_si_se_apagan(self):
        reloj, _, ritmo = self.armar(latigazos=False)
        for _ in range(40):
            reloj.t += 0.25
            ritmo.energia(0.15)
        reloj.t += 0.25
        ritmo.energia(0.95)
        reloj.t += 0.25
        ritmo.energia(0.95)
        self.assertFalse(ritmo.estado()["latigazo"])

    def test_el_drop_cambia_la_escena_ya(self):
        reloj, r, ritmo = self.armar(golpes=32, fuente="Bailable")
        self.assertTrue(ritmo.tick())
        antes = r.activa.nombre
        self.sonar(reloj, ritmo, 1, -14, tick=True)     # 32 golpes a 120 BPM = 16 s: no toca cambiar
        self.sonar(reloj, ritmo, 8, -25, tick=True)
        cambios = self.sonar(reloj, ritmo, 1, -12, tick=True)
        self.assertEqual(cambios, 1, "en el drop cambia sin esperar el fin de la frase")
        self.assertNotEqual(r.activa.nombre, antes)
        self.assertTrue(ritmo.estado()["latigazo"] or reloj.t > ritmo._latigazo_hasta)

    def test_sensibilidad_se_guarda(self):
        _, _, ritmo = self.armar(sensibilidad=0.8)
        self.assertEqual(ritmo.a_dict()["sensibilidad"], 0.8)
        self.assertEqual(ritmo.escucha.sensibilidad, 0.8)
        ritmo.configurar(sensibilidad=7)
        self.assertEqual(ritmo.sensibilidad, 1.0)

    def test_se_guarda_en_el_show_y_arranca_apagado(self):
        c, _, ruta = consola()
        asyncio.run(c.atender({"tipo": "ritmo_config", "activo": True, "golpes": 32, "genero": "cumbia",
                               "latigazos": False}, Pantalla()))
        self.assertIsNotNone(c.reproductor.activa, "al prenderlo pone una escena")
        guardado = json.loads(ruta.read_text(encoding="utf-8"))["al_ritmo"]
        self.assertEqual((guardado["golpes"], guardado["genero"], guardado["latigazos"]), (32, "cumbia", False))
        asyncio.run(c.atender({"tipo": "ritmo_config", "sensibilidad": 0.7}, Pantalla()))
        asyncio.run(c.atender({"tipo": "ritmo_energia", "rms": 0.05, "nivel": 0.2}, Pantalla()))
        self.assertAlmostEqual(c.ritmo.escucha.db, -26.0, places=1, msg="usa el RMS sin recortar")
        guardado = json.loads(ruta.read_text(encoding="utf-8"))["al_ritmo"]
        self.assertEqual(guardado["sensibilidad"], 0.7)
        otra = AlRitmo(Reproductor(lambda: []), lambda: [])
        otra.cargar(guardado)
        self.assertEqual((otra.golpes, otra.genero, otra.activo), (32, "cumbia", False))

    def test_la_cola_apaga_al_ritmo(self):
        c, _, _ = consola()
        c.reproductor.poner_cola([{"nombre": "Marea", "duracion": 60}], True)
        asyncio.run(c.atender({"tipo": "ritmo_config", "activo": True}, Pantalla()))
        self.assertFalse(c.reproductor.cola_activa)
        asyncio.run(c.atender({"tipo": "cola_reproducir"}, Pantalla()))
        self.assertFalse(c.ritmo.activo)


# ---------------------------------------------------------------------- humo

class PruebasHumo(unittest.TestCase):
    def con_maquina(self, perfil="generico/humo-2-canales", modo="2 canales"):
        c, m, _ = consola()
        reloj = Reloj(50.0)
        c.humo._reloj = reloj
        c.agregar_equipo("Humo", perfil, modo, 100)
        return c, m, reloj

    def test_sin_maquina_el_boton_no_tiene_a_quien(self):
        c, _, _ = consola()
        self.assertEqual(c.humo.estado()["maquinas"], [])

    def test_boton_mientras_se_aprieta(self):
        c, m, reloj = self.con_maquina()
        self.assertEqual(c.humo.estado()["maquinas"], ["Humo"])
        self.assertEqual(m.salida()[99], 0)
        pantalla = Pantalla()
        asyncio.run(c.atender({"tipo": "humo_pulsar", "activo": True}, pantalla))
        self.assertEqual((m.salida()[99], m.salida()[100]), (255, 255), "humo y ventilador")
        asyncio.run(c.atender({"tipo": "humo_pulsar", "activo": False}, pantalla))
        self.assertEqual(m.salida()[99], 0)
        self.assertEqual(m.salida()[100], 255, "el ventilador sigue un rato")
        reloj.t += 10
        self.assertEqual(m.salida()[100], 0)

    def test_pantalla_que_se_va_suelta_el_boton(self):
        c, m, _ = self.con_maquina("generico/humo-1-canal", "1 canal")
        pantalla = Pantalla()
        c.humo.pulsar(pantalla, True)
        self.assertEqual(m.salida()[99], 255)
        c.humo.soltar_de(pantalla)
        self.assertEqual(m.salida()[99], 0)

    def test_tope_de_seguridad_del_boton(self):
        c, m, reloj = self.con_maquina("generico/humo-1-canal", "1 canal")
        c.humo.pulsar("alguien", True)
        reloj.t += MAXIMO_MANUAL + 1
        self.assertEqual(m.salida()[99], 0, "nunca queda prendido para siempre")

    def test_temporizador_x_segundos_cada_y_minutos(self):
        c, m, reloj = self.con_maquina("generico/humo-1-canal", "1 canal")
        asyncio.run(c.atender({"tipo": "humo_config", "temporizador": True, "segundos": 5, "minutos": 1}, Pantalla()))
        self.assertEqual(m.salida()[99], 255, "el primer disparo es ya")
        reloj.t += 6
        self.assertEqual(m.salida()[99], 0)
        reloj.t += 55                                   # 61 s: arranca el segundo ciclo
        self.assertEqual(m.salida()[99], 255)
        c.humo.apagar()                                 # lo que hace el servidor al cerrar
        self.assertEqual(m.salida()[99], 0)

    def test_temporizador_arranca_apagado_al_abrir(self):
        h = Humo(lambda: [])
        h.cargar({"segundos": 8, "minutos": 3, "temporizador": True})
        self.assertFalse(h.temporizador)
        self.assertEqual((h.segundos, h.minutos), (8, 3))

    def test_las_escenas_no_tocan_la_maquina(self):
        c, m, _ = self.con_maquina("generico/humo-1-canal", "1 canal")
        c.reproductor.fundido = 0
        c.reproductor.activar("Festival")
        self.assertEqual(m.salida()[99], 0)


# ------------------------------------------------------------- Move in Black

class PruebasMoveInBlack(unittest.TestCase):
    def armar(self, equipos=None):
        reloj = Reloj(10.0)
        equipos = equipos or [spot()]
        mib = MoveInBlack(lambda: equipos, reloj=reloj)
        mib.configurar(activo=True, tiempo=0.4)
        return reloj, mib

    @staticmethod
    def universo(pan=128, tilt=128, dimmer=255, rueda=0, gobo=0):
        u = bytearray(CANALES)
        u[0:5] = bytes([pan, tilt, dimmer, rueda, gobo])
        return u

    def test_cambio_de_rueda_apaga_esa_luz_un_rato(self):
        reloj, mib = self.armar()
        u = self.universo(rueda=0)
        mib.aplicar(u)
        self.assertEqual(u[2], 255)
        reloj.t += 0.04
        u = self.universo(rueda=15)                    # blanco → rojo
        mib.aplicar(u)
        self.assertEqual(u[2], 0, "a oscuras mientras gira la rueda")
        reloj.t += 0.3
        u = self.universo(rueda=15)
        mib.aplicar(u)
        self.assertEqual(u[2], 0)
        reloj.t += 0.2
        u = self.universo(rueda=15)
        mib.aplicar(u)
        self.assertEqual(u[2], 255, "vuelve sola después de 0,4 s")

    def test_dentro_del_giro_continuo_no_apaga(self):
        reloj, mib = self.armar()
        for v in (130, 160, 200, 250):
            u = self.universo(rueda=v)
            mib.aplicar(u)
            reloj.t += 0.04
            self.assertEqual(u[2], 255)

    def test_cambio_de_gobo_sin_tramos(self):
        reloj, mib = self.armar()
        mib.aplicar(self.universo(gobo=0))
        reloj.t += 0.04
        u = self.universo(gobo=40)
        mib.aplicar(u)
        self.assertEqual(u[2], 0)

    def test_salto_de_posicion_si_movimiento_suave_no(self):
        reloj, mib = self.armar()
        for pan in range(100, 140, 5):                 # movimiento continuo de escena
            u = self.universo(pan=pan)
            mib.aplicar(u)
            reloj.t += 0.04
            self.assertEqual(u[2], 255)
        u = self.universo(pan=250)                     # salto grande
        mib.aplicar(u)
        self.assertEqual(u[2], 0)
        mib.configurar(posicion=False)
        reloj.t += 1
        mib.aplicar(self.universo(pan=250))
        reloj.t += 0.04
        u = self.universo(pan=20)
        mib.aplicar(u)
        self.assertEqual(u[2], 255, "con «también posición» apagado, los saltos no apagan")

    def test_por_luz_y_apagado_global(self):
        reloj, mib = self.armar([spot(1, 1), spot(2, 11)])
        mib.configurar(excluir=[2])
        u = bytearray(CANALES)
        u[0:5] = bytes([128, 128, 255, 0, 0])
        u[10:15] = bytes([128, 128, 255, 0, 0])
        mib.aplicar(u)
        reloj.t += 0.04
        u = bytearray(CANALES)
        u[0:5] = bytes([128, 128, 255, 15, 0])
        u[10:15] = bytes([128, 128, 255, 15, 0])
        mib.aplicar(u)
        self.assertEqual((u[2], u[12]), (0, 255), "la luz excluida no se apaga")
        mib.configurar(activo=False)
        u = self.universo(rueda=200)
        mib.aplicar(u)
        self.assertEqual(u[2], 255)

    def test_las_luces_sin_rueda_ni_movimiento_no_cuentan(self):
        c, _, _ = consola()
        numeros = [x["numero"] for x in c.mib.estado()["luces"]]
        self.assertIn(3, numeros, "la doble cabeza se mueve")
        self.assertNotIn(1, numeros, "un PAR no")
        self.assertNotIn(4, numeros, "el láser nunca")

    def test_preposiciona_con_la_escena_propia(self):
        reloj = Reloj(0.0)
        equipos = [spot()]
        r = Reproductor(lambda: equipos, reloj=reloj)
        r.fundido = 0
        mib = MoveInBlack(lambda: equipos, reloj=reloj)
        mib.configurar(activo=True)
        pasos = [self.universo(pan=10, dimmer=255, rueda=0), self.universo(pan=10, dimmer=0, rueda=0),
                 self.universo(pan=200, dimmer=255, rueda=15)]
        r.activar_escena(EscenaPropia("Prueba", [{"valores": list(p), "duracion": 2, "fundido": 0} for p in pasos]))
        r.calcular()
        reloj.t = 1
        u = mib.preposicionar(r.calcular(), r)
        self.assertEqual((u[0], u[3]), (10, 0), "paso 1 prendido: como está")
        reloj.t = 3                                     # paso 2: apagada
        u = mib.preposicionar(r.calcular(), r)
        self.assertEqual((u[0], u[2], u[3]), (200, 0, 15), "ya en la posición y el color del paso 3")
        mib.configurar(activo=False)
        u = mib.preposicionar(r.calcular(), r)
        self.assertEqual(u[0], 10, "sin Move in Black no se pre-posiciona")

    def test_desde_la_consola_con_el_programador(self):
        c, m, _ = consola()
        reloj = Reloj(5.0)
        c.mib._reloj = reloj
        asyncio.run(c.atender({"tipo": "mib_config", "activo": True, "tiempo": 0.3}, Pantalla()))
        c.prog_poner([5], "intensidad", 255)
        c.prog_poner([5], "posicion.pan", 0)
        self.assertEqual(m.salida()[64], 255)          # Double-Face: intensidad en el canal 65
        reloj.t += 0.04
        c.prog_poner([5], "posicion.pan", 255)
        self.assertEqual(m.salida()[64], 0, "salto de pan desde el programador: a oscuras")
        reloj.t += 0.5
        self.assertEqual(m.salida()[64], 255)


if __name__ == "__main__":
    unittest.main()
