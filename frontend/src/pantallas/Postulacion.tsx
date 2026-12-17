import { useCallback, useEffect, useState } from "react";

import {
  cargarEvidencias,
  confirmarPostulacion,
  ErrorApi,
  leerLicitacion,
  leerPostulacion,
  listarRepositorio,
  type Documento,
  type Postulacion as DatosPostulacion,
  type Rechazado,
} from "../api/cliente";
import { etiqueta } from "../etiquetas";
import { navegar } from "../rutas";
import { Enlace } from "./Enlace";
import { FormularioCarga, textoError } from "./FormularioCarga";
import { SONDEO_MS } from "./PanelAvance";

const EN_PROCESO = new Set(["en_cola", "en_procesamiento"]);

/** Postulación de la empresa: evidencias por requisito y confirmación (design.md de interfaz-empresa, respuesta 2). */
export function Postulacion({ id }: { id: string }) {
  const [postulacion, setPostulacion] = useState<DatosPostulacion | null>(null);
  const [codigo, setCodigo] = useState<string | null>(null);
  const [repositorio, setRepositorio] = useState<Map<string, Documento>>(new Map());
  const [sondeos, setSondeos] = useState(0);
  const [cargandoEn, setCargandoEn] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmando, setConfirmando] = useState(false);

  const refrescarRepositorio = useCallback(() => {
    listarRepositorio()
      .then((lista) => {
        setRepositorio(new Map(lista.elementos.map((d) => [d.id, d])));
        setSondeos((n) => n + 1);
      })
      .catch(() => setError("No se pudo leer el estado de los documentos."));
  }, []);

  useEffect(() => {
    leerPostulacion(id)
      .then((p) => {
        setPostulacion(p);
        return leerLicitacion(p.licitacion_id).then((l) => setCodigo(l.codigo));
      })
      .catch((e: unknown) =>
        setError(e instanceof ErrorApi && e.status === 404 ? "La postulación no existe." : "No se pudo cargar."),
      );
    refrescarRepositorio();
  }, [id, refrescarRepositorio]);

  const vinculados = postulacion?.requisitos.flatMap((r) => r.evidencias) ?? [];
  const pendientes = vinculados.filter((d) => {
    const documento = repositorio.get(d);
    return !documento || EN_PROCESO.has(documento.estado);
  });
  const fallidos = vinculados.filter((d) => {
    const documento = repositorio.get(d);
    return documento && !EN_PROCESO.has(documento.estado) && documento.estado !== "procesado";
  });

  // Sondeo del repositorio cada 2 s mientras alguna evidencia vinculada siga en cola o en procesamiento.
  useEffect(() => {
    if (pendientes.length === 0) return;
    const temporizador = setTimeout(refrescarRepositorio, SONDEO_MS);
    return () => clearTimeout(temporizador);
  }, [pendientes.length, sondeos, refrescarRepositorio]);

  async function alSubir(requisitoId: string, archivos: File[]): Promise<Rechazado[]> {
    const resultado = await cargarEvidencias(id, requisitoId, archivos);
    setRepositorio((actual) => new Map([...actual, ...resultado.guardados.map((d) => [d.id, d] as const)]));
    setPostulacion((actual) =>
      actual
        ? {
            ...actual,
            requisitos: actual.requisitos.map((r) =>
              r.requisito_id === requisitoId
                ? { ...r, evidencias: [...r.evidencias, ...resultado.guardados.map((d) => d.id).filter((d) => !r.evidencias.includes(d))] }
                : r,
            ),
          }
        : actual,
    );
    if (resultado.guardados.length > 0) refrescarRepositorio();
    return resultado.rechazados;
  }

  async function confirmar() {
    setConfirmando(true);
    setError(null);
    try {
      await confirmarPostulacion(id);
      navegar(`/postulaciones/${id}/resultado`);
    } catch (e) {
      setError(textoError(e, "No se pudo confirmar la postulación."));
      setConfirmando(false);
    }
  }

  if (!postulacion) {
    return (
      <main>
        <p>
          <Enlace a="/catalogo">Volver al catálogo</Enlace>
        </p>
        {error ? <p role="alert">{error}</p> : <p>Cargando…</p>}
      </main>
    );
  }

  const editable = postulacion.estado === "borrador";
  const requisitoEnCarga = postulacion.requisitos.find((r) => r.requisito_id === cargandoEn);

  return (
    <main>
      <p>
        <Enlace a="/catalogo">Volver al catálogo</Enlace>
      </p>
      <h1>Postulación{codigo ? ` a ${codigo}` : ""}</h1>
      <p>
        Estado: <strong>{etiqueta(postulacion.estado)}</strong>
        {!editable && (
          <>
            {" · "}
            <Enlace a={`/postulaciones/${id}/resultado`}>Ver resultado</Enlace>
          </>
        )}
      </p>
      {error && <p role="alert">{error}</p>}

      <table aria-label="Requisitos de la postulación">
        <thead>
          <tr>
            <th>Requisito</th>
            <th>Tipo</th>
            <th>Categoría</th>
            <th>Documentos</th>
            {editable && <th>Acciones</th>}
          </tr>
        </thead>
        <tbody>
          {postulacion.requisitos.map((r) => (
            <tr key={r.requisito_id}>
              <td>{r.texto_literal}</td>
              <td>{etiqueta(r.tipo)}</td>
              <td>{etiqueta(r.categoria)}</td>
              <td>
                {r.evidencias.length === 0
                  ? "Sin documentos"
                  : r.evidencias
                      .map((d) => {
                        const documento = repositorio.get(d);
                        return documento ? `${documento.nombre} (${etiqueta(documento.estado)})` : "Documento";
                      })
                      .join(", ")}
              </td>
              {editable && (
                <td>
                  <button type="button" onClick={() => setCargandoEn(r.requisito_id)}>
                    Cargar documentos
                  </button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>

      {editable && requisitoEnCarga && (
        <section aria-label="Carga de documentos">
          <p>Documentos para: {requisitoEnCarga.texto_literal}</p>
          <FormularioCarga
            key={requisitoEnCarga.requisito_id}
            titulo="Cargar documentos"
            abiertoAlInicio
            alCerrar={() => setCargandoEn(null)}
            alSubir={(archivos) => alSubir(requisitoEnCarga.requisito_id, archivos)}
          />
        </section>
      )}

      {editable && (
        <>
          {pendientes.length > 0 && <p>Esperando a que se procesen {pendientes.length} documentos…</p>}
          {fallidos.length > 0 && (
            <p>Hay documentos que no se pudieron procesar: la postulación no se puede confirmar con ellos.</p>
          )}
          <button
            type="button"
            onClick={confirmar}
            disabled={confirmando || pendientes.length > 0 || fallidos.length > 0}
          >
            Confirmar e iniciar análisis
          </button>
        </>
      )}
    </main>
  );
}
