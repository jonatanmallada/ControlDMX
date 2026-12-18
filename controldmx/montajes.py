"""
Montajes por salón (pedido 2026-12-18): el usuario toca en distintos salones con distintas
luces. Un montaje es lo que depende del lugar:

    patch (qué luz está en qué dirección) + escenario 3D (lugar, tarimas, estructuras,
    objetos y dónde va montada cada luz) + grupos de luces + luces excluidas de Move in Black.

Se guardan dentro del show (show["montajes_guardados"] = {nombre: montaje}) y se cargan
sin tocar lo artístico del show: escenas propias, cues, ejecutores, paletas, MIDI, etc.

Adaptar el show a otras luces
-----------------------------
Las escenas propias, los «looks» de los ejecutores, las paletas, los efectos y Move in
Black nombran luces por número o por canal DMX. Al cambiar de montaje se arma una
correspondencia luz vieja → luz nueva (o «sin equivalente») en este orden:

    a) mismo nombre (sin importar mayúsculas ni espacios),
    b) mismo grupo y misma posición dentro del grupo (de izquierda a derecha),
    c) mismo tipo de luz (PAR, cabeza móvil, barra, láser, humo…): primero el mismo
       modelo, después el mismo lado del escenario y lo más cerca posible,
    d) misma familia (PAR ↔ barra: las dos son luces de color).

El usuario la revisa y la cambia en la pantalla. Al aceptar, cada valor se traduce por
función (atributo del perfil de biblioteca\\), no por número de canal: un PAR RGB de 3
canales puede reemplazar a uno RGBW de 8. Reglas:

    - mismo modelo: se copia todo tal cual;
    - color: RGB → RGBW pone el blanco = mínimo de R, G y B (y se lo resta, como el
      programador); RGBW → RGB suma el blanco a los tres;
    - intensidad: si la luz nueva no tiene dimmer, los colores se escalan por la
      intensidad vieja; si la vieja no tenía y la nueva sí, el dimmer va a fondo cuando
      la luz estaba prendida;
    - pan / tilt: por grados reales si los dos perfiles dicen su recorrido
      (fisico.pan_grados / tilt_grados), con el canal fino si lo hay;
    - funciones por tramos (estrobo, programa, macro, gobo, láser…): se busca el tramo
      del mismo tipo en la luz nueva («abierto», «estrobo», «ninguno»…) y se lleva el
      valor proporcional; si no hay tramo equivalente, la función se omite;
    - lo que la luz nueva no tiene, se omite.
"""

import json
import time
from copy import deepcopy
from typing import Optional

from .grupos import ordenar, posiciones_x

MAX_MONTAJES = 60
MAX_RESPALDOS = 5
PREFIJO_RESPALDO = "Respaldo"

# Funciones cuyo valor es una opción de una lista (no una cantidad): entre modelos distintos
# sólo se traducen por el tipo de tramo; sin tramo equivalente se omiten.
CATEGORICOS = {"color.macro", "color.rueda", "efecto.programa", "haz.gobo", "haz.gobo_giro", "haz.prisma", "haz.prisma_giro",
               "laser.modo", "laser.patron", "laser.punto", "laser.dibujo", "control", "otro", "obturador"}
COLORES = ("color.rojo", "color.verde", "color.azul")
MOVIMIENTO = {"posicion.pan": ("posicion.pan_fino", "pan_grados"),
              "posicion.tilt": ("posicion.tilt_fino", "tilt_grados")}
FINOS = {"posicion.pan_fino": "posicion.pan", "posicion.tilt_fino": "posicion.tilt"}
# Familias para el último intento: luces de color entre sí
FAMILIAS = {"par": "color", "barra": "color", "estrobo": "estrobo", "cabeza_movil": "cabeza",
            "laser": "laser", "humo": "humo", "otro": "otro"}
CLASES = {"par": "PAR", "barra": "Barra / matrix", "estrobo": "Estrobo", "cabeza_movil": "Cabeza móvil",
          "laser": "Láser", "humo": "Humo", "otro": "Otro", "reservado": "Sin perfil"}


