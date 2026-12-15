"""Iniciar, consultar y cerrar la sesión (ADR-008 §3.8)."""

from fastapi import APIRouter, Depends, Response

from secopilot.api.dependencias import (
    COOKIE,
    contenedor_actual,
    declarar,
    exigir_csrf,
    respuesta_problema,
    sesion_actual,
)
from secopilot.api.errores import credenciales_invalidas
from secopilot.contrato.sesion import CredencialesSesion, Cuenta
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.sesiones import SesionActual

router = APIRouter()


@router.post(
    "/sesion",
    summary="Iniciar sesión",
    dependencies=[Depends(exigir_csrf)],
    openapi_extra={"x-perfil": "publico"},
    responses={
        401: respuesta_problema("Credenciales inválidas"),
        403: respuesta_problema("Falta la cabecera CSRF"),
    },
)
def iniciar(
    credenciales: CredencialesSesion,
    response: Response,
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Cuenta:
    """Con credenciales válidas deja la cookie `secopilot_sesion` y devuelve la cuenta. Si no, 401 sin decir qué falló."""
    resultado = contenedor.sesiones.iniciar(credenciales.usuario, credenciales.clave)
    if resultado is None:
        raise credenciales_invalidas()
    token, cuenta = resultado
    response.set_cookie(
        COOKIE, token, max_age=contenedor.sesiones.maxima_s, httponly=True, samesite="strict", path="/api"
    )
    return cuenta


@router.get("/sesion", summary="Cuenta de la sesión", **declarar("cualquiera"))
def consultar(sesion: SesionActual = Depends(sesion_actual)) -> Cuenta:  # noqa: B008
    """Usuario, perfil y, en una empresa, su identificador."""
    return sesion.cuenta


@router.delete("/sesion", summary="Cerrar sesión", status_code=204, **declarar("cualquiera"))
def cerrar(
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Response:
    """Marca la sesión como cerrada y borra la cookie."""
    contenedor.sesiones.cerrar(sesion.token_hash)
    respuesta = Response(status_code=204)
    respuesta.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")
    return respuesta
