"""
Control remoto de la consola: VirtualDJ (OS2L), OSC (Companion, Stream Deck, TouchOSC,
QLab…) y el celular o la tablet (página /movil).

Todo entra por ``Consola.atender``, la misma puerta que usa la pantalla: un botón de
VirtualDJ, un mensaje OSC o un toque en el celular hacen exactamente lo mismo que tocar
la consola. La configuración va en config.json, bajo la clave «remoto»:

    {"os2l": true, "puerto_os2l": 7777, "os2l_tempo": true,
     "osc": true, "puerto_osc": 9000, "red": false}

«red» = aceptar otros equipos de la red (celular, otra PC con VirtualDJ o Companion).
Apagado, todo escucha sólo en esta PC (127.0.0.1).
"""

import asyncio
import json
import logging
import socket
import time
import unicodedata
from pathlib import Path
from typing import Optional

from aiohttp import web

from . import os2l, osc
from .patch import guardar_json

registro = logging.getLogger("controldmx.remoto")

CONFIG_REMOTO = {"os2l": True, "puerto_os2l": os2l.PUERTO_OS2L, "os2l_tempo": True,
                 "osc": True, "puerto_osc": 9000, "red": False}


def normalizar_remoto(cfg: Optional[dict]) -> dict:
    """Completa y valida la configuración del control remoto (ValueError si no sirve)."""
    limpio = {**CONFIG_REMOTO, **{k: v for k, v in (cfg or {}).items() if k in CONFIG_REMOTO}}
    for clave in ("os2l", "os2l_tempo", "osc", "red"):
        limpio[clave] = bool(limpio[clave])
    for clave in ("puerto_os2l", "puerto_osc"):
        try:
            puerto = int(limpio[clave])
        except (TypeError, ValueError):
            raise ValueError(f"«{limpio[clave]}» no es un puerto") from None
        if not 1024 <= puerto <= 65535:
            raise ValueError(f"el puerto tiene que estar entre 1024 y 65535 (pusiste {puerto})")
        limpio[clave] = puerto          # OS2L es TCP y OSC es UDP: pueden compartir número
    return limpio


def ips_locales() -> list:
    """IPv4 de esta PC en la red (la de salida primero), sin 127.x ni 169.254.x."""
    ips = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))            # no manda nada: sólo elige la placa de salida
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(info[4][0])
    except OSError:
        pass
    vistas = []
    for ip in ips:
        if ip not in vistas and not ip.startswith(("127.", "169.254.", "0.")):
            vistas.append(ip)
    return vistas


# ------------------------------------------------------------- escenas

def _llano(texto) -> str:
    """Minúsculas y sin acentos, para comparar nombres escritos a mano."""
    t = unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().replace("_", " ").split())


def lista_escenas(r) -> list:
    """Escenas numeradas para el control remoto: la cola, después «mis escenas» y
    después las automáticas (sin repetir). /dmx/escena/1 es la primera."""
    nombres = [x["nombre"] for x in r.cola] + list(r.propias) + list(r.escenas)
    vistas = []
    for n in nombres:
        if n not in vistas:
            vistas.append(n)
    return vistas


def buscar_escena(r, texto) -> Optional[str]:
    """Nombre real de una escena a partir de un número (de ``lista_escenas``) o del nombre
    escrito sin importar mayúsculas ni acentos."""
    lista = lista_escenas(r)
    t = str(texto).strip()
    if t.isdigit():
        i = int(t) - 1
        return lista[i] if 0 <= i < len(lista) else None
    buscado = _llano(t)
    return next((n for n in lista if _llano(n) == buscado), None)


# -------------------------------------------------------------- OSC → acciones

