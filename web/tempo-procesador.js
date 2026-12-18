// Procesador de audio (AudioWorklet): corre en el hilo de audio, sin pausas aunque la
// pestaña quede de fondo. Cada 512 muestras manda la energía de los graves (bombo) y
// la energía total, para detectar golpes y tempo en la página.
class EnergiaGolpes extends AudioWorkletProcessor {
  constructor() {
    super();
    this.salto = 512;
    this.n = 0;
    this.bajo = 0;          // filtro pasabajos de un polo (~150 Hz) para el bombo
    this.eBajo = 0;
    this.eTotal = 0;
    this.a = 1 - Math.exp(-2 * Math.PI * 150 / sampleRate);
  }

  process(entradas) {
    const canal = entradas[0] && entradas[0][0];
    if (!canal) return true;
    for (let i = 0; i < canal.length; i++) {
      const x = canal[i];
      this.bajo += this.a * (x - this.bajo);
      this.eBajo += this.bajo * this.bajo;
      this.eTotal += x * x;
      if (++this.n >= this.salto) {
        this.port.postMessage([this.eBajo / this.salto, this.eTotal / this.salto, currentTime]);
        this.n = 0; this.eBajo = 0; this.eTotal = 0;
      }
    }
    return true;
  }
}

registerProcessor("energia-golpes", EnergiaGolpes);
