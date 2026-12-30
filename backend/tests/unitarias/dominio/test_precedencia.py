"""Tabla de casos de la vigencia calculada, de los términos y de los avisos (EBI-79)."""

from uuid import UUID, uuid4

import pytest

from secopilot.dominio.documentos import RolDocumento, VersionDocumento, Vigencia
from secopilot.dominio.precedencia import (
    Aviso,
    DocumentoPrecedencia,
    ReglaAviso,
    avisos,
    calcular_vigencia,
    codigos_en_texto,
)

PLIEGO, ANEXO = RolDocumento.pliego, RolDocumento.anexo_tecnico
PROYECTO, DEFINITIVO, UNICA = VersionDocumento.proyecto, VersionDocumento.definitivo, VersionDocumento.unica
VIGENTE, SUSTITUIDO, RETIRADO = Vigencia.vigente, Vigencia.sustituido, Vigencia.retirado


def _documento(
    rol: RolDocumento | None = PLIEGO,
    version: VersionDocumento | None = PROYECTO,
    usuario: Vigencia | None = None,
    retirado: bool = False,
) -> DocumentoPrecedencia:
    return DocumentoPrecedencia(uuid4(), rol, version, usuario, retirado)


def _vigencias(*documentos: DocumentoPrecedencia) -> list[Vigencia]:
    calculadas = calcular_vigencia(documentos)
    return [calculadas[d.id] for d in documentos]


@pytest.mark.parametrize(
    ("documentos", "esperadas"),
    [
        ([], []),
        ([_documento()], [VIGENTE]),
        ([_documento(version=DEFINITIVO)], [VIGENTE]),
        ([_documento(), _documento(version=DEFINITIVO)], [SUSTITUIDO, VIGENTE]),
        ([_documento(version=DEFINITIVO), _documento()], [VIGENTE, SUSTITUIDO]),
        ([_documento(), _documento(ANEXO, DEFINITIVO)], [VIGENTE, VIGENTE]),
        ([_documento(), _documento(), _documento(version=DEFINITIVO)], [VIGENTE] * 3),
        ([_documento(), _documento(version=DEFINITIVO), _documento(version=DEFINITIVO)], [VIGENTE] * 3),
        ([_documento(), _documento(version=UNICA)], [VIGENTE, VIGENTE]),
        ([_documento(None), _documento(None, DEFINITIVO)], [VIGENTE, VIGENTE]),
        ([_documento(version=None), _documento(version=DEFINITIVO)], [VIGENTE, VIGENTE]),
        # Un retirado no cuenta para emparejar y manda sobre la vigencia del usuario.
        ([_documento(), _documento(version=DEFINITIVO, usuario=VIGENTE, retirado=True)], [VIGENTE, RETIRADO]),
        ([_documento(), _documento(), _documento(version=DEFINITIVO, retirado=True)], [VIGENTE, VIGENTE, RETIRADO]),
        # La vigencia del usuario manda y no cambia el emparejado.
        ([_documento(usuario=VIGENTE), _documento(version=DEFINITIVO)], [VIGENTE, VIGENTE]),
        ([_documento(), _documento(version=DEFINITIVO, usuario=SUSTITUIDO)], [SUSTITUIDO, SUSTITUIDO]),
    ],
)
def test_calcular_vigencia(documentos: list[DocumentoPrecedencia], esperadas: list[Vigencia]) -> None:
    assert _vigencias(*documentos) == esperadas


REGLAS = [
    ReglaAviso("fuente_faltante_cuestionario", "fuente", ("cuestionario",)),
    ReglaAviso("proponentes_plurales", "plurales", ("Unión Temporal", "consorcio")),
    ReglaAviso("versiones_ambiguas", "ambiguas", ()),
    ReglaAviso("propuestas_de_documento_no_vigente", "no vigente", ()),
]


@pytest.mark.parametrize(
    ("texto", "codigos"),
    [
        ("", set()),
        ("Una UNIÓN\n  TEMPORAL", {"proponentes_plurales"}),
        ("los consorcios", {"proponentes_plurales"}),  # subcadena
        ("una union temporal", set()),  # las tildes no se normalizan
        ("\uff43uestionario", {"fuente_faltante_cuestionario"}),  # NFKC
    ],
)
def test_codigos_en_texto(texto: str, codigos: set[str]) -> None:
    assert codigos_en_texto(texto, REGLAS) == codigos


def _avisos(
    documentos: list[DocumentoPrecedencia],
    codigos: dict[UUID, set[str]] | None = None,
    propuestas: dict[UUID, int] | None = None,
) -> list[Aviso]:
    return avisos(documentos, calcular_vigencia(documentos), codigos or {}, propuestas or {}, REGLAS)


def test_los_repetidos_van_por_rol_y_despues_en_el_orden_recibido() -> None:
    sin_rol = _documento(None, None, SUSTITUIDO)
    anexos = [_documento(ANEXO, DEFINITIVO, SUSTITUIDO), _documento(ANEXO, DEFINITIVO, SUSTITUIDO)]
    pliegos = [_documento(PLIEGO, PROYECTO), _documento(PLIEGO, PROYECTO)]
    sin_propuestas = _documento(PLIEGO, UNICA, SUSTITUIDO)
    documentos = [sin_rol, *anexos, *pliegos, sin_propuestas]

    resultado = _avisos(documentos, propuestas={d.id: 1 for d in [sin_rol, *anexos, *pliegos]})

    assert [a.detalle for a in resultado if a.codigo == "versiones_ambiguas"] == [{"rol": PLIEGO}, {"rol": ANEXO}]
    afectados = [a.detalle["documento_id"] for a in resultado if a.detalle and "documento_id" in a.detalle]
    assert afectados == [anexos[0].id, anexos[1].id, sin_rol.id]  # los pliegos están vigentes


def test_los_terminos_solo_cuentan_en_un_pliego_vigente_y_el_cuestionario_cubre_la_fuente() -> None:
    pliego = _documento(PLIEGO, UNICA)
    anexo = _documento(ANEXO, UNICA)
    codigos = {d.id: {"fuente_faltante_cuestionario", "proponentes_plurales"} for d in (pliego, anexo)}
    cuestionario = _documento(RolDocumento.cuestionario, UNICA)

    assert [a.codigo for a in _avisos([anexo], codigos)] == []
    assert [a.codigo for a in _avisos([pliego], codigos)] == ["fuente_faltante_cuestionario", "proponentes_plurales"]
    assert [a.codigo for a in _avisos([pliego, cuestionario], codigos)] == ["proponentes_plurales"]
