"""
Línea de tiempo sincronizada con una canción (pedido 2026-12-18), como el timecode de un show.

- El show guarda varias líneas (una por canción) en ``show["lineas"]``, cada una con su
  archivo de audio (en ``<carpeta del show>/canciones/``), BPM y primer golpe para la
  grilla, y una lista de eventos en el tiempo.
- Un evento dispara una cue de una lista de cues, pone una escena (o la apaga), prende /
  apaga / hace flash de un ejecutor, prende o suelta el blackout, o cambia el BPM.
- La canción suena en el navegador. La página manda el reloj (``tiempo()``) varias veces por
  segundo y apenas cruza un evento; el servidor decide qué disparar:
    · avance normal (hasta ``SALTO`` segundos desde el último aviso): dispara en orden los
      eventos cruzados, ni uno de más ni uno de menos;
    · salto (la página lo avisa, va hacia atrás o el avance es demasiado grande, p. ej. una
      pestaña dormida): no dispara nada de golpe, arma el estado que dejan todos los eventos
      hasta ese instante (escena, BPM, ejecutores, blackout, cue en vivo);
    · pausa o silencio de la página más de ``SIN_AVISO`` s: se para y se sueltan los flashes.
- Como las cues, funciona «con arrastre»: lo que la línea nunca nombra queda como estaba, y
  nunca toca el programador ni los faders.
- Una línea se exporta con su canción en un .zip (``armar_zip`` / ``leer_zip``) y se importa en
  otro show (``Lineas.importar``). El BPM y el primer golpe se detectan en el navegador
  (web/linea-bpm.js).
"""

import io
import json
import re
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Callable, Optional

from .cues import APAGAR
from .ejecutores import CANTIDAD as CANTIDAD_EJECUTORES

MAX_LINEAS = 50
MAX_EVENTOS = 2000
MAX_DURACION = 4 * 3600.0          # una canción (o un set entero) de hasta 4 horas
SALTO = 2.5                         # avance más grande que esto = salto (no se dispara de golpe)
SIN_AVISO = 3.0                     # la página dejó de mandar el reloj: se para
TOLERANCIA = 0.3                    # al reanudar cerca de donde se pausó, se sigue sin saltar
FUNDIDO_SALTO = 0.5                 # fundido de la escena al saltar a otro momento
TIPOS_EVENTO = ("cue", "escena", "ejecutor", "blackout", "bpm")
ACCIONES = ("on", "off", "flash")

# Audio: lo que decodifican los navegadores, reconocido por la extensión y por los primeros bytes
MAX_AUDIO = 40 * 1024 * 1024
EXTENSIONES_AUDIO = (".mp3", ".wav", ".ogg", ".oga", ".m4a", ".flac")
ARCHIVO_AUDIO = re.compile(r"^[a-z0-9][a-z0-9_-]{0,60}\.(mp3|wav|ogg|oga|m4a|flac)$")

TIPOS_MENSAJE = ("linea_crear", "linea_elegir", "linea_renombrar", "linea_borrar", "linea_guardar",
                 "linea_tiempo")

# Exportar / importar una línea con su canción (para llevarla a otra PC): un .zip con
# «linea.json» ({formato, version, linea}) y «canciones/<archivo de audio>».
FORMATO_EXPORTACION = "controldmx-linea"
MAX_JSON_EXPORTADO = 4 * 1024 * 1024
MAX_ZIP = MAX_AUDIO + MAX_JSON_EXPORTADO + 64 * 1024


def audio_valido(extension: str, cabecera: bytes) -> bool:
    """¿Los primeros bytes son de un archivo de audio de esa extensión?"""
    extension = extension.lower()
    if extension == ".mp3":
        # con etiqueta ID3 o directamente una trama MPEG (11 bits de sincronía)
        return cabecera[:3] == b"ID3" or (len(cabecera) >= 2 and cabecera[0] == 0xFF and cabecera[1] & 0xE0 == 0xE0)
    if extension == ".wav":
        return cabecera[:4] in (b"RIFF", b"RIFX", b"RF64") and cabecera[8:12] == b"WAVE"
    if extension in (".ogg", ".oga"):
        return cabecera[:4] == b"OggS"
    if extension == ".m4a":
        return cabecera[4:8] == b"ftyp"
    if extension == ".flac":
        return cabecera[:4] == b"fLaC" or cabecera[:3] == b"ID3"
    return False


