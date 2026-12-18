"""
Escenario 3D: el lugar, los soportes (trípodes) y cómo va montada cada luz.

Coordenadas en metros: x a la derecha (vista desde el público), y hacia arriba,
z hacia el público. El lugar está centrado en el origen; la tarima va contra la
pared del fondo (z = −fondo/2).

Cada luz montada guarda: soporte, desplazamiento sobre la barra del soporte,
giro (grados; 0 = mira al público, positivo = gira hacia la derecha del público)
e inclinación (grados hacia abajo).
"""

import math
from copy import deepcopy
from typing import Optional

from .logos import ID_LOGO

EJEMPLO = {
    "lugar": {"ancho": 12.0, "fondo": 10.0, "alto": 4.5},
    "tarima": {"ancho": 6.0, "fondo": 3.0, "alto": 0.4},
    "humo": 45,
    # Todo montado sobre un solo trípode con barra T (pedido del usuario, 2026-12-17)
    # La barra T tiene posiciones 1…N (izquierda → derecha vistas desde el público) y cada
    # una tiene lado superior (apoyada arriba de la barra) e inferior (colgada abajo).
    "soportes": [
        {"id": "t", "nombre": "Trípode con barra T", "x": 0.0, "z": -2.4, "altura": 2.2, "barra": 1.8,
         "posiciones": 6},
    ],
    "montajes": {
        "1": {"soporte": "t", "posicion": 1, "lado": "superior", "giro": 12, "inclinacion": 25},
        # doble cabeza: cubos de 4 caras → a 45° los haces quedan en X (uno a la pista)
        "3": {"soporte": "t", "posicion": 2, "lado": "superior", "giro": 0, "inclinacion": 0, "tilt_base": 45},
        "4": {"soporte": "t", "posicion": 3, "lado": "superior", "giro": 0, "inclinacion": 8},
        "5": {"soporte": "t", "posicion": 5, "lado": "superior", "giro": 0, "inclinacion": 0},
        "2": {"soporte": "t", "posicion": 6, "lado": "superior", "giro": -12, "inclinacion": 25},
    },
}

# «piso» (pedido 2026-12-18): uplight, la luz apoyada en el piso delante de esa posición de la
# estructura (SEPARACION_PISO hacia donde mira la posición), de pie como la «superior».
LADOS = ("superior", "inferior", "piso")
SEPARACION_PISO = 0.6


# Estructuras (pedido 2026-12-18): además del trípode con barra T,
#   · torre: truss vertical; las posiciones van a lo largo de la altura (1 = abajo),
#            lado «superior» = frente (al público) e «inferior» = dorso;
#   · portico: dos patas de truss y una barra arriba; posiciones a lo largo de la barra,
#              lado superior = apoyada arriba, inferior = colgada.
#   Más estructuras (pedido 2026-12-18, «más estructuras en el 3D»), todas de truss colgado o
#   apoyado, con «altura» = cordón de abajo del truss:
#   · truss:    travesaño recto de largo «barra»; «patas» = apoyado en dos torres, si no, colgado;
#   · truss_l:  en L: tramo de largo «barra» y otro de largo «brazo» que sale hacia el público
#               desde la punta derecha; las luces del brazo miran hacia adentro;
#   · aro:      círculo de diámetro «barra» colgado; «mirar» = afuera o adentro (al centro);
#   · semiaro:  medio círculo con la curva hacia el público;
#   · techo:    escenario de truss: 4 patas y un cuadro arriba de «barra» × «brazo» (fondo) con
#               techo de lona; las posiciones van por el costado izquierdo, el frente y el derecho.
TIPOS_SOPORTE = ("tripode", "torre", "portico", "truss", "truss_l", "aro", "semiaro", "techo")
TIPOS_TRUSS = ("truss", "truss_l", "aro", "semiaro", "techo")     # las de arriba, nuevas
MIRAR = ("afuera", "adentro")
# techo del escenario de truss (2026-12-18): lona a dos aguas, plano, de arco o sin techo
CUBIERTAS = ("dos_aguas", "plano", "arco", "sin")
# Tarimas que no son rectángulos (pedido 2026-12-18): «trapecio» = más angosta adelante (proscenio)
FORMAS_TARIMA = ("rectangular", "redonda", "semicirculo", "hexagonal", "octogonal", "trapecio")


