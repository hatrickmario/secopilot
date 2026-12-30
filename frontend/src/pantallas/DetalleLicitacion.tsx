import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import {
  adjuntarDocumentos,
  confirmarPendientes,
  confirmarRequisito,
  corregirDocumento,
  corregirFicha,
  descartarRequisito,
  ErrorApi,
  leerAvance,
  leerLicitacion,
  listarDocumentos,
  listarRequisitos,
  publicarLicitacion,
  reemplazarDocumento,
  reextraerDocumento,
  reintentarTrabajo,
  retirarDocumento,
  type Avance,
  type CambiosFicha,
  type Documento,
  type EstadoRevision,
  type Licitacion,
  type Lista,
  type Rechazado,
  type Requisito,
} from "../api/cliente";
import { etiqueta } from "../etiquetas";
import { fecha } from "../fechas";
import { Enlace } from "./Enlace";
import { Ficha } from "./Ficha";
import { FormularioCarga, textoError } from "./FormularioCarga";
import { hayTrabajo, PanelAvance, SONDEO_MS } from "./PanelAvance";
import { Avisos, Rechazados } from "./RechazadosYAvisos";
import { TablaDocumentos, type Operacion } from "./TablaDocumentos";
import { useUltima } from "./useUltima";

const ESTADOS_REVISION: EstadoRevision[] = [
  "validado_automaticamente",
  "pendiente_revision",
  "confirmado",
  "descartado",
];

