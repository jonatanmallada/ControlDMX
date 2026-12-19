"""
Parte del servidor para «Al ritmo», el humo y Move in Black (mensajes de las pantallas
y el ciclo que los hace andar). Aparte de servidor.py para no mezclarlo con lo demás.

Mensajes que atiende:
    ritmo_config   {activo, golpes, fuente, genero, estilo, color, reposo, reposo_segundos, latigazos, sensibilidad}
    ritmo_energia  {rms, nivel}                 (la pantalla con el BPM automático; rms sin recortar)
    humo_pulsar    {activo}                     (mientras se mantiene el botón)
    humo_config    {temporizador, segundos, minutos, nivel}
    mib_config     {activo, tiempo, posicion, excluir}
"""

import asyncio
import json
import logging

MENSAJES = ("ritmo_config", "ritmo_energia", "humo_pulsar", "humo_config", "mib_config")
CICLO = 0.1                  # s entre vueltas del piloto automático
AVISAR_CADA = 5              # vueltas entre avisos a las pantallas (medio segundo)


def estado(consola) -> dict:
    return {"tipo": "ritmo", "ritmo": consola.ritmo.estado(), "humo": consola.humo.estado(),
            "mib": consola.mib.estado()}


def guardar(consola) -> None:
    consola.show["al_ritmo"] = consola.ritmo.a_dict()
    consola.show["humo"] = consola.humo.a_dict()
    consola.show["move_in_black"] = consola.mib.a_dict()
    consola.guardar_show()


def cargar(consola, show: dict) -> None:
    consola.ritmo.cargar(show.get("al_ritmo"))
    consola.humo.cargar(show.get("humo"))
    consola.mib.cargar(show.get("move_in_black"))


async def atender(consola, mensaje: dict, origen) -> None:
    tipo = mensaje.get("tipo")
    try:
        if tipo == "ritmo_energia":
            if mensaje.get("rms") is not None:
                consola.ritmo.energia(rms=float(mensaje["rms"]))
            else:
                consola.ritmo.energia(float(mensaje["nivel"]))
            return                                   # se ve en el próximo aviso
        if tipo == "humo_pulsar":
            consola.humo.pulsar(origen, bool(mensaje.get("activo")))
        elif tipo == "humo_config":
            consola.humo.configurar(**{k: mensaje[k] for k in ("temporizador", "segundos", "minutos", "nivel")
                                       if k in mensaje})
            guardar(consola)
        elif tipo == "mib_config":
            consola.mib.configurar(**{k: mensaje[k] for k in ("activo", "tiempo", "posicion", "excluir")
                                      if k in mensaje})
            guardar(consola)
        elif tipo == "ritmo_config":
            datos = {k: mensaje[k] for k in ("activo", "golpes", "fuente", "genero", "estilo", "color", "reposo",
                                             "reposo_segundos", "latigazos", "sensibilidad") if k in mensaje}
            if datos.get("activo"):
                consola.reproductor.detener_cola()   # «Al ritmo» reemplaza a la cola en bucle
            consola.ritmo.configurar(**datos)
            guardar(consola)
            if consola.ritmo.tick():
                await consola.difundir({"tipo": "escenas", "escenas": consola.reproductor.estado()})
    except (ValueError, KeyError, TypeError) as exc:
        await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
        return
    await consola.difundir(estado(consola))


async def ciclo(consola) -> None:
    """Hace andar «Al ritmo» y avisa a las pantallas cómo está todo."""
    vueltas = 0
    while True:
        await asyncio.sleep(CICLO)
        try:
            if consola.ritmo.tick():
                await consola.difundir({"tipo": "escenas", "escenas": consola.reproductor.estado()})
            vueltas += 1
            if vueltas % AVISAR_CADA == 0 and consola.clientes:
                await consola.difundir(estado(consola))
        except Exception:                            # nunca dejar de andar por un error suelto
            logging.getLogger("controldmx.enlace").exception("error en «Al ritmo»")
