// Cliente de la API (ADR-008 §3.5 y §3.8). Los tipos se escriben a mano a partir de `backend/openapi.json`: generarlos
// exigiría una dependencia que P5 no aprobó (design.md de interfaz-administracion). La cookie de sesión viaja sola
// (mismo origen, por el proxy de Vite) y toda operación que no es GET lleva `X-Requested-With: secopilot-web`.

export type Perfil = "administracion" | "empresa";
export type EstadoLicitacion = "borrador" | "publicada";
export type EstadoDocumento =
  | "en_cola"
  | "en_procesamiento"
  | "procesado"
  | "error_lectura"
  | "sin_clasificar"
  | "extraccion_fallida"
  | "indexacion_fallida";
export type Etapa = "lectura" | "clasificacion" | "extraccion" | "validacion" | "indexacion" | "valoracion" | "resumen";
export type EstadoRevision = "validado_automaticamente" | "pendiente_revision" | "confirmado" | "descartado";
export type CondicionPublicacion = "sin_documentos_vigentes" | "documentos_en_proceso" | "requisitos_pendientes" | "cambios_concurrentes";

export interface Cuenta {
  usuario: string;
  perfil: Perfil;
  empresa_id: string | null;
}

export interface Ficha {
  codigo: string;
  nombre: string | null;
  descripcion: string | null;
  referencia: string | null;
  entidad: string | null;
  fase: string | null;
  fecha_cierre: string | null;
  presupuesto_oficial: string | null;
  url: string;
}

/** Un dato corregible: manda el del usuario si lo hay. */
export interface ValorCorregible<T> {
  sistema: T | null;
  usuario: T | null;
  efectivo: T | null;
}

export interface Aviso {
  codigo: string;
  texto: string;
  detalle: Record<string, unknown> | null;
}

export interface Licitacion {
  id: string;
  codigo: string;
  estado: EstadoLicitacion;
  ficha: Ficha;
  fecha_cierre: ValorCorregible<string>;
  presupuesto_oficial: ValorCorregible<string>;
  avisos: Aviso[];
  creada_en: string;
  publicada_en: string | null;
  ultima_ejecucion_id?: string | null;
}

export interface LicitacionResumen {
  id: string;
  codigo: string;
  estado: EstadoLicitacion;
  entidad: string | null;
  objeto: string | null;
  fecha_cierre: string | null;
  creada_en: string;
}

export interface RechazadoZip {
  ruta_interna: string;
  causa: string;
  existente_id: string | null;
}

export interface Documento {
  id: string;
  nombre: string;
  huella_sha256: string;
  tamano_bytes: number;
  estado: EstadoDocumento;
  causa_fallo?: string | null;
  paginas?: number | null;
  paginas_requieren_ocr?: number[] | null;
  paginas_sin_extraer?: number[] | null;
  requisitos_descartados?: number | null;
  fragmentos?: number | null;
  tipo_contenido?: "archivo" | "zip";
  origen_zip_id?: string | null;
  ruta_interna?: string | null;
  rechazados?: RechazadoZip[] | null;
  rol?: ValorCorregible<string> | null;
  version?: ValorCorregible<string> | null;
  categorias?: ValorCorregible<string[]> | null;
  vigencia?: ValorCorregible<string> | null;
  calidad?: number | null;
  paginas_lectura_deficiente?: number[] | null;
  paginas_ocr?: { hechas: number; total: number } | null;
  reemplaza_a?: string | null;
  reemplazado_por?: string | null;
  trabajo_fallido_id?: string | null;
  revision?: number;
}

export interface Rechazado {
  nombre: string;
  causa: string;
}

export interface ResultadoSubida {
  guardados: Documento[];
  rechazados: Rechazado[];
}

export interface EtapaAvance {
  etapa: Etapa;
  pendiente: number;
  en_curso: number;
  hecho: number;
  fallido: number;
  total: number;
  fallidos: { unidad_id: string; causa: string }[];
}

export interface Avance {
  ambito: string;
  ambito_id: string;
  version_ambito: number;
  actualizado_en: string;
  etapa_en_curso: Etapa | null;
  etapas: EtapaAvance[];
  documentos: { documento_id: string; estado: EstadoDocumento; causa?: string | null }[];
}