export function DetalleLicitacion({ id }: { id: string }) {
  const [licitacion, setLicitacion] = useState<Licitacion | null>(null);
  const [documentos, setDocumentos] = useState<Documento[]>([]);
  const [avance, setAvance] = useState<Avance | null>(null);
  const [sondeos, setSondeos] = useState(0);
  // `null` mientras no han llegado todas las páginas del filtro elegido; al recargarlo se conserva la tabla anterior.
  const [propuestas, setPropuestas] = useState<Lista<Requisito> | "fallo" | null>(null);
  const [filtro, setFiltro] = useState<EstadoRevision | "">("");
  const [versionRequisitos, setVersionRequisitos] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  // Los fallos de las lecturas van aparte: cada uno desaparece cuando esa lectura vuelve a salir bien.
  const [fallos, setFallos] = useState<Partial<Record<"licitacion" | "documentos" | "avance", string>>>({});
  const trabajabaAntes = useRef(false);
  const tituloPropuestas = useRef<HTMLHeadingElement>(null);
  const enVuelo = useRef(new Set<string>()); // propuestas, documentos y ficha con un envío sin respuesta

  const lecturaLicitacion = useUltima();
  const lecturaDocumentos = useUltima();
  const lecturaAvance = useUltima();

  const refrescarLicitacion = useCallback(() => {
    const vigente = lecturaLicitacion.turno();
    leerLicitacion(id)
      .then((nueva) => {
        if (!vigente()) return;
        setLicitacion(nueva);
        setFallos((f) => ({ ...f, licitacion: undefined }));
      })
      .catch((e: unknown) => {
        if (!vigente()) return;
        const texto = e instanceof ErrorApi && e.status === 404 ? "La licitación no existe." : "No se pudo cargar.";
        setFallos((f) => ({ ...f, licitacion: texto }));
      });
  }, [id, lecturaLicitacion]);

  const refrescarDocumentos = useCallback(() => {
    const vigente = lecturaDocumentos.turno();
    listarDocumentos(id)
      .then((lista) => {
        if (!vigente()) return;
        setDocumentos(lista.elementos);
        setFallos((f) => ({ ...f, documentos: undefined }));
      })
      .catch(() => vigente() && setFallos((f) => ({ ...f, documentos: "No se pudieron cargar los documentos." })));
  }, [id, lecturaDocumentos]);

  const refrescarAvance = useCallback(() => {
    const vigente = lecturaAvance.turno();
    leerAvance(id)
      .then((nuevo) => {
        if (!vigente()) return;
        setAvance(nuevo);
        setSondeos((n) => n + 1);
        setFallos((f) => ({ ...f, avance: undefined }));
        setDocumentos((actuales) =>
          actuales.map((d) => {
            const estado = nuevo.documentos.find((x) => x.documento_id === d.id);
            return estado ? { ...d, estado: estado.estado, causa_fallo: estado.causa ?? d.causa_fallo } : d;
          }),
        );
      })
      .catch(() => {
        if (!vigente()) return;
        setFallos((f) => ({ ...f, avance: "No se pudo leer el avance." }));
        setSondeos((n) => n + 1); // mientras quede trabajo, se vuelve a intentar
      });
  }, [id, lecturaAvance]);

  /** Vuelve a leer lo que una escritura puede haber cambiado: documentos, avisos y avance. */
  const releer = useCallback(() => {
    lecturaDocumentos.descartarEnVuelo();
    lecturaAvance.descartarEnVuelo();
    lecturaLicitacion.descartarEnVuelo();
    refrescarDocumentos();
    refrescarLicitacion();
    refrescarAvance();
  }, [lecturaDocumentos, lecturaAvance, lecturaLicitacion, refrescarDocumentos, refrescarLicitacion, refrescarAvance]);

  useEffect(() => {
    refrescarLicitacion();
    refrescarDocumentos();
    refrescarAvance();
  }, [refrescarLicitacion, refrescarDocumentos, refrescarAvance]);

  useEffect(() => {
    let vigente = true;
    listarRequisitos(id, filtro || undefined)
      .then((lista) => vigente && setPropuestas(lista))
      .catch(() => {
        if (!vigente) return;
        setPropuestas((actual) => actual ?? "fallo");
        setError("No se pudieron cargar las propuestas.");
      });
    return () => {
      vigente = false;
    };
  }, [id, filtro, versionRequisitos]);

  // Sondeo: cada respuesta (también un 304) programa la siguiente mientras quede trabajo. Mientras tanto se releen los
  // documentos (el avance del OCR solo lo traen ellos) y, al terminar, también los avisos y las propuestas.
  useEffect(() => {
    const trabaja = hayTrabajo(avance);
    if (trabajabaAntes.current && !trabaja) {
      refrescarDocumentos();
      refrescarLicitacion();
      setVersionRequisitos((v) => v + 1);
    }
    trabajabaAntes.current = trabaja;
    if (!trabaja) return;
    const temporizador = setTimeout(() => {
      refrescarAvance();
      refrescarDocumentos();
    }, SONDEO_MS);
    return () => clearTimeout(temporizador);
  }, [avance, sondeos, refrescarAvance, refrescarDocumentos, refrescarLicitacion]);

  /**
   * Envía una escritura del borrador, una a la vez por `clave`, y relee. Devuelve `null` si salió bien, el texto del
   * error si no, o `undefined` si ya había una en curso.
   */
  async function escribir(clave: string, enviar: () => Promise<unknown>, porDefecto: string) {
    if (enVuelo.current.has(clave)) return undefined;
    enVuelo.current.add(clave);
    setAviso(null);
    try {
      await enviar();
      releer();
      setVersionRequisitos((v) => v + 1);
      return null;
    } catch (e) {
      releer();
      if (e instanceof ErrorApi && e.problema?.type.endsWith("/documento-no-reextraible")) {
        return etiqueta("documento-no-reextraible");
      }
      return textoError(e, porDefecto);
    } finally {
      enVuelo.current.delete(clave);
    }
  }

  const corregirLaFicha = (cambios: CambiosFicha) =>
    escribir("ficha", () => corregirFicha(id, cambios), "No se pudo corregir la ficha.");

  function operar(documento: Documento, operacion: Operacion) {
    const enviar = () => {
      switch (operacion.tipo) {
        case "corregir":
          return corregirDocumento(id, documento.id, operacion.cambios);
        case "reemplazar":
          return reemplazarDocumento(id, documento.id, operacion.archivo);
        case "retirar":
          return retirarDocumento(id, documento.id);
        case "reintentar":
          return reintentarTrabajo(id, operacion.trabajoId);
        case "reextraer":
          return reextraerDocumento(id, documento.id);
      }
    };
    return escribir(documento.id, enviar, "No se pudo completar la operación.");
  }

  async function alSubir(archivos: File[]): Promise<Rechazado[]> {
    const resultado = await adjuntarDocumentos(id, archivos);
    setDocumentos((actuales) => [
      ...actuales.filter((d) => !resultado.guardados.some((g) => g.id === d.id)),
      ...resultado.guardados,
    ]);
    if (resultado.guardados.length > 0) releer();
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

  /** Envía la decisión sobre una propuesta (una a la vez por propuesta) y vuelve a pedir la lista con su filtro. */
  async function decidir(requisito: Requisito, enviar: () => Promise<Requisito>, mensaje: string): Promise<boolean> {
    if (enVuelo.current.has(requisito.id)) return false;
    enVuelo.current.add(requisito.id);
    setError(null);
    try {
      const actualizado = await enviar();
      setPropuestas((actual) => {
        if (actual === null || actual === "fallo") return actual;
        return { ...actual, elementos: actual.elementos.map((r) => (r.id === actualizado.id ? actualizado : r)) };
      });
      setVersionRequisitos((v) => v + 1);
      return true;
    } catch (e) {
      setError(textoError(e, mensaje));
      return false;
    } finally {
      enVuelo.current.delete(requisito.id);
    }
  }

  const descartar = (requisito: Requisito, motivo: string) =>
    decidir(requisito, () => descartarRequisito(id, requisito.id, motivo), "No se pudo descartar el requisito.");

  async function confirmar(requisito: Requisito, boton: HTMLButtonElement) {
    const fila = boton.closest("tr");
    const confirmada = await decidir(
      requisito,
      () => confirmarRequisito(id, requisito.id),
      "No se pudo confirmar el requisito.",
    );
    // El botón desaparece con la propuesta confirmada: el foco va a la fila de otra pendiente (no a su botón, para que
    // una tecla mantenida no la confirme) o al encabezado, salvo que ya esté en otro control. Sin mover la página.
    // La fila cuenta como origen: Safari no enfoca el botón al pulsarlo, sino ella.
    if (confirmada && [boton, fila, document.body].some((origen) => origen === document.activeElement)) {
      const destino = (fila && otraFilaPendiente(fila)) ?? tituloPropuestas.current;
      destino?.focus({ preventScroll: true });
    }
  }

  async function publicar() {
    setError(null);
    setAviso(null);
    try {
      const publicada = await publicarLicitacion(id);
      lecturaLicitacion.descartarEnVuelo();
      setLicitacion(publicada);
      setAviso("La licitación está publicada: las empresas ya pueden verla.");
    } catch (e) {
      setError(textoError(e, "No se pudo publicar."));
      // Algo cambió mientras se publicaba: se vuelve a leer lo que hay que revisar (EBI-141).
      if (e instanceof ErrorApi && e.problema?.condiciones_incumplidas?.includes("cambios_concurrentes")) {
        refrescarDocumentos();
        refrescarAvance();
        setVersionRequisitos((v) => v + 1);
      }
    }
  }

  const falloDeLectura = fallos.licitacion ?? fallos.documentos ?? fallos.avance;

  if (!licitacion) {
    return (
      <main>
        <p>
          <Enlace a="/licitaciones">Volver al listado</Enlace>
        </p>
        {falloDeLectura ? <p role="alert">{falloDeLectura}</p> : <p>Cargando…</p>}
      </main>
    );
  }

  const editable = licitacion.estado === "borrador";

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
      <Ficha licitacion={licitacion} editable={editable} alCorregir={corregirLaFicha} />

      {error && <p role="alert">{error}</p>}
      {falloDeLectura && <p role="alert">{falloDeLectura}</p>}
      {aviso && <p role="status">{aviso}</p>}

      <section aria-label="Documentos del proceso">
        <h2>Documentos</h2>
        {editable && <FormularioCarga titulo="Adjuntar documentos" alSubir={alSubir} deLicitacion />}
        <TablaDocumentos documentos={documentos} editable={editable} operar={operar} />
      </section>

      <Rechazados documentos={documentos} />
      <Avisos avisos={licitacion.avisos} />

      <PanelAvance avance={avance} />

      <section aria-label="Propuestas">
        <h2 ref={tituloPropuestas} tabIndex={-1}>
          Propuestas de requisitos
        </h2>
        <label>
          Estado de revisión{" "}
          <select
            aria-label="Estado de revisión"
            value={filtro}
            onChange={(e) => {
              setFiltro(e.target.value as EstadoRevision | "");
              setPropuestas(null);
            }}
          >
            <option value="">{etiqueta("todos")}</option>
            {ESTADOS_REVISION.map((estado) => (
              <option key={estado} value={estado}>
                {etiqueta(estado)}
              </option>
            ))}
          </select>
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
        {propuestas !== "fallo" && (
          <p role="status" aria-label="Recuento de propuestas">
            {propuestas === null ? "Cargando propuestas…" : `${propuestas.elementos.length} de ${propuestas.total}`}
          </p>
        )}
        <TablaPropuestas
          requisitos={propuestas === null || propuestas === "fallo" ? null : propuestas.elementos}
          editable={editable}
          alConfirmar={confirmar}
          alDescartar={descartar}
          alConfirmarDescarte={() => tituloPropuestas.current?.focus()}
        />
      </section>
    </main>
  );
}