def nombre_archivo_audio(original: str, resumen: str) -> str:
    """Nombre seguro y único para guardar: «<nombre en minúsculas>-<huella>.<ext>».
    La huella (del contenido) hace que subir dos veces la misma canción no la duplique."""
    original = str(original or "cancion")
    base, punto, ext = original.rpartition(".")
    ext = ("." + ext.lower()) if punto else ""
    if ext not in EXTENSIONES_AUDIO:
        raise ValueError("formato de audio no soportado: subí un mp3, wav, ogg, m4a o flac")
    tabla = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    base = re.sub(r"[^a-z0-9]+", "-", (base or "cancion").translate(tabla).lower()).strip("-")[:40] or "cancion"
    return f"{base}-{resumen[:10]}{ext}"


def nombres_de_audio(datos) -> set:
    """Todos los nombres de archivo de audio que aparecen en un show (o una versión guardada),
    a cualquier profundidad: así cuentan también las líneas guardadas dentro de montajes."""
    vistos, pila = set(), [datos]
    while pila:
        x = pila.pop()
        if isinstance(x, dict):
            pila.extend(x.values())
        elif isinstance(x, list):
            pila.extend(x)
        elif isinstance(x, str) and ARCHIVO_AUDIO.match(x):
            vistos.add(x)
    return vistos