def punto_montaje(soporte: dict, posicion: int) -> tuple:
    """Dónde va la posición 1…N en coordenadas de la estructura (sin su giro): (x, z, giro),
    con «giro» = hacia dónde mira la luz ahí (grados, 0 = al público, + = a la derecha).
    Para las estructuras rectas z y giro son 0 y x es el desplazamiento sobre la barra."""
    tipo = soporte.get("tipo", "tripode")
    n = max(1, int(soporte.get("posiciones", 1)))
    barra = float(soporte.get("barra", 0) or 0)
    if tipo == "torre":
        return 0.0, 0.0, 0.0
    if tipo in ("aro", "semiaro"):
        r = barra / 2
        if tipo == "aro":
            # repartidas en toda la vuelta: empiezan atrás y siguen por la izquierda, el frente y la derecha
            ang = math.pi + 2 * math.pi * (posicion - 0.5) / n
        else:
            ang = -math.pi / 2 + math.pi * (posicion - 0.5) / n     # de la punta izquierda a la derecha por adelante
        x, z = r * math.sin(ang), r * math.cos(ang)
        giro = math.degrees(ang) + (180 if soporte.get("mirar") == "adentro" else 0)
        giro = (giro + 540) % 360 - 180
        return round(x, 3), round(z, 3), round(giro, 1)
    if tipo in ("truss_l", "techo"):
        brazo = float(soporte.get("brazo", 0) or 0)
        # recorrido: techo = costado izq. (de atrás al frente) + frente + costado der. (del frente a atrás);
        #            L = tramo principal (izq. → der.) + brazo (de la punta derecha hacia el público)
        tramos = ([((-barra / 2, -brazo / 2), (-barra / 2, brazo / 2), 90.0),
                   ((-barra / 2, brazo / 2), (barra / 2, brazo / 2), 0.0),
                   ((barra / 2, brazo / 2), (barra / 2, -brazo / 2), -90.0)] if tipo == "techo" else
                  [((-barra / 2, 0.0), (barra / 2, 0.0), 0.0),
                   ((barra / 2, 0.0), (barra / 2, brazo), -90.0)])
        largos = [math.dist(a, b) for a, b, _ in tramos]
        total = sum(largos)
        if total <= 0:
            return 0.0, 0.0, 0.0
        d = total * (posicion - 0.5) / n
        for i, ((a, b, giro), largo) in enumerate(zip(tramos, largos)):
            if d <= largo or i == len(tramos) - 1:
                f = min(1.0, d / largo) if largo else 0.0
                return round(a[0] + (b[0] - a[0]) * f, 3), round(a[1] + (b[1] - a[1]) * f, 3), giro
            d -= largo
    if n == 1 or barra <= 0:
        return 0.0, 0.0, 0.0
    return round(-barra / 2 + barra * (posicion - 0.5) / n, 3), 0.0, 0.0


def desplazamiento(soporte: dict, posicion: int) -> float:
    """Metros desde el centro de la barra para la posición 1…N (repartidas parejo).
    En una torre todas las posiciones están sobre el mismo eje (0)."""
    return punto_montaje(soporte, posicion)[0]


def altura_montaje(soporte: dict, posicion: int) -> float:
    """Altura (m, desde la base del soporte) donde va la luz en esa posición."""
    if soporte.get("tipo") == "torre":
        n = max(1, int(soporte.get("posiciones", 1)))
        return round(float(soporte["altura"]) * (posicion - 0.5) / n + 0.15, 3)
    return float(soporte["altura"])


def posicion_mas_cercana(soporte: dict, metros: float) -> int:
    n = max(1, int(soporte.get("posiciones", 1)))
    return min(range(1, n + 1), key=lambda p: abs(desplazamiento(soporte, p) - metros))

LIMITES = {"ancho": (2, 60), "fondo": (2, 60), "alto": (2, 20)}
# largo máximo de la barra por tipo (aros: diámetro); el resto, 6 m como el trípode
MAX_BARRA = {"portico": 12, "truss": 20, "truss_l": 20, "aro": 12, "semiaro": 12, "techo": 16}

# Objetos del salón (pedido 2026-12-18): sólo decorativos, para que el 3D se parezca al lugar.
# No llevan luces ni salen por DMX (la pista y la pantalla se animan solas en el 3D).
#   medidas: «ancho»/«fondo»/«alto» en metros (0 = la medida típica de cada uno);
#   «altura» = a cuánto del piso va (pantalla, line array colgado);
#   «patron» = cómo cambia la pista (salida = el color que están dando las luces);
#   «cantidad» = personas en un grupo de público.
TIPOS_OBJETO = ("cabina_dj", "line_array", "sub", "pantalla_led", "pista", "escalera",
                "persona", "musico", "publico", "mesa")