export interface Requisito {
  id: string;
  documento_id: string;
  documento_nombre: string;
  texto_literal: string;
  pagina: number;
  bloque_id: string;
  tipo: string;
  categoria: string;
  fragmento_citado: string;
  huella: string;
  estado_revision?: EstadoRevision | null;
  motivo_revision?: string | null;
  decidido_por?: string | null;
  decidido_en?: string | null;
  motivo_descarte?: string | null;
}

export interface Lista<T> {
  elementos: T[];
  total: number;
}

export interface Problema {
  type: string;
  title: string;
  status: number;
  detail: string;
  condiciones_incumplidas?: CondicionPublicacion[] | null;
  /** Solo en `archivo-rechazado`. */
  causa?: string | null;
}

/** Respuesta de error de la API, con su cuerpo `application/problem+json` si lo hay. */
export class ErrorApi extends Error {
  readonly status: number;
  readonly problema: Problema | null;

  constructor(status: number, problema: Problema | null) {
    super(problema?.detail ?? `La API respondió ${status}`);
    this.name = "ErrorApi";
    this.status = status;
    this.problema = problema;
  }
}

const BASE = "/api/v1";
const CABECERA_CSRF = { "X-Requested-With": "secopilot-web" };

type Oyente = () => void;
const oyentesSinSesion = new Set<Oyente>();

/** Avisa cuando una operación responde 401: la sesión se cerró o venció. */
export function alPerderSesion(oyente: Oyente): () => void {
  oyentesSinSesion.add(oyente);
  return () => oyentesSinSesion.delete(oyente);
}

async function leerProblema(respuesta: Response): Promise<Problema | null> {
  try {
    return (await respuesta.json()) as Problema;
  } catch {
    return null;
  }
}

async function pedir(ruta: string, init: RequestInit = {}, { avisarSinSesion = true } = {}): Promise<Response> {
  const metodo = (init.method ?? "GET").toUpperCase();
  const cabeceras = new Headers(init.headers);
  if (metodo !== "GET") for (const [k, v] of Object.entries(CABECERA_CSRF)) cabeceras.set(k, v);
  const respuesta = await fetch(`${BASE}${ruta}`, { ...init, method: metodo, headers: cabeceras, credentials: "same-origin" });
  if (respuesta.ok || respuesta.status === 304) return respuesta;
  const problema = await leerProblema(respuesta);
  if (respuesta.status === 401 && avisarSinSesion) for (const oyente of oyentesSinSesion) oyente();
  throw new ErrorApi(respuesta.status, problema);
}

async function json<T>(ruta: string, init: RequestInit = {}): Promise<T> {
  return (await (await pedir(ruta, init)).json()) as T;
}

function conCuerpo(metodo: string, cuerpo: unknown): RequestInit {
  return { method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) };
}

const ruta = (id: string) => `/licitaciones/${encodeURIComponent(id)}`;

// --- Sesión (§3.8) --------------------------------------------------------------------------------------------

/** La cuenta de la sesión abierta, o `null` si no hay sesión. */
export async function sesionActual(): Promise<Cuenta | null> {
  try {
    return (await (await pedir("/sesion", {}, { avisarSinSesion: false })).json()) as Cuenta;
  } catch (error) {
    if (error instanceof ErrorApi && error.status === 401) return null;
    throw error;
  }
}

export async function iniciarSesion(usuario: string, clave: string): Promise<Cuenta> {
  return (await (await pedir("/sesion", conCuerpo("POST", { usuario, clave }), { avisarSinSesion: false })).json()) as Cuenta;
}

export async function cerrarSesion(): Promise<void> {
  await pedir("/sesion", { method: "DELETE" }, { avisarSinSesion: false });
}

// --- Licitaciones ---------------------------------------------------------------------------------------------

export const buscarFichas = (codigo: string) =>
  json<{ fichas: Ficha[] }>(`/secop/procesos?${new URLSearchParams({ codigo })}`);

export const listarLicitaciones = () => json<Lista<LicitacionResumen>>("/licitaciones");

export const crearLicitacion = (codigo: string, urlProceso: string) =>
  json<Licitacion>("/licitaciones", conCuerpo("POST", { codigo, url_proceso: urlProceso }));

