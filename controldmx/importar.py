"""
Importar perfiles de otras consolas (pedido 2026-12-18):

- QLC+ (.qxf, XML): canales con <Group>/<Colour>/Preset y <Capability>, modos, físico.
- Open Fixture Library (.json): availableChannels con capability(ies), modes, physical.

Devuelven un perfil en el formato de la biblioteca para revisarlo en el editor antes de
guardarlo (las funciones que no se reconocen quedan como «otro»).
"""

import json
import xml.etree.ElementTree as ET

from .formas import completar_forma

# ------------------------------------------------------------------ QLC+

_QLC_PRESET = {
    "IntensityMasterDimmer": "intensidad", "IntensityDimmer": "intensidad",
    "IntensityRed": "color.rojo", "IntensityGreen": "color.verde", "IntensityBlue": "color.azul",
    "IntensityWhite": "color.blanco", "IntensityAmber": "color.ambar", "IntensityUV": "color.uv",
    "IntensityLime": "color.lima",
    "PositionPan": "posicion.pan", "PositionPanFine": "posicion.pan_fino",
    "PositionTilt": "posicion.tilt", "PositionTiltFine": "posicion.tilt_fino",
    "SpeedPanTiltFastSlow": "posicion.velocidad", "SpeedPanTiltSlowFast": "posicion.velocidad",
    "ShutterStrobeSlowFast": "obturador", "ShutterStrobeFastSlow": "obturador",
    "ColorMacro": "color.macro", "ColorWheel": "color.rueda", "GoboWheel": "haz.gobo",
    "BeamZoomSmallBig": "haz.zoom", "BeamZoomBigSmall": "haz.zoom", "BeamFocusNearFar": "haz.foco",
    "PrismEffectOn": "haz.prisma",
}
_QLC_COLOUR = {"Red": "color.rojo", "Green": "color.verde", "Blue": "color.azul", "White": "color.blanco",
               "Amber": "color.ambar", "UV": "color.uv", "Lime": "color.lima"}
_QLC_GRUPO = {"Intensity": "intensidad", "Pan": "posicion.pan", "Tilt": "posicion.tilt", "Speed": "posicion.velocidad",
              "Shutter": "obturador", "Colour": "color.rueda", "Gobo": "haz.gobo", "Prism": "haz.prisma",
              "Beam": "haz.zoom", "Effect": "efecto.programa", "Maintenance": "control", "Nothing": "otro"}
_QLC_TIPO = {"Moving Head": "cabeza_movil", "Scanner": "cabeza_movil", "Color Changer": "par", "Dimmer": "par",
             "LED Bar (Beams)": "barra", "LED Bar (Pixels)": "barra", "Strobe": "estrobo", "Laser": "laser",
             "Smoke": "humo", "Hazer": "humo"}
# el tipo de QLC+ que ya dice la forma en el 3D (controldmx/formas.py)
_QLC_FORMA = {"Scanner": "escaner", "Flower": "moonflower", "Hazer": "hazer", "Smoke": "humo", "Strobe": "estrobo",
              "Effect": "efecto"}


def _sin_ns(etiqueta: str) -> str:
    return etiqueta.split("}", 1)[-1]


def _hijo(nodo, nombre):
    return next((c for c in nodo if _sin_ns(c.tag) == nombre), None)


def _hijos(nodo, nombre):
    return [c for c in nodo if _sin_ns(c.tag) == nombre]


def _tipo_tramo(texto: str) -> str:
    t = texto.lower()
    if "strobe" in t or "estrob" in t:
        return "estrobo"
    if "open" in t or "on" == t.strip():
        return "abierto"
    if "close" in t or "off" in t or "blackout" in t:
        return "cerrado"
    if "auto" in t or "sound" in t or "program" in t or "macro" in t:
        return "programa"
    if "reset" in t:
        return "reinicio"
    if "no function" in t or t.strip() in ("nothing", "none"):
        return "ninguno"
    return ""


