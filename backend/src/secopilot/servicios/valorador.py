"""El `Valorador` con modelo (FR-11, FR-13, FR-14): recupera evidencias, pide el juicio y verifica sus citas.

Solo busca en los documentos que la empresa asoció al requisito. El modelo propone; el estado que se guarda lo decide
`dominio.cumplimiento.estado_final`, y ninguna cita que no esté en el fragmento citado llega al resultado.
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any
from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.cumplimiento import (
    Cita,
    EstadoCumplimiento,
    RequisitoFijado,
    ResultadoSubcondicion,
    Subcondicion,
    Valoracion,
    estado_final,
)
from secopilot.dominio.recuperacion import (
    CANDIDATOS_POR_RAMA,
    FRAGMENTOS_AL_MODELO,
    FragmentoRecuperado,
    fusionar,
)
from secopilot.dominio.requisitos import CategoriaRequisito, Requisito, normalizar
from secopilot.ia.reordenador import Reordenador
from secopilot.ia.valoracion import (
    CitaPropuesta,
    SalidaValoracion,
    SubcondicionPropuesta,
    cargar_sistema,
    etiqueta,
    peticion_de_valoracion,
)
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.valoracion import CAUSA_SIN_RESULTADO

if TYPE_CHECKING:  # el contenedor usa este valorador: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor

_RESULTADO_SUBCONDICION = {
    "relacionado": ResultadoSubcondicion.cumple,
    "no_relacionado": ResultadoSubcondicion.no_cumple,
    "indeterminado": ResultadoSubcondicion.incierto,
}
# Los estados que se pueden proponer sin citar una evidencia: dicen que no la hay o que no basta.
_SIN_CITA = ("insuficiente", "incierto")


def recuperar_evidencias(
    contenedor: "Contenedor",
    reordenador: Reordenador,
    consulta: str,
    documento_ids: Sequence[UUID],
    *,
    owner_id: OwnerId,
) -> list[FragmentoRecuperado]:
    """Los fragmentos de esos documentos que ve el modelo, del más al menos relevante (ADR-003 §2.2)."""
    busqueda = contenedor.indice.buscar(
        consulta, owner_id=owner_id, doc_ids=list(documento_ids), limite=CANDIDATOS_POR_RAMA
    )
    return reordenador.reordenar(consulta, fusionar(busqueda, documento_ids))[:FRAGMENTOS_AL_MODELO]


def _verificar(propuesta: CitaPropuesta | None, evidencias: dict[str, FragmentoRecuperado]) -> Cita | None:
    """La cita, si su texto es subcadena del fragmento que dice citar; si no, `None`."""
    if propuesta is None:
        return None
    fragmento = evidencias.get(propuesta.fragmento_id)
    buscada = normalizar(propuesta.texto)
    if fragmento is None or not buscada or buscada not in normalizar(fragmento.texto):
        return None
    return Cita(fragmento.documento_id, fragmento.pagina, propuesta.texto)


def _subcondicion(propuesta: SubcondicionPropuesta, evidencias: dict[str, FragmentoRecuperado]) -> Subcondicion:
    """Sin cita verificada, la subcondición queda `incierto`."""
    cita = _verificar(propuesta.cita, evidencias)
    resultado = _RESULTADO_SUBCONDICION[propuesta.resultado] if cita is not None else ResultadoSubcondicion.incierto
    return Subcondicion(propuesta.nombre, resultado, propuesta.explicacion, cita)


def decidir(salida: SalidaValoracion, requisito: Requisito, fragmentos: Sequence[FragmentoRecuperado]) -> Valoracion:
    """La valoración que se guarda a partir de lo que propuso el modelo sobre esos fragmentos."""
    evidencias = {etiqueta(i): f for i, f in enumerate(fragmentos)}
    cita = _verificar(salida.cita_evidencia, evidencias)
    sin_cita_admisible = salida.cita_evidencia is None and salida.estado_propuesto in _SIN_CITA
    estado, motivo = estado_final(
        EstadoCumplimiento(salida.estado_propuesto),
        citas_verificadas=cita is not None or sin_cita_admisible,
        es_compuesto=requisito.categoria is CategoriaRequisito.experiencia,
    )
    return Valoracion(
        estado=estado,
        explicacion=salida.explicacion,
        cita_evidencia=cita,
        confianza=salida.confianza,
        subcondiciones=tuple(_subcondicion(s, evidencias) for s in salida.subcondiciones),
        motivo=motivo,
    )


class ValoradorModelo:
    """`Valorador` con el modelo del contexto de la etapa, que registra cada llamada."""

    def __init__(self, reordenador: Reordenador) -> None:
        self._reordenador = reordenador

    def valorar(self, requisito: RequisitoFijado, documento_ids: list[UUID], contexto: Any) -> Valoracion:
        """Una llamada al modelo por requisito. `FalloModelo` si no da una salida válida."""
        contenedor: Contenedor = contexto.contenedor
        propietario = OwnerId(contexto.trabajo.owner_id)
        completo = self._requisito(contenedor, contexto.trabajo.ambito_id, requisito.requisito_id, propietario)
        fragmentos = recuperar_evidencias(
            contenedor, self._reordenador, completo.texto_literal, documento_ids, owner_id=propietario
        )
        peticion = peticion_de_valoracion(
            cargar_sistema(contenedor.directorio_prompts),
            texto_literal=completo.texto_literal,
            categoria=completo.categoria.value,
            fragmento_citado=completo.fragmento_citado,
            evidencias=[(f.pagina, f.texto) for f in fragmentos],
        )
        respuesta = (contexto.modelo or contenedor.cliente_modelo).completar_json(peticion)
        return decidir(SalidaValoracion.model_validate(respuesta.datos), completo, fragmentos)

    @staticmethod
    def _requisito(contenedor: "Contenedor", postulacion_id: UUID, requisito_id: UUID, owner_id: OwnerId) -> Requisito:
        """El requisito de la licitación publicada a la que se postula la empresa."""
        postulacion = contenedor.postulaciones.obtener(postulacion_id, owner_id=owner_id)
        requisito = (
            contenedor.requisitos.obtener(
                requisito_id, ambito_id=postulacion.licitacion_id, owner_id=OWNER_ADMINISTRACION
            )
            if postulacion is not None
            else None
        )
        if requisito is None:
            raise EtapaFallida(CAUSA_SIN_RESULTADO)
        return requisito
