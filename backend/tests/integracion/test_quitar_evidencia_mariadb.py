"""G2: quitar evidencias sobre MariaDB, también mientras se confirma la postulación (EBI-142)."""

import io
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.postulaciones import EstadoPostulacion, PostulacionEnviada
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.postulaciones import (
    abrir_postulacion,
    asociar_evidencias,
    cargar_evidencias,
    confirmar_postulacion,
    listar_resultados,
    obtener_postulacion,
)
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a
from tests.integracion.test_postulaciones_mariadb import _contenedor, _publicada


def _preparada(contenedor: Contenedor, licitacion_id: UUID, empresa: OwnerId) -> tuple[UUID, list[UUID], list[UUID]]:
    """Una postulación con sus dos documentos, ya procesados, como evidencias del primer requisito."""
    detalle, _ = abrir_postulacion(contenedor, licitacion_id, owner_id=empresa)
    requisitos = [x.requisito.id for x in detalle.requisitos]
    cargadas = cargar_evidencias(
        contenedor,
        detalle.postulacion.id,
        requisitos[0],
        [
            ArchivoSubido("SINT-existencia.pdf", io.BytesIO(certificado_existencia_sint_a())),
            ArchivoSubido("SINT-experiencia.pdf", io.BytesIO(certificado_experiencia_sint_a())),
        ],
        owner_id=empresa,
    )
    drenar(contenedor)
    return detalle.postulacion.id, requisitos, [x.documento.documento.id for x in cargadas.guardadas]


def _evidencias(contenedor: Contenedor, postulacion_id: UUID, empresa: OwnerId) -> list[list[UUID]]:
    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=empresa)
    return [x.evidencias for x in detalle.requisitos]


def _fijados(contenedor: Contenedor, postulacion_id: UUID, empresa: OwnerId) -> list[tuple[UUID, ...]]:
    resultados, _ = listar_resultados(contenedor, postulacion_id, owner_id=empresa, limite=50)
    return [x.documento_ids for _, x in resultados]


def _antes_de(monkeypatch: pytest.MonkeyPatch, objeto: Any, metodo: str, accion: Callable[[], object]) -> None:
    """La primera llamada a `metodo` ejecuta antes `accion`, que confirma su propia transacción."""
    original = getattr(objeto, metodo)
    pendientes = [accion]

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if pendientes:
            pendientes.pop()()
        return original(*args, **kwargs)

    monkeypatch.setattr(objeto, metodo, envoltura)


def test_quitar_reemplaza_la_lista_y_no_toca_la_postulacion_enviada_de_otra_empresa(
    fabrica_cola: sessionmaker[Session],
) -> None:
    # La base de la cola no se revierte entre pruebas: empresas propias.
    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _publicada(contenedor)
    de_a, _, documentos_a = _preparada(contenedor, licitacion_id, empresa_a)
    confirmar_postulacion(contenedor, de_a, owner_id=empresa_a)
    de_b, (primero, segundo), (uno, otro) = _preparada(contenedor, licitacion_id, empresa_b)
    asociar_evidencias(contenedor, de_b, segundo, [uno], owner_id=empresa_b)
    with pytest.raises(PostulacionEnviada):  # aún en borrador: para otra empresa no hay nada que reemplazar
        contenedor.postulaciones.reemplazar(de_b, primero, [], owner_id=empresa_a, creado_en=contenedor.reloj())
    assert _evidencias(contenedor, de_b, empresa_b) == [[uno, otro], [uno]]

    assert asociar_evidencias(contenedor, de_b, primero, [otro, uno], owner_id=empresa_b) == [otro, uno]
    assert _evidencias(contenedor, de_b, empresa_b) == [[otro, uno], [uno]]  # el orden pedido queda guardado

    asociar_evidencias(contenedor, de_b, primero, [otro], owner_id=empresa_b)
    assert _evidencias(contenedor, de_b, empresa_b) == [[otro], [uno]]
    asociar_evidencias(contenedor, de_b, primero, [], owner_id=empresa_b)
    assert _evidencias(contenedor, de_b, empresa_b) == [[], [uno]]

    assert _evidencias(contenedor, de_a, empresa_a) == [documentos_a, []]
    assert _fijados(contenedor, de_a, empresa_a) == [tuple(documentos_a), ()]
    with pytest.raises(PostulacionEnviada):  # el repositorio de otra empresa no llega a ella
        contenedor.postulaciones.reemplazar(de_a, primero, [], owner_id=empresa_b, creado_en=contenedor.reloj())
    with pytest.raises(PostulacionEnviada):
        contenedor.postulaciones.reemplazar(de_a, primero, [], owner_id=empresa_a, creado_en=contenedor.reloj())
    assert _evidencias(contenedor, de_a, empresa_a) == [documentos_a, []]


