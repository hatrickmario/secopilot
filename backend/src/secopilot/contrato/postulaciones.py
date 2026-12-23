"""Postulaciones de la empresa y sus evidencias (FR-01, FR-27, FR-31)."""

from uuid import UUID

from pydantic import BaseModel, Field

from secopilot.contrato.documentos import Documento, Rechazado
from secopilot.dominio.cumplimiento import Cita as CitaDominio
from secopilot.dominio.cumplimiento import EstadoCumplimiento, OrigenResultado, ResultadoAnalisis, ResultadoSubcondicion
from secopilot.dominio.postulaciones import EstadoPostulacion
from secopilot.dominio.requisitos import CategoriaRequisito, TipoRequisito
from secopilot.dominio.requisitos import Requisito as RequisitoDominio


class NuevaPostulacion(BaseModel):
    """Cuerpo de `POST /postulaciones`."""

    licitacion_id: UUID


class RequisitoPostulacion(BaseModel):
    """Un requisito activo de la licitación y los documentos que la empresa le ha asociado."""

    requisito_id: UUID
    texto_literal: str
    tipo: TipoRequisito
    categoria: CategoriaRequisito
    evidencias: list[UUID] = Field(
        description="Documentos del repositorio, en el orden del último `PUT`; los cargados después van al final."
    )


class Postulacion(BaseModel):
    """La postulación de la empresa de la sesión a una licitación publicada."""

    id: UUID
    licitacion_id: UUID
    estado: EstadoPostulacion
    requisitos: list[RequisitoPostulacion]
    sin_evidencia: int = Field(description="Cuántos requisitos no tienen ningún documento asociado.")


class ListaPostulaciones(BaseModel):
    """Las postulaciones de la empresa por orden de creación."""

    elementos: list[Postulacion]
    total: int


class Evidencias(BaseModel):
    """Los documentos del repositorio asociados a un requisito: lo que se pide y lo que queda guardado."""

    documento_ids: list[UUID] = Field(max_length=200)


class DocumentoEvidencia(Documento):
    """Un documento asociado al requisito; `existente` si ya estaba en el repositorio."""

    existente: bool


class ResultadoEvidencias(BaseModel):
    """Resultado de cargar evidencias: lo asociado y lo rechazado. Un rechazo no afecta a los demás archivos."""

    guardados: list[DocumentoEvidencia]
    rechazados: list[Rechazado]


class Confirmacion(BaseModel):
    """Respuesta de `POST …/confirmar`: el análisis queda en cola."""

    ejecucion_id: UUID


class Cita(BaseModel):
    """Un texto copiado de una página de un documento."""

    documento_id: UUID
    pagina: int = Field(description="Número de página, desde 1.")
    texto: str

    @classmethod
    def desde_dominio(cls, cita: CitaDominio) -> "Cita":
        return cls(documento_id=cita.documento_id, pagina=cita.pagina, texto=cita.texto)


class Subcondicion(BaseModel):
    """Una parte de un requisito compuesto, con su propio resultado."""

    nombre: str
    resultado: ResultadoSubcondicion
    explicacion: str
    cita: Cita | None


class Resultado(BaseModel):
    """El resultado de un requisito de la postulación confirmada. `estado` y `origen` son `null` hasta que se valora."""

    requisito_id: UUID
    texto_literal: str
    tipo: TipoRequisito
    categoria: CategoriaRequisito
    estado: EstadoCumplimiento | None
    origen: OrigenResultado | None = Field(
        description="`regla` si lo decidió el código; `ia`, si lo decidió el modelo."
    )
    motivo: str | None = Field(description="Por qué tiene ese estado; en `no_analizado`, la causa del fallo.")
    explicacion: str | None
    cita_requisito: Cita
    cita_evidencia: Cita | None
    confianza: float | None
    subcondiciones: list[Subcondicion]

    @classmethod
    def desde_dominio(cls, requisito: RequisitoDominio, resultado: ResultadoAnalisis) -> "Resultado":
        valoracion = resultado.valoracion
        evidencia = valoracion.cita_evidencia if valoracion is not None else None
        return cls(
            requisito_id=requisito.id,
            texto_literal=requisito.texto_literal,
            tipo=requisito.tipo,
            categoria=requisito.categoria,
            estado=valoracion.estado if valoracion is not None else None,
            origen=resultado.origen,
            motivo=valoracion.motivo if valoracion is not None else None,
            explicacion=valoracion.explicacion if valoracion is not None else None,
            cita_requisito=Cita(
                documento_id=requisito.documento_id, pagina=requisito.pagina, texto=requisito.texto_literal
            ),
            cita_evidencia=Cita.desde_dominio(evidencia) if evidencia is not None else None,
            confianza=valoracion.confianza if valoracion is not None else None,
            subcondiciones=[
                Subcondicion(
                    nombre=s.nombre,
                    resultado=s.resultado,
                    explicacion=s.explicacion,
                    cita=Cita.desde_dominio(s.cita) if s.cita is not None else None,
                )
                for s in (valoracion.subcondiciones if valoracion is not None else ())
            ],
        )


class ListaResultados(BaseModel):
    """Los resultados por orden de requisito. Vacía mientras la postulación está en borrador."""

    elementos: list[Resultado]
    total: int