PATRONES_PISTA = ("salida", "ola", "ajedrez", "arcoiris")
MAX_OBJETOS = 120
TILT_BASE = 100     # grados desde la vertical hacia el público (pedido 2026-12-17: que no apunten al techo)


class EscenarioInvalido(ValueError):
    pass


def ejemplo() -> dict:
    return deepcopy(EJEMPLO)


def _numero(valor, minimo, maximo, que):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        raise EscenarioInvalido(f"{que}: tiene que ser un número") from None
    if not minimo <= v <= maximo:
        raise EscenarioInvalido(f"{que}: {v:g} fuera de {minimo:g}–{maximo:g}")
    return round(v, 3)


MAX_TARIMAS = 20


def _validar_tarima(t: dict, i: int, ancho: float, fondo: float) -> dict:
    nombre = str(t.get("nombre") or f"Módulo {i + 1}")[:40]
    forma = t.get("forma", "rectangular")
    if forma not in FORMAS_TARIMA:
        raise EscenarioInvalido(f"{nombre}: forma desconocida «{forma}»")
    t_fondo = _numero(t.get("fondo", 0), 0, fondo, f"{nombre}, fondo")
    return {
        "id": str(t.get("id") or f"tarima{i + 1}")[:30],
        "nombre": nombre,
        "forma": forma,
        "ancho": _numero(t.get("ancho", 0), 0, ancho, f"{nombre}, ancho"),
        "fondo": t_fondo,
        "alto": _numero(t.get("alto", 0), 0, 2, f"{nombre}, alto"),
        # centro del módulo; sin dato, contra la pared del fondo como antes
        "x": _numero(t.get("x", 0), -ancho / 2, ancho / 2, f"{nombre}, posición x"),
        "z": _numero(t.get("z", -fondo / 2 + t_fondo / 2), -fondo / 2, fondo / 2, f"{nombre}, posición z"),
        "giro": _numero(t.get("giro", 0), -180, 180, f"{nombre}, giro"),
    }


def _validar_objeto(o: dict, i: int, ancho: float, fondo: float, alto: float) -> dict:
    tipo = o.get("tipo")
    if tipo not in TIPOS_OBJETO:
        raise EscenarioInvalido(f"Objeto {i + 1}: tipo desconocido «{tipo}»")
    nombre = str(o.get("nombre") or f"Objeto {i + 1}")[:40]
    limpio = {
        "id": str(o.get("id") or f"objeto{i + 1}").strip()[:30],
        "tipo": tipo,
        "nombre": nombre,
        "x": _numero(o.get("x", 0), -ancho / 2, ancho / 2, f"{nombre}, posición x"),
        "z": _numero(o.get("z", 0), -fondo / 2, fondo / 2, f"{nombre}, posición z"),
        "giro": _numero(o.get("giro", 0), -180, 180, f"{nombre}, giro"),
        "escala": _numero(o.get("escala", 1), 0.3, 3, f"{nombre}, escala"),
        "ancho": _numero(o.get("ancho", 0), 0, ancho, f"{nombre}, ancho"),
        "fondo": _numero(o.get("fondo", 0), 0, fondo, f"{nombre}, fondo"),
        "alto": _numero(o.get("alto", 0), 0, alto, f"{nombre}, alto"),
        "altura": _numero(o.get("altura", 0), 0, alto, f"{nombre}, altura"),
    }
    if tipo == "pista":
        patron = o.get("patron", "salida")
        if patron not in PATRONES_PISTA:
            raise EscenarioInvalido(f"{nombre}: patrón desconocido «{patron}»")
        limpio["patron"] = patron
    if tipo == "publico":
        limpio["cantidad"] = int(_numero(o.get("cantidad", 20), 1, 300, f"{nombre}, cantidad"))
    if tipo == "sub":
        # subs apilados (pedido 2026-12-18): a qué altura está la base (arriba de otro sub)
        limpio["elevacion"] = _numero(o.get("elevacion", 0), 0, alto, f"{nombre}, elevación")
    if tipo == "pantalla_led":
        # logo (pedido 2026-12-18): id de la imagen guardada en el show (controldmx/logos.py)
        logo = str(o.get("logo") or "")
        if logo and not ID_LOGO.match(logo):
            raise EscenarioInvalido(f"{nombre}: logo desconocido")
        limpio["logo"] = logo
        limpio["logo_fondo"] = bool(o.get("logo_fondo", True))       # colores animados detrás del logo
    return limpio


