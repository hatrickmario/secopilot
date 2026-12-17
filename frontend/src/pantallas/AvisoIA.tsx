// Aviso de toda carga de documentos (spec de interfaz-administracion, «Aviso de IA»).
export const TEXTO_AVISO_IA =
  "El contenido que cargas se envía a servicios externos de IA. No cargues documentos confidenciales.";

export function AvisoIA() {
  return (
    <p className="aviso-ia" role="note">
      {TEXTO_AVISO_IA}
    </p>
  );
}
