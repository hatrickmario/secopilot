import { useEffect, useState } from "react";

import { aplicar, listarLicitaciones, listarPostulaciones, type LicitacionResumen } from "../api/cliente";
import { fecha } from "../fechas";
import { navegar } from "../rutas";
import { Enlace } from "./Enlace";
import { textoError } from "./FormularioCarga";

/** Catálogo de la empresa: las licitaciones publicadas y, en cada una, aplicar o abrir su postulación. */
export function Catalogo() {
  const [licitaciones, setLicitaciones] = useState<LicitacionResumen[] | null>(null);
  const [postuladas, setPostuladas] = useState<Map<string, string>>(new Map());
  const [error, setError] = useState<string | null>(null);
  const [aplicando, setAplicando] = useState<string | null>(null);

  useEffect(() => {
    let vigente = true;
    Promise.all([listarLicitaciones(), listarPostulaciones()])
      .then(([lista, postulaciones]) => {
        if (!vigente) return;
        setLicitaciones(lista.elementos.filter((l) => l.estado === "publicada"));
        setPostuladas(new Map(postulaciones.elementos.map((p) => [p.licitacion_id, p.id])));
      })
      .catch(() => vigente && setError("No se pudo cargar el catálogo."));
    return () => {
      vigente = false;
    };
  }, []);

  async function aplicarA(licitacionId: string) {
    setAplicando(licitacionId);
    setError(null);
    try {
      const postulacion = await aplicar(licitacionId);
      navegar(`/postulaciones/${postulacion.id}`);
    } catch (e) {
      setError(textoError(e, "No se pudo aplicar a la licitación."));
      setAplicando(null);
    }
  }

  return (
    <main>
      <h1>Catálogo de licitaciones</h1>
      {error && <p role="alert">{error}</p>}
      {licitaciones === null && !error && <p>Cargando…</p>}
      {licitaciones && licitaciones.length === 0 && <p>Aún no hay licitaciones publicadas.</p>}
      {licitaciones && licitaciones.length > 0 && (
        <table aria-label="Licitaciones publicadas">
          <thead>
            <tr>
              <th>Código</th>
              <th>Objeto</th>
              <th>Entidad</th>
              <th>Cierre</th>
              <th>Postulación</th>
            </tr>
          </thead>
          <tbody>
            {licitaciones.map((l) => {
              const postulacion = postuladas.get(l.id);
              return (
                <tr key={l.id}>
                  <td>{l.codigo}</td>
                  <td>{l.objeto ?? "—"}</td>
                  <td>{l.entidad ?? "—"}</td>
                  <td>{fecha(l.fecha_cierre)}</td>
                  <td>
                    {postulacion ? (
                      <Enlace a={`/postulaciones/${postulacion}`}>Ver postulación</Enlace>
                    ) : (
                      <button type="button" onClick={() => aplicarA(l.id)} disabled={aplicando !== null}>
                        Aplicar
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </main>
  );
}
