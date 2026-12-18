"""Pruebas de versiones/deshacer, paletas, importar perfiles, Art-Net y el editor de escenas."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controldmx.biblioteca import leer_perfil  # noqa: E402
from controldmx.importar import desde_ofl, desde_qlc  # noqa: E402
from controldmx.salidas import SalidaArtNet  # noqa: E402
from pruebas.test_programador_tempo import consola  # noqa: E402


class Falso:
    def __init__(self):
        self.recibido = []

    async def send_str(self, t):
        self.recibido.append(json.loads(t))


def atender(c, **m):
    f = Falso()
    asyncio.run(c.atender(m, f))
    return f.recibido


QXF = """<?xml version="1.0" encoding="UTF-8"?>
<FixtureDefinition xmlns="http://www.qlcplus.org/FixtureDefinition">
 <Manufacturer>Genérico</Manufacturer><Model>PAR RGBW 7ch</Model><Type>Color Changer</Type>
 <Channel Name="Dimmer" Preset="IntensityMasterDimmer"/>
 <Channel Name="Red" Preset="IntensityRed"/>
 <Channel Name="Green"><Group Byte="0">Intensity</Group><Colour>Green</Colour></Channel>
 <Channel Name="Blue" Preset="IntensityBlue"/>
 <Channel Name="White" Preset="IntensityWhite"/>
 <Channel Name="Strobe"><Group Byte="0">Shutter</Group>
  <Capability Min="0" Max="9">Shutter open</Capability>
  <Capability Min="10" Max="255">Strobe slow to fast</Capability></Channel>
 <Channel Name="Program"><Group Byte="0">Effect</Group></Channel>
 <Mode Name="7 Channel">
  <Channel Number="0">Dimmer</Channel><Channel Number="1">Red</Channel><Channel Number="2">Green</Channel>
  <Channel Number="3">Blue</Channel><Channel Number="4">White</Channel><Channel Number="5">Strobe</Channel>
  <Channel Number="6">Program</Channel>
 </Mode>
 <Physical><Lens DegreesMin="25" DegreesMax="25"/></Physical>
