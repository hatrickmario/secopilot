"""Borrador de licitación desde SECOP II (FR-01, FR-28)."""

from typing import Any
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.licitaciones import (
    EstadoLicitacion,
    FichaSecop,
    Licitacion,
    LicitacionExistente,
    codigo_valido,
    en_utc,
    ficha_desde_fila,
    filas_del_codigo,
    normalizar_codigo,
    url_de_fila,
)
from secopilot.persistencia.secop import FuenteNoDisponible
from secopilot.servicios.contenedor import Contenedor


class LicitacionInexistente(Exception):
    """La licitación no existe, o no es de quien la pide."""


class LicitacionPublicada(Exception):
    """La licitación ya está publicada: es de solo lectura."""


class ProcesoNoEncontrado(Exception):
    """La fuente no tiene filas para el código."""


class FuenteSecopNoDisponible(Exception):
    """La fuente de SECOP II no respondió a tiempo."""


class FichaNoCoincide(Exception):
    """La fuente no devuelve ninguna ficha de ese código con esa URL."""


def _filas(contenedor: Contenedor, codigo: str) -> list[dict[str, Any]]:
    try:
        return filas_del_codigo(contenedor.cliente_secop.buscar(codigo), codigo)
    except FuenteNoDisponible:
        raise FuenteSecopNoDisponible from None


def consultar_fichas(contenedor: Contenedor, codigo: str) -> list[FichaSecop]:
    """Las fichas que la fuente devuelve para el código exacto, en su orden. No crea nada."""
    codigo = normalizar_codigo(codigo)
    filas = _filas(contenedor, codigo) if codigo_valido(codigo) else []
    if not filas:
        raise ProcesoNoEncontrado(codigo)
    return [ficha_desde_fila(codigo, fila) for fila in filas]


def crear_borrador(
    contenedor: Contenedor, codigo: str, url_proceso: str, *, owner_id: OwnerId
) -> tuple[Licitacion, bool]:
    """Crea la licitación `borrador` de `owner_id` con el código normalizado y la ficha cuya URL es `url_proceso`.

    El servidor vuelve a consultar la fuente y no se fía de lo que traiga el cliente. Si el código ya tiene licitación
    devuelve la existente, sin consultar ni crear nada. El `bool` dice si se creó.
    """
    codigo = normalizar_codigo(codigo)
    existente = contenedor.licitaciones.obtener_por_codigo(codigo, owner_id=owner_id)
    if existente is not None:
        return existente, False
    fila = (
        next((f for f in _filas(contenedor, codigo) if url_de_fila(f) == url_proceso), None)
        if codigo_valido(codigo)
        else None
    )
    if fila is None:
        raise FichaNoCoincide(codigo)
    licitacion = Licitacion(
        id=uuid4(),
        codigo=codigo,
        estado=EstadoLicitacion.borrador,
        ficha=ficha_desde_fila(codigo, fila),
        creada_en=en_utc(contenedor.reloj()),
        publicada_en=None,
    )
    try:
        contenedor.licitaciones.crear(licitacion, owner_id=owner_id)
    except LicitacionExistente:  # otra petición la creó entre la consulta y la inserción
        existente = contenedor.licitaciones.obtener_por_codigo(codigo, owner_id=owner_id)
        assert existente is not None  # noqa: S101 - la excepción garantiza que existe
        return existente, False
    return licitacion, True


def exigir_borrador(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId) -> Licitacion:
    """La licitación, si se puede modificar. `LicitacionInexistente` o `LicitacionPublicada` si no."""
    licitacion = contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id)
    if licitacion is None:
        raise LicitacionInexistente(licitacion_id)
    if licitacion.estado is EstadoLicitacion.publicada:
        raise LicitacionPublicada(licitacion_id)
    return licitacion


def listar_licitaciones(contenedor: Contenedor, perfil: Perfil) -> list[Licitacion]:
    """Administración ve borradores y publicadas; una empresa, solo las publicadas (`CatalogoPublicado`)."""
    if perfil is Perfil.ADMINISTRACION:
        return contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION)
    return contenedor.catalogo.listar()


def obtener_licitacion(contenedor: Contenedor, perfil: Perfil, licitacion_id: UUID) -> Licitacion | None:
    """La licitación, o `None`: para una empresa, un borrador no existe."""
    if perfil is Perfil.ADMINISTRACION:
        return contenedor.licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    return contenedor.catalogo.obtener(licitacion_id)
