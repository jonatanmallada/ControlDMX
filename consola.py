"""
Arranca la consola ControlDMX.

    .venv\\Scripts\\python.exe consola.py                 (la salida elegida en Conexión, config.json)
    .venv\\Scripts\\python.exe consola.py --puerto COM6   (sólo esta vez, no se guarda)
    .venv\\Scripts\\python.exe consola.py --sin-salida    (sin luces, sólo la pantalla)
    .venv\\Scripts\\python.exe consola.py --no-abrir      (no abre el navegador)
    .venv\\Scripts\\python.exe consola.py --osc 9001 --os2l 0   (control remoto sólo esta vez)

Se abre en http://localhost:8765 . Ctrl+C para cerrar (apaga las luces y desconecta).
"""

import argparse
import asyncio
import json
import signal
import socket
import sys
import uuid
import webbrowser
from pathlib import Path

from aiohttp import web

from controldmx.biblioteca import cargar_biblioteca
from controldmx.escenario import ejemplo as escenario_ejemplo, validar as validar_escenario
from controldmx.motor import Motor
from controldmx.patch import RUTA_SHOWS, Patch, guardar_json
from controldmx.salidas import (SALIDAS, SalidaArtNet, SalidaBluetooth, SalidaMultiple, SalidaNula,
                                activar_registro, crear_salida, normalizar_config)
from controldmx.remoto import Remoto, ips_locales, normalizar_remoto
from controldmx.servidor import Consola

