"""
Forma de cada equipo en el escenario 3D (pedido 2026-12-18: «que todos los equipos tengan
un modelo 3D propio»).

El perfil la dice en ``fisico.forma``; si falta (perfiles importados, perfiles viejos del
show) se deduce del tipo, del nombre/modelo y de los canales. La misma deducción está en
web/escenario-equipos.js (``deducirForma``) como respaldo: si se cambia acá, cambiarla allá.

Formas:

- cabezas móviles: ``spot`` (gobos, haz con borde nítido), ``wash`` (lente grande, haz
  ancho y suave), ``beam`` (haz muy fino e intenso), ``doble_cara`` (Double-Face: beam de un
  lado y wash del otro), ``doble_cabeza`` (dos cubos de 4 caras con láser), ``escaner``
  (espejo móvil), ``seguidor`` (cañón seguidor);
- efectos: ``derby`` (caja con muchos haces que barren), ``moonflower`` (domo con abanico de
  haces que gira), ``bola_espejada``, ``efecto`` (efecto genérico de varias lentes),
  ``uv`` (cañón / barra de luz negra);
- ``estrobo`` (panel con tubo), ``blinder`` (2 o 4 lámparas COB cálidas);
- ``humo``, ``hazer``, ``burbujas``, ``chispas`` (chispero frío);
- ``lampara`` (dimmer o canal simple: una lámpara que se prende).

PAR, barras/matrix y láseres no necesitan forma (tienen su dibujo por tipo).
"""

import unicodedata

FORMAS = {
    "spot": "Cabeza móvil spot (gobos)",
    "wash": "Cabeza móvil wash (haz ancho)",
    "beam": "Cabeza móvil beam (haz fino)",
    "doble_cara": "Cabeza de doble cara (beam + wash)",
    "doble_cabeza": "Doble cabeza (dos cubos con láser)",
    "escaner": "Escáner (espejo móvil)",
    "seguidor": "Cañón seguidor",
    "derby": "Derby (muchos haces que barren)",
    "moonflower": "Moonflower (abanico de haces que gira)",
    "bola_espejada": "Bola espejada",
    "efecto": "Efecto de varias lentes",
    "uv": "Luz negra (UV)",
    "estrobo": "Estrobo",
    "blinder": "Blinder (lámparas COB)",
    "humo": "Máquina de humo",
    "hazer": "Hazer (niebla fina)",
    "burbujas": "Máquina de burbujas",
    "chispas": "Chispero frío",
    "lampara": "Lámpara / dimmer",
    # las de los tipos con dibujo propio (se aceptan; el 3D las dibuja por su tipo)
    "par": "PAR",
    "barra": "Barra LED",
    "matrix": "Matrix LED",
    "laser": "Láser",
}
CABEZAS_CLASICAS = ("spot", "wash", "beam", "seguidor")

# palabras del nombre (sin tildes, minúsculas) → forma; el orden importa (la primera gana)
_PALABRAS = [
    (("doble-cabeza-laser", "doble cabeza", "double head", "dual head"), "doble_cabeza"),
    (("double face", "double-face", "doble cara", "double side", "dual face"), "doble_cara"),
    (("mirror ball", "mirrorball", "bola espej", "bola de espejo", "disco ball", "espejada"), "bola_espejada"),
    (("moonflower", "moon flower", "flower", "flor ", "hexaflower"), "moonflower"),
    (("derby", "mushroom", "hongo", " gem", "swarm", "kinta", "centrelight", "centerpiece", "ball"), "derby"),
    (("gobo",), "efecto"),
    (("scanner", "escaner", " scan", "robozap"), "escaner"),
    (("hazer", "haze", "neblin"), "hazer"),
    (("fog", "smoke", "humo", "niebla", "geyser", "humareda"), "humo"),
    (("bubble", "burbuj"), "burbujas"),
    (("spark", "chisp", "chispero"), "chispas"),
    (("blinder", "molefay", "audience"), "blinder"),
    (("follow", "seguidor"), "seguidor"),
    (("strobe", "estrob", "strobo", "atomic", "flash"), "estrobo"),
    (("blacklight", "black light", "luz negra", "ultraviol", " uv"), "uv"),
    (("dimmer", "pinspot", "pin spot", "switch", "relay", "rele", "par64", "par 64", "lamp", "fresnel"), "lampara"),
]
# formas que puede tener cada tipo (lo demás de la lista de palabras no se aplica)
_POR_TIPO = {
    "cabeza_movil": {"doble_cabeza", "doble_cara", "escaner", "seguidor"},
    "estrobo": {"estrobo", "blinder", "uv"},
    "humo": {"humo", "hazer", "burbujas", "chispas"},
    "otro": set(FORMAS) - {"spot", "wash", "beam", "doble_cara", "doble_cabeza", "par", "barra", "matrix", "laser"},
}
# tipos con dibujo propio que no usan forma
SIN_FORMA = ("par", "barra", "laser")


