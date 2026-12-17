import type { Avance } from "../api/cliente";
import { etiqueta } from "../etiquetas";

/** Hay trabajos pendientes o en curso: el sondeo sigue (ADR-008 §3.9). */
export const hayTrabajo = (avance: Avance | null) =>
  avance?.etapas.some((e) => e.pendiente > 0 || e.en_curso > 0) ?? false;

/** Intervalo del sondeo del avance mientras haya trabajos pendientes o en curso (ADR-008 §3.9). */
export const SONDEO_MS = 2000;

export function PanelAvance({ avance }: { avance: Avance | null }) {
  const etapas = avance?.etapas ?? [];
  return (
    <section aria-label="Avance">
      <h2>Avance</h2>
      {etapas.length === 0 ? (
        <p>Sin trabajos en cola.</p>
      ) : (
        <>
          <p>{hayTrabajo(avance) ? "Procesando…" : "Procesamiento terminado."}</p>
          <ul>
            {etapas.map((e) => {
              const partes = [`${etiqueta(e.etapa)}: ${e.hecho} de ${e.total} hechos`];
              if (e.en_curso) partes.push(`${e.en_curso} en procesamiento`);
              if (e.pendiente) partes.push(`${e.pendiente} en cola`);
              if (e.fallido) partes.push(`${e.fallido} fallidos (${e.fallidos.map((f) => f.causa).join(", ")})`);
              return <li key={e.etapa}>{partes.join(", ")}</li>;
            })}
          </ul>
        </>
      )}
    </section>
  );
}
