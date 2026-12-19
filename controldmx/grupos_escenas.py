"""
Grupos de escenas (pedido 2026-12-19: «en el celular poder armar grupos y seleccionar ese
grupo para que se cargue en la cola y sea un bucle al grupo; configurarle el tiempo entre
10 a 120 s de ciclo por escena»).

Un grupo es una lista ordenada de escenas (automáticas o «mis escenas») con los segundos
que dura cada una. Se guarda en el show (clave «grupos_escenas»): sirve desde cualquier
pantalla, viaja con el show y entra en Versiones / Deshacer. «Reproducir grupo» lo carga en
la cola, en bucle, con esa duración para cada escena, y lo arranca. Si se edita el grupo
que está sonando, la cola se actualiza sin cortar la escena que está andando.

No confundir con los grupos de luces (controldmx/grupos.py, clave «grupos» del show).

Mensajes que atiende (las respuestas van como «escenas» a todas las pantallas):
    grupo_escenas_crear       {nombre?, escenas?, segundos?}   (sin nombre: «Grupo N»)
    grupo_escenas_renombrar   {nombre, nuevo}
    grupo_escenas_editar      {nombre, escenas?, agregar?, segundos?}
    grupo_escenas_borrar      {nombre}
    grupo_escenas_reproducir  {nombre, desde?}
Detener y pasar a la siguiente son los de la cola: cola_detener / cola_siguiente.
"""

import json
from copy import deepcopy
from typing import Optional

MENSAJES = ("grupo_escenas_crear", "grupo_escenas_renombrar", "grupo_escenas_editar",
            "grupo_escenas_borrar", "grupo_escenas_reproducir")
SEGUNDOS_MIN, SEGUNDOS_MAX = 10, 120
SEGUNDOS_POR_DEFECTO = 30
MAX_GRUPOS = 60
MAX_ESCENAS = 200
LARGO_NOMBRE = 40


# ------------------------------------------------------------------ validación

def validar_segundos(valor) -> int:
    """Segundos por escena: entero de 10 a 120 (si no, ValueError)."""
    if isinstance(valor, bool):
        raise ValueError("los segundos por escena van de 10 a 120")
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError("los segundos por escena van de 10 a 120") from None
    if not SEGUNDOS_MIN <= numero <= SEGUNDOS_MAX:
        raise ValueError("los segundos por escena van de 10 a 120")
    return int(round(numero))


def validar_nombre(valor) -> str:
    nombre = " ".join(str(valor or "").split())[:LARGO_NOMBRE]
    if not nombre:
        raise ValueError("el grupo necesita un nombre")
    return nombre


def _escena_valida(r, nombre) -> str:
    """Nombre actual de la escena (acepta los nombres viejos) o ValueError si no existe."""
    actual = r._nombre_actual(str(nombre))
    if actual not in r.escenas and actual not in r.propias:
        raise ValueError(f"no existe la escena «{nombre}»")
    return actual


def _escenas_validas(r, lista) -> list:
    if not isinstance(lista, (list, tuple)):
        raise ValueError("las escenas del grupo tienen que ser una lista")
    escenas = [_escena_valida(r, n) for n in lista]
    if len(escenas) > MAX_ESCENAS:
        raise ValueError(f"un grupo tiene hasta {MAX_ESCENAS} escenas")
    return escenas


def limpiar(lista, r) -> list:
    """Grupos leídos de un show: descarta lo roto y las escenas que ya no existen (nunca falla)."""
    grupos, vistos = [], set()
    for g in lista if isinstance(lista, list) else []:
        if not isinstance(g, dict):
            continue
        try:
            nombre = validar_nombre(g.get("nombre"))
        except ValueError:
            continue
        if nombre.lower() in vistos or len(grupos) >= MAX_GRUPOS:
            continue
        try:
            segundos = validar_segundos(g.get("segundos", SEGUNDOS_POR_DEFECTO))
        except ValueError:
            segundos = SEGUNDOS_POR_DEFECTO
        escenas = []
        for n in g.get("escenas", []) if isinstance(g.get("escenas"), list) else []:
            try:
                escenas.append(_escena_valida(r, n))
            except ValueError:
                continue
        vistos.add(nombre.lower())
        grupos.append({"nombre": nombre, "segundos": segundos, "escenas": escenas[:MAX_ESCENAS]})
    return grupos


def buscar(r, nombre) -> dict:
    clave = " ".join(str(nombre or "").split()).lower()
    for g in r.grupos:
        if g["nombre"].lower() == clave:
            return g
    raise ValueError(f"no existe el grupo «{nombre}»")


def cola_de(grupo: dict) -> list:
    return [{"nombre": n, "duracion": grupo["segundos"]} for n in grupo["escenas"]]


# ------------------------------------------------------------------ operaciones

def _nombre_libre(r) -> str:
    usados = {g["nombre"].lower() for g in r.grupos}
    n = 1
    while f"grupo {n}" in usados:
        n += 1
    return f"Grupo {n}"


