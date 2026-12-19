"""
Las escenas nuevas (tercera tanda, 2026-12-19: «mejorá las escenas y creá muchas más con
mejores efectos y movimientos», «hacé 200 escenas y dividilas por colores y velocidad»).

Dos partes:

1. **Escenas pensadas una por una** (58): ocasiones (casamiento, XV, bienvenida, cena),
   estilos (cumbia, cuarteto, reggaetón, cachengue, electrónica, rock, pop, carnaval, cierre)
   y la familia «Sólo láser» (láseres de las puntas de la doble cabeza + el K800, todo lo
   demás apagado).
2. **Familias por color** (8 × 14 = 112): la misma idea de iluminación aplicada a cada color
   (9 colores solos y 5 combinaciones de dos), con la coreografía corrida según el color para
   que no sean copias con otro nombre:

   - Para cantar (Tranqui): un color fuerte y sólido en los PAR y el mismo en las cabezas
     (las dos caras y los dos cubos), cabezas moviéndose despacio para muchos lados, sin
     flash ni cambios bruscos, láser apagado (zoom mínimo) o respirando.
   - Balada (Tranqui): el color y su vecino, respiración, péndulos y ochos lentos.
   - Ola (Rápida, media): olas del color con barridos sincronizados.
   - Movida (Rápida): golpes en el tiempo, péndulo, espejo y cubos que se cruzan.
   - Pulso (Rápida): corcheas, cascadas, saltos y estrobo en el contratiempo.
   - Fiesta (Bailable): golpe, subida al techo con redoble, apagón y drop en blanco.
   - Color y flash (Bailable, a fondo): color definido y sólido → flash marcado → color, por
     frases de 8 tiempos, con mucho movimiento de cabezas para varios lados.
   - Láser (Bailable): el láser y las puntas protagonistas, cubos girando.

Este módulo lo importa escenas.py después de definir M, Escena y las paletas.
"""

from .escenas import M, Escena

PALETAS_NUEVAS: dict = {}


def _N(nombre, energia, estilo, descripcion, paleta, *momentos, color="", colores_tag=(), velocidad="") -> Escena:
    assert nombre not in PALETAS_NUEVAS, nombre
    PALETAS_NUEVAS[nombre] = list(paleta)
    return Escena(nombre, nombre, energia, descripcion, tuple(momentos), estilo, color, tuple(colores_tag), velocidad)


# ======================================================== pensadas una por una

