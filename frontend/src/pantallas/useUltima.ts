import { useState } from "react";

/**
 * Para que la respuesta de una lectura antigua no pise una más reciente. `turno()` se pide antes de leer y devuelve la
 * función que, al llegar la respuesta, dice si se aplica. `descartarEnVuelo()` anula las lecturas ya pedidas: tras una
 * escritura, lo que traigan es anterior a ella.
 */
export function useUltima() {
  return useState(() => {
    let emitida = 0;
    let aplicada = 0;
    return {
      turno() {
        const numero = ++emitida;
        return () => {
          if (numero <= aplicada) return false;
          aplicada = numero;
          return true;
        };
      },
      descartarEnVuelo() {
        aplicada = emitida;
      },
    };
  })[0];
}
