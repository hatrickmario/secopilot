"""G3 de `tabla-requisitos-completa` (EBI-154, criterio de MJ del 18-dic): el `total` de la API es el de la base.

Sobre un borrador sembrado con 250 requisitos en los cuatro estados de revisión, `GET …/requisitos` sin filtro y por
cada estado da el mismo `total` que MariaDB, y recorrer las páginas devuelve ese número de elementos sin repetir.
"""

import httpx
from sqlalchemy import create_engine, text

from secopilot.config import Config
from tests.e2e.conftest import Aplicacion
from tests.e2e.sembrado import ESTADOS_POR_DEFECTO, LicitacionSembrada, sembrar_licitacion_con_requisitos

CSRF = {"X-Requested-With": "secopilot-web"}
RECUENTO = text(
    "SELECT COUNT(*) FROM requisitos r"
    " LEFT JOIN decisiones_requisito d ON d.licitacion_id = r.ambito_id AND d.huella = r.huella"
    " WHERE r.ambito_id = :licitacion"
    " AND (:estado IS NULL OR COALESCE(d.estado, r.estado_revision) = :estado)"
)
# En el orden de las claves foráneas: borrar los documentos arrastra bloques, requisitos, lecturas y extracciones.
LIMPIEZA = (
    "DELETE FROM trabajos WHERE ambito_id = :licitacion",
    "DELETE FROM documentos WHERE licitacion_id = :licitacion",
    "DELETE FROM licitaciones WHERE id = :licitacion",  # arrastra las decisiones
)


def _recuento(config: Config, sembrada: LicitacionSembrada, estado: str | None) -> int:
    motor = create_engine(config.base_datos_url)
    with motor.connect() as conexion:
        parametros = {"licitacion": str(sembrada.licitacion_id), "estado": estado}
        total = conexion.execute(RECUENTO, parametros).scalar_one()
    motor.dispose()
    return int(total)


def _borrar(config: Config, sembrada: LicitacionSembrada) -> None:
    """La base es de toda la sesión de G3 y otras pruebas listan todas las licitaciones."""
    motor = create_engine(config.base_datos_url)
    with motor.begin() as conexion:
        for orden in LIMPIEZA:
            conexion.execute(text(orden), {"licitacion": str(sembrada.licitacion_id)})
    motor.dispose()


def _recorrer(cliente: httpx.Client, ruta: str, estado: str | None) -> tuple[list[str], int]:
    """Los identificadores de todas las páginas y el `total` que declara la API."""
    ids: list[str] = []
    while True:
        parametros: dict[str, str | int] = {"limite": 200, "desplazamiento": len(ids)}
        if estado is not None:
            parametros["estado_revision"] = estado
        respuesta = cliente.get(ruta, params=parametros)
        assert respuesta.status_code == 200, respuesta.text
        pagina = respuesta.json()
        ids += [r["id"] for r in pagina["elementos"]]
        if not pagina["elementos"] or len(ids) >= pagina["total"]:
            return ids, pagina["total"]


def test_el_total_de_la_api_es_el_de_la_base_de_datos(aplicacion: Aplicacion) -> None:
    sembrada = sembrar_licitacion_con_requisitos(aplicacion.config)
    esperados: list[tuple[str | None, int]] = [(None, 250), *ESTADOS_POR_DEFECTO.items()]
    try:
        with httpx.Client(base_url=aplicacion.url, headers=CSRF, timeout=30) as cliente:
            sesion = cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": aplicacion.claves["admin"]})
            assert sesion.status_code == 200, sesion.text
            base = f"/api/v1/licitaciones/{sembrada.licitacion_id}"
            documentos = cliente.get(f"{base}/documentos").json()["elementos"]
            assert [d["estado"] for d in documentos] == ["procesado"]

            for estado, esperado in esperados:
                ids, total = _recorrer(cliente, f"{base}/requisitos", estado)
                assert total == _recuento(aplicacion.config, sembrada, estado) == esperado, estado
                assert len(ids) == len(set(ids)) == total, estado
    finally:
        _borrar(aplicacion.config, sembrada)