</FixtureDefinition>"""

OFL = json.dumps({
    "name": "Spot 60", "categories": ["Moving Head"],
    "physical": {"lens": {"degreesMinMax": [15, 15]}},
    "availableChannels": {
        "Pan": {"capability": {"type": "Pan", "angleStart": "0deg", "angleEnd": "540deg"}},
        "Tilt": {"capability": {"type": "Tilt", "angleStart": "0deg", "angleEnd": "270deg"}},
        "Dimmer": {"capability": {"type": "Intensity"}},
        "Shutter": {"capabilities": [
            {"dmxRange": [0, 7], "type": "ShutterStrobe", "shutterEffect": "Closed"},
            {"dmxRange": [8, 15], "type": "ShutterStrobe", "shutterEffect": "Open"},
            {"dmxRange": [16, 255], "type": "ShutterStrobe", "shutterEffect": "Strobe"}]},
    },
    "modes": [{"name": "4ch", "channels": ["Pan", "Tilt", "Dimmer", "Shutter"]}],
})


class PruebasImportar(unittest.TestCase):
    def _valido(self, perfil):
        import tempfile
        ruta = Path(tempfile.mkdtemp()) / "p.json"
        ruta.write_text(json.dumps(perfil), encoding="utf-8")
        return leer_perfil(ruta, "x/y")

    def test_qlc(self):
        p = desde_qlc(QXF)
        self.assertEqual([c["atributo"] for c in p["modos"][0]["canales"]],
                         ["intensidad", "color.rojo", "color.verde", "color.azul", "color.blanco", "obturador",
                          "efecto.programa"])
        self.assertEqual(p["modos"][0]["canales"][5]["rangos"][1]["tipo"], "estrobo")
        self.assertEqual(p["fisico"]["apertura_grados"], 25)
        self._valido(p)

    def test_ofl(self):
        p = desde_ofl(OFL)
        self.assertEqual(p["tipo"], "cabeza_movil")
        self.assertEqual(p["fisico"]["pan_grados"], 540)
        tramos = p["modos"][0]["canales"][3]["rangos"]
        self.assertEqual([t["tipo"] for t in tramos], ["cerrado", "abierto", "estrobo"])
        self._valido(p)

    def test_por_el_servidor(self):
        c, _ = consola()
        r = atender(c, tipo="perfil_importar", archivo="par.qxf", contenido=QXF)
        self.assertEqual(r[0]["tipo"], "perfil_importado")
        r = atender(c, tipo="perfil_importar", archivo="nada.txt", contenido="hola")
        self.assertEqual(r[0]["tipo"], "error")


class PruebasVersiones(unittest.TestCase):
    def test_deshacer_quitar_una_luz(self):
        c, _ = consola()
        c.guardar_show()
        c._ultima_version = None                # que el próximo cambio sea otra versión
        atender(c, tipo="patch_quitar", numero=2)
        self.assertNotIn(2, [e.numero for e in c.patch.equipos])
        atender(c, tipo="deshacer")
        self.assertIn(2, [e.numero for e in c.patch.equipos], "volvió el PAR 2")

    def test_lista_de_versiones(self):
        c, _ = consola()
        c.guardar_show()
        r = atender(c, tipo="versiones_lista")
        self.assertEqual(r[0]["tipo"], "versiones")
        self.assertGreaterEqual(len(r[0]["lista"]), 1)


class PruebasPaletas(unittest.TestCase):
    def test_paleta_de_color_sirve_para_otro_par_del_mismo_modelo(self):
        c, m = consola()
        c.prog_color([1], 0, 255, 0)
        atender(c, tipo="paleta_guardar", nombre="Verde", tipo_paleta="color", numeros=[1])
        c.prog_limpiar()
        atender(c, tipo="paleta_aplicar", nombre="Verde", numeros=[2])
        s = m.salida()
        self.assertEqual((s[11], s[12]), (0, 255), "el PAR 2 toma el verde de la paleta del PAR 1")

    def test_paleta_vacia_avisa(self):
        c, _ = consola()
        r = atender(c, tipo="paleta_guardar", nombre="Nada", tipo_paleta="posicion", numeros=[1])
        self.assertEqual(r[0]["tipo"], "error")


class PruebasEditorEscenas(unittest.TestCase):
    def test_cargar_paso_en_el_programador_y_duplicar(self):
        c, m = consola()
        c.prog_color([1], 255, 0, 0)
        atender(c, tipo="propia_grabar", nombre="Mía", origen="salida", duracion=2, fundido=0)
        c.prog_limpiar()
        self.assertEqual(m.salida()[1], 0)
        atender(c, tipo="propia_cargar_programador", nombre="Mía", indice=0)
        self.assertEqual(m.salida()[1], 255, "el paso quedó en el programador para retocarlo")
        atender(c, tipo="propia_duplicar", nombre="Mía", indice=0)
        e = c.reproductor.estado()["propias"][0]
        self.assertEqual(len(e["pasos"]), 2)
        self.assertEqual(e["pasos"][0]["colores"][0], "#ff0000", "vista previa: PAR 1 rojo")


class PruebasArtNet(unittest.TestCase):
    def test_paquete_artdmx(self):
        enviados = []
        s = SalidaArtNet("2.255.255.255", lambda: bytes([255, 7]) + bytes(510), universo=3, enviar=enviados.append)
        p = s.paquete(bytes([255, 7]) + bytes(510))
        self.assertEqual(p[:8], b"Art-Net\x00")
        self.assertEqual(int.from_bytes(p[8:10], "little"), 0x5000)
        self.assertEqual(int.from_bytes(p[14:16], "little"), 3)
        self.assertEqual(int.from_bytes(p[16:18], "big"), 512)
        self.assertEqual((p[18], p[19]), (255, 7))


if __name__ == "__main__":
    unittest.main()
