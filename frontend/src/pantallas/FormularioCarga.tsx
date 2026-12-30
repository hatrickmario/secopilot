import { useState, type FormEvent } from "react";

import { ErrorApi, type Rechazado } from "../api/cliente";
import { etiqueta } from "../etiquetas";
import { AvisoIA } from "./AvisoIA";

/** Lo que la API admite en los documentos de una licitación. */
export const FORMATOS_LICITACION = ".pdf,.docx,.xlsx,.html,.htm,.zip,application/pdf";

/** El detalle de un error de la API para mostrarlo; si la publicación no se permite, lo que falta. */
export function textoError(error: unknown, porDefecto: string): string {
  if (error instanceof ErrorApi && error.problema?.condiciones_incumplidas?.length) {
    return `No se puede publicar: ${error.problema.condiciones_incumplidas.map(etiqueta).join("; ")}.`;
  }
  if (!(error instanceof ErrorApi) || !error.problema) return porDefecto;
  const { detail, causa } = error.problema;
  return causa ? `${detail} Causa: ${etiqueta(causa)}.` : detail;
}

/** Botón que abre el formulario de carga de PDF, siempre con el aviso de IA (spec «Aviso de IA»). */
export function FormularioCarga({
  titulo,
  alSubir,
  abiertoAlInicio = false,
  alCerrar,
  deLicitacion = false,
}: {
  titulo: string;
  alSubir: (archivos: File[]) => Promise<Rechazado[]>;
  /** Abierto sin pulsar el botón: cuando otro control decide dónde cargar (un requisito de la postulación). */
  abiertoAlInicio?: boolean;
  alCerrar?: () => void;
  /** Admite además DOCX, XLSX, HTML y ZIP. */
  deLicitacion?: boolean;
}) {
  const [abierto, setAbiertoInterno] = useState(abiertoAlInicio);
  const setAbierto = (valor: boolean) => {
    setAbiertoInterno(valor);
    if (!valor) alCerrar?.();
  };
  const [archivos, setArchivos] = useState<File[]>([]);
  const [rechazados, setRechazados] = useState<Rechazado[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [subiendo, setSubiendo] = useState(false);

  if (!abierto) {
    return (
      <button type="button" onClick={() => setAbierto(true)}>
        {titulo}
      </button>
    );
  }

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (archivos.length === 0) return;
    setSubiendo(true);
    setError(null);
    try {
      const rechazos = await alSubir(archivos);
      setRechazados(rechazos);
      setArchivos([]);
      if (rechazos.length === 0) setAbierto(false);
    } catch (e) {
      setError(textoError(e, "No se pudieron cargar los documentos."));
    } finally {
      setSubiendo(false);
    }
  }

  return (
    <form aria-label={titulo} onSubmit={enviar}>
      <AvisoIA />
      <label>
        Documentos PDF
        <input
          type="file"
          accept={deLicitacion ? FORMATOS_LICITACION : "application/pdf,.pdf"}
          multiple
          onChange={(e) => setArchivos(Array.from(e.target.files ?? []))}
        />
      </label>
      {deLicitacion && <p>También DOCX, XLSX, HTML y ZIP.</p>}
      <button type="submit" disabled={subiendo || archivos.length === 0}>
        Subir
      </button>
      <button type="button" onClick={() => setAbierto(false)}>
        Cancelar
      </button>
      {error && <p role="alert">{error}</p>}
      {rechazados.length > 0 && (
        <ul aria-label="Archivos rechazados">
          {rechazados.map((r) => (
            <li key={r.nombre}>{`${r.nombre}: ${etiqueta(r.causa)}`}</li>
          ))}
        </ul>
      )}
    </form>
  );
}
