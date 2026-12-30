"""Etapa `validacion` (FR-30): un agente comprueba si la fuente respalda cada requisito extraído.

Un requisito con «Lectura deficiente» (FR-05) no se envía al agente: queda pendiente de revisión.

Hay un trabajo por requisito. La etapa no escribe: devuelve el `ResultadoValidacion` y `cerrar` lo guarda. Si el trabajo
termina `fallido`, por el motivo que sea, el almacén de trabajos deja el requisito `pendiente_revision` en la misma
transacción (ADR-008 §3.7).
"""

from typing import TYPE_CHECKING, Any

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.requisitos import EstadoRevision, EtapaOmitida, Requisito
from secopilot.dominio.revision import (
    MOTIVO_LECTURA_DEFICIENTE,
    RespuestaValidacion,
    ResultadoValidacion,
    estado_tras_validacion,
)
from secopilot.dominio.trabajos import Trabajo
from secopilot.ia.modelo import ClienteModelo
from secopilot.ia.validacion import SalidaValidacion, cargar_sistema, peticion_de_requisito
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.precedencia import esta_retirado

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor


def validar_requisito(contenedor: "Contenedor", trabajo: Trabajo, modelo: ClienteModelo) -> ResultadoValidacion:
    """Valida el requisito del trabajo. `EtapaFallida` si su documento se retiró, antes de gastar la llamada."""
    propietario = OwnerId(trabajo.owner_id)
    requisito = contenedor.requisitos.obtener(trabajo.unidad_id, ambito_id=trabajo.ambito_id, owner_id=propietario)
    if requisito is None:
        raise EtapaFallida(ResultadoValidacion.causa_retirado)
    if requisito.lectura_deficiente:
        estado, motivo = EstadoRevision.pendiente_revision, MOTIVO_LECTURA_DEFICIENTE
    else:
        estado, motivo = _preguntar_al_agente(contenedor, requisito, modelo)
    return ResultadoValidacion(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=trabajo.ambito_id,
        documento_id=requisito.documento_id,
        requisito_id=requisito.id,
        estado=estado,
        motivo=motivo,
        revision=trabajo.revision_unidad,
    )


def _preguntar_al_agente(
    contenedor: "Contenedor", requisito: Requisito, modelo: ClienteModelo
) -> tuple[EstadoRevision, str]:
    respuesta = modelo.completar_json(
        peticion_de_requisito(
            cargar_sistema(contenedor.directorio_prompts),
            texto_literal=requisito.texto_literal,
            tipo=requisito.tipo.value,
            categoria=requisito.categoria.value,
            pagina=requisito.pagina,
            fragmento_citado=requisito.fragmento_citado,
        )
    )
    salida = SalidaValidacion.model_validate(respuesta.datos)
    return estado_tras_validacion(RespuestaValidacion(salida.respalda, salida.motivo))


def etapa_validacion(contexto: Any, trabajo: Trabajo) -> ResultadoValidacion | EtapaOmitida:
    """La función de la etapa `validacion` que registra el `Contenedor`. `contexto.modelo` registra cada llamada."""
    contenedor = contexto.contenedor
    propietario = OwnerId(trabajo.owner_id)
    requisito = contenedor.requisitos.obtener(trabajo.unidad_id, ambito_id=trabajo.ambito_id, owner_id=propietario)
    if requisito is not None and esta_retirado(
        contenedor, trabajo.ambito_id, requisito.documento_id, owner_id=propietario
    ):
        return EtapaOmitida(trabajo.tipo_propietario, propietario, trabajo.ambito_id, requisito.documento_id)
    resultado: ResultadoValidacion = validar_requisito(
        contenedor, trabajo, contexto.modelo or contenedor.cliente_modelo
    )
    return resultado