class MontajeInvalido(ValueError):
    pass


# ----------------------------------------------------------------- guardar / listar

def limpiar_nombre(nombre) -> str:
    nombre = " ".join(str(nombre or "").split())[:40]
    if not nombre:
        raise MontajeInvalido("el montaje necesita un nombre")
    return nombre


def capturar(show: dict, patch_dict: list) -> dict:
    """Foto del montaje actual (patch + escenario + grupos + exclusiones de Move in Black)."""
    return {"patch": deepcopy(patch_dict),
            "escenario": deepcopy(show.get("escenario") or {}),
            "grupos": deepcopy(show.get("grupos", [])),
            "move_in_black_excluir": sorted((show.get("move_in_black") or {}).get("excluir", [])),
            "guardado": time.strftime("%Y-%m-%d %H:%M")}


def _nucleo(m: dict) -> str:
    return json.dumps([m.get("patch"), m.get("escenario"), m.get("grupos")], sort_keys=True, ensure_ascii=False)


def guardar(show: dict, nombre: str, montaje: dict, pisar: bool = True) -> str:
    guardados = show.setdefault("montajes_guardados", {})
    nombre = limpiar_nombre(nombre)
    if nombre in guardados and not pisar:
        raise MontajeInvalido(f"ya hay un montaje «{nombre}»")
    if nombre not in guardados and len([m for m in guardados.values() if not m.get("respaldo")]) >= MAX_MONTAJES:
        raise MontajeInvalido(f"hay {MAX_MONTAJES} montajes: borrá alguno primero")
    guardados[nombre] = montaje
    return nombre


def guardar_respaldo(show: dict, montaje: dict) -> str:
    """Respaldo automático antes de cargar otro montaje (quedan los últimos 5)."""
    guardados = show.setdefault("montajes_guardados", {})
    actual = show.get("montaje_actual") or "sin nombre"
    nombre = f"{PREFIJO_RESPALDO} {time.strftime('%d-%m %H.%M.%S')} · {actual}"[:40]
    guardados[nombre] = {**montaje, "respaldo": True}
    respaldos = sorted((n for n, m in guardados.items() if m.get("respaldo")),
                       key=lambda n: guardados[n].get("guardado", ""))
    for viejo in respaldos[:-MAX_RESPALDOS]:
        guardados.pop(viejo, None)
    return nombre


def obtener(show: dict, nombre: str) -> dict:
    m = (show.get("montajes_guardados") or {}).get(str(nombre))
    if m is None:
        raise MontajeInvalido(f"no existe el montaje «{nombre}»")
    return m


def renombrar(show: dict, nombre: str, nuevo: str) -> str:
    guardados = show.get("montajes_guardados") or {}
    obtener(show, nombre)
    nuevo = limpiar_nombre(nuevo)
    if nuevo != nombre and nuevo in guardados:
        raise MontajeInvalido(f"ya hay un montaje «{nuevo}»")
    # se conserva el orden; un respaldo con nombre propio pasa a ser un montaje más
    show["montajes_guardados"] = {(nuevo if k == nombre else k): v for k, v in guardados.items()}
    show["montajes_guardados"][nuevo].pop("respaldo", None)
    if show.get("montaje_actual") == nombre:
        show["montaje_actual"] = nuevo
    return nuevo


def duplicar(show: dict, nombre: str, nuevo: Optional[str] = None) -> str:
    m = deepcopy(obtener(show, nombre))
    m.pop("respaldo", None)
    guardados = show["montajes_guardados"]
    base = limpiar_nombre(nuevo) if nuevo else limpiar_nombre(f"{nombre} (copia)")
    candidato, k = base, 2
    while candidato in guardados:
        candidato = f"{base[:34]} ({k})"
        k += 1
    return guardar(show, candidato, m, pisar=False)


def borrar(show: dict, nombre: str) -> None:
    obtener(show, nombre)
    del show["montajes_guardados"][nombre]
    if show.get("montaje_actual") == nombre:
        show["montaje_actual"] = ""


