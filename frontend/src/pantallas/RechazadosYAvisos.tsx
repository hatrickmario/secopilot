import type { Aviso, Documento } from "../api/cliente";
import { etiqueta } from "../etiquetas";

/** Lo que no se guardó al expandir un ZIP, con el ZIP del que viene y su causa. */
export function Rechazados({ documentos }: { documentos: Documento[] }) {
  const rechazados = documentos.flatMap((zip) =>
    (zip.rechazados ?? []).map((r) => ({ ...r, zip: zip.nombre, clave: `${zip.id}/${r.ruta_interna}` })),
  );
  if (rechazados.length === 0) return null;
  return (
    <section aria-label="Rechazados">
      <h2>Rechazados</h2>
      <ul>
        {rechazados.map((r) => (
          // Sin ruta interna, lo rechazado es el propio ZIP.
          <li key={r.clave}>
            {`${r.ruta_interna ? `${r.ruta_interna} (en ${r.zip})` : r.zip}: ${etiqueta(r.causa)}`}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Los avisos del borrador, con el texto que entrega la API. */
export function Avisos({ avisos }: { avisos: Aviso[] }) {
  if (avisos.length === 0) return null;
  return (
    <section aria-label="Avisos">
      <h2>Avisos</h2>
      <ul role="list">
        {avisos.map((aviso, i) => (
          <li key={`${aviso.codigo}-${i}`}>{aviso.texto}</li>
        ))}
      </ul>
    </section>
  );
}
