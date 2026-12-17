import { useEffect, useState } from "react";

import { listarLicitaciones, type LicitacionResumen } from "../api/cliente";
import { etiqueta } from "../etiquetas";
import { fecha } from "../fechas";
import { Enlace } from "./Enlace";

export function Licitaciones() {
  const [licitaciones, setLicitaciones] = useState<LicitacionResumen[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let vigente = true;
    listarLicitaciones()
      .then((lista) => vigente && setLicitaciones(lista.elementos))
      .catch(() => vigente && setError("No se pudo cargar el listado."));
    return () => {
      vigente = false;
    };
  }, []);

  return (
    <main>
      <h1>Licitaciones</h1>
      <p>
        <Enlace a="/licitaciones/nueva">Nueva licitación</Enlace>
      </p>
      {error && <p role="alert">{error}</p>}
      {licitaciones === null && !error && <p>Cargando…</p>}
      {licitaciones && licitaciones.length === 0 && <p>Aún no hay licitaciones.</p>}
      {licitaciones && licitaciones.length > 0 && (
        <table aria-label="Licitaciones">
          <thead>
            <tr>
              <th>Código</th>
              <th>Objeto</th>
              <th>Entidad</th>
              <th>Cierre</th>
              <th>Estado</th>
            </tr>
          </thead>
          <tbody>
            {licitaciones.map((l) => (
              <tr key={l.id}>
                <td>
                  <Enlace a={`/licitaciones/${l.id}`}>{l.codigo}</Enlace>
                </td>
                <td>{l.objeto ?? "—"}</td>
                <td>{l.entidad ?? "—"}</td>
                <td>{fecha(l.fecha_cierre)}</td>
                <td>{etiqueta(l.estado)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
