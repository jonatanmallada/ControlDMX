# ControlDMX

Consola de iluminación DMX para la PC, con **escenario 3D en vivo**. Hecha para manejar luces de
eventos (PAR LED, cabezas móviles, láseres) desde una notebook, con el aspecto y las funciones de
una consola profesional.

- **Escenas** automáticas (200, de tranquilas a bailables, filtrables por energía, velocidad,
  estilo / ocasión y color) en cola y en bucle, atadas al **BPM**
  (TAP o automático por micrófono), y **escenas propias** grabadas paso a paso.
- **Programador** por luz: color, intensidad, posición (con espejo), grupos y paletas.
- **Ejecutores**: 8 faders con flash, acciones de show, looks y **efectos** (ondas, círculos,
  barridos) con mitades, alternadas y espejo.
- **Escenario 3D**: el lugar, la tarima por módulos (cualquier forma), trípodes, torres,
  pórticos y truss (recto, en L, aro, semiaro y escenario con techo); las luces simuladas con
  los mismos valores que salen por DMX. Modo **Show** y **Diseño**.
  - **Objetos del salón** (Armar el lugar › Objetos): cabina de DJ, line array, sub, pantalla
    LED, pista iluminada (toma el color de las luces), escalera, personas, músicos, grupos de
    público y mesas con mantel. Son decorativos: se eligen, mueven y giran como las estructuras.
  - **Gobos**: si el tipo de luz tiene canal `haz.gobo`, la mancha en el piso muestra un dibujo
    (uno por tramo del canal) y gira con `haz.gobo_giro`.
  - **Un modelo por tipo de equipo** (ver «Modelos 3D de los equipos» más abajo): cabezas spot,
    wash y beam, escáner, derby, moonflower, bola espejada, estrobo, blinder, luz negra,
    lámpara, máquina de humo / hazer / burbujas y chispero frío, cada uno con sus canales.
  - **Uplight**: en Armar el lugar › Luces, lado **En el piso**: la luz queda apoyada en el piso
    delante de esa posición de la estructura (60 cm hacia donde mira la posición).
  - **Calidad Auto / Básica / Alta / Ultra** (barra del 3D). **Auto** (de fábrica) la elige
    según la tarjeta de video (integrada o Intel → Básica; dedicada → Alta; RTX 3060 o más,
    RX 6700 o más, Apple M Pro/Max → Ultra) y una prueba de cuadros por segundo los primeros
    segundos; queda recordada. Si el 3D anda a menos de 20 cuadros/s durante 6 s, baja sola un
    nivel y avisa. Básica: sin sombras ni reflejo, piso satinado. Alta: sombras, reflejo del piso
    a media resolución, niebla en los haces y halo en las lentes. Ultra: más focos con sombra y
    más suaves, reflejo entero, halo y núcleo brillante en los haces.
  - **Haces en el humo**: el control **Humo** decide cuánto se ven los haces en el aire (sin
    humo, casi nada: sólo cerca de la lente y donde pegan). Más brillo por el medio del haz,
    se apagan con la distancia y, en Alta/Ultra, niebla que se mueve despacio.
  - **Piso, paredes y techo**: el piso refleja los haces y la pantalla LED (Alta/Ultra); las
    luces pegan en las paredes y en el **techo** del lugar (Lugar › «Con techo»).
  - **Ventana aparte** (proyector o 2.º monitor; si el navegador ya dio permiso de pantallas,
    se abre en la otra pantalla), **Pantalla completa** (Esc vuelve) y **En la otra pantalla**
    (si hay dos pantallas). En la ventana aparte y en pantalla completa la barra se esconde sola.
  - **Con el mouse**: doble clic sobre una luz = la marca con contorno naranja y la elige en el
    programador; doble clic en el vacío = vuelve a la vista del público; **rueda** sobre la
    estructura u objeto elegido (o sobre una luz marcada) = sube o baja su altura (Shift: de a
    2 cm); **mantener apretado 1 s** el piso = las cabezas elegidas apuntan ahí y siguen al mouse
    hasta soltar. Al arrastrar, lo que se mueve se pega a la línea de los otros (guía punteada),
    los truss se **enganchan punta con punta** (a escuadra o en línea, a la misma altura) y los
    **subs se apilan** (se arrastra la pila entera) o se alinean al costado. **Alt** = suelto.
  - **Escenario de truss con techo**: a dos aguas, plano, de arco o sin techo.
  - **Pantalla LED con logo**: «Subir logo…» (PNG, JPG, WebP; se achica a 1024 px y se guarda
    dentro del show), con o sin colores detrás. La pantalla tira su color al salón.
- **Biblioteca** de equipos: crear y editar tipos de luz, importar perfiles de QLC+ y Open Fixture
  Library, medir la velocidad real del estrobo.
- **Cues con GO**: listas de momentos por evento (boda, XV, obra) que en vivo se pasan con
  la barra espaciadora.
- **Controlador MIDI** (APC mini, nanoKONTROL2 o «aprender»), **Monitor** DMX, **deshacer**.

## Las 200 escenas automáticas (2026-12-19)

Las 30 de siempre (mismo nombre y orden; los nombres viejos y las colas guardadas siguen
andando) se rehicieron con más momentos y efectos, y se sumaron 170 (`controldmx/escenas_catalogo.py`):

- **58 pensadas una por una**: ocasiones (bienvenida, cena, casamiento: entrada de los novios,
  vals, primer baile, torta, brindis; XV: entrada, vals, cambio de vestido, fiesta), estilos
  (cumbia, cuarteto, reggaetón, cachengue, electrónica: house, techno, trance, drop; rock, pop,
  carnaval: murga, batucada, comparsa; cierre de fiesta) y **Sólo láser** (5): los láseres
  de las puntas de la doble cabeza (rojo y verde, giran con los cubos) y el K800, con los
  PAR, la Double-Face y los LED de la doble cabeza en 0 (la intensidad general de la doble
  cabeza queda arriba, sin ella sus láseres no prenden).
