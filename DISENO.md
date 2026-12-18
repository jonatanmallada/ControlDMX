# ControlDMX — Diseño de la consola

Objetivo: una consola de iluminación propia que trabaje como una consola profesional
(patch, programador, cues, ejecutores, paletas, efectos), con salida por la interfaz
Bluetooth USB-RDM-DMX y abierta a otras salidas más adelante.

Es un diseño original: toma los **conceptos de trabajo** comunes a las consolas
profesionales (patch → selección → programador → grabar → reproducir), no la
apariencia ni los nombres de ninguna consola comercial.

---

## 1. Conceptos de una consola profesional

| Concepto | Qué es | En ControlDMX |
|---|---|---|
| **Biblioteca de equipos** | Qué canal hace qué en cada modelo y modo | JSON propio, importable desde Open Fixture Library |
| **Patch** | Qué equipo está en qué dirección DMX | Tabla equipo / número / modo / dirección / nombre |
| **Atributos** | Intensidad, color, posición, beam (gobo, foco, prisma…), control | Se trabaja por atributo, nunca por canal crudo |
| **Grupos** | Selecciones guardadas («todos los PAR», «cabezas izq.») | Botones de grupo |
| **Programador** | Lo que estás tocando ahora; tiene prioridad sobre todo | Selección + encoders + «Limpiar» |
| **Paletas / presets** | Valores con nombre (rojo, centro escenario, gobo 3) | Referencias: si cambia la paleta, cambian los cues que la usan |
| **Cue** | Foto de un estado con tiempos de fundido y demora | Grabar desde el programador |
| **Cue list** | Secuencia de cues con GO / BACK / PAUSA | Una por ejecutor |
| **Ejecutor (playback)** | Fader + botones que reproducen una cue list o un efecto | Página de ejecutores con faders |
| **Efectos** | Movimientos/cambios automáticos (seno, círculo, chase, arcoíris) | Generadores con velocidad, tamaño, fase y reparto entre equipos |
| **Mezcla HTP / LTP** | Intensidad: gana el más alto. Resto: gana el último | Motor de mezcla por atributo |
| **Gran master, blackout, flash** | Controles generales de intensidad | Siempre visibles |
| **Tap / BPM** | Tempo para efectos y chases | Tap manual; después, BPM del Mezclador DJ |
| **Archivo de show** | Todo lo anterior guardado junto | Un JSON por show, con respaldo automático |

## 1 bis. Escenario 3D (visualizador)

Pedido del usuario (2026-12-17): poder **armar el lugar con las luces en trípodes a
distancias reales y ver cómo quedaría en vivo**, antes de llevarlas.

- **Armado del lugar**: piso con medidas (ancho × fondo en metros), escenario, paredes
  opcionales; **trípodes** con altura regulable (y más adelante barras/truss T) ubicados
  por coordenadas o arrastrando; cada equipo se monta en un trípode con su orientación
  (colgado, apoyado, inclinación).
- **Simulación en vivo**: cada equipo dibuja su **haz** como un cono de luz con su
  color, intensidad, apertura y dirección (pan/tilt) reales, calculados desde el
  mismo universo que sale a las luces; manchas de luz en piso y paredes;
  niebla/humo regulable para ver los haces como en un show.
- **Datos físicos del equipo** (de la biblioteca): ángulo de apertura, recorrido de
  pan (p. ej. 540°) y tilt (p. ej. 270°), tamaño. Sin ellos, valores típicos editables.
- **En vivo, junto a la consola** (pedido 2026-12-17): el 3D no es una herramienta
  aparte; mientras se opera la consola (faders, GO, efectos) se ve al mismo tiempo
  cómo está quedando el show. Disposición: consola + 3D en la misma pantalla
  (3D grande arriba, controles abajo) o 3D a pantalla completa en un segundo monitor.
  El 3D se anima a 60 cuadros por segundo con el estado del motor (40 Hz),
  independiente de las 10 tramas/s de la interfaz Bluetooth.
- **Uso sin luces**: con la salida apagada se puede programar el show entero mirando
  el 3D (programación «offline») y después reproducirlo con las luces reales.
- **Vistas**: libre (girar/acercar), planta, frente y «desde el público».
- **Tecnología**: Three.js (licencia MIT) en el navegador; el núcleo le manda el
  estado por el mismo WebSocket que usa la consola.

## 2. Arquitectura

