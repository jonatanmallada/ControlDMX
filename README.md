# ControlDMX

Consola de iluminación DMX para la PC, con **escenario 3D en vivo**. Hecha para manejar luces de
eventos (PAR LED, cabezas móviles, láseres) desde una notebook, con el aspecto y las funciones de
una consola profesional.

- **Escenas** automáticas (30, de tranquilas a bailables) en cola y en bucle, atadas al **BPM**
  (TAP o automático por micrófono), y **escenas propias** grabadas paso a paso.
- **Programador** por luz: color, intensidad, posición (con espejo), grupos y paletas.
- **Ejecutores**: 8 faders con flash, acciones de show, looks y **efectos** (ondas, círculos,
  barridos) con mitades, alternadas y espejo.
- **Escenario 3D**: el lugar, la tarima por módulos (cualquier forma), trípodes, torres y
  pórticos; las luces simuladas con los mismos valores que salen por DMX. Modo **Show** y **Diseño**.
- **Biblioteca** de equipos: crear y editar tipos de luz, importar perfiles de QLC+ y Open Fixture
  Library, medir la velocidad real del estrobo.
- **Controlador MIDI** (APC mini, nanoKONTROL2 o «aprender»), **Monitor** DMX, **deshacer**.

## ¿Con qué interfaces DMX funciona?

La consola manda **un universo DMX (512 canales)**. La salida y el puerto se eligen en la
ventana **Conexión** (tocando el estado de la barra de arriba); en «Automática» usa una
interfaz USB-DMX Pro si está enchufada y, si no, la Bluetooth.

### Probada con luces reales

| Interfaz | Cómo se conecta | Notas |
|---|---|---|
| **USB-RDM-DMX Bluetooth** (chip Jieli; la que maneja la app Android **RY-AI**; aparece como `RY-…`) | Bluetooth de la PC (puerto COM saliente) | El USB de la interfaz es sólo alimentación. Mientras el celular con RY-AI esté conectado, la PC no puede usarla. Con el **Wi-Fi en 2,4 GHz** el Bluetooth de muchas notebooks (comparten antena) se corta: usá Wi-Fi apagado o en 5 GHz, o un **adaptador Bluetooth USB externo** (probado: con uno externo anda sin cortes). |

### Compatibles (protocolo Enttec DMX USB Pro — sin probar con estos equipos)

Interfaces USB con microcontrolador propio que hablan el protocolo **Enttec DMX USB Pro**
(se detectan solas por el chip FTDI). Son las recomendadas para eventos: no dependen de la radio.

| Interfaz | Notas |
|---|---|
| **Enttec DMX USB Pro** / **DMX USB Pro Mk2** | En la Mk2, sólo el universo 1 |
| **DMXking ultraDMX Micro**, **ultraDMX2 PRO** | Modo compatible Enttec Pro |
| **Eurolite USB-DMX512 PRO** (interfaz y cable) | Versión **PRO** |
| Otras «USB DMX Pro compatible Enttec» | Preguntar al vendedor si usa el protocolo Enttec Pro |

### Por red: Art-Net (sin probar con un nodo real)

Cualquier nodo **Art-Net** (Enttec ODE, DMXking eDMX y similares). Se activa al abrir la consola
con `consola.py --artnet IP_DEL_NODO` (o `2.255.255.255` para todos) y `--artnet-universo N`.
Se manda además de la salida elegida.

### No funcionan

| Interfaz | Por qué |
|---|---|
| **Enttec Open DMX USB** y cables USB-DMX «baratos» sin microcontrolador (FTDI directo) | Necesitan que la PC genere la señal DMX con tiempos exactos; no están soportadas |
| **Eurolite USB-DMX512** sin «PRO», **uDMX**, **DMX4ALL** | Otros protocolos, no soportados |
| **sACN / E1.31** | No soportado (usar Art-Net) |
| Interfaces que sólo funcionan con su propia app o software | Protocolo cerrado |

¿Tenés otra interfaz? Si usa el protocolo Enttec Pro o Art-Net debería andar; si no, se puede
sumar una salida nueva en `controldmx/salidas.py`.

### Controladores MIDI (para manejar la consola, no son salida DMX)

**Akai APC mini** (mk1 y mk2) y **Korg nanoKONTROL2** con plantilla lista; cualquier otro con
**Aprender**. Funcionan con Chrome o Edge (Web MIDI), sin instalar nada.

