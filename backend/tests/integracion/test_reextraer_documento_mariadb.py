"""G2: reextraer con la cola real y la escritura por huella en MariaDB (EBI-156).

El modelo es siempre un `ClienteSimulado`.
"""

from typing import Any

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.documentos import DocumentoEnProceso
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.servicios.documentos import reextraer_documento
from secopilot.trabajos.cola import reconciliar_documentos_sin_trabajo
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_operar_documentos_mariadb import ADMIN, LINEA, REQUISITOS, _montaje, _requisitos

SIN_REQUISITOS: dict[str, Any] = {"requisitos": []}


def test_reextraer_conserva_la_fila_y_marca_la_que_ya_no_aparece(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(
        fabrica_cola, pliego_sint(1, LINEA), REQUISITOS, REQUISITOS, SIN_REQUISITOS
    )
    drenar(contenedor)
    (antes,) = _requisitos(contenedor, licitacion_id)

    reextraido = reextraer_documento(contenedor, licitacion_id, documento_id, owner_id=ADMIN)
    drenar(contenedor)

    assert reextraido.documento.revision == 2  # type: ignore[union-attr]
    (igual,) = _requisitos(contenedor, licitacion_id)
    assert igual.requisito.id == antes.requisito.id
    assert (igual.requisito.revision_extraccion, igual.documento_vigente) == (2, True)
    assert igual.requisito.bloque_id != antes.requisito.bloque_id

    reextraer_documento(contenedor, licitacion_id, documento_id, owner_id=ADMIN)
    drenar(contenedor)

    (ausente,) = _requisitos(contenedor, licitacion_id)
    assert ausente.requisito.id == antes.requisito.id
    assert (ausente.requisito.en_ultima_extraccion, ausente.documento_vigente) == (False, False)
    assert contenedor.requisitos.pendientes(licitacion_id, owner_id=ADMIN) == []
    assert contenedor.requisitos.listar(licitacion_id, owner_id=ADMIN, limite=50, solo_ultima=True) == ([], 0)
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert {t.estado for t in trabajos} == {EstadoTrabajo.hecho}
    assert sorted(t.revision_unidad for t in trabajos if t.etapa is Etapa.lectura) == [1, 2, 3]


def test_el_almacen_no_sube_dos_revisiones_y_la_reconciliacion_no_duplica(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, LINEA), REQUISITOS)
    drenar(contenedor)
    lectura = NuevoTrabajo(
        TipoPropietario.administracion, ADMIN, Ambito.licitacion, licitacion_id, Etapa.lectura, documento_id
    )

    assert contenedor.trabajos.reextraer(lectura) == 2
    with pytest.raises(DocumentoEnProceso):
        contenedor.trabajos.reextraer(lectura)

    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=ADMIN)
    assert documento is not None
    assert documento.revision == 2
    reconciliar_documentos_sin_trabajo(contenedor)
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert sorted(t.revision_unidad for t in trabajos if t.etapa is Etapa.lectura) == [1, 2]