def armar_zip(linea: dict, audio: Optional[bytes]) -> bytes:
    """El .zip para llevar una línea a otra PC: la línea y, si tiene, su canción."""
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as zf:
        meta = {"formato": FORMATO_EXPORTACION, "version": 1,
                "exportado": time.strftime("%Y-%m-%d %H:%M:%S"), "linea": linea}
        zf.writestr("linea.json", json.dumps(meta, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
        if linea.get("audio") and audio is not None:
            # el audio ya viene comprimido: se guarda tal cual (más rápido, mismo tamaño)
            zf.writestr(f"canciones/{linea['audio']}", audio, compress_type=zipfile.ZIP_STORED)
    return salida.getvalue()


def _leer_limitado(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limite: int) -> bytes:
    if info.file_size > limite:
        raise ValueError(f"«{info.filename}» es demasiado grande")
    with zf.open(info) as f:                      # sin creerle al tamaño declarado
        datos = f.read(limite + 1)
    if len(datos) > limite:
        raise ValueError(f"«{info.filename}» es demasiado grande")
    return datos


def leer_zip(datos: bytes) -> tuple:
    """Lee un .zip exportado. Devuelve ``(linea, audio)``: la línea sin validar todavía (eso lo
    hace ``Lineas.importar``) y ``(nombre, bytes)`` de la canción, o None si no trae."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(datos))
    except zipfile.BadZipFile:
        raise ValueError("el archivo no es un .zip de una línea de tiempo") from None
    with zf:
        try:
            info = zf.getinfo("linea.json")
        except KeyError:
            raise ValueError("el .zip no trae «linea.json»: ¿es una línea exportada?") from None
        try:
            meta = json.loads(_leer_limitado(zf, info, MAX_JSON_EXPORTADO).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError("«linea.json» está roto") from None
        if not isinstance(meta, dict) or meta.get("formato") != FORMATO_EXPORTACION \
                or not isinstance(meta.get("linea"), dict):
            raise ValueError("el .zip no es una línea de tiempo de ControlDMX")
        linea = meta["linea"]
        audio = str(linea.get("audio") or "")
        if not audio:
            return linea, None
        if not ARCHIVO_AUDIO.match(audio):
            raise ValueError("nombre de archivo de audio inválido")
        try:
            info = zf.getinfo(f"canciones/{audio}")
        except KeyError:
            raise ValueError(f"el .zip no trae la canción «{audio}»") from None
        sonido = _leer_limitado(zf, info, MAX_AUDIO)
        if not audio_valido(Path(audio).suffix, sonido[:16]):
            raise ValueError(f"«{audio}» no parece un archivo de audio de verdad")
        return linea, (audio, sonido)


# ----------------------------------------------------------------------- validación

def _numero(valor, minimo: float, maximo: float, defecto, decimales: int = 3):
    if valor is None or valor == "":
        return defecto
    v = float(valor)
    if v != v:                                       # NaN
        return defecto
    return round(max(minimo, min(maximo, v)), decimales)


def limpiar_evento(d: dict) -> dict:
    """Valida un evento que llega de la pantalla o del archivo del show."""
    d = dict(d or {})
    tipo = str(d.get("tipo") or "")
    if tipo not in TIPOS_EVENTO:
        raise ValueError(f"tipo de evento desconocido «{tipo}»")
    evento = {"id": re.sub(r"[^A-Za-z0-9_-]", "", str(d.get("id") or ""))[:16] or uuid.uuid4().hex[:10],
              "t": _numero(d.get("t"), 0, MAX_DURACION, 0.0), "tipo": tipo}
    if tipo == "cue":
        lista, cue = str(d.get("lista") or "").strip()[:40], str(d.get("cue") or "").strip()[:8]
        if not lista or not cue:
            raise ValueError("el evento de cue necesita la lista y el número de cue")
        evento.update(lista=lista, cue=cue)
    elif tipo == "escena":
        escena = str(d.get("escena") or "").strip()[:40]
        if not escena:
            raise ValueError("el evento de escena necesita una escena")
        evento.update(escena=escena, fundido=_numero(d.get("fundido"), 0, 60, None, 2))
    elif tipo == "ejecutor":
        n = int(d.get("numero") or 0)
        if not 1 <= n <= CANTIDAD_EJECUTORES:
            raise ValueError(f"no existe el ejecutor {n}")
        accion = str(d.get("accion") or "on")
        if accion not in ACCIONES:
            raise ValueError(f"acción de ejecutor desconocida «{accion}»")
        evento.update(numero=n, accion=accion)
        if accion == "flash":
            evento["duracion"] = _numero(d.get("duracion"), 0.05, 30, 0.5, 2)
    elif tipo == "blackout":
        evento["valor"] = bool(d.get("valor", True))
    elif tipo == "bpm":
        bpm = _numero(d.get("bpm"), 40, 220, None, 1)
        if bpm is None:
            raise ValueError("el evento de BPM necesita el BPM")
        evento["bpm"] = bpm
    nota = str(d.get("nota") or "").strip()[:60]
    if nota:
        evento["nota"] = nota
    return evento


def limpiar_nombre(nombre) -> str:
    nombre = str(nombre or "").strip()[:40]
    if not nombre:
        raise ValueError("la línea de tiempo necesita un nombre")
    return nombre


def limpiar_linea(d: dict, nombre: Optional[str] = None) -> dict:
    """Valida una línea entera. Los eventos rotos se descartan si vienen del archivo
    (``estricto=False`` en ``cargar``); desde la pantalla se rechazan con su error."""
    d = dict(d or {})
    audio = str(d.get("audio") or "")
    if audio and not ARCHIVO_AUDIO.match(audio):
        raise ValueError("nombre de archivo de audio inválido")
    eventos = [limpiar_evento(e) for e in list(d.get("eventos") or [])]
    if len(eventos) > MAX_EVENTOS:
        raise ValueError(f"una línea de tiempo no puede tener más de {MAX_EVENTOS} eventos")
    return _armar_linea(d, nombre, audio, eventos)


def _armar_linea(d: dict, nombre, audio: str, eventos: list) -> dict:
    vistos, unicos = set(), []
    for e in eventos:                                 # ids repetidos (p. ej. copiados): uno nuevo
        if e["id"] in vistos:
            e = {**e, "id": uuid.uuid4().hex[:10]}
        vistos.add(e["id"])
        unicos.append(e)
    division = int(_numero(d.get("division"), 1, 4, 1, 0))
    return {
        "nombre": limpiar_nombre(nombre if nombre is not None else d.get("nombre")),
        "audio": audio,
        "audio_nombre": str(d.get("audio_nombre") or "").strip()[:80] if audio else "",
        "duracion": _numero(d.get("duracion"), 0, MAX_DURACION, 0.0),
        "bpm": _numero(d.get("bpm"), 40, 220, 120.0, 2),
        "desfase": _numero(d.get("desfase"), 0, 60, 0.0),            # primer golpe (s)
        "compas": int(_numero(d.get("compas"), 1, 16, 4, 0)),        # golpes por compás
        "division": division if division in (1, 2, 4) else 1,       # partes por golpe en la grilla
        "grilla": bool(d.get("grilla", False)),
        "eventos": sorted(unicos, key=lambda e: e["t"]),            # sorted es estable: mismo t, mismo orden
    }


# ----------------------------------------------------------------------------- líneas

class Lineas:
    """Líneas de tiempo del show y la que está sonando. ``reproductor``, ``ejecutores``,
    ``cues`` y ``motor`` son los de la consola; el reloj se cambia en las pruebas."""

    def __init__(self, reproductor, ejecutores, cues, motor, reloj: Callable[[], float] = time.monotonic):
        self._r = reproductor
        self._ej = ejecutores
        self._cues = cues
        self._motor = motor
        self._reloj = reloj
        self._candado = threading.RLock()
        self.lineas: list = []
        self.activa: Optional[str] = None
        # reproducción: lo que la página avisó por última vez
        self.sonando: Optional[str] = None            # nombre de la línea que suena (None = parada)
        self._t = None                                # segundo de la canción ya procesado
        self._aviso = 0.0                             # hora (reloj) del último aviso de la página
        self._flashes: list = []                      # [(t en que se suelta, número, cómo estaba antes)]

    # ---------------------------------------------------------------- guardar / leer

    def cargar(self, datos: Optional[dict]) -> None:
        """Lee ``show["lineas"]``; lo que no se entiende se descarta (no rompe el show)."""
        datos = datos or {}
        lineas = []
        for x in list(datos.get("lineas") or [])[:MAX_LINEAS]:
            try:
                nombre = limpiar_nombre(x.get("nombre"))
                if any(l["nombre"] == nombre for l in lineas):
                    continue
                eventos = []
                for e in list(x.get("eventos") or [])[:MAX_EVENTOS]:
                    try:
                        eventos.append(limpiar_evento(e))
                    except (ValueError, TypeError):
                        continue
                audio = str(x.get("audio") or "")
                lineas.append(_armar_linea(x, nombre, audio if ARCHIVO_AUDIO.match(audio) else "", eventos))
            except (ValueError, TypeError, AttributeError):
                continue
        with self._candado:
            self._soltar_flashes()
            self.lineas = lineas
            nombres = [l["nombre"] for l in lineas]
            self.activa = datos.get("activa") if datos.get("activa") in nombres else (nombres[0] if nombres else None)
            self.sonando, self._t = None, None

    def a_dict(self) -> dict:
        return {"activa": self.activa, "lineas": self.lineas}

    def linea(self, nombre: Optional[str] = None) -> Optional[dict]:
        nombre = self.activa if nombre is None else nombre
        return next((l for l in self.lineas if l["nombre"] == nombre), None)

    def estado(self) -> dict:
        """Para las pantallas: las líneas (sin eventos), la activa entera y qué suena."""
        with self._candado:
            return {"lineas": [{"nombre": l["nombre"], "audio": l["audio"], "audio_nombre": l["audio_nombre"],
                                "duracion": l["duracion"], "eventos": len(l["eventos"])} for l in self.lineas],
                    "activa": self.activa, "linea": self.linea(),
                    "sonando": self.sonando, "t": self._t,
                    # para elegir la cue de un evento: lista → [(número, nombre)]
                    "cues": {l["nombre"]: [{"numero": c["numero"], "nombre": c["nombre"]} for c in l["cues"]]
                             for l in (self._cues.listas if self._cues is not None else [])}}

    # ------------------------------------------------------------------- edición

    def crear(self, nombre) -> None:
        nombre = limpiar_nombre(nombre)
        with self._candado:
            if any(l["nombre"] == nombre for l in self.lineas):
                raise ValueError(f"ya hay una línea «{nombre}»")
            if len(self.lineas) >= MAX_LINEAS:
                raise ValueError(f"no se pueden tener más de {MAX_LINEAS} líneas de tiempo")
            self.lineas.append(limpiar_linea({}, nombre))
            self.activa = nombre

    def importar(self, datos: dict) -> str:
        """Agrega una línea traída de otra PC. Si ya hay una con ese nombre, se numera
        («Tema (2)»). Queda elegida. Devuelve el nombre con que quedó."""
        base = limpiar_nombre((datos or {}).get("nombre") or "Línea importada")
        with self._candado:
            if len(self.lineas) >= MAX_LINEAS:
                raise ValueError(f"no se pueden tener más de {MAX_LINEAS} líneas de tiempo")
            nombre, k = base, 2
            while self.linea(nombre) is not None:
                sufijo = f" ({k})"
                nombre, k = base[:40 - len(sufijo)].rstrip() + sufijo, k + 1
            self.lineas.append(limpiar_linea(datos, nombre))
            self.activa = nombre
        return nombre

    def elegir(self, nombre: str) -> None:
        with self._candado:
            if self.linea(nombre) is None:
                raise ValueError(f"no existe la línea «{nombre}»")
            if nombre != self.activa and self.sonando:
                self.parar()
            self.activa = nombre

    def renombrar(self, nombre: str, nuevo) -> None:
        nuevo = limpiar_nombre(nuevo)
        with self._candado:
            linea = self.linea(nombre)
            if linea is None:
                raise ValueError(f"no existe la línea «{nombre}»")
            if nuevo != nombre and self.linea(nuevo) is not None:
                raise ValueError(f"ya hay una línea «{nuevo}»")
            linea["nombre"] = nuevo
            if self.activa == nombre:
                self.activa = nuevo
            if self.sonando == nombre:
                self.sonando = nuevo

    def borrar(self, nombre: str) -> None:
        """Borra la línea (el archivo de audio queda en la carpeta: lo pueden usar las
        versiones guardadas del show para deshacer)."""
        with self._candado:
            if self.sonando == nombre:
                self.parar()
            self.lineas = [l for l in self.lineas if l["nombre"] != nombre]
            if self.activa == nombre:
                self.activa = self.lineas[0]["nombre"] if self.lineas else None

    def guardar(self, nombre: str, datos: dict) -> None:
        """Reemplaza la línea (la pantalla edita una copia y la manda entera). El nombre no
        cambia acá (para eso, ``renombrar``)."""
        with self._candado:
            linea = self.linea(nombre)
            if linea is None:
                raise ValueError(f"no existe la línea «{nombre}»")
            nueva = limpiar_linea({**linea, **dict(datos or {})}, nombre)
            linea.clear()
            linea.update(nueva)

    def poner_audio(self, nombre: str, archivo: str, original: str, duracion: Optional[float]) -> None:
        with self._candado:
            linea = self.linea(nombre)
            if linea is None:
                raise ValueError(f"no existe la línea «{nombre}»")
            nueva = limpiar_linea({**linea, "audio": archivo, "audio_nombre": original,
                                   "duracion": duracion if duracion else linea["duracion"]}, nombre)
            linea.clear()
            linea.update(nueva)

    # ------------------------------------------------------------- reproducción

    def tiempo(self, nombre: str, t: float, reproduciendo: bool, salto: bool = False) -> dict:
        """Aviso del reloj de la página. Devuelve qué pasó: ``disparados`` (ids, en orden),
        ``avisos``, ``blackout`` (si cambió: hay que mandar el estado entero), ``cambio``
        (hay que avisar a las pantallas de cues, escenas y ejecutores) y ``sonando``
        (si cambió el estado de reproducción)."""
        t = _numero(t, 0, MAX_DURACION, 0.0)
        res = {"disparados": [], "avisos": [], "blackout": False, "cambio": False, "sonando": False}
        with self._candado:
            linea = self.linea(nombre)
            if linea is None:
                raise ValueError(f"no existe la línea «{nombre}»")
            antes_bo = self._motor.blackout if self._motor is not None else None
            if not reproduciendo:
                # pausa (o el cursor se mueve en pausa): no se dispara nada. «_t» sigue siendo
                # hasta dónde se procesó: al reanudar en otro lado se arma el estado de ahí.
                if self.sonando:
                    res["cambio"] |= self._soltar_flashes()
                    self.sonando = None
                    res["sonando"] = True
            else:
                self._aviso = self._reloj()
                arrancando = self.sonando != nombre
                if arrancando:
                    if self.sonando:                      # sonaba otra: se suelta lo suyo
                        res["cambio"] |= self._soltar_flashes()
                        self._t = None
                    self.sonando = nombre
                    res["sonando"] = True
                previo = self._t
                if arrancando and t <= TOLERANCIA:
                    # del principio: lo del segundo 0 se dispara. Si venía de más adelante,
                    # primero se apaga lo que la línea prendió (ejecutores, blackout).
                    if previo is not None and previo > TOLERANCIA:
                        self._posicionar(linea, -1.0, res)
                    previo = -1.0
                elif arrancando and previo is not None and abs(t - previo) <= TOLERANCIA:
                    previo = min(previo, t)               # reanuda donde se pausó
                elif salto or previo is None or t < previo - 0.05 or t - previo > SALTO:
                    self._posicionar(linea, t, res)       # salto: el estado de ahí, sin disparos de golpe
                    previo = t
                if t > previo:                            # avance normal: lo cruzado, en orden
                    for e in linea["eventos"]:
                        if previo < e["t"] <= t:
                            self._disparar(e, res)
                            res["disparados"].append(e["id"])
                    res["cambio"] |= bool(res["disparados"])
                self._t = max(t, previo)
                res["cambio"] |= self._vencer_flashes(self._t)
            if self._motor is not None and self._motor.blackout != antes_bo:
                res["blackout"] = True
        return res

    def parar(self) -> bool:
        """La página se calló o se cambió de línea: se para y se sueltan los flashes."""
        with self._candado:
            cambio = self._soltar_flashes()
            self.sonando = None
            return cambio

    def revisar(self) -> Optional[dict]:
        """Se llama varias veces por segundo. Si la página dejó de mandar el reloj (pestaña
        cerrada, sin conexión) se para. Devuelve el resultado si paró, si no None."""
        with self._candado:
            if self.sonando and self._reloj() - self._aviso > SIN_AVISO:
                return {"disparados": [], "avisos": [], "blackout": False,
                        "cambio": self.parar(), "sonando": True}
        return None

    # ---------------------------------------------------------------- disparos

    def _disparar(self, e: dict, res: dict) -> None:
        """Un evento cruzado en el avance normal: hace sólo lo que dice."""
        avisos = res["avisos"]
        r = self._r
        tipo = e["tipo"]
        if tipo == "cue":
            try:
                avisos.extend(self._cues.disparar_de(e["lista"], e["cue"]))
            except ValueError as exc:
                avisos.append(f"Línea en {_mmss(e['t'])}: {exc.args[0]}")
        elif tipo == "escena":
            self._poner_escena(e["escena"], e.get("fundido"), avisos, e["t"])
        elif tipo == "bpm":
            r.bpm_auto = False
            r.bpm = e["bpm"]
        elif tipo == "blackout":
            self._motor.poner_blackout(e["valor"])
        elif tipo == "ejecutor":
            ej = self._ejecutor(e["numero"], avisos, e["t"])
            if ej is None:
                return
            prender = e["accion"] != "off"
            if ej.tipo == "escena":
                if prender and ej.datos.get("nombre"):     # un ejecutor de escena es un disparo
                    self._poner_escena(ej.datos["nombre"], None, avisos, e["t"])
            else:
                pendiente = next((f for f in self._flashes if f[1] == e["numero"]), None)
                self._flashes = [f for f in self._flashes if f[1] != e["numero"]]
                if e["accion"] == "flash":
                    # al soltarse vuelve a como estaba antes del (primer) flash
                    self._flashes.append((e["t"] + e["duracion"], e["numero"],
                                          pendiente[2] if pendiente else ej.activo))
                ej.activo = prender

    def _posicionar(self, linea: dict, t: float, res: dict) -> None:
        """Salto: el estado que dejan todos los eventos hasta ``t``, sin disparar uno por uno.
        Los flashes ya pasaron (no se encienden); los ejecutores que la línea usa en algún
        lado y que hasta ahí no se prendieron quedan apagados, igual que el blackout."""
        self._soltar_flashes()
        escena, fundido, bpm, blackout, cue = None, None, None, None, None
        ejecutores = {}
        for e in linea["eventos"]:                    # lo que la línea usa en algún lado
            if e["tipo"] == "ejecutor":
                ejecutores[e["numero"]] = False
            elif e["tipo"] == "blackout":
                blackout = False
            elif e["tipo"] == "cue":
                c = self._cues.buscar(e["lista"], e["cue"])
                for n in (c[0]["ejecutores"] if c else {}):
                    ejecutores[int(n)] = False
        for e in linea["eventos"]:
            if e["t"] > t:
                break
            tipo = e["tipo"]
            if tipo == "cue":
                c = self._cues.buscar(e["lista"], e["cue"])
                if c is None:
                    continue
                cue = (e["lista"], e["cue"])
                escena = c[0]["escena"] or escena
                bpm = c[0]["bpm"] or bpm
                ejecutores.update({int(n): v for n, v in c[0]["ejecutores"].items()})
            elif tipo == "escena":
                escena, fundido = e["escena"], e.get("fundido")
            elif tipo == "bpm":
                bpm = e["bpm"]
            elif tipo == "blackout":
                blackout = e["valor"]
            elif tipo == "ejecutor":
                ej = self._ejecutor(e["numero"], None, e["t"])
                if ej is not None and ej.tipo == "escena":
                    if e["accion"] != "off" and ej.datos.get("nombre"):
                        escena = ej.datos["nombre"]
                elif e["accion"] != "flash":
                    ejecutores[e["numero"]] = e["accion"] == "on"
        avisos = res["avisos"]
        if escena is not None:
            self._poner_escena(escena, FUNDIDO_SALTO if fundido is None else min(fundido, FUNDIDO_SALTO), avisos, t)
        if bpm:
            self._r.bpm_auto = False
            self._r.bpm = bpm
        if blackout is not None and self._motor is not None:
            self._motor.poner_blackout(blackout)
        for n, prender in ejecutores.items():
            ej = self._ejecutor(n, None, t)
            if ej is not None and ej.tipo not in ("vacio", "escena"):
                ej.activo = prender
        if cue is not None:
            self._cues.marcar(*cue)
        res["cambio"] = True

    def _poner_escena(self, nombre: str, fundido, avisos: list, t: float) -> None:
        r = self._r
        if nombre == APAGAR:
            if r.activa is not None:
                r.detener_cola(quien=f"línea en {_mmss(t)}")
                r.detener(fundido, fundido, quien=f"línea en {_mmss(t)}")
            return
        if r.activa is not None and r.activa.nombre == r._nombre_actual(nombre):
            return
        try:
            r.detener_cola(quien=f"línea en {_mmss(t)}")
            r.activar(nombre, fundido, fundido, quien=f"línea en {_mmss(t)}")
        except ValueError:
            avisos.append(f"Línea en {_mmss(t)}: no existe la escena «{nombre}»")

    def _ejecutor(self, numero: int, avisos: Optional[list], t: float):
        try:
            ej = self._ej.ejecutor(int(numero))
        except ValueError:
            if avisos is not None:
                avisos.append(f"Línea en {_mmss(t)}: no existe el ejecutor {numero}")
            return None
        if ej.tipo == "vacio":
            if avisos is not None:
                avisos.append(f"Línea en {_mmss(t)}: el ejecutor {numero} está vacío")
            return None
        return ej

    def _vencer_flashes(self, t: float) -> bool:
        vencidos = [f for f in self._flashes if f[0] <= t]
        if not vencidos:
            return False
        self._flashes = [f for f in self._flashes if f[0] > t]
        for _, n, previo in vencidos:
            ej = self._ejecutor(n, None, t)
            if ej is not None and ej.tipo != "escena":
                ej.activo = previo
        return True

    def _soltar_flashes(self) -> bool:
        return self._vencer_flashes(float("inf"))

    # ------------------------------------------------------------------ mensajes

    def atender(self, tipo: str, mensaje: dict) -> None:
        """Mensajes de edición de la pantalla (el reloj va por ``tiempo``)."""
        if tipo == "linea_crear":
            self.crear(mensaje.get("nombre"))
        elif tipo == "linea_elegir":
            self.elegir(str(mensaje["nombre"]))
        elif tipo == "linea_renombrar":
            self.renombrar(str(mensaje["nombre"]), mensaje.get("nuevo"))
        elif tipo == "linea_borrar":
            self.borrar(str(mensaje["nombre"]))
        elif tipo == "linea_guardar":
            self.guardar(str(mensaje["nombre"]), dict(mensaje["linea"]))
        else:
            raise ValueError(f"mensaje de línea de tiempo desconocido «{tipo}»")


def _mmss(t: float) -> str:
    t = max(0.0, float(t))
    return f"{int(t // 60)}:{t % 60:04.1f}"
