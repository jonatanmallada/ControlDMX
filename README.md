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

### Por red: Art-Net y sACN (sin probar con un nodo real)

Cualquier nodo **Art-Net** o **sACN (E1.31)** (Enttec ODE, DMXking eDMX y similares). Se elige
por universo en la ventana **Conexión** (ver «Varios universos»). Para Art-Net también sigue
andando `consola.py --artnet IP_DEL_NODO --artnet-universo N` (sólo esa vez, universo 1).

### Varios universos (hasta 8 × 512 canales)

- Cada luz del **Patch** tiene universo y dirección. Se escribe `17` (universo 1) o `2.17`
  (universo 2, canal 17). Los shows viejos quedan todos en el universo 1, sin tocar nada.
- **Canales**, **Monitor** y el mapa del **Patch** tienen un selector de universo (los que tienen
  luces se marcan).
- En **Conexión › Universos** se elige qué sale por cada uno: la interfaz principal
  (Bluetooth/USB, un solo universo) lleva siempre el universo 1; **Art-Net** (IP y universo de red,
  desde 0) y/o **sACN** (IP vacía = multicast 239.255.x.x, universo 1–63999 y prioridad 0–200)
  pueden ir en cualquiera. Se guarda en `config.json` (`universos` y `sacn_cid`, el identificador
  fijo de esta instalación ante los nodos sACN).
- Escenas, efectos, ejecutores, programador, flash, gran master, apagón y el 3D funcionan en todos.

### No funcionan

| Interfaz | Por qué |
|---|---|
| **Enttec Open DMX USB** y cables USB-DMX «baratos» sin microcontrolador (FTDI directo) | Necesitan que la PC genere la señal DMX con tiempos exactos; no están soportadas |
| **Eurolite USB-DMX512** sin «PRO», **uDMX**, **DMX4ALL** | Otros protocolos, no soportados |
| Interfaces que sólo funcionan con su propia app o software | Protocolo cerrado |

¿Tenés otra interfaz? Si usa el protocolo Enttec Pro, Art-Net o sACN debería andar; si no, se puede
sumar una salida nueva en `controldmx/salidas.py`.

### Controladores MIDI (para manejar la consola, no son salida DMX)

**Akai APC mini** (mk1 y mk2) y **Korg nanoKONTROL2** con plantilla lista; cualquier otro con
**Aprender**. Funcionan con Chrome o Edge (Web MIDI), sin instalar nada.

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
