# ControlDMX frente a las consolas profesionales

Análisis del 2026-12-18. Se compararon grandMA3 (MA Lighting), ChamSys MagicQ, ETC Eos,
Avolites Titan y Hog 4, más las herramientas para DJ (SoundSwitch, rekordbox Lighting,
Engine Lighting, Lightkey, MaestroDMX, QLC+). Fuentes: manuales y páginas oficiales (las
direcciones están en la investigación guardada en la conversación). Lo marcado como
«estándar» lo tienen las cinco consolas.

## 1. Qué tienen las consolas profesionales y dónde estamos

| Área | Las profesionales | ControlDMX hoy | Falta |
|---|---|---|---|
| Biblioteca de equipos | Editor de equipos; importan GDTF (MA3) y MVR | Biblioteca con editor en pantalla, modos, partes (celdas), tramos | Importar perfiles de QLC+ / Open Fixture Library / GDTF |
| Patch | Direcciones, varios universos, Art-Net/sACN, RDM | Patch con mapa, agregar/quitar luces, 1 universo, Bluetooth y USB-DMX Pro | Art-Net/sACN (nodos de red), varios universos, RDM |
| Selección y programador | Grupos, orden de selección, abanico (MAtricks en MA3), resaltar, ciego | Faders por canal | **Programador por luz** (color, intensidad, posición con controles grandes), grupos, abanico |
| Paletas | Paletas referenciadas de color/posición/haz | Paletas fijas dentro de las escenas automáticas | **Paletas propias referenciadas** |
| Cues / listas | Seguimiento (tracking), tiempos por atributo, seguir/esperar, bucles | Escenas propias grabadas por pasos (duración + fundido) y cola en bucle | Tiempos por atributo, ir a paso, bucles parciales |
| Reproducción | Ejecutores con faders, páginas, flash/swap, HTP/LTP, prioridades, masters de velocidad | Gran master, blackout, flash por canal, fundido entre escenas, velocidad | **Ejecutores** (faders de escena), master por grupo, flash de escena |
| Efectos | Motor de efectos con formas de onda, por pasos, reparto entre luces, pixel mapping | Coreografías con momentos (color/luz/movimiento/estrobo/láser) | **Efectos editables** (seno, sierra, cuadrada, azar) con reparto y fase |
| Tempo | Tap, BPM por audio (MA3, MagicQ), timecode, MIDI clock; Link sólo en Onyx/Lightkey | TAP | **BPM automático por micrófono**, MIDI clock, Ableton Link |
| Control externo | OSC, MIDI, apps remotas, multiusuario | Pantalla web, varias ventanas a la vez | **Controlador MIDI** (tipo APC mini) con luces, OSC, modo tablet |
| Visualización | 3D integrado con humo (MA3), MVR | 3D con haces, humo, trípodes arrastrables, posiciones en la T | Vista 2D rápida, importar MVR |
| Flujo de trabajo | Línea de comandos, deshacer, macros, vistas propias | Todo por pantalla, guardado automático | **Deshacer**, versiones del show |
| Confiabilidad | Consola de respaldo en vivo | Reconexión automática, salida automática USB → Bluetooth, aviso de Wi-Fi, registro | Monitor DMX con gráfico de cortes, «mantener último look» |
| Para DJ | (sólo herramientas DJ) análisis de frases, autoloops, rekordbox/Serato | 30 coreografías, escenas en bucle | **Detección de subidas y drops por audio**, OS2L / Pro DJ Link |

## 2. Prioridades para un DJ con 5 luces (orden recomendado)

1. **Programador por luz**: tocar una luz en el 3D o en una lista y manejarla con selector de color, intensidad y un pad de posición (sin buscar canales).
2. **BPM automático por micrófono** (y MIDI clock): las bailables se ajustan solas al tema.
3. **Ejecutores**: una fila de faders y botones de escena para mezclar en vivo (flash de estrobo, blackout de grupo, ráfaga de color).
4. **Efectos editables** con reparto entre luces (abanico) y fase.
5. **Paletas propias** (colores y posiciones favoritas) referenciadas por las escenas propias.
6. **Controlador MIDI** con luces de estado.
7. **Monitor DMX** y prueba por canal para armar rápido en el lugar.
8. **Deshacer** y versiones del show.
9. **Importar perfiles** de QLC+/Open Fixture Library.
10. **Art-Net/sACN** para sumar luces por red.

## 3. Más allá de las profesionales

- **Escucha la música y reacciona sola**: detectar subidas, drops y cortes desde el micrófono
  y cambiar de energía (Tranqui → Rápida → Bailable) sin canciones preanalizadas. Hoy sólo lo
  promete MaestroDMX; SoundSwitch/rekordbox necesitan los temas analizados de antemano.
- **Grabar la noche**: un modo que registra todo lo que tocaste en vivo como una línea de
  tiempo reproducible.
- **Fotos de looks en un toque** (ya existe «Foto de la salida») con bancos para disparar en vivo.
- **Asistente de perfiles**: armar el perfil de una luz desde la foto de la tabla del manual y
  probar canal por canal (hoy existe la parte de prueba guiada).
- **Compensación de demora**: medir el retraso del Bluetooth/audio para que los flashes caigan en el golpe.
- **Seguridad**: límite de estrobo por fotosensibilidad, láser que nunca baja al público
  (ya existe en las escenas), humo con límite de tiempo.
