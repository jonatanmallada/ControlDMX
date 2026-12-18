@echo off
rem Instala ControlDMX en esta PC: entorno de Python, librerías y el ícono del escritorio.
rem Hace falta Python 3.10 o más nuevo (python.org, tildando «Add python.exe to PATH»).
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo No encontré Python. Instalalo desde https://www.python.org/downloads/ tildando "Add python.exe to PATH" y volvé a correr este archivo.
  pause
  exit /b 1
)

echo Creando el entorno de Python...
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 goto error

echo Instalando las librerías (aiohttp y pyserial)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error

echo Creando el ícono ControlDMX en el escritorio...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$r = (Resolve-Path '.').Path; $e = [Environment]::GetFolderPath('Desktop'); $s = (New-Object -ComObject WScript.Shell).CreateShortcut(\"$e\ControlDMX.lnk\"); $s.TargetPath = \"$r\.venv\Scripts\pythonw.exe\"; $s.Arguments = '\"' + $r + '\iniciar_controldmx.pyw\"'; $s.WorkingDirectory = $r; $s.IconLocation = \"$r\ControlDMX.ico,0\"; $s.Description = 'Consola de iluminación ControlDMX'; $s.Save()"

echo.
echo Listo. Abrí ControlDMX con el ícono del escritorio.
pause
exit /b 0

:error
echo.
echo Algo falló durante la instalación. Revisá los mensajes de arriba.
pause
exit /b 1
