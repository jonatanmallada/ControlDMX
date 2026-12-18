"""
Lista de cues con GO (pedido 2026-12-18): para eventos (bodas, XV años, obras) el operador
arma antes la secuencia de momentos y en vivo sólo aprieta GO.

- El show guarda varias listas (una por evento, ej. «Boda Pérez») en ``show["cues"]``,
  con una lista activa.
- Cada cue puede: poner una escena (automática o propia, por nombre) o apagarla, prender /
  apagar ejecutores por número (looks, acciones, efectos ya armados) y cambiar el BPM.
  Tiene tiempo de entrada (lo que sube) y de salida (lo que baja), una espera opcional
  («entra sola» N segundos después de la cue anterior) y una nota para el operador.
- Funciona «con arrastre» (tracking, como las consolas de teatro): lo que una cue no
  nombra queda como estaba. Al ir hacia atrás o saltar a una cue se arma el estado que
  dejan todas las cues hasta ésa, así «Atrás» devuelve el momento anterior de verdad.
- El GO nunca toca lo que el operador maneja a mano: programador y faders siguen mandando.
"""

import threading
import time
from typing import Callable, Optional

APAGAR = "__apagar__"            # escena especial: apagar la escena (fundido a negro)
MAX_LISTAS = 50
MAX_CUES = 500
TIPOS_MENSAJE = ("cue_go", "cue_atras", "cue_ir", "cue_reiniciar", "cues_guardar",
                 "cue_lista_crear", "cue_lista_elegir", "cue_lista_renombrar", "cue_lista_borrar")


def _numero(valor, minimo: float, maximo: float, defecto: Optional[float]) -> Optional[float]:
    """Número dentro del rango; vacío / None / 0 en un campo opcional = defecto."""
    if valor is None or valor == "":
        return defecto
    v = float(valor)
    if defecto is None and v <= 0:
        return None
    return round(max(minimo, min(maximo, v)), 2)


def limpiar_cue(d: dict, indice: int) -> dict:
    """Valida una cue que llega de la pantalla o del archivo del show."""
    d = dict(d or {})
    ejecutores = {}
    for n, prender in dict(d.get("ejecutores") or {}).items():
        n = int(n)
        if not 1 <= n <= 64:
            raise ValueError(f"no existe el ejecutor {n}")
        ejecutores[str(n)] = bool(prender)
    return {
        "numero": str(d.get("numero") or indice + 1).strip()[:8],
        "nombre": str(d.get("nombre") or "").strip()[:60],
        "escena": str(d.get("escena") or "").strip()[:40],
        "ejecutores": dict(sorted(ejecutores.items(), key=lambda x: int(x[0]))),
        "bpm": _numero(d.get("bpm"), 40, 220, None),
        "entrada": _numero(d.get("entrada"), 0, 60, 2.0),
        "salida": _numero(d.get("salida"), 0, 60, 2.0),
        "espera": _numero(d.get("espera"), 0.1, 3600, None),
        "nota": str(d.get("nota") or "").strip()[:200],
    }


def limpiar_nombre(nombre) -> str:
    nombre = str(nombre or "").strip()[:40]
    if not nombre:
        raise ValueError("la lista de cues necesita un nombre")
    return nombre