def test_quitar_y_anadir_a_la_vez_y_un_fallo_al_insertar_no_borra(
    fabrica_cola: sessionmaker[Session],
) -> None:
    empresa = OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    postulacion_id, (primero, _), (uno, otro) = _preparada(contenedor, _publicada(contenedor), empresa)
    asociar_evidencias(contenedor, postulacion_id, primero, [uno], owner_id=empresa)

    asociar_evidencias(contenedor, postulacion_id, primero, [otro], owner_id=empresa)
    assert _evidencias(contenedor, postulacion_id, empresa) == [[otro], []]

    with pytest.raises(IntegrityError):  # el documento no existe: falla la inserción, ya hecho el borrado
        contenedor.postulaciones.reemplazar(
            postulacion_id, primero, [uuid4()], owner_id=empresa, creado_en=contenedor.reloj()
        )
    assert _evidencias(contenedor, postulacion_id, empresa) == [[otro], []]


@pytest.mark.parametrize("cambio", ["reordenar", "sustituir"])
def test_cambiar_sin_variar_el_numero_de_vinculos_entre_la_lectura_y_la_confirmacion(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch, cambio: str
) -> None:
    empresa = OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    postulacion_id, (primero, _), (uno, otro) = _preparada(contenedor, _publicada(contenedor), empresa)
    if cambio == "sustituir":
        asociar_evidencias(contenedor, postulacion_id, primero, [uno], owner_id=empresa)
    despues = [otro, uno] if cambio == "reordenar" else [otro]
    _antes_de(
        monkeypatch,
        contenedor.postulaciones,
        "confirmar",
        lambda: asociar_evidencias(contenedor, postulacion_id, primero, despues, owner_id=empresa),
    )

    confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)

    assert _fijados(contenedor, postulacion_id, empresa) == [tuple(despues), ()]


def test_lo_que_otra_peticion_quita_no_se_vuelve_a_vincular_sin_validar(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    postulacion_id, (primero, _), (uno, otro) = _preparada(contenedor, _publicada(contenedor), empresa)
    _antes_de(
        monkeypatch,
        contenedor.postulaciones,
        "reemplazar",
        lambda: asociar_evidencias(contenedor, postulacion_id, primero, [uno], owner_id=empresa),
    )
    llamadas: list[list[UUID]] = []
    original = contenedor.postulaciones.reemplazar

    def reemplazar(*args: Any, **kwargs: Any) -> None:
        llamadas.append(list(kwargs["conservados"]))
        original(*args, **kwargs)

    monkeypatch.setattr(contenedor.postulaciones, "reemplazar", reemplazar)

    # `otro` sigue procesado: al reintentar pasa la validación como documento nuevo.
    asociar_evidencias(contenedor, postulacion_id, primero, [uno, otro], owner_id=empresa)

    assert llamadas[-1] == [uno]
    assert _evidencias(contenedor, postulacion_id, empresa) == [[uno, otro], []]


def test_quitar_entre_la_lectura_y_la_confirmacion_no_fija_lo_quitado(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    postulacion_id, (primero, _), (uno, _otro) = _preparada(contenedor, _publicada(contenedor), empresa)
    _antes_de(
        monkeypatch,
        contenedor.postulaciones,
        "confirmar",
        lambda: asociar_evidencias(contenedor, postulacion_id, primero, [uno], owner_id=empresa),
    )

    confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)

    assert _fijados(contenedor, postulacion_id, empresa) == [(uno,), ()]


def test_quitar_cuando_se_confirma_a_la_vez_da_postulacion_enviada(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    postulacion_id, (primero, _), documentos = _preparada(contenedor, _publicada(contenedor), empresa)
    _antes_de(
        monkeypatch,
        contenedor.postulaciones,
        "reemplazar",
        lambda: confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa),
    )

    with pytest.raises(PostulacionEnviada):
        asociar_evidencias(contenedor, postulacion_id, primero, [], owner_id=empresa)

    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=empresa)
    assert detalle.postulacion.estado is EstadoPostulacion.enviada
    assert _evidencias(contenedor, postulacion_id, empresa) == [documentos, []]
    assert _fijados(contenedor, postulacion_id, empresa) == [tuple(documentos), ()]
