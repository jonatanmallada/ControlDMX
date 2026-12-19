"""
Servidor local: sirve la pantalla de la consola y la mantiene sincronizada por WebSocket.

Varias ventanas pueden estar abiertas a la vez (otra pantalla, una tablet en la red):
lo que se toca en una se ve en todas.
"""

import asyncio
import json
import logging
import math
import mimetypes
import tempfile
import time
import weakref
from pathlib import Path

from aiohttp import WSMsgType, web

from typing import Optional

from .biblioteca import ATRIBUTOS, RUTA_BIBLIOTECA, TIPOS, PerfilInvalido, cargar_biblioteca, leer_perfil
from .escenario import (EscenarioInvalido, aplicar_escenografia, escenografias_base, lugar_libre,
                        validar as validar_escenario)
import xml.etree.ElementTree as ET

from .cues import TIPOS_MENSAJE as MENSAJES_CUES, Cues
from .apuntar import apuntar
from .ejecutores import Ejecutores, info as info_ejecutores
from .importar import importar as importar_perfil
from .escenas import Reproductor, limpiar_paso
from .humo import Humo
from .luz import ATRIBUTOS_COLOR, curva, dmx_de_nivel, kelvin_a_rgb, mezclar, tramo_sin_efecto, visible
from .motor import NOMBRES_CAPA, Motor, contar_origenes, trama_reposo
from collections import deque
from .move_in_black import MoveInBlack
from .ritmo import AlRitmo
from . import servidor_ritmo
from . import servidor_linea
from . import grupos_escenas
from . import logos
from .linea import Lineas
from .patch import Equipo, Patch, PatchInvalido, guardar_json
from .protocolo import CANALES, UNIVERSOS
from . import puertos
from .catalogo import buscar_catalogo, traer_del_catalogo
from .grupos import guardar_grupo, ordenar, posiciones_x, validar_grupo
from . import montajes
from .escenario import ejemplo as escenario_ejemplo
from copy import deepcopy
from .salidas import Salida, normalizar_config

RUTA_WEB = Path(__file__).resolve().parent.parent / "web"
REFRESCO_PANTALLA = 1 / 25     # salida en vivo a las pantallas: 25 veces por segundo


def wifi_en_24(salida_netsh: str) -> bool:
    """True si «netsh wlan show interfaces» dice conectado y en la banda de 2,4 GHz."""
    campos = {}
    for linea in salida_netsh.splitlines():
        if ":" in linea:
            clave, _, valor = linea.partition(":")
            campos.setdefault(clave.strip().lower(), valor.strip().lower())
    estado = campos.get("estado") or campos.get("state") or ""
    banda = campos.get("banda") or campos.get("band") or ""
    return estado in ("conectado", "connected") and banda.replace(".", ",").startswith("2,4")


def _rotulo_nota(e: Equipo) -> str:
    """Dirección como la muestra el display de la luz (001); en otro universo, 2.001."""
    return f"{e.direccion:03d}" if e.universo == 1 else f"{e.universo}.{e.direccion:03d}"