def lista(show: dict, patch_dict: list) -> dict:
    """Para las pantallas: montajes guardados, el actual y si tiene cambios sin guardar."""
    guardados = show.get("montajes_guardados") or {}
    actual = show.get("montaje_actual", "")
    ahora = capturar(show, patch_dict)
    filas = []
    for nombre, m in guardados.items():
        filas.append({"nombre": nombre, "luces": len([e for e in m.get("patch", []) if e.get("perfil")]),
                      "estructuras": len((m.get("escenario") or {}).get("soportes", [])),
                      "grupos": len(m.get("grupos", [])), "guardado": m.get("guardado", ""),
                      "respaldo": bool(m.get("respaldo")),
                      "lugar": (m.get("escenario") or {}).get("lugar", {})})
    filas.sort(key=lambda f: (f["respaldo"], f["respaldo"] and f["guardado"] or "", f["nombre"].lower()))
    modificado = actual in guardados and _nucleo(guardados[actual]) != _nucleo(ahora)
    return {"lista": filas, "actual": actual if actual in guardados else "", "modificado": modificado}


# ------------------------------------------------------------- correspondencia

def _normal(texto: str) -> str:
    return " ".join(str(texto or "").lower().split())


def fichas(resumen: list, escenario: dict, grupos: list) -> list:
    """Lo que hace falta de cada luz (con perfil) para buscarle pareja."""
    xs = posiciones_x(escenario or {})
    ancho = float(((escenario or {}).get("lugar") or {}).get("ancho", 0) or 0)
    medio = ancho / 2 if ancho > 0 else max([abs(v) for v in xs.values()] + [1.0])
    con_perfil = [e for e in resumen if e.get("perfil")]
    numeros = {e["numero"] for e in con_perfil}
    en_grupo = {}
    for g in grupos or []:
        orden = ordenar([n for n in g.get("luces", []) if n in numeros], xs)
        for k, n in enumerate(orden):
            en_grupo.setdefault(n, []).append((_normal(g["nombre"]), k, g["nombre"]))
    salida = []
    for e in con_perfil:
        x = xs.get(str(e["numero"]))
        pos = None if x is None else max(-1.0, min(1.0, x / medio))
        lado = "sin montar" if pos is None else ("izquierda" if pos < -0.08 else "derecha" if pos > 0.08 else "centro")
        salida.append({"numero": e["numero"], "nombre": e["nombre"], "perfil": e["perfil"], "modo": e.get("modo", ""),
                       "modelo": e.get("modelo", e["perfil"]), "tipo": e.get("tipo", "otro"),
                       "clase": CLASES.get(e.get("tipo", "otro"), e.get("tipo", "")),
                       "rotulo": e.get("rotulo", str(e.get("direccion", ""))), "pos": pos, "lado": lado,
                       "grupos": [(g, k) for g, k, _ in en_grupo.get(e["numero"], [])],
                       "grupos_nombres": [f"{nombre} {k + 1}" for _, k, nombre in en_grupo.get(e["numero"], [])]})
    return salida


