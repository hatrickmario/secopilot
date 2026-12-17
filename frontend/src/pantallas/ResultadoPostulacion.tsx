import { useCallback, useEffect, useRef, useState } from "react";

import { leerAvancePostulacion, listarResultados, type Avance, type Resultado } from "../api/cliente";
import { etiqueta, etiquetaCumplimiento } from "../etiquetas";
import { Enlace } from "./Enlace";
import { PanelAvance, SONDEO_MS } from "./PanelAvance";

/** Avance del análisis y resultado por requisito (design.md de interfaz-empresa, respuestas 3 y 4). */
export function ResultadoPostulacion({ id }: { id: string }) {
  const [avance, setAvance] = useState<Avance | null>(null);
  const [sondeos, setSondeos] = useState(0);
  const [resultados, setResultados] = useState<Resultado[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const analizabaAntes = useRef(false);

  const refrescarResultados = useCallback(() => {
    listarResultados(id)
      .then((lista) => setResultados(lista.elementos))
      .catch(() => setError("No se pudo leer el resultado."));
  }, [id]);

  const refrescarAvance = useCallback(() => {
    leerAvancePostulacion(id)
      .then((nuevo) => {
        setAvance(nuevo);
        setSondeos((n) => n + 1);
      })
      .catch(() => setError("No se pudo leer el avance."));
  }, [id]);

  useEffect(() => {
    refrescarAvance();
    refrescarResultados();
  }, [refrescarAvance, refrescarResultados]);

  // El sondeo termina cuando `etapa_en_curso` es `null` (respuesta 4); entonces se vuelve a leer el resultado.
  useEffect(() => {
    const analiza = avance?.etapa_en_curso != null;
    if (analizabaAntes.current && !analiza) refrescarResultados();
    analizabaAntes.current = analiza;
    if (!analiza) return;
    const temporizador = setTimeout(refrescarAvance, SONDEO_MS);
    return () => clearTimeout(temporizador);
  }, [avance, sondeos, refrescarAvance, refrescarResultados]);

  return (
    <main>
      <p>
        <Enlace a={`/postulaciones/${id}`}>Volver a la postulación</Enlace>
      </p>
      <h1>Resultado del análisis</h1>
      {error && <p role="alert">{error}</p>}
      <PanelAvance avance={avance} />
      {resultados === null ? (
        <p>Cargando…</p>
      ) : (
        <table aria-label="Resultado por requisito">
          <thead>
            <tr>
              <th>Requisito</th>
              <th>Tipo</th>
              <th>Estado</th>
              <th>Explicación</th>
              <th>Página citada</th>
            </tr>
          </thead>
          <tbody>
            {resultados.map((r) => (
              <tr key={r.requisito_id}>
                <td>{r.texto_literal}</td>
                <td>{etiqueta(r.tipo)}</td>
                <td>{etiquetaCumplimiento(r.estado)}</td>
                <td>{r.explicacion ?? r.motivo ?? "—"}</td>
                <td>{r.cita_evidencia ? `Página ${r.cita_evidencia.pagina}` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
