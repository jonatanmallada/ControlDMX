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
    GET  /linea/exportar?linea=<nombre>         la línea y su canción en un .zip (para otra PC)
    POST /linea/importar                        (cuerpo = ese .zip) → {nombre, avisos}
    GET  /linea/canciones/sin-usar              audios de «canciones\\» que nada usa → {archivos, bytes}
    POST /linea/canciones/limpiar               los mueve a «canciones\\papelera\\» → {movidas, bytes}
"""

import asyncio
import hashlib
import json
import logging
import os
import time
from pathlib import Path
from urllib.parse import quote

from aiohttp import web

from .cues import APAGAR
from .linea import (ARCHIVO_AUDIO, EXTENSIONES_AUDIO, MAX_AUDIO, MAX_ZIP, TIPOS_MENSAJE as MENSAJES,
                    armar_zip, audio_valido, leer_zip, nombre_archivo_audio, nombres_de_audio)

CICLO = 0.25
TIPOS_CONTENIDO = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".oga": "audio/ogg",
                   ".m4a": "audio/mp4", ".flac": "audio/flac"}


def carpeta_canciones(consola) -> Path:
    """Las canciones van junto al archivo del show, en «canciones\\»."""
    if consola.ruta_show is None:
        raise ValueError("este show no tiene carpeta: no se pueden guardar canciones")
    return Path(consola.ruta_show).parent / "canciones"


PAPELERA = "papelera"
VIEJO_SUBIENDO = 3600.0              # una subida a medias de hace más de una hora ya no termina


def canciones_sin_usar(consola) -> list:
    """Audios de «canciones\\» que no usa ninguna línea: ni la de este show, ni la de los otros
    shows de la misma carpeta (comparten «canciones\\»), ni ninguna versión guardada ni
    montaje. Un show o una versión que no se puede leer no cuenta (no se restauraría)."""
    carpeta = carpeta_canciones(consola)
    if not carpeta.is_dir():
        return []
    ahora = time.time()
    archivos = [p for p in carpeta.iterdir() if p.is_file() and (
        ARCHIVO_AUDIO.match(p.name)
        or (p.name.endswith(".subiendo") and ahora - p.stat().st_mtime > VIEJO_SUBIENDO))]
    if not archivos:
        return []
    en_uso = nombres_de_audio(consola.show) | nombres_de_audio(consola.lineas.a_dict())
    raiz = Path(consola.ruta_show).parent
    for ruta in [*raiz.glob("*.json"), *(raiz / "versiones").glob("*/*.json")]:
        try:
            en_uso |= nombres_de_audio(json.loads(ruta.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted((p for p in archivos if p.name not in en_uso), key=lambda p: p.name)


def mover_a_papelera(archivos: list) -> list:
    """Mueve (no borra) a «canciones\\papelera\\»: si hacía falta, se vuelve a poner a mano."""
    movidas = []
    for p in archivos:
        destino = p.parent / PAPELERA / p.name
        destino.parent.mkdir(exist_ok=True)
        try:
            os.replace(p, destino)                    # mismo nombre = mismo contenido (lleva la huella)
        except OSError:
            continue
        movidas.append(destino)
    return movidas


def guardar_audio(carpeta: Path, archivo: str, datos: bytes) -> None:
    """Guarda una canción sin dejar nunca un archivo a medias con el nombre final."""
    destino = carpeta / archivo
    if destino.exists():
        return
    carpeta.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(destino.suffix + ".subiendo")
    temporal.write_bytes(datos)
    os.replace(temporal, destino)


def referencias_faltantes(consola, linea: dict) -> list:
    """Lo que la línea nombra y este show no tiene (listas de cues y escenas): para avisar al importar."""
    listas = {l["nombre"]: {c["numero"] for c in l["cues"]} for l in consola.cues.listas}
    est = consola.reproductor.estado()
    escenas = {x["nombre"] for x in est.get("lista", [])} | {x["nombre"] for x in est.get("propias", [])}
    faltan = set()
    for e in linea.get("eventos", []):
        if e["tipo"] == "cue":
            if e["lista"] not in listas:
                faltan.add(f"la lista de cues «{e['lista']}»")
            elif e["cue"] not in listas[e["lista"]]:
                faltan.add(f"la cue {e['cue']} de «{e['lista']}»")
        elif e["tipo"] == "escena" and e["escena"] != APAGAR and e["escena"] not in escenas:
            faltan.add(f"la escena «{e['escena']}»")
    return sorted(faltan)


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
        # misma canción = mismo archivo: no se duplica
        await asyncio.get_running_loop().run_in_executor(None, guardar_audio, carpeta, archivo, bytes(datos))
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

    async def exportar(peticion: web.Request) -> web.Response:
        nombre = peticion.query.get("linea", "")
        linea = consola.lineas.linea(nombre)
        if linea is None:
            return _error(f"no existe la línea «{nombre}»", 404)
        audio = None
        if linea["audio"]:
            try:
                ruta = carpeta_canciones(consola) / linea["audio"]
                audio = await asyncio.get_running_loop().run_in_executor(None, ruta.read_bytes)
            except (ValueError, OSError):
                return _error(f"no se encontró la canción de «{nombre}»: cargala de nuevo antes de exportar", 404)
        datos = await asyncio.get_running_loop().run_in_executor(None, armar_zip, dict(linea), audio)
        archivo = "".join(c if c.isalnum() or c in " -_" else "_" for c in nombre).strip() or "linea"
        return web.Response(body=datos, headers={
            "Content-Type": "application/zip",
            "Content-Disposition": f"attachment; filename=\"linea.zip\"; filename*=UTF-8''{quote(archivo + '.zip')}"})

    async def importar(peticion: web.Request) -> web.Response:
        if peticion.content_length and peticion.content_length > MAX_ZIP:
            return _error(f"el .zip pesa más de {MAX_ZIP // (1024 * 1024)} MB", 413)
        datos = bytearray()
        async for trozo in peticion.content.iter_chunked(1 << 16):
            datos += trozo
            if len(datos) > MAX_ZIP:
                return _error(f"el .zip pesa más de {MAX_ZIP // (1024 * 1024)} MB", 413)
        try:
            linea, sonido = await asyncio.get_running_loop().run_in_executor(None, leer_zip, bytes(datos))
            linea = dict(linea)
            if sonido is not None:
                carpeta = carpeta_canciones(consola)
                archivo, contenido = sonido
                original = str(linea.get("audio_nombre") or "")
                if Path(original).suffix.lower() not in EXTENSIONES_AUDIO:
                    original = archivo
                huella = hashlib.sha1(contenido).hexdigest()
                distinto = lambda nombre: (carpeta / nombre).is_file() and (carpeta / nombre).read_bytes() != contenido  # noqa: E731
                # se respeta el nombre que traía salvo que acá haya otro archivo distinto con ese nombre
                if distinto(archivo):
                    archivo = nombre_archivo_audio(original, huella)
                    if distinto(archivo):                 # ni con su huella: un nombre más largo
                        p = Path(archivo)
                        archivo = f"{p.stem[:49]}-{huella[10:20]}{p.suffix}"
                await asyncio.get_running_loop().run_in_executor(None, guardar_audio, carpeta, archivo, contenido)
                linea["audio"] = archivo
            nombre = consola.lineas.importar(linea)
        except (ValueError, TypeError, AttributeError) as exc:
            return _error(str(exc.args[0] if exc.args else exc))
        avisos = referencias_faltantes(consola, consola.lineas.linea(nombre))
        consola.show["lineas"] = consola.lineas.a_dict()
        consola.guardar_show()
        await consola.difundir(estado(consola))
        return web.json_response({"nombre": nombre, "avisos": avisos})

    async def sin_usar(peticion: web.Request) -> web.Response:
        try:
            lista = await asyncio.get_running_loop().run_in_executor(None, canciones_sin_usar, consola)
        except ValueError as exc:
            return _error(str(exc.args[0] if exc.args else exc))
        archivos = [{"archivo": p.name, "bytes": p.stat().st_size} for p in lista]
        return web.json_response({"archivos": archivos, "bytes": sum(a["bytes"] for a in archivos)})

    async def limpiar(peticion: web.Request) -> web.Response:
        def hacer():
            lista = canciones_sin_usar(consola)       # se vuelve a mirar: no se confía en una lista vieja
            tamaños = {p.name: p.stat().st_size for p in lista}
            return [(p.name, tamaños[p.name]) for p in mover_a_papelera(lista)]
        try:
            movidas = await asyncio.get_running_loop().run_in_executor(None, hacer)
        except ValueError as exc:
            return _error(str(exc.args[0] if exc.args else exc))
        return web.json_response({"movidas": [n for n, _ in movidas], "bytes": sum(b for _, b in movidas),
                                  "papelera": str(carpeta_canciones(consola) / PAPELERA)})

    app.router.add_post("/linea/cancion", subir)
    app.router.add_get("/linea/cancion/{archivo}", bajar)
    app.router.add_get("/linea/exportar", exportar)
    app.router.add_post("/linea/importar", importar)
    app.router.add_get("/linea/canciones/sin-usar", sin_usar)
    app.router.add_post("/linea/canciones/limpiar", limpiar)
