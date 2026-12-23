"""G2: la etapa `extraccion` contra la cola real (MariaDB): `cerrar` escribe los requisitos con el token (EBI-69).

El modelo es siempre un `ClienteSimulado`.
"""

from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    Requisito,
    ResultadoExtraccion,
    ResumenExtraccion,
    TipoRequisito,
)
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.requisitos import ExtraccionFila, RequisitoFila, RequisitoRepositorio, escribir_extraccion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import listar_documentos
from secopilot.servicios.requisitos import listar_requisitos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.integracion.test_lectura_mariadb import _contenedor as _contenedor_lectura
from tests.rutas import RAIZ
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

LINEA = "SINT El proponente debe aportar el certificado de existencia."


def _contenedor(
    fabrica: sessionmaker[Session],
    *respuestas: str | dict[str, Any],
    validar: bool = False,
    reloj: Reloj | None = None,
) -> Contenedor:
    etapas = {"lectura", "extraccion", "validacion"} if validar else {"lectura", "extraccion"}
    contenedor = _contenedor_lectura(fabrica, reloj or Reloj(), etapas)
    contenedor.requisitos = RequisitoRepositorio(fabrica)
    contenedor.cliente_modelo = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    return contenedor


def _salida(*textos: str, pagina: int = 1) -> dict[str, Any]:
    return {
        "requisitos": [
            {"texto_literal": t, "pagina": pagina, "tipo": "habilitante", "categoria": "juridica"} for t in textos
        ]
    }


def _resultado(licitacion_id: UUID, documento_id: UUID, *textos: str) -> ResultadoExtraccion:
    requisitos = tuple(
        Requisito(
            uuid4(),
            documento_id,
            texto,
            1,
            uuid4(),
            TipoRequisito.habilitante,
            CategoriaRequisito.juridica,
            f"{i:064d}",
            texto,
            "p. 1",
        )
        for i, texto in enumerate(textos)
    )
    return ResultadoExtraccion(
        TipoPropietario.administracion, OWNER_ADMINISTRACION, licitacion_id, documento_id, requisitos, 1, (2, 5)
    )


def _filas(fabrica: sessionmaker[Session], documento_id: UUID) -> tuple[int, int]:
    with fabrica() as sesion:
        requisitos = sesion.execute(
            select(func.count()).select_from(RequisitoFila).where(RequisitoFila.documento_id == documento_id)
        ).scalar_one()
        extracciones = sesion.execute(
            select(func.count()).select_from(ExtraccionFila).where(ExtraccionFila.documento_id == documento_id)
        ).scalar_one()
        return int(requisitos), int(extracciones)


def test_drenar_guarda_los_requisitos_y_los_descartes(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, _salida(LINEA, "SINT inventado"), _salida(LINEA, pagina=2))
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(2, LINEA)))

    drenar(contenedor)

    encontrados = listar_requisitos(
        contenedor, Perfil.ADMINISTRACION, licitacion_id, documento_id=documento_id, limite=1
    )
    assert encontrados is not None
    (con_documento,), total = encontrados
    primero = con_documento.requisito
    assert con_documento.documento_nombre == "SINT-a.pdf"
    assert (primero.texto_literal, primero.pagina, primero.estado_revision, total) == (LINEA, 1, None, 2)
    (documento,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert (documento.estado, documento.requisitos_descartados) == (EstadoDocumento.procesado, 1)
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert {t.etapa: (t.estado, t.version_prompt) for t in trabajos} == {
        Etapa.lectura: (EstadoTrabajo.hecho, "-"),
        Etapa.extraccion: (EstadoTrabajo.hecho, "v1"),
    }


def test_si_la_extraccion_falla_no_queda_ninguna_fila(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, _salida(LINEA), "SINT no es JSON", "SINT no es JSON")
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(2, LINEA)))

    drenar(contenedor)

    assert _filas(fabrica_cola, documento_id) == (0, 0)
    (documento,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert (documento.estado, documento.causa_fallo) == (EstadoDocumento.extraccion_fallida, "modelo:json_invalido")


def test_reescribir_sustituye_y_otro_propietario_no_lee(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, LINEA)))
    repositorio = RequisitoRepositorio(fabrica_cola)

    for textos in (("SINT uno", "SINT dos"), ("SINT tres",)):
        with fabrica_cola.begin() as sesion:
            escribir_extraccion(sesion, _resultado(licitacion_id, documento_id, *textos))

    requisitos, total = repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)
    assert ([x.requisito.texto_literal for x in requisitos], total) == (["SINT tres"], 1)
    assert repositorio.resumenes(licitacion_id, owner_id=OWNER_ADMINISTRACION) == {
        documento_id: ResumenExtraccion(descartados=1, paginas_sin_extraer=(2, 5))
    }
    ajeno = OwnerId(uuid4())
    assert repositorio.listar(licitacion_id, owner_id=ajeno, limite=50) == ([], 0)
    assert repositorio.resumenes(licitacion_id, owner_id=ajeno) == {}