- **112 en familias por color**: 8 ideas × 14 colores (rojo, ámbar, amarillo, verde, cian,
  azul, violeta, rosa, blanco y rojo y azul, azul y blanco, verde y violeta, ámbar y celeste,
  rosa y cian), con la coreografía corrida según el color para que no sean copias:
  **Para cantar** (Tranqui: color fuerte y sólido en los PAR y el mismo en las dos caras y en
  los dos cubos, cabezas despacio para muchos lados, sin flash; láser apagado o respirando),
  **Balada**, **Ola**, **Movida**, **Pulso**, **Fiesta**, **Color y flash** (color definido y
  sólido → flash marcado → color → flash en blanco, por frases de 8 tiempos, con mucho
  movimiento para todos lados) y **Láser**.

Cada escena trae como datos su **estilo**, su **color principal** (y los colores que tiene) y
su **velocidad** (Tranqui · Media · Rápida · A fondo). En la pestaña **Escenas**: búsqueda
por nombre (sin importar tildes), filtros por energía, velocidad, estilo y color, **favoritas**
(☆ en cada tarjeta, quedan en el navegador), agrupar por energía / estilo / color /
velocidad y «+ Estas a la cola» (agrega todas las que se ven). **Al ritmo** suma los filtros
**Estilo** y **Color**; con un **Género de la noche** prefiere los estilos que le van (cumbia →
Cumbia, Cachengue, Fiesta…) y nunca elige «Sólo láser» si no se lo piden.

### Lo que puede hacer cada momento

- **Color**: suave · dúo · ola · golpe · alternado · espejo · acento · unísono · arcoíris ·
  fuego · blanco · **sólido** (un color en todas) · **sólido de dos** (dos que contrastan,
  pares e impares) · **tono** (el color y su vecino) · **cadena** (los colores corren de luz
  en luz) · **destello** (blanco en cada tiempo) · negro (sólo láser).
- **Luz**: fija · respira · velas · ola · persecución · ping-pong · golpe · contratiempo ·
  latido · dembow · subida · relámpago · apagón · alterna · **apagón al 1** (medio tiempo
  negro antes de cada frase) · **corcheas** · **cascada** · **clave** 3-2 · **cuarteto**
  (tunga-tunga) · **batucada** · **redoble** que se acelera · **flash** (por intensidad,
  también en luces sin estrobo).
- **Movimiento**: ola · círculo · abanico · cruce · ballyhoo · tempo · techo-piso · **ocho** ·
  **espejo** izquierda/derecha · **encuentro** (se juntan en un punto y se abren) ·
  **barrido** sincronizado · **péndulo** · **rebote** · **saltos** · **subir** al techo antes
  del drop · **abanico al golpe** · **amplio** (en cada compás cada cabeza hace otro dibujo:
  horizontal, vertical, diagonal o curva, cada una para su lado).
- **Estrobo**: además de los de antes, **en el 1**, **en el contratiempo**, **redoble** en el
  último compás y **flash** todo el momento.
- **Láser (K800)**: además de los de antes, **figura en cada golpe**, **onda** (va y viene a
  tempo), **respira**, **redoble** de estrobo y **cruce** de punta a punta; siempre en manual
  (nunca sus programas), sin subir ni bajar.
- **Cubos de la doble cabeza**: seguir · giro lento / rápido · **se abren en V** · **se
  cruzan** · **cambian de lado en cada golpe**.
- **Dos caras / dos cubos por separado** (Double-Face cara 1 beam y cara 2 wash; cubos de la
  doble cabeza): igual · contraste · vecino · blanco · **alterna** (una cara por tiempo) ·
  apagada. Sirve para cualquier luz con dos partes de color que no sean píxeles.
- **Remate** del momento: apagón en el último medio tiempo o golpe de blanco.
- **Láseres de las puntas** (doble cabeza, probados 2026-12-19: canal 11 rojo, 18 verde;
  0–9 apagado, 10–127 flash, 128–255 intensidad): automático según la energía (apagados en
  las tranquilas, latido o rojo/verde alternando en las bailables, flash cuando la escena
  tira estrobo) o fijo · alterna · golpe · estrobo · respira. En el 3D salen de la punta de
  cada cubo, giran con él y tienen su color.

Límites que respetan todas (las pruebas recorren las 200 con las luces reales): Double-Face
canal 5 ≤ 249, 16 ≤ 7, 17 < 250 y tilt en posición (≤ 127); ningún programa interno ni macro
en ninguna luz; K800 siempre en manual con tamaño manual y sin dibujo gradual.

## Paletas y transiciones de las escenas automáticas

Cada escena tiene su propia paleta (`PALETAS` en `controldmx/escenas.py`),
pensada para su estilo: **tranquilas** con blancos cálidos en Kelvin, ámbar y pasteles
(Atardecer dorado, Velas, Brasas, Glaciar); **románticas** en rojo, rosa y 1800–2200 K
(Velas, Latido, Lounge neón); **bailables** saturadas en pares complementarios (Cumbia: ámbar
contra celeste y fucsia contra verde); **electrónicas** con blanco frío y luz negra (Rave,
Techno blanco, Pulso violeta, Ventisca); **latinas** (Cumbia, Selva, Carnaval, Fiesta
tropical, Reggaetón) y **rock** (Choque, Fuego: rojo contra azul y blanco). Un color de
paleta puede ser `#rrggbb`, `k3200` (blanco de esa temperatura) o `uv` (luz negra).

- Todo pasa por la mezcla central: en una luz RGBW/RGBA/UV los blancos salen por el LED
  blanco, los naranjas por el ámbar y la luz negra por el UV; en un **PAR RGB solo** (Proton)
  los blancos se arman con R+G+B y la luz negra se ve violeta profundo.
- Los colores se reparten entre las luces (pares que contrastan, degradés, mitades): nunca
  quedan todas del mismo color salvo a propósito (subidas en unísono antes del golpe,
  relámpagos y techno en blanco, y el blanco de «acento» en el 1 de cada compás).
- **Transiciones según el tempo**: tranquilas con fundidos largos y un compás de fundido
  (color, nivel y posición) al pasar de un momento al otro; rápidas con cambio en el golpe
  y fundido de ¼ de tiempo; bailables con corte seco en el golpe y cambio de momento en el 1.
- Los nombres viejos («Océano · Tranqui») siguen llevando a la misma escena.
- **Cabezas inclinadas**: `tilt_base` del montaje ahora descuenta la **inclinación** (la misma
  geometría de «Un solo punto» y del 3D, `apuntar.compensar_inclinacion`): la cabeza apunta
  adonde apuntaría derecha. Exacto en la Double-Face y en cabezas de ejes derechos; en la
  doble cabeza con ejes a 30° el plano de cada cubo gira con el cuerpo y queda un error que
  ningún pan/tilt corrige (~12° con 25° de inclinación, antes ~25°). También lo usan los
  botones «Cabezas al público / al techo» de los ejecutores.

