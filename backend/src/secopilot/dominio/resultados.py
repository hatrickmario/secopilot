"""Resultado de una etapa: lo que `cerrar` escribe en la misma transacción que comprueba el token (ADR-008 §3.7).

Cada etapa con resultado añade aquí su tipo y su escritura (`persistencia.bloques.escribir_resultado` y el almacén en
memoria despachan por tipo). Las etapas que solo escriben fuera de la base (el índice de `indexacion`) devuelven lo que
`cerrar` sí guarda: el recuento.
"""

from typing import assert_never, get_args

from secopilot.dominio.bloques import CAUSA_DOCUMENTO_RETIRADO as RETIRADO_EN_LECTURA
from secopilot.dominio.bloques import ResultadoLectura
from secopilot.dominio.fragmentos import CAUSA_DOCUMENTO_RETIRADO as RETIRADO_EN_INDEXACION
from secopilot.dominio.fragmentos import ResultadoIndexacion

ResultadoEtapa = ResultadoLectura | ResultadoIndexacion
TIPOS_DE_RESULTADO = get_args(ResultadoEtapa)


def causa_documento_retirado(resultado: ResultadoEtapa) -> str:
    """La causa con la que `cerrar` falla un trabajo cuyo documento se retiró antes de escribir su resultado."""
    match resultado:
        case ResultadoIndexacion():
            return RETIRADO_EN_INDEXACION
        case ResultadoLectura():
            return RETIRADO_EN_LECTURA
        case _:
            assert_never(resultado)
