"""Los resultados de etapa que `cerrar` sabe escribir con el estado del trabajo (ADR-008 §3.7).

Una etapa nueva añade aquí su resultado y su escritura en `AlmacenTrabajosSql` y `AlmacenTrabajosMemoria`. Todos llevan
`tipo_propietario`, `owner_id`, `ambito_id`, `documento_id` y `causa_retirado` (la causa del trabajo si el documento se
retiró mientras la etapa corría).
"""

from secopilot.dominio.bloques import ResultadoLectura
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.requisitos import ResultadoExtraccion
from secopilot.dominio.revision import ResultadoValidacion

ResultadoEtapa = ResultadoLectura | ResultadoIndexacion | ResultadoExtraccion | ResultadoValidacion
