/** Fecha y hora en formato local de Colombia; una raya si no hay fecha. */
export function fecha(valor: string | null | undefined): string {
  if (!valor) return "—";
  return new Date(valor).toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Bogota" });
}