## Barras LED y matrix por píxel

En la Biblioteca hay perfiles genéricos de **barra LED de 8 y de 12 píxeles RGB** y de
**matrix 3×3 RGB** (un canal rojo, verde y azul por píxel, celdas «Píxel 1», «Píxel 2»…; la
disposición va en `fisico.pixeles`, p. ej. `{"columnas": 3, "filas": 3}`). En el 3D cada
píxel se ve con su color y su haz.

- **Efectos** (ejecutores): «Barras LED y matrix» elige cómo se recorren: **todas en una
  línea** (los píxeles de todas las barras, de izquierda a derecha, son una sola tira larga),
  **cada barra su línea** o **cada barra entera** (la barra es una luz más, como antes).
  Persecución, ola, arcoíris y dos colores corren por los píxeles; en la matrix, por columnas.
  Las barras colgadas o de espaldas se recorren al revés para que el efecto siga yendo de
  izquierda a derecha.
- **Escenas automáticas**: las barras toman el color de la escena con un degradé hacia el
  siguiente color de la paleta y un brillo que corre por los píxeles (ola suave en las
  tranquilas, cometa en las rápidas, rebote al tempo en las bailables).

## PAR LED: color, temperatura, dimmer y 3D

Todo lo que pone color (escenas, barras, ejecutores, «Al ritmo» y el programador) pasa por
una sola mezcla de color (`controldmx/luz.py`; el 3D hace la misma cuenta al revés en
`web/luz.js`). Así un mismo color se ve igual en un PAR RGB, RGBW, RGBA o RGBWA+UV:

- **Mezcla**: la parte blanca del color va al LED **blanco** (si la luz lo tiene; si no,
  sale de R+G+B), los naranjas y amarillos cálidos usan el **ámbar**, los amarillos verdosos
  la **lima**, y los violetas de las escenas suman **UV**. Antes las escenas restaban el
  blanco aunque la luz no tuviera LED blanco: en un PAR RGB las escenas blancas (Techno
  blanco, Tormenta…) quedaban **apagadas** y los pasteles, desteñidos.
- **Programador**: rueda de color (tono y saturación), colores rápidos, selector exacto,
  **blanco por temperatura** (Vela 2200 K … Frío 8000 K y una barra de 2000 a 10000 K),
  **UV / luz negra** (simulado con violeta si la luz no tiene UV) y «LED uno por uno».
  Funciona igual para cualquier PAR elegido.
- **Dimmer virtual**: en una luz sin canal de intensidad (PAR RGB de 3 canales, barras) la
  intensidad del programador y de las escenas escala los colores.
- **Corrección de color por tipo de luz** (Biblioteca › Color y dimmer, o en el perfil):
  `fisico.ganancia` = `{"rojo": 1, "verde": 0.8, "azul": 0.9}` (0 a 1: bajá el LED que
  sobra si el blanco tira a un color), `fisico.blanco_k` (temperatura del LED blanco, para
  los PAR con blanco cálido) y `fisico.curva_dimmer` = `"lineal"` o `"cuadratica"` (suave:
  más recorrido abajo, los fundidos lentos no se ven a saltos).
- **Estrobo en destellos por segundo**: las escenas piden una velocidad; si el tramo de
  estrobo está medido (Biblioteca › Medir velocidad) se usa la medición, si no se estima de
  1 a 20 destellos por segundo a lo largo del tramo, igual que lo dibuja el 3D.
- **Programas internos y macros**: las escenas los dejan siempre en «sin programa / sin
  macro» (el comienzo del tramo `ninguno`): la luz real hace lo que muestra el 3D. Los
  tramos de macro pueden llevar tipo `color` con su `color` (`#ff8000`) para que el 3D los
  muestre si se usan a mano.
- **3D**: el PAR se ve como un PAR (lata con aro y lira, lente con sus LED en panal según
  `fisico.cantidad_leds` y `fisico.diametro_m`) con un haz ancho que nace de la lente y abre
  con `fisico.apertura_grados`. El color es la mezcla real de todos los canales (blanco,
  ámbar, lima y UV incluidos), con el dimmer y el estrobo de la luz.
- **Perfiles genéricos**: PAR LED RGB (3 y 7 canales), RGBW (4 y 8), RGBA (4 y 8) y
  RGBWA+UV (6, 10 y 11, con macros de color). Son tablas típicas: compará con el manual de
  tu luz antes de usarlos.

Pendiente de medir con las luces reales: velocidad del estrobo del Onica Proton (sin
medición queda la estimación 1–20 Hz) y su balance de blanco (ganancias en 1). Para eso
están los dos asistentes de abajo.

### Calibrar con las luces reales (2026-12-18)

Los dos asistentes manejan las luces reales por el programador. Al empezar sacan una foto
de lo que cada luz tenía en el programador y al **Terminar** (o al salir de Biblioteca o
cerrar la página) la devuelven tal cual (mensaje `prog_restaurar {luces: {n: valores}}`):
la luz vuelve a lo que estaba haciendo.

- **Balance de blanco** (Biblioteca › «Balance de blanco…», o el botón del tipo de luz):
  elegís el tipo, qué luces de ese tipo se prenden y, si querés, una luz de **otro tipo**
  para comparar (con su blanco ya corregido o con un blanco de N K). «Prender en blanco»
  pone las luces en blanco (programa interno apagado, sin estrobo) con la ganancia de las
  barras R/G/B/W/A **en vivo**; brillo de prueba 100/50/20 %; en luces con LED blanco,
  «Sólo R+G+B» para igualar la mezcla. Hay pistas («verdoso: bajá Verde»…) y una muestra
  de Kelvin en pantalla. «Guardar en el tipo de luz» escribe `fisico.ganancia` (validado
  por el servidor como siempre: de 0 a 1; las que quedan en 1 no se escriben).