```
 ┌──────────── Navegador (pantalla completa, táctil) ────────────┐
 │  Patch · Programador · Ejecutores · Cues · Paletas · Efectos   │
 │  Escenario 3D (trípodes, haces, niebla)                        │
 └───────────────▲───────────────────────────────┬───────────────┘
                 │ WebSocket (estado en vivo)    │ comandos
 ┌───────────────┴───────────────────────────────▼───────────────┐
 │                  Núcleo en Python (servidor local)            │
 │  show (modelo) → programador / ejecutores / efectos           │
 │        → motor de mezcla HTP/LTP → universo de 512 canales    │
 └───────────────────────────────┬───────────────────────────────┘
                                 │
                 Salidas intercambiables (una o varias)
        Bluetooth JL_SPP (COM7) · Art-Net · sACN · Enttec USB Pro
```

- **Núcleo en Python**: ya tenemos la salida probada en Python; el cálculo es liviano.
- **Interfaz web local**: se ve en la PC en pantalla completa, se puede usar con
  pantalla táctil o desde una tablet en la misma red, y permite varias ventanas
  (programador en una pantalla, ejecutores en otra), como las consolas de verdad.
- **El motor calcula a 40 veces por segundo** y cada salida manda al ritmo que soporta.
- **Salidas intercambiables**: hoy Bluetooth; mañana Art-Net/sACN para nodos de red
  o una interfaz cableada, sin tocar el resto.

## 3. Limitación conocida de la interfaz Bluetooth

**Medido el 2026-12-17: 20 tramas/s parejas; a 25/s o sin pausa se satura y se
congela hasta 2 s.** La consola trabaja a 20 (el doble que la app). Texto original:
la app original manda **10 tramas por segundo**. A ese ritmo los fundidos largos
andan bien, pero los movimientos rápidos y los estrobos se ven «escalonados».
En la fase 0 se mide cuántas tramas por segundo acepta de verdad (prueba con
fundidos a 10, 20, 30 y 40 por segundo, mirando las luces). Si no sube, la consola
queda preparada para sumar una salida más rápida (Art-Net o Enttec) sin cambios.

## 4. Fases

Cada fase termina con algo usable y probado con las luces.

| Fase | Contenido | Resultado usable |
|---|---|---|
| **0. Motor** | Universo, mezcla, gran master, blackout, salida Bluetooth con reconexión, medición de tramas/s | Mover canales desde una pantalla simple de faders |
| **1. Patch** | Biblioteca de equipos (JSON propio + importación de Open Fixture Library), patch, vista de equipos | Ver tus luces por nombre, no por canal |
| **1 bis. Escenario 3D** | Armado del lugar con medidas, trípodes con altura, equipos montados; haces con color, intensidad, apertura y pan/tilt; niebla; vistas | Ver en pantalla cómo quedan las luces, con o sin equipos conectados |
| **2. Programador** | Selección por equipo y grupo, encoders por atributo, selector de color, pad de posición (pan/tilt), «Limpiar», resaltar | Manejar cualquier equipo a mano |
| **3. Cues y ejecutores** | Grabar / actualizar / borrar, tiempos de fundido y demora, cue lists, GO / BACK / PAUSA, página de ejecutores con faders, flash | Armar y pasar un show |
| **4. Paletas y grupos** | Paletas de color, posición y beam por referencia; grupos | Shows rápidos de programar y fáciles de corregir |
| **5. Efectos** | Seno, círculo, chase, arcoíris, estrobo; velocidad, tamaño, fase, reparto; tap y BPM | Shows con movimiento |
| **6. Show y robustez** | Guardar / abrir / respaldo automático, deshacer, varias ventanas, atajos de teclado | Uso en vivo confiable |
| **7. Controladores** | Controladores MIDI con faders y botones; BPM y golpes desde el Mezclador DJ | Manejo físico y sincronizado con la música |

## 5. Datos que se necesitan del usuario

- Equipos que tiene: **marca, modelo, modo DMX (cantidad de canales) y dirección**.
  Con eso se arma su biblioteca y el patch inicial para la fase 1.
- Para el escenario 3D: medidas típicas del lugar y altura de los trípodes
  (si no, se arranca con un ejemplo editable).

## 6. Decisiones pendientes de verificar

- Licencia de los datos de Open Fixture Library antes de incluir perfiles en el proyecto
  (si no se pueden copiar, se importa el perfil que el usuario descargue).
- Tramas por segundo reales de la interfaz Bluetooth (fase 0).

## Fuentes

- Protocolo de la interfaz: https://github.com/Tom-Rfid/JL_SPP-ProtocolLib-DMX (MIT)
- Formato de perfiles de equipos: Open Fixture Library (https://open-fixture-library.org)