A_MANO = [
    # ------------------------------------------------------------------ Tranqui
    _N("Bienvenida dorada", "Tranqui", "Ambiente",
       "Champaña, ámbar y blanco cálido que reciben a la gente; las cabezas se juntan en el centro y se abren",
       ["k2700", "#ffb060", "#ff8030", "k4000"],
       M(8, "suave", "respira", "encuentro", "tiras_fijas", caras="blanco"),
       M(8, "duo", "ola", "ocho", cubos="abre"),
       M(8, "ola", "respira", "espejo", laser="respira", caras="vecino")),
    _N("Cena a la luz de velas", "Tranqui", "Ambiente",
       "Luz baja de 1900 K con titileo de vela y un toque de rosa viejo; una sola cara prendida",
       ["k1900", "#ff7a2a", "#ff4a5a", "k2400"],
       M(8, "suave", "velas", "ola", caras="apagada"),
       M(8, "duo", "respira", "pendulo", cubos="abre", caras="vecino")),
    _N("Lounge de terciopelo", "Tranqui", "Ambiente",
       "Bordó, violeta y rosa de bar elegante; ochos lentos y cubos que giran despacio",
       ["#a0003a", "#6a1aff", "#ff4a8a", "#2a1a8a"],
       M(8, "duo", "respira", "ocho", cubos="lento"),
       M(8, "ola", "ola", "espejo", laser="respira"),
       M(8, "suave", "respira", "barrido", "tiras_fijas", caras="vecino")),
    _N("Jazz de medianoche", "Tranqui", "Ambiente",
       "Azul noche de un lado y ámbar de 2200 K del otro, como un club de jazz",
       ["#1a3aff", "k2200", "#3a1aa0", "#ff9a30"],
       M(8, "espejo", "respira", "pendulo"),
       M(8, "duo", "velas", "circulo", cubos="abre")),
    _N("Jardín de invierno", "Tranqui", "Ambiente",
       "Blanco frío, verde agua y celeste; el láser se dibuja despacio",
       ["k7000", "#60e0a0", "#a0d0ff", "#30c070"],
       M(8, "ola", "ola", "ocho"),
       M(8, "suave", "respira", "encuentro", laser="dibujo", caras="blanco")),
    _N("Cielo estrellado", "Tranqui", "Ambiente",
       "Azul profundo con estrellas: láser en puntos y una cara en blanco frío",
       ["#0a1a80", "k9000", "#2a0a60", "#4060ff"],
       M(8, "duo", "respira", "circulo", laser="puntos", caras="blanco"),
       M(8, "ola", "velas", "ballyhoo", laser="respira", cubos="lento")),
    _N("Vals de los novios", "Tranqui", "Casamiento",
       "Blanco cálido y rosa suave para el vals: péndulo lento, después se juntan en la pareja",
       ["k2800", "#ffb0c8", "#ff80a0", "k3500"],
       M(8, "suave", "respira", "pendulo", "tiras_fijas", caras="blanco"),
       M(8, "duo", "ola", "circulo", cubos="lento"),
       M(8, "ola", "respira", "encuentro", laser="respira")),
    _N("Primer baile", "Tranqui", "Casamiento",
       "Rosa, violeta y blanco cálido; las cabezas se encuentran en el centro de la pista",
       ["#ff6a9a", "k2400", "#c040ff", "#ffd0e0"],
       M(8, "duo", "respira", "encuentro", caras="blanco"),
       M(8, "espejo", "ola", "ocho", cubos="abre"),
       M(8, "suave", "respira", "espejo", laser="dibujo")),
    _N("Momento de la torta", "Tranqui", "Casamiento",
       "Luz cálida que se junta sobre la mesa de la torta, tiras doradas encendidas",
       ["k3200", "#ffd080", "#ff90b0", "k5000"],
       M(8, "suave", "respira", "encuentro", "tiras_fijas", caras="blanco"),
       M(8, "duo", "velas", "pendulo", laser="respira", cubos="abre")),
    _N("Lluvia de pétalos", "Tranqui", "Casamiento",
       "Rosa y blanco cálido que caen como pétalos, láser en puntos",
       ["#ff8ab0", "k3000", "#ff4a80", "#ffe0ea"],
       M(8, "ola", "ola", "ballyhoo", laser="puntos"),
       M(8, "duo", "respira", "ocho", caras="vecino")),
    _N("Vals de quince", "Tranqui", "XV",
       "Rosa, lila y plata para el vals de la quinceañera",
       ["#ff60c0", "#c0a0ff", "k6500", "#ff9ad8"],
       M(8, "duo", "respira", "pendulo", caras="blanco"),
       M(8, "ola", "ola", "circulo", laser="respira", cubos="lento"),
       M(8, "suave", "respira", "encuentro", "tiras_fijas")),
    _N("Sueño de princesa", "Tranqui", "XV",
       "Rosa, lavanda y celeste pastel con el láser dibujando",
       ["#ffa0e0", "#a080ff", "#80d0ff", "k8000"],
       M(8, "ola", "respira", "ocho", laser="dibujo"),
       M(8, "duo", "ola", "espejo", cubos="abre")),
    _N("Luna de miel", "Tranqui", "Romántica",
       "Rojo rosado contra 2000 K, cabezas que se buscan",
       ["#ff3060", "k2000", "#b02080", "#ff9070"],
       M(8, "espejo", "respira", "encuentro"),
       M(8, "suave", "velas", "ocho", cubos="lento")),
    _N("Rosas rojas", "Tranqui", "Romántica",
       "Rojos y rosas profundos con 1900 K, péndulo lento",
       ["#ff0020", "#ff4a6a", "k1900", "#a00030"],
       M(8, "duo", "respira", "circulo", caras="vecino"),
       M(8, "ola", "ola", "pendulo", laser="respira")),
    _N("Bolero", "Tranqui", "Romántica",
       "Rojo, ámbar y violeta de salón antiguo",
       ["#ff2a10", "#ff8a2a", "#8a10ff", "k2200"],
       M(8, "espejo", "velas", "pendulo"),
       M(8, "duo", "respira", "ocho", cubos="abre")),
    _N("Amanecer", "Tranqui", "Ambiente",
       "Del naranja al blanco: las cabezas suben despacio como el sol",
       ["#ff5a1a", "#ffa040", "k3500", "#ffd0a0"],
       M(8, "ola", "ola", "barrido"),
       M(8, "suave", "respira", "subir", caras="blanco")),

    # ------------------------------------------------------------------ Rápida
    _N("Entrada de los novios", "Rápida", "Casamiento",
       "Suben al techo con un redoble, apagón y golpe en blanco cuando entran; después péndulo",
       ["k5000", "#ffd080", "#ff70a0", "k3000"],
       M(4, "suave", "respira", "subir", "tiras_fijas"),
       M(2, "blanco", "redoble", "encuentro", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "abanico_golpe", "golpe", "figura", cubos="abre", caras="blanco"),
       M(4, "duo", "ola", "pendulo", "tiras_acento", "onda")),
    _N("Entrada de la quinceañera", "Rápida", "XV",
       "Rosa y lila que suben, redoble, apagón y explosión de color",
       ["#ff40b0", "k6500", "#a060ff", "#ffd0f0"],
       M(4, "duo", "respira", "subir", "tiras_fijas", "respira"),
       M(2, "unisono", "redoble", "encuentro", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "espejo", "golpe", "golpe", cubos="cruzados"),
       M(4, "cadena", "cascada", "ocho", "tiras_acento", "onda")),
    _N("Cambio de vestido", "Rápida", "XV",
       "Fucsia, cian, amarillo y violeta que corren de luz en luz; las caras se turnan",
       ["#ff0090", "#00d0ff", "#ffd000", "#9000ff"],
       M(4, "cadena", "persecucion", "barrido", "tiras_acento", "golpe"),
       M(4, "golpe", "golpe", "saltos", "contratiempo", "cruce", cubos="golpe", caras="alterna"),
       M(2, "blanco", "redoble", "subir", "redoble", "redoble", remate="apagon")),
    _N("Brindis", "Rápida", "Casamiento",
       "Blanco champaña y dorado que chispean; las cabezas se juntan para el brindis",
       ["k3500", "#ffd060", "#ff9040", "k6000"],
       M(4, "destello", "corcheas", "encuentro", "tiras_ritmo", "puntos"),
       M(4, "duo", "golpe", "pendulo", "golpe", "golpe", cubos="abre", caras="blanco")),
    _N("Pop brillante", "Rápida", "Pop",
       "Rosa, celeste, amarillo y violeta: golpes, cascadas y barridos",
       ["#ff2a8a", "#2ad0ff", "#ffe000", "#7a2aff"],
       M(4, "golpe", "golpe", "barrido", "tiras_acento", "golpe"),
       M(4, "cadena", "cascada", "ocho", "tiras_ritmo", "onda", cubos="abre"),
       M(4, "destello", "corcheas", "espejo", "golpe", "figura", caras="alterna")),
    _N("Hits de los 80", "Rápida", "Pop",
       "Neón ochentoso: fucsia, aguamarina, naranja y azul eléctrico",
       ["#ff00a0", "#00ffd0", "#ff7000", "#4000ff"],
       M(4, "alternado", "pingpong", "pendulo", "tiras_acento", "cruce"),
       M(4, "cadena", "golpe", "circulo", "contratiempo", "golpe", cubos="cruzados"),
       M(4, "espejo", "cascada", "abanico_golpe", "tiras_ritmo", "puntos")),
    _N("Disco dorada", "Rápida", "Pop",
       "Bola de espejos: dorado y blanco cálido en corcheas, láser en puntos",
       ["k2700", "#ffb000", "#ff40a0", "k6000"],
       M(4, "destello", "corcheas", "ballyhoo", "tiras_ritmo", "puntos", cubos="lento"),
       M(4, "cadena", "persecucion", "ocho", "tiras_acento", "golpe", caras="alterna"),
       M(4, "acento", "golpe", "espejo", "golpe", "onda")),
    _N("Rock clásico", "Rápida", "Rock",
       "Rojo, blanco y azul de escenario rockero, golpes y saltos",
       ["#ff1000", "k6500", "#0030ff", "#ff6000"],
       M(4, "espejo", "golpe", "pendulo", "tiras_acento", "cruce"),
       M(4, "golpe", "alterna", "saltos", "golpe", "golpe", cubos="golpe"),
       M(2, "blanco", "redoble", "subir", "redoble", remate="apagon")),
    _N("Guitarrazo", "Rápida", "Rock",
       "Fuego y blanco: el solo de guitarra con abanicos que se abren de golpe",
       ["#ff3000", "#ffb000", "k8000", "#c00000"],
       M(4, "fuego", "velas", "barrido", "tiras_ritmo", "onda"),
       M(4, "acento", "golpe", "abanico_golpe", "golpe", "golpe", cubos="cruzados"),
       M(4, "espejo", "corcheas", "espejo", "contratiempo", "cruce", caras="alterna")),
    _N("Balada rockera", "Rápida", "Rock",
       "Azul contra rojo, péndulos amplios y un golpe de blanco al final",
       ["#0030ff", "#ff2000", "k5000", "#6000ff"],
       M(4, "duo", "respira", "pendulo", "tiras_fijas", "respira"),
       M(4, "espejo", "ola", "ocho", "tiras_acento", "onda", cubos="abre"),
       M(2, "blanco", "redoble", "subir", "redoble", remate="blanco")),
    _N("Cumbia de la costa", "Rápida", "Cumbia",
       "Ámbar, celeste, fucsia y verde con la clave y el péndulo de la cadera",
       ["#ffb000", "#00a0ff", "#ff2060", "#00d070"],
       M(4, "alternado", "contratiempo", "pendulo", "tiras_ritmo", "onda"),
       M(4, "cadena", "clave", "barrido", "tiras_acento", "golpe", cubos="cruzados"),
       M(4, "golpe", "golpe", "espejo", "contratiempo", "cruce", caras="alterna")),
    _N("Cuarteto cordobés", "Rápida", "Cuarteto",
       "El tunga-tunga en rojo, amarillo, azul y verde",
       ["#ff0050", "#ffd000", "#0080ff", "#00e080"],
       M(4, "golpe", "cuarteto", "pendulo", "tiras_ritmo", "golpe"),
       M(4, "cadena", "cuarteto", "saltos", "contratiempo", "onda", cubos="golpe"),
       M(4, "espejo", "persecucion", "abanico_golpe", "tiras_acento", "cruce", caras="alterna")),
    _N("Murga", "Rápida", "Carnaval",
       "Bombo y platillo: seis colores de murga en batucada",
       ["#ffd000", "#a000ff", "#ff3000", "#00c0ff", "#00e060", "#ff0090"],
       M(4, "cadena", "batucada", "saltos", "tiras_ritmo", "puntos"),
       M(4, "alternado", "golpe", "ocho", "golpe", "golpe", cubos="cruzados"),
       M(4, "arcoiris", "cascada", "barrido", "contratiempo", "onda")),
    _N("Láser hipnótico", "Rápida", "Láser",
       "Verde y magenta con luz negra: el láser crece, barre y cambia de figura",
       ["#00ff80", "#ff0060", "uv", "#0080ff"],
       M(4, "duo", "respira", "ocho", "no", "respira"),
       M(4, "espejo", "ola", "espejo", "tiras_acento", "onda", cubos="abre"),
       M(4, "golpe", "golpe", "encuentro", "golpe", "golpe"),
       M(4, "cadena", "cascada", "circulo", "no", "cruce")),
    _N("Espiral de luz", "Rápida", "Láser",
       "Violeta, cian y fucsia girando en espiral con el túnel del láser",
       ["#7a00ff", "#00e5ff", "#ff00c0", "k9000"],
       M(4, "cadena", "cascada", "circulo", "tiras_ritmo", "tunel", cubos="lento"),
       M(4, "duo", "ola", "ocho", "no", "onda"),
       M(4, "acento", "golpe", "espejo", "golpe", "golpe", caras="alterna")),

    # ------------------------------------------------------------------ Bailable
    _N("Cumbia arriba", "Bailable", "Cumbia",
       "Clave de cumbia, cubos cruzados y una subida con redoble antes del golpe",
       ["#ffb000", "#ff0060", "#00b0ff", "#00e070"],
       M(4, "golpe", "clave", "pendulo", "tiras_ritmo", "golpe"),
       M(4, "cadena", "contratiempo", "saltos", "contratiempo", "onda", cubos="cruzados", caras="alterna"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "abanico_golpe", "golpe", "cruce")),
    _N("Cuarteto a full", "Bailable", "Cuarteto",
       "Cuarteto de baile: tunga-tunga, saltos, redoble y estrobo a fondo",
       ["#ff0040", "#00ff80", "#ffd000", "#0060ff"],
       M(4, "golpe", "cuarteto", "saltos", "tiras_ritmo", "golpe"),
       M(4, "cadena", "cuarteto", "pendulo", "contratiempo", "cruce", cubos="cruzados", caras="alterna"),
       M(2, "blanco", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "amplio", "todo", "golpe", cubos="golpe")),
    _N("Baile del tunga", "Bailable", "Cuarteto",
       "Naranja, violeta, cian y fucsia; abanicos que se abren en cada golpe",
       ["#ff7000", "#7000ff", "#00e0ff", "#ff0090"],
       M(4, "alternado", "cuarteto", "abanico_golpe", "tiras_acento", "onda"),
       M(4, "espejo", "persecucion", "barrido", "golpe", "golpe", cubos="abre"),
       M(4, "cadena", "cuarteto", "ocho", "contratiempo", "puntos", caras="alterna")),
    _N("Perreo intenso", "Bailable", "Reggaetón",
       "Dembow en rojo y luz negra: cabeceo en cada golpe, subida y drop",
       ["#ff0030", "uv", "#ffb000", "#8000ff"],
       M(4, "duo", "dembow", "rebote", "tiras_ritmo", "golpe"),
       M(4, "espejo", "dembow", "pendulo", "contratiempo", "onda", cubos="cruzados", caras="alterna"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "saltos", "todo", "cruce", cubos="golpe")),
    _N("Dembow neón", "Bailable", "Reggaetón",
       "Fucsia, verde agua, amarillo y azul en dembow, apagón antes de cada frase",
       ["#ff00a0", "#00ffa0", "#ffe000", "#4000ff"],
       M(4, "golpe", "dembow", "barrido", "tiras_ritmo", "golpe"),
       M(4, "cadena", "dembow", "ocho", "golpe", "onda", cubos="abre"),
       M(4, "destello", "apagon_uno", "espejo", "contratiempo", "puntos", caras="alterna")),
    _N("Cachengue", "Bailable", "Cachengue",
       "Fiesta de cachengue: colores que corren, dembow, subida y drop con todo",
       ["#ff0080", "#00d0ff", "#ffb000", "#7a00ff"],
       M(4, "cadena", "golpe", "saltos", "tiras_ritmo", "golpe"),
       M(4, "alternado", "dembow", "pendulo", "contratiempo", "cruce", cubos="cruzados"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "amplio", "todo", "onda", caras="alterna")),
    _N("La previa", "Bailable", "Cachengue",
       "Amarillo, rosa, verde agua y azul: arranca la noche",
       ["#ffd000", "#ff2060", "#00e0a0", "#4060ff"],
       M(4, "golpe", "corcheas", "rebote", "tiras_acento", "golpe"),
       M(4, "destello", "cascada", "barrido", "golpe", "onda", cubos="golpe", caras="alterna"),
       M(4, "cadena", "clave", "ocho", "contratiempo", "puntos")),
    _N("House de terraza", "Bailable", "Electrónica",
       "Atardecer house: naranja, celeste, blanco y violeta en corcheas",
       ["#ff7a00", "#00c0ff", "k6500", "#c000ff"],
       M(4, "duo", "corcheas", "ocho", "tiras_ritmo", "onda"),
       M(4, "cadena", "golpe", "barrido", "contratiempo", "golpe", cubos="abre"),
       M(4, "espejo", "cascada", "pendulo", "tiras_acento", "respira", caras="alterna")),
    _N("Techno de galpón", "Bailable", "Electrónica",
       "Blanco frío, luz negra y rojo: apagones, saltos y flash",
       ["k9000", "uv", "#ff0020", "#3a50ff"],
       M(4, "blanco", "apagon_uno", "saltos", "golpe", "golpe"),
       M(4, "golpe", "corcheas", "barrido", "tiras_ritmo", "cruce", cubos="rapido"),
       M(2, "blanco", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "destello", "flash", "amplio", "todo", "golpe", cubos="golpe", caras="alterna")),
    _N("Trance", "Bailable", "Electrónica",
       "Azul, violeta y blanco frío que suben y estallan en el túnel del láser",
       ["#00a0ff", "#8000ff", "k9000", "#00ffd0"],
       M(4, "ola", "cascada", "ocho", "tiras_ritmo", "onda", cubos="lento"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "espejo", "todo", "tunel", cubos="abre"),
       M(4, "cadena", "corcheas", "circulo", "contratiempo", "respira", caras="alterna")),
    _N("Drop", "Bailable", "Electrónica",
       "Construcción, redoble, apagón y el drop: flash con las cabezas para todos lados",
       ["#ff0040", "k9000", "#00e0ff", "uv"],
       M(4, "duo", "corcheas", "barrido", "tiras_ritmo", "golpe"),
       M(4, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "flash", "amplio", "todo", "cruce", cubos="golpe", caras="alterna"),
       M(4, "cadena", "golpe", "saltos", "contratiempo", "onda")),
    _N("Rock and roll", "Bailable", "Rock",
       "Rojo, amarillo, azul y blanco: péndulo, golpes y abanicos de rock",
       ["#ff1000", "#ffc000", "#0040ff", "k6500"],
       M(4, "espejo", "golpe", "pendulo", "tiras_acento", "golpe"),
       M(4, "golpe", "alterna", "abanico_golpe", "golpe", "cruce", cubos="golpe", caras="alterna"),
       M(4, "acento", "corcheas", "saltos", "contratiempo", "onda")),
    _N("Pogo", "Bailable", "Rock",
       "Rojo y blanco a los saltos, subida y flash a fondo",
       ["#ff0000", "k8000", "#2000ff", "#ff6000"],
       M(4, "golpe", "corcheas", "saltos", "golpe", "golpe", cubos="golpe"),
       M(2, "blanco", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "flash", "amplio", "todo", "cruce", caras="alterna"),
       M(4, "espejo", "golpe", "barrido", "tiras_ritmo", "onda")),
    _N("Batucada", "Bailable", "Carnaval",
       "Surdos y cajas: amarillo, verde, rojo y azul en semicorcheas",
       ["#ffd000", "#00b040", "#ff2000", "#0060ff"],
       M(4, "cadena", "batucada", "saltos", "tiras_ritmo", "golpe"),
       M(4, "alternado", "batucada", "pendulo", "contratiempo", "onda", cubos="golpe", caras="alterna"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "amplio", "todo", "cruce")),
    _N("Comparsa", "Bailable", "Carnaval",
       "Seis colores de comparsa en arcoíris, golpes y clave",
       ["#ff00a0", "#ffe000", "#00e0ff", "#ff6000", "#a000ff", "#00ff60"],
       M(4, "arcoiris", "batucada", "ocho", "tiras_ritmo", "onda"),
       M(4, "cadena", "golpe", "abanico_golpe", "golpe", "golpe", cubos="cruzados"),
       M(4, "alternado", "clave", "barrido", "contratiempo", "puntos", caras="alterna")),
    _N("Carnaval carioca", "Bailable", "Carnaval",
       "Verde, amarillo, azul y naranja de Río: rebote y batucada",
       ["#00c040", "#ffd000", "#ff2000", "#0040ff"],
       M(4, "golpe", "batucada", "rebote", "tiras_ritmo", "golpe"),
       M(4, "cadena", "corcheas", "saltos", "contratiempo", "cruce", cubos="golpe", caras="alterna"),
       M(4, "acento", "golpe", "amplio", "todo", "onda")),
    _N("Fiesta de quince", "Bailable", "XV",
       "Rosa, cian, violeta y amarillo: la pista de los quince explota",
       ["#ff40c0", "#00e0ff", "#a040ff", "#ffd000"],
       M(4, "golpe", "golpe", "barrido", "tiras_acento", "golpe"),
       M(4, "cadena", "cascada", "ocho", "tiras_ritmo", "onda", cubos="abre", caras="alterna"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "amplio", "todo", "cruce", cubos="golpe")),
    _N("Hora loca", "Bailable", "Fiesta",
       "Todos los colores, cubos girando, estrobo y cabezas para todos lados",
       ["#ff0090", "#ffe000", "#00ff60", "#0060ff", "#a000ff", "#ff6000"],
       M(4, "arcoiris", "golpe", "saltos", "tiras_ritmo", "golpe", cubos="rapido"),
       M(4, "cadena", "corcheas", "amplio", "todo", "cruce", caras="alterna"),
       M(4, "destello", "batucada", "abanico_golpe", "golpe", "onda", cubos="golpe")),
    _N("Último tema", "Bailable", "Cierre",
       "Para el último tema: abrazo de luz, subida y final a todo",
       ["k3000", "#ff3060", "#3060ff", "#ffb000"],
       M(4, "duo", "respira", "encuentro", "tiras_fijas", "respira"),
       M(4, "espejo", "golpe", "pendulo", "tiras_acento", "onda", cubos="abre"),
       M(2, "blanco", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "amplio", "todo", "golpe", caras="alterna")),
    _N("Cierre de fiesta", "Bailable", "Cierre",
       "Gran final: cadena de colores, redoble, flash y arcoíris que se junta en el centro",
       ["#ff0040", "#ffd000", "#00a0ff", "k6500"],
       M(4, "cadena", "golpe", "barrido", "tiras_ritmo", "golpe"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "flash", "amplio", "todo", "cruce", cubos="golpe", caras="alterna"),
       M(4, "arcoiris", "cascada", "encuentro", "golpe_final", "respira", cubos="lento")),
    _N("Láser total", "Bailable", "Láser",
       "Láser y puntas a fondo: figuras en cada golpe, barridos y redoble del láser",
       ["#00ff60", "#ff0040", "uv", "k9000"],
       M(4, "duo", "golpe", "encuentro", "no", "golpe"),
       M(4, "golpe", "cascada", "ocho", "tiras_acento", "cruce", cubos="abre"),
       M(4, "espejo", "corcheas", "barrido", "contratiempo", "onda"),
       M(4, "acento", "golpe", "saltos", "golpe", "redoble", caras="alterna")),
    _N("Pop de estadio", "Bailable", "Pop",
       "Rosa, azul, amarillo y verde agua de recital: barridos, subida y estrobo",
       ["#ff2a6a", "#2a8aff", "#ffd000", "#00e0a0"],
       M(4, "golpe", "golpe", "barrido", "tiras_acento", "golpe"),
       M(4, "cadena", "corcheas", "espejo", "golpe", "onda", cubos="cruzados"),
       M(2, "unisono", "redoble", "subir", "redoble", "redoble", remate="apagon"),
       M(4, "acento", "golpe", "amplio", "todo", "cruce", caras="alterna")),

    # ------------------------------------------------------------- Sólo láser
    # Los láseres de las puntas de la doble cabeza (rojo y verde, giran con los cubos) y el
    # K800; los PAR, la Double-Face y los LED de la doble cabeza en 0 (pedido 2026-12-19).
    _N("Rayos tranquilos", "Tranqui", "Sólo láser",
       "Sólo láser: rojo y verde de las puntas respirando, cubos girando despacio y el K800 creciendo",
       ["#ff0000", "#ff3000", "#00ff00", "#30ff00"],
       M(8, "negro", "solo_laser", "ocho", laser="respira", cubos="lento", puntas="respira"),
       M(8, "negro", "solo_laser", "espejo", laser="respira", cubos="abre", puntas="fijo"),
       color="dos", colores_tag=("rojo", "verde")),
    _N("Rayos que giran", "Rápida", "Sólo láser",
       "Sólo láser: los cubos dan la vuelta y los rayos rojo y verde barren la sala, el K800 va y viene",
       ["#ff0000", "#ff3000", "#00ff00", "#30ff00"],
       M(4, "negro", "solo_laser", "pendulo", laser="onda", cubos="lento", puntas="alterna"),
       M(4, "negro", "solo_laser", "barrido", laser="golpe", cubos="cruzados", puntas="fijo"),
       color="dos", colores_tag=("rojo", "verde")),
    _N("Telaraña roja y verde", "Rápida", "Sólo láser",
       "Sólo láser: cada cubo para un lado, rayos que se cruzan y figuras del K800 a tempo",
       ["#ff0000", "#ff3000", "#00ff00", "#30ff00"],
       M(4, "negro", "solo_laser", "amplio", laser="cruce", cubos="cruzados", puntas="golpe"),
       M(4, "negro", "solo_laser", "encuentro", laser="golpe", cubos="rapido", puntas="alterna"),
       color="dos", colores_tag=("rojo", "verde")),
    _N("Tormenta de rayos", "Bailable", "Sólo láser",
       "Sólo láser: flash de las puntas en los golpes, cubos a los saltos y redoble del K800",
       ["#ff0000", "#ff3000", "#00ff00", "#30ff00"],
       M(4, "negro", "solo_laser", "saltos", "flash", "golpe", cubos="golpe", puntas="estrobo"),
       M(4, "negro", "solo_laser", "amplio", "no", "cruce", cubos="rapido", puntas="alterna"),
       M(2, "negro", "solo_laser", "subir", "redoble", "redoble", cubos="cruzados", puntas="estrobo"),
       color="dos", colores_tag=("rojo", "verde")),
    _N("Láser a fondo", "Bailable", "Sólo láser",
       "Sólo láser a todo: puntas en flash con los cubos girando rápido y el K800 cambiando de figura en cada golpe",
       ["#ff0000", "#ff3000", "#00ff00", "#30ff00"],
       M(4, "negro", "solo_laser", "abanico_golpe", "flash", "golpe", cubos="rapido", puntas="estrobo"),
       M(4, "negro", "solo_laser", "pendulo", "no", "onda", cubos="abre", puntas="alterna"),
       M(4, "negro", "solo_laser", "amplio", "flash", "redoble", cubos="golpe", puntas="estrobo"),
       color="dos", colores_tag=("rojo", "verde")),
]


