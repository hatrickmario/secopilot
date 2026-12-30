// Etiquetas que muestra la interfaz para cada valor de la API (PRD §5.1 y §5.2, ADR-008 §3.7). Un valor sin
// etiqueta se muestra tal cual (design.md de interfaz-administracion, respuesta 5).
const ETIQUETAS: Record<string, string> = {
  // Estado de un documento (ADR-008 §3.7)
  en_cola: "En cola",
  en_procesamiento: "En procesamiento",
  procesado: "Procesado",
  error_lectura: "Lectura fallida",
  sin_clasificar: "Sin clasificar",
  extraccion_fallida: "Extracción fallida",
  indexacion_fallida: "Indexación fallida",
  // Etapas de la cola (ADR-008 §3.7)
  lectura: "Lectura",
  clasificacion: "Clasificación",
  extraccion: "Extracción",
  validacion: "Validación",
  indexacion: "Indexación",
  valoracion: "Valoración",
  resumen: "Resumen",
  // Tipo de requisito (PRD §5.1)
  habilitante: "Habilitante",
  documento_obligatorio: "Documento obligatorio",
  criterio_ponderable: "Criterio ponderable",
  especificacion_tecnica: "Especificación técnica",
  // Categoría de requisito (PRD §2)
  juridica: "Jurídica",
  financiera: "Financiera",
  tecnica: "Técnica",
  experiencia: "Experiencia",
  equipo_de_trabajo: "Equipo de trabajo",
  documental: "Documental",
  // Revisión de un requisito (ADR-008 §3.7)
  validado_automaticamente: "Validado automáticamente",
  pendiente_revision: "Pendiente de revisión",
  confirmado: "Confirmado",
  descartado: "Descartado",
  // Selector «Estado de revisión»: sin filtrar
  todos: "Todos",
  // Cumplimiento de un requisito en una postulación (PRD §5.2)
  cumple: "Cumple",
  no_cumple: "No cumple",
  insuficiente: "Insuficiente",
  sin_evidencia: "Sin evidencia",
  incierto: "Incierto",
  no_analizado: "No analizado",
  // Postulación (ADR-008 §3.7)
  enviada: "Enviada",
  // Licitación (ADR-008 §3.7)
  borrador: "Borrador",
  publicada: "Publicada",
  // Rechazo de un archivo
  duplicado: "ya estaba adjuntado",
  formato_no_admitido: "formato no admitido",
  firma_no_coincide: "su contenido no corresponde a su formato",
  tamano_excedido: "supera el tamaño máximo",
  // Rechazo de una entrada de un ZIP
  zip_ruta_insegura: "su ruta dentro del ZIP no es segura",
  zip_limite_excedido: "supera los límites de un ZIP",
  zip_ilegible: "no se pudo leer dentro del ZIP",
  // Rol, versión y vigencia de un documento (FR-06, PRD §5.5)
  pliego: "Pliego",
  anexo_tecnico: "Anexo técnico",
  formato: "Formato",
  estudio_previo: "Estudio previo",
  adenda: "Adenda",
  cuestionario: "Cuestionario",
  otro: "Otro",
  proyecto: "Proyecto",
  definitivo: "Definitivo",
  unica: "Única",
  vigente: "Vigente",
  sustituido: "Sustituido",
  retirado: "Retirado",
  // Causa por la que falló el procesamiento de un documento
  "lectura:pdf_ilegible": "el PDF es ilegible",
  "lectura:pdf_cifrado": "el PDF está protegido con contraseña",
  "lectura:docx_ilegible": "el DOCX es ilegible",
  "lectura:xlsx_ilegible": "el XLSX es ilegible",
  "lectura:html_ilegible": "la página HTML es ilegible",
  "lectura:zip_ilegible": "el ZIP es ilegible",
  "lectura:ocr_no_disponible": "el OCR no está disponible",
  "lectura:documento_retirado": "el documento se retiró",
  "clasificacion:informacion_insuficiente": "no hay información suficiente para clasificarlo",
  "modelo:esquema_incumplido": "el modelo no respondió con el formato esperado",
  "modelo:rechazo": "el modelo se negó a responder",
  "indexacion:documento_retirado": "el documento se retiró",
  // Error de una operación (tipo del problema de la API)
  "documento-no-reextraible": "Este documento no se puede reextraer.",
  // Lo que falta para publicar
  documentos_sin_clasificar: "hay documentos sin clasificar",
  sin_documentos_vigentes: "no hay documentos adjuntados",
  documentos_en_proceso: "hay documentos en procesamiento",
  requisitos_pendientes: "hay requisitos pendientes de revisión",
  cambios_concurrentes: "alguien cambió la licitación mientras se publicaba; revísala y vuelve a publicar",
};

/** La etiqueta del PRD para un valor de la API; el propio valor si no tiene, y una raya si es nulo. */
export function etiqueta(valor: string | null | undefined): string {
  if (valor === null || valor === undefined) return "—";
  return ETIQUETAS[valor] ?? valor;
}

/** Estado de cumplimiento: sin valoración todavía, «En análisis» (design.md de interfaz-empresa, respuesta 3). */
export function etiquetaCumplimiento(valor: string | null | undefined): string {
  return valor === null || valor === undefined ? "En análisis" : etiqueta(valor);
}