export const leerLicitacion = (id: string) => json<Licitacion>(ruta(id));

export const listarDocumentos = (id: string) => json<Lista<Documento>>(`${ruta(id)}/documentos`);

export function adjuntarDocumentos(id: string, archivos: File[]): Promise<ResultadoSubida> {
  const formulario = new FormData();
  for (const archivo of archivos) formulario.append("archivos", archivo);
  return json<ResultadoSubida>(`${ruta(id)}/documentos`, { method: "POST", body: formulario });
}

// --- Operaciones del borrador (detalle-licitacion) --------------------------------------------------------------

export interface CambiosFicha {
  fecha_cierre?: string | null;
  presupuesto_oficial?: string | null;
}

/** Un valor fija el del usuario; `null` lo borra; un campo ausente no cambia. */
export interface CambiosDocumento {
  rol?: string | null;
  version?: string | null;
  categorias?: string[] | null;
  vigencia?: string | null;
}

const rutaDocumento = (id: string, documentoId: string) =>
  `${ruta(id)}/documentos/${encodeURIComponent(documentoId)}`;

export const corregirFicha = (id: string, cambios: CambiosFicha) =>
  json<Licitacion>(ruta(id), conCuerpo("PATCH", cambios));

export const corregirDocumento = (id: string, documentoId: string, cambios: CambiosDocumento) =>
  json<Documento>(rutaDocumento(id, documentoId), conCuerpo("PATCH", cambios));

export function reemplazarDocumento(id: string, documentoId: string, archivo: File): Promise<Documento> {
  const formulario = new FormData();
  formulario.append("archivo", archivo);
  return json<Documento>(rutaDocumento(id, documentoId), { method: "PUT", body: formulario });
}

export const retirarDocumento = (id: string, documentoId: string) =>
  json<Documento>(rutaDocumento(id, documentoId), { method: "DELETE" });

export const reintentarTrabajo = (id: string, trabajoId: string) =>
  json<{ trabajo_id: string; estado: string }>(`${ruta(id)}/trabajos/${encodeURIComponent(trabajoId)}/reintentar`, {
    method: "POST",
  });

export const reextraerDocumento = (id: string, documentoId: string) =>
  json<Documento>(`${rutaDocumento(id, documentoId)}/reextraer`, { method: "POST" });

const etiquetasAvance = new Map<string, { etag: string; avance: Avance }>();

/** Avance de la licitación (§3.9). Con el mismo `ETag`, la API responde 304 y se reutiliza el último. */
export function leerAvance(id: string): Promise<Avance> {
  return leerAvanceDe(`${ruta(id)}/avance`);
}

async function leerAvanceDe(clave: string): Promise<Avance> {
  const previo = etiquetasAvance.get(clave);
  const respuesta = await pedir(clave, previo ? { headers: { "If-None-Match": previo.etag } } : {});
  if (respuesta.status === 304 && previo) return previo.avance;
  const avance = (await respuesta.json()) as Avance;
  const etag = respuesta.headers.get("ETag");
  if (etag) etiquetasAvance.set(clave, { etag, avance });
  return avance;
}

const INTENTOS_DE_CARGA = 3;

/** Una pasada por las páginas de 200, o `null` si la lista cambió entre una y otra. */
async function recorrerRequisitos(id: string, estado?: EstadoRevision): Promise<Lista<Requisito> | null> {
  const elementos: Requisito[] = [];
  const vistos = new Set<string>();
  let total: number | undefined;
  for (;;) {
    const consulta = new URLSearchParams({ limite: "200", desplazamiento: String(elementos.length) });
    if (estado) consulta.set("estado_revision", estado);
    const pagina = await json<Lista<Requisito>>(`${ruta(id)}/requisitos?${consulta}`);
    total ??= pagina.total;
    if (pagina.total !== total) return null;
    for (const requisito of pagina.elementos) {
      if (vistos.has(requisito.id)) return null;
      vistos.add(requisito.id);
      elementos.push(requisito);
    }
    if (elementos.length >= total) return { elementos, total };
    if (pagina.elementos.length === 0) return null;
  }
}

