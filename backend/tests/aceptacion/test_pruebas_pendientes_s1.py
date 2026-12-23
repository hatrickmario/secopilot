"""Aceptación de las pruebas pendientes del Sprint 1 (EBI-149, change `pruebas-pendientes-s1`).

Caja negra sobre `GET /api/v1/licitaciones/{id}/requisitos`: `elementos` y `total` (`design.md`, `## Public interface`).
"""

import importlib
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_ADMIN, licitacion_con_requisitos
from tests.fabricas.pdf import REQUISITO_EXISTENCIA_S1_11, REQUISITO_EXPERIENCIA_S1_11, REQUISITO_SEMBRADO_S1_07


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria con lectura, extracción y validación; el helper pone el cliente simulado."""
    modulo = importlib.import_module("secopilot.servicios.contenedor")
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion"})
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    return instancia


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("pruebas-pendientes-s1:paginas-que-suman-el-total")
def test_paginas_que_suman_el_total(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, True, False])
    ruta = f"/api/v1/licitaciones/{licitacion_id}/requisitos"
    recibidos: list[dict[str, Any]] = []
    totales: list[int] = []
    # Tres requisitos y un tope holgado: una paginación que no avance no deja la prueba en un bucle.
    for desplazamiento in range(10):
        respuesta = cliente_admin.get(ruta, params={"limite": 1, "desplazamiento": desplazamiento})
        assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
        cuerpo = respuesta.json()
        totales.append(cuerpo["total"])
        if not cuerpo["elementos"]:
            break
        assert len(cuerpo["elementos"]) == 1, "`limite=1` devolvió más de un elemento"
        recibidos.extend(cuerpo["elementos"])

    assert totales == [3] * 4, "cada respuesta, también la página vacía del final, debe llevar el mismo total"
    assert len(recibidos) == 3
    assert len({r["id"] for r in recibidos}) == 3, "las páginas repiten requisitos"
    assert sorted(" ".join(r["texto_literal"].split()) for r in recibidos) == sorted(
        [REQUISITO_EXISTENCIA_S1_11, REQUISITO_EXPERIENCIA_S1_11, REQUISITO_SEMBRADO_S1_07]
    )
    assert [r.get("documento_nombre") for r in recibidos] == ["SINT-pliego.pdf"] * 3