DIRECCIONES_OSC = [
    ("/dmx/blackout 1|0", "Apagón: 1 prende, 0 apaga; sin valor, cambia"),
    ("/dmx/escena \"nombre\"", "Escena por nombre (o por número)"),
    ("/dmx/escena/N", "Escena N de la lista (cola, mis escenas, automáticas)"),
    ("/dmx/escena/parar", "Quitar la escena"),
    ("/dmx/tap", "Marcar el tempo (TAP)"),
    ("/dmx/bpm 128", "Fijar el BPM"),
    ("/dmx/velocidad 1.0", "Velocidad de las escenas (0,25 a 4)"),
    ("/dmx/ejecutor/N 1|0", "Ejecutor N (1 a 8): 1 aprieta, 0 suelta; sin valor, un toque"),
    ("/dmx/ejecutor/N/nivel 0..1", "Fader del ejecutor N"),
    ("/dmx/master 0..1", "Gran master"),
    ("/dmx/cola/play · /parar · /siguiente", "Cola de escenas"),
    ("/dmx/cue/go · /dmx/cue/atras", "Cues: siguiente y anterior"),
]


def _numero(args, por_defecto=None):
    for a in args:
        if isinstance(a, bool):
            return 1.0 if a else 0.0
        if isinstance(a, (int, float)):
            return float(a)
        if isinstance(a, str):
            try:
                return float(a.replace(",", "."))
            except ValueError:
                continue
    return por_defecto


def _fraccion(v: float) -> float:
    """0..1; si viene más de 1 se toma como 0..255 (Companion suele mandar enteros DMX)."""
    v = float(v)
    if v > 1.0:
        v = v / 255.0
    return max(0.0, min(1.0, v))


def _suelta(args) -> bool:
    """Un botón de TouchOSC / Companion manda 1 al apretar y 0 al soltar: el 0 no dispara."""
    v = _numero(args)
    return v is not None and v < 0.5


def osc_a_acciones(direccion: str, args: list, consola) -> list:
    """Traduce un mensaje OSC a los mensajes de ``Consola.atender``."""
    partes = [p for p in _llano(direccion).replace(" ", "").split("/") if p]
    if partes and partes[0] == "dmx":
        partes = partes[1:]
    if not partes:
        return []
    cabeza, resto = partes[0], partes[1:]
    r = consola.reproductor
    if cabeza in ("blackout", "apagon"):
        v = _numero(args)
        valor = (not consola.motor.blackout) if v is None else v >= 0.5
        return [{"tipo": "blackout", "valor": valor}]
    if cabeza in ("tap", "tempo"):
        return [] if _suelta(args) else [{"tipo": "tempo_tap"}]
    if cabeza == "bpm":
        v = _numero(args)
        return [] if v is None else [{"tipo": "escena_ajustes", "bpm": max(40.0, min(220.0, v))}]
    if cabeza == "velocidad":
        v = _numero(args)
        return [] if v is None else [{"tipo": "escena_ajustes", "velocidad": max(0.25, min(4.0, v))}]
    if cabeza in ("master", "granmaster", "gran_master"):
        v = _numero(args)
        return [] if v is None else [{"tipo": "gran_master", "valor": round(_fraccion(v) * 255)}]
    if cabeza == "escena":
        if resto and resto[0] in ("parar", "stop", "quitar"):
            return [] if _suelta(args) else [{"tipo": "escena_detener"}]
        if resto:
            if _suelta(args):
                return []
            pedido = resto[0]
        else:
            texto = next((a for a in args if isinstance(a, str)), None)
            if texto is None:
                v = _numero(args)
                if v is None or v < 1:
                    return []
                texto = str(int(v))
            pedido = texto
        nombre = buscar_escena(r, pedido)
        return [{"tipo": "escena_activar", "nombre": nombre if nombre else str(pedido)}]
    if cabeza == "cola":
        accion = resto[0] if resto else "play"
        if _suelta(args):
            return []
        return {"play": [{"tipo": "cola_reproducir"}], "reproducir": [{"tipo": "cola_reproducir"}],
                "parar": [{"tipo": "cola_detener"}], "stop": [{"tipo": "cola_detener"}],
                "siguiente": [{"tipo": "cola_siguiente"}], "next": [{"tipo": "cola_siguiente"}]}.get(accion, [])
    if cabeza == "cue":
        accion = resto[0] if resto else "go"
        if _suelta(args):
            return []
        if accion in ("go", "siguiente", "next"):
            return [{"tipo": "cue_go"}]
        if accion in ("atras", "back", "anterior"):
            return [{"tipo": "cue_atras"}]
        return []
    if cabeza in ("ejecutor", "ejec", "exec") and resto and resto[0].isdigit():
        n = int(resto[0])
        if len(resto) > 1 and resto[1] in ("nivel", "fader", "level"):
            v = _numero(args)
            return [] if v is None else [{"tipo": "ejecutor_nivel", "numero": n, "nivel": round(_fraccion(v) * 255)}]
        v = _numero(args)
        if v is None:                                     # sin valor: un toque (aprieta y suelta)
            return [{"tipo": "ejecutor_presionar", "numero": n}, {"tipo": "ejecutor_soltar", "numero": n}]
        return [{"tipo": "ejecutor_presionar" if v >= 0.5 else "ejecutor_soltar", "numero": n}]
    return []