def validar(esc: dict) -> dict:
    """Devuelve una copia limpia del escenario o explica qué está mal."""
    lugar = esc.get("lugar", {})
    limpio = {"lugar": {k: _numero(lugar.get(k), *LIMITES[k], f"Lugar, {k}") for k in LIMITES}}
    # al aire libre (pedido 2026-12-18): sin paredes ni techo en el 3D
    limpio["lugar"]["paredes"] = bool(lugar.get("paredes", True))
    # techo del lugar (2026-12-18): las luces pegan en él como en el piso; sin paredes no hay techo
    limpio["lugar"]["techo"] = bool(lugar.get("techo", True))
    ancho, fondo, alto = (limpio["lugar"][k] for k in ("ancho", "fondo", "alto"))
    # Módulos de escenario (pedido 2026-12-18: «puede haber más de un módulo»). Los shows de
    # antes tienen una sola «tarima»: pasa a ser el primer módulo. «tarima» se sigue
    # devolviendo (el primer módulo) para lo que todavía la lea.
    crudos = esc.get("tarimas")
    if crudos is None:
        crudos = [esc["tarima"]] if esc.get("tarima") else []
    if len(crudos) > MAX_TARIMAS:
        raise EscenarioInvalido(f"Escenario: como mucho {MAX_TARIMAS} módulos")
    tarimas, ids_tarima = [], set()
    for i, t in enumerate(crudos):
        tarima = _validar_tarima(t, i, ancho, fondo)
        if tarima["id"] in ids_tarima:
            raise EscenarioInvalido(f"{tarima['nombre']}: identificador repetido")
        ids_tarima.add(tarima["id"])
        tarimas.append(tarima)
    limpio["tarimas"] = tarimas
    limpio["tarima"] = tarimas[0] if tarimas else {"forma": "rectangular", "ancho": 0.0, "fondo": 0.0, "alto": 0.0,
                                                    "x": 0.0, "z": 0.0, "giro": 0.0, "id": "", "nombre": ""}
    limpio["humo"] = int(_numero(esc.get("humo", 45), 0, 100, "Humo"))
    soportes, ids = [], set()
    for s in esc.get("soportes", []):
        nombre = str(s.get("nombre", "Soporte"))[:60]
        sid = str(s.get("id", "")).strip()[:30]
        if not sid or sid in ids:
            raise EscenarioInvalido(f"{nombre}: falta el identificador o está repetido")
        ids.add(sid)
        tipo = s.get("tipo", "tripode")
        if tipo not in TIPOS_SOPORTE:
            raise EscenarioInvalido(f"{nombre}: tipo de estructura desconocido «{tipo}»")
        por_defecto = 4 if tipo == "torre" else (8 if tipo in TIPOS_TRUSS else
                                                 6 if float(s.get("barra", 0) or 0) > 0 else 1)
        soporte = {
            "id": sid, "nombre": nombre, "tipo": tipo,
            "x": _numero(s.get("x"), -ancho / 2, ancho / 2, f"{nombre}, posición x"),
            "z": _numero(s.get("z"), -fondo / 2, fondo / 2, f"{nombre}, posición z"),
            "altura": _numero(s.get("altura"), 0.3, alto, f"{nombre}, altura"),
            "barra": _numero(s.get("barra", 0), 1 if tipo in TIPOS_TRUSS else 0, MAX_BARRA.get(tipo, 6),
                             f"{nombre}, {'diámetro' if tipo in ('aro', 'semiaro') else 'largo'}"),
            "posiciones": int(_numero(s.get("posiciones", por_defecto), 1, 24 if tipo in TIPOS_TRUSS else 16,
                                      f"{nombre}, posiciones")),
            "giro": _numero(s.get("giro", 0), -180, 180, f"{nombre}, giro"),
        }
        if tipo in ("truss_l", "techo"):
            soporte["brazo"] = _numero(s.get("brazo", 3 if tipo == "techo" else 2), 1, 12,
                                       f"{nombre}, {'fondo' if tipo == 'techo' else 'brazo'}")
        if tipo in ("aro", "semiaro"):
            mirar = s.get("mirar", "afuera")
            if mirar not in MIRAR:
                raise EscenarioInvalido(f"{nombre}: las luces miran «afuera» o «adentro»")
            soporte["mirar"] = mirar
        if tipo == "truss":
            soporte["patas"] = bool(s.get("patas", False))
        if tipo == "techo":
            cubierta = s.get("cubierta", "dos_aguas")
            if cubierta not in CUBIERTAS:
                raise EscenarioInvalido(f"{nombre}: techo desconocido «{cubierta}»")
            soporte["cubierta"] = cubierta
        soportes.append(soporte)
    limpio["soportes"] = soportes
    crudos = esc.get("objetos") or []
    if len(crudos) > MAX_OBJETOS:
        raise EscenarioInvalido(f"Objetos: como mucho {MAX_OBJETOS}")
    objetos = []
    usados = ids | ids_tarima                      # se eligen por id junto con estructuras y módulos
    for i, o in enumerate(crudos):
        objeto = _validar_objeto(o, i, ancho, fondo, alto)
        if not objeto["id"] or objeto["id"] in usados:
            raise EscenarioInvalido(f"{objeto['nombre']}: identificador repetido")
        usados.add(objeto["id"])
        objetos.append(objeto)
    limpio["objetos"] = objetos
    por_id = {s["id"]: s for s in soportes}
    montajes, ocupados = {}, {}
    for numero, m in esc.get("montajes", {}).items():
        if m.get("soporte") not in ids:
            raise EscenarioInvalido(f"Equipo {numero}: el soporte «{m.get('soporte')}» no existe")
        soporte = por_id[m["soporte"]]
        # versión anterior: «posicion» era apoyado/colgado y la ubicación iba en metros
        viejo = m.get("posicion") if isinstance(m.get("posicion"), str) else None
        lado = m.get("lado") or ("inferior" if viejo == "colgado" else "superior")
        if lado not in LADOS:
            raise EscenarioInvalido(f"Equipo {numero}: el lado tiene que ser superior, inferior o piso")
        if isinstance(m.get("posicion"), (int, float)) and not isinstance(m.get("posicion"), bool):
            pos = int(m["posicion"])
        else:
            pos = posicion_mas_cercana(soporte, float(m.get("desplazamiento", 0) or 0))
        if not 1 <= pos <= soporte["posiciones"]:
            raise EscenarioInvalido(f"Equipo {numero}: la posición {pos} no existe en «{soporte['nombre']}» "
                                    f"(tiene 1 a {soporte['posiciones']})")
        lugar = (soporte["id"], pos, lado)
        if lugar in ocupados:
            raise EscenarioInvalido(f"Equipo {numero}: la posición {pos} {lado} de «{soporte['nombre']}» "
                                    f"ya la ocupa el equipo {ocupados[lugar]}")
        ocupados[lugar] = numero
        montajes[str(int(numero))] = {
            "soporte": m["soporte"],
            "posicion": pos,
            "lado": lado,
            "desplazamiento": desplazamiento(soporte, pos),      # derivado, para el 3D y el orden
            "altura": altura_montaje(soporte, pos),              # derivado: torres = por nivel
            # derivados de las estructuras que no son rectas (L, aros, techo): hacia el público
            # sobre la estructura y hacia dónde mira la luz en esa posición
            "desplazamiento_z": punto_montaje(soporte, pos)[1],
            "giro_posicion": punto_montaje(soporte, pos)[2],
            "giro": _numero(m.get("giro", 0), -180, 180, f"Equipo {numero}, giro"),
            "inclinacion": _numero(m.get("inclinacion", 0), -90, 90, f"Equipo {numero}, inclinación"),
            # Cabezas móviles: hacia dónde apuntan en reposo (grados desde la vertical,
            # positivo = hacia el público) y si el pan/tilt de la luz va al revés.
            # 0 = techo, 90 = horizontal al público, 100 = apenas por debajo: llega a la pista
            "tilt_base": _numero(m.get("tilt_base", TILT_BASE), -180, 180, f"Equipo {numero}, inclinación base"),
            "invertir_pan": bool(m.get("invertir_pan", False)),
            "invertir_tilt": bool(m.get("invertir_tilt", False)),
        }
    limpio["montajes"] = montajes
    return limpio


