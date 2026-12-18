"""
Lanzador de ControlDMX: lo que abre el ícono del escritorio.

- Arranca la consola (consola.py) sin ventana negra y la vigila: si el servidor se cae,
  lo vuelve a levantar solo (queda anotado en registros\\lanzador.log).
- Abre la pantalla en su propia ventana, sin barras del navegador (Chrome o Edge en
  modo aplicación, con un perfil propio en .ventana\\ para que no se mezcle con el
  navegador de todos los días).
- Al cerrar esa ventana se cierra la consola: apaga las luces y desconecta la interfaz.
- Si la consola ya estaba abierta, sólo abre otra ventana.

Se ejecuta con pythonw.exe (sin consola). Para ver errores: registros\\lanzador.log.
"""

import logging
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PUERTO = 8765
URL = f"http://localhost:{PUERTO}/"
PERFIL = RAIZ / ".ventana"
NAVEGADORES = [
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
]
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)

(RAIZ / "registros").mkdir(exist_ok=True)
logging.basicConfig(filename=RAIZ / "registros" / "lanzador.log", level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)-7s %(message)s")
log = logging.getLogger("lanzador")


def servidor_vivo() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=1.5) as r:
            return r.status == 200
    except OSError:
        return False


def puerto_ocupado() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PUERTO)) == 0


def python_de_consola() -> str:
    """El python del entorno del proyecto (sin ventana)."""
    for nombre in ("pythonw.exe", "python.exe"):
        p = RAIZ / ".venv" / "Scripts" / nombre
        if p.exists():
            return str(p)
    return sys.executable


def arrancar_servidor() -> subprocess.Popen:
    salida = open(RAIZ / "registros" / "consola.log", "a", encoding="utf-8")
    proceso = subprocess.Popen([python_de_consola(), "consola.py", "--no-abrir"], cwd=RAIZ,
                               stdout=salida, stderr=subprocess.STDOUT, creationflags=SIN_VENTANA)
    log.info("consola arrancada (pid %s)", proceso.pid)
    return proceso


def esperar_servidor(segundos: float = 25) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if servidor_vivo():
            return True
        time.sleep(0.3)
    return False


def abrir_ventana():
    """Abre la consola como aplicación. Devuelve el proceso si es una ventana propia."""
    navegador = next((p for p in NAVEGADORES if p.exists()), None)
    if navegador is None:
        import webbrowser
        webbrowser.open(URL)
        log.warning("sin Chrome ni Edge: se abrió en el navegador predeterminado")
        return None
    PERFIL.mkdir(exist_ok=True)
    return subprocess.Popen([str(navegador), f"--app={URL}", f"--user-data-dir={PERFIL}",
                             "--no-first-run", "--no-default-browser-check", "--start-maximized",
                             "--disable-features=Translate", "--autoplay-policy=no-user-gesture-required"])


def ventana_abierta() -> bool:
    """¿Queda algún proceso del navegador usando el perfil de la consola?"""
    try:
        # sólo Chrome / Edge: esta misma consulta de PowerShell lleva la ruta del perfil en su
        # línea de comandos y se contaba a sí misma, así que nunca se veía la ventana cerrada
        consulta = ("Get-CimInstance Win32_Process | Where-Object { "
                    "($_.Name -eq 'chrome.exe' -or $_.Name -eq 'msedge.exe') -and $_.CommandLine -like '*" +
                    str(PERFIL).replace("'", "''") + "*' } | Measure-Object | Select-Object -ExpandProperty Count")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", consulta],
                           capture_output=True, timeout=15, creationflags=SIN_VENTANA)
        return int((r.stdout.decode(errors="ignore").strip() or "0")) > 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return True                                   # ante la duda, no cerrar nada


def main():
    log.info("—— lanzador ——")
    if servidor_vivo():
        log.info("la consola ya estaba abierta: sólo se abre otra ventana")
        abrir_ventana()
        return
    if puerto_ocupado():
        log.error("el puerto %s lo usa otro programa", PUERTO)
        return
    proceso = arrancar_servidor()
    if not esperar_servidor():
        log.error("la consola no respondió; ver registros\\consola.log")
    abrir_ventana()
    time.sleep(8)                                     # que el navegador termine de abrir
    reinicios = []
    while True:
        time.sleep(3)
        if proceso.poll() is not None:                # el servidor se cayó: levantarlo de nuevo
            log.error("la consola se cerró sola (código %s): se reinicia", proceso.returncode)
            reinicios = [t for t in reinicios if time.monotonic() - t < 60] + [time.monotonic()]
            if len(reinicios) > 5:
                log.error("se cayó más de 5 veces en un minuto: no se reinicia más")
                return
            cerrar_huerfana()
            proceso = arrancar_servidor()
            esperar_servidor()
            continue
        if not ventana_abierta():                     # se cerró la ventana: cerrar la consola
            log.info("ventana cerrada: se cierra la consola (apaga luces y desconecta)")
            cerrar(proceso)
            return


def cerrar(proceso: subprocess.Popen):
    """Pide al servidor que se cierre bien (deja las luces en reposo y manda el saludo de
    desconexión). Si no contesta, se corta el árbol entero: el python del .venv es sólo un
    lanzador que abre el python de verdad como proceso hijo, y terminar sólo el de afuera
    dejaba la consola andando sin ventana, con la interfaz tomada y las luces prendidas."""
    try:
        urllib.request.urlopen(urllib.request.Request(URL + "cerrar", method="POST"), timeout=5)
        proceso.wait(timeout=15)
    except Exception:
        terminar_arbol(proceso.pid)
        try:
            proceso.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proceso.kill()


def terminar_arbol(pid: int) -> None:
    """Termina el proceso y sus hijos (taskkill /T)."""
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10,
                       creationflags=SIN_VENTANA)
    except (OSError, subprocess.SubprocessError):
        pass


def cerrar_huerfana(segundos: float = 15) -> None:
    """Se cayó el proceso que vigilamos pero la pantalla sigue contestando: quedó la consola
    de verdad sin su lanzador (huérfana), con la interfaz tomada. Se le pide que se cierre
    bien (luces en reposo) antes de arrancar otra; si no, la nueva no puede abrir el puerto
    (pasó el 2026-12-18 11:30) y las dos se pelean por las luces."""
    if not puerto_ocupado():
        return
    log.error("quedó una consola huérfana en el puerto %s: se le pide que se cierre", PUERTO)
    try:
        urllib.request.urlopen(urllib.request.Request(URL + "cerrar", method="POST"), timeout=5)
    except Exception:
        pass
    limite = time.monotonic() + segundos
    while time.monotonic() < limite and puerto_ocupado():
        time.sleep(0.5)
    if puerto_ocupado():
        log.error("la consola huérfana no se cerró: el puerto %s sigue ocupado", PUERTO)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("error del lanzador")