def desde_qlc(xml: str) -> dict:
    raiz = ET.fromstring(xml)
    fabricante = (_hijo(raiz, "Manufacturer").text or "").strip() if _hijo(raiz, "Manufacturer") is not None else ""
    modelo = (_hijo(raiz, "Model").text or "").strip() if _hijo(raiz, "Model") is not None else ""
    tipo_qlc = (_hijo(raiz, "Type").text or "").strip() if _hijo(raiz, "Type") is not None else ""
    canales = {}
    for ch in _hijos(raiz, "Channel"):
        nombre = ch.get("Name", "")
        atributo = _QLC_PRESET.get(ch.get("Preset", ""), "")
        grupo = _hijo(ch, "Group")
        color = _hijo(ch, "Colour")
        if not atributo and grupo is not None:
            g = (grupo.text or "").strip()
            if g == "Intensity" and color is not None:
                atributo = _QLC_COLOUR.get((color.text or "").strip(), "intensidad")
            else:
                atributo = _QLC_GRUPO.get(g, "otro")
            if atributo in ("posicion.pan", "posicion.tilt") and grupo.get("Byte") == "1":
                atributo += "_fino"
        rangos = []
        for cap in _hijos(ch, "Capability"):
            try:
                desde, hasta = int(cap.get("Min", 0)), int(cap.get("Max", 255))
            except ValueError:
                continue
            texto = (cap.text or "").strip()
            rangos.append({"desde": desde, "hasta": hasta, "nombre": texto[:60], "tipo": _tipo_tramo(texto)})
        canal = {"atributo": atributo or "otro", "nombre": nombre}
        if len(rangos) > 1:
            canal["rangos"] = _rangos_limpios(rangos)
        canales[nombre] = canal
    modos = []
    for modo in _hijos(raiz, "Mode"):
        lista = sorted(_hijos(modo, "Channel"), key=lambda c: int(c.get("Number", 0)))
        modos.append({"nombre": modo.get("Name", f"{len(lista)} canales"),
                      "canales": [{"n": i + 1, **canales.get((c.text or "").strip(), {"atributo": "otro",
                                                                                         "nombre": (c.text or "").strip()})}
                                  for i, c in enumerate(lista)]})
    fisico = {}
    fis = _hijo(raiz, "Physical")
    if fis is not None:
        foco, lente = _hijo(fis, "Focus"), _hijo(fis, "Lens")
        if foco is not None:
            if foco.get("PanMax"):
                fisico["pan_grados"] = float(foco.get("PanMax"))
            if foco.get("TiltMax"):
                fisico["tilt_grados"] = float(foco.get("TiltMax"))
        if lente is not None and lente.get("DegreesMax"):
            fisico["apertura_grados"] = float(lente.get("DegreesMax"))
    if tipo_qlc in _QLC_FORMA:
        fisico["forma"] = _QLC_FORMA[tipo_qlc]
    return _perfil(fabricante, modelo, _QLC_TIPO.get(tipo_qlc, "otro"), modos, fisico, "QLC+ (.qxf)")


# ------------------------------------------------------------------ Open Fixture Library

_OFL_COLOR = {"Red": "color.rojo", "Green": "color.verde", "Blue": "color.azul", "White": "color.blanco",
              "Warm White": "color.blanco", "Cold White": "color.blanco", "Amber": "color.ambar", "UV": "color.uv", "Lime": "color.lima"}
_OFL_TIPO = {"Intensity": "intensidad", "Pan": "posicion.pan", "Tilt": "posicion.tilt", "PanTiltSpeed": "posicion.velocidad",
             "ShutterStrobe": "obturador", "ColorPreset": "color.macro", "WheelSlot": "color.rueda",
             "Zoom": "haz.zoom", "Focus": "haz.foco", "Prism": "haz.prisma", "Effect": "efecto.programa",
             "EffectSpeed": "efecto.velocidad", "Maintenance": "control", "NoFunction": "otro",
             "Speed": "efecto.velocidad", "Generic": "otro"}
_OFL_CATEGORIA = {"Moving Head": "cabeza_movil", "Scanner": "cabeza_movil", "Color Changer": "par", "Dimmer": "par",
                  "Pixel Bar": "barra", "Strobe": "estrobo", "Laser": "laser", "Smoke": "humo", "Hazer": "humo"}
_OFL_FORMA = {"Scanner": "escaner", "Barrel Scanner": "escaner", "Flower": "moonflower", "Hazer": "hazer",
              "Smoke": "humo", "Strobe": "estrobo", "Blinder": "blinder", "Effect": "efecto"}


