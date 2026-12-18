# ControlDMX

Control de luces DMX desde la PC con la interfaz **USB-RDM-DMX** por Bluetooth
(chip Jieli, la misma que maneja la app Android **RY-AI**).

## La interfaz

- Se empareja por Bluetooth: aparece como `RY-A1096A-8D31`.
- Windows crea dos puertos COM; el que se usa es el **saliente**: **COM7** en esta PC.
- El USB de la interfaz es sólo alimentación: por cable Windows no la ve.
- Mientras la app RY-AI del celular esté conectada, la PC no puede usarla (y al revés).

## Protocolo

Tomado de [JL_SPP-ProtocolLib-DMX](https://github.com/Tom-Rfid/JL_SPP-ProtocolLib-DMX)
(licencia MIT, copia en `terceros\`), que descompiló la app RY-AI:

1. Al conectar: `BB 99 77 01 77 99`.
2. Cada 100 ms, una trama de 521 bytes: `00 'K' 'T' escena velocidad`,
   los 512 canales cifrados con una tabla de sustitución, `clave contador 'T' 'K'`.
3. Al desconectar: `BB 77 99 10 99 77 00 55`.

Un solo universo (512 canales). RDM y escenas guardadas en la interfaz están
sin verificar por el autor.

## Estado

- 2026-12-17: **probado con las luces reales**, prenden y apagan desde la PC.
  La primera conexión tarda unos segundos en estabilizarse; después sale a 10 tramas/s.

- Velocidad medida (`medir_velocidad.py`): **20 tramas/s parejas** (un cambio llega en ≤ 50 ms).
  A 25/s o sin pausa la interfaz se satura y se congela hasta 2 s, por eso el tope es 20.

## Abrirla (lo normal)

Doble clic en el ícono **ControlDMX** del escritorio (`iniciar_controldmx.pyw`):

- arranca la consola sin ventana negra y la abre en **su propia ventana** (Chrome o Edge en
  modo aplicación, con un perfil aparte en `.ventana\`);
- si el servidor se cae, lo levanta de nuevo solo;
- **al cerrar esa ventana se cierra la consola**: apaga las luces y desconecta la interfaz;
- si ya estaba abierta, sólo abre otra ventana.

Registros: `registros\lanzador.log`, `registros\consola.log` y `registros\enlace.log`.
El ícono se rehace con `herramientas\crear_icono.py`.

La salida (Bluetooth / USB / sin salida) y el puerto se eligen tocando el estado de la barra de
arriba (ventana **Conexión**); queda guardado en `config.json`. Atajos de teclado: tecla `?`.

## Uso desde la línea de comandos

```
.venv\Scripts\python.exe consola.py                      # consola con la salida de config.json
.venv\Scripts\python.exe consola.py --sin-salida         # sólo pantalla, sin luces
.venv\Scripts\python.exe consola.py --red                # permite abrirla desde una tablet
.venv\Scripts\python.exe -m unittest discover -s pruebas -t .   # pruebas automáticas
```

Se abre en http://localhost:8765. Al cerrar (Ctrl+C) apaga las luces y desconecta.
En la pantalla: arrastrar fader (Shift = fino), rueda, doble toque 0 ↔ FL, FLASH
mientras se mantiene, tecla B = blackout, flechas = banco anterior/siguiente.

## Pestañas

- **Escenas**: 30 escenas automáticas (10 paletas × Tranqui / Rápida / Bailable), todas
  las luces con el mismo color. Tempo con TAP (o tecla T), velocidad, fundido entre
  escenas y una **cola** que se pasa sola, **en bucle** si se tilda. Los faders que estén
  arriba de 0 mandan sobre la escena.
- **Canales**: faders por canal, con la luz y la función de cada uno, y qué hace el tramo actual.
- **Escenario 3D**: el lugar con la barra T y las luces simuladas en vivo; «Ventana aparte»
  para un segundo monitor.
- **Patch**: direcciones, qué configurar en cada luz y el **asistente de mapeo** para luces
  sin tabla de canales (Double-Face).

## Estabilidad del enlace Bluetooth

Sólo se manda cuando algo cambia, a 8 tramas/s como máximo (elegible 5/8/10/15). Si se
atora baja sola; si se traba 3 s se reconecta. Registro en `registros\enlace.log`.

## Estructura

- `consola.py` — arranca la consola.
- `controldmx\` — núcleo: `motor.py` (mezcla, gran master, blackout, flash),
  `salidas.py` (Bluetooth con reconexión), `servidor.py` (pantalla por WebSocket).
- `web\` — pantalla de la consola (tipografía Barlow Semi Condensed, licencia OFL).
- `pruebas\` — pruebas automáticas.
- `medir_velocidad.py` — mide cuántas tramas/s acepta la interfaz (luces apagadas).
- `prueba_conexion.py` — prueba corta: conecta, prende, apaga, desconecta.
- `terceros\JL_SPP-ProtocolLib-DMX-main\` — librería original (no se modifica).
- `.venv\` — Python con pyserial.
