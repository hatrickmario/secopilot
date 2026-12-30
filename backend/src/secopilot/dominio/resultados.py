"""Los resultados de etapa que `cerrar` sabe escribir con el estado del trabajo (ADR-008 §3.7).

Una etapa nueva añade aquí su resultado y su escritura en `AlmacenTrabajosSql` y `AlmacenTrabajosMemoria`. Todos llevan
`tipo_propietario`, `owner_id` y `ambito_id`; los `ResultadoDeDocumento`, además, `documento_id` y `causa_retirado` (la
causa del trabajo si el documento se retiró mientras la etapa corría).
"""

from secopilot.dominio.bloques import ResultadoLectura
from secopilot.dominio.cumplimiento import ResultadoValoracion
from secopilot.dominio.documentos import ResultadoClasificacion
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.requisitos import ExtraccionOmitida, ResultadoExtraccion
from secopilot.dominio.revision import ResultadoValidacion
from secopilot.dominio.zip import ResultadoExpansion

# Los que nacen de un documento: si se retira, su trabajo falla sin escribir nada.
ResultadoDeDocumento = (
    ResultadoLectura
    | ResultadoClasificacion
    | ResultadoIndexacion
    | ResultadoExtraccion
    | ExtraccionOmitida
    | ResultadoValidacion
    | ResultadoExpansion
)
ResultadoEtapa = ResultadoDeDocumento | ResultadoValoracion
