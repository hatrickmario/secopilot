import { Fragment, useRef, useState, type FormEvent, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";

import type { CambiosDocumento, Documento, ValorCorregible } from "../api/cliente";
import { etiqueta } from "../etiquetas";
import { AvisoIA } from "./AvisoIA";
import { FORMATOS_LICITACION } from "./FormularioCarga";
import { FormularioDocumento } from "./FormularioDocumento";

export type Operacion =
  | { tipo: "corregir"; cambios: CambiosDocumento }
  | { tipo: "reemplazar"; archivo: File }
  | { tipo: "retirar" }
  | { tipo: "reintentar"; trabajoId: string }
  | { tipo: "reextraer" };

/** El texto del error, `null` si salió bien o `undefined` si ya había una operación del documento en curso. */
export type Operar = (documento: Documento, operacion: Operacion) => Promise<string | null | undefined>;

type Panel = { documentoId: string; tipo: "corregir" | "reemplazar" | "retirar" };

const estaRetirado = (d: Documento) => d.vigencia?.efectivo === "retirado";

function Valor({
  valor,
  mostrar = etiqueta,
}: {
  valor: ValorCorregible<string> | null | undefined;
  mostrar?: (v: string) => string;
}) {
  if (!valor?.efectivo) return <>—</>;
  const corregido = valor.usuario !== null && valor.efectivo !== "retirado";
  const sistema = corregido && valor.sistema !== null ? `Del sistema: ${mostrar(valor.sistema)}` : undefined;
  return (
    <span title={sistema}>
      {mostrar(valor.efectivo)}
      {corregido && " (corregido)"}
    </span>
  );
}

function Categorias({ valor }: { valor: Documento["categorias"] }) {
  if (!valor?.efectivo) return <>—</>;
  const listar = (lista: string[]) => (lista.length ? lista.map(etiqueta).join(", ") : "—");
  const corregido = valor.usuario !== null;
  return (
    <span title={corregido && valor.sistema !== null ? `Del sistema: ${listar(valor.sistema)}` : undefined}>
      {listar(valor.efectivo)}
      {corregido && " (corregido)"}
    </span>
  );
}

function Calidad({ documento }: { documento: Documento }) {
  if (documento.calidad === null || documento.calidad === undefined) return <>—</>;
  const deficientes = documento.paginas_lectura_deficiente ?? [];
  return (
    <>
      {Math.round(documento.calidad * 100)} %
      {deficientes.length > 0 && (
        <>
          {" "}
          <strong className="deficiente" title={`Páginas ${deficientes.join(", ")}`}>
            Lectura deficiente
          </strong>
        </>
      )}
    </>
  );
}

function enfocarFila(documentoId: string) {
  document.getElementById(`documento-${documentoId}`)?.focus();
}

function Estado({ documento, sucesor }: { documento: Documento; sucesor: Documento | undefined }) {
  if (estaRetirado(documento)) {
    const irAlSucesor = (evento: MouseEvent) => {
      evento.preventDefault();
      if (sucesor) enfocarFila(sucesor.id);
    };
    return (
      <>
        {etiqueta("retirado")}
        {sucesor && (
          <>
            {". "}
            <a href={`#documento-${sucesor.id}`} onClick={irAlSucesor}>
              Reemplazado por {sucesor.nombre}
            </a>
          </>
        )}
      </>
    );
  }
  const ocr = documento.paginas_ocr;
  const enProceso = documento.estado === "en_cola" || documento.estado === "en_procesamiento";
  const notas = [etiqueta(documento.estado)];
  if (documento.causa_fallo) notas.push(`Causa: ${etiqueta(documento.causa_fallo)}`);
  // Sin motor de OCR no hay avance y esas páginas se quedan sin leer, aunque el documento salga procesado.
  if (!ocr && documento.paginas_requieren_ocr?.length) {
    notas.push(`Páginas sin leer: ${documento.paginas_requieren_ocr.join(", ")}`);
  }
  if (enProceso && ocr && ocr.hechas < ocr.total) notas.push(`OCR ${ocr.hechas} de ${ocr.total} páginas`);
  if (documento.paginas_sin_extraer?.length) {
    notas.push(`Busca a mano sus requisitos (páginas ${documento.paginas_sin_extraer.join(", ")})`);
  }
  return <>{notas.join(". ")}</>;
}

/** Confirmación del retiro: el foco empieza en «Cancelar» y Escape la cierra. */
function ConfirmarRetiro({
  documento,
  alConfirmar,
  alCancelar,
  children,
}: {
  documento: Documento;
  alConfirmar: () => void;
  alCancelar: () => void;
  children: ReactNode;
}) {
  const idTitulo = `retirar-${documento.id}`;
  const alPulsar = (evento: KeyboardEvent) => {
    if (evento.key === "Escape") alCancelar();
  };
  return (
    <div role="alertdialog" aria-labelledby={idTitulo} onKeyDown={alPulsar}>
      <p id={idTitulo}>¿Retirar este documento?</p>
      <p>
        {documento.nombre}
        {documento.tipo_contenido === "zip" && ". También se retiran los documentos que salieron de él."}
      </p>
      {children}
      <button type="button" onClick={alConfirmar}>
        Retirar documento
      </button>
      <button type="button" autoFocus onClick={alCancelar}>
        Cancelar
      </button>
    </div>
  );
}

function FormularioReemplazo({
  alSubir,
  alCancelar,
  children,
}: {
  alSubir: (archivo: File) => void;
  alCancelar: () => void;
  children: ReactNode;
}) {
  const [archivo, setArchivo] = useState<File | null>(null);
  function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (archivo) alSubir(archivo);
  }
  return (
    <form aria-label="Reemplazar documento" onSubmit={enviar}>
      <AvisoIA />
      <label>
        Archivo de reemplazo
        <input
          type="file"
          autoFocus
          accept={FORMATOS_LICITACION}
          onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
        />
      </label>
      {children}
      <button type="submit" disabled={!archivo}>
        Subir reemplazo
      </button>
      <button type="button" onClick={alCancelar}>
        Cancelar
      </button>
    </form>
  );
}