RAIZ = Path(__file__).resolve().parent
SHOW_POR_DEFECTO = str(RUTA_SHOWS / "mis-luces.json")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Consola de iluminación ControlDMX")
    p.add_argument("--puerto", help="puerto COM de la interfaz Bluetooth (si no, el de Conexión; "
                                    "«auto» busca el de la interfaz RY-…)")
    p.add_argument("--salida", choices=SALIDAS,
                   help="auto: USB-DMX Pro si está enchufada, si no Bluetooth; opendmx: cable Open DMX "
                        "(FTDI sin microcontrolador); udmx: uDMX por USB (si no, la elegida en Conexión)")
    p.add_argument("--puerto-usb", help="puerto COM de la interfaz USB-DMX Pro u Open DMX (si no, se busca sola)")
    p.add_argument("--artnet", metavar="IP",
                   help="además, mandar por Art-Net a esta IP (p. ej. 2.255.255.255 o la del nodo)")
    p.add_argument("--artnet-universo", type=int, default=0, help="universo Art-Net (por defecto 0)")
    p.add_argument("--tasa", type=int,
                   help=f"tramas por segundo a la interfaz ({SalidaBluetooth.TASA_INICIAL} por defecto, máx. 20)")
    p.add_argument("--sin-salida", action="store_true", help="no conectar a la interfaz")
    p.add_argument("--http", type=int, default=8765, help="puerto de la pantalla web")
    p.add_argument("--red", action="store_true",
                   help="aceptar pantallas de otros equipos de la red (tablet)")
    p.add_argument("--osc", type=int, metavar="PUERTO",
                   help="puerto UDP de OSC sólo esta vez (0 = apagado; si no, el de la ventana Remoto)")
    p.add_argument("--os2l", type=int, metavar="PUERTO",
                   help="puerto TCP para VirtualDJ (OS2L) sólo esta vez (0 = apagado)")
    p.add_argument("--no-abrir", action="store_true", help="no abrir el navegador")
    p.add_argument("--show", default=SHOW_POR_DEFECTO, help="archivo del show")
    args = p.parse_args()

    perfiles = cargar_biblioteca()
    ruta_show = Path(args.show)
    show = json.loads(ruta_show.read_text(encoding="utf-8"))
    patch = Patch.desde_dict(perfiles, show.get("patch", []))
    show.pop("patch", None)
    show["escenario"] = validar_escenario(show["escenario"]) if "escenario" in show else escenario_ejemplo()

    ruta_registro = activar_registro(Path(__file__).resolve().parent / "registros")
    motor = Motor()

    # Lo elegido en la pantalla (botón Conexión) queda en config.json; las opciones de la
    # línea de comandos, si se dan, mandan sólo en esta sesión (no se guardan).
    ruta_config = RAIZ / "config.json"
    try:
        guardada = json.loads(ruta_config.read_text(encoding="utf-8")) if ruta_config.exists() else {}
        config = normalizar_config(guardada)
    except (ValueError, OSError) as exc:
        print(f"config.json no se pudo leer ({exc}): uso la configuración por defecto")
        guardada, config = {}, normalizar_config({})
    try:
        config_remoto = normalizar_remoto(guardada.get("remoto") if isinstance(guardada, dict) else None)
    except ValueError as exc:
        print(f"Control remoto en config.json no sirve ({exc}): uso el de fábrica")
        config_remoto = normalizar_remoto({})
    pisar = {k: v for k, v in (("salida", args.salida), ("puerto_bt", args.puerto),
                               ("puerto_usb", args.puerto_usb), ("tasa", args.tasa)) if v is not None}
    if args.sin_salida:
        pisar["salida"] = "ninguna"
    # CID de sACN: uno fijo por instalación (los nodos reconocen así a esta consola)
    if "sacn_cid" not in config:
        config["sacn_cid"] = str(uuid.uuid4())
        if not args.sin_salida and args.show == SHOW_POR_DEFECTO:
            try:
                guardar_json(ruta_config, config)
            except OSError as exc:
                print(f"config.json no se pudo guardar ({exc})")
    if args.sin_salida:
        # sin luces: tampoco Art-Net/sACN al arrancar (se pueden prender en Conexión, no se guarda)
        config = {k: v for k, v in config.items() if k != "universos"}
    config_sesion = normalizar_config({**config, **pisar})

    def fabrica(cfg: dict):
        # la interfaz principal lleva el universo 1; Art-Net/sACN, el universo que diga Conexión
        salida = crear_salida(cfg, motor.fuente(1), fuentes=motor.fuente)
        if args.artnet:
            artnet = SalidaArtNet(args.artnet, motor.fuente(1), args.artnet_universo)
            if isinstance(salida, SalidaMultiple):
                salida.extra.append(artnet)
            else:
                salida = SalidaMultiple(salida, artnet)
        return salida

    try:
        salida = fabrica(config_sesion)
    except ValueError as exc:
        print(f"No se pudo armar la salida ({exc}): arranco sin salida; elegila en Conexión")
        salida = SalidaNula()
    # las copias de prueba (--sin-salida o con otro show) no tocan la configuración guardada
    guardar_config = None if (args.sin_salida or args.show != SHOW_POR_DEFECTO) else ruta_config
    consola = Consola(motor, salida, patch, ruta_show, show,
                      fabrica_salida=fabrica, config=config_sesion, ruta_config=guardar_config)
    pisar_remoto = {k: v for k, v in (("puerto_osc", args.osc), ("puerto_os2l", args.os2l)) if v is not None}
    remoto = Remoto(consola, config_remoto, ruta_config=guardar_config, red_forzada=args.red, pisar=pisar_remoto)

    host = "0.0.0.0" if args.red else "127.0.0.1"
    if not puerto_libre(host, args.http):
        # Otra consola sigue abierta (p. ej. una que quedó huérfana): no se toca la interfaz,
        # porque las dos se pelearían por las luces. Antes se conectaba igual y moría después
        # (registros\consola.log, 2026-12-18 11:30: «error while attempting to bind»).
        print(f"El puerto {args.http} ya lo usa otra consola: no arranco (no toco la interfaz)")
        sys.exit(1)
    url = f"http://localhost:{args.http}"
    print(f"ControlDMX en {url}  —  show: {show.get('nombre')} ({len(patch.equipos)} equipos)"
          f"  —  salida: {salida.nombre}  —  Ctrl+C para cerrar\nRegistro del enlace: {ruta_registro}")
    ef = remoto.efectiva()
    print("Control remoto: " + "  ·  ".join([
        f"VirtualDJ (OS2L) TCP {ef['puerto_os2l']}" if ef["os2l"] else "VirtualDJ apagado",
        f"OSC UDP {ef['puerto_osc']}" if ef["osc"] else "OSC apagado",
        "celular: " + (", ".join(f"http://{ip}:{args.http}/movil" for ip in ips_locales()) or "sin red")
        if remoto.red else "celular no permitido (ventana Remoto)"]))
    if not args.no_abrir:
        webbrowser.open(url)
    async def correr():
        # como web.run_app, pero también se cierra cuando el lanzador lo pide (POST /cerrar)
        # o llega una señal de cierre (Ctrl+Break, cierre de la ventana de consola)
        bucle = asyncio.get_running_loop()
        for nombre in ("SIGTERM", "SIGBREAK"):
            if hasattr(signal, nombre):
                try:
                    signal.signal(getattr(signal, nombre),
                                  lambda *_: bucle.call_soon_threadsafe(consola.cierre.set))
                except (ValueError, OSError):
                    pass
        runner = web.AppRunner(consola.aplicacion())
        await runner.setup()                       # arranca la salida: lo primero que manda es el estado actual (reposo)
        try:
            await web.TCPSite(runner, host, args.http).start()
            await remoto.abrir_red(runner, args.http)        # celular permitido: también en las IP de la red
            await consola.cierre.wait()
        finally:
            await runner.cleanup()                 # deja las luces en reposo y desconecta la interfaz

    try:
        asyncio.run(correr())
    except KeyboardInterrupt:
        pass
    print("Consola cerrada: luces en reposo e interfaz desconectada.")


def puerto_libre(host: str, puerto: int) -> bool:
    """¿Se puede abrir la pantalla en ese puerto? (si no, hay otra consola andando)"""
    with socket.socket() as s:
        try:
            s.bind((host, puerto))
            return True
        except OSError:
            return False


if __name__ == "__main__":
    main()
