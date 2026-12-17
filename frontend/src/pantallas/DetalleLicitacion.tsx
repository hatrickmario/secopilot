import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import {
  adjuntarDocumentos,
  confirmarPendientes,
  descartarRequisito,
  ErrorApi,
  leerAvance,
  leerLicitacion,
  listarDocumentos,
  listarRequisitos,
  publicarLicitacion,
  type Avance,
  type Documento,
  type Licitacion,
  type Rechazado,
  type Requisito,
} from "../api/cliente";
import { etiqueta } from "../etiquetas";
import { fecha } from "../fechas";
import { AvisoIA } from "./AvisoIA";
import { Enlace } from "./Enlace";

/** Intervalo del sondeo del avance mientras haya trabajos pendientes o en curso (ADR-008 §3.9). */
export const SONDEO_MS = 2000;

const hayTrabajo = (avance: Avance | null) =>
  avance?.etapas.some((e) => e.pendiente > 0 || e.en_curso > 0) ?? false;

function textoError(error: unknown, porDefecto: string): string {
  if (error instanceof ErrorApi && error.problema?.condiciones_incumplidas?.length) {
    return `No se puede publicar: ${error.problema.condiciones_incumplidas.map(etiqueta).join("; ")}.`;
  }
  return error instanceof ErrorApi && error.problema ? error.problema.detail : porDefecto;
}