- **Medir estrobo** (botón del tipo de luz, o Tramos › Medir velocidad): pasos numerados,
  cinco **valores sugeridos** a lo largo del tramo de estrobo (en el Proton 4, 67, 130,
  192 y 255; ✓ los ya medidos) y tres formas de contar: **tocar con cada destello**
  (lentos), **contar N destellos** con cronómetro (Empezar en un destello, Listo en el
  N-ésimo) o **igualar con el círculo** (rápidos). «Guardar» escribe el punto en el perfil
  (`rangos[].hz`) y pasa solo al siguiente valor que falte.

### Curva del dimmer en el programador

La barra de **Intensidad** del programador va en **% de brillo** y muestra el valor DMX
(«50 % · DMX 64»). En una luz con canal de intensidad el valor se calcula con la curva de
su perfil (`fisico.curva_dimmer`), igual que las escenas (mensaje `prog_nivel {numeros,
nivel}`); en el dimmer virtual se guarda el nivel y la curva se aplica al escalar los
colores, como antes. **Compatibilidad**: en el programador sigue quedando el **valor
DMX**, así que pasos de escena, paletas, looks de ejecutores y la «Foto de la salida»
grabados antes salen exactamente igual; sólo cambia cómo se muestra su % (con la curva
inversa) y lo que da la barra al moverla en un tipo de luz con curva suave.

### Pan/tilt de 16 bits

Si el perfil tiene `posicion.pan_fino` / `posicion.tilt_fino`, el 3D mueve la cabeza con
grueso + fino / 255 (la misma cuenta que «Un solo punto»), y el pad de posición del
programador manda los decimales al canal fino (antes sólo el grueso).

## Modelos 3D de los equipos

Cada equipo se dibuja según su **forma** (`fisico.forma` del perfil; en Biblioteca, selector
**Forma en el 3D**). Si el perfil no la trae, se deduce del tipo, del nombre y de los canales
(`controldmx/formas.py`; el servidor la manda en el patch y `web/escenario-equipos.js` tiene
la misma deducción de respaldo). Al importar de QLC+, Open Fixture Library, Freestyler o del
catálogo la forma ya queda escrita en el perfil.

| Forma | Cómo se ve y qué hace |
|---|---|
| `spot` | Base con display, yugo y cabeza larga con lente chica; haz de borde nítido que nace casi de un punto. Rueda de color (con **color partido**: entre dos colores pinta medio haz de cada uno), gobos proyectados, **prisma** (3/6/8 caras según el tramo, gira con `haz.prisma_giro`). |
| `wash` | Cabeza ancha con lente de LED; haz suave y ancho que nace del tamaño de la lente; **zoom** entre `zoom_min_grados` y `zoom_max_grados`. |
| `beam` | Cabeza compacta; haz finísimo e intenso que sale con el ancho de la lente y casi no se abre; prisma. |
| `seguidor` | Cañón seguidor; sin canales de posición mira al frente. |
| `doble_cara`, `doble_cabeza` | Los aparatos del usuario (Double-Face y la doble cabeza de dos cubos con láser). La doble cabeza se dibuja **sólo** si el perfil lo dice (o es el perfil `doble-cabeza-laser`, o tiene celdas «Cabeza 1» y «Cabeza 2»); antes toda cabeza móvil salía así. |
| `escaner` | Caja con espejo que se mueve: el haz sale del espejo (pan y tilt chicos). |
| `derby`, `moonflower`, `efecto` | Muchos haces que barren (derby), un abanico que gira (moonflower) o varias lentes (efecto). Giro con `efecto.velocidad`; colores de la luz o los propios del aparato. |
| `bola_espejada` | Bola de espejitos con motor; si otra luz le apunta, tira puntitos de luz que recorren paredes, piso y techo. |
| `estrobo` | Panel con reflector y tubo (o LED): destello corto al ritmo del tramo **medido** (o estimado 1–20 Hz) que ilumina el salón. |
| `blinder` | 2 o 4 lámparas COB cálidas (más rojizas al bajar, como las halógenas). |
| `uv` | Barra de luz negra (violeta). |
| `lampara` | Dimmer / canal simple / pinspot: lata con lámpara cálida. |
| `humo`, `hazer` | Caja con boquilla que **larga humo** (partículas livianas) cuando sube su canal; además el humo suma a la niebla del salón (haces más visibles) y se va de a poco. El hazer casi no hace nube pero sube más la niebla. |
| `burbujas`, `chispas` | Burbujas que caen meciéndose; chispero frío con su columna de chispas y resplandor. |

Deducción sin forma: cabeza móvil con gobo → spot; con zoom y sin gobo → wash; con prisma (o
haz ≤ 6°) → beam; si no, spot (las palabras *beam*, *wash*, *spot*, *scanner*, *follow* del
nombre mandan). En los demás tipos, por el nombre (*mirror ball*, *derby*, *moonflower*,
*strobe*, *fog/smoke/humo*, *hazer*, *bubble*, *spark*, *blinder*, *UV*, *dimmer/pinspot*…)
y si no, por los canales. La calidad **Básica** usa menos partículas, haces y puntitos.

Perfiles genéricos nuevos para probar: cabeza spot, wash y beam, estrobo, escáner, derby,
bola espejada, blinder 4 × COB y chispero frío (`biblioteca/generico/`).

## Un solo punto (cabezas móviles)

En el **Escenario 3D**, el botón **Un solo punto**: tocá el piso o la tarima (en cualquier
cámara, también **Planta**) y todas las cabezas elegidas en el programador apuntan ahí (sin
ninguna elegida, todas). Arrastrar sigue moviendo la cámara; **Esc** sale. La cuenta
(`controldmx/apuntar.py`, mensaje `prog_apuntar {numeros, x, y, z}`) usa dónde está cada luz
en el 3D con una sola función de colocación (`colocacion`, copia de `armarEquipo()` de
`web/escenario.js`) para todas las estructuras: trípode, torre, pórtico, **truss recto, truss
en L** (en el brazo la luz mira hacia adentro), **aro y semiaro** (girada según el ángulo del
aro, afuera o adentro) y **escenario de truss con techo** (costados y frente); altura
(también si la estructura está sobre la tarima), apoyada o colgada, giro e **inclinación** del
montaje, `invertir_pan/tilt` y los recorridos `pan_grados` / `tilt_grados` del perfil.

- **Inclinación en cabezas**: desde ahora el 3D también inclina el cuerpo de las cabezas
  móviles (antes la ignoraba) y la cuenta la usa; los dos quedan iguales.