/** La fila de la siguiente propuesta pendiente; si no la hay, la de la última pendiente anterior. */
function otraFilaPendiente(fila: HTMLTableRowElement): HTMLElement | undefined {
  const filas = Array.from(fila.parentElement?.querySelectorAll<HTMLElement>('tr[data-fila="propuesta"]') ?? []);
  const posicion = filas.indexOf(fila);
  if (posicion < 0) return undefined;
  const pendiente = (otra: HTMLElement) => otra.dataset.pendiente === "true";
  return filas.slice(posicion + 1).find(pendiente) ?? filas.slice(0, posicion).reverse().find(pendiente);
}

function TablaPropuestas({
  requisitos,
  editable,
  alConfirmar,
  alDescartar,
  alConfirmarDescarte,
}: {
  requisitos: Requisito[] | null;
  editable: boolean;
  alConfirmar: (requisito: Requisito, boton: HTMLButtonElement) => void;
  alDescartar: (requisito: Requisito, motivo: string) => Promise<boolean>;
  alConfirmarDescarte: () => void;
}) {
  const [descartando, setDescartando] = useState<Requisito | null>(null);
  const [motivo, setMotivo] = useState("");
  const botonDeOrigen = useRef<HTMLButtonElement | null>(null);

  // Si una recarga deja la propuesta fuera de la lista o ya no pendiente, o si se cambia de filtro, el descarte se
  // abandona. Se ajusta durante el render para que el formulario no llegue a pintarse ni reaparezca (con su foco) cuando
  // la propuesta vuelva.
  if (descartando && !requisitos?.some((r) => r.id === descartando.id && r.estado_revision === "pendiente_revision")) {
    setDescartando(null);
  }

  if (requisitos === null) return null;

  function abrirDescarte(requisito: Requisito, boton: HTMLButtonElement) {
    botonDeOrigen.current = boton;
    if (requisito.id !== descartando?.id) setMotivo("");
    setDescartando(requisito);
  }

  function cancelarDescarte() {
    setDescartando(null);
    botonDeOrigen.current?.focus();
  }

  async function confirmarDescarte(evento: FormEvent) {
    evento.preventDefault();
    if (!descartando || !motivo.trim()) return;
    if (await alDescartar(descartando, motivo.trim())) {
      setDescartando(null);
      alConfirmarDescarte();
    }
  }

  const columnas = editable ? 7 : 6;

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
            <Fragment key={r.id}>
              <tr data-fila="propuesta" data-pendiente={r.estado_revision === "pendiente_revision"} tabIndex={-1}>
                <td>{r.texto_literal}</td>
                <td>{etiqueta(r.tipo)}</td>
                <td>{etiqueta(r.categoria)}</td>
                <td>{r.pagina}</td>
                <td>{r.documento_nombre}</td>
                <td title={r.motivo_descarte ?? r.motivo_revision ?? undefined}>{etiqueta(r.estado_revision)}</td>
                {editable && (
                  <td>
                    {r.estado_revision === "pendiente_revision" && (
                      <>
                        <button type="button" onClick={(e) => alConfirmar(r, e.currentTarget)}>
                          Confirmar
                        </button>
                        <button type="button" onClick={(e) => abrirDescarte(r, e.currentTarget)}>
                          Descartar
                        </button>
                      </>
                    )}
                  </td>
                )}
              </tr>
              {editable && descartando?.id === r.id && (
                <tr data-fila="formulario">
                  <td colSpan={columnas}>
                    <form aria-label="Descartar requisito" onSubmit={confirmarDescarte}>
                      <p>{descartando.texto_literal}</p>
                      <label>
                        Motivo del descarte
                        <textarea
                          autoFocus
                          value={motivo}
                          onChange={(e) => setMotivo(e.target.value)}
                          maxLength={2000}
                          required
                        />
                      </label>
                      <button type="submit">Confirmar descarte</button>
                      <button type="button" onClick={cancelarDescarte}>
                        Cancelar
                      </button>
                    </form>
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
      {requisitos.length === 0 && <p>No hay propuestas que mostrar.</p>}
    </>
  );
}
