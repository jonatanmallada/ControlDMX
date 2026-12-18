"""
Logos de las pantallas LED del 3D (pedido 2026-12-18: «pantalla LED con logo»).

La imagen se guarda DENTRO del show (show["logos"] = {id: base64}), así el show se lleva
entero a otra PC. El escenario sólo guarda el id en el objeto (pantalla_led.logo): el estado
que se manda a las pantallas a cada cambio no carga la imagen; el 3D la pide aparte:

    POST /escenario/logo               (cuerpo = la imagen; la página la achica antes a 1024 px)
    GET  /escenario/logo/<id>          (la imagen, con su tipo)

El id es la huella del contenido: la misma imagen subida dos veces es un solo logo.
"""

import base64
import hashlib
import json
import re

from aiohttp import web

MAX_LOGO = 1024 * 1024                 # 1 MB por imagen (la página ya la achica a 1024 px)
MAX_LOGOS = 20                         # por show
ID_LOGO = re.compile(r"^[0-9a-f]{20}$")


class LogoInvalido(ValueError):
    pass


def tipo_imagen(datos: bytes) -> str:
    """Tipo de la imagen por su firma (no por lo que diga el navegador)."""
    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if datos.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    if datos[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    raise LogoInvalido("el logo tiene que ser una imagen PNG, JPG, WebP o GIF")


def id_logo(datos: bytes) -> str:
    return hashlib.sha1(datos).hexdigest()[:20]


def validar_logo(datos: bytes) -> tuple:
    """(id, tipo) de una imagen subida, o LogoInvalido con el motivo."""
    if not datos:
        raise LogoInvalido("el logo llegó vacío")
    if len(datos) > MAX_LOGO:
        raise LogoInvalido(f"el logo pesa más de {MAX_LOGO // 1024} KB")
    return id_logo(datos), tipo_imagen(datos)


def guardar(show: dict, datos: bytes) -> str:
    """Guarda la imagen en el show y devuelve su id. Antes saca los logos que ya no usa nadie."""
    ident, _ = validar_logo(datos)
    logos = show.setdefault("logos", {})
    if ident not in logos:
        limpiar(show)
        if len(logos) >= MAX_LOGOS:
            raise LogoInvalido(f"como mucho {MAX_LOGOS} logos por show: quitá alguno de las pantallas")
        logos[ident] = base64.b64encode(datos).decode("ascii")
    return ident


def limpiar(show: dict) -> None:
    """Saca los logos que no nombra ninguna parte del show (escenario, escenografías, montajes)."""
    logos = show.get("logos") or {}
    resto = json.dumps({k: v for k, v in show.items() if k != "logos"}, ensure_ascii=False)
    for ident in [i for i in logos if i not in resto]:
        del logos[ident]


def leer(show: dict, ident: str):
    """(bytes, tipo) del logo o None."""
    if not ID_LOGO.match(ident or ""):
        return None
    crudo = (show.get("logos") or {}).get(ident)
    if not crudo:
        return None
    try:
        datos = base64.b64decode(crudo, validate=True)
        return datos, tipo_imagen(datos)
    except (ValueError, LogoInvalido):
        return None


def rutas(consola, app: web.Application) -> None:
    async def subir(peticion: web.Request) -> web.Response:
        if peticion.content_length and peticion.content_length > MAX_LOGO:
            return web.json_response({"error": f"el logo pesa más de {MAX_LOGO // 1024} KB"}, status=413)
        datos = bytearray()
        async for trozo in peticion.content.iter_chunked(1 << 16):
            datos += trozo
            if len(datos) > MAX_LOGO:
                return web.json_response({"error": f"el logo pesa más de {MAX_LOGO // 1024} KB"}, status=413)
        try:
            ident = guardar(consola.show, bytes(datos))
        except LogoInvalido as exc:
            return web.json_response({"error": str(exc)}, status=400)
        consola.guardar_show()
        return web.json_response({"id": ident, "bytes": len(datos)})

    async def bajar(peticion: web.Request) -> web.Response:
        hallado = leer(consola.show, peticion.match_info["id"])
        if hallado is None:
            raise web.HTTPNotFound(text="no existe ese logo")
        datos, tipo = hallado
        # el id es la huella del contenido: el navegador lo puede guardar para siempre
        return web.Response(body=datos, content_type=tipo,
                            headers={"Cache-Control": "max-age=31536000, immutable"})

    app.router.add_post("/escenario/logo", subir)
    app.router.add_get("/escenario/logo/{id}", bajar)