export function TablaDocumentos({
  documentos,
  editable,
  operar,
}: {
  documentos: Documento[];
  editable: boolean;
  operar: Operar;
}) {
  const [panel, setPanel] = useState<Panel | null>(null);
  const [errores, setErrores] = useState<Record<string, string>>({});
  // El botón que abrió el panel: recupera el foco al cancelar o al guardar una corrección.
  const origen = useRef<HTMLButtonElement | null>(null);
  // Sube cada vez que se abre o se cierra un panel: una respuesta lenta no toca el que se abrió después.
  const apertura = useRef(0);

  if (documentos.length === 0) return <p>Aún no hay documentos adjuntados.</p>;

  const quitarError = (id: string) => setErrores(({ [id]: _, ...resto }) => resto);

  function abrir(documentoId: string, tipo: Panel["tipo"], boton: HTMLButtonElement) {
    apertura.current += 1;
    origen.current = boton;
    quitarError(documentoId);
    setPanel({ documentoId, tipo });
  }

  function cerrar() {
    apertura.current += 1;
    if (panel) quitarError(panel.documentoId);
    setPanel(null);
    origen.current?.focus();
  }

  /**
   * Envía la operación. Si falla, el panel sigue abierto con lo escrito. Si sale bien, se cierra y el foco va al botón
   * que lo abrió o, si ese botón desaparece con la operación, a la fila del documento.
   */
  async function enviar(documento: Documento, operacion: Operacion) {
    const desde = document.activeElement;
    const fila = document.getElementById(`documento-${documento.id}`);
    quitarError(documento.id);
    const enviada = apertura.current;
    const fallo = await operar(documento, operacion);
    if (fallo === undefined) return;
    if (fallo !== null) {
      setErrores((actuales) => ({ ...actuales, [documento.id]: fallo }));
      return;
    }
    if (apertura.current !== enviada) return;
    // Si mientras tanto se pasó a otro control, ni se cierra otro panel ni se le quita el foco.
    const activo = document.activeElement;
    const sigueAqui =
      activo === desde || activo === document.body || activo === fila || !!fila?.nextElementSibling?.contains(activo);
    setPanel((actual) => (actual?.documentoId === documento.id && actual.tipo === operacion.tipo ? null : actual));
    if (!sigueAqui) return;
    if (operacion.tipo === "corregir") origen.current?.focus();
    else enfocarFila(documento.id);
  }

  const columnas = editable ? 8 : 7;

  return (
    <table aria-label="Documentos">
      <thead>
        <tr>
          <th>Nombre</th>
          <th>Rol</th>
          <th>Versión</th>
          <th>Categorías</th>
          <th>Vigencia</th>
          <th>Estado</th>
          <th>Calidad</th>
          {editable && <th>Acciones</th>}
        </tr>
      </thead>
      <tbody>
        {documentos.map((d) => {
          const zip = d.tipo_contenido === "zip";
          const retirado = estaRetirado(d);
          const abierto = editable && !retirado && panel?.documentoId === d.id ? panel.tipo : null;
          const error = errores[d.id];
          const alerta = error ? <p role="alert">{error}</p> : null;
          return (
            <Fragment key={d.id}>
              <tr id={`documento-${d.id}`} tabIndex={-1}>
                <td className="nombre">
                  {d.nombre}
                  {zip && (
                    <>
                      {" "}
                      <small>ZIP</small>
                    </>
                  )}
                </td>
                <td>
                  {zip ? "—" : <Valor valor={d.rol} />}
                  {d.estado === "sin_clasificar" && !retirado && (
                    <>
                      {" "}
                      <strong>Falta clasificar</strong>
                    </>
                  )}
                </td>
                <td>{zip ? "—" : <Valor valor={d.version} />}</td>
                <td>{zip ? "—" : <Categorias valor={d.categorias} />}</td>
                <td>{zip ? "—" : <Valor valor={d.vigencia} />}</td>
                <td>
                  <Estado documento={d} sucesor={documentos.find((x) => x.id === d.reemplazado_por)} />
                </td>
                <td>{zip ? "—" : <Calidad documento={d} />}</td>
                {editable && (
                  <td>
                    {!retirado && (
                      <>
                        {!zip && (
                          <button type="button" onClick={(e) => abrir(d.id, "corregir", e.currentTarget)}>
                            Corregir
                          </button>
                        )}
                        <button type="button" onClick={(e) => abrir(d.id, "reemplazar", e.currentTarget)}>
                          Reemplazar
                        </button>
                        <button type="button" onClick={(e) => abrir(d.id, "retirar", e.currentTarget)}>
                          Retirar
                        </button>
                        {d.trabajo_fallido_id && (
                          <button
                            type="button"
                            onClick={() => enviar(d, { tipo: "reintentar", trabajoId: d.trabajo_fallido_id! })}
                          >
                            Reintentar
                          </button>
                        )}
                        {!zip && d.estado === "procesado" && (
                          <button type="button" onClick={() => enviar(d, { tipo: "reextraer" })}>
                            Reextraer requisitos
                          </button>
                        )}
                      </>
                    )}
                  </td>
                )}
              </tr>
              {abierto && (
                <tr>
                  <td colSpan={columnas}>
                    {abierto === "corregir" && (
                      <FormularioDocumento
                        documento={d}
                        alGuardar={(cambios) => enviar(d, { tipo: "corregir", cambios })}
                        alCancelar={cerrar}
                      >
                        {alerta}
                      </FormularioDocumento>
                    )}
                    {abierto === "reemplazar" && (
                      <FormularioReemplazo
                        alSubir={(archivo) => enviar(d, { tipo: "reemplazar", archivo })}
                        alCancelar={cerrar}
                      >
                        {alerta}
                      </FormularioReemplazo>
                    )}
                    {abierto === "retirar" && (
                      <ConfirmarRetiro
                        documento={d}
                        alConfirmar={() => enviar(d, { tipo: "retirar" })}
                        alCancelar={cerrar}
                      >
                        {alerta}
                      </ConfirmarRetiro>
                    )}
                  </td>
                </tr>
              )}
              {!abierto && error && (
                <tr>
                  <td colSpan={columnas}>{alerta}</td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </tbody>
    </table>
  );
}
