"use strict";
// Generador de códigos QR mínimo, sin bibliotecas (para abrir /movil desde el celular).
// Modo byte (UTF-8), corrección de errores nivel M, versiones 1 a 10 (hasta 213 bytes:
// sobra para una dirección). Sigue la norma ISO/IEC 18004, como el generador de Nayuki.
{
const ECC_M = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26];        // palabras de corrección por bloque
const BLOQUES_M = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5];             // bloques
const FORMATO_M = 0;                                               // bits del nivel M en el formato

function modulosCrudos(v) {
  let r = (16 * v + 128) * v + 64;
  if (v >= 2) {
    const n = Math.floor(v / 7) + 2;
    r -= (25 * n - 10) * n - 55;
    if (v >= 7) r -= 36;
  }
  return r;
}
const palabrasDatos = (v) => Math.floor(modulosCrudos(v) / 8) - ECC_M[v] * BLOQUES_M[v];

// ---- Reed-Solomon en GF(256), polinomio 0x11D
function mult(x, y) {
  let z = 0;
  for (let i = 7; i >= 0; i--) {
    z = (z << 1) ^ ((z >>> 7) * 0x11D);
    z ^= ((y >>> i) & 1) * x;
  }
  return z;
}
function divisor(grado) {
  const r = new Array(grado).fill(0);
  r[grado - 1] = 1;
  let raiz = 1;
  for (let i = 0; i < grado; i++) {
    for (let j = 0; j < r.length; j++) {
      r[j] = mult(r[j], raiz);
      if (j + 1 < r.length) r[j] ^= r[j + 1];
    }
    raiz = mult(raiz, 0x02);
  }
  return r;
}
function resto(datos, div) {
  const r = div.map(() => 0);
  for (const b of datos) {
    const f = b ^ r.shift();
    r.push(0);
    div.forEach((c, i) => { r[i] ^= mult(c, f); });
  }
  return r;
}

function conCorreccion(datos, v) {
  const nBloques = BLOQUES_M[v], largoEcc = ECC_M[v];
  const crudas = Math.floor(modulosCrudos(v) / 8);
  const cortos = nBloques - (crudas % nBloques);
  const largoCorto = Math.floor(crudas / nBloques);
  const div = divisor(largoEcc);
  const bloques = [];
  for (let i = 0, k = 0; i < nBloques; i++) {
    const dat = datos.slice(k, k + largoCorto - largoEcc + (i < cortos ? 0 : 1));
    k += dat.length;
    const ecc = resto(dat, div);
    if (i < cortos) dat.push(0);
    bloques.push(dat.concat(ecc));
  }
  const salida = [];
  for (let i = 0; i < bloques[0].length; i++) {
    bloques.forEach((b, j) => { if (i !== largoCorto - largoEcc || j >= cortos) salida.push(b[i]); });
  }
  return salida;
}

// ---- datos: modo byte
function palabras(texto) {
  const bytes = [...new TextEncoder().encode(texto)];
  let v = 1;
  const bitsCuenta = (ver) => (ver <= 9 ? 8 : 16);
  while (v <= 10 && 4 + bitsCuenta(v) + bytes.length * 8 > palabrasDatos(v) * 8) v++;
  if (v > 10) throw new Error("texto demasiado largo para el QR");
  const bits = [];
  const poner = (valor, n) => { for (let i = n - 1; i >= 0; i--) bits.push((valor >>> i) & 1); };
  poner(0b0100, 4);
  poner(bytes.length, bitsCuenta(v));
  bytes.forEach((b) => poner(b, 8));
  const capacidad = palabrasDatos(v) * 8;
  poner(0, Math.min(4, capacidad - bits.length));
  poner(0, (8 - (bits.length % 8)) % 8);
  for (let relleno = 0xEC; bits.length < capacidad; relleno ^= 0xEC ^ 0x11) poner(relleno, 8);
  const datos = [];
  for (let i = 0; i < bits.length; i += 8) datos.push(bits.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));
  return { v, datos };
}