def proponer(viejas: list, nuevas: list) -> list:
    """[{viejo, nuevo (o None), motivo}] para cada luz vieja. Cada luz nueva se usa una sola vez."""
    asignado: dict = {}
    usadas: set = set()
    motivo: dict = {}

    def asignar(v, n, por):
        asignado[v["numero"]] = n["numero"]
        usadas.add(n["numero"])
        motivo[v["numero"]] = por

    libres_v = lambda: [v for v in viejas if v["numero"] not in asignado]   # noqa: E731
    libres_n = lambda: [n for n in nuevas if n["numero"] not in usadas]      # noqa: E731

    # a) mismo nombre (si es único en las dos listas)
    for v in libres_v():
        iguales = [n for n in libres_n() if _normal(n["nombre"]) == _normal(v["nombre"])]
        if len(iguales) == 1 and sum(_normal(x["nombre"]) == _normal(v["nombre"]) for x in viejas) == 1:
            asignar(v, iguales[0], "nombre")
    # b) mismo grupo y misma posición en el grupo
    lugar_en_grupo = {}
    for n in nuevas:
        for g, k in n["grupos"]:
            lugar_en_grupo[(g, k)] = n
    for v in libres_v():
        for g, k in v["grupos"]:
            n = lugar_en_grupo.get((g, k))
            if n is not None and n["numero"] not in usadas:
                asignar(v, n, "grupo")
                break

    # c) mismo tipo / d) misma familia: el par más parecido primero
    def lado(f):
        return 0 if f["pos"] is None else (-1 if f["pos"] < -0.08 else 1 if f["pos"] > 0.08 else 0)

    for etapa, clave in (("tipo", lambda f: f["tipo"]), ("familia", lambda f: FAMILIAS.get(f["tipo"], f["tipo"]))):
        pares = []
        for v in libres_v():
            for n in libres_n():
                if clave(v) != clave(n):
                    continue
                distancia = abs((v["pos"] or 0) - (n["pos"] or 0)) if None not in (v["pos"], n["pos"]) else 1.0
                pares.append(((v["perfil"] != n["perfil"], v["tipo"] != n["tipo"], lado(v) != lado(n),
                               round(distancia, 4), n["numero"], v["numero"]), v, n))
        for _, v, n in sorted(pares, key=lambda p: p[0]):
            if v["numero"] not in asignado and n["numero"] not in usadas:
                asignar(v, n, "modelo" if v["perfil"] == n["perfil"] else etapa)
    return [{"viejo": v["numero"], "nuevo": asignado.get(v["numero"]), "motivo": motivo.get(v["numero"], "")}
            for v in viejas]


# ----------------------------------------------------------- traducción por función

def _claves(equipo: dict) -> list:
    """(atributo, celda, k) de cada canal: k = cuántas veces apareció antes esa misma función."""
    vistos, salida = {}, []
    for c in equipo["canales"]:
        base = (c["atributo"], c.get("celda", "") or "")
        k = vistos.get(base, 0)
        vistos[base] = k + 1
        salida.append((base[0], base[1], k))
    return salida


def _celdas(equipo: dict) -> list:
    return list(dict.fromkeys(c.get("celda", "") for c in equipo["canales"] if c.get("celda")))


def _rangos(equipo: dict, i: int) -> list:
    r = equipo.get("rangos") or []
    return r[i] if i < len(r) else []


def _tramo(valor: int, rangos_viejos: list, rangos_nuevos: list) -> Optional[int]:
    """Lleva el valor al tramo equivalente (mismo tipo, o mismo nombre) de la luz nueva."""
    r = next((x for x in rangos_viejos if x["desde"] <= valor <= x["hasta"]), None)
    if r is None:
        return None
    candidatos = [x for x in rangos_nuevos if r.get("tipo") and x.get("tipo") == r["tipo"]]
    mismo_nombre = [x for x in candidatos if _normal(x.get("nombre")) == _normal(r.get("nombre"))]
    if not candidatos:
        candidatos = [x for x in rangos_nuevos if _normal(x.get("nombre")) == _normal(r.get("nombre"))]
    if not candidatos:
        return None
    destino = (mismo_nombre or candidatos)[0]
    ancho_v = r["hasta"] - r["desde"]
    f = (valor - r["desde"]) / ancho_v if ancho_v else 0.0
    return round(destino["desde"] + (destino["hasta"] - destino["desde"]) * f)


