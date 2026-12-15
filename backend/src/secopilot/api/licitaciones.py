"""Licitaciones: crear el borrador desde SECOP II, listar y consultar (FR-01)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from secopilot.api.dependencias import (
    administracion_actual,
    contenedor_actual,
    declarar,
    respuesta_problema,
    sesion_actual,
)
from secopilot.api.errores import ficha_no_coincide, fuente_no_disponible, licitacion_no_encontrada
from secopilot.contrato.licitaciones import Licitacion, LicitacionResumen, ListaLicitaciones, NuevaLicitacion
from secopilot.dominio.cuentas import OwnerId
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import (
    FichaNoCoincide,
    FuenteSecopNoDisponible,
    crear_borrador,
    listar_licitaciones,
    obtener_licitacion,
)
from secopilot.servicios.sesiones import SesionActual

router = APIRouter()


def _declarar(perfil: str, extra: dict[int | str, dict[str, Any]]) -> dict[str, Any]:
    argumentos = declarar(perfil)
    argumentos["responses"] = {**argumentos["responses"], **extra}
    return argumentos


@router.post(
    "/licitaciones",
    summary="Crear el borrador de una licitación",
    status_code=201,
    response_model=Licitacion,
    **_declarar(
        "administracion",
        {
            200: {"model": Licitacion, "description": "El código ya tenía licitación: se devuelve la existente"},
            422: respuesta_problema("La fuente no devuelve esa ficha para ese código (`ficha-no-coincide`)"),
            502: respuesta_problema("SECOP II no respondió a tiempo (`fuente-no-disponible`)"),
        },
    ),
)
def crear(
    cuerpo: NuevaLicitacion,
    respuesta: Response,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Licitacion:
    """Vuelve a consultar la fuente y crea el borrador con la ficha de `url_proceso`; una sola licitación por código."""
    try:
        licitacion, creada = crear_borrador(contenedor, cuerpo.codigo, cuerpo.url_proceso, owner_id=owner_id)
    except FichaNoCoincide:
        raise ficha_no_coincide() from None
    except FuenteSecopNoDisponible:
        raise fuente_no_disponible() from None
    if not creada:
        respuesta.status_code = 200
    return Licitacion.desde_dominio(licitacion)


@router.get(
    "/licitaciones",
    summary="Listar licitaciones",
    response_model=ListaLicitaciones,
    **declarar("cualquiera"),
)
def listar(
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaLicitaciones:
    """Administración ve borradores y publicadas; una empresa, solo las publicadas."""
    elementos = [LicitacionResumen.desde_dominio(x) for x in listar_licitaciones(contenedor, sesion.cuenta.perfil)]
    return ListaLicitaciones(elementos=elementos, total=len(elementos))


@router.get(
    "/licitaciones/{licitacion_id}",
    summary="Consultar una licitación",
    response_model=Licitacion,
    **_declarar("cualquiera", {404: respuesta_problema("No existe, o es un borrador y quien pide es una empresa")}),
)
def consultar(
    licitacion_id: UUID,
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Licitacion:
    """La licitación con su ficha. Una empresa recibe 404 si está en borrador."""
    licitacion = obtener_licitacion(contenedor, sesion.cuenta.perfil, licitacion_id)
    if licitacion is None:
        raise licitacion_no_encontrada()
    return Licitacion.desde_dominio(licitacion)
