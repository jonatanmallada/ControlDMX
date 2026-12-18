"""
Escenario 3D: el lugar, los soportes (trípodes) y cómo va montada cada luz.

Coordenadas en metros: x a la derecha (vista desde el público), y hacia arriba,
z hacia el público. El lugar está centrado en el origen; la tarima va contra la
pared del fondo (z = −fondo/2).

Cada luz montada guarda: soporte, desplazamiento sobre la barra del soporte,
giro (grados; 0 = mira al público, positivo = gira hacia la derecha del público)
e inclinación (grados hacia abajo).
"""

from copy import deepcopy
from typing import Optional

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

LADOS = ("superior", "inferior")


# Estructuras (pedido 2026-12-18): además del trípode con barra T,
#   · torre: truss vertical; las posiciones van a lo largo de la altura (1 = abajo),
#            lado «superior» = frente (al público) e «inferior» = dorso;
#   · portico: dos patas de truss y una barra arriba; posiciones a lo largo de la barra,
#              lado superior = apoyada arriba, inferior = colgada.
TIPOS_SOPORTE = ("tripode", "torre", "portico")
# Tarimas que no son rectángulos (pedido 2026-12-18): «trapecio» = más angosta adelante (proscenio)
FORMAS_TARIMA = ("rectangular", "redonda", "semicirculo", "hexagonal", "octogonal", "trapecio")


def desplazamiento(soporte: dict, posicion: int) -> float:
    """Metros desde el centro de la barra para la posición 1…N (repartidas parejo).
    En una torre todas las posiciones están sobre el mismo eje (0)."""
    if soporte.get("tipo") == "torre":
        return 0.0
    n = max(1, int(soporte.get("posiciones", 1)))
    barra = float(soporte.get("barra", 0))
    if n == 1 or barra <= 0:
        return 0.0
    return round(-barra / 2 + barra * (posicion - 0.5) / n, 3)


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


def validar(esc: dict) -> dict:
    """Devuelve una copia limpia del escenario o explica qué está mal."""
    lugar = esc.get("lugar", {})
    limpio = {"lugar": {k: _numero(lugar.get(k), *LIMITES[k], f"Lugar, {k}") for k in LIMITES}}
    # al aire libre (pedido 2026-12-18): sin paredes ni techo en el 3D
    limpio["lugar"]["paredes"] = bool(lugar.get("paredes", True))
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
        por_defecto = 4 if tipo == "torre" else (6 if float(s.get("barra", 0) or 0) > 0 else 1)
        soportes.append({
            "id": sid, "nombre": nombre, "tipo": tipo,
            "x": _numero(s.get("x"), -ancho / 2, ancho / 2, f"{nombre}, posición x"),
            "z": _numero(s.get("z"), -fondo / 2, fondo / 2, f"{nombre}, posición z"),
            "altura": _numero(s.get("altura"), 0.3, alto, f"{nombre}, altura"),
            "barra": _numero(s.get("barra", 0), 0, 12 if tipo == "portico" else 6, f"{nombre}, barra"),
            "posiciones": int(_numero(s.get("posiciones", por_defecto), 1, 16, f"{nombre}, posiciones")),
            "giro": _numero(s.get("giro", 0), -180, 180, f"{nombre}, giro"),
        })
    limpio["soportes"] = soportes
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
            raise EscenarioInvalido(f"Equipo {numero}: el lado tiene que ser superior o inferior")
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
    }


def aplicar_escenografia(actual: dict, base: dict) -> dict:
    """Cambia lugar y estructuras por los de la escenografía y reubica las luces en lugares
    libres (manteniendo giro, inclinación e inversiones de cada una)."""
    nuevo = {**deepcopy(base), "montajes": {}}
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
    for lado in LADOS:
        for s in esc.get("soportes", []):
            for p in range(1, int(s.get("posiciones", 1)) + 1):
                if (s["id"], p, lado) not in usados:
                    return {"soporte": s["id"], "posicion": p, "lado": lado}
    return None