def traducir_luz(viejo: dict, nuevo: dict, valores: dict, completo: bool = True) -> dict:
    """Traduce los valores de una luz vieja a la nueva, por función.

    ``valores``: {(atributo, celda, k): valor} de la luz vieja (pueden ser algunos, no todos).
    ``completo``: los valores son la luz entera (una escena o un look de salida), así que
    se puede deducir el dimmer de la nueva. Devuelve {índice de canal de la luz nueva: valor}.
    """
    claves_n = _claves(nuevo)
    if viejo.get("perfil") == nuevo.get("perfil") and viejo.get("modo") == nuevo.get("modo"):
        return {i: valores[k] for i, k in enumerate(claves_n) if k in valores}
    mismo_modelo = viejo.get("perfil") == nuevo.get("perfil")
    claves_v = _claves(viejo)
    rangos_v = {k: _rangos(viejo, i) for i, k in enumerate(claves_v)}
    atr_v = {k[0] for k in claves_v}
    atr_n = {k[0] for k in claves_n}
    celdas_v, celdas_n = _celdas(viejo), _celdas(nuevo)

    def celda_vieja(celda_nueva: str) -> str:
        if not celda_nueva:
            return ""
        if celda_nueva in celdas_v:
            return celda_nueva
        return celdas_v[celdas_n.index(celda_nueva) % len(celdas_v)] if celdas_v and celda_nueva in celdas_n else ""

    def fuente(atr: str, celda: str, k: int = 0):
        """(clave vieja, valor) para la función pedida; None si la luz vieja no la tiene."""
        cv = celda_vieja(celda)
        for clave in ((atr, cv, k), (atr, cv, 0), (atr, "", k), (atr, "", 0)):
            if clave in valores:
                return clave, valores[clave]
        for clave in sorted(c for c in valores if c[0] == atr):      # sólo por celdas en la vieja
            return clave, valores[clave]
        return None

    color_cache: dict = {}

    def color(celda: str) -> dict:
        """Colores y dimmer de la luz vieja ya adaptados a lo que tiene la nueva en esa celda."""
        if celda in color_cache:
            return color_cache[celda]
        leer = {a: (fuente(a, celda) or (None, None))[1]
                for a in COLORES + ("color.blanco", "intensidad")}
        r, g, b, w = (leer[a] for a in COLORES + ("color.blanco",))
        tiene_w = any(a == "color.blanco" and c in (celda, "") for a, c, _ in claves_n)
        if None not in (r, g, b):
            if tiene_w and "color.blanco" not in atr_v:
                w = min(r, g, b)
                r, g, b = r - w, g - w, b - w
            elif not tiene_w and w:
                r, g, b = (min(255, x + w) for x in (r, g, b))
        dim = leer["intensidad"]
        if "intensidad" not in atr_n and dim is not None:
            r, g, b, w = (None if x is None else round(x * dim / 255) for x in (r, g, b, w))
        elif "intensidad" in atr_n and "intensidad" not in atr_v and completo:
            prendida = any(x for x in (r, g, b, w, leer.get("color.ambar")) if x)
            dim = 255 if prendida else 0
        color_cache[celda] = {"color.rojo": r, "color.verde": g, "color.azul": b, "color.blanco": w, "intensidad": dim}
        return color_cache[celda]

    def movimiento(atr: str, celda: str):
        """(grueso, fino) del pan o tilt, por grados si los dos perfiles dicen el recorrido."""
        grueso = fuente(atr, celda)
        if grueso is None:
            return None
        fino_atr, recorrido_clave = MOVIMIENTO[atr]
        fino = fuente(fino_atr, celda)
        v16 = grueso[1] * 256 + (fino[1] if fino else 0)
        rec_v = (viejo.get("fisico") or {}).get(recorrido_clave)
        rec_n = (nuevo.get("fisico") or {}).get(recorrido_clave)
        if rec_v and rec_n and rec_v != rec_n:
            grados = (v16 / 65535 - 0.5) * rec_v
            v16 = round(max(0.0, min(1.0, grados / rec_n + 0.5)) * 65535)
        return v16 >> 8, v16 & 255

    salida = {}
    for i, (atr, celda, k) in enumerate(claves_n):
        v = None
        if atr in COLORES or atr in ("color.blanco", "intensidad"):
            v = color(celda)[atr]
            if v is None and atr == "intensidad":
                hallado = fuente(atr, celda, k)
                v = hallado[1] if hallado else None
        elif atr in MOVIMIENTO:
            m = movimiento(atr, celda)
            v = m[0] if m else None
        elif atr in FINOS:
            m = movimiento(FINOS[atr], celda)
            v = m[1] if m else None
        else:
            hallado = fuente(atr, celda, k)
            if hallado is not None:
                clave_v, valor = hallado
                if atr in CATEGORICOS and not mismo_modelo:
                    v = _tramo(valor, rangos_v.get(clave_v, []), _rangos(nuevo, i))
                else:
                    v = valor
        if v is not None:
            salida[i] = max(0, min(255, int(round(v))))
    return salida