def _ofl_atributo(cap: dict) -> str:
    tipo = cap.get("type", "")
    if tipo == "ColorIntensity":
        return _OFL_COLOR.get(cap.get("color", ""), "otro")
    return _OFL_TIPO.get(tipo, "otro")


def desde_ofl(texto: str) -> dict:
    d = json.loads(texto)
    canales = {}
    for nombre, ch in d.get("availableChannels", {}).items():
        caps = ch.get("capabilities") or ([ch["capability"]] if "capability" in ch else [])
        atributo = _ofl_atributo(caps[0]) if caps else "otro"
        if nombre.lower().endswith("fine") and atributo in ("posicion.pan", "posicion.tilt"):
            atributo += "_fino"
        canal = {"atributo": atributo, "nombre": nombre}
        if len(caps) > 1:
            rangos = []
            for c in caps:
                desde, hasta = (c.get("dmxRange") or [0, 255])[:2]
                texto_cap = c.get("comment") or c.get("type", "")
                tipo = {"ShutterStrobe": "estrobo" if c.get("shutterEffect") == "Strobe" else
                        ("abierto" if c.get("shutterEffect") == "Open" else "cerrado"),
                        "NoFunction": "ninguno", "Effect": "programa", "Maintenance": "reinicio"}.get(c.get("type"), "")
                rangos.append({"desde": int(desde), "hasta": int(hasta), "nombre": str(texto_cap)[:60], "tipo": tipo})
            canal["rangos"] = _rangos_limpios(rangos)
        canales[nombre] = canal
    modos = []
    for m in d.get("modes", []):
        lista = [c for c in m.get("channels", []) if isinstance(c, str)]
        modos.append({"nombre": m.get("name", f"{len(lista)} canales"),
                      "canales": [{"n": i + 1, **canales.get(c, {"atributo": "otro", "nombre": c})}
                                  for i, c in enumerate(lista)]})
    fisico = {}
    fis = d.get("physical", {})
    if fis.get("lens", {}).get("degreesMinMax"):
        fisico["apertura_grados"] = float(fis["lens"]["degreesMinMax"][-1])
    for ch in d.get("availableChannels", {}).values():
        cap = ch.get("capability", {})
        if cap.get("type") == "Pan" and str(cap.get("angleEnd", "")).endswith("deg"):
            fisico["pan_grados"] = float(str(cap["angleEnd"])[:-3]) - float(str(cap.get("angleStart", "0deg"))[:-3])
        if cap.get("type") == "Tilt" and str(cap.get("angleEnd", "")).endswith("deg"):
            fisico["tilt_grados"] = float(str(cap["angleEnd"])[:-3]) - float(str(cap.get("angleStart", "0deg"))[:-3])
    categorias = d.get("categories", [])
    tipo = next((_OFL_CATEGORIA[c] for c in categorias if c in _OFL_CATEGORIA), "otro")
    forma = next((_OFL_FORMA[c] for c in categorias if c in _OFL_FORMA), "")
    if forma and tipo not in ("par", "barra", "laser"):
        fisico["forma"] = forma
    # el JSON de OFL no trae el fabricante (va en la carpeta): queda «Importado» para editar
    fabricante = d.get("manufacturer", "") if isinstance(d.get("manufacturer"), str) else ""
    return _perfil(fabricante or "Importado", d.get("name", "Luz importada"), tipo, modos, fisico, "Open Fixture Library (.json)")


# ------------------------------------------------------------------ Freestyler (.fxt / .pff)
#
# Formato de texto sin documentación pública (pedido 2026-12-18: traer las luces de la
# biblioteca de Freestyler que trae instalada otra consola). Lo seguro, mirando cientos de
# archivos: 0 fabricante · 1 «Comments:» · comentario entre comillas (puede ocupar varias
# líneas) · nombre · cantidad de canales · canal de pan · canal de tilt · imagen · … · los
# nombres de los canales, uno por línea. Un .pff es un paquete «nombre\0tamaño\0datos»
# con el .fxt y sus imágenes.

_IMAGEN = (".bmp", ".gif", ".jpg", ".jpeg", ".png", ".ico")