- **Cuánto erró**: después de tocar, el aviso de arriba dice a cuántos metros del punto pasa
  cada haz con los valores DMX que salieron (el redondeo de 8 bits deja unos cm).
- **Double-Face**: pega exacto; parada usa la cara wash para llegar al piso.
- **Cabezas clásicas** (spot, wash, beam, seguidor): misma cuenta que la cara 1 de la
  Double-Face (eje del tilt a 32 cm de la base, tilt 128 al techo, recorridos por defecto
  540° × 270°): pegan exacto si el recorrido llega. Escáneres y efectos no se apuntan (aviso).
- **Uplight** (lado «En el piso»): la cuenta usa el piso del punto donde está la luz.
- **Doble cabeza con ejes inclinados** (`angulo_ejes_grados` = 30): cada cubo sólo tira haces
  en el plano perpendicular a su eje, y con los ejes a 30° los planos de los dos cubos se abren
  en X. Con un solo pan para los dos casi nunca pueden pegar juntos (sólo a la altura donde se
  cruzan los planos, ~16 cm sobre los cubos) y ninguno apunta a más de 60° de la horizontal
  (un punto casi debajo de la luz no se alcanza). La consola elige: si los dos pueden quedar a
  menos de 15 cm (ejes derechos), reparte; si no, **un cubo pega justo y el otro cruza lo más
  cerca posible** con su propio tilt (repartir dejaría a los dos a metros, sin iluminar el
  punto). El aviso dice, en metros, dónde quedó cada uno y por qué.

## ¿Con qué interfaces DMX funciona?

La consola manda **un universo DMX (512 canales)**. La salida y el puerto se eligen en la
ventana **Conexión** (tocando el estado de la barra de arriba); en «Automática» usa una
interfaz USB-DMX Pro si está enchufada y, si no, la Bluetooth. **Open DMX USB** y **uDMX** se
eligen a mano (ver más abajo).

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

### Interfaces USB baratas (sin probar con estos equipos)

Se eligen a mano en **Conexión**: «Automática» no las usa. Si el aparato no está enchufado, la
salida queda «buscando» y se conecta sola cuando aparece, como las otras.

