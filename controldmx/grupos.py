"""
Grupos de luces, mitades y espejo (pedido 2026-12-18: «si tengo 6 cabezales y quiero que
se muevan todos iguales, o iguales pero la mitad o algunos con el sentido invertido»).

- El orden de las luces es el del escenario, de izquierda a derecha mirando desde el
  público: sale de la posición real de cada luz en el lugar (soporte + lugar en la
  barra, con el giro del soporte), así que si se mueve un trípode las mitades se acomodan
  solas. Las luces sin montar van al final, por número.
- Mitades: con una cantidad impar, la del medio no es de ninguna mitad (en espejo queda
  derecha, apuntando al centro).
- Pares / impares: por el lugar en ese orden (1.ª, 3.ª, 5.ª… = impares).
- Grupos guardados: show["grupos"] = [{"nombre": "Cabezas", "luces": [3, 5, 7]}].
"""

import math

PARTES = ("izquierda", "derecha", "centro", "pares", "impares")
MAX_GRUPOS = 40


def posiciones_x(escenario: dict) -> dict:
    """Metros de cada luz montada sobre el eje izquierda → derecha: {"3": -0.42, …}."""
    soportes = {s["id"]: s for s in (escenario or {}).get("soportes", [])}
    salida = {}
    for numero, m in (escenario or {}).get("montajes", {}).items():
        s = soportes.get(m.get("soporte"))
        if not s:
            continue
        giro = math.radians(float(s.get("giro", 0) or 0))
        # en estructuras que no son rectas (L, aros, techo) la luz también está corrida hacia el público
        salida[str(numero)] = round(float(s.get("x", 0)) + float(m.get("desplazamiento", 0)) * math.cos(giro)
                                    + float(m.get("desplazamiento_z", 0) or 0) * math.sin(giro), 4)
    return salida


def ordenar(numeros, posiciones: dict) -> list:
    """Números de luz de izquierda a derecha (las no montadas al final, por número)."""
    def clave(n):
        x = posiciones.get(str(n))
        return (x is None, x if x is not None else 0.0, int(n))
    return sorted((int(n) for n in numeros), key=clave)


def partir(ordenados: list, parte: str) -> list:
    """Una parte de una lista ya ordenada de izquierda a derecha."""
    n = len(ordenados)
    if parte == "izquierda":
        return ordenados[: n // 2]
    if parte == "derecha":
        return ordenados[n - n // 2:] if n // 2 else []
    if parte == "centro":
        return [ordenados[n // 2]] if n % 2 else []
    if parte == "impares":
        return ordenados[0::2]
    if parte == "pares":
        return ordenados[1::2]
    raise ValueError(f"parte desconocida «{parte}»")


def validar_grupo(nombre, luces, existentes: set) -> dict:
    nombre = str(nombre or "").strip()[:30]
    if not nombre:
        raise ValueError("el grupo necesita un nombre")
    numeros = sorted({int(n) for n in luces or []})
    if not numeros:
        raise ValueError("elegí al menos una luz para el grupo")
    faltan = [n for n in numeros if n not in existentes]
    if faltan:
        raise ValueError(f"no existen las luces {faltan}")
    return {"nombre": nombre, "luces": numeros}


def guardar_grupo(grupos: list, grupo: dict) -> list:
    """Agrega o reemplaza (mismo nombre, sin importar mayúsculas)."""
    otros = [g for g in grupos if g["nombre"].lower() != grupo["nombre"].lower()]
    if len(otros) >= MAX_GRUPOS:
        raise ValueError(f"hay {MAX_GRUPOS} grupos: borrá alguno primero")
    return otros + [grupo]