## Control remoto: celular, VirtualDJ y OSC

Todo se configura en la ventana **Remoto** (barra de arriba) y queda guardado en `config.json`
(clave `remoto`). Lo que llega de afuera hace exactamente lo mismo que tocar la consola.

- **Celular o tablet**: en Remoto tocá **Permitir el celular** (la consola pasa a aceptar equipos
  de la red, sin reiniciar) y escaneá el **código QR** con el celular conectado al mismo Wi-Fi. Se
  abre `http://IP_DE_LA_PC:8765/movil`: estado (BPM, escena), escenas de la cola, favoritas
  (apretado largo) y todas, TAP, blackout, cues, los 8 ejecutores, gran master y un pad de posición
  para las cabezas elegidas. La primera vez Windows puede pedir permiso del firewall para Python
  (marcá «Redes privadas»).
- **VirtualDJ (OS2L)**: la consola escucha en TCP **7777** y se anuncia en la red
  (`_os2l._tcp`), así que VirtualDJ la encuentra solo (en sus opciones, `os2l` activado). Si no,
  poné en `os2lDirectIp` la dirección que muestra la ventana Remoto (p. ej. `127.0.0.1:7777`).
  Con cada golpe, el **BPM y la fase** de las escenas quedan exactos, sin micrófono. Botones
  (`os2l_button "nombre"`): `blackout`, `tap`, `go`, `atras`, `siguiente`, `parar`,
  `ejecutor 1`…`ejecutor 8`, `escena Nombre` o `escena 3`, o el nombre de una escena.
  Comandos (`os2l_cmd`): id 0 = gran master, 1 a 8 = fader del ejecutor.
- **OSC** (Companion / Stream Deck, TouchOSC, QLab…): UDP **9000**. Direcciones:
  `/dmx/blackout 1|0`, `/dmx/escena "nombre"`, `/dmx/escena/N`, `/dmx/escena/parar`, `/dmx/tap`,
  `/dmx/bpm 128`, `/dmx/velocidad 1.0`, `/dmx/ejecutor/N 1|0` (flash), `/dmx/ejecutor/N/nivel 0..1`,
  `/dmx/master 0..1`, `/dmx/cola/play|parar|siguiente`, `/dmx/cue/go`, `/dmx/cue/atras`.
  Acepta bundles; los botones que mandan 1 al apretar y 0 al soltar funcionan tal cual.

Sin «Permitir el celular», VirtualDJ y OSC escuchan sólo en esta PC (127.0.0.1). Para una sola
sesión: `consola.py --osc PUERTO --os2l PUERTO` (0 = apagado).

## Instalación (Windows)

1. Instalá **Python 3.10 o más nuevo** desde [python.org](https://www.python.org/downloads/),
   tildando *Add python.exe to PATH*.
2. Bajá este proyecto (botón verde **Code → Download ZIP**) y descomprimilo.
3. Doble clic en **`instalar.bat`**: crea el entorno, instala las librerías y deja el ícono
   **ControlDMX** en el escritorio.
4. Abrí ControlDMX con ese ícono: se abre en su propia ventana (Chrome o Edge).

Sin el ícono, también se abre con `.venv\Scripts\python.exe consola.py` en http://localhost:8765.
Para probar sin luces: `consola.py --sin-salida`.

## Primeros pasos

1. **Patch**: cargá tus luces y su dirección DMX (con **Biblioteca** creás los tipos que falten).
2. **Conexión**: elegí la interfaz.
3. **Escenario 3D → Armar el lugar**: ubicá estructuras y luces.
4. **Escenas**: elegí una o armá la cola. Tecla `?`: atajos de teclado.

## ⚠ Láseres

Nunca apuntes un láser a la altura de los ojos del público. Algunos láseres **no se apagan por
DMX**: tené a mano una zapatilla con interruptor. La consola avisa en pantalla cuando el perfil
del equipo lo indica.

## Pruebas

```
.venv\Scripts\python.exe -m unittest discover -s pruebas
```

## Créditos y licencias de terceros

- Protocolo de la interfaz Bluetooth: [JL_SPP-ProtocolLib-DMX](https://github.com/Tom-Rfid/JL_SPP-ProtocolLib-DMX)
  (licencia MIT, copia en `terceros/`).
- [three.js](https://threejs.org) (licencia MIT, en `web/vendor/three/`).
- Tipografía Barlow Semi Condensed (SIL Open Font License, en `web/fuentes/`).
