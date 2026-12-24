"""Estado de cumplimiento: reglas sin modelo, ida y vuelta a la tabla y al contrato (change `confirmar-analisis`)."""

from typing import Any
from uuid import uuid4

from secopilot.contrato.postulaciones import Resultado
from secopilot.dominio.cumplimiento import (
    Cita,
    EstadoCumplimiento,
    OrigenResultado,
    RequisitoFijado,
    ResultadoAnalisis,
    ResultadoSubcondicion,
    Subcondicion,
    Valoracion,
    estado_sin_modelo,
    valoracion_fallida,
)
from secopilot.dominio.requisitos import CategoriaRequisito, Requisito, TipoRequisito
from secopilot.persistencia.resultados import MOTIVO_MAX, ResultadoFila, a_resultado, valores_de_valoracion

REQUISITO = Requisito(
    uuid4(),
    uuid4(),
    "SINT texto",
    2,
    uuid4(),
    next(iter(TipoRequisito)),
    next(iter(CategoriaRequisito)),
    "a" * 64,
    "SINT fragmento",
    "p. 2",
)
CITA = Cita(uuid4(), 3, "SINT ñandú")
COMPLETA = Valoracion(
    estado=EstadoCumplimiento.incierto,
    explicacion="SINT explicación",
    cita_evidencia=CITA,
    confianza=0.5,
    subcondiciones=(
        Subcondicion("objeto", ResultadoSubcondicion.cumple, "SINT sí", CITA),
        Subcondicion("valor", ResultadoSubcondicion.incierto, "SINT sin dato"),
    ),
    motivo="SINT motivo",
)


def _fila(**valores: Any) -> ResultadoFila:
    return ResultadoFila(
        id=uuid4(), requisito_id=REQUISITO.id, huella_requisito=REQUISITO.huella, version_analisis=1, **valores
    )


def test_sin_evidencias_decide_la_regla_y_con_alguna_hay_que_valorar() -> None:
    assert estado_sin_modelo(0) is EstadoCumplimiento.sin_evidencia
    assert estado_sin_modelo(1) is None


def test_un_fallo_es_no_analizado_con_su_causa() -> None:
    assert valoracion_fallida("modelo:x") == Valoracion(EstadoCumplimiento.no_analizado, motivo="modelo:x")


def test_la_valoracion_vuelve_igual_de_la_tabla() -> None:
    documento = uuid4()

    leido = a_resultado(_fila(**valores_de_valoracion(COMPLETA, OrigenResultado.ia)), (documento,))

    assert leido == ResultadoAnalisis(
        RequisitoFijado.de(REQUISITO), 1, (documento,), valoracion=COMPLETA, origen=OrigenResultado.ia
    )


def test_una_fila_sin_valorar_no_tiene_estado_y_un_motivo_largo_se_recorta() -> None:
    assert a_resultado(_fila(subcondiciones=[]), ()).valoracion is None
    valores = valores_de_valoracion(valoracion_fallida("x" * 300), OrigenResultado.regla)
    assert len(valores["motivo"]) == MOTIVO_MAX


def test_el_contrato_lleva_la_cita_del_requisito_y_las_subcondiciones() -> None:
    publicado = Resultado.desde_dominio(
        REQUISITO, ResultadoAnalisis(RequisitoFijado.de(REQUISITO), 1, (), COMPLETA, OrigenResultado.ia)
    )

    assert publicado.cita_requisito.model_dump() == {
        "documento_id": REQUISITO.documento_id,
        "pagina": 2,
        "texto": "SINT texto",
    }
    assert publicado.motivo == "SINT motivo"
    assert [(s.nombre, s.cita is not None) for s in publicado.subcondiciones] == [("objeto", True), ("valor", False)]