def _por_numero(resumen: list) -> dict:
    return {e["numero"]: e for e in resumen if e.get("perfil")}


def _dueños(resumen: list) -> dict:
    """Canal global (1..) → (equipo, índice del canal en el equipo)."""
    salida = {}
    for e in resumen:
        for i in range(len(e.get("canales", [])) if e.get("perfil") else e.get("cantidad", 0)):
            salida[e["inicio"] + i] = (e, i)
    return salida


def _correspondencia_limpia(correspondencia: dict, viejas: dict, nuevas: dict) -> dict:
    salida = {}
    for v, n in (correspondencia or {}).items():
        v = int(v)
        if v in viejas:
            salida[v] = int(n) if n not in (None, "", 0, "0") and int(n) in nuevas else None
    return salida


def traducir_universo(valores: list, viejas: list, nuevas: list, correspondencia: dict) -> list:
    """Un paso de escena (canales globales desde el 1) del patch viejo al nuevo."""
    por_v, por_n = _por_numero(viejas), _por_numero(nuevas)
    corr = _correspondencia_limpia(correspondencia, por_v, por_n)
    dueños_v, dueños_n = _dueños(viejas), _dueños(nuevas)
    largo = max([len(valores)] + [e["inicio"] + len(e["canales"]) - 1 for e in por_n.values()])
    salida = [0] * largo
    # lo que no era de ninguna luz y sigue sin serlo (canales sueltos) queda igual
    for g, v in enumerate(valores, start=1):
        if g not in dueños_v and g not in dueños_n:
            salida[g - 1] = v
    for nv, nn in corr.items():
        if nn is None:
            continue
        viejo, nuevo = por_v[nv], por_n[nn]
        claves = _claves(viejo)
        datos = {claves[i]: valores[viejo["inicio"] - 1 + i] for i in range(len(claves))
                 if viejo["inicio"] - 1 + i < len(valores)}
        for i, v in traducir_luz(viejo, nuevo, datos, completo=True).items():
            salida[nuevo["inicio"] - 1 + i] = v
    return salida


def traducir_canales(canales: dict, viejas: list, nuevas: list, correspondencia: dict) -> dict:
    """Un «look» ({canal global: valor}, sólo algunos canales) del patch viejo al nuevo."""
    por_v, por_n = _por_numero(viejas), _por_numero(nuevas)
    corr = _correspondencia_limpia(correspondencia, por_v, por_n)
    dueños_v, dueños_n = _dueños(viejas), _dueños(nuevas)
    salida = {}
    por_luz: dict = {}
    for g, v in ((int(k), int(v)) for k, v in canales.items()):
        d = dueños_v.get(g)
        if d is None:
            if g not in dueños_n:
                salida[g] = v
            continue
        e, i = d
        if e.get("perfil"):
            por_luz.setdefault(e["numero"], {})[i] = v
    for nv, indices in por_luz.items():
        nn = corr.get(nv)
        if nn is None:
            continue
        viejo, nuevo = por_v[nv], por_n[nn]
        claves = _claves(viejo)
        datos = {claves[i]: v for i, v in indices.items() if i < len(claves)}
        for i, v in traducir_luz(viejo, nuevo, datos, completo=len(datos) == len(claves)).items():
            salida[nuevo["inicio"] + i] = v
    return {str(k): v for k, v in sorted(salida.items())}