class Consola:
    def __init__(self, motor: Motor, salida: Salida, patch: Patch, ruta_show=None, show: dict = None,
                 fabrica_salida=None, config: Optional[dict] = None, ruta_config: Optional[Path] = None):
        """``fabrica_salida(config) -> Salida`` permite cambiar la salida desde la pantalla
        (botón Conexión); ``ruta_config`` es donde se guarda lo elegido (None = no se guarda,
        p. ej. en las copias de prueba con --sin-salida)."""
        self.motor = motor
        self.salida = salida
        self.fabrica_salida = fabrica_salida
        self.config = normalizar_config(config)
        self.ruta_config = ruta_config
        self._cambiando_salida = asyncio.Lock()
        self.cierre = asyncio.Event()        # pedido de cerrar la consola (POST /cerrar)
        self.remoto = None                   # controldmx.remoto.Remoto: VirtualDJ, OSC y celular
        self.patch = patch
        self.ruta_show = ruta_show
        self.show = show or {"nombre": "Sin título", "version": 1}
        self.clientes: "weakref.WeakSet[web.WebSocketResponse]" = weakref.WeakSet()
        self._flashes_de: dict = {}      # pantalla → canales en flash que mantiene
        self.wifi_24 = False             # Wi-Fi conectado en 2,4 GHz (corta el Bluetooth)
        self.radios_bluetooth: list = []  # adaptadores Bluetooth activos (interno / externo)
        self.reproductor = Reproductor(lambda: self._resumen,
                                       montajes=lambda: (self.show.get("escenario") or {}).get("montajes", {}))
        guardado = self.show.get("escenas", {})
        self.reproductor.poner_propias(self.show.get("mis_escenas", []))
        try:
            self.reproductor.poner_cola(guardado.get("cola", []), guardado.get("bucle", True))
        except ValueError:
            pass                                   # una escena que ya no existe: cola vacía
        grupos_escenas.cargar(self, self.show)     # grupos de escenas (y cuál está en la cola)
        self.reproductor.bpm = float(guardado.get("bpm", 120))
        self.reproductor.velocidad = float(guardado.get("velocidad", 1.0))
        self.reproductor.fundido = float(guardado.get("fundido", 2.0))
        self.motor.capa = self.reproductor.calcular
        self.programador: dict = {}          # {numero de luz: {"atributo|celda": valor}}
        self._prog_canales: dict = {}
        self.motor.capa_programador = lambda: self._prog_canales
        self.ejecutores = Ejecutores(lambda: self._resumen,
                                     lambda: self.reproductor.golpe_en(time.monotonic()),
                                     montajes=lambda: (self.show.get("escenario") or {}).get("montajes", {}),
                                     posiciones=lambda: posiciones_x(self.show.get("escenario") or {}))
        self.ejecutores.cargar(self.show.get("ejecutores", []))
        self.motor.capa_ejecutores = self.ejecutores.aplicar
        self._ejecutores_de: dict = {}       # pantalla → ejecutores en flash que mantiene
        self.cues = Cues(self.reproductor, self.ejecutores)     # lista de cues con GO (cues.py)
        self.cues.cargar(self.show.get("cues"))
        # línea de tiempo con una canción (linea.py): dispara cues, escenas, ejecutores…
        self.lineas = Lineas(self.reproductor, self.ejecutores, self.cues, self.motor)
        self.lineas.cargar(self.show.get("lineas"))
        self._ultima_version = None          # (hora, archivo) de la última versión guardada
        self.reproductor.vista_previa = self.vista_previa
        # «Al ritmo», humo y Move in Black (servidor_ritmo.py): capa de escena con
        # pre-posicionado y post-procesos del motor (latigazo → Move in Black → humo)
        self.ritmo = AlRitmo(self.reproductor, lambda: self._resumen)
        self.humo = Humo(lambda: self._resumen)
        self.mib = MoveInBlack(lambda: self._resumen)
        servidor_ritmo.cargar(self, self.show)
        self.motor.capa = lambda: self.mib.preposicionar(self.reproductor.calcular(), self.reproductor)
        self.motor.posprocesos = [self.ritmo.aplicar, self.mib.aplicar, self.humo.aplicar]
        self.motor.nombres_posprocesos = ["ritmo", "move_in_black", "humo"]
        # Quién prendió cada escena (pedido 2026-12-18: «se quedan prendidas sin nada que las
        # habilite»): últimos cambios en memoria (panel «¿Qué está prendido?») y en
        # registros\escenas.log. El reproductor avisa desde cualquier hilo.
        self._quien_de: dict = {}            # pantalla → «pantalla» / «celular (IP)»
        self.cambios_escena: deque = deque(maxlen=40)
        self.reproductor.al_cambiar = self._anotar_escena
        self._actualizar_patch()

    # ------------------------------------------------------- qué está prendido

    def _anotar_escena(self, evento: str, nombre: Optional[str], quien: str) -> None:
        textos = {"escena": f"«{nombre}» — la puso: {quien}",
                  "detener": f"Se quitó «{nombre}» — {quien}",
                  "cola": f"Cola de escenas arrancada — {quien}",
                  "cola_detenida": f"Cola de escenas parada — {quien}"}
        texto = textos.get(evento, f"{evento} {nombre or ''} — {quien}")
        self.cambios_escena.append({"hora": time.strftime("%H:%M:%S"), "evento": evento,
                                    "escena": nombre, "quien": quien, "texto": texto})
        logging.getLogger("controldmx.escenas").info("%s", texto)

    def _ultimo_cambio_de(self, nombre: Optional[str]) -> Optional[dict]:
        for c in reversed(self.cambios_escena):
            if c["evento"] == "escena" and c["escena"] == nombre:
                return c
        return None

    def que_esta_prendido(self) -> dict:
        """Todo lo que está dando luz además de nada: escena (y quién la maneja), Canales,
        Programador, Ejecutores, Flash, Prueba, Línea, humo, blackout… con cuántos canales
        encendidos da cada capa en la salida y si se puede liberar. Para el indicador de
        la barra y el panel «¿Qué está prendido?»."""
        m, r = self.motor, self.reproductor
        origen: list = []
        valores = m.salidas(origen)
        cuenta = contar_origenes(origen, valores)
        luces_de = {}                       # capa → luces (números) que toca
        for e in self._resumen:
            for g in range(e["inicio"], e["inicio"] + e["cantidad"]):
                o = origen[g - 1] if g - 1 < len(origen) else None
                if o and valores[g - 1]:
                    luces_de.setdefault(o, set()).add(e["numero"])
        fuentes = []

        def agregar(clave, nombre, detalle="", liberar=None, capa=None, aviso=False):
            capa = capa or clave
            fuentes.append({"clave": clave, "nombre": nombre, "detalle": detalle,
                            "canales": cuenta.get(capa, 0), "luces": len(luces_de.get(capa, ())),
                            "liberar": liberar, "aviso": aviso})

        if r.activa is not None:
            nombre = r.activa.nombre
            maneja = []
            if r.cola_activa and r.cola:
                maneja.append((f"el grupo «{r.grupo}»" if r.grupo else "la cola de escenas")
                              + (" en bucle" if r.bucle else ""))
            if self.ritmo.activo:
                maneja.append("«Al ritmo»")
            if self.lineas.sonando:
                maneja.append(f"la línea «{self.lineas.sonando}»")
            cambio = self._ultimo_cambio_de(nombre)
            detalle = (f"La maneja {' y '.join(maneja)}. " if maneja else "") + (
                f"La puso: {cambio['quien']}, {cambio['hora']}" if cambio else "")
            agregar("escena", f"Escena «{nombre}»", detalle.strip(), "Detener")
        elif r.cola_activa and r.cola:
            agregar("escena", "Cola de escenas andando", "", "Detener")
        if self.lineas.sonando:
            agregar("linea", f"Línea «{self.lineas.sonando}» sonando",
                    "Dispara escenas, ejecutores y flashes mientras suena la canción", "Parar")
        n = m.faders_arriba()
        if n:
            agregar("canales", "Canales (faders arriba)", f"{n} fader{'es' if n != 1 else ''} arriba de 0", "Bajar a 0")
        if self.programador:
            agregar("programador", "Programador",
                    f"{len(self.programador)} {'luz cargada' if len(self.programador) == 1 else 'luces cargadas'} (lo que tocaste por luz, asistentes de Biblioteca, «Un solo punto»)",
                    "Soltar")
        activos = [e for e in self.ejecutores.lista if e.activo]
        if activos:
            agregar("ejecutores", "Ejecutores prendidos",
                    ", ".join(f"{e.numero}{' ' + e.nombre if e.nombre else ''}" for e in activos), "Apagar")
        flashes = m.flashes()
        if flashes:
            agregar("flash", "Flash apretado", f"{len(flashes)} canal{'es' if len(flashes) != 1 else ''} a fondo", "Soltar")
        if m.prueba_activa:
            agregar("prueba", "Prueba de velocidad", "Fundido continuo en los canales 1–16", "Parar")
        humo = self.humo.estado()
        if humo["saliendo"] or humo["temporizador"]:
            agregar("humo", "Humo", "temporizador prendido" if humo["temporizador"] else "botón apretado", "Apagar")
        if cuenta.get("ritmo"):
            agregar("ritmo", "Al ritmo (latigazos)", "Destellos al golpe sobre la escena", None)
        if m.blackout:
            agregar("blackout", "Blackout prendido", "Todo apagado (salvo láseres que no se apagan por DMX)",
                    "Quitar", aviso=True)
        if cuenta.get("reposo"):
            agregar("reposo", "Láser sin apagado por DMX",
                    "Sin escena queda con el haz al mínimo: para apagarlo, cortale la corriente", None, aviso=True)
        s = self.salida.estado()
        if s.get("tasa") and not s.get("conectada"):
            agregar("interfaz", "La interfaz no está conectada",
                    "Las luces quedan con lo último que recibieron hasta que vuelva el enlace", None, aviso=True)
        fuera_de_escena = [f for f in fuentes if f["clave"] not in ("escena", "reposo", "interfaz", "blackout")]
        return {"tipo": "prendido", "fuentes": fuentes, "fuera_de_escena": len(fuera_de_escena),
                "canales_encendidos": sum(1 for v in valores if v),
                "cambios": list(self.cambios_escena)[-15:][::-1]}

    def liberar(self, clave: str) -> None:
        """Suelta una fuente del panel «¿Qué está prendido?» (nada se guarda en el show).
        «todo» = todo lo que está encima de la escena: la escena activa queda."""
        m = self.motor
        claves = ("canales", "programador", "ejecutores", "flash", "prueba", "humo") if clave == "todo" else (clave,)
        for c in claves:
            if c == "canales":
                m.todo_a_cero()
            elif c == "programador":
                self.prog_limpiar()
            elif c == "ejecutores":
                for e in self.ejecutores.lista:
                    e.activo = False
                self._ejecutores_de.clear()
            elif c == "flash":
                m.soltar_flashes()
                self._flashes_de.clear()
            elif c == "prueba":
                m.detener_prueba()
            elif c == "humo":
                self.humo.apagar()
            elif c == "blackout":
                m.poner_blackout(False)
            elif c == "linea":
                self.lineas.parar()
            elif c == "escena":
                self.reproductor.detener_cola()
                self.ritmo.configurar(activo=False)
                self.reproductor.detener()
            else:
                raise ValueError(f"no se puede liberar «{clave}»")

    def origenes(self, universo: int) -> dict:
        """Qué capa da el valor final de cada canal del universo (para el Monitor)."""
        if not 1 <= universo <= UNIVERSOS:
            raise ValueError(f"el universo va de 1 a {UNIVERSOS}")
        origen: list = []
        self.motor.salidas(origen)
        desde = (universo - 1) * CANALES
        return {"tipo": "origen", "universo": universo, "origen": origen[desde:desde + CANALES],
                "nombres": NOMBRES_CAPA}

    # ------------------------------------------------------------ programador

    def _calcular_programador(self) -> None:
        """Traduce lo que hay en el programador (por luz y función) a canales DMX."""
        canales = {}
        for e in self._resumen:
            valores = self.programador.get(e["numero"])
            if not valores:
                continue
            # dimmer virtual: una luz sin canal de intensidad (PAR RGB de 3 canales, barras)
            # guarda igual la intensidad pedida y se la aplica a los colores
            virtual = None
            if "intensidad|*" in valores and not any(c["atributo"] == "intensidad" for c in e["canales"]):
                virtual = curva(valores["intensidad|*"] / 255, e.get("fisico"))
            for i, c in enumerate(e["canales"]):
                clave = f'{c["atributo"]}|{c.get("celda", "")}'
                v = valores.get(clave, valores.get(f'{c["atributo"]}|*'))
                if v is not None:
                    if virtual is not None and c["atributo"] in ATRIBUTOS_COLOR:
                        v = round(v * virtual)
                    canales[e["inicio"] + i] = max(0, min(255, int(v)))
        self._prog_canales = canales

    def _equipos(self, numeros) -> list:
        pedidos = {int(n) for n in numeros}
        return [e for e in self._resumen if e["numero"] in pedidos]

    def prog_poner(self, numeros, atributo: str, valor: float, celda: str = "*") -> None:
        for e in self._equipos(numeros):
            tiene = any(c["atributo"] == atributo for c in e["canales"])
            # sin canal de intensidad pero con colores: queda como dimmer virtual
            virtual = atributo == "intensidad" and not tiene and any(
                c["atributo"] in ATRIBUTOS_COLOR for c in e["canales"])
            if tiene or virtual:
                valores = self.programador.setdefault(e["numero"], {})
                if virtual and not any(k.split("|")[0] in ATRIBUTOS_COLOR for k in valores):
                    # todavía sin color en el programador: se toma el que está dando la luz
                    # (sin dimmer virtual previo), así bajar la intensidad no la cambia de color
                    salida = self.motor.salida()
                    for i, c in enumerate(e["canales"]):
                        if c["atributo"] in ATRIBUTOS_COLOR and e["inicio"] - 1 + i < len(salida):
                            valores[f'{c["atributo"]}|{c.get("celda", "") or "*"}'] = salida[e["inicio"] - 1 + i]
                fino = f"{atributo}_fino" if atributo in ("posicion.pan", "posicion.tilt") else None
                if celda == "*":                   # para toda la luz: borra lo puesto por celda (p. ej. «Un solo punto»)
                    for clave in [k for k in valores if k.startswith(f"{atributo}|")
                                  or (fino and k.startswith(f"{fino}|"))]:
                        del valores[clave]
                if fino and any(c["atributo"] == fino and (celda == "*" or c.get("celda", "") == celda)
                                for c in e["canales"]):
                    # pan/tilt con canal fino (16 bits): los decimales del pad van al fino
                    v = max(0.0, min(255.0, float(valor)))
                    grueso = int(math.floor(v))
                    valores[f"{atributo}|{celda}"] = grueso
                    valores[f"{fino}|{celda}"] = int(round((v - grueso) * 255))
                else:
                    valores[f"{atributo}|{celda}"] = int(round(valor))
        self._calcular_programador()

    def prog_nivel(self, numeros, nivel: float) -> None:
        """Barra de Intensidad del programador (nivel 0..1). En un dimmer real se manda
        con la curva del perfil (fisico.curva_dimmer), igual que las escenas; en el dimmer
        virtual se guarda el nivel y la curva se aplica al escalar los colores. Lo que
        queda en el programador es siempre el valor DMX: escenas, paletas y looks
        grabados antes no cambian."""
        nivel = max(0.0, min(1.0, float(nivel)))
        for e in self._equipos(numeros):
            real = any(c["atributo"] == "intensidad" for c in e["canales"])
            valor = dmx_de_nivel(nivel, e.get("fisico")) if real else nivel * 255
            self.prog_poner([e["numero"]], "intensidad", valor)

    def prog_restaurar(self, luces: dict) -> None:
        """Deja el programador de esas luces como estaba (los asistentes de Biblioteca
        sacan una foto al empezar): {numero: {"atributo|celda": valor} o None}."""
        for n, valores in (luces or {}).items():
            n = int(n)
            if not valores:
                self.programador.pop(n, None)
                continue
            limpio = {}
            for clave, v in dict(valores).items():
                atributo = str(clave).split("|")[0]
                if "|" in str(clave) and atributo in ATRIBUTOS:
                    limpio[str(clave)] = max(0, min(255, int(v)))
            self.programador[n] = limpio
        self.programador = {n: v for n, v in self.programador.items()
                            if any(e["numero"] == n for e in self._resumen)}
        self._calcular_programador()

    def prog_apuntar(self, numeros, x: float, y: float, z: float) -> dict:
        """«Un solo punto»: pan/tilt de las cabezas elegidas hacia (x, y, z).
        Devuelve {"avisos": [...], "errores": {numero: {celda: metros}}}."""
        r = apuntar(self._resumen, self.show.get("escenario") or {}, numeros, (float(x), float(y), float(z)))
        for n, v in r["valores"].items():
            valores = self.programador.setdefault(n, {})
            for atributo in ("posicion.pan", "posicion.tilt", "posicion.pan_fino", "posicion.tilt_fino"):
                for clave in [k for k in valores if k.startswith(f"{atributo}|")]:
                    del valores[clave]
            valores.update(v)
        self._calcular_programador()
        return {"avisos": r["avisos"], "errores": r["errores"]}

    def prog_color(self, numeros, r: int, g: int, b: int, uv: int = 0, kelvin: Optional[float] = None) -> None:
        """Color para las luces elegidas, con la mezcla central (luz.py): la parte blanca al
        LED blanco, los cálidos con ámbar, UV aparte (simulado con violeta si la luz no tiene)
        y la ganancia de su perfil. Con «kelvin» se pide un blanco de esa temperatura.
        Si la luz tiene intensidad y todavía no se tocó, se lleva a fondo para que se vea."""
        rgb = kelvin_a_rgb(kelvin) if kelvin else tuple(max(0, min(255, int(x))) / 255 for x in (r, g, b))
        for e in self._equipos(numeros):
            atributos = {c["atributo"] for c in e["canales"]}
            valores = self.programador.setdefault(e["numero"], {})
            for atr, v in mezclar(rgb, atributos, e.get("fisico"), max(0, min(255, int(uv))) / 255).items():
                for clave in [k for k in valores if k.startswith(f"{atr}|")]:
                    del valores[clave]                # color para toda la luz (también las celdas)
                valores[f"{atr}|*"] = int(round(v * 255))
            if "intensidad" in atributos and "intensidad|*" not in valores:
                valores["intensidad|*"] = 255
            # que la luz obedezca: programa interno / macro en «ninguno»
            for i, c in enumerate(e["canales"]):
                if c["atributo"] in ("efecto.programa", "color.macro") and f'{c["atributo"]}|*' not in valores:
                    valores[f'{c["atributo"]}|*'] = tramo_sin_efecto(e["rangos"][i] if i < len(e["rangos"]) else [])
        self._calcular_programador()

    def prog_limpiar(self, numeros=None) -> None:
        if numeros is None:
            self.programador.clear()
        else:
            for n in numeros:
                self.programador.pop(int(n), None)
        self._calcular_programador()

    def _actualizar_patch(self) -> None:
        """Recalcula lo que depende del patch: resumen para escenas y máscara del gran master."""
        self._resumen = self.patch.resumen()
        self.programador = {n: v for n, v in getattr(self, "programador", {}).items()
                            if any(e["numero"] == n for e in self._resumen)}
        self._calcular_programador()
        mascara = set()
        for e in self._resumen:
            for i, c in enumerate(e["canales"]):
                if c["atributo"] == "intensidad" or (c["atributo"].startswith("color.")
                                                     and c["atributo"] not in ("color.macro", "color.rueda")):
                    mascara.add(e["inicio"] - 1 + i)
        self.motor.mascara_master = frozenset(mascara) if mascara else None
        # reposo: lo que sale sin escena y al cerrar (láser que no se apaga: haz al mínimo)
        self._reposo = trama_reposo(self._resumen)
        self.motor.reposo = lambda: self._reposo

    # --------------------------------------------------------------- conexión

    def info_conexion(self) -> dict:
        """Puertos de la PC, a qué equipo pertenece cada uno y qué está elegido."""
        fichas = puertos.listar()
        interfaz = next((v for v in puertos.vinculados() if v["interfaz"]), None)
        return {"tipo": "conexion", "puertos": fichas, "config": self.config, "universos": UNIVERSOS,
                "puerto_interfaz": puertos.puerto_de_la_interfaz(fichas),
                "interfaz_vinculada": interfaz["nombre"] if interfaz else "",
                "se_puede_cambiar": self.fabrica_salida is not None,
                "radios": puertos.radios_bluetooth(),
                "salida": self.salida.estado()}

    async def cambiar_salida(self, pedido: dict) -> None:
        """Cierra la salida actual (apaga y desconecta) y abre la que se eligió."""
        if self.fabrica_salida is None:
            raise ValueError("esta consola no permite cambiar la salida desde la pantalla")
        nueva_config = normalizar_config({**self.config, **pedido})
        bucle = asyncio.get_running_loop()
        async with self._cambiando_salida:
            nueva = self.fabrica_salida(nueva_config)        # puede fallar (p. ej. sin USB): no se toca nada
            anterior = self.salida
            await bucle.run_in_executor(None, anterior.cerrar)
            self.salida = nueva
            await bucle.run_in_executor(None, nueva.iniciar)
            self.config = nueva_config
            logging.getLogger("controldmx.enlace").info("salida elegida en la pantalla: %s", nueva_config)
            self.guardar_config()

    def guardar_config(self) -> None:
        """Guarda la salida en config.json sin perder las otras claves (p. ej. «remoto»)."""
        if self.ruta_config is None:
            return
        try:
            previo = json.loads(self.ruta_config.read_text(encoding="utf-8")) if self.ruta_config.exists() else {}
        except (ValueError, OSError):
            previo = {}
        guardar_json(self.ruta_config, {**(previo if isinstance(previo, dict) else {}), **self.config})

    def _guardar_escenas(self) -> None:
        r = self.reproductor
        self.show["escenas"] = {"cola": r.cola, "bucle": r.bucle, "bpm": r.bpm,
                                "velocidad": r.velocidad, "fundido": r.fundido, "grupo": r.grupo}
        self.show["grupos_escenas"] = grupos_escenas.a_lista(r)
        self.guardar_show()

    # ----------------------------------------------------------------- mensajes

    def estado_completo(self) -> dict:
        m = self.motor
        # «faders» trae los 8 universos (4096, canal global): los primeros 512 son el universo 1
        return {"tipo": "estado", "canales": CANALES, "universos": UNIVERSOS,
                "universos_usados": self.patch.universos_usados(), "faders": list(m.faders_todos()),
                "gran_master": m.gran_master, "blackout": m.blackout,
                "prueba": m.prueba_activa, "salida": self.salida.estado(),
                "show": self.show.get("nombre", ""), "patch": self.patch.resumen(),
                "escenario": self.show.get("escenario"), "escenas": self.reproductor.estado(),
                "wifi_24": self.wifi_24, "biblioteca": self.biblioteca(), "programador": self.programador,
                "ejecutores": self.ejecutores.estado(), "ejecutores_info": info_ejecutores(),
                "midi": self.show.get("midi", {"mapa": [], "plantilla": ""}),
                "paletas": self.show.get("paletas", []),
                "grupos": self.show.get("grupos", []),
                "cues": self.cues.estado(),
                "lineas": self.lineas.estado(),
                # luces de izquierda a derecha en el escenario (mitades, pares/impares, espejo)
                "orden_escenario": ordenar([e.numero for e in self.patch.equipos if e.perfil],
                                           posiciones_x(self.show.get("escenario") or {})),
                "escenografias": {"base": list(escenografias_base()),
                                  "guardadas": list(self.show.get("escenografias", {}))},
                "atributos": sorted(ATRIBUTOS), "tipos": sorted(TIPOS),
                "montajes": montajes.lista(self.show, self.patch.a_dict()),
                "ritmo": servidor_ritmo.estado(self)}

    def guardar_mapeo(self, numero: int, clave: str, perfil: dict, modo: str) -> None:
        """Guarda un perfil armado con el asistente de mapeo y lo asigna al equipo.
        Primero se valida en un archivo temporal: un perfil roto nunca llega a la biblioteca."""
        partes = clave.split("/")
        if len(partes) != 2 or not all(p and p.replace("-", "").isalnum() for p in partes):
            raise ValueError("la clave tiene que ser «fabricante/modelo» en minúsculas, sin espacios")
        with tempfile.TemporaryDirectory() as tmp:
            prueba = Path(tmp) / "perfil.json"
            prueba.write_text(json.dumps(perfil, ensure_ascii=False), encoding="utf-8")
            leer_perfil(prueba, clave).modo(modo)        # valida perfil y modo
        guardar_json(RUTA_BIBLIOTECA / partes[0] / f"{partes[1]}.json", perfil)
        self.patch.perfiles = cargar_biblioteca()
        self.patch.cambiar(numero, perfil=clave, modo=modo, reservado_canales=0,
                           nota=f"Modo {modo}, dirección {_rotulo_nota(self.patch.equipo(numero))}")
        self._actualizar_patch()
        self.guardar_show()

    # ------------------------------------------------- biblioteca y patch editables

    def biblioteca(self) -> list:
        """Resumen de los tipos de luz para las pantallas (agregar luz, editor)."""
        return [{"clave": clave, "fabricante": p.fabricante, "modelo": p.modelo, "tipo": p.tipo,
                 "modos": [{"nombre": m.nombre, "cantidad": m.cantidad} for m in p.modos],
                 "en_uso": any(e.perfil == clave for e in self.patch.equipos)}
                for clave, p in sorted(self.patch.perfiles.items())]

    def leer_perfil_crudo(self, clave: str) -> dict:
        ruta = self._ruta_perfil(clave)
        return json.loads(ruta.read_text(encoding="utf-8"))

    @staticmethod
    def _ruta_perfil(clave: str) -> Path:
        partes = str(clave).split("/")
        if len(partes) != 2 or not all(p and p.replace("-", "").isalnum() and p == p.lower() for p in partes):
            raise ValueError("la clave tiene que ser «fabricante/modelo» en minúsculas, sin espacios")
        return RUTA_BIBLIOTECA / partes[0] / f"{partes[1]}.json"

    def guardar_perfil(self, clave: str, perfil: dict) -> None:
        """Crea o modifica un tipo de luz. Se valida el perfil y que el patch siga
        siendo válido con los canales nuevos (si no, no se guarda nada)."""
        ruta = self._ruta_perfil(clave)
        with tempfile.TemporaryDirectory() as tmp:
            prueba = Path(tmp) / "perfil.json"
            prueba.write_text(json.dumps(perfil, ensure_ascii=False), encoding="utf-8")
            nuevo = leer_perfil(prueba, clave)
        perfiles = {**self.patch.perfiles, clave: nuevo}
        try:
            Patch.desde_dict(perfiles, self.patch.a_dict())
        except (PatchInvalido, KeyError) as exc:
            msg = exc.args[0] if exc.args else str(exc)
            raise PatchInvalido(f"con estos cambios el patch no cierra: {msg}. "
                                "Mové la dirección de la luz que choca o cambiá su modo primero") from None
        guardar_json(ruta, perfil)
        self.patch.perfiles = cargar_biblioteca()
        self._actualizar_patch()
        self.guardar_show()

    def agregar_equipo(self, nombre: str, perfil: str, modo: str, direccion: Optional[int],
                       universo: Optional[int] = None) -> int:
        """Sin dirección se busca lugar: en el universo pedido o, si no se pide, en el
        primero que tenga (1, 2, …)."""
        if perfil not in self.patch.perfiles:
            raise ValueError(f"no existe el tipo de luz «{perfil}»")
        cantidad = self.patch.perfiles[perfil].modo(modo).cantidad
        universo = int(universo) if universo else None
        if not direccion:
            lugar = self.patch.lugar_libre(cantidad, universo)
            if lugar is None:
                raise PatchInvalido("no quedan canales libres para esa luz")
            universo, direccion = lugar
        universo = universo or 1
        numero = max((e.numero for e in self.patch.equipos), default=0) + 1
        nuevo = Equipo(numero, nombre.strip()[:40] or f"Luz {numero}", perfil, modo, int(direccion),
                       universo=universo)
        nuevo.nota = f"Modo {modo}, dirección {_rotulo_nota(nuevo)}"
        self.patch.agregar(nuevo)
        esc = self.show.setdefault("escenario", {})
        libre = lugar_libre(esc)
        if libre:
            esc.setdefault("montajes", {})[str(numero)] = {**libre, "giro": 0, "inclinacion": 0}
            self.show["escenario"] = validar_escenario(esc)
        self._actualizar_patch()
        self.guardar_show()
        return numero

    def quitar_equipo(self, numero: int) -> None:
        self.patch.quitar(numero)
        self.show.get("escenario", {}).get("montajes", {}).pop(str(numero), None)
        self._actualizar_patch()
        self.guardar_show()

    def guardar_show(self, version: bool = True) -> None:
        """Guarda el show y una copia en shows\\versiones\\<show>\\ para poder deshacer.
        Los cambios seguidos (menos de 3 s entre uno y otro) van a la misma versión."""
        if self.ruta_show is None:
            return
        datos = {**self.show, "patch": self.patch.a_dict()}
        guardar_json(self.ruta_show, datos)
        if not version:
            return
        carpeta = self._carpeta_versiones()
        ahora = time.time()
        if self._ultima_version and ahora - self._ultima_version[0] < 3:
            ruta = self._ultima_version[1]
        else:
            # con milisegundos: así el orden alfabético es el orden en el tiempo
            base = time.strftime("%Y%m%d-%H%M%S", time.localtime(ahora))
            ms = int(ahora * 1000) % 1000
            ruta = carpeta / f"{base}-{ms:03d}.json"
            while ruta.exists():
                ms += 1
                ruta = carpeta / f"{base}-{ms:03d}.json"
        guardar_json(ruta, datos)
        self._ultima_version = (ahora, ruta)
        for vieja in sorted(carpeta.glob("*.json"))[:-100]:      # se guardan las últimas 100
            vieja.unlink(missing_ok=True)

    def _carpeta_versiones(self) -> Path:
        carpeta = self.ruta_show.parent / "versiones" / self.ruta_show.stem
        carpeta.mkdir(parents=True, exist_ok=True)
        return carpeta

    def versiones(self) -> list:
        if self.ruta_show is None:
            return []
        lista = sorted(self._carpeta_versiones().glob("*.json"), reverse=True)
        return [{"archivo": r.name, "fecha": time.strftime("%d/%m %H:%M:%S", time.localtime(r.stat().st_mtime))}
                for r in lista[:100]]

    def restaurar(self, archivo: str) -> None:
        """Vuelve el show a una versión guardada (patch, escenario, escenas, ejecutores, MIDI…)."""
        ruta = self._carpeta_versiones() / Path(archivo).name
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        patch = Patch.desde_dict(self.patch.perfiles, datos.pop("patch", []))
        if "escenario" in datos:
            datos["escenario"] = validar_escenario(datos["escenario"])
        self.patch, self.show = patch, datos
        r = self.reproductor
        r.poner_propias(datos.get("mis_escenas", []))
        guardado = datos.get("escenas", {})
        try:
            r.poner_cola(guardado.get("cola", []), guardado.get("bucle", True))
        except ValueError:
            r.poner_cola([], True)
        grupos_escenas.cargar(self, datos)
        self.ejecutores.lista = [type(e)(e.numero) for e in self.ejecutores.lista]
        self.ejecutores.cargar(datos.get("ejecutores", []))
        servidor_ritmo.cargar(self, datos)
        self.cues.cargar(datos.get("cues"))
        self.lineas.cargar(datos.get("lineas"))
        self._actualizar_patch()
        self._ultima_version = None
        self.guardar_show()                      # la restauración queda como versión nueva (se puede rehacer)

    def deshacer(self) -> None:
        lista = self.versiones()
        if len(lista) < 2:
            raise ValueError("no hay nada para deshacer")
        self.restaurar(lista[1]["archivo"])

    # ------------------------------------------------------ montajes por salón

    def _show_al_dia(self) -> dict:
        """Copia del show con lo que vive en memoria (escenas propias, ejecutores, Move in Black)."""
        return {**deepcopy(self.show), "mis_escenas": deepcopy(self.reproductor.propias_a_dict()),
                "ejecutores": self.ejecutores.a_lista(), "move_in_black": self.mib.a_dict()}

    def montaje_capturar(self) -> dict:
        return montajes.capturar(self._show_al_dia(), self.patch.a_dict())

    def montaje_guardar(self, nombre: str) -> str:
        nombre = montajes.guardar(self.show, nombre, self.montaje_capturar())
        self.show["montaje_actual"] = nombre
        self.guardar_show()
        return nombre

    def _patch_de(self, montaje: dict) -> Patch:
        try:
            return Patch.desde_dict(self.patch.perfiles, montaje.get("patch", []))
        except (PatchInvalido, KeyError, TypeError) as exc:
            raise montajes.MontajeInvalido(f"el patch del montaje no se puede usar: "
                                           f"{exc.args[0] if exc.args else exc}") from None

    def montaje_propuesta(self, nombre: str) -> dict:
        """Correspondencia propuesta entre las luces de ahora y las del montaje a cargar."""
        m = montajes.obtener(self.show, nombre)
        nuevas_res = self._patch_de(m).resumen()
        viejas = montajes.fichas(self._resumen, self.show.get("escenario"), self.show.get("grupos", []))
        nuevas = montajes.fichas(nuevas_res, validar_escenario(m.get("escenario") or escenario_ejemplo()),
                                 m.get("grupos", []))
        usos = montajes.usos(self._show_al_dia(), self._resumen)
        for v in viejas:
            v["usos"] = usos.get(v["numero"], 0)
        return {"tipo": "montaje_propuesta", "nombre": nombre, "viejas": viejas, "nuevas": nuevas,
                "propuesta": montajes.proponer(viejas, nuevas)}

    def montaje_cargar(self, nombre: str, correspondencia: Optional[dict] = None, adaptar: bool = True) -> list:
        """Carga el montaje (luces y 3D) y adapta el show a las luces nuevas. Antes guarda un
        respaldo del montaje actual. Devuelve avisos para mostrar."""
        m = deepcopy(montajes.obtener(self.show, nombre))
        nuevo_patch = self._patch_de(m)
        escenario = validar_escenario(m.get("escenario") or escenario_ejemplo())
        nuevas_res = nuevo_patch.resumen()
        if correspondencia is None:
            correspondencia = {p["viejo"]: p["nuevo"] for p in self.montaje_propuesta(nombre)["propuesta"]}
        show = self._show_al_dia()
        montajes.guardar_respaldo(self.show, montajes.capturar(show, self.patch.a_dict()))
        avisos = []
        if adaptar:
            avisos = montajes.traducir_show(show, self._resumen, nuevas_res, correspondencia)
            corr = {int(k): (int(v) if v not in (None, "", 0) else None) for k, v in correspondencia.items()}
            excluir = {corr.get(int(n)) for n in show["move_in_black"].get("excluir", [])} - {None}
        else:
            excluir = set(show["move_in_black"].get("excluir", []))
        excluir |= set(m.get("move_in_black_excluir", []))
        numeros = {e.numero for e in nuevo_patch.equipos}
        # todo lo artístico del show queda; cambian luces, 3D y grupos
        self.show.update({k: show[k] for k in ("mis_escenas", "ejecutores") if k in show})
        if "paletas" in show:
            self.show["paletas"] = show["paletas"]
        else:
            self.show.pop("paletas", None)
        self.show["escenario"] = escenario
        self.show["grupos"] = [g for g in ({**g, "luces": [n for n in g.get("luces", []) if n in numeros]}
                                           for g in m.get("grupos", [])) if g["luces"]]
        self.show["montaje_actual"] = nombre
        self.patch = nuevo_patch
        r = self.reproductor
        sonando = r.activa.nombre if r.activa is not None and r.activa.nombre in r.propias else None
        cola, bucle, grupo = list(r.cola), r.bucle, r.grupo
        r.poner_propias(self.show.get("mis_escenas", []))
        if sonando in r.propias:                 # la escena propia que suena sigue, ya adaptada
            with r._candado:
                r.activa = r.propias[sonando]
        try:
            r.poner_cola(cola, bucle, grupo=grupo)
        except ValueError:
            r.poner_cola([], bucle)
        self.ejecutores.lista = [type(e)(e.numero) for e in self.ejecutores.lista]
        self.ejecutores.cargar(self.show.get("ejecutores", []))
        self.mib.configurar(excluir=sorted(n for n in excluir if n in numeros))
        self.show["move_in_black"] = self.mib.a_dict()
        self.programador.clear()
        self._actualizar_patch()
        self.guardar_show()
        return avisos

    # ------------------------------------------------------------- paletas

    GRUPOS_PALETA = {
        "color": lambda a: a.startswith("color."),
        "posicion": lambda a: a.startswith("posicion."),
        "haz": lambda a: a.startswith(("haz.", "obturador", "efecto.", "laser.")),
        "todo": lambda a: True,
    }

    def guardar_paleta(self, nombre: str, tipo: str, numeros) -> None:
        if tipo not in self.GRUPOS_PALETA:
            raise ValueError("tipo de paleta desconocido")
        filtro = self.GRUPOS_PALETA[tipo]
        valores = {}
        for n in numeros:
            prog = self.programador.get(int(n), {})
            sel = {k: v for k, v in prog.items() if filtro(k.split("|")[0])}
            if sel:
                valores[str(int(n))] = sel
        if not valores:
            raise ValueError("el programador no tiene valores de ese tipo para las luces elegidas")
        nombre = nombre.strip()[:30] or f"Paleta {len(self.show.get('paletas', [])) + 1}"
        paletas = [p for p in self.show.get("paletas", []) if p["nombre"] != nombre]
        paletas.append({"nombre": nombre, "tipo": tipo, "valores": valores})
        self.show["paletas"] = paletas
        self.guardar_show()

    def aplicar_paleta(self, nombre: str, numeros) -> None:
        """Aplica la paleta a las luces elegidas. Si una luz no está en la paleta, usa la de
        otra luz del mismo modelo que sí esté (así una paleta de un PAR sirve para todos)."""
        p = next((x for x in self.show.get("paletas", []) if x["nombre"] == nombre), None)
        if p is None:
            raise ValueError(f"no existe la paleta «{nombre}»")
        perfiles = {e["numero"]: (e["perfil"], e["modo"]) for e in self._resumen}
        for n in numeros:
            n = int(n)
            vals = p["valores"].get(str(n))
            if vals is None:
                vals = next((v for k, v in p["valores"].items() if perfiles.get(int(k)) == perfiles.get(n)), None)
            if vals:
                self.programador.setdefault(n, {}).update(vals)
        self._calcular_programador()

    # ------------------------------------------------ editor de escenas (ágil)

    def cargar_paso_en_programador(self, nombre: str, indice: int) -> None:
        """Pone en el programador todos los valores del paso (por luz y función) para retocarlo."""
        valores = self.reproductor.propia(nombre).pasos[indice]["valores"]
        for e in self._resumen:
            if not e["perfil"]:
                continue
            prog = self.programador.setdefault(e["numero"], {})
            for i, c in enumerate(e["canales"]):
                k = e["inicio"] - 1 + i
                prog[f'{c["atributo"]}|{c.get("celda", "") or "*"}'] = valores[k] if k < len(valores) else 0
        self._calcular_programador()

    def vista_previa(self, valores: list) -> list:
        """Color que muestra cada luz en un paso (para las tarjetas del editor)."""
        colores = []
        for e in self._resumen:
            if not e["perfil"]:
                continue
            v = {c["atributo"]: (valores[e["inicio"] - 1 + i] if e["inicio"] - 1 + i < len(valores) else 0)
                 for i, c in enumerate(e["canales"])
                 if not c.get("celda") or c["atributo"] not in {x["atributo"] for x in e["canales"] if not x.get("celda")}}
            dim = v.get("intensidad", 255) / 255
            # lo que se ve con todos los LED (blanco, ámbar, lima y UV incluidos; luz.visible)
            r, g, b = (min(255, x * 255) for x in visible(v, e.get("fisico")))
            if not any(a in ATRIBUTOS_COLOR for a in v):
                r = g = b = 255 if v.get("laser.modo", 0) >= 70 else 0
            colores.append("#%02x%02x%02x" % tuple(int(x * dim) for x in (r, g, b)))
        return colores

    async def difundir(self, mensaje: dict, excepto=None) -> None:
        """Manda a todas las pantallas a la vez. Una pantalla lenta (pestaña dormida,
        tablet sin señal) nunca frena a las demás: si no recibe en 1 s, se la cierra
        y se reconecta sola."""
        texto = json.dumps(mensaje)

        async def a_una(ws):
            try:
                await asyncio.wait_for(ws.send_str(texto), timeout=1.0)
            except Exception:
                self.clientes.discard(ws)
                try:
                    await asyncio.wait_for(ws.close(), timeout=1.0)
                except Exception:
                    pass

        await asyncio.gather(*(a_una(ws) for ws in list(self.clientes)
                               if ws is not excepto and not ws.closed))

    async def atender(self, mensaje: dict, origen) -> None:
        m = self.motor
        tipo = mensaje.get("tipo")
        # quién lo pide (para el registro de escenas): «pantalla», «celular (IP)», «OSC»,
        # «VirtualDJ (IP)»; la pantalla marca lo que viene del controlador con via=«MIDI»
        base = self._quien_de.get(origen) if isinstance(origen, web.WebSocketResponse) else None
        base = base or getattr(origen, "nombre", None) or "pantalla"
        via = str(mensaje.get("via") or "")[:20]
        self.reproductor.quien = f"{via} ({base})" if via else base
        if tipo in ("prendido_pedir", "prendido_liberar", "origen_pedir"):
            try:
                if tipo == "origen_pedir":
                    await origen.send_str(json.dumps(self.origenes(int(mensaje.get("universo", 1)))))
                    return
                if tipo == "prendido_liberar":
                    self.liberar(str(mensaje.get("fuente", "")))
                    logging.getLogger("controldmx.escenas").info(
                        "liberado desde «¿Qué está prendido?»: %s — %s", mensaje.get("fuente"), self.reproductor.quien)
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            if tipo == "prendido_liberar":
                await self.difundir(self.estado_completo())
                await self.difundir({"tipo": "escenas", "escenas": self.reproductor.estado()})
                await self.difundir({"tipo": "ejecutores", "ejecutores": self.ejecutores.estado()})
                await self.difundir({"tipo": "programador", "programador": self.programador})
                await self.difundir(servidor_ritmo.estado(self))
                await self.difundir(self.que_esta_prendido())
            else:
                await origen.send_str(json.dumps(self.que_esta_prendido(), ensure_ascii=False))
            return
        if tipo in servidor_ritmo.MENSAJES:
            await servidor_ritmo.atender(self, mensaje, origen)
            return
        if tipo in grupos_escenas.MENSAJES:                    # grupos de escenas (grupos_escenas.py)
            await grupos_escenas.atender(self, mensaje, origen)
            return
        if tipo in servidor_linea.MENSAJES:                    # línea de tiempo (servidor_linea.py)
            await servidor_linea.atender(self, mensaje, origen)
            return
        if tipo in ("remoto_info", "remoto_config"):          # ventana Remoto (controldmx/remoto.py)
            if self.remoto is not None:
                await self.remoto.atender(mensaje, origen)
            return
        if tipo == "canal":
            # «universo» es opcional (1 si no viene): canal 1..512 de ese universo
            canal, universo = int(mensaje["canal"]), int(mensaje.get("universo", 1))
            m.poner_canal(canal, int(mensaje["valor"]), universo)
            await self.difundir({"tipo": "canal", "canal": canal, "universo": universo,
                                 "valor": m.canal(canal, universo)}, excepto=origen)
            return
        if tipo == "flash":
            canal, activo = int(mensaje["canal"]), bool(mensaje["activo"])
            universo = int(mensaje.get("universo", 1))
            m.poner_flash(canal, activo, universo)
            propios = self._flashes_de.setdefault(origen, set())
            (propios.add if activo else propios.discard)((canal, universo))
            return                       # se ve en la salida en vivo
        if tipo == "gran_master":
            m.poner_gran_master(int(mensaje["valor"]))
        elif tipo == "blackout":
            m.poner_blackout(bool(mensaje["valor"]))
        elif tipo == "todo_a_cero":
            m.todo_a_cero()
        elif tipo == "prueba":
            if mensaje.get("activa"):
                m.iniciar_prueba(int(mensaje.get("primero", 1)), int(mensaje.get("ultimo", 16)),
                                 float(mensaje.get("periodo", 2.0)))
            else:
                m.detener_prueba()
        elif tipo == "patch_cambiar":
            cambios = {k: mensaje[k] for k in ("nombre", "direccion", "universo") if k in mensaje}
            for k in ("direccion", "universo"):
                if k in cambios:
                    cambios[k] = int(cambios[k])
            try:
                self.patch.cambiar(int(mensaje["numero"]), **cambios)
            except PatchInvalido as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            self._actualizar_patch()
            self.guardar_show()
        elif tipo in ("escena_activar", "escena_detener", "tempo_tap", "escena_ajustes",
                      "cola_guardar", "cola_reproducir", "cola_detener", "cola_siguiente"):
            r = self.reproductor
            try:
                if tipo == "escena_activar":
                    r.detener_cola()
                    r.activar(str(mensaje["nombre"]))
                elif tipo == "escena_detener":
                    r.detener_cola()
                    self.ritmo.configurar(activo=False)
                    r.detener()
                elif tipo == "tempo_tap":
                    r.bpm_auto = False                  # el TAP manda: se apaga el automático
                    r.tocar_tempo()
                    self._guardar_escenas()
                elif tipo == "escena_ajustes":
                    if "bpm" in mensaje:
                        r.bpm = max(40.0, min(220.0, float(mensaje["bpm"])))
                    if "velocidad" in mensaje:
                        r.velocidad = max(0.25, min(4.0, float(mensaje["velocidad"])))
                    if "fundido" in mensaje:
                        r.fundido = max(0.0, min(20.0, float(mensaje["fundido"])))
                    self._guardar_escenas()
                elif tipo == "cola_guardar":
                    r.poner_cola(list(mensaje["cola"]), bool(mensaje.get("bucle", True)))
                    self._guardar_escenas()
                elif tipo == "cola_reproducir":
                    self.ritmo.configurar(activo=False)      # la cola manda: se apaga «Al ritmo»
                    r.reproducir_cola(int(mensaje.get("desde", 0)))
                elif tipo == "cola_detener":
                    r.detener_cola()
                elif tipo == "cola_siguiente":
                    r.siguiente()
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            await self.difundir({"tipo": "escenas", "escenas": r.estado()})
            return
        elif tipo in ("ejecutor_presionar", "ejecutor_soltar", "ejecutor_nivel", "ejecutor_config",
                      "ejecutor_capturar", "ejecutor_vaciar"):
            ej = self.ejecutores
            try:
                n = int(mensaje["numero"])
                if tipo == "ejecutor_presionar":
                    e = ej.presionar(n)
                    if e.tipo == "escena" and e.datos.get("nombre"):
                        self.reproductor.detener_cola()
                        self.reproductor.activar(e.datos["nombre"],
                                                 quien=f"ejecutor {n} ({self.reproductor.quien})")
                        e.activo = False
                        await self.difundir({"tipo": "escenas", "escenas": self.reproductor.estado()})
                    elif e.modo == "flash" and e.activo:
                        self._ejecutores_de.setdefault(origen, set()).add(n)
                elif tipo == "ejecutor_soltar":
                    ej.soltar(n)
                    self._ejecutores_de.get(origen, set()).discard(n)
                elif tipo == "ejecutor_nivel":
                    ej.configurar(n, nivel=int(mensaje["nivel"]))
                elif tipo == "ejecutor_config":
                    ej.configurar(n, nombre=mensaje.get("nombre"), tipo=mensaje.get("tipo_ejecutor"),
                                  modo=mensaje.get("modo"), datos=mensaje.get("datos"))
                elif tipo == "ejecutor_capturar":
                    canales = dict(self._prog_canales)
                    if mensaje.get("origen") == "salida" or not canales:
                        salida = m.salidas()
                        canales = {e["inicio"] + i: salida[e["inicio"] - 1 + i]
                                   for e in self._resumen if e["perfil"] for i in range(e["cantidad"])}
                    ej.configurar(n, tipo="look", datos={"canales": canales},
                                  nombre=mensaje.get("nombre") or ej.ejecutor(n).nombre or f"Look {n}")
                elif tipo == "ejecutor_vaciar":
                    ej.vaciar(n)
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
                return
            if tipo in ("ejecutor_config", "ejecutor_capturar", "ejecutor_vaciar", "ejecutor_nivel"):
                self.show["ejecutores"] = ej.a_lista()
                if tipo != "ejecutor_nivel":
                    self.guardar_show()
            # también a la ventana que lo mandó: el cambio puede venir del controlador MIDI
            await self.difundir({"tipo": "ejecutores", "ejecutores": ej.estado()})
            return
        elif tipo in MENSAJES_CUES:
            try:
                avisos, guardar = self.cues.atender(tipo, mensaje)
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
                return
            if guardar:
                self.show["cues"] = self.cues.a_dict()
                self.guardar_show()
                await self.difundir(servidor_linea.estado(self))    # la línea elige cues de estas listas
            await self._difundir_cues(avisos)
            return
        elif tipo in ("deshacer", "version_restaurar", "versiones_lista"):
            try:
                if tipo == "deshacer":
                    self.deshacer()
                elif tipo == "version_restaurar":
                    self.restaurar(str(mensaje["archivo"]))
            except (ValueError, KeyError, OSError, PatchInvalido, EscenarioInvalido) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
                return
            await origen.send_str(json.dumps({"tipo": "versiones", "lista": self.versiones()}))
            if tipo == "versiones_lista":
                return
            await self.difundir({"tipo": "escenas", "escenas": self.reproductor.estado()})
            await self.difundir({"tipo": "ejecutores", "ejecutores": self.ejecutores.estado()})
        elif tipo in ("paleta_guardar", "paleta_aplicar", "paleta_borrar"):
            try:
                if tipo == "paleta_guardar":
                    self.guardar_paleta(str(mensaje.get("nombre", "")), str(mensaje["tipo_paleta"]), mensaje["numeros"])
                elif tipo == "paleta_aplicar":
                    self.aplicar_paleta(str(mensaje["nombre"]), mensaje["numeros"])
                    await self.difundir({"tipo": "programador", "programador": self.programador})
                    return
                else:
                    self.show["paletas"] = [p for p in self.show.get("paletas", []) if p["nombre"] != mensaje["nombre"]]
                    self.guardar_show()
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
                return
            await self.difundir({"tipo": "paletas", "paletas": self.show.get("paletas", [])})
            return
        elif tipo == "catalogo_buscar":
            # catálogo local (herramientas/importar_catalogo.py): buscar por marca, modelo o función
            await origen.send_str(json.dumps(buscar_catalogo(str(mensaje.get("texto", "")),
                                                             str(mensaje.get("tipo_luz", "")))))
            return
        elif tipo == "catalogo_traer":
            try:
                perfil = traer_del_catalogo(str(mensaje["id"]))
            except (ValueError, OSError, KeyError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": f"No se pudo traer del catálogo: {exc}"}))
                return
            await origen.send_str(json.dumps({"tipo": "perfil_importado", "perfil": perfil}))
            return
        elif tipo == "perfil_importar":
            try:
                if mensaje.get("base64"):                  # .pff / .fxt de Freestyler (binario)
                    import base64
                    contenido = base64.b64decode(str(mensaje["base64"]))
                else:
                    contenido = str(mensaje["contenido"])
                perfil = importar_perfil(str(mensaje.get("archivo", "")), contenido)
            except (ValueError, KeyError, ET.ParseError, json.JSONDecodeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": f"No se pudo importar: {exc}"}))
                return
            await origen.send_str(json.dumps({"tipo": "perfil_importado", "perfil": perfil}))
            return
        elif tipo in ("propia_cargar_programador", "propia_duplicar"):
            try:
                e = self.reproductor.propia(mensaje["nombre"])
                i = int(mensaje["indice"])
                if not 0 <= i < len(e.pasos):
                    raise ValueError("ese paso no existe")
                if tipo == "propia_duplicar":
                    e.pasos.insert(i + 1, dict(e.pasos[i], valores=list(e.pasos[i]["valores"])))
                    self.show["mis_escenas"] = self.reproductor.propias_a_dict()
                    self.guardar_show()
                    await self.difundir({"tipo": "escenas", "escenas": self.reproductor.estado()})
                else:
                    self.cargar_paso_en_programador(e.nombre, i)
                    await self.difundir({"tipo": "programador", "programador": self.programador})
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
            return
        elif tipo == "midi_guardar":
            mapa = []
            for x in list(mensaje.get("mapa", []))[:512]:
                try:
                    tipo_midi = x["tipo"] if x["tipo"] in ("cc", "nota") else None
                    if tipo_midi is None:
                        continue
                    mapa.append({"tipo": tipo_midi, "canal": max(0, min(15, int(x["canal"]))),
                                 "numero": max(0, min(127, int(x["numero"]))), "destino": str(x["destino"])[:60]})
                except (KeyError, ValueError, TypeError):
                    continue
            self.show["midi"] = {"mapa": mapa, "plantilla": str(mensaje.get("plantilla", ""))[:30]}
            self.guardar_show()
            await self.difundir({"tipo": "midi", "midi": self.show["midi"]})
            return
        elif tipo in ("prog_poner", "prog_color", "prog_limpiar", "prog_apuntar", "prog_nivel", "prog_restaurar"):
            try:
                if tipo == "prog_nivel":
                    self.prog_nivel(mensaje["numeros"], float(mensaje["nivel"]))
                elif tipo == "prog_restaurar":
                    self.prog_restaurar(dict(mensaje.get("luces") or {}))
                elif tipo == "prog_apuntar":
                    r = self.prog_apuntar(mensaje["numeros"], mensaje["x"], mensaje["y"], mensaje["z"])
                    # a quien tocó: cuánto queda cada haz del punto (el 3D lo muestra en el aviso)
                    await origen.send_str(json.dumps({"tipo": "apuntado", "avisos": r["avisos"],
                                                      "errores": {str(n): e for n, e in r["errores"].items()}},
                                                     ensure_ascii=False))
                elif tipo == "prog_poner":
                    self.prog_poner(mensaje["numeros"], str(mensaje["atributo"]), float(mensaje["valor"]),
                                    str(mensaje.get("celda", "*")))
                elif tipo == "prog_color":
                    kelvin = mensaje.get("kelvin")
                    self.prog_color(mensaje["numeros"], int(mensaje.get("r", 0)), int(mensaje.get("g", 0)),
                                    int(mensaje.get("b", 0)), int(mensaje.get("uv", 0)),
                                    float(kelvin) if kelvin else None)
                else:
                    self.prog_limpiar(mensaje.get("numeros"))
            except (ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            await self.difundir({"tipo": "programador", "programador": self.programador})
            return
        elif tipo in ("tempo_auto", "tempo_modo"):
            r = self.reproductor
            if tipo == "tempo_modo":
                r.bpm_auto = bool(mensaje.get("auto"))
            elif r.bpm_auto:
                try:
                    # con un género elegido, el BPM se lleva a su rango (error de octava)
                    r.sincronizar(self.ritmo.corregir_bpm(float(mensaje["bpm"])), float(mensaje.get("desde_golpe", 0)),
                                  float(mensaje.get("confianza", 1)))
                except (ValueError, KeyError, TypeError):
                    return
            await self.difundir({"tipo": "escenas", "escenas": r.estado()})
            return
        elif tipo in ("propia_crear", "propia_grabar", "propia_paso", "propia_cargar", "propia_borrar"):
            r = self.reproductor
            try:
                if tipo == "propia_crear":
                    r.propia(mensaje["nombre"], crear=True)
                elif tipo == "propia_borrar":
                    nombre = r.propia(mensaje["nombre"]).nombre
                    if r.activa is not None and r.activa.nombre == nombre:
                        r.detener()
                    del r.propias[nombre]
                    grupo = r.grupo
                    r.poner_cola([x for x in r.cola if x["nombre"] != nombre], r.bucle, grupo=grupo, seguir=True)
                    grupos_escenas.quitar_escena(r, nombre)     # también sale de los grupos
                elif tipo == "propia_grabar":
                    e = r.propia(mensaje["nombre"], crear=True)
                    # «faders»: lo que armaste a mano · «salida»: foto de lo que sale ahora
                    # todos los universos; limpiar_paso descarta los que quedan en 0
                    valores = list(m.faders_todos() if mensaje.get("origen", "faders") == "faders"
                                   else m.salidas())
                    paso = limpiar_paso({"valores": valores, "duracion": mensaje.get("duracion", 2),
                                         "fundido": mensaje.get("fundido", 0.5)})
                    indice = mensaje.get("reemplazar")
                    if indice is not None and 0 <= int(indice) < len(e.pasos):
                        e.pasos[int(indice)] = paso
                    else:
                        e.pasos.append(paso)
                elif tipo == "propia_paso":
                    e = r.propia(mensaje["nombre"])
                    i = int(mensaje["indice"])
                    if not 0 <= i < len(e.pasos):
                        raise ValueError("ese paso no existe")
                    if mensaje.get("borrar"):
                        e.pasos.pop(i)
                    else:
                        if "duracion" in mensaje or "fundido" in mensaje:
                            e.pasos[i] = limpiar_paso({**e.pasos[i], **{k: mensaje[k] for k in ("duracion", "fundido")
                                                                        if k in mensaje}})
                        mover = int(mensaje.get("mover", 0))
                        j = i + mover
                        if mover and 0 <= j < len(e.pasos):
                            e.pasos[i], e.pasos[j] = e.pasos[j], e.pasos[i]
                elif tipo == "propia_cargar":
                    e = r.propia(mensaje["nombre"])
                    valores = e.pasos[int(mensaje["indice"])]["valores"]
                    m.poner_faders(valores)          # los universos que el paso no tiene, a 0
            except (ValueError, KeyError, TypeError, IndexError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
                return
            self.show["mis_escenas"] = r.propias_a_dict()
            self._guardar_escenas()
            await self.difundir({"tipo": "escenas", "escenas": r.estado()})
            if tipo == "propia_cargar":
                await self.difundir(self.estado_completo())
            return
        elif tipo in ("patch_agregar", "patch_quitar", "perfil_guardar"):
            try:
                if tipo == "patch_agregar":
                    self.agregar_equipo(str(mensaje.get("nombre", "")), str(mensaje["perfil"]),
                                        str(mensaje["modo"]), mensaje.get("direccion"), mensaje.get("universo"))
                elif tipo == "patch_quitar":
                    self.quitar_equipo(int(mensaje["numero"]))
                else:
                    self.guardar_perfil(str(mensaje["clave"]), mensaje["perfil"])
            except (PerfilInvalido, PatchInvalido, EscenarioInvalido, ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc.args[0] if exc.args else exc)}))
                return
            if tipo == "perfil_guardar":
                await origen.send_str(json.dumps({"tipo": "aviso", "texto": "Tipo de luz guardado",
                                                  "clave": mensaje["clave"]}))
        elif tipo == "perfil_leer":
            try:
                crudo = self.leer_perfil_crudo(str(mensaje["clave"]))
            except (ValueError, OSError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            await origen.send_str(json.dumps({"tipo": "perfil", "clave": mensaje["clave"], "perfil": crudo}))
            return
        elif tipo == "mapeo_guardar":
            try:
                self.guardar_mapeo(int(mensaje["numero"]), mensaje["clave"], mensaje["perfil"], mensaje["modo"])
            except (PerfilInvalido, PatchInvalido, ValueError, KeyError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": f"No se guardó el perfil: {exc}"}))
                return
            await origen.send_str(json.dumps({"tipo": "aviso", "texto": "Perfil guardado: la luz ya está en el patch"}))
        elif tipo in ("escenografia_aplicar", "escenografia_guardar", "escenografia_borrar"):
            guardadas = self.show.setdefault("escenografias", {})
            nombre = str(mensaje.get("nombre", "")).strip()[:40]
            try:
                if not nombre:
                    raise ValueError("falta el nombre de la escenografía")
                if tipo == "escenografia_guardar":
                    guardadas[nombre] = self.show.get("escenario")
                elif tipo == "escenografia_borrar":
                    guardadas.pop(nombre, None)
                else:
                    base = guardadas.get(nombre) or escenografias_base().get(nombre)
                    if base is None:
                        raise ValueError(f"no existe la escenografía «{nombre}»")
                    self.show["escenario"] = aplicar_escenografia(self.show.get("escenario") or {}, base)
            except (EscenarioInvalido, ValueError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            self.guardar_show()
        elif tipo == "escenario_guardar":
            try:
                self.show["escenario"] = validar_escenario(mensaje["escenario"])
            except EscenarioInvalido as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
                return
            self.guardar_show()
        elif tipo in ("grupo_guardar", "grupo_borrar"):
            grupos = list(self.show.get("grupos", []))
            if tipo == "grupo_borrar":
                nombre = str(mensaje.get("nombre", "")).lower()
                grupos = [g for g in grupos if g["nombre"].lower() != nombre]
            else:
                try:
                    grupo = validar_grupo(mensaje.get("nombre"), mensaje.get("numeros"),
                                          {e.numero for e in self.patch.equipos})
                    grupos = guardar_grupo(grupos, grupo)
                except (ValueError, TypeError) as exc:
                    await origen.send_str(json.dumps({"tipo": "error", "texto": f"No se guardó el grupo: {exc}"}))
                    return
            self.show["grupos"] = grupos
            self.guardar_show()
        elif tipo in ("montaje_guardar", "montaje_proponer", "montaje_cargar", "montaje_renombrar",
                      "montaje_duplicar", "montaje_borrar"):
            avisos = []
            try:
                nombre = str(mensaje.get("nombre", ""))
                if tipo == "montaje_proponer":
                    await origen.send_str(json.dumps(self.montaje_propuesta(nombre)))
                    return
                if tipo == "montaje_guardar":
                    nombre = self.montaje_guardar(nombre)
                    texto = f"Montaje «{nombre}» guardado"
                elif tipo == "montaje_cargar":
                    avisos = self.montaje_cargar(nombre, mensaje.get("correspondencia"),
                                                 bool(mensaje.get("adaptar", True)))
                    texto = f"Montaje «{nombre}» cargado (el anterior quedó como respaldo)"
                elif tipo == "montaje_renombrar":
                    texto = f"Montaje renombrado a «{montajes.renombrar(self.show, nombre, mensaje.get('nuevo'))}»"
                elif tipo == "montaje_duplicar":
                    texto = f"Copia guardada como «{montajes.duplicar(self.show, nombre, mensaje.get('nuevo'))}»"
                else:
                    montajes.borrar(self.show, nombre)
                    texto = f"Montaje «{nombre}» borrado"
                if tipo in ("montaje_renombrar", "montaje_duplicar", "montaje_borrar"):
                    self.guardar_show()
            except (montajes.MontajeInvalido, PatchInvalido, EscenarioInvalido, ValueError, KeyError, TypeError) as exc:
                await origen.send_str(json.dumps({"tipo": "error",
                                                  "texto": f"Montajes: {exc.args[0] if exc.args else exc}"}))
                return
            await origen.send_str(json.dumps({"tipo": "aviso", "texto": texto}))
            if avisos:
                await origen.send_str(json.dumps({"tipo": "error", "texto": " · ".join(avisos)}))
            if tipo == "montaje_cargar":
                await self.difundir({"tipo": "escenas", "escenas": self.reproductor.estado()})
                await self.difundir({"tipo": "ejecutores", "ejecutores": self.ejecutores.estado()})
                await self.difundir({"tipo": "paletas", "paletas": self.show.get("paletas", [])})
                await self.difundir({"tipo": "programador", "programador": self.programador})
                await self.difundir(servidor_ritmo.estado(self))
        elif tipo == "conexion_listar":
            info = await asyncio.get_running_loop().run_in_executor(None, self.info_conexion)
            await origen.send_str(json.dumps(info))
            return
        elif tipo == "conexion_cambiar":
            pedido = {k: mensaje[k] for k in ("salida", "puerto_bt", "puerto_usb", "universos") if k in mensaje}
            try:
                await self.cambiar_salida(pedido)
            except (ValueError, OSError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": f"No se cambió la salida: {exc}"}))
                return
            info = await asyncio.get_running_loop().run_in_executor(None, self.info_conexion)
            await self.difundir(info)
        elif tipo == "conexion_windows":
            try:
                puertos.abrir_en_windows(str(mensaje.get("que", "")))
            except (ValueError, OSError) as exc:
                await origen.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
            return
        elif tipo == "tasa" and hasattr(self.salida, "poner_tasa"):
            self.salida.poner_tasa(int(mensaje["valor"]))
            self.config["tasa"] = normalizar_config({**self.config, "tasa": int(mensaje["valor"])})["tasa"]
            self.guardar_config()
        else:
            return
        await self.difundir(self.estado_completo())

    async def _difundir_cues(self, avisos=()) -> None:
        """Después de un GO cambian la cue, la escena y los ejecutores: a todas las pantallas."""
        await self.difundir({"tipo": "cues", "cues": self.cues.estado()})
        await self.difundir({"tipo": "escenas", "escenas": self.reproductor.estado()})
        await self.difundir({"tipo": "ejecutores", "ejecutores": self.ejecutores.estado()})
        if avisos:
            await self.difundir({"tipo": "error", "texto": " · ".join(avisos)})

    async def vigilar_cues(self, _app) -> None:
        """Esperas de la lista de cues: la cue que «entra sola» se dispara a tiempo."""
        while True:
            await asyncio.sleep(0.1)
            try:
                avisos = self.cues.revisar()
                if avisos is not None:
                    await self._difundir_cues(avisos)
            except Exception:                  # nunca dejar de vigilar por un error suelto
                logging.getLogger("controldmx.enlace").exception("error en la espera de las cues")

    # ------------------------------------------------------------------- rutas

    async def ws(self, peticion: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(peticion)
        local = peticion.remote in ("127.0.0.1", "::1")
        celular = peticion.query.get("desde") == "celular"
        self._quien_de[ws] = ("celular" if celular else "pantalla") + ("" if local else f" ({peticion.remote})")
        self.clientes.add(ws)
        try:
            await ws.send_str(json.dumps(self.estado_completo()))
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        await self.atender(json.loads(msg.data), ws)
                    except (ValueError, KeyError, TypeError) as exc:
                        await ws.send_str(json.dumps({"tipo": "error", "texto": str(exc)}))
        finally:
            # Siempre (también si la conexión se cortó con un error): lo que esta pantalla
            # mantenía apretado se suelta. Antes, un error inesperado salteaba esto y el
            # flash quedaba prendido sin nadie que lo soltara.
            self.clientes.discard(ws)
            self._quien_de.pop(ws, None)
            for canal, universo in self._flashes_de.pop(ws, ()):   # pantalla cerrada con flash apretado
                self.motor.poner_flash(canal, False, universo)
            for n in self._ejecutores_de.pop(ws, ()):    # ídem con un ejecutor en flash
                self.ejecutores.soltar(n)
            self.humo.soltar_de(ws)                      # ídem con el botón de humo
        return ws

    async def vigilar_wifi(self, _app) -> None:
        """Avisa si el Wi-Fi está conectado en 2,4 GHz: en esta PC comparte chip y antena
        con el Bluetooth y le corta el enlace a la interfaz (comprobado 2026-12-18:
        con el Wi-Fi apagado funciona sin cortes).
        Sólo si el Bluetooth que se usa es el de adentro de la PC: un adaptador USB
        externo tiene su propia radio (pedido del usuario 2026-12-18)."""
        bucle = asyncio.get_running_loop()
        radios, revisado = [], 0.0
        while True:
            if "Bluetooth" in self.salida.nombre and time.monotonic() - revisado > 60:
                radios = await bucle.run_in_executor(None, puertos.radios_bluetooth)
                revisado = time.monotonic()
                self.radios_bluetooth = radios
            if "Bluetooth" in self.salida.nombre and radios and not any(r["interna"] for r in radios):
                if self.wifi_24:
                    self.wifi_24 = False
                    await self.difundir({"tipo": "wifi", "wifi_24": False})
                await asyncio.sleep(15)
                continue
            if "Bluetooth" not in self.salida.nombre:      # con USB o sin salida no importa
                if self.wifi_24:
                    self.wifi_24 = False
                    await self.difundir({"tipo": "wifi", "wifi_24": False})
                await asyncio.sleep(5)
                continue
            try:
                proceso = await asyncio.create_subprocess_exec(
                    "netsh", "wlan", "show", "interfaces",
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
                texto = (await proceso.communicate())[0].decode("cp850", errors="ignore")
                # sólo importa con la interfaz Bluetooth (la USB por cable no usa la radio)
                nuevo = wifi_en_24(texto) and "Bluetooth" in self.salida.nombre
            except Exception:
                nuevo = False
            if nuevo != self.wifi_24:
                self.wifi_24 = nuevo
                await self.difundir({"tipo": "wifi", "wifi_24": nuevo})
            await asyncio.sleep(15)

    def mensaje_salida(self) -> dict:
        """Salida en vivo para las pantallas: «valores» = universo 1 (512, como siempre) y
        «universos» = los otros que tienen equipos o algo encendido ({"2": [512], …})."""
        todo = self.motor.salidas()
        usados = self.patch.universos_usados()
        mensaje = {"tipo": "salida", "valores": list(todo[:CANALES])}
        otros = {}
        for u in range(2, UNIVERSOS + 1):
            tramo = todo[(u - 1) * CANALES:u * CANALES]
            if u <= usados or any(tramo):
                otros[str(u)] = list(tramo)
        if otros:
            mensaje["universos"] = otros
        return mensaje

    async def refrescar(self, _app) -> None:
        """Manda a las pantallas la salida real y el estado de la interfaz."""
        vueltas = 0
        while True:
            await asyncio.sleep(REFRESCO_PANTALLA)
            if not self.clientes:
                continue
            try:
                mensaje = self.mensaje_salida()
                vueltas += 1
                if vueltas % 10 == 0:
                    mensaje["interfaz"] = self.salida.estado()
                    # cola: escena y tiempo restante (sin la lista de escenas, que no cambia)
                    mensaje["escenas"] = self.reproductor.estado(lista=False)
                    mensaje["prendido"] = self.que_esta_prendido()      # indicador de la barra
                # con tope: una pantalla colgada nunca deja al resto sin salida en vivo
                await asyncio.wait_for(self.difundir(mensaje), timeout=3)
            except asyncio.CancelledError:
                # 2026-12-19: el refresco se cortó solo y el 3D y el Monitor quedaron sin valores
                # (las luces seguían). Una cancelación que se escapa de un envío a una pantalla
                # que se cerró no tiene que matar el refresco; sólo el cierre de la consola.
                tarea = asyncio.current_task()
                if tarea is not None and tarea.cancelling():
                    raise
                logging.getLogger("controldmx.enlace").warning("refresco de pantallas: envío cancelado, sigue")
            except Exception:                  # nunca dejar de refrescar por un error suelto
                logging.getLogger("controldmx.enlace").exception("error al refrescar pantallas")

    def aplicacion(self) -> web.Application:
        @web.middleware
        async def sin_cache(request, handler):
            # Que el navegador no use archivos viejos de la pantalla después de una actualización
            respuesta = await handler(request)
            if request.path in ("/", "/movil") or request.path.startswith("/web/"):
                respuesta.headers["Cache-Control"] = "no-cache"
            return respuesta

        app = web.Application(middlewares=[sin_cache])

        async def cerrar(peticion: web.Request) -> web.Response:
            # sólo desde esta PC (el lanzador, al cerrar la ventana): nunca desde la red
            if peticion.remote not in ("127.0.0.1", "::1"):
                raise web.HTTPForbidden(text="sólo desde esta PC")
            self.cierre.set()
            return web.Response(text="cerrando")

        app.router.add_post("/cerrar", cerrar)
        app.router.add_get("/ws", self.ws)
        app.router.add_get("/", lambda _p: web.FileResponse(RUTA_WEB / "index.html"))
        app.router.add_get("/movil", lambda _p: web.FileResponse(RUTA_WEB / "movil.html"))   # celular / tablet
        # app instalable (Chrome / Edge): el service worker va en la raíz para abarcar «/»
        mimetypes.add_type("application/manifest+json", ".webmanifest")
        app.router.add_get("/sw.js", lambda _p: web.FileResponse(
            RUTA_WEB / "sw.js", headers={"Content-Type": "text/javascript", "Cache-Control": "no-cache"}))
        app.router.add_static("/web/", RUTA_WEB)
        servidor_linea.rutas(self, app)                     # canciones de la línea de tiempo
        logos.rutas(self, app)                              # logos de las pantallas LED del 3D
        if self.remoto is not None:
            self.remoto.enganchar(app)                      # OSC y VirtualDJ arrancan y paran con la consola

        async def al_iniciar(app):
            self.salida.iniciar()
            cerrando = self._cerrando = {"si": False}

            def arrancar_refresco():
                tarea = asyncio.create_task(self.refrescar(app))

                def si_termina(t):
                    # el refresco nunca tendría que terminar mientras la consola anda: si se
                    # corta (pasó el 2026-12-19), se anota y se vuelve a arrancar
                    if cerrando["si"]:
                        return
                    falla = None if t.cancelled() else t.exception()
                    logging.getLogger("controldmx.enlace").error(
                        "el refresco de pantallas se cortó (%s): se vuelve a arrancar", falla or "cancelado")
                    self._refresco = arrancar_refresco()
                tarea.add_done_callback(si_termina)
                return tarea
            self._refresco = arrancar_refresco()
            app["wifi"] = asyncio.create_task(self.vigilar_wifi(app))
            app["ritmo"] = asyncio.create_task(servidor_ritmo.ciclo(self))
            app["cues"] = asyncio.create_task(self.vigilar_cues(app))
            app["linea"] = asyncio.create_task(servidor_linea.ciclo(self))

        async def al_cerrar(app):
            self.humo.apagar()                       # el humo nunca queda prendido al cerrar
            if getattr(self, "_cerrando", None):
                self._cerrando["si"] = True
            if getattr(self, "_refresco", None):
                self._refresco.cancel()
            app["wifi"].cancel()
            app["ritmo"].cancel()
            app["cues"].cancel()
            app["linea"].cancel()
            for ws in list(self.clientes):
                await ws.close()
            await asyncio.get_running_loop().run_in_executor(None, self.salida.cerrar)

        async def cerrar_pantallas(app):
            # Primero se cierran las pantallas: si no, aiohttp espera a que cada WebSocket
            # termine solo (con una pestaña abierta tardaba ~15 s en cerrar y el lanzador
            # podía matar el proceso antes de que las luces quedaran en reposo).
            for ws in list(self.clientes):
                try:
                    await asyncio.wait_for(ws.close(), timeout=1.0)
                except Exception:
                    pass

        app.on_startup.append(al_iniciar)
        app.on_shutdown.append(cerrar_pantallas)
        app.on_cleanup.append(al_cerrar)
        return app