| Interfaz | Qué necesita | Limitaciones |
|---|---|---|
| **Open DMX USB**: Enttec Open DMX USB y cables «USB-DMX» baratos con chip **FTDI FT232R** sin microcontrolador | El driver FTDI de Windows (VCP, suele instalarse solo): aparece como puerto COM. Elegir **Open DMX USB** y el puerto (o «Automático» = el primer FTDI) | La señal DMX la arma la PC (BREAK + MAB + 513 bytes a 250000 baudios, unas 30 veces por segundo, máx. 40). **Depende de la PC**: si Windows o la consola se traban, la señal se corta o se demora y las luces pueden **parpadear**. Por el USB no se distingue de una Enttec Pro (las dos son FTDI 0403:6001): por eso no entra en «Automática», que la trataría como Pro. Para eventos conviene una Pro |
| **uDMX** (Anyma, Lixada y clones; USB 16C0:05DC) | **pyusb** y **libusb** (opcionales): `.venv\Scripts\pip install pyusb libusb-package`. En Windows, poner una vez el driver **WinUSB** (o libusb-win32) al uDMX con **[Zadig](https://zadig.akeo.ie)** (Options › List All Devices › uDMX › WinUSB › Install Driver) | No es un puerto COM: no aparece en la lista de puertos. Tiene microcontrolador (repite solo el universo), así que no depende tanto de la PC. Si falta pyusb, libusb o el driver, la consola sigue andando y la barra dice qué instalar. Otros aparatos con la misma identificación USB (p. ej. el programador USBasp) se saltean si se puede leer su nombre |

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
| **Eurolite USB-DMX512** sin «PRO», **DMX4ALL** | Otros protocolos, no soportados |
| Interfaces que sólo funcionan con su propia app o software | Protocolo cerrado |

¿Tenés otra interfaz? Si usa el protocolo Enttec Pro, Open DMX, uDMX, Art-Net o sACN debería andar; si no, se puede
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
  Con cada golpe, el **BPM y la fase** de las escenas quedan exactos, sin micrófono, y las
  frases de 16 golpes quedan alineadas con las de VirtualDJ (el `pos` de OS2L), así «Al
  ritmo» cambia de escena justo donde cambia la frase del tema. Botones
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

La página del celular está probada en Chrome con 360×740, 320×568 y acostada (740×360):
en pantallas angostas los botones se achican sin partirse en dos renglones, y acostado la
parte de arriba ocupa menos y el pad de posición queda al lado de sus botones.

### Grupos de escenas en bucle (2026-12-19)

Un **grupo** es una lista ordenada de escenas (automáticas o «mis escenas») que se pasan solas,
**en bucle**, cada una los **segundos por escena** que elijas, de **10 a 120**. Se guarda en el
show (clave `grupos_escenas`, aparte de los grupos de luces): lo ven todas las pantallas, viaja
con el show y entra en **Versiones / Deshacer**.

- **En el celular**, pestaña **Grupos**: cada grupo con un ▶ grande para reproducirlo en bucle
  (el que suena se marca y su botón pasa a ■). Arriba, el que está sonando: escena, «2 de 5»,
  cuánto falta y **■ Detener / ⏭ Siguiente**. **＋ Nuevo grupo** lo crea («Grupo 1», «Grupo 2»…)
  y abre el editor: nombre, deslizador de **segundos por escena** (de a 5 s, con −5 / +5 y lo que
  dura la vuelta completa), las escenas del grupo (quitar ✕, ordenar con ↑↓ o arrastrando la
  manija ⠿) y abajo las 200 escenas con búsqueda y filtros rápidos (favoritas del celular, mis
  escenas, energía, velocidad y color); tocar una la suma al final y «＋ Sumar estas N» suma
  todas las que se ven. Acostado, el grupo queda a la izquierda y las escenas a la derecha.
- **En la PC**, pestaña Escenas, bloque **Grupos** (arriba de la cola): ▶ / ■, nombre y
  segundos editables, ＋ suma al grupo las escenas filtradas, ✕ borra (dos toques). Un grupo
  nuevo se crea **con lo filtrado** o **con la cola** (con la duración de la cola redondeada a 5 s,
  entre 10 y 120). La cabecera de la cola dice qué grupo tiene cargado.
- **Reproducir grupo** carga el grupo en la cola (en bucle) y lo arranca; apaga «Al ritmo». Si se
  edita el grupo que suena, la cola cambia **sin cortar la escena que anda**: sigue desde ella en
  el orden nuevo; si se la quitó, termina su tiempo y sigue la que quedó en su lugar. Vaciar el
  grupo que suena para la cola. Armar la cola a mano (o poner una escena suelta) deja de ser el
  grupo; borrar el grupo no apaga las luces.
- Mensajes del servidor (`controldmx/grupos_escenas.py`): `grupo_escenas_crear`, `_renombrar`,
  `_editar` (`escenas` = lista entera, `agregar`, `segundos`), `_borrar`, `_reproducir`; detener y
  siguiente son `cola_detener` / `cola_siguiente`. El estado de escenas trae `grupos`, `grupo`
  (el cargado en la cola) y `grupo_sonando`.

### Pruebas sin equipos

`python -m unittest discover -s pruebas -t .` incluye pruebas de integración que no
necesitan luces ni otros programas, todo por 127.0.0.1 (`pruebas/test_red_integracion.py`):
paquetes **sACN** reales validados byte a byte contra la norma E1.31 (preámbulo, vectores,
CID, prioridad, secuencia, universo, fin de transmisión, multicast 239.255.alto.bajo),
**Art-Net** ArtDmx contra la especificación, paquetes **OSC** reales por UDP y un **VirtualDJ
falso** que manda golpes, botones y comandos como dice os2l.org. La escucha de «Al ritmo»
se prueba con señales sintéticas con distintas ganancias (`pruebas/test_escucha.py`).
Lo que sólo se puede comprobar con equipos reales: nodos sACN/Art-Net de verdad (y en una
PC con varias placas de red, que el multicast salga por la correcta), VirtualDJ en sí
(conexión por Bonjour y `os2lDirectIp`) y el ajuste fino de la escucha con un micrófono en
un salón.

## Instalación (Windows)

**En el celular:** en la página del celular (código QR de **Remoto**) el botón **⤓** de arriba la deja como app. iPhone: Safari › Compartir › «Agregar a inicio». Android: menú ⋮ › «Agregar a la pantalla principal»; para que sea una app completa, Chrome pide una vez habilitar chrome://flags/#unsafely-treat-insecure-origin-as-secure con la dirección de la consola (la consola se sirve por la red de la casa sin https). El botón ⤓ muestra los pasos con la dirección para copiar.

**Como app de Chrome o Edge:** con la consola abierta en el navegador aparece el botón **⤓ Instalar app** en la barra de arriba (o menú ⋮ › «Transmitir, guardar y compartir» › «Instalar ControlDMX»). Queda con ventana propia, ícono en el escritorio y en el menú Inicio, y accesos directos a Escenas, Escenario 3D, Cues y Programador (clic derecho en el ícono). La app necesita que la consola esté andando en la PC (el acceso directo de siempre la arranca).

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

## Al ritmo (piloto automático para DJ)

En **Escenas**, arriba de la cola. Con **Prender**, la consola cambia de escena sola cada
**8, 16 o 32 golpes** (en el borde de la frase), sin repetir la misma seguido. **Elige de**:
la cola, una energía fija (Tranqui / Rápida / Bailable) o **según la música**.

Con **BPM automático** prendido, la pantalla le manda al servidor el nivel del micrófono (o
de la entrada de línea) cuatro veces por segundo. No hay umbrales fijos: todo se mide contra
lo que viene sonando (`controldmx/escucha.py`), así da lo mismo dónde esté el micrófono o
cuánta ganancia tenga la placa:
- **ganancia automática**: lo más fuerte de los últimos 5 minutos (percentil 95) es «1» y el
  borde del silencio es «0»; el **piso de ruido** se sigue solo (baja enseguida, sube 3 dB
  por minuto);
- **silencio**: más de 26 dB debajo de lo fuerte (o cerca del piso de ruido) durante 1 s; un
  tema suave después de uno fuerte no cuenta como silencio. Si se prende con la música ya
  sonando, un nivel alto y parejo es música;
- **tranquilo / movido**: la energía de los últimos 30 s de la canción, con histéresis;
  temas suaves → escenas Tranqui, fuertes → Bailable. La energía de las escenas cambia sólo
  si se aleja con margen y pasaron 20 s, así no salta de escena por un compás;
- **subida** (build-up): el nivel sube parejo varios segundos (una rampa, no un escalón);
- **drop**: un escalón de varios dB sobre los segundos anteriores, cerca de lo más fuerte
  (después de una subida alcanza con menos); que arranque la música después de un silencio
  no es un drop. En el drop la escena **cambia ahí mismo** (sin esperar el fin de la frase)
  y, si está tildado, va el **latigazo**: 0,4 s de blanco a fondo con estrobo;
- **reposo en silencio**: sin música por X segundos pasa a un blanco cálido tenue, y vuelve
  a una escena cuando vuelve la música (sin micrófono no entra nunca en reposo).

El panel muestra un **medidor**: la barra es el nivel de ahora, la rayita blanca la energía
del tema y el rótulo lo que entiende (Silencio, Tranquilo, Movido, Subida, ¡Drop!; al pasar el
mouse, los dB). **Sensibilidad** (baja / media / alta) es el único ajuste: más alta detecta
drops y subidas más chicos y oye como música niveles más bajos.

**Género de la noche** (cumbia, cuarteto, reggaetón, electrónica, rock, pop, lento): lleva el
BPM detectado a su rango (corrige el doble / la mitad: reggaetón 85–105, electrónica
118–135…), sugiere una energía y prefiere los estilos de escena que le van. **Estilo** y
**Color** limitan las escenas que elige (si en la energía de la música no hay ninguna, las
busca en cualquier energía). Los ajustes se guardan en el show; al abrir la consola
arranca apagado. Tocar «Reproducir» en la cola o «Quitar escena» lo apaga.

## Humo

Con una máquina de humo en el patch (perfiles **Máquina de humo DMX** de 1 canal o de
2 canales, humo + ventilador), el botón **💨 Humo** larga humo mientras se mantiene
apretado: está en Escenas y en la pestaña de arriba de los ejecutores (se ve en todas las
pantallas). El **temporizador ⏱** larga X segundos cada Y minutos. Todo corre en el
servidor: si la pantalla se cierra o se corta, el botón se suelta solo; apretado nunca dura
más de 30 s; el temporizador arranca apagado al abrir la consola, y al cerrarla el humo se
apaga. Sin máquina en el patch, el botón aparece deshabilitado con la ayuda.

## Move in Black

En Escenas, abajo de la cola: **Apagar la luz mientras cambia color / gobo**. Cuando a una
luz le cambia la rueda de color o el gobo (o, si está tildado, la posición pega un salto
grande), esa luz va a 0 entre 0,3 y 0,5 s y vuelve, así no se ve girar la rueda. Vale venga
de donde venga el cambio (escena, programador, faders, ejecutores). Con una escena propia,
la luz que está apagada en un paso deja ya puesta la rueda, el gobo y la posición del
próximo paso en que se prende. Se puede sacar luz por luz; los láseres no se tocan.
## Cues: el evento con un solo botón

En la pestaña **Cues** (`Alt`+`8`) armás antes una lista por evento (ej. «Boda Pérez») con sus
momentos: «1 Recepción», «2 Entrada de los novios», «3 Vals»… Cada cue puede:

- poner una **escena** (automática o propia) o **apagarla** a negro;
- **prender o apagar ejecutores** (tocá el número: verde prende, rojo apaga, gris no lo toca);
- cambiar el **BPM**;
- con **tiempo de entrada** (lo que sube) y **de salida** (lo que baja), una **espera** para que
  entre sola N segundos después de la anterior y una **nota** para el operador.

En vivo: **GO** o la **barra espaciadora** pasa a la siguiente, **Retroceso** vuelve a la anterior
y ▶ en una cue salta directo. Lo que la cue no nombra queda como estaba, y el GO nunca toca el
programador ni los faders. Se puede asignar GO y Atrás a un botón del **controlador MIDI**.

## Montajes por salón

Cada salón tiene sus luces. Un **montaje** guarda lo que cambia de un lugar a otro: el
**patch**, el **escenario 3D** (lugar, tarimas, estructuras, objetos y dónde va cada luz), los
**grupos** y las luces excluidas de Move in Black. Lo artístico del show (escenas propias, cues,
ejecutores, efectos, paletas, MIDI, Al ritmo) no es del montaje: se queda siempre.

Botón **Montajes** en la barra de arriba (también en Patch y en el panel del Escenario 3D):

- **Guardar montaje**: guarda lo de ahora con un nombre («Salón Los Álamos», «Casa»…). Con el
  nombre de uno existente lo reemplaza (pide confirmar).
- **Cargar…**: muestra qué luz del montaje nuevo reemplaza a cada una de las de ahora, con el
  motivo, y se puede cambiar a mano (o dejar «sin equivalente»). Al aceptar cambian las luces y el
  3D y el show se adapta. Antes de cargar se guarda solo un **respaldo** del montaje de ahora
  (quedan los últimos 5, abajo de la lista).
- **Renombrar**, **Duplicar** y **Borrar** (pide confirmar).
- El LED del botón: verde = el montaje en uso está guardado; rojo = tiene cambios sin guardar.

Se guardan dentro del archivo del show (`montajes_guardados`), así que viajan con el show y
entran en Versiones / Deshacer.

**Cómo se elige la luz equivalente**, en orden: (a) mismo nombre; (b) mismo grupo y misma
posición dentro del grupo, de izquierda a derecha; (c) mismo tipo de luz (PAR, cabeza móvil,
barra, láser, humo…), primero el mismo modelo, después el mismo lado del escenario y lo más cerca
posible; (d) familia parecida (PAR ↔ barra). Cada luz nueva se propone una sola vez.

**Cómo se traducen los valores**: por función (el `atributo` de cada canal en `biblioteca\`), no
por número de canal; así un PAR RGB de 3 canales reemplaza a uno RGBW de 8:

- mismo modelo: todo tal cual;
- RGB → RGBW: blanco = el mínimo de R, G y B (y se resta de los tres); RGBW → RGB: el blanco se suma;
- sin dimmer en la nueva: los colores se escalan por la intensidad vieja; con dimmer en la nueva y
  sin dimmer en la vieja: a fondo si la luz estaba prendida;
- pan / tilt por grados reales si los dos perfiles dicen su recorrido (`fisico.pan_grados`,
  `tilt_grados`), con canal fino si lo hay;
- funciones por tramos (estrobo, programa, macro, gobo, láser): al tramo del mismo tipo de la
  luz nueva, proporcional; si no hay uno equivalente se omite;
- barras por píxel ↔ luz entera: la luz entera va a todos los píxeles; de una barra a una luz
  entera manda el primer píxel.

Se adaptan los pasos de las escenas propias, los looks y los efectos (luces elegidas y espejo por
luz) de los ejecutores, las paletas y Move in Black. Las cues no nombran luces: no cambian.

## Línea de tiempo con una canción

En la pestaña **Línea** (`Alt`+`9`) armás un show sincronizado con un tema, como un timecode:

1. **+ Nueva línea** (una por canción) y **♫ Cargar canción…** (mp3, wav, ogg, m4a o flac, hasta
   40 MB). La canción queda guardada en el show, en `shows\canciones\`, y suena en esta pantalla
   (no en los parlantes de la consola: conectá la salida de audio de la PC).
2. Se ve la **forma de onda** con la regla de tiempo. Clic en la onda o la regla mueve el cursor;
   ruedita desplaza, `Ctrl`+ruedita o **− Todo +** hacen zoom, y la franja de arriba muestra la
   canción entera (tocala para ir a otra parte).
3. Marcá **eventos** en cuatro pistas: **cue** de una lista de cues, **escena** (o apagarla),
   **ejecutor** (prender, apagar o flash con duración), **blackout** y **BPM**. Con `M` se marca en
   el cursor el «Evento nuevo» del panel (una cue «siguiente» sigue sola a la anterior); doble
   clic en una pista crea uno ahí. Los eventos se arrastran, se editan en el panel y se borran con
   `Supr`.
4. **Grilla:** **♪ Detectar BPM** escucha la canción entera y propone el BPM y el primer golpe,
   con su **confianza** (alta, media o baja: si es baja, revisalo con TAP). La grilla propuesta
   se ve en celeste sobre la onda; si suena al doble o a la mitad, elegí **½** o **×2**, y
   **✓ Usar este BPM** la aplica (y prende el ajuste a la grilla). También podés poner el BPM a
   mano o tocar **TAP** al ritmo mientras suena, y el **primer golpe** (⌖ toma el cursor). Con
   **Ajustar a la grilla**, marcar y arrastrar caen en golpes, medios o cuartos (`Alt` mientras
   arrastrás = libre).
5. **Grabar en vivo** (`R`): mientras suena, cada GO (`Enter` o el botón de Cues), escena,
   ejecutor (un flash queda con lo que duró apretado), blackout o **cambio de BPM** que toques
   queda marcado en ese instante, venga del teclado, el mouse, el MIDI o el celular. Los toques
   seguidos de TAP (menos de 2,5 s entre uno y otro) corrigen el mismo evento de BPM; el BPM
   automático del micrófono no se graba, y lo que cambia una cue va con la cue.

Atajos: `?` (o el botón **?**) muestra todos. Además de los de arriba: `Re Pág` / `Av Pág` (o
`[` `]`) van al evento anterior / siguiente, `0` muestra la canción entera y `+` / `−` hacen
zoom alrededor del cursor. Con el mouse sobre la línea se ve el tiempo (y el compás) en la
regla y, sobre un evento, su detalle; mientras suena, los eventos que ya pasaron se ven más
apagados.

**Más ▾** (arriba a la derecha):

- **Exportar línea (.zip)**: la línea con su canción, para llevarla a otra PC. **Importar
  línea (.zip)** la agrega al show de esa PC (si ya hay una con ese nombre queda «Tema (2)») y
  avisa qué listas de cues o escenas nombra que ese show no tiene.
- **Limpiar canciones sin usar**: mueve a `shows\canciones\papelera\` los audios que no usa
  ninguna línea, ningún otro show de la carpeta ni ninguna versión guardada (así deshacer sigue
  andando). No borra nada: si hacía falta, se vuelve a poner a mano. Pide un segundo toque para
  confirmar y muestra cuántos y cuánto pesan.

Al reproducir (`Espacio`) la página le manda el reloj de la canción a la consola, que dispara cada
evento cuando el tiempo lo cruza. Si **saltás** a otro momento no se dispara nada de golpe: se arma
el estado que dejan todos los eventos hasta ahí (escena, BPM, ejecutores, blackout y la cue en
vivo). Si cambiás de pestaña sigue sonando y disparando; si la pestaña se cierra, a los 3 s la
consola para y suelta los flashes. Como las cues, lo que la línea nunca nombra queda como estaba.

Limitaciones: la canción suena en una sola pantalla a la vez (la que le da ▶); borrar una línea no
borra su archivo de audio (lo pueden necesitar las versiones guardadas para deshacer: para
eso está «Limpiar canciones sin usar»). La consola no tiene «Guardar show como»: para copiar un
show entero a otra PC hay que llevar el `.json` del show **y** `shows\canciones\`, o exportar
cada línea con **Más ▾ › Exportar línea**. La detección de BPM supone un tempo fijo y lo lleva a
85–170 BPM (un tema de 174 propone 87: elegí ×2); el primer golpe es el primero de la grilla
donde ya suena la música, no necesariamente el «1» del compás.

Para probar el detector sin música, en la consola del navegador (F12):
`await ControlDMX.lineaBpm.probar(123.4, 0.37, 90)` arma 90 s de clicks a 123,4 BPM con el
primer golpe en 0,37 s y devuelve el error (en las pruebas: 0 BPM y menos de 5 ms).

## ⚠ Láseres

Nunca apuntes un láser a la altura de los ojos del público. Algunos láseres **no se apagan por
DMX**: tené a mano una zapatilla con interruptor. La consola avisa en pantalla cuando el perfil
del equipo lo indica.

## ¿Qué está prendido?

En la barra de arriba, al lado de la interfaz, hay un botón chico con un punto y un número:
cuántas cosas están dando luz. El punto queda **ámbar** si hay algo encima de la escena
(faders de Canales arriba, Programador cargado, ejecutores, flash, prueba, humo) y **rojo** si
la interfaz no está conectada. Al tocarlo se abre **«¿Qué está prendido?»**: cada fuente con
cuántos canales y luces toca y un botón para soltarla; la escena dice quién la puso y si la
maneja la cola, «Al ritmo» o una línea (con **Detener**). **Liberar todo** deja sólo la escena
(no cambia el show guardado). Abajo, los últimos cambios de escena con hora y quién fue
(pantalla, MIDI, celular, OSC, VirtualDJ, cue, línea, «Al ritmo», la cola); lo mismo queda en
`registros\escenas.log`. En el **Monitor**, al pasar el mouse por un canal se ve qué capa le da
el valor (y una franja de color marca los que no vienen de la escena).

Las interfaces DMX **se quedan con lo último que reciben**. Por eso, al cerrar la consola (ventana,
`/cerrar`, Ctrl+C, cambio de salida) se mandan varias tramas en **reposo** (todo 0; el láser que
no se apaga por DMX, con el haz al mínimo), al reconectar se manda enseguida el estado actual, y
por Bluetooth la última trama se repite una vez cuando las luces dejan de cambiar (por si se
perdió). Lo que no se puede evitar desde la PC: si se corta el Bluetooth o se mata el proceso de
golpe, la interfaz sigue con la última trama hasta que la consola vuelve a conectarse.

## Pruebas

```
.venv\Scripts\python.exe -m unittest discover -s pruebas
```

## Colaborar

ControlDMX lo hace [jonatanmallada](https://github.com/jonatanmallada). Para colaborar:
[avisá un problema o pedí una mejora](https://github.com/jonatanmallada/ControlDMX/issues),
o mandá tus cambios con un
[pull request](https://github.com/jonatanmallada/ControlDMX/pulls).

## Créditos y licencias de terceros

- Protocolo de la interfaz Bluetooth: [JL_SPP-ProtocolLib-DMX](https://github.com/Tom-Rfid/JL_SPP-ProtocolLib-DMX)
  (licencia MIT, copia en `terceros/`).
- [three.js](https://threejs.org) (licencia MIT, en `web/vendor/three/`).
- Tipografía Barlow Semi Condensed (SIL Open Font License, en `web/fuentes/`).