# ============================================================ familias por color

# (nombre, colores para los filtros, color, su vecino) — los blancos de la paleta: k8000 y k9500
SOLOS = [
    ("Rojo", ("rojo",), "#ff0000", "#ff2a00"),
    ("Ámbar", ("naranja",), "#ff8a00", "#ffa500"),
    ("Amarillo", ("amarillo",), "#ffd400", "#ffe85a"),
    ("Verde", ("verde",), "#00ff30", "#50ff00"),
    ("Cian", ("cian",), "#00e5ff", "#00ffc8"),
    ("Azul", ("azul",), "#0030ff", "#0068ff"),
    ("Violeta", ("violeta",), "#7a00ff", "uv"),
    ("Rosa", ("rosa",), "#ff0090", "#ff40c0"),
    ("Blanco", ("blanco",), "k6500", "k8500"),
]
# (nombre, colores, color A, variante A, color B, variante B)
DOBLES = [
    ("Rojo y azul", ("rojo", "azul"), "#ff0000", "#ff2000", "#0030ff", "#0060ff"),
    ("Azul y blanco", ("azul", "blanco"), "#0030ff", "#0050ff", "k8000", "k9500"),
    ("Verde y violeta", ("verde", "violeta"), "#00ff30", "#40ff00", "#7a00ff", "uv"),
    ("Ámbar y celeste", ("naranja", "cian"), "#ff8a00", "#ffa000", "#00c8ff", "#00e0ff"),
    ("Rosa y cian", ("rosa", "cian"), "#ff0090", "#ff40c0", "#00e5ff", "#00ffd0"),
]