// ---- matriz
function matriz(texto) {
  const { v, datos } = palabras(texto);
  const n = v * 4 + 17;
  const mod = Array.from({ length: n }, () => new Array(n).fill(false));
  const fijo = Array.from({ length: n }, () => new Array(n).fill(false));
  const poner = (x, y, oscuro) => { mod[y][x] = oscuro; fijo[y][x] = true; };

  for (let i = 0; i < n; i++) { poner(6, i, i % 2 === 0); poner(i, 6, i % 2 === 0); }
  const buscador = (cx, cy) => {
    for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) {
      const d = Math.max(Math.abs(dx), Math.abs(dy)), x = cx + dx, y = cy + dy;
      if (x >= 0 && x < n && y >= 0 && y < n) poner(x, y, d !== 2 && d !== 4);
    }
  };
  buscador(3, 3); buscador(n - 4, 3); buscador(3, n - 4);
  const pos = [];
  if (v > 1) {
    const cant = Math.floor(v / 7) + 2;
    const paso = Math.ceil((v * 4 + 4) / (cant * 2 - 2)) * 2;
    pos.push(6);
    for (let p = n - 7; pos.length < cant; p -= paso) pos.splice(1, 0, p);
  }
  pos.forEach((a, i) => pos.forEach((b, j) => {
    if ((i === 0 && j === 0) || (i === 0 && j === pos.length - 1) || (i === pos.length - 1 && j === 0)) return;
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) poner(a + dx, b + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
  }));
  const formato = (mascara) => {
    const dato = (FORMATO_M << 3) | mascara;
    let r = dato;
    for (let i = 0; i < 10; i++) r = (r << 1) ^ ((r >>> 9) * 0x537);
    const bits = ((dato << 10) | r) ^ 0x5412;
    const bit = (i) => ((bits >>> i) & 1) !== 0;
    for (let i = 0; i <= 5; i++) poner(8, i, bit(i));
    poner(8, 7, bit(6)); poner(8, 8, bit(7)); poner(7, 8, bit(8));
    for (let i = 9; i < 15; i++) poner(14 - i, 8, bit(i));
    for (let i = 0; i < 8; i++) poner(n - 1 - i, 8, bit(i));
    for (let i = 8; i < 15; i++) poner(8, n - 15 + i, bit(i));
    poner(8, n - 8, true);
  };
  formato(0);                                       // reserva el lugar; se reescribe con la máscara
  if (v >= 7) {
    let r = v;
    for (let i = 0; i < 12; i++) r = (r << 1) ^ ((r >>> 11) * 0x1F25);
    const bits = (v << 12) | r;
    for (let i = 0; i < 18; i++) {
      const b = ((bits >>> i) & 1) !== 0, a = n - 11 + (i % 3), c = Math.floor(i / 3);
      poner(a, c, b); poner(c, a, b);
    }
  }
  // zigzag de las palabras (datos + corrección)
  const todo = conCorreccion(datos, v);
  let i = 0;
  for (let derecha = n - 1; derecha >= 1; derecha -= 2) {
    if (derecha === 6) derecha = 5;
    for (let vert = 0; vert < n; vert++) for (let j = 0; j < 2; j++) {
      const x = derecha - j, arriba = ((derecha + 1) & 2) === 0, y = arriba ? n - 1 - vert : vert;
      if (!fijo[y][x] && i < todo.length * 8) { mod[y][x] = ((todo[i >>> 3] >>> (7 - (i & 7))) & 1) !== 0; i++; }
    }
  }
  // máscara con menos penalidad
  const condiciones = [
    (x, y) => (x + y) % 2 === 0, (x, y) => y % 2 === 0, (x) => x % 3 === 0, (x, y) => (x + y) % 3 === 0,
    (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0, (x, y) => (x * y) % 2 + (x * y) % 3 === 0,
    (x, y) => ((x * y) % 2 + (x * y) % 3) % 2 === 0, (x, y) => ((x + y) % 2 + (x * y) % 3) % 2 === 0,
  ];
  const aplicar = (k) => {
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (!fijo[y][x] && condiciones[k](x, y)) mod[y][x] = !mod[y][x];
  };
  let mejor = 0, menor = Infinity;
  for (let k = 0; k < 8; k++) {
    aplicar(k); formato(k);
    const p = penalidad(mod, n);
    if (p < menor) { menor = p; mejor = k; }
    aplicar(k);                                     // deshace (XOR)
  }
  aplicar(mejor); formato(mejor);
  return mod;
}

function penalidad(m, n) {
  let p = 0, oscuros = 0;
  const lineas = [];
  for (let y = 0; y < n; y++) {
    lineas.push(m[y].map((b) => (b ? "1" : "0")).join(""));
    lineas.push(m.map((fila) => (fila[y] ? "1" : "0")).join(""));
  }
  for (const l of lineas) {
    for (const tramo of l.match(/0{5,}|1{5,}/g) || []) p += 3 + tramo.length - 5;
    const borde = "0000" + l + "0000";
    for (const patron of ["10111010000", "00001011101"]) {
      for (let i = borde.indexOf(patron); i >= 0; i = borde.indexOf(patron, i + 1)) p += 40;
    }
  }
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    if (m[y][x]) oscuros++;
    if (x < n - 1 && y < n - 1 && m[y][x] === m[y][x + 1] && m[y][x] === m[y + 1][x] && m[y][x] === m[y + 1][x + 1]) p += 3;
  }
  const total = n * n;
  p += (Math.ceil(Math.abs(oscuros * 20 - total * 10) / total) - 1) * 10;
  return p;
}

/** SVG del QR (con el margen blanco de 4 módulos que pide la norma). */
function svg(texto, tam = 220) {
  const m = matriz(texto), n = m.length, borde = 4, total = n + borde * 2;
  let d = "";
  m.forEach((fila, y) => fila.forEach((b, x) => { if (b) d += `M${x + borde} ${y + borde}h1v1h-1z`; }));
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" width="${tam}" height="${tam}" shape-rendering="crispEdges" role="img" aria-label="Código QR">` +
    `<rect width="${total}" height="${total}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;
}

window.QRMinimo = { matriz, svg };
}
