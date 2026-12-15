"""Dependencias de sesión, perfil y CSRF (ADR-008 §3.4 y §3.8).

Orden de las comprobaciones: primero la sesión (401), después el CSRF (403 `csrf`) y por último el perfil (403).
"""

from collections.abc import Callable
from typing import Any

from fastapi import Depends, Request

from secopilot.api.errores import csrf, no_autenticado, perfil_no_autorizado
from secopilot.contrato.problema import Problema
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.sesiones import SesionActual

COOKIE = "secopilot_sesion"
CABECERA_CSRF = "X-Requested-With"
VALOR_CSRF = "secopilot-web"


def contenedor_actual(request: Request) -> Contenedor:
    """El `Contenedor` con el que se creó la aplicación."""
    contenedor: Contenedor = request.app.state.contenedor
    return contenedor


def exigir_csrf(request: Request) -> None:
    """403 `csrf` si una operación que no es `GET` no trae `X-Requested-With: secopilot-web`."""
    if request.method != "GET" and request.headers.get(CABECERA_CSRF) != VALOR_CSRF:
        raise csrf()


def sesion_actual(request: Request, contenedor: Contenedor = Depends(contenedor_actual)) -> SesionActual:  # noqa: B008
    """La sesión de la cookie; 401 si no hay, está cerrada o venció. Después comprueba el CSRF."""
    sesion = contenedor.sesiones.resolver(request.cookies.get(COOKIE))
    if sesion is None:
        raise no_autenticado()
    exigir_csrf(request)
    return sesion


def exigir_perfil(perfil: Perfil) -> Callable[..., SesionActual]:
    """Dependencia que deja pasar solo una sesión de ese perfil (403 `perfil-no-autorizado` si no)."""

    def dependencia(sesion: SesionActual = Depends(sesion_actual)) -> SesionActual:  # noqa: B008
        if sesion.cuenta.perfil is not perfil:
            raise perfil_no_autorizado()
        return sesion

    return dependencia


_exigir_administracion = exigir_perfil(Perfil.ADMINISTRACION)
_exigir_empresa = exigir_perfil(Perfil.EMPRESA)


def administracion_actual(_: SesionActual = Depends(_exigir_administracion)) -> OwnerId:  # noqa: B008
    """`OWNER_ADMINISTRACION` si la sesión es de administración."""
    return OWNER_ADMINISTRACION


def empresa_actual(sesion: SesionActual = Depends(_exigir_empresa)) -> OwnerId:  # noqa: B008
    """El `OwnerId` de la empresa de la sesión; nunca viaja en la ruta."""
    assert sesion.cuenta.empresa_id is not None  # noqa: S101 - lo garantiza la restricción de la tabla
    return OwnerId(sesion.cuenta.empresa_id)


def respuesta_problema(descripcion: str) -> dict[str, Any]:
    """Una respuesta de error del OpenAPI con el modelo `Problema` (`registrar_errores` la pasa a `problem+json`)."""
    return {"model": Problema, "description": descripcion}


RESPUESTAS_PROBLEMA: dict[int | str, dict[str, Any]] = {
    401: respuesta_problema("Sin sesión, o sesión cerrada o vencida"),
    403: respuesta_problema("Perfil no autorizado o falta la cabecera CSRF"),
}


def declarar(perfil: str) -> dict[str, Any]:
    """Argumentos de ruta que declaran `x-perfil` y, si el perfil no es `publico`, las respuestas 401 y 403."""
    respuestas = {} if perfil == "publico" else RESPUESTAS_PROBLEMA
    return {"openapi_extra": {"x-perfil": perfil}, "responses": respuestas}