def _paleta(c) -> list:
    if len(c) == 4:                                  # un color: el color, su vecino y dos blancos
        _, _, a, b = c
        if a.startswith("k"):                        # blanco: con un frío azulado y un cálido de acento
            return [a, b, "#3060ff", "#ffa040"]
        return [a, b, "k8000", "k9500"]
    _, _, a, a2, b, b2 = c                           # dos colores: A, variante, B, variante
    return [a, a2, b, b2]


def _rot(lista, i, k=0):
    return lista[(i + k) % len(lista)]


LENTOS = ["amplio", "ocho", "espejo", "circulo", "barrido", "pendulo", "encuentro"]
VIVOS = ["pendulo", "espejo", "rebote", "barrido", "ocho", "encuentro"]
FUERTES = ["saltos", "abanico_golpe", "amplio", "barrido", "pendulo"]
CUBOS = ["abre", "cruzados", "golpe", "lento", "rapido"]


def _familias() -> list:
    escenas = []
    colores = SOLOS + DOBLES
    for i, c in enumerate(colores):
        nombre, tags = c[0], c[1]
        doble = len(c) == 6
        pal = _paleta(c)
        solido = "solido_dos" if doble else "solido"
        tono = "solido_dos" if doble else "tono"
        extra = dict(color=("dos" if doble else tags[0]), colores_tag=tags)
        en = nombre[0].lower() + nombre[1:]

        # 1. Para cantar: color fuerte y sólido en todas (las dos caras y los cubos iguales),
        # cabezas despacio para muchos lados, sin flash; láser apagado (zoom mínimo) o suave
        laser_suave = "respira" if i % 3 == 0 else "apagado"
        escenas.append(_N(
            f"{nombre} · Para cantar", "Tranqui", "Para cantar",
            f"Para cantar: {en} fuerte en los PAR y el mismo en las cabezas, que se mueven despacio para muchos lados",
            pal,
            M(8, solido, "fija", _rot(LENTOS, i), cubos=_rot(CUBOS, i, 0) if i % 2 else "abre", caras="igual",
              laser="apagado", puntas="no"),
            M(8, solido, "respira", _rot(LENTOS, i, 2), cubos="cruzados", caras="igual", laser=laser_suave, puntas="no"),
            M(8, solido, "fija", _rot(LENTOS, i, 4), cubos="lento" if i % 2 == 0 else "abre", caras="igual",
              laser="apagado", puntas="no"),
            velocidad="Tranqui", **extra))

        # 2. Balada: el color y su vecino que respiran, péndulos y ochos lentos
        escenas.append(_N(
            f"{nombre} · Balada", "Tranqui", "Balada",
            f"Balada en {en}: tonos que respiran, péndulos y ochos lentos, láser creciendo despacio",
            pal,
            M(8, tono, "respira", _rot(["pendulo", "ocho", "circulo"], i), cubos="lento", caras="vecino"),
            M(8, "suave" if not doble else "duo", "ola", _rot(["ocho", "encuentro", "espejo", "barrido", "circulo"], i),
              laser="respira",
              cubos="abre", caras="igual" if doble else "vecino"),
            velocidad="Tranqui", **extra))

        # 3. Ola: olas del color con barridos sincronizados (rápida pero suave)
        escenas.append(_N(
            f"{nombre} · Ola", "Rápida", "Ola de color",
            f"Olas de {en} que corren por las luces con barridos sincronizados",
            pal,
            M(4, tono, "ola", _rot(["barrido", "ola", "encuentro"], i), "tiras_fijas" if i % 2 else "no",
              "onda", cubos="abre", caras="vecino"),
            M(4, "ola", "cascada", _rot(["ocho", "ballyhoo", "espejo", "pendulo", "circulo"], i), "no", "respira",
              cubos=_rot(CUBOS, i)),
            velocidad="Media", **extra))

        # 4. Movida: golpes en el tiempo, péndulo y espejo, cubos que se cruzan
        escenas.append(_N(
            f"{nombre} · Movida", "Rápida", "Movida",
            f"{nombre} con golpes al tiempo, destellos de blanco y cabezas en péndulo y espejo",
            pal,
            M(4, tono, "golpe", _rot(VIVOS, i), "tiras_acento", "golpe", cubos="cruzados", caras="blanco"),
            M(4, "destello", "contratiempo", _rot(VIVOS, i, 2), "contratiempo", "onda", cubos="abre", caras="alterna"),
            M(4, solido, "cascada", _rot(VIVOS, i, 4), "tiras_ritmo", "cruce", cubos=_rot(CUBOS, i), caras="igual"),
            velocidad="Media", **extra))

        # 5. Pulso: corcheas, cascadas y saltos, estrobo en el contratiempo
        escenas.append(_N(
            f"{nombre} · Pulso", "Rápida", "Pulso",
            f"{nombre} en corcheas y cascadas, cabezas a los saltos y estrobo en el contratiempo",
            pal,
            M(4, tono, "corcheas", _rot(FUERTES, i), "contratiempo", "golpe", cubos="golpe", caras="alterna"),
            M(4, "cadena" if doble else "destello", _rot(["cascada", "cuarteto", "clave"], i), _rot(FUERTES, i, 2),
              "golpe", "cruce", cubos="cruzados"),
            M(2, solido, "redoble", "subir", "redoble", "redoble", cubos="abre", caras="igual", remate="apagon"),
            velocidad="Rápida", **extra))

        # 6. Fiesta: golpe, subida al techo con redoble, apagón y drop en blanco
        escenas.append(_N(
            f"{nombre} · Fiesta", "Bailable", "Fiesta",
            f"Fiesta en {en}: golpes, subida al techo con redoble, apagón y drop con estrobo",
            pal,
            M(4, "golpe", _rot(["golpe", "dembow", "corcheas"], i), _rot(VIVOS, i, 1), "tiras_ritmo", "golpe",
              cubos="cruzados", caras="contraste"),
            M(2, solido, "redoble", "subir", "redoble", "redoble", caras="igual", remate="apagon"),
            M(4, "acento", "golpe", _rot(FUERTES, i, 1), "todo", "cruce", cubos="golpe", caras="alterna"),
            M(4, tono, "cascada", _rot(["barrido", "ocho", "pendulo"], i), "contratiempo", "onda", cubos="rapido"),
            velocidad="A fondo", **extra))

        # 7. Color y flash: color definido y sólido → flash marcado → color → flash en blanco,
        # por frases de 8 tiempos, con mucho movimiento para varios lados
        escenas.append(_N(
            f"{nombre} · Color y flash", "Bailable", "Color + flash",
            f"{nombre} sólido en todas las luces, después flash marcado, con las cabezas para todos lados",
            pal,
            M(2, solido, "fija", "amplio", "no", _rot(["onda", "golpe", "apagado"], i), cubos="cruzados",
              caras="igual"),
            M(2, solido, "flash", _rot(["saltos", "amplio", "abanico_golpe", "pendulo"], i), "flash", "golpe", cubos="golpe",
              caras="igual"),
            M(2, solido, "apagon_uno", _rot(["barrido", "pendulo", "amplio", "encuentro", "ocho"], i), "golpe", "cruce",
              cubos="abre",
              caras="igual"),
            M(2, "blanco", "flash", "saltos", "flash", "redoble", cubos="cruzados", remate="apagon"),
            velocidad="A fondo", **extra))

        # 8. Láser: el láser y las puntas protagonistas, cubos girando y el color de fondo
        escenas.append(_N(
            f"{nombre} · Láser", "Bailable", "Láser",
            f"Láser protagonista sobre {en}: figuras en cada golpe, rayos de las puntas girando con los cubos",
            pal,
            M(4, tono, "golpe", _rot(["encuentro", "ocho", "espejo"], i), "tiras_acento", "golpe", cubos="lento",
              caras="vecino", puntas="alterna"),
            M(4, solido, "cascada", _rot(["barrido", "amplio", "pendulo"], i), "contratiempo", "cruce",
              cubos="rapido", caras="igual", puntas="golpe"),
            M(4, "destello", "corcheas", _rot(FUERTES, i, 3), "golpe", "redoble", cubos="golpe", caras="alterna",
              puntas="estrobo"),
            velocidad="Rápida", **extra))
    return escenas


NUEVAS = A_MANO + _familias()