class Cues:
    """Listas de cues del show y la que está sonando. ``reproductor`` y ``ejecutores`` son
    los de la consola; el reloj se puede cambiar para las pruebas."""

    def __init__(self, reproductor, ejecutores, reloj: Callable[[], float] = time.monotonic):
        self._r = reproductor
        self._ej = ejecutores
        self._reloj = reloj
        self._candado = threading.RLock()
        self.listas: list = []                # [{"nombre": ..., "cues": [...]}]
        self.activa: Optional[str] = None
        self.actual = -1                      # índice de la cue en vivo (−1 = sin empezar)
        self._disparada_en = 0.0
        self._seguir = False                  # espera armada (no después de «Atrás»)

    # ---------------------------------------------------------- guardar / leer

    def cargar(self, datos: Optional[dict]) -> None:
        """Lee ``show["cues"]``; lo que no se entiende se descarta (no rompe el show)."""
        datos = datos or {}
        listas = []
        for x in list(datos.get("listas") or [])[:MAX_LISTAS]:
            try:
                nombre = limpiar_nombre(x.get("nombre"))
                if any(l["nombre"] == nombre for l in listas):
                    continue
                cues = []
                for i, c in enumerate(list(x.get("cues") or [])[:MAX_CUES]):
                    try:
                        cues.append(limpiar_cue(c, i))
                    except (ValueError, TypeError):
                        continue
                listas.append({"nombre": nombre, "cues": cues})
            except (ValueError, TypeError, AttributeError):
                continue
        with self._candado:
            self.listas = listas
            nombres = [l["nombre"] for l in listas]
            self.activa = datos.get("activa") if datos.get("activa") in nombres else (nombres[0] if nombres else None)
            self.actual = -1
            self._seguir = False

    def a_dict(self) -> dict:
        return {"activa": self.activa, "listas": self.listas}

    def _lista(self) -> Optional[dict]:
        return next((l for l in self.listas if l["nombre"] == self.activa), None)

    def cues(self) -> list:
        lista = self._lista()
        return lista["cues"] if lista else []

    def siguiente(self) -> Optional[int]:
        i = self.actual + 1
        return i if i < len(self.cues()) else None

    def estado(self) -> dict:
        """Para las pantallas: listas, cues de la activa y qué está en vivo."""
        with self._candado:
            sig = self.siguiente()
            restante = total = None
            if self._seguir and sig is not None and self.actual >= 0 and self.cues()[sig]["espera"]:
                total = self.cues()[sig]["espera"]
                restante = max(0.0, total - (self._reloj() - self._disparada_en))
            return {"listas": [l["nombre"] for l in self.listas], "activa": self.activa,
                    "cues": self.cues(), "actual": self.actual, "siguiente": sig,
                    "espera_restante": None if restante is None else round(restante, 2),
                    "espera_total": total}

    # ------------------------------------------------------------- edición

    def crear_lista(self, nombre: str) -> None:
        nombre = limpiar_nombre(nombre)
        if any(l["nombre"] == nombre for l in self.listas):
            raise ValueError(f"ya hay una lista «{nombre}»")
        if len(self.listas) >= MAX_LISTAS:
            raise ValueError(f"no se pueden tener más de {MAX_LISTAS} listas")
        with self._candado:
            self.listas.append({"nombre": nombre, "cues": []})
            self.elegir_lista(nombre)

    def elegir_lista(self, nombre: str) -> None:
        if not any(l["nombre"] == nombre for l in self.listas):
            raise ValueError(f"no existe la lista «{nombre}»")
        with self._candado:
            if nombre != self.activa:
                self.activa = nombre
                self.actual = -1
                self._seguir = False

    def renombrar_lista(self, nombre: str, nuevo: str) -> None:
        nuevo = limpiar_nombre(nuevo)
        lista = next((l for l in self.listas if l["nombre"] == nombre), None)
        if lista is None:
            raise ValueError(f"no existe la lista «{nombre}»")
        if nuevo != nombre and any(l["nombre"] == nuevo for l in self.listas):
            raise ValueError(f"ya hay una lista «{nuevo}»")
        with self._candado:
            lista["nombre"] = nuevo
            if self.activa == nombre:
                self.activa = nuevo

    def borrar_lista(self, nombre: str) -> None:
        with self._candado:
            self.listas = [l for l in self.listas if l["nombre"] != nombre]
            if self.activa == nombre:
                self.activa = self.listas[0]["nombre"] if self.listas else None
                self.actual = -1
                self._seguir = False

    def guardar_cues(self, nombre: str, cues: list) -> None:
        """Reemplaza las cues de una lista (la pantalla edita una copia y la manda entera)."""
        lista = next((l for l in self.listas if l["nombre"] == nombre), None)
        if lista is None:
            raise ValueError(f"no existe la lista «{nombre}»")
        limpias = [limpiar_cue(c, i) for i, c in enumerate(list(cues)[:MAX_CUES])]
        with self._candado:
            lista["cues"] = limpias
            if lista["nombre"] == self.activa:
                self.actual = min(self.actual, len(limpias) - 1)

    # ------------------------------------------------------------------ en vivo

    def go(self) -> list:
        """Pasa a la cue siguiente. Devuelve avisos (escena que ya no existe, etc.)."""
        with self._candado:
            if not self.cues():
                raise ValueError("la lista de cues está vacía")
            sig = self.siguiente()
            if sig is None:
                raise ValueError("ya estás en la última cue")
            return self._disparar(sig, saltando=False)

    def atras(self) -> list:
        with self._candado:
            if self.actual <= 0:
                raise ValueError("ya estás en la primera cue")
            avisos = self._disparar(self.actual - 1, saltando=True)
            self._seguir = False              # volver atrás no hace correr las esperas
            return avisos

    def ir(self, indice: int) -> list:
        with self._candado:
            if not 0 <= int(indice) < len(self.cues()):
                raise ValueError("esa cue no existe")
            return self._disparar(int(indice), saltando=True)

    # --- desde la línea de tiempo (linea.py): una cue de cualquier lista, por su número

    def buscar(self, lista: str, numero: str) -> Optional[tuple]:
        """(cue, índice) de la cue «numero» de la lista, o None."""
        l = next((x for x in self.listas if x["nombre"] == lista), None)
        if l is None:
            return None
        i = next((k for k, c in enumerate(l["cues"]) if c["numero"] == str(numero)), None)
        return None if i is None else (l["cues"][i], i)

    def disparar_de(self, lista: str, numero: str) -> list:
        """Dispara esa cue como un GO (sólo lo que dice). La lista pasa a ser la activa.
        La línea de tiempo lleva el reloj: la espera («entra sola») de la siguiente no corre."""
        with self._candado:
            encontrada = self.buscar(lista, numero)
            if encontrada is None:
                raise ValueError(f"no existe la cue {numero} en la lista «{lista}»")
            self.activa = lista
            avisos = self._disparar(encontrada[1], saltando=False)
            self._seguir = False
            return avisos

    def marcar(self, lista: str, numero: str) -> None:
        """Deja esa cue como la que está en vivo, sin tocar las luces (salto de la línea)."""
        with self._candado:
            encontrada = self.buscar(lista, numero)
            if encontrada is not None:
                self.activa = lista
                self.actual = encontrada[1]
                self._seguir = False

    def reiniciar(self) -> None:
        """Vuelve al principio sin tocar las luces: el próximo GO dispara la primera cue."""
        with self._candado:
            self.actual = -1
            self._seguir = False

    def revisar(self) -> Optional[list]:
        """Espera de la cue siguiente cumplida: la dispara sola. Devuelve los avisos si
        disparó (lista, quizá vacía) o None si no pasó nada. Se llama varias veces por segundo."""
        with self._candado:
            sig = self.siguiente()
            if not self._seguir or sig is None or self.actual < 0:
                return None
            espera = self.cues()[sig]["espera"]
            if not espera or self._reloj() - self._disparada_en < espera:
                return None
            return self._disparar(sig, saltando=False)

    def _disparar(self, indice: int, saltando: bool) -> list:
        """GO hacia adelante: sólo lo que dice la cue. Saltando (atrás / ir a): el estado
        que dejan todas las cues hasta ésa, incluidos los ejecutores que se prenden después."""
        cues = self.cues()
        cue = cues[indice]
        avisos = []
        if saltando:
            escena, bpm, ejecutores = "", None, {}
            for c in cues:                                   # los que la lista usa en algún lado
                for n in c["ejecutores"]:
                    ejecutores[n] = False
            for c in cues[:indice + 1]:
                escena = c["escena"] or escena
                bpm = c["bpm"] or bpm
                ejecutores.update(c["ejecutores"])
        else:
            escena, bpm, ejecutores = cue["escena"], cue["bpm"], cue["ejecutores"]

        r = self._r
        entrada, salida = cue["entrada"], cue["salida"]
        if escena == APAGAR:
            if r.activa is not None:
                r.detener_cola(quien=f"cue {cue['numero']}")
                r.detener(entrada, salida, quien=f"cue {cue['numero']}")
        elif escena:
            if r.activa is None or r.activa.nombre != r._nombre_actual(escena):
                try:
                    r.detener_cola(quien=f"cue {cue['numero']}")
                    r.activar(escena, entrada, salida, quien=f"cue {cue['numero']}")
                except ValueError:
                    avisos.append(f"Cue {cue['numero']}: no existe la escena «{escena}»")
        if bpm:
            r.bpm_auto = False                               # el BPM de la cue manda
            r.bpm = bpm
        for n, prender in ejecutores.items():
            try:
                e = self._ej.ejecutor(int(n))
            except ValueError:
                avisos.append(f"Cue {cue['numero']}: no existe el ejecutor {n}")
                continue
            if e.tipo == "vacio":
                if prender:
                    avisos.append(f"Cue {cue['numero']}: el ejecutor {n} está vacío")
            elif e.tipo == "escena":
                # un ejecutor de escena es un disparo: sólo si la cue no pone otra escena
                if prender and not saltando and not escena and e.datos.get("nombre"):
                    try:
                        r.detener_cola(quien=f"cue {cue['numero']}")
                        r.activar(e.datos["nombre"], entrada, salida, quien=f"cue {cue['numero']}")
                    except ValueError:
                        avisos.append(f"Cue {cue['numero']}: el ejecutor {n} tiene una escena que no existe")
            else:
                e.activo = prender
        self.actual = indice
        self._disparada_en = self._reloj()
        self._seguir = True
        return avisos

    # ------------------------------------------------------------- mensajes

    def atender(self, tipo: str, mensaje: dict) -> tuple:
        """Mensajes de la pantalla. Devuelve (avisos, hay_que_guardar_el_show)."""
        if tipo == "cue_go":
            return self.go(), False
        if tipo == "cue_atras":
            return self.atras(), False
        if tipo == "cue_ir":
            return self.ir(int(mensaje["indice"])), False
        if tipo == "cue_reiniciar":
            self.reiniciar()
            return [], False
        if tipo == "cues_guardar":
            self.guardar_cues(str(mensaje["lista"]), list(mensaje["cues"]))
        elif tipo == "cue_lista_crear":
            self.crear_lista(mensaje.get("nombre"))
        elif tipo == "cue_lista_elegir":
            self.elegir_lista(str(mensaje["nombre"]))
        elif tipo == "cue_lista_renombrar":
            self.renombrar_lista(str(mensaje["nombre"]), mensaje.get("nuevo"))
        elif tipo == "cue_lista_borrar":
            self.borrar_lista(str(mensaje["nombre"]))
        else:
            raise ValueError(f"mensaje de cues desconocido «{tipo}»")
        return [], True
