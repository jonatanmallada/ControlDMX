"""
Importar perfiles de otras consolas (pedido 2026-12-18):

- QLC+ (.qxf, XML): canales con <Group>/<Colour>/Preset y <Capability>, modos, físico.
- Open Fixture Library (.json): availableChannels con capability(ies), modes, physical.

Devuelven un perfil en el formato de la biblioteca para revisarlo en el editor antes de
guardarlo (las funciones que no se reconocen quedan como «otro»).
"""

import json
import xml.etree.ElementTree as ET

# ------------------------------------------------------------------ QLC+

_QLC_PRESET = {
    "IntensityMasterDimmer": "intensidad", "IntensityDimmer": "intensidad",
    "IntensityRed": "color.rojo", "IntensityGreen": "color.verde", "IntensityBlue": "color.azul",
    "IntensityWhite": "color.blanco", "IntensityAmber": "color.ambar", "IntensityUV": "color.uv",
    "PositionPan": "posicion.pan", "PositionPanFine": "posicion.pan_fino",
    "PositionTilt": "posicion.tilt", "PositionTiltFine": "posicion.tilt_fino",
    "SpeedPanTiltFastSlow": "posicion.velocidad", "SpeedPanTiltSlowFast": "posicion.velocidad",
    "ShutterStrobeSlowFast": "obturador", "ShutterStrobeFastSlow": "obturador",
    "ColorMacro": "color.macro", "ColorWheel": "color.rueda", "GoboWheel": "haz.gobo",
    "BeamZoomSmallBig": "haz.zoom", "BeamZoomBigSmall": "haz.zoom", "BeamFocusNearFar": "haz.foco",
    "PrismEffectOn": "haz.prisma",
}
_QLC_COLOUR = {"Red": "color.rojo", "Green": "color.verde", "Blue": "color.azul", "White": "color.blanco",
               "Amber": "color.ambar", "UV": "color.uv"}
_QLC_GRUPO = {"Intensity": "intensidad", "Pan": "posicion.pan", "Tilt": "posicion.tilt", "Speed": "posicion.velocidad",
              "Shutter": "obturador", "Colour": "color.rueda", "Gobo": "haz.gobo", "Prism": "haz.prisma",
              "Beam": "haz.zoom", "Effect": "efecto.programa", "Maintenance": "control", "Nothing": "otro"}
_QLC_TIPO = {"Moving Head": "cabeza_movil", "Scanner": "cabeza_movil", "Color Changer": "par", "Dimmer": "par",
             "LED Bar (Beams)": "barra", "LED Bar (Pixels)": "barra", "Strobe": "estrobo", "Laser": "laser",
             "Smoke": "humo", "Hazer": "humo"}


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
    return _perfil(fabricante, modelo, _QLC_TIPO.get(tipo_qlc, "otro"), modos, fisico, "QLC+ (.qxf)")


# ------------------------------------------------------------------ Open Fixture Library

_OFL_COLOR = {"Red": "color.rojo", "Green": "color.verde", "Blue": "color.azul", "White": "color.blanco",
              "Warm White": "color.blanco", "Cold White": "color.blanco", "Amber": "color.ambar", "UV": "color.uv"}
_OFL_TIPO = {"Intensity": "intensidad", "Pan": "posicion.pan", "Tilt": "posicion.tilt", "PanTiltSpeed": "posicion.velocidad",
             "ShutterStrobe": "obturador", "ColorPreset": "color.macro", "WheelSlot": "color.rueda",
             "Zoom": "haz.zoom", "Focus": "haz.foco", "Prism": "haz.prisma", "Effect": "efecto.programa",
             "EffectSpeed": "efecto.velocidad", "Maintenance": "control", "NoFunction": "otro",
             "Speed": "efecto.velocidad", "Generic": "otro"}
_OFL_CATEGORIA = {"Moving Head": "cabeza_movil", "Scanner": "cabeza_movil", "Color Changer": "par", "Dimmer": "par",
                  "Pixel Bar": "barra", "Strobe": "estrobo", "Laser": "laser", "Smoke": "humo", "Hazer": "humo"}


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
    # el JSON de OFL no trae el fabricante (va en la carpeta): queda «Importado» para editar
    fabricante = d.get("manufacturer", "") if isinstance(d.get("manufacturer"), str) else ""
    return _perfil(fabricante or "Importado", d.get("name", "Luz importada"), tipo, modos, fisico, "Open Fixture Library (.json)")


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
    return {"fabricante": fabricante or "Importado", "modelo": modelo or "Luz importada", "codigo": "",
            "tipo": tipo, "fuente": f"Importado de {origen}; revisar antes de usar", "fisico": fisico,
            "notas": ["Perfil importado: revisá las funciones de cada canal."], "modos": modos}


def importar(nombre_archivo: str, contenido: str) -> dict:
    nombre = nombre_archivo.lower()
    if nombre.endswith(".qxf") or contenido.lstrip().startswith("<"):
        return desde_qlc(contenido)
    if nombre.endswith(".json") or contenido.lstrip().startswith("{"):
        return desde_ofl(contenido)
    raise ValueError("formato no reconocido: usá un .qxf de QLC+ o un .json de Open Fixture Library")