# ----------------------------------------------------------- OS2L → acciones

def os2l_a_acciones(evento: dict, consola) -> list:
    """Botones («btn») y comandos («cmd») de VirtualDJ a mensajes de ``Consola.atender``.

    Botones (por nombre, sin importar mayúsculas ni acentos): «blackout», «tap», «go»,
    «atras», «siguiente», «parar», «cola play», «ejecutor N», «escena NOMBRE» o «escena N»,
    o directamente el nombre de una escena. Comandos: id 0 = gran master, 1 a 8 = fader
    del ejecutor (param en %)."""
    tipo = evento.get("evt")
    if tipo == "cmd":
        try:
            ident, param = int(evento.get("id")), float(evento.get("param", 0))
        except (TypeError, ValueError):
            return []
        nivel = round(max(0.0, min(100.0, param)) / 100 * 255)
        if ident == 0:
            return [{"tipo": "gran_master", "valor": nivel}]
        if 1 <= ident <= 8:
            return [{"tipo": "ejecutor_nivel", "numero": ident, "nivel": nivel}]
        return []
    if tipo != "btn":
        return []
    nombre = _llano(evento.get("name", ""))
    prendido = str(evento.get("state", "on")).lower() != "off"
    if not nombre:
        return []
    if nombre in ("blackout", "apagon"):
        return [{"tipo": "blackout", "valor": prendido}]
    palabras = nombre.split()
    if palabras[0] in ("ejecutor", "ejec", "exec", "executor") and len(palabras) > 1 and palabras[1].isdigit():
        return [{"tipo": "ejecutor_presionar" if prendido else "ejecutor_soltar", "numero": int(palabras[1])}]
    if not prendido:                                      # el resto dispara sólo al apretar
        return []
    sueltos = {"tap": "tempo_tap", "go": "cue_go", "cue go": "cue_go", "atras": "cue_atras",
               "back": "cue_atras", "cue atras": "cue_atras", "siguiente": "cola_siguiente",
               "next": "cola_siguiente", "parar": "escena_detener", "stop": "escena_detener",
               # sólo «cola play»: un «play» suelto puede ser el play del deck de VirtualDJ
               # y arrancaba la cola en bucle sin que nadie la pidiera (2026-12-18)
               "cola play": "cola_reproducir", "cola reproducir": "cola_reproducir"}
    if nombre in sueltos:
        return [{"tipo": sueltos[nombre]}]
    r = consola.reproductor
    if palabras[0] == "escena" and len(palabras) > 1:
        pedido = " ".join(palabras[1:])
        encontrada = buscar_escena(r, pedido)
        return [{"tipo": "escena_activar", "nombre": encontrada or pedido}]
    encontrada = buscar_escena(r, nombre) if not nombre.isdigit() else None
    return [{"tipo": "escena_activar", "nombre": encontrada}] if encontrada else []