export function DetalleLicitacion({ id }: { id: string }) {
  const [licitacion, setLicitacion] = useState<Licitacion | null>(null);
  const [documentos, setDocumentos] = useState<Documento[]>([]);
  const [avance, setAvance] = useState<Avance | null>(null);
  const [sondeos, setSondeos] = useState(0);
  const [requisitos, setRequisitos] = useState<Requisito[] | null>(null);
  const [soloPendientes, setSoloPendientes] = useState(false);
  const [versionRequisitos, setVersionRequisitos] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const trabajabaAntes = useRef(false);

  const refrescarDocumentos = useCallback(() => {
    listarDocumentos(id)
      .then((lista) => setDocumentos(lista.elementos))
      .catch(() => setError("No se pudieron cargar los documentos."));
  }, [id]);

  const refrescarAvance = useCallback(() => {
    leerAvance(id)
      .then((nuevo) => {
        setAvance(nuevo);
        setSondeos((n) => n + 1);
        setDocumentos((actuales) =>
          actuales.map((d) => {
            const estado = nuevo.documentos.find((x) => x.documento_id === d.id);
            return estado ? { ...d, estado: estado.estado, causa_fallo: estado.causa ?? d.causa_fallo } : d;
          }),
        );
      })
      .catch(() => setError("No se pudo leer el avance."));
  }, [id]);

  useEffect(() => {
    leerLicitacion(id)
      .then(setLicitacion)
      .catch((e: unknown) =>
        setError(e instanceof ErrorApi && e.status === 404 ? "La licitación no existe." : "No se pudo cargar."),
      );
    refrescarDocumentos();
    refrescarAvance();
  }, [id, refrescarDocumentos, refrescarAvance]);

  useEffect(() => {
    let vigente = true;
    listarRequisitos(id, soloPendientes)
      .then((lista) => vigente && setRequisitos(lista.elementos))
      .catch(() => vigente && setError("No se pudieron cargar las propuestas."));
    return () => {
      vigente = false;
    };
  }, [id, soloPendientes, versionRequisitos]);

  // Sondeo: cada respuesta (también un 304) programa la siguiente mientras quede trabajo. Al terminar, se vuelven a
  // leer los documentos y las propuestas, que la API ya tiene completos.
  useEffect(() => {
    const trabaja = hayTrabajo(avance);
    if (trabajabaAntes.current && !trabaja) {
      refrescarDocumentos();
      setVersionRequisitos((v) => v + 1);
    }
    trabajabaAntes.current = trabaja;
    if (!trabaja) return;
    const temporizador = setTimeout(refrescarAvance, SONDEO_MS);
    return () => clearTimeout(temporizador);
  }, [avance, sondeos, refrescarAvance, refrescarDocumentos]);

  async function alSubir(archivos: File[]): Promise<Rechazado[]> {
    const resultado = await adjuntarDocumentos(id, archivos);
    setDocumentos((actuales) => [
      ...actuales.filter((d) => !resultado.guardados.some((g) => g.id === d.id)),
      ...resultado.guardados,
    ]);
    if (resultado.guardados.length > 0) refrescarAvance();
    return resultado.rechazados;
  }

  async function confirmarTodos() {
    setError(null);
    try {
      const { confirmados } = await confirmarPendientes(id);
      setAviso(confirmados === 1 ? "Se confirmó 1 requisito." : `Se confirmaron ${confirmados} requisitos.`);
      setVersionRequisitos((v) => v + 1);
    } catch (e) {
      setError(textoError(e, "No se pudieron confirmar los pendientes."));
    }
  }

  async function descartar(requisito: Requisito, motivo: string): Promise<boolean> {
    setError(null);
    try {
      const actualizado = await descartarRequisito(id, requisito.id, motivo);
      setRequisitos((actuales) => actuales?.map((r) => (r.id === actualizado.id ? actualizado : r)) ?? null);
      return true;
    } catch (e) {
      setError(textoError(e, "No se pudo descartar el requisito."));
      return false;
    }
  }

  async function publicar() {
    setError(null);
    setAviso(null);
    try {
      setLicitacion(await publicarLicitacion(id));
      setAviso("La licitación está publicada: las empresas ya pueden verla.");
    } catch (e) {
      setError(textoError(e, "No se pudo publicar."));
    }
  }

  if (!licitacion) {
    return (
      <main>
        <p>
          <Enlace a="/licitaciones">Volver al listado</Enlace>
        </p>
        {error ? <p role="alert">{error}</p> : <p>Cargando…</p>}
      </main>
    );
  }

  const editable = licitacion.estado === "borrador";
  const ficha = licitacion.ficha;

  return (
    <main>
      <p>
        <Enlace a="/licitaciones">Volver al listado</Enlace>
      </p>
      <h1>Licitación {licitacion.codigo}</h1>
      <p>
        Estado: <strong>{etiqueta(licitacion.estado)}</strong>
        {licitacion.publicada_en && ` desde ${fecha(licitacion.publicada_en)}`}
      </p>
      <dl className="ficha">
        <dt>Nombre</dt>
        <dd>{ficha.nombre ?? "—"}</dd>
        <dt>Entidad</dt>
        <dd>{ficha.entidad ?? "—"}</dd>
        <dt>Objeto</dt>
        <dd>{ficha.descripcion ?? "—"}</dd>
        <dt>Cierre</dt>
        <dd>{fecha(ficha.fecha_cierre)}</dd>
        <dt>Presupuesto oficial</dt>
        <dd>{ficha.presupuesto_oficial ?? "—"}</dd>
      </dl>

      {error && <p role="alert">{error}</p>}
      {aviso && <p role="status">{aviso}</p>}

      <section aria-label="Documentos del proceso">
        <h2>Documentos</h2>
        {editable && <Adjuntar alSubir={alSubir} />}
        <TablaDocumentos documentos={documentos} />
      </section>

      <PanelAvance avance={avance} />

      <section aria-label="Propuestas">
        <h2>Propuestas de requisitos</h2>
        <label>
          <input type="checkbox" checked={soloPendientes} onChange={(e) => setSoloPendientes(e.target.checked)} />
          Solo pendientes
        </label>
        {editable && (
          <p className="acciones">
            <button type="button" onClick={confirmarTodos}>
              Confirmar pendientes
            </button>
            <button type="button" onClick={publicar}>
              Publicar
            </button>
          </p>
        )}
        <TablaPropuestas requisitos={requisitos} editable={editable} alDescartar={descartar} />
      </section>
    </main>
  );
}

