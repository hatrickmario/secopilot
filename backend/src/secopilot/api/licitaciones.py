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
from secopilot.api.errores import (
    ejecucion_no_encontrada,
    ficha_no_coincide,
    fuente_no_disponible,
    licitacion_no_encontrada,
    licitacion_publicada,
    publicacion_no_permitida,
)
from secopilot.api.json_exacto import RutaJsonExacto
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.licitaciones import (
    CorreccionFicha,
    Licitacion,
    LicitacionResumen,
    ListaLicitaciones,
    NuevaLicitacion,
)
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import consultar_ejecucion, ultima_ejecucion_id
from secopilot.servicios.ficha import corregir_ficha
from secopilot.servicios.licitaciones import (
    FichaNoCoincide,
    FuenteSecopNoDisponible,
    LicitacionInexistente,
    LicitacionPublicada,
    crear_borrador,
    listar_licitaciones,
    obtener_licitacion,
)
from secopilot.servicios.precedencia import avisos_del_borrador
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.sesiones import SesionActual

router = APIRouter(route_class=RutaJsonExacto)  # el presupuesto no puede pasar por `float`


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
    return Licitacion.desde_dominio(
        licitacion, avisos=avisos_del_borrador(contenedor, licitacion.id, owner_id=owner_id)
    )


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
    """La licitación con su ficha. Una empresa recibe 404 si está en borrador.

    Administración recibe además `ultima_ejecucion_id` y los `avisos` del borrador.
    """
    licitacion = obtener_licitacion(contenedor, sesion.cuenta.perfil, licitacion_id)
    if licitacion is None:
        raise licitacion_no_encontrada()
    if sesion.cuenta.perfil is not Perfil.ADMINISTRACION:
        return Licitacion.desde_dominio(licitacion)
    avisos = avisos_del_borrador(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    return Licitacion.desde_dominio(licitacion, ultima_ejecucion_id(contenedor, licitacion_id), avisos)


@router.patch(
    "/licitaciones/{licitacion_id}",
    summary="Corregir la ficha de un borrador",
    response_model=Licitacion,
    **_declarar(
        "administracion",
        {
            404: respuesta_problema("La licitación no existe"),
            409: respuesta_problema("Ya está publicada (`licitacion-publicada`)"),
        },
    ),
)
def corregir(
    licitacion_id: UUID,
    cuerpo: CorreccionFicha,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Licitacion:
    """Fija o borra (`null`) la fecha de cierre y el presupuesto oficial del usuario, sin perder los de SECOP II.

    Un campo ausente no cambia.
    """
    try:
        licitacion = corregir_ficha(contenedor, licitacion_id, cuerpo.cambios(), owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    avisos = avisos_del_borrador(contenedor, licitacion_id, owner_id=owner_id)
    return Licitacion.desde_dominio(licitacion, ultima_ejecucion_id(contenedor, licitacion_id), avisos)


@router.post(
    "/licitaciones/{licitacion_id}/publicar",
    summary="Publicar una licitación",
    response_model=Licitacion,
    **_declarar(
        "administracion",
        {
            404: respuesta_problema("La licitación no existe"),
            409: respuesta_problema(
                "Falta algo para publicar (`publicacion-no-permitida`, con `condiciones_incumplidas`) "
                "o ya está publicada (`licitacion-publicada`)"
            ),
        },
    ),
)
def publicar(
    licitacion_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Licitacion:
    """Exige documentos, ninguno en proceso ni `sin_clasificar` y ningún requisito pendiente.

    Publicada, es de solo lectura y desde ese momento la ven las empresas. Un documento que no se pudo leer no impide
    publicar.
    """
    try:
        licitacion = publicar_licitacion(contenedor, licitacion_id, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except PublicacionNoPermitida as error:
        raise publicacion_no_permitida(error.condiciones) from None
    avisos = avisos_del_borrador(contenedor, licitacion_id, owner_id=owner_id)
    return Licitacion.desde_dominio(licitacion, ultima_ejecucion_id(contenedor, licitacion_id), avisos)


@router.get(
    "/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}",
    summary="Consultar el registro de una ejecución",
    response_model=Ejecucion,
    **_declarar("administracion", {404: respuesta_problema("La licitación no tiene esa ejecución")}),
)
def consultar_ejecucion_de_licitacion(
    licitacion_id: UUID,
    ejecucion_id: UUID,
    _: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Ejecucion:
    """Commit, modelos, prompts, duración, elementos por etapa, tokens y coste de una ejecución de la licitación."""
    registro = consultar_ejecucion(contenedor, licitacion_id, ejecucion_id)
    if registro is None:
        raise ejecucion_no_encontrada()
    return Ejecucion.desde_dominio(registro)
