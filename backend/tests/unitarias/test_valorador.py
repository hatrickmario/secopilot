"""La decisión del valorador con modelo a partir de lo que propone (change `valorar-requisitos`)."""

from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from secopilot.dominio.cumplimiento import Cita, EstadoCumplimiento, RequisitoFijado, ResultadoSubcondicion
from secopilot.dominio.recuperacion import FragmentoRecuperado
from secopilot.dominio.requisitos import CategoriaRequisito
from secopilot.ia.reordenador import ReordenadorDeterminista
from secopilot.ia.valoracion import SalidaValoracion
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.valorador import ValoradorModelo, decidir
from tests.unitarias.test_cumplimiento import REQUISITO
from tests.unitarias.test_postulaciones_servicio import EMPRESA, _con_postulacion

JURIDICO = replace(REQUISITO, categoria=CategoriaRequisito.juridica)
EXPERIENCIA = replace(REQUISITO, categoria=CategoriaRequisito.experiencia)
FRAGMENTOS = [FragmentoRecuperado(uuid4(), 1, "SINT uno"), FragmentoRecuperado(uuid4(), 4, "SINT Objeto:\nsoftware")]
BUENA = {"fragmento_id": "E2", "texto": "objeto: software"}


def _salida(estado: str, cita: dict[str, str] | None, **extra: Any) -> SalidaValoracion:
    datos = {"explicacion": "SINT porque", "cita_requisito": "SINT", "confianza": 0.7, "subcondiciones": []}
    return SalidaValoracion.model_validate({**datos, "estado_propuesto": estado, "cita_evidencia": cita, **extra})


@pytest.mark.parametrize("estado", ["cumple", "no_cumple", "insuficiente", "incierto"])
def test_con_la_cita_verificada_vale_el_estado_propuesto(estado: str) -> None:
    valoracion = decidir(_salida(estado, BUENA), JURIDICO, FRAGMENTOS)

    assert (valoracion.estado, valoracion.motivo) == (EstadoCumplimiento(estado), None)
    assert valoracion.cita_evidencia == Cita(FRAGMENTOS[1].documento_id, 4, "objeto: software")
    assert (valoracion.explicacion, valoracion.confianza) == ("SINT porque", 0.7)


@pytest.mark.parametrize("estado", ["cumple", "no_cumple", "insuficiente", "incierto"])
@pytest.mark.parametrize(
    "cita",
    [
        {"fragmento_id": "E1", "texto": "objeto: software"},  # está en otro fragmento
        {"fragmento_id": "E9", "texto": "SINT uno"},
        {"fragmento_id": "E1", "texto": "  "},
    ],
)
def test_una_cita_no_verificada_se_descarta_y_deja_incierto(estado: str, cita: dict[str, str]) -> None:
    valoracion = decidir(_salida(estado, cita), JURIDICO, FRAGMENTOS)

    assert (valoracion.estado, valoracion.motivo) == (EstadoCumplimiento.incierto, "cita no verificada")
    assert valoracion.cita_evidencia is None


@pytest.mark.parametrize(
    ("propuesto", "estado", "motivo"),
    [
        ("cumple", "incierto", "cita no verificada"),
        ("no_cumple", "incierto", "cita no verificada"),
        ("insuficiente", "insuficiente", None),
        ("incierto", "incierto", None),
    ],
)
def test_sin_cita_solo_se_acepta_que_falte_evidencia(propuesto: str, estado: str, motivo: str | None) -> None:
    valoracion = decidir(_salida(propuesto, None), JURIDICO, FRAGMENTOS)

    assert (valoracion.estado, valoracion.motivo) == (EstadoCumplimiento(estado), motivo)


@pytest.mark.parametrize(
    ("resultado", "cita", "esperado"),
    [
        ("relacionado", BUENA, ResultadoSubcondicion.cumple),
        ("no_relacionado", BUENA, ResultadoSubcondicion.no_cumple),
        ("indeterminado", BUENA, ResultadoSubcondicion.incierto),
        ("relacionado", {"fragmento_id": "E1", "texto": "inventado"}, ResultadoSubcondicion.incierto),
        ("relacionado", None, ResultadoSubcondicion.incierto),
    ],
)
def test_la_experiencia_guarda_el_juicio_del_objeto_y_no_pasa_de_incierto(
    resultado: str, cita: dict[str, str] | None, esperado: ResultadoSubcondicion
) -> None:
    sub = {"nombre": "objeto_relacionado", "resultado": resultado, "explicacion": "SINT", "cita": cita}

    valoracion = decidir(_salida("cumple", BUENA, subcondiciones=[sub]), EXPERIENCIA, FRAGMENTOS)

    assert (valoracion.estado, valoracion.motivo) == (EstadoCumplimiento.incierto, "faltan subcondiciones por valorar")
    (subcondicion,) = valoracion.subcondiciones
    assert (subcondicion.nombre, subcondicion.resultado) == ("objeto_relacionado", esperado)
    assert (subcondicion.cita is not None) == (cita == BUENA)


@pytest.mark.parametrize("existe", [True, False])
def test_sin_postulacion_o_sin_requisito_falla_sin_llamar_al_modelo(existe: bool) -> None:
    contenedor, postulacion_id, _ = _con_postulacion()
    trabajo = SimpleNamespace(owner_id=EMPRESA, ambito_id=postulacion_id if existe else uuid4())
    contexto = SimpleNamespace(contenedor=contenedor, trabajo=trabajo, modelo=None)

    with pytest.raises(EtapaFallida):
        ValoradorModelo(ReordenadorDeterminista()).valorar(RequisitoFijado(uuid4(), "a" * 64), [uuid4()], contexto)