def test_la_huella_es_unica_por_documento(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, LINEA)))
    resultado = _resultado(licitacion_id, documento_id, "SINT uno")
    repetido = replace(resultado, requisitos=(*resultado.requisitos, replace(resultado.requisitos[0], id=uuid4())))

    with pytest.raises(IntegrityError), fabrica_cola.begin() as sesion:
        escribir_extraccion(sesion, repetido)

    assert _filas(fabrica_cola, documento_id) == (0, 0)


def test_al_retirar_el_documento_se_borran_sus_requisitos(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, LINEA)))
    with fabrica_cola.begin() as sesion:
        escribir_extraccion(sesion, _resultado(licitacion_id, documento_id, "SINT uno"))
    assert _filas(fabrica_cola, documento_id) == (1, 1)

    contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    assert _filas(fabrica_cola, documento_id) == (0, 0)


def test_elementos_y_total_salen_de_la_misma_consulta_en_todas_las_paginas(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _licitacion(contenedor)
    archivos = [(f"SINT-{n}.pdf", pliego_sint(1, f"SINT pliego {n}")) for n in ("a", "b", "c")]
    documentos = _adjuntar(contenedor, licitacion_id, *archivos)
    nombres = dict(zip(documentos, (nombre for nombre, _ in archivos), strict=True))
    for documento_id in documentos:
        with fabrica_cola.begin() as sesion:
            escribir_extraccion(sesion, _resultado(licitacion_id, documento_id, "SINT uno", "SINT dos"))
    repositorio = RequisitoRepositorio(fabrica_cola)

    def recorrer(esperados: int) -> list[tuple[UUID, str]]:
        vistos: list[tuple[UUID, str]] = []
        for desplazamiento in range(esperados + 1):  # la última página va vacía y también da el total
            elementos, total = repositorio.listar(
                licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=1, desplazamiento=desplazamiento
            )
            assert total == esperados
            vistos += [(x.requisito.documento_id, x.documento_nombre) for x in elementos]
        return vistos

    assert sorted(recorrer(6)) == sorted((d, nombres[d]) for d in documentos for _ in range(2))

    contenedor.documentos.eliminar(documentos[0], licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    assert sorted(recorrer(4)) == sorted((d, nombres[d]) for d in documentos[1:] for _ in range(2))


def test_la_marca_de_lectura_deficiente_se_guarda_y_la_validacion_no_llama_al_modelo(
    fabrica_cola: sessionmaker[Session],
) -> None:
    # Una sola respuesta: si la validación llamara al modelo, el motivo sería «validación fallida».
    contenedor = _contenedor(fabrica_cola, _salida(LINEA), validar=True)
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, f"{LINEA}\nxz qk zzt xz qk zzt xz qk zzt")))

    drenar(contenedor)

    ((con_documento,), _) = contenedor.requisitos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=10)
    requisito = con_documento.requisito
    assert requisito.lectura_deficiente is True
    assert (requisito.estado_revision, requisito.motivo_revision) == ("pendiente_revision", "lectura_deficiente")
