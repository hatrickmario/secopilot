// Conversión de los valores que se escriben en el detalle de la licitación. Colombia no tiene horario de verano: su
// zona es siempre UTC-05:00.

const DESFASE_BOGOTA_MS = 5 * 60 * 60 * 1000;

/** El valor de un `input type="datetime-local"` con la hora de Bogotá de una fecha ISO 8601. */
export function aCampoBogota(valor: string | null): string {
  if (!valor) return "";
  return new Date(new Date(valor).getTime() - DESFASE_BOGOTA_MS).toISOString().slice(0, 16);
}

/** La fecha ISO 8601 con zona de lo escrito en el campo, que es hora de Bogotá. */
export function deCampoBogota(campo: string): string {
  return `${campo.length === 16 ? `${campo}:00` : campo}-05:00`;
}

/**
 * Cadena decimal con punto y dos decimales como mucho. Se envía tal cual, sin pasar por `Number`, y no admite
 * separadores de miles: «200.000» no se puede leer como doscientos.
 */
export const PRESUPUESTO_VALIDO = /^\d+(\.\d{1,2})?$/;

/** Una cadena decimal con los separadores de es-CO y sus mismos decimales, sin pasar por `Number`. */
export function conMiles(valor: string | null): string {
  if (valor === null) return "—";
  const partes = /^(\d+)(?:\.(\d+))?$/.exec(valor);
  if (!partes) return valor;
  const entero = partes[1].replace(/\B(?=(\d{3})+$)/g, ".");
  return partes[2] === undefined ? entero : `${entero},${partes[2]}`;
}