# Escenografías: armados completos para cargar con un toque (el usuario guarda los suyos).
def escenografias_base() -> dict:
    lugar = {"ancho": 12.0, "fondo": 10.0, "alto": 4.5}
    tarima = {"ancho": 6.0, "fondo": 3.0, "alto": 0.4}
    return {
        "Un trípode T": {"lugar": lugar, "tarima": tarima, "humo": 45, "soportes": [
            {"id": "t", "nombre": "Trípode con barra T", "tipo": "tripode", "x": 0, "z": -2.4, "altura": 2.2,
             "barra": 1.8, "posiciones": 6}]},
        "Dos torres laterales": {"lugar": lugar, "tarima": tarima, "humo": 45, "soportes": [
            {"id": "torre-izq", "nombre": "Torre izquierda", "tipo": "torre", "x": -3.2, "z": -2.0, "altura": 3.0,
             "posiciones": 4, "giro": 20},
            {"id": "torre-der", "nombre": "Torre derecha", "tipo": "torre", "x": 3.2, "z": -2.0, "altura": 3.0,
             "posiciones": 4, "giro": -20}]},
        "Pórtico de truss": {"lugar": lugar, "tarima": tarima, "humo": 45, "soportes": [
            {"id": "portico", "nombre": "Pórtico", "tipo": "portico", "x": 0, "z": -2.6, "altura": 3.0,
             "barra": 5.0, "posiciones": 8}]},
        "Pórtico + dos trípodes": {"lugar": lugar, "tarima": tarima, "humo": 50, "soportes": [
            {"id": "portico", "nombre": "Pórtico", "tipo": "portico", "x": 0, "z": -3.0, "altura": 3.2,
             "barra": 5.0, "posiciones": 8},
            {"id": "t-izq", "nombre": "Trípode izquierdo", "tipo": "tripode", "x": -2.8, "z": -0.8, "altura": 2.0,
             "barra": 1.2, "posiciones": 4},
            {"id": "t-der", "nombre": "Trípode derecho", "tipo": "tripode", "x": 2.8, "z": -0.8, "altura": 2.0,
             "barra": 1.2, "posiciones": 4}]},
        # estructuras nuevas (2026-12-18)
        "Escenario de truss con techo": {"lugar": lugar, "tarima": tarima, "humo": 45, "soportes": [
            {"id": "techo", "nombre": "Techo de truss", "tipo": "techo", "x": 0, "z": -3.4, "altura": 3.4,
             "barra": 6.4, "brazo": 3.4, "posiciones": 10}]},
        "Aro sobre la pista": {"lugar": lugar, "tarima": tarima, "humo": 50, "soportes": [
            {"id": "aro", "nombre": "Aro de truss", "tipo": "aro", "x": 0, "z": 1.0, "altura": 3.6,
             "barra": 4.0, "posiciones": 8, "mirar": "adentro"},
            {"id": "truss", "nombre": "Truss del escenario", "tipo": "truss", "x": 0, "z": -2.6, "altura": 3.2,
             "barra": 6.0, "posiciones": 6, "patas": True}]},
    }


