# Biblioteca de equipos

Un archivo JSON por modelo, en una carpeta por fabricante:
`biblioteca/<fabricante>/<modelo>.json`.

## Formato

| Campo | Qué es |
|---|---|
| `fabricante`, `modelo`, `codigo` | Identificación tal como figura en la caja o la etiqueta |
| `tipo` | `par`, `cabeza_movil`, `barra`, `estrobo`, `laser`, `humo`, `otro` |
| `fuente` | De dónde salió la tabla de canales (manual, foto, web) |
| `fisico` | Datos para el escenario 3D: `apertura_grados`, `pan_grados`, `tilt_grados`, `potencia_w`… `estimado` lista los que no salen del fabricante. PAR: `cantidad_leds`, `diametro_m` (3D), `ganancia` (`{"rojo": 1, "verde": 0.8, …}`, 0 a 1, corrección de color), `blanco_k` (temperatura del LED blanco, 1500–12000), `curva_dimmer` (`lineal` o `cuadratica`) |
| `notas` | Lo que hay que saber para usarla (modo DMX en el display, etc.) |
| `modos` | Cada modo DMX de la luz: `nombre` y `canales` |

Cada canal: `n` (posición desde la dirección de inicio, empieza en 1), `atributo`,
`nombre` y, si el canal tiene funciones por tramos, `rangos`
(`desde`, `hasta`, `nombre`, `tipo`). En equipos con varias partes (dos cabezas,
una tira aparte) cada canal lleva `celda` con el nombre de la parte: el mismo
atributo puede repetirse en distintas celdas.

## Atributos

La consola trabaja por atributo, no por canal. Los nombres son:

- `intensidad`
- `color.rojo`, `color.verde`, `color.azul`, `color.blanco`, `color.ambar`, `color.lima`, `color.uv`, `color.rueda`, `color.macro`
  (un tramo de macro con tipo `color` lleva `color` = `#rrggbb`: lo que da la luz ahí)
- `posicion.pan`, `posicion.pan_fino`, `posicion.tilt`, `posicion.tilt_fino`, `posicion.velocidad`
- `obturador` (estrobo / abierto / cerrado)
- `haz.gobo`, `haz.gobo_giro`, `haz.prisma`, `haz.foco`, `haz.zoom`
- `efecto.programa`, `efecto.velocidad`
- `laser.modo` (apagado / automático / manual), `laser.patron`, `laser.punto`, `laser.dibujo`
- `humo.salida` (cuánto humo larga), `humo.ventilador` (máquinas con ventilador / hazer)
- `control` (reset, funciones especiales)
- `otro`

## Equipos cargados

| Fabricante | Modelo | Modos | Fuente |
|---|---|---|---|
| Onica | Proton 18 LED RGB (OA-IL520) | 7 canales | Manual impreso |
| Genérico | PAR LED RGB / RGBW / RGBA / RGBWA+UV | 3–11 canales | Perfiles genéricos típicos (comparar con el manual) |
| Genérico | Láser K800 rojo/verde | 10 canales | Manual impreso, págs. 5–6 |
| Genérico | Doble cabeza con láser y tira dorada | 15 y 22 canales | Manual impreso, sección 4 |
| Genérico | Barra LED 8 / 12 píxeles RGB | 24 / 36 canales | Perfil genérico (celdas «Píxel N»; `fisico.pixeles`) |
| Genérico | Matrix 3×3 RGB | 27 canales | Perfil genérico (`fisico.pixeles` = 3 columnas × 3 filas) |