/**
 * Todas las propuestas de la licitación (o las de un estado). Si la lista cambia entre páginas (otro `total`, un `id`
 * repetido o una página vacía antes de tiempo), el desplazamiento puede omitir propuestas: se empieza de nuevo y, al
 * agotar los intentos, se falla en vez de devolver una lista incompleta.
 */
export async function listarRequisitos(id: string, estado?: EstadoRevision): Promise<Lista<Requisito>> {
  for (let intento = 0; intento < INTENTOS_DE_CARGA; intento++) {
    const lista = await recorrerRequisitos(id, estado);
    if (lista) return lista;
  }
  throw new Error("La lista de propuestas cambió mientras se cargaba.");
}

export const confirmarRequisito = (id: string, requisitoId: string) =>
  json<Requisito>(
    `${ruta(id)}/requisitos/${encodeURIComponent(requisitoId)}`,
    conCuerpo("PATCH", { accion: "confirmar" }),
  );

export const descartarRequisito = (id: string, requisitoId: string, motivo: string) =>
  json<Requisito>(
    `${ruta(id)}/requisitos/${encodeURIComponent(requisitoId)}`,
    conCuerpo("PATCH", { accion: "descartar", motivo }),
  );

export const confirmarPendientes = (id: string) =>
  json<{ confirmados: number }>(`${ruta(id)}/requisitos/confirmar-pendientes`, { method: "POST" });

export const publicarLicitacion = (id: string) => json<Licitacion>(`${ruta(id)}/publicar`, { method: "POST" });

// --- Empresa: postulaciones (abrir-postulacion, confirmar-analisis, valorar-requisitos) ---------------------------

export type EstadoPostulacion = "borrador" | "enviada";
export type EstadoCumplimiento = "cumple" | "no_cumple" | "insuficiente" | "sin_evidencia" | "incierto" | "no_analizado";

export interface RequisitoPostulacion {
  requisito_id: string;
  texto_literal: string;
  tipo: string;
  categoria: string;
  evidencias: string[];
}

export interface Postulacion {
  id: string;
  licitacion_id: string;
  estado: EstadoPostulacion;
  requisitos: RequisitoPostulacion[];
  sin_evidencia: number;
}

export interface Cita {
  documento_id: string;
  pagina: number;
  texto: string;
}

export interface Resultado {
  requisito_id: string;
  texto_literal: string;
  tipo: string;
  categoria: string;
  estado: EstadoCumplimiento | null;
  origen: "ia" | "regla" | null;
  motivo: string | null;
  explicacion: string | null;
  cita_requisito: Cita;
  cita_evidencia: Cita | null;
  confianza: number | null;
}

const rutaPostulacion = (id: string) => `/postulaciones/${encodeURIComponent(id)}`;

export const listarPostulaciones = () => json<Lista<Postulacion>>("/postulaciones");

export const aplicar = (licitacionId: string) =>
  json<Postulacion>("/postulaciones", conCuerpo("POST", { licitacion_id: licitacionId }));

export const leerPostulacion = (id: string) => json<Postulacion>(rutaPostulacion(id));

export function cargarEvidencias(id: string, requisitoId: string, archivos: File[]): Promise<ResultadoSubida> {
  const formulario = new FormData();
  for (const archivo of archivos) formulario.append("archivos", archivo);
  return json<ResultadoSubida>(`${rutaPostulacion(id)}/requisitos/${encodeURIComponent(requisitoId)}/evidencias`, {
    method: "POST",
    body: formulario,
  });
}

export const listarRepositorio = () => json<Lista<Documento>>("/repositorio/documentos");

export const confirmarPostulacion = (id: string) =>
  json<{ ejecucion_id: string }>(`${rutaPostulacion(id)}/confirmar`, { method: "POST" });

/** Avance del análisis de la postulación (§3.9), con el mismo `ETag` que el de la licitación. */
export async function leerAvancePostulacion(id: string): Promise<Avance> {
  return leerAvanceDe(`${rutaPostulacion(id)}/avance`);
}

export const listarResultados = (id: string) =>
  json<Lista<Resultado>>(`${rutaPostulacion(id)}/resultados?${new URLSearchParams({ limite: "200" })}`);