# ------------------------------------------------------------------ remoto

class OrigenRemoto:
    """Hace las veces de «pantalla» para ``Consola.atender``: los errores que le
    contestan quedan en el registro y en la ventana Remoto."""

    closed = False

    def __init__(self, nombre: str, remoto: "Remoto"):
        self.nombre = nombre
        self.remoto = remoto

    async def send_str(self, texto: str) -> None:
        try:
            m = json.loads(texto)
        except ValueError:
            return
        if m.get("tipo") == "error":
            self.remoto.ultimo_error = f"{self.nombre}: {m.get('texto', '')}"
            registro.warning("%s", self.remoto.ultimo_error)

    def __repr__(self):
        return f"<OrigenRemoto {self.nombre}>"


class _ProtocoloOSC(asyncio.DatagramProtocol):
    def __init__(self, remoto: "Remoto"):
        self.remoto = remoto

    def datagram_received(self, datos, origen):
        self.remoto.paquete_osc(datos, origen)

    def error_received(self, exc):              # Windows: «puerto inalcanzable» de un envío viejo
        pass


class Remoto:
    """Arranca y para los servicios de control remoto y los configura en caliente."""

    CONTINUOS = ("gran_master", "ejecutor_nivel", "escena_ajustes")   # se junta el último valor

    def __init__(self, consola, config: Optional[dict] = None, ruta_config: Optional[Path] = None,
                 red_forzada: bool = False, pisar: Optional[dict] = None):
        """``pisar``: puertos de esta sesión (--osc / --os2l; 0 = apagado), no se guardan.
        ``red_forzada``: la consola se abrió con --red (la pantalla ya escucha en toda la red)."""
        self.consola = consola
        self.config = normalizar_remoto(config)
        self.ruta_config = ruta_config
        self.red_forzada = red_forzada
        self.pisar = dict(pisar or {})
        self.anunciar = True                 # mDNS para VirtualDJ (las pruebas lo apagan)
        self.runner = None
        self.puerto_http = None
        self._sitios_red: list = []
        self.error_red = ""
        self._osc = None
        self._os2l = None
        self._anuncio = None
        self._pendientes: dict = {}
        self._hay_pendientes: Optional[asyncio.Event] = None
        self._trabajador = None
        self._contador = 0
        self._origen_osc = OrigenRemoto("OSC", self)
        self._conexiones_os2l: set = set()
        self.ultimo_error = ""
        self.estado_osc = {"escuchando": False, "error": "", "paquetes": 0, "ultimo": "", "desde": ""}
        self.estado_os2l = {"escuchando": False, "error": "", "conexiones": 0, "bpm": None,
                            "golpe": 0.0, "ultimo": "", "anunciado": False}
        consola.remoto = self

    # ------------------------------------------------------ configuración

    def efectiva(self) -> dict:
        """La configuración de esta sesión (lo guardado + lo de la línea de comandos)."""
        cfg = dict(self.config)
        for clave, valor in self.pisar.items():
            if clave in ("puerto_osc", "puerto_os2l"):
                if int(valor) == 0:
                    cfg[clave.replace("puerto_", "")] = False
                else:
                    cfg[clave] = int(valor)
                    cfg[clave.replace("puerto_", "")] = True
        return cfg

    @property
    def red(self) -> bool:
        return self.config["red"] or self.red_forzada

    def _host(self) -> str:
        return "0.0.0.0" if self.red else "127.0.0.1"

    def _guardar(self) -> None:
        if self.ruta_config is None:
            return
        try:
            datos = json.loads(self.ruta_config.read_text(encoding="utf-8")) if self.ruta_config.exists() else {}
        except (ValueError, OSError):
            datos = {}
        datos["remoto"] = self.config
        guardar_json(self.ruta_config, datos)

    async def aplicar(self, nueva: dict) -> None:
        antes, red_antes = self.efectiva(), self.red
        self.config = normalizar_remoto(nueva)
        ahora = self.efectiva()
        cambio_red = red_antes != self.red
        if cambio_red or (antes["osc"], antes["puerto_osc"]) != (ahora["osc"], ahora["puerto_osc"]):
            await self._cerrar_osc()
            await self._abrir_osc()
        if cambio_red or (antes["os2l"], antes["puerto_os2l"]) != (ahora["os2l"], ahora["puerto_os2l"]):
            await self._cerrar_os2l()
            await self._abrir_os2l()
        if cambio_red:
            await self._cerrar_sitios()
            await self._abrir_sitios()
        self._guardar()

    # ----------------------------------------------------------- arranque

    def enganchar(self, app: web.Application) -> None:
        app.on_startup.append(self._al_iniciar)
        app.on_cleanup.append(self._al_cerrar)

    async def _al_iniciar(self, _app) -> None:
        self._hay_pendientes = asyncio.Event()
        self._trabajador = asyncio.create_task(self._despachar())
        await self._abrir_osc()
        await self._abrir_os2l()

    async def _al_cerrar(self, _app) -> None:
        if self._trabajador:
            self._trabajador.cancel()
        await self._cerrar_osc()
        await self._cerrar_os2l()

    async def abrir_red(self, runner: web.BaseRunner, puerto_http: int) -> None:
        """Lo llama consola.py con la pantalla ya escuchando: si está permitido el celular,
        suma la escucha en las IP de la red (sin reiniciar)."""
        self.runner, self.puerto_http = runner, puerto_http
        await self._abrir_sitios()

    async def _abrir_sitios(self) -> None:
        if not self.config["red"] or self.red_forzada or self.runner is None or self._sitios_red:
            return
        errores = []
        for ip in ips_locales():
            sitio = web.TCPSite(self.runner, ip, self.puerto_http)
            try:
                await sitio.start()
                self._sitios_red.append(sitio)
            except OSError as exc:
                errores.append(f"{ip}: {exc.strerror or exc}")
        self.error_red = "; ".join(errores)
        if not self._sitios_red and not errores:
            self.error_red = "la PC no está conectada a ninguna red"

    async def _cerrar_sitios(self) -> None:
        for sitio in self._sitios_red:
            try:
                await sitio.stop()
            except Exception:                           # noqa: BLE001 — cerrar siempre sigue
                pass
        self._sitios_red = []
        self.error_red = ""

    # --------------------------------------------------------------- OSC

    async def _abrir_osc(self) -> None:
        cfg = self.efectiva()
        self.estado_osc.update(escuchando=False, error="")
        if not cfg["osc"]:
            return
        try:
            self._osc, _ = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: _ProtocoloOSC(self), local_addr=(self._host(), cfg["puerto_osc"]))
            self.estado_osc["escuchando"] = True
        except OSError as exc:
            self.estado_osc["error"] = f"no se pudo abrir el puerto UDP {cfg['puerto_osc']} ({exc.strerror or exc})"
            registro.warning("OSC: %s", self.estado_osc["error"])

    async def _cerrar_osc(self) -> None:
        if self._osc is not None:
            self._osc.close()
            self._osc = None
        self.estado_osc["escuchando"] = False

    def paquete_osc(self, datos: bytes, origen) -> None:
        try:
            mensajes = osc.parsear(datos)
        except osc.OSCInvalido as exc:
            self.estado_osc["error"] = f"paquete OSC inválido de {origen[0]} ({exc})"
            return
        for direccion, args in mensajes:
            self.estado_osc["paquetes"] += 1
            self.estado_osc["ultimo"] = " ".join([direccion] + [f"{a:g}" if isinstance(a, float) else str(a)
                                                                for a in args])[:80]
            self.estado_osc["desde"] = origen[0]
            self.encolar(osc_a_acciones(direccion, args, self.consola), self._origen_osc)

    # -------------------------------------------------------------- OS2L

    async def _abrir_os2l(self) -> None:
        cfg = self.efectiva()
        self.estado_os2l.update(escuchando=False, error="", anunciado=False)
        if not cfg["os2l"]:
            return
        try:
            self._os2l = await asyncio.start_server(self._conexion_os2l, self._host(), cfg["puerto_os2l"])
            self.estado_os2l["escuchando"] = True
        except OSError as exc:
            self.estado_os2l["error"] = f"no se pudo abrir el puerto TCP {cfg['puerto_os2l']} ({exc.strerror or exc})"
            registro.warning("OS2L: %s", self.estado_os2l["error"])
            return
        # anuncio para que VirtualDJ la encuentre solo (si falla, se pone IP:puerto a mano)
        if not self.anunciar:
            return
        try:
            placas = ips_locales()
            # sin «red», VirtualDJ tiene que estar en esta PC: se le da 127.0.0.1 para conectarse
            self._anuncio = os2l.AnuncioOS2L(cfg["puerto_os2l"], placas if self.red else ["127.0.0.1"],
                                             placas=placas)
            await self._anuncio.iniciar(asyncio.get_running_loop())
            self.estado_os2l["anunciado"] = True
        except Exception as exc:                         # noqa: BLE001 — sin anuncio igual anda
            self._anuncio = None
            registro.info("OS2L: sin anuncio mDNS (%s); en VirtualDJ poné la IP a mano", exc)

    async def _cerrar_os2l(self) -> None:
        if self._anuncio is not None:
            self._anuncio.cerrar()
            self._anuncio = None
        if self._os2l is not None:
            self._os2l.close()
            for escritor in list(self._conexiones_os2l):
                escritor.close()
            self._os2l = None
        self.estado_os2l.update(escuchando=False, anunciado=False)

    async def _conexion_os2l(self, lector: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        quien = escritor.get_extra_info("peername") or ("?",)
        origen = OrigenRemoto(f"VirtualDJ ({quien[0]})", self)
        self._conexiones_os2l.add(escritor)
        self.estado_os2l["conexiones"] = len(self._conexiones_os2l)
        registro.info("OS2L: se conectó %s", quien[0])
        await self.difundir_info()
        decodificador = os2l.Decodificador()
        try:
            while True:
                datos = await lector.read(4096)
                if not datos:
                    break
                for evento in decodificador.alimentar(datos):
                    self.evento_os2l(evento, origen, escritor)
        except (ConnectionError, OSError, asyncio.IncompleteReadError):
            pass
        finally:
            self._conexiones_os2l.discard(escritor)
            self.estado_os2l["conexiones"] = len(self._conexiones_os2l)
            for n in self.consola._ejecutores_de.pop(origen, ()):     # se cortó con un flash apretado
                self.consola.ejecutores.soltar(n)
            escritor.close()
            registro.info("OS2L: se desconectó %s", quien[0])
            await self.difundir_info()

    def evento_os2l(self, evento: dict, origen, escritor=None) -> None:
        if evento.get("evt") == "beat":
            self.golpe(evento)
            return
        acciones = os2l_a_acciones(evento, self.consola)
        self.estado_os2l["ultimo"] = " ".join(str(evento.get(k, "")) for k in ("evt", "name", "id", "state", "param")
                                              if k in evento)[:80]
        self.encolar(acciones, origen)
        # VirtualDJ prende la luz de su botón con el «feedback»
        if escritor is not None and evento.get("evt") == "btn" and acciones:
            try:
                escritor.write(os2l.feedback(str(evento.get("name", "")), str(evento.get("state")) != "off",
                                             str(evento.get("page", ""))))
            except (ConnectionError, OSError):
                pass

    def golpe(self, evento: dict) -> None:
        """Un golpe de VirtualDJ: BPM y fase exactos (sin micrófono)."""
        if not self.efectiva()["os2l_tempo"]:
            return
        r = self.consola.reproductor
        pos = evento.get("pos")
        try:
            pos = int(round(float(pos))) if pos is not None else None
        except (TypeError, ValueError):
            pos = None
        if not r.seguir_golpe(evento.get("bpm"), pos):
            return
        self.estado_os2l["bpm"] = r.bpm
        self.estado_os2l["golpe"] = time.monotonic()
        if r.bpm_auto:                       # manda VirtualDJ: el micrófono se apaga en la pantalla
            r.bpm_auto = False
            self.encolar([{"tipo": "tempo_modo", "auto": False}], OrigenRemoto("VirtualDJ", self))

    # ---------------------------------------------------------- despacho

    def encolar(self, mensajes: list, origen) -> None:
        """Los mensajes van a ``Consola.atender`` en orden; de los continuos (faders)
        se manda sólo el último valor si llegan muchos juntos."""
        for m in mensajes:
            if m.get("tipo") in self.CONTINUOS:
                clave = (m["tipo"], m.get("numero"), tuple(sorted(k for k in m if k != "tipo")))
            else:
                self._contador += 1
                clave = self._contador
            self._pendientes[clave] = (m, origen)
        if mensajes and self._hay_pendientes is not None:
            self._hay_pendientes.set()

    async def _despachar(self) -> None:
        while True:
            await self._hay_pendientes.wait()
            self._hay_pendientes.clear()
            lote, self._pendientes = self._pendientes, {}
            for m, origen in lote.values():
                try:
                    await self.consola.atender(m, origen)
                except Exception as exc:                 # noqa: BLE001 — un mensaje roto no frena al resto
                    self.ultimo_error = f"{origen.nombre}: {exc}"
                    registro.exception("control remoto: no se pudo atender %s", m)
            await asyncio.sleep(0.02)                    # como mucho 50 tandas por segundo

    # ---------------------------------------------------- pantalla «Remoto»

    def info(self) -> dict:
        cfg = self.efectiva()
        ips = ips_locales()
        http = self.puerto_http or 8765
        golpe = self.estado_os2l["golpe"]
        return {
            "tipo": "remoto",
            "config": self.config, "sesion": cfg, "guardable": self.ruta_config is not None,
            "red": self.red, "red_forzada": self.red_forzada, "error_red": self.error_red,
            "escuchando_red": bool(self._sitios_red) or self.red_forzada,
            "ips": ips, "puerto_http": http,
            "url_movil": f"http://{ips[0]}:{http}/movil" if ips else "",
            "url_local": f"http://localhost:{http}/movil",
            "os2l": {**{k: v for k, v in self.estado_os2l.items() if k != "golpe"},
                     "prendido": cfg["os2l"], "puerto": cfg["puerto_os2l"], "tempo": cfg["os2l_tempo"],
                     "golpe_hace": round(time.monotonic() - golpe, 1) if golpe else None},
            "osc": {**self.estado_osc, "prendido": cfg["osc"], "puerto": cfg["puerto_osc"]},
            "direcciones_osc": DIRECCIONES_OSC,
            "escenas": lista_escenas(self.consola.reproductor)[:60],
            "error": self.ultimo_error,
        }

    async def difundir_info(self) -> None:
        try:
            await self.consola.difundir(self.info())
        except Exception:                                # noqa: BLE001
            registro.exception("no se pudo avisar el estado del control remoto")

    async def atender(self, mensaje: dict, origen) -> None:
        tipo = mensaje.get("tipo")
        if tipo == "remoto_info":
            await origen.send_str(json.dumps(self.info()))
            return
        if tipo == "remoto_config":
            pedido = {k: mensaje[k] for k in CONFIG_REMOTO if k in mensaje}
            try:
                await self.aplicar({**self.config, **pedido})
            except (ValueError, OSError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": f"Control remoto: {exc}"}))
                return
            self.ultimo_error = ""
            await self.difundir_info()
