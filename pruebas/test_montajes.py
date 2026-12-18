"""Montajes por salón: guardar/cargar, correspondencia de luces y traducción por función."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from controldmx import montajes  # noqa: E402
from controldmx.biblioteca import Canal, Modo, Perfil, Rango, cargar_biblioteca  # noqa: E402
from controldmx.escenario import validar as validar_escenario  # noqa: E402
from controldmx.motor import Motor  # noqa: E402
from controldmx.patch import Equipo, Patch  # noqa: E402
from controldmx.salidas import SalidaNula  # noqa: E402
from controldmx.servidor import Consola  # noqa: E402

ESTROBO_8 = (Rango(0, 3, "Abierto", "abierto"), Rango(4, 255, "Estrobo", "estrobo"))
ESTROBO_B = (Rango(0, 7, "Sin estrobo", "abierto"), Rango(8, 255, "Estrobo lento → rápido", "estrobo"))


def _perfil(clave, tipo, atributos, fisico=None, rangos=None):
    rangos = rangos or {}
    canales = tuple(Canal(i + 1, a, a, rangos.get(a, ())) for i, a in enumerate(atributos))
    return Perfil(clave, "Prueba", clave, "", tipo, (Modo("m", canales),), fisico or {})


def perfiles_prueba() -> dict:
    p = cargar_biblioteca()
    p["prueba/rgbw8"] = _perfil("prueba/rgbw8", "par",
                                ["intensidad", "color.rojo", "color.verde", "color.azul", "color.blanco",
                                 "obturador", "efecto.programa", "efecto.velocidad"], rangos={"obturador": ESTROBO_8})
    p["prueba/rgb3"] = _perfil("prueba/rgb3", "par", ["color.rojo", "color.verde", "color.azul"])
    p["prueba/rgb5"] = _perfil("prueba/rgb5", "par", ["intensidad", "color.rojo", "color.verde", "color.azul",
                                                      "obturador"], rangos={"obturador": ESTROBO_B})
    p["prueba/cabeza540"] = _perfil("prueba/cabeza540", "cabeza_movil",
                                    ["posicion.pan", "posicion.tilt", "intensidad"],
                                    fisico={"pan_grados": 540, "tilt_grados": 270})
    p["prueba/cabeza360"] = _perfil("prueba/cabeza360", "cabeza_movil",
                                    ["posicion.pan", "posicion.pan_fino", "posicion.tilt", "intensidad"],
                                    fisico={"pan_grados": 360, "tilt_grados": 270})
    return p


def _resumen(perfiles, equipos):
    return Patch(perfiles, equipos).resumen()


def _uno(perfiles, perfil, numero=1, direccion=1, nombre="Luz"):
    return _resumen(perfiles, [Equipo(numero, nombre, perfil, "m", direccion)])[0]


class PruebasTraduccion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = perfiles_prueba()

    def test_rgbw_a_rgb_escala_por_dimmer_y_suma_blanco(self):
        viejo, nuevo = _uno(self.p, "prueba/rgbw8"), _uno(self.p, "prueba/rgb3")
        vals = {("intensidad", "", 0): 128, ("color.rojo", "", 0): 200, ("color.verde", "", 0): 100,
                ("color.azul", "", 0): 50, ("color.blanco", "", 0): 40}
        r = montajes.traducir_luz(viejo, nuevo, vals)
        self.assertEqual(r, {0: round(240 * 128 / 255), 1: round(140 * 128 / 255), 2: round(90 * 128 / 255)})

    def test_rgb_a_rgbw_blanco_igual_al_minimo_y_dimmer_a_fondo(self):
        viejo, nuevo = _uno(self.p, "prueba/rgb3"), _uno(self.p, "prueba/rgbw8")
        r = montajes.traducir_luz(viejo, nuevo, {("color.rojo", "", 0): 200, ("color.verde", "", 0): 100,
                                                 ("color.azul", "", 0): 50})
        self.assertEqual(r, {0: 255, 1: 150, 2: 50, 3: 0, 4: 50}, "lo que no tiene la vieja (estrobo…) se omite")

    def test_apagada_sigue_apagada(self):
        viejo, nuevo = _uno(self.p, "prueba/rgb3"), _uno(self.p, "prueba/rgbw8")
        r = montajes.traducir_luz(viejo, nuevo, {("color.rojo", "", 0): 0, ("color.verde", "", 0): 0,
                                                 ("color.azul", "", 0): 0})
        self.assertEqual(r[0], 0)

    def test_estrobo_por_tramo(self):
        viejo, nuevo = _uno(self.p, "prueba/rgbw8"), _uno(self.p, "prueba/rgb5")
        r = montajes.traducir_luz(viejo, nuevo, {("obturador", "", 0): 2}, completo=False)
        self.assertEqual(r, {4: 5}, "abierto → abierto, proporcional dentro del tramo")
        r = montajes.traducir_luz(viejo, nuevo, {("obturador", "", 0): 130}, completo=False)
        self.assertEqual(r, {4: round(8 + 247 * (126 / 251))})

    def test_programa_sin_tramo_equivalente_se_omite(self):
        viejo = _uno(self.p, "prueba/rgbw8")
        nuevo = _resumen(self.p, [Equipo(1, "P", "onica/proton-18-led-rgb", "7 canales", 1)])[0]
        r = montajes.traducir_luz(viejo, nuevo, {("efecto.programa", "", 0): 200}, completo=False)
        self.assertNotIn(5, r, "el rgbw8 de prueba no tiene tramos: no se inventa un programa")

    def test_pan_por_grados(self):
        viejo, nuevo = _uno(self.p, "prueba/cabeza540"), _uno(self.p, "prueba/cabeza360")
        v16 = round((90 / 540 + 0.5) * 65535)                 # +90° en una cabeza de 540°
        r = montajes.traducir_luz(viejo, nuevo, {("posicion.pan", "", 0): v16 >> 8,
                                                 ("posicion.tilt", "", 0): 128, ("intensidad", "", 0): 255})
        pan16 = r[0] * 256 + r[1]
        self.assertAlmostEqual((pan16 / 65535 - 0.5) * 360, 90, delta=1.5)
        self.assertEqual((r[2], r[3]), (128, 255), "tilt con el mismo recorrido queda igual")

    def test_mismo_modelo_copia_tal_cual(self):
        a, b = _uno(self.p, "prueba/rgbw8"), _uno(self.p, "prueba/rgbw8", direccion=100)
        vals = {k: 7 * i for i, k in enumerate(montajes._claves(a))}
        self.assertEqual(montajes.traducir_luz(a, b, vals), {i: 7 * i for i in range(8)})

    def test_celdas_a_luz_entera_y_al_reves(self):
        barra = _resumen(self.p, [Equipo(1, "Barra", "generico/barra-led-8-pixeles", "24 canales", 1)])[0]
        par = _uno(self.p, "prueba/rgb3")
        vals = {("color.rojo", f"Píxel {k}", 0): 10 * k for k in range(1, 9)}
        vals.update({("color.verde", f"Píxel {k}", 0): 0 for k in range(1, 9)})
        vals.update({("color.azul", f"Píxel {k}", 0): 0 for k in range(1, 9)})
        self.assertEqual(montajes.traducir_luz(barra, par, vals)[0], 10, "el primer píxel manda")
        r = montajes.traducir_luz(par, barra, {("color.rojo", "", 0): 90, ("color.verde", "", 0): 0,
                                              ("color.azul", "", 0): 9})
        self.assertEqual([r[i] for i in range(0, 24, 3)], [90] * 8, "la luz entera va a todos los píxeles")


class PruebasShow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = perfiles_prueba()

    def test_escena_paleta_look_y_efecto(self):
        viejas = _resumen(self.p, [Equipo(1, "PAR izq", "prueba/rgbw8", "m", 1),
                                   Equipo(2, "PAR der", "prueba/rgbw8", "m", 9)])
        nuevas = _resumen(self.p, [Equipo(7, "A", "prueba/rgb3", "m", 1), Equipo(8, "B", "prueba/rgb3", "m", 4)])
        valores = [0] * 512
        valores[0:5] = [255, 10, 20, 30, 0]          # luz 1
        valores[8:13] = [255, 0, 0, 200, 0]          # luz 2
        valores[400] = 77                            # canal suelto: no es de ninguna luz
        show = {"mis_escenas": [{"nombre": "E", "pasos": [{"valores": valores, "duracion": 2, "fundido": 0}]}],
                "ejecutores": [{"numero": 1, "tipo": "look", "datos": {"canales": {"2": 99, "10": 50}}},
                               {"numero": 2, "tipo": "efecto", "datos": {"luces": [2], "espejo_luces": {"2": "pan"}}}],
                "paletas": [{"nombre": "Rojo", "tipo": "color", "valores": {"1": {"color.rojo|*": 255}}}]}
        avisos = montajes.traducir_show(show, viejas, nuevas, {1: 7, 2: 8})
        self.assertEqual(avisos, [])
        paso = show["mis_escenas"][0]["pasos"][0]["valores"]
        self.assertEqual(paso[0:6], [10, 20, 30, 0, 0, 200])
        self.assertEqual(paso[400], 77)
        self.assertEqual(show["ejecutores"][0]["datos"]["canales"], {"1": 99, "4": 50})
        self.assertEqual(show["ejecutores"][1]["datos"], {"luces": [8], "espejo_luces": {"8": "pan"}})
        self.assertEqual(show["paletas"][0]["valores"], {"7": {"color.rojo|*": 255}})

    def test_sin_equivalente_y_aviso_del_efecto(self):
        viejas = _resumen(self.p, [Equipo(1, "PAR", "prueba/rgbw8", "m", 1)])
        nuevas = _resumen(self.p, [Equipo(1, "Otra", "prueba/rgb3", "m", 1)])
        show = {"ejecutores": [{"numero": 1, "nombre": "Ola", "tipo": "efecto", "datos": {"luces": [1]}}],
                "mis_escenas": [{"nombre": "E", "pasos": [{"valores": [255, 9, 9, 9] + [0] * 508}]}]}
        avisos = montajes.traducir_show(show, viejas, nuevas, {1: None})
        self.assertIn("Ola", avisos[0])
        self.assertEqual(show["mis_escenas"][0]["pasos"][0]["valores"][:4], [0, 0, 0, 0])


class PruebasCorrespondencia(unittest.TestCase):
    def _f(self, numero, nombre, tipo, pos, perfil="x", grupos=()):
        return {"numero": numero, "nombre": nombre, "tipo": tipo, "perfil": perfil, "pos": pos, "grupos": list(grupos)}

    def test_nombre_grupo_y_tipo_con_lado(self):
        viejas = [self._f(1, "Láser", "laser", 0.0),
                  self._f(2, "Cabeza A", "cabeza_movil", -0.5, grupos=[("cabezas", 0)]),
                  self._f(3, "Cabeza B", "cabeza_movil", 0.5, grupos=[("cabezas", 1)]),
                  self._f(4, "PAR izq", "par", -0.8), self._f(5, "PAR der", "par", 0.8),
                  self._f(6, "Humo", "humo", None)]
        nuevas = [self._f(10, "PAR 1", "par", 0.9, perfil="y"), self._f(11, "PAR 2", "par", -0.7, perfil="y"),
                  self._f(12, "Spot 1", "cabeza_movil", -0.2, grupos=[("cabezas", 0)]),
                  self._f(13, "Spot 2", "cabeza_movil", 0.2, grupos=[("cabezas", 1)]),
                  self._f(14, "láser", "laser", 0.3), self._f(15, "Barra", "barra", 0.0)]
        r = {p["viejo"]: (p["nuevo"], p["motivo"]) for p in montajes.proponer(viejas, nuevas)}
        self.assertEqual(r[1], (14, "nombre"))
        self.assertEqual((r[2], r[3]), ((12, "grupo"), (13, "grupo")))
        self.assertEqual((r[4], r[5]), ((11, "tipo"), (10, "tipo")), "izquierda con izquierda")
        self.assertEqual(r[6], (None, ""), "el humo no tiene equivalente")

    def test_familia_par_y_barra(self):
        r = montajes.proponer([self._f(1, "PAR", "par", 0.0)], [self._f(9, "Barra", "barra", 0.0, perfil="z")])
        self.assertEqual(r[0]["nuevo"], 9)
        self.assertEqual(r[0]["motivo"], "familia")


class PruebasGuardar(unittest.TestCase):
    def test_guardar_renombrar_duplicar_borrar_y_respaldos(self):
        show = {"escenario": {"lugar": {"ancho": 10}}, "grupos": []}
        m = montajes.capturar(show, [{"numero": 1, "perfil": "a/b"}])
        self.assertEqual(montajes.guardar(show, "  Salón   Los Álamos ", m), "Salón Los Álamos")
        with self.assertRaises(montajes.MontajeInvalido):
            montajes.guardar(show, "   ", m)
        show["montaje_actual"] = "Salón Los Álamos"
        self.assertEqual(montajes.renombrar(show, "Salón Los Álamos", "Los Álamos"), "Los Álamos")
        self.assertEqual(show["montaje_actual"], "Los Álamos")
        self.assertEqual(montajes.duplicar(show, "Los Álamos"), "Los Álamos (copia)")
        self.assertEqual(montajes.duplicar(show, "Los Álamos"), "Los Álamos (copia) (2)")
        montajes.borrar(show, "Los Álamos")
        self.assertEqual(show["montaje_actual"], "")
        for k in range(8):
            show["montajes_guardados"][f"r{k}"] = {**m, "respaldo": True, "guardado": f"2026-12-18 10:0{k}"}
        montajes.guardar_respaldo(show, {**m, "guardado": "2026-12-18 11:00"})
        respaldos = [n for n, x in show["montajes_guardados"].items() if x.get("respaldo")]
        self.assertEqual(len(respaldos), montajes.MAX_RESPALDOS)
        self.assertNotIn("r0", respaldos)


class PruebasServidor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.ruta = self.carpeta / "show.json"
        perfiles = perfiles_prueba()
        patch = Patch(perfiles, [Equipo(1, "PAR izq", "prueba/rgbw8", "m", 1),
                                 Equipo(2, "PAR der", "prueba/rgbw8", "m", 9)])
        escenario = validar_escenario({
            "lugar": {"ancho": 10, "fondo": 8, "alto": 4},
            "soportes": [{"id": "t", "nombre": "Trípode", "x": 0, "z": -2, "altura": 2, "barra": 2, "posiciones": 4}],
            "montajes": {"1": {"soporte": "t", "posicion": 1}, "2": {"soporte": "t", "posicion": 4}}})
        valores = [0] * 512
        valores[0:5] = [255, 200, 0, 0, 0]
        valores[8:13] = [255, 0, 0, 200, 0]
        show = {"nombre": "Prueba", "version": 1, "escenario": escenario,
                "grupos": [{"nombre": "PARes", "luces": [1, 2]}],
                "mis_escenas": [{"nombre": "Mía", "pasos": [{"valores": valores, "duracion": 2, "fundido": 0}]}],
                "cues": {"lista": [{"numero": "1", "escena": "Mía"}]}}
        self.consola = Consola(Motor(), SalidaNula(), patch, self.ruta, show)
        self.cliente = TestClient(TestServer(self.consola.aplicacion()))
        await self.cliente.start_server()

    async def asyncTearDown(self):
        await self.cliente.close()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    async def _esperar(self, ws, tipo):
        for _ in range(80):
            m = json.loads((await ws.receive(timeout=5)).data)
            if m["tipo"] == tipo:
                return m
        raise AssertionError(f"no llegó «{tipo}»")

    async def test_guardar_y_cargar_otro_salon(self):
        ws = await self.cliente.ws_connect("/ws")
        await self._esperar(ws, "estado")
        await ws.send_json({"tipo": "montaje_guardar", "nombre": "Casa"})
        self.assertIn("guardado", (await self._esperar(ws, "aviso"))["texto"])
        estado = await self._esperar(ws, "estado")
        self.assertEqual(estado["montajes"]["actual"], "Casa")
        self.assertFalse(estado["montajes"]["modificado"])

        # otro salón: dos PAR RGB de 3 canales, al revés de izquierda a derecha, con otro grupo
        salon = json.loads(json.dumps(self.consola.show["montajes_guardados"]["Casa"]))
        salon["patch"] = [{"numero": 5, "nombre": "Wash A", "perfil": "prueba/rgb3", "modo": "m", "direccion": 1},
                          {"numero": 6, "nombre": "Wash B", "perfil": "prueba/rgb3", "modo": "m", "direccion": 4}]
        salon["escenario"]["montajes"] = {"5": {"soporte": "t", "posicion": 4}, "6": {"soporte": "t", "posicion": 1}}
        salon["grupos"] = [{"nombre": "Washes", "luces": [5, 6]}]
        self.consola.show["montajes_guardados"]["Salón Los Álamos"] = salon

        await ws.send_json({"tipo": "montaje_proponer", "nombre": "Salón Los Álamos"})
        prop = await self._esperar(ws, "montaje_propuesta")
        corr = {p["viejo"]: p["nuevo"] for p in prop["propuesta"]}
        self.assertEqual(corr, {1: 6, 2: 5}, "por tipo y lado: izquierda con izquierda")
        self.assertEqual({v["numero"]: v["usos"] for v in prop["viejas"]}, {1: 1, 2: 1})

        await ws.send_json({"tipo": "montaje_cargar", "nombre": "Salón Los Álamos", "correspondencia": corr})
        self.assertIn("cargado", (await self._esperar(ws, "aviso"))["texto"])
        estado = await self._esperar(ws, "estado")
        self.assertEqual([e["numero"] for e in estado["patch"]], [5, 6])
        self.assertEqual(estado["grupos"], [{"nombre": "Washes", "luces": [5, 6]}])
        self.assertEqual(estado["montajes"]["actual"], "Salón Los Álamos")
        self.assertTrue(any(f["respaldo"] for f in estado["montajes"]["lista"]), "se guardó un respaldo")

        guardado = json.loads(self.ruta.read_text(encoding="utf-8"))
        paso = guardado["mis_escenas"][0]["pasos"][0]["valores"]
        self.assertEqual(paso[0:6], [0, 0, 200, 200, 0, 0], "luz 2 (azul) → 5, luz 1 (rojo) → 6")
        self.assertEqual(guardado["cues"], {"lista": [{"numero": "1", "escena": "Mía"}]}, "las cues quedan")
        self.assertIn("Mía", [e["nombre"] for e in guardado["mis_escenas"]])

        # volver a casa con la correspondencia automática deja la escena como estaba
        await ws.send_json({"tipo": "montaje_cargar", "nombre": "Casa"})
        await self._esperar(ws, "aviso")
        await self._esperar(ws, "estado")
        paso = self.consola.reproductor.propias["Mía"].pasos[0]["valores"]
        self.assertEqual(paso[0:13], [255, 200, 0, 0, 0, 0, 0, 0, 255, 0, 0, 200, 0])
        await ws.close()

    async def test_errores(self):
        ws = await self.cliente.ws_connect("/ws")
        await self._esperar(ws, "estado")
        await ws.send_json({"tipo": "montaje_cargar", "nombre": "No existe"})
        self.assertIn("no existe", (await self._esperar(ws, "error"))["texto"])
        self.consola.show["montajes_guardados"] = {"Roto": {"patch": [{"numero": 1, "nombre": "X", "perfil": "no/hay",
                                                                       "modo": "m", "direccion": 1}]}}
        await ws.send_json({"tipo": "montaje_cargar", "nombre": "Roto"})
        self.assertIn("no se puede usar", (await self._esperar(ws, "error"))["texto"])
        self.assertEqual([e.numero for e in self.consola.patch.equipos], [1, 2], "no se tocó nada")
        await ws.close()


if __name__ == "__main__":
    unittest.main()