# palabra clave en el nombre del canal (minúsculas, sin tildes) → función
_FXT_PALABRAS = [
    (("pan fine", "pan fino", "pan 16", "pan lsb"), "posicion.pan_fino"),
    (("tilt fine", "tilt fino", "tilt 16", "tilt lsb"), "posicion.tilt_fino"),
    (("pan/tilt speed", "p/t speed", "pt speed", "xy speed", "velocidad xy", "vel. xy", "speed pan", "vector",
      "velocidad mov", "motor speed"), "posicion.velocidad"),
    (("pan",), "posicion.pan"), (("tilt",), "posicion.tilt"),
    (("red", "rojo"), "color.rojo"), (("green", "verde"), "color.verde"), (("blue", "azul"), "color.azul"),
    (("white", "blanco"), "color.blanco"), (("amber", "ambar"), "color.ambar"), (("uv", "ultravio"), "color.uv"), (("lime", "lima"), "color.lima"),
    (("strobe", "estrobo", "shutter", "obturador", "flash"), "obturador"),
    (("dimmer", "intens", "master", "brillo"), "intensidad"),
    (("gobo rot", "gobo rotation", "rotacion gobo", "giro gobo", "gobo spin"), "haz.gobo_giro"),
    (("gobo",), "haz.gobo"),
    (("color macro", "colour macro", "macro color", "macro de color"), "color.macro"),
    (("color wheel", "colour wheel", "rueda", "color", "colour", "couleur", "farbe"), "color.rueda"),
    (("iris",), "haz.foco"),
    (("prism rot", "prism rotation", "rotacion prisma", "giro prisma", "prism spin"), "haz.prisma_giro"),
    (("prism", "prisma"), "haz.prisma"), (("zoom", "size", "tamano"), "haz.zoom"), (("focus", "foco"), "haz.foco"),
    (("reset", "control", "lamp", "lampara"), "control"),
    # «Vel. Programa», «Program speed»: primero la velocidad
    (("speed", "velocidad", "vel.", "vel "), "efecto.velocidad"),
    (("auto", "program", "programa", "show", "sound", "sonido", "musica", "macro", "effect", "efecto"), "efecto.programa"),
]
# marcas que sólo hacen láseres (Big Dipper y Seven Stars son el mismo fabricante)
_MARCAS_LASER = ("laser", "big dipper", "seven stars", "twinkling", "laserworld", "medialas", "kvant")
# láseres: además de lo de arriba
_FXT_LASER = [
    (("mode", "modo", "control"), "laser.modo"),
    (("pattern", "patron", "patter", "figura", "figure", "gobo"), "laser.patron"),
    (("dot", "punto"), "laser.punto"),
    (("horizontal", "x move", "x-move", "eje x"), "posicion.pan"),
    (("vertical", "y move", "y-move", "eje y"), "posicion.tilt"),
    (("draw", "dibujo"), "laser.dibujo"),
]