def _normal(t: str) -> str:
    t = unicodedata.normalize("NFD", str(t or ""))
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def _canales_de(datos: dict) -> list:
    """Canales del perfil (primer modo) o de una fila del patch (``canales``)."""
    if datos.get("canales"):
        return list(datos["canales"])
    modos = datos.get("modos") or []
    return list(modos[0].get("canales", [])) if modos else []


def deducir_forma(datos: dict, clave: str = "") -> str:
    """Forma del equipo para el 3D. ``datos`` = un perfil (dict del JSON) o una fila del patch
    (``Patch.resumen()``: tipo, modelo, perfil, canales, fisico). Devuelve "" si el tipo ya
    tiene su dibujo (PAR, barra, láser) y no hay una forma pedida."""
    fisico = datos.get("fisico") or {}
    if fisico.get("forma") in FORMAS:
        return fisico["forma"]
    tipo = datos.get("tipo") or "otro"
    if tipo in SIN_FORMA:
        return ""
    texto = " " + _normal(" ".join(str(x) for x in (clave, datos.get("perfil", ""), datos.get("fabricante", ""),
                                                      datos.get("modelo", ""), datos.get("nombre_perfil", "")))) + " "
    texto = texto.replace("_", " ")
    permitidas = _POR_TIPO.get(tipo, _POR_TIPO["otro"])
    for palabras, forma in _PALABRAS:
        if forma in permitidas and any(p in texto for p in palabras):
            return forma
    canales = _canales_de(datos)
    atributos = {c.get("atributo") for c in canales}
    celdas = {c.get("celda", "") for c in canales}
    if tipo == "cabeza_movil":
        if {"Cabeza 1", "Cabeza 2"} <= celdas:
            return "doble_cabeza"
        if {"Cara 1", "Cara 2"} <= celdas:
            return "doble_cara"
        for palabra, forma in ((" beam", "beam"), (" wash", "wash"), (" spot", "spot"), ("profile", "spot")):
            if palabra in texto:
                return forma
        if "haz.gobo" in atributos:
            return "spot"
        if "haz.zoom" in atributos:
            return "wash"
        apertura = fisico.get("apertura_grados")
        if "haz.prisma" in atributos or (isinstance(apertura, (int, float)) and apertura <= 6):
            return "beam"
        if isinstance(apertura, (int, float)) and apertura >= 20:
            return "wash"
        return "spot"
    if tipo == "estrobo":
        return "estrobo"
    if tipo == "humo":
        return "humo"
    # «otro»: por los canales
    if "humo.salida" in atributos:
        return "humo"
    if "posicion.pan" in atributos or "posicion.tilt" in atributos:
        return "escaner"
    utiles = atributos - {"otro", "control", ""}
    if utiles and utiles <= {"intensidad"}:
        return "lampara"
    if utiles and utiles <= {"intensidad", "obturador"}:
        return "estrobo"
    if utiles == {"color.uv"} or utiles == {"color.uv", "intensidad"}:
        return "uv"
    return "efecto"


def completar_forma(perfil: dict, clave: str = "") -> dict:
    """Pone ``fisico.forma`` deducida en un perfil importado (si corresponde y falta)."""
    forma = deducir_forma(perfil, clave)
    if forma:
        perfil.setdefault("fisico", {})
        perfil["fisico"].setdefault("forma", forma)
    return perfil