function Adjuntar({ alSubir }: { alSubir: (archivos: File[]) => Promise<Rechazado[]> }) {
  const [abierto, setAbierto] = useState(false);
  const [archivos, setArchivos] = useState<File[]>([]);
  const [rechazados, setRechazados] = useState<Rechazado[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [subiendo, setSubiendo] = useState(false);

  if (!abierto) {
    return (
      <button type="button" onClick={() => setAbierto(true)}>
        Adjuntar documentos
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
      setError(textoError(e, "No se pudieron adjuntar los documentos."));
    } finally {
      setSubiendo(false);
    }
  }

  return (
    <form aria-label="Adjuntar documentos" onSubmit={enviar}>
      <AvisoIA />
      <label>
        Documentos PDF
        <input
          type="file"
          accept="application/pdf,.pdf"
          multiple
          onChange={(e) => setArchivos(Array.from(e.target.files ?? []))}
        />
      </label>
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

function notasDe(d: Documento): string {
  const notas: string[] = [];
  if (d.causa_fallo) notas.push(`Causa: ${d.causa_fallo}`);
  if (d.paginas_sin_extraer?.length) {
    notas.push(`Páginas sin extraer: ${d.paginas_sin_extraer.join(", ")}. Busca a mano sus requisitos`);
  }
  if (d.paginas_requieren_ocr?.length) notas.push(`Páginas sin texto (OCR): ${d.paginas_requieren_ocr.join(", ")}`);
  return notas.join(". ");
}

function TablaDocumentos({ documentos }: { documentos: Documento[] }) {
  if (documentos.length === 0) return <p>Aún no hay documentos adjuntados.</p>;
  return (
    <table aria-label="Documentos">
      <thead>
        <tr>
          <th>Nombre</th>
          <th>Estado</th>
          <th>Páginas</th>
          <th>Notas</th>
        </tr>
      </thead>
      <tbody>
        {documentos.map((d) => (
          <tr key={d.id}>
            <td>{d.nombre}</td>
            <td>{etiqueta(d.estado)}</td>
            <td>{d.paginas ?? "—"}</td>
            <td>{notasDe(d)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PanelAvance({ avance }: { avance: Avance | null }) {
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

function TablaPropuestas({
  requisitos,
  editable,
  alDescartar,
}: {
  requisitos: Requisito[] | null;
  editable: boolean;
  alDescartar: (requisito: Requisito, motivo: string) => Promise<boolean>;
}) {
  const [descartando, setDescartando] = useState<Requisito | null>(null);
  const [motivo, setMotivo] = useState("");

  if (requisitos === null) return <p>Cargando propuestas…</p>;

  async function confirmarDescarte(evento: FormEvent) {
    evento.preventDefault();
    if (!descartando || !motivo.trim()) return;
    if (await alDescartar(descartando, motivo.trim())) {
      setDescartando(null);
      setMotivo("");
    }
  }

  return (
    <>
      <table aria-label="Propuestas de requisitos">
        <thead>
          <tr>
            <th>Texto</th>
            <th>Tipo</th>
            <th>Categoría</th>
            <th>Página</th>
            <th>Documento</th>
            <th>Estado de revisión</th>
            {editable && <th>Acciones</th>}
          </tr>
        </thead>
        <tbody>
          {requisitos.map((r) => (
            <tr key={r.id}>
              <td>{r.texto_literal}</td>
              <td>{etiqueta(r.tipo)}</td>
              <td>{etiqueta(r.categoria)}</td>
              <td>{r.pagina}</td>
              <td>{r.documento_nombre}</td>
              <td title={r.motivo_descarte ?? r.motivo_revision ?? undefined}>{etiqueta(r.estado_revision)}</td>
              {editable && (
                <td>
                  {r.estado_revision === "pendiente_revision" && (
                    <button type="button" onClick={() => setDescartando(r)}>
                      Descartar
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {requisitos.length === 0 && <p>No hay propuestas que mostrar.</p>}
      {editable && descartando && (
        <form aria-label="Descartar requisito" onSubmit={confirmarDescarte}>
          <p>{descartando.texto_literal}</p>
          <label>
            Motivo del descarte
            <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={2000} required />
          </label>
          <button type="submit">Confirmar descarte</button>
          <button type="button" onClick={() => setDescartando(null)}>
            Cancelar
          </button>
        </form>
      )}
    </>
  );
}