def aplicar_escenografia(actual: dict, base: dict) -> dict:
    """Cambia lugar y estructuras por los de la escenografía y reubica las luces en lugares
    libres (manteniendo giro, inclinación e inversiones de cada una)."""
    nuevo = {**deepcopy(base), "montajes": {}}
    if "objetos" not in base:                   # las de fábrica no traen objetos: quedan los del salón
        nuevo["objetos"] = deepcopy(actual.get("objetos", []))
    if "montajes" in base:                      # escenografía guardada con sus luces
        nuevo["montajes"] = deepcopy(base["montajes"])
        return validar(nuevo)
    for numero, m in sorted(actual.get("montajes", {}).items(), key=lambda kv: int(kv[0])):
        libre = lugar_libre(nuevo)
        if libre is None:
            break
        nuevo["montajes"][numero] = {**{k: v for k, v in m.items()
                                        if k in ("giro", "inclinacion", "tilt_base", "invertir_pan", "invertir_tilt")},
                                     **libre}
    return validar(nuevo)


def lugar_libre(esc: dict) -> Optional[dict]:
    """Primer lugar libre (soporte, posición, lado) para montar una luz nueva."""
    usados = {(m["soporte"], m["posicion"], m["lado"]) for m in esc.get("montajes", {}).values()}
    for lado in ("superior", "inferior"):           # al piso sólo si se pide
        for s in esc.get("soportes", []):
            for p in range(1, int(s.get("posiciones", 1)) + 1):
                if (s["id"], p, lado) not in usados:
                    return {"soporte": s["id"], "posicion": p, "lado": lado}
    return None
