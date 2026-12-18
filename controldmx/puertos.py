"""
Puertos COM de la PC y a qué equipo pertenece cada uno.

Un puerto Bluetooth de Windows («Serie estándar sobre el vínculo Bluetooth») trae en
su identificador la dirección del equipo remoto: con ella se busca el nombre con que se
vinculó (BTHPORT\\Parameters\\Devices\\<dirección>\\Name). Los puertos con dirección
000000000000 son entrantes o están sin asignar: no sirven para hablarle a la interfaz.

La interfaz USB-RDM-DMX se vincula con el nombre «RY-…» (p. ej. RY-A1096A-8D31).
Las interfaces USB-DMX Pro y los cables Open DMX usan chip FTDI (VID 0403); por el USB
no se distinguen. El uDMX no es un puerto COM (se busca con pyusb, ver salidas.py).
"""

import re
import subprocess
import sys
from typing import Optional

PREFIJO_INTERFAZ = "RY-"
VID_FTDI = 0x0403
_DIRECCION = re.compile(r"[&_]([0-9A-F]{12})_", re.IGNORECASE)
_CLAVE_DISPOSITIVOS = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices"


def _nombre_bluetooth(direccion: str) -> str:
    """Nombre con que se vinculó el equipo (vacío si no se sabe)."""
    if sys.platform != "win32":
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{_CLAVE_DISPOSITIVOS}\{direccion.lower()}") as k:
            crudo, _ = winreg.QueryValueEx(k, "Name")
        if isinstance(crudo, bytes):
            return crudo.split(b"\0")[0].decode("utf-8", errors="replace").strip()
        return str(crudo).strip()
    except OSError:
        return ""


def vinculados() -> list[dict]:
    """Equipos Bluetooth que Windows recuerda como vinculados (con cualquier adaptador)."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
        salida = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CLAVE_DISPOSITIVOS) as k:
            i = 0
            while True:
                try:
                    direccion = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                nombre = _nombre_bluetooth(direccion)
                salida.append({"direccion": direccion.upper(), "nombre": nombre,
                               "interfaz": nombre.upper().startswith(PREFIJO_INTERFAZ)})
        return salida
    except OSError:
        return []


def describir(device: str, descripcion: str, hwid: str, vid: Optional[int]) -> dict:
    """Ficha de un puerto a partir de lo que informa pyserial (separado para probarlo)."""
    ficha = {"puerto": device, "descripcion": descripcion, "tipo": "otro", "equipo": "",
             "direccion": "", "usable": True, "interfaz": False}
    if vid == VID_FTDI:
        ficha.update(tipo="usb", equipo="Interfaz USB-DMX (chip FTDI: Enttec Pro u Open DMX)", interfaz=True)
        return ficha
    if "BTHENUM" in (hwid or "").upper():
        ficha["tipo"] = "bluetooth"
        m = _DIRECCION.search(hwid)
        direccion = m.group(1).upper() if m else ""
        if not direccion or direccion == "0" * 12:
            ficha.update(usable=False, equipo="Sin equipo (puerto entrante o sin asignar)")
            return ficha
        ficha["direccion"] = direccion
        nombre = _nombre_bluetooth(direccion)
        ficha["equipo"] = nombre or f"Equipo {direccion}"
        ficha["interfaz"] = nombre.upper().startswith(PREFIJO_INTERFAZ)
    return ficha


def listar() -> list[dict]:
    """Todos los puertos COM, la interfaz primero."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    fichas = [describir(p.device, p.description or "", p.hwid or "", p.vid) for p in list_ports.comports()]

    def numero(f):
        m = re.search(r"\d+", f["puerto"])
        return int(m.group()) if m else 0
    return sorted(fichas, key=lambda f: (not f["interfaz"], not f["usable"], numero(f)))


def puerto_de_la_interfaz(fichas: Optional[list] = None) -> Optional[str]:
    """Puerto COM saliente de la interfaz Bluetooth RY-…, si Windows le asignó uno."""
    for f in fichas if fichas is not None else listar():
        if f["tipo"] == "bluetooth" and f["interfaz"] and f["usable"]:
            return f["puerto"]
    return None


_CONSULTA_RADIOS = (
    "Get-PnpDevice -Class Bluetooth -PresentOnly -Status OK | Where-Object { $_.InstanceId -like 'USB\\*' } | "
    "ForEach-Object { $c = (Get-PnpDeviceProperty -InstanceId $_.InstanceId "
    "-KeyName DEVPKEY_Device_InLocalMachineContainer).Data; \"$($_.FriendlyName)|$c\" }")


def leer_radios(texto: str) -> list[dict]:
    """Interpreta la salida de _CONSULTA_RADIOS (separado para probarlo)."""
    radios = []
    for linea in texto.splitlines():
        if "|" in linea:
            nombre, interna = linea.rsplit("|", 1)
            radios.append({"nombre": nombre.strip(), "interna": interna.strip().lower() == "true"})
    return radios


def radios_bluetooth() -> list[dict]:
    """Adaptadores Bluetooth funcionando. «interna» = viene dentro de la PC (en las
    notebooks suele compartir chip y antena con el Wi-Fi); un adaptador USB externo
    tiene su propia radio. Windows usa uno solo a la vez."""
    if sys.platform != "win32":
        return []
    try:
        hecho = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _CONSULTA_RADIOS],
                               capture_output=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return leer_radios(hecho.stdout.decode("utf-8", errors="ignore") or hecho.stdout.decode("cp850", "ignore"))
    except (OSError, subprocess.SubprocessError):
        return []


def abrir_en_windows(que: str) -> None:
    """Abre la pantalla de Windows para vincular equipos o para agregar puertos COM."""
    if sys.platform != "win32":
        raise OSError("sólo en Windows")
    if que == "bluetooth":
        subprocess.Popen(["explorer.exe", "ms-settings:bluetooth"])
    elif que == "puertos":
        # «Más opciones de Bluetooth», pestaña Puertos COM: Agregar… › Saliente › la interfaz
        subprocess.Popen(["rundll32.exe", "shell32.dll,Control_RunDLL", "bthprops.cpl,,2"])
    else:
        raise ValueError(f"no conozco la pantalla «{que}»")