def _sin_tildes(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def _fxt_atributo(nombre: str, es_laser: bool) -> str:
    n = _sin_tildes(nombre)
    for palabras, atributo in (_FXT_LASER if es_laser else []) + _FXT_PALABRAS:
        if any(p in n for p in palabras):
            return atributo
    return "otro"


def leer_pff(datos: bytes) -> tuple[str, str]:
    """Del paquete .pff devuelve (nombre del .fxt, texto del .fxt)."""
    i = 0
    while i < len(datos):
        fin = datos.index(b"\0", i)
        nombre = datos[i:fin].decode("latin-1")
        fin2 = datos.index(b"\0", fin + 1)
        largo = int(datos[fin + 1:fin2])
        contenido = datos[fin2 + 1:fin2 + 1 + largo]
        if nombre.lower().endswith(".fxt"):
            return nombre, contenido.decode("cp1252", errors="replace")
        i = fin2 + 1 + largo
    raise ValueError("el paquete .pff no trae ningún .fxt")


def _es_nombre_de_canal(linea: str) -> bool:
    t = linea.strip()
    if not t or t.lstrip("-").isdigit() or t.lower().endswith(_IMAGEN):
        return False
    return any(c.isalpha() for c in t)


def desde_freestyler(texto: str, archivo: str = "") -> dict:
    lineas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(lineas) < 8 or lineas[1].strip().lower() != "comments:":
        raise ValueError("no parece un .fxt de Freestyler")
    fabricante = lineas[0].strip()
    i = 2
    if lineas[i].startswith('"'):                        # comentario entre comillas, quizá multilínea
        while not (lineas[i].rstrip().endswith('"') and (i > 2 or len(lineas[i].strip()) > 1)):
            i += 1
    modelo = lineas[i + 1].strip()
    cantidad = int(lineas[i + 2].strip())
    pan_n, tilt_n = int(lineas[i + 3].strip() or 0), int(lineas[i + 4].strip() or 0)
    if not 1 <= cantidad <= 512:
        raise ValueError(f"cantidad de canales rara: {cantidad}")
    # los nombres: el primer tramo de «cantidad» líneas seguidas que parecen nombres
    nombres, desde = None, i + 6
    for j in range(desde, len(lineas) - cantidad + 1):
        tramo = lineas[j:j + cantidad]
        if all(_es_nombre_de_canal(x) for x in tramo):
            nombres = [x.strip() for x in tramo]
            break
    if nombres is None:
        raise ValueError("no encontré los nombres de los canales")
    texto_todo = _sin_tildes(f"{fabricante} {modelo} {archivo}")
    es_laser = (any(m in texto_todo for m in _MARCAS_LASER)
                or any(p in _sin_tildes(n) for n in nombres for p in ("pattern", "patron", "figure", "dot/line", "x stretch")))
    canales = []
    for k, nombre in enumerate(nombres, start=1):
        atributo = _fxt_atributo(nombre, es_laser)
        if k == pan_n and atributo in ("otro", "efecto.programa"):
            atributo = "posicion.pan"
        if k == tilt_n and atributo in ("otro", "efecto.programa"):
            atributo = "posicion.tilt"
        canales.append({"n": k, "atributo": atributo, "nombre": nombre[:40]})
    atributos = {c["atributo"] for c in canales}
    if es_laser:
        tipo = "laser"
    elif "posicion.pan" in atributos or "posicion.tilt" in atributos:
        tipo = "cabeza_movil"
    elif {"color.rojo", "color.verde", "color.azul"} <= atributos:
        tipo = "par"
    else:
        tipo = "otro"
    return _perfil(fabricante or "Importado", modelo or archivo, tipo,
                   [{"nombre": f"{cantidad} canales", "canales": canales}], {}, "Freestyler (.fxt/.pff)")


# ------------------------------------------------------------------ común

def _rangos_limpios(rangos: list) -> list:
    """Ordena y recorta para que no se pisen (algunos archivos traen solapes)."""
    rangos = sorted(rangos, key=lambda r: r["desde"])
    limpios = []
    for r in rangos:
        r = {**r, "desde": max(0, min(255, r["desde"])), "hasta": max(0, min(255, r["hasta"]))}
        if limpios and r["desde"] <= limpios[-1]["hasta"]:
            r["desde"] = limpios[-1]["hasta"] + 1
        if r["desde"] <= r["hasta"]:
            limpios.append(r)
    return limpios


def _perfil(fabricante, modelo, tipo, modos, fisico, origen) -> dict:
    if not modos:
        raise ValueError("el archivo no tiene modos DMX")
    perfil = {"fabricante": fabricante or "Importado", "modelo": modelo or "Luz importada", "codigo": "",
              "tipo": tipo, "fuente": f"Importado de {origen}; revisar antes de usar", "fisico": fisico,
              "notas": ["Perfil importado: revisá las funciones de cada canal."], "modos": modos}
    # forma en el 3D (cabeza spot/wash/beam, estrobo, humo, derby…) deducida del nombre y los canales
    return completar_forma(perfil)


def importar(nombre_archivo: str, contenido) -> dict:
    nombre = nombre_archivo.lower()
    if nombre.endswith(".pff"):
        datos = contenido if isinstance(contenido, bytes) else contenido.encode("latin-1")
        _, texto = leer_pff(datos)
        return desde_freestyler(texto, nombre_archivo.rsplit(".", 1)[0])
    if isinstance(contenido, bytes):
        contenido = contenido.decode("cp1252" if nombre.endswith(".fxt") else "utf-8", errors="replace")
    if nombre.endswith(".fxt"):
        return desde_freestyler(contenido, nombre_archivo.rsplit(".", 1)[0])
    if nombre.endswith(".qxf") or contenido.lstrip().startswith("<"):
        return desde_qlc(contenido)
    if nombre.endswith(".json") or contenido.lstrip().startswith("{"):
        return desde_ofl(contenido)
    raise ValueError("formato no reconocido: usá un .qxf de QLC+ o un .json de Open Fixture Library")