def traducir_paleta(valores: dict, viejas: list, nuevas: list, correspondencia: dict) -> dict:
    """Paleta {luz: {"atributo|celda": valor}} del patch viejo al nuevo."""
    por_v, por_n = _por_numero(viejas), _por_numero(nuevas)
    corr = _correspondencia_limpia(correspondencia, por_v, por_n)
    salida = {}
    for nv, vals in valores.items():
        nn = corr.get(int(nv))
        if nn is None:
            continue
        viejo, nuevo = por_v[int(nv)], por_n[nn]
        datos = {}
        for clave, v in vals.items():
            atr, _, celda = clave.partition("|")
            datos[(atr, "" if celda in ("*", "") else celda, 0)] = v
            if celda == "*":                     # «toda la luz»: vale para cada celda de la vieja
                for c in _celdas(viejo):
                    datos.setdefault((atr, c, 0), v)
        nuevos = traducir_luz(viejo, nuevo, datos, completo=False)
        if nuevos:
            claves_n = _claves(nuevo)
            salida[str(nn)] = {f"{claves_n[i][0]}|{claves_n[i][1] or '*'}": v for i, v in sorted(nuevos.items())}
    return salida


def traducir_show(show: dict, viejas: list, nuevas: list, correspondencia: dict) -> list:
    """Reescribe en el show (en el lugar) todo lo que nombra luces. Devuelve avisos."""
    por_v, por_n = _por_numero(viejas), _por_numero(nuevas)
    corr = _correspondencia_limpia(correspondencia, por_v, por_n)
    avisos = []
    for escena in show.get("mis_escenas", []):
        for paso in escena.get("pasos", []):
            paso["valores"] = traducir_universo(paso.get("valores", []), viejas, nuevas, corr)
    for ej in show.get("ejecutores", []):
        datos = ej.get("datos") or {}
        if ej.get("tipo") == "look":
            datos["canales"] = traducir_canales(datos.get("canales", {}), viejas, nuevas, corr)
        elif ej.get("tipo") == "efecto":
            if datos.get("luces"):
                nuevas_luces = sorted({corr[int(n)] for n in datos["luces"] if corr.get(int(n))})
                if not nuevas_luces:
                    avisos.append(f"El efecto «{ej.get('nombre') or ej.get('numero')}» quedó sin sus luces: "
                                  "ahora corre en todas")
                datos["luces"] = nuevas_luces
            datos["espejo_luces"] = {str(corr[int(n)]): eje for n, eje in (datos.get("espejo_luces") or {}).items()
                                     if corr.get(int(n))}
    show["paletas"] = [{**p, "valores": traducir_paleta(p.get("valores", {}), viejas, nuevas, corr)}
                       for p in show.get("paletas", [])]
    vacias = [p["nombre"] for p in show["paletas"] if not p["valores"]]
    if vacias:
        avisos.append("Paletas sin luces equivalentes: " + ", ".join(vacias))
    if not show["paletas"]:
        show.pop("paletas")
    return avisos


def usos(show: dict, resumen: list) -> dict:
    """Cuántas cosas del show usan cada luz (escenas, looks, paletas, efectos)."""
    cuenta: dict = {}
    dueños = _dueños(resumen)

    def sumar(numeros):
        for n in numeros:
            cuenta[n] = cuenta.get(n, 0) + 1

    for escena in show.get("mis_escenas", []):
        luces = set()
        for paso in escena.get("pasos", []):
            luces |= {dueños[g][0]["numero"] for g, v in enumerate(paso.get("valores", []), start=1)
                      if v and g in dueños and dueños[g][0].get("perfil")}
        sumar(luces)
    for ej in show.get("ejecutores", []):
        datos = ej.get("datos") or {}
        if ej.get("tipo") == "look":
            sumar({dueños[int(g)][0]["numero"] for g in datos.get("canales", {}) if int(g) in dueños})
        elif ej.get("tipo") == "efecto":
            sumar({int(n) for n in datos.get("luces", [])})
    for p in show.get("paletas", []):
        sumar({int(n) for n in p.get("valores", {})})
    return cuenta