def crear(r, nombre=None, escenas=None, segundos=None) -> dict:
    if len(r.grupos) >= MAX_GRUPOS:
        raise ValueError(f"se pueden tener hasta {MAX_GRUPOS} grupos")
    nombre = validar_nombre(nombre) if str(nombre or "").strip() else _nombre_libre(r)
    if any(g["nombre"].lower() == nombre.lower() for g in r.grupos):
        raise ValueError(f"ya hay un grupo «{nombre}»")
    grupo = {"nombre": nombre,
             "segundos": validar_segundos(SEGUNDOS_POR_DEFECTO if segundos is None else segundos),
             "escenas": _escenas_validas(r, escenas or [])}
    r.grupos.append(grupo)
    return grupo


def renombrar(r, nombre, nuevo) -> dict:
    grupo = buscar(r, nombre)
    nuevo = validar_nombre(nuevo)
    if nuevo.lower() != grupo["nombre"].lower() and any(g["nombre"].lower() == nuevo.lower() for g in r.grupos):
        raise ValueError(f"ya hay un grupo «{nuevo}»")
    if r.grupo == grupo["nombre"]:
        r.grupo = nuevo
    grupo["nombre"] = nuevo
    return grupo


def editar(r, nombre, escenas=None, agregar=None, segundos=None) -> dict:
    """«escenas»: la lista entera nueva (agregar, quitar y ordenar de una vez);
    «agregar»: escenas que se suman al final; «segundos»: duración de cada escena.
    Todo se valida antes de tocar nada. Si es el grupo que suena, la cola sigue sin cortar."""
    grupo = buscar(r, nombre)
    nuevas = list(grupo["escenas"]) if escenas is None else _escenas_validas(r, escenas)
    if agregar is not None:
        nuevas += _escenas_validas(r, agregar)
        if len(nuevas) > MAX_ESCENAS:
            raise ValueError(f"un grupo tiene hasta {MAX_ESCENAS} escenas")
    seg = grupo["segundos"] if segundos is None else validar_segundos(segundos)
    grupo["escenas"], grupo["segundos"] = nuevas, seg
    seguir_si_suena(r, grupo)
    return grupo


def seguir_si_suena(r, grupo: dict) -> None:
    """Si el grupo es el que está cargado en la cola, la cola pasa a ser el grupo nuevo
    (sin cortar la escena que anda; si quedó vacío, la cola se para)."""
    if r.grupo == grupo["nombre"]:
        r.poner_cola(cola_de(grupo), True, grupo=grupo["nombre"], seguir=True)


def borrar(r, nombre) -> None:
    grupo = buscar(r, nombre)
    r.grupos.remove(grupo)
    if r.grupo == grupo["nombre"]:
        r.grupo = None               # la cola sigue andando, ya como cola suelta


def quitar_escena(r, nombre: str) -> None:
    """Una escena propia que se borra sale de todos los grupos."""
    for g in r.grupos:
        if nombre in g["escenas"]:
            g["escenas"] = [n for n in g["escenas"] if n != nombre]
            seguir_si_suena(r, g)


def reproducir(r, nombre, desde: int = 0, quien: Optional[str] = None) -> dict:
    grupo = buscar(r, nombre)
    if not grupo["escenas"]:
        raise ValueError(f"el grupo «{grupo['nombre']}» no tiene escenas")
    r.poner_cola(cola_de(grupo), True, grupo=grupo["nombre"])
    r.reproducir_cola(int(desde), quien=f"grupo «{grupo['nombre']}» ({quien or r.quien})")
    return grupo


# ------------------------------------------------------------------ servidor

def cargar(consola, show: dict) -> None:
    """Lee los grupos del show (al abrir y al restaurar una versión) y qué grupo estaba en la cola."""
    r = consola.reproductor
    r.grupos = limpiar(show.get("grupos_escenas", []), r)
    cargado = (show.get("escenas") or {}).get("grupo")
    r.grupo = cargado if any(g["nombre"] == cargado for g in r.grupos) else None


async def atender(consola, mensaje: dict, origen) -> None:
    tipo = mensaje.get("tipo")
    r = consola.reproductor
    respuesta = None
    try:
        if tipo == "grupo_escenas_crear":
            grupo = crear(r, mensaje.get("nombre"), mensaje.get("escenas"), mensaje.get("segundos"))
            respuesta = {"tipo": "grupo_escenas_creado", "nombre": grupo["nombre"]}
        elif tipo == "grupo_escenas_renombrar":
            grupo = renombrar(r, mensaje["nombre"], mensaje.get("nuevo"))
            respuesta = {"tipo": "grupo_escenas_renombrado", "nombre": grupo["nombre"]}
        elif tipo == "grupo_escenas_editar":
            editar(r, mensaje["nombre"], mensaje.get("escenas"), mensaje.get("agregar"), mensaje.get("segundos"))
        elif tipo == "grupo_escenas_borrar":
            borrar(r, mensaje["nombre"])
        elif tipo == "grupo_escenas_reproducir":
            consola.ritmo.configurar(activo=False)     # el grupo manda: se apaga «Al ritmo»
            reproducir(r, mensaje["nombre"], int(mensaje.get("desde", 0)))
    except (ValueError, KeyError, TypeError) as exc:
        await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)},
                                         ensure_ascii=False))
        return
    consola._guardar_escenas()                         # show + versión (se puede deshacer)
    if respuesta is not None:
        await origen.send_str(json.dumps(respuesta, ensure_ascii=False))
    await consola.difundir({"tipo": "escenas", "escenas": r.estado()})


def a_lista(r) -> list:
    return deepcopy(r.grupos)
