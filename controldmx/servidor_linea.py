"""
Parte del servidor para la línea de tiempo (linea.py): mensajes de las pantallas, la subida
y descarga de las canciones y la vigilancia del reloj. Aparte de servidor.py, como «Al ritmo».

Mensajes que atiende (WebSocket):
    linea_crear {nombre} · linea_elegir {nombre} · linea_renombrar {nombre, nuevo}
    linea_borrar {nombre} · linea_guardar {nombre, linea}
    linea_tiempo {nombre, t, reproduciendo, salto}      (el reloj de la canción, desde la página)

Rutas HTTP:
    POST /linea/cancion?linea=<nombre>&archivo=<nombre original>&duracion=<s>   (cuerpo = el archivo)
    GET  /linea/cancion/<archivo>                                             (con Range: se puede saltar)
"""

import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path

from aiohttp import web

from .linea import (ARCHIVO_AUDIO, MAX_AUDIO, TIPOS_MENSAJE as MENSAJES, audio_valido,
                    nombre_archivo_audio)

CICLO = 0.25
TIPOS_CONTENIDO = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".oga": "audio/ogg",
                   ".m4a": "audio/mp4", ".flac": "audio/flac"}


def carpeta_canciones(consola) -> Path:
    """Las canciones van junto al archivo del show, en «canciones\\»."""
    if consola.ruta_show is None:
        raise ValueError("este show no tiene carpeta: no se pueden guardar canciones")
    return Path(consola.ruta_show).parent / "canciones"


def estado(consola) -> dict:
    return {"tipo": "lineas", "lineas": consola.lineas.estado()}


async def difundir_resultado(consola, res: dict) -> None:
    """Después de un aviso del reloj: lo que cambió, a todas las pantallas."""
    if res["cambio"]:
        await consola._difundir_cues(res["avisos"])       # cues, escenas, ejecutores y avisos
    elif res["avisos"]:
        await consola.difundir({"tipo": "error", "texto": " · ".join(res["avisos"])})
    if res["blackout"]:
        await consola.difundir(consola.estado_completo())
    if res["sonando"] or res["disparados"]:
        l = consola.lineas
        await consola.difundir({"tipo": "linea_vivo", "sonando": l.sonando, "t": l._t,
                                "disparados": res["disparados"]})


async def atender(consola, mensaje: dict, origen) -> None:
    tipo = mensaje.get("tipo")
    try:
        if tipo == "linea_tiempo":
            res = consola.lineas.tiempo(str(mensaje["nombre"]), float(mensaje["t"]),
                                        bool(mensaje.get("reproduciendo")), bool(mensaje.get("salto")))
            await difundir_resultado(consola, res)
            return
        consola.lineas.atender(tipo, mensaje)
    except (ValueError, KeyError, TypeError) as exc:
        await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
        return
    consola.show["lineas"] = consola.lineas.a_dict()
    consola.guardar_show()
    await consola.difundir(estado(consola))


async def ciclo(consola) -> None:
    """Si la página que hacía sonar la canción se calla (pestaña cerrada), se para."""
    while True:
        await asyncio.sleep(CICLO)
        try:
            res = consola.lineas.revisar()
            if res is not None:
                await difundir_resultado(consola, res)
        except Exception:                             # nunca dejar de vigilar por un error suelto
            logging.getLogger("controldmx.enlace").exception("error en la línea de tiempo")


def _error(texto: str, estado_http: int = 400) -> web.Response:
    return web.json_response({"error": texto}, status=estado_http)


def rutas(consola, app: web.Application) -> None:
    async def subir(peticion: web.Request) -> web.Response:
        nombre = peticion.query.get("linea", "")
        original = os.path.basename(peticion.query.get("archivo", "")).strip()[:120]
        if consola.lineas.linea(nombre) is None:
            return _error(f"no existe la línea «{nombre}»", 404)
        try:
            carpeta = carpeta_canciones(consola)
            duracion = float(peticion.query.get("duracion") or 0) or None
            extension = Path(original).suffix.lower()
            nombre_archivo_audio(original, "0")                     # valida la extensión antes de leer
        except ValueError as exc:
            return _error(str(exc.args[0] if exc.args else exc))
        if peticion.content_length and peticion.content_length > MAX_AUDIO:
            return _error(f"la canción pesa más de {MAX_AUDIO // (1024 * 1024)} MB", 413)
        datos = bytearray()
        async for trozo in peticion.content.iter_chunked(1 << 16):
            datos += trozo
            if len(datos) > MAX_AUDIO:
                return _error(f"la canción pesa más de {MAX_AUDIO // (1024 * 1024)} MB", 413)
        if not datos:
            return _error("el archivo llegó vacío")
        if not audio_valido(extension, bytes(datos[:16])):
            return _error(f"«{original}» no parece un archivo {extension[1:]} de verdad")
        archivo = nombre_archivo_audio(original, hashlib.sha1(datos).hexdigest())
        destino = carpeta / archivo
        if not destino.exists():                    # misma canción = mismo archivo: no se duplica
            carpeta.mkdir(parents=True, exist_ok=True)
            temporal = destino.with_suffix(destino.suffix + ".subiendo")
            await asyncio.get_running_loop().run_in_executor(None, temporal.write_bytes, bytes(datos))
            os.replace(temporal, destino)
        try:
            consola.lineas.poner_audio(nombre, archivo, original, duracion)
        except ValueError as exc:
            return _error(str(exc.args[0] if exc.args else exc))
        consola.show["lineas"] = consola.lineas.a_dict()
        consola.guardar_show()
        await consola.difundir(estado(consola))
        return web.json_response({"archivo": archivo, "bytes": len(datos)})

    async def bajar(peticion: web.Request) -> web.StreamResponse:
        archivo = peticion.match_info["archivo"]
        if not ARCHIVO_AUDIO.match(archivo):
            raise web.HTTPNotFound(text="no existe esa canción")
        try:
            ruta = carpeta_canciones(consola) / archivo
        except ValueError:
            raise web.HTTPNotFound(text="no existe esa canción") from None
        if not ruta.is_file():
            raise web.HTTPNotFound(text="no existe esa canción")
        # el nombre lleva la huella del contenido: el navegador la puede guardar para siempre
        return web.FileResponse(ruta, headers={"Content-Type": TIPOS_CONTENIDO[ruta.suffix],
                                               "Cache-Control": "max-age=31536000, immutable"})

    app.router.add_post("/linea/cancion", subir)
    app.router.add_get("/linea/cancion/{archivo}", bajar)
