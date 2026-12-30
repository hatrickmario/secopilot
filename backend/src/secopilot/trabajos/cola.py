"""Cola de trabajos sobre la tabla `trabajos` (ADR-008 §3.7).

Solo `reclamar` y `reencolar_vencidos` operan sobre todos los propietarios (§3.4): van marcadas con `@acceso_global`.
"""

from collections.abc import Callable, Collection
from typing import TypeVar
from uuid import UUID

from opentelemetry.context import Context

from secopilot.dominio.requisitos import ResultadoExtraccion
from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import (
    Ambito,
    Cierre,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    etapa_siguiente,
)
from secopilot.dominio.zip import ResultadoExpansion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import abrir_ejecucion
from secopilot.servicios.zip import limpiar_expansion

F = TypeVar("F", bound=Callable[..., object])

# Lista cerrada: una prueba de arquitectura comprueba que no hay otras.
ACCESO_GLOBAL: set[str] = set()


def acceso_global[F: Callable[..., object]](funcion: F) -> F:
    """Marca una función que opera sobre los trabajos de todos los propietarios."""
    ACCESO_GLOBAL.add(f"{funcion.__module__}.{funcion.__qualname__}")
    vars(funcion)["acceso_global"] = True  # la prueba de arquitectura la busca en todos los módulos
    return funcion


def encolar(
    contenedor: Contenedor,
    *,
    tipo_propietario: TipoPropietario | str,
    owner_id: UUID,
    ambito: Ambito,
    ambito_id: UUID,
    etapa: Etapa | str,
    unidad_id: UUID,
    version_prompt: str = "-",
    version_ambito: int = 1,
    traceparent: str | None = None,
) -> UUID:
    """Encola un trabajo; encolar dos veces lo mismo devuelve el mismo identificador."""
    nuevo = NuevoTrabajo(
        tipo_propietario=TipoPropietario(tipo_propietario),
        owner_id=owner_id,
        ambito=ambito,
        ambito_id=ambito_id,
        etapa=Etapa(etapa),
        unidad_id=unidad_id,
        version_prompt=version_prompt,
        version_ambito=version_ambito,
        traceparent=traceparent,
    )
    abrir_ejecucion(
        contenedor, nuevo
    )  # idempotente: solo el primer trabajo de la versión la abre; antes, por si es ajena
    return contenedor.trabajos.encolar(nuevo)


@acceso_global
def reclamar(contenedor: Contenedor, etapas: Collection[Etapa]) -> Trabajo | None:
    """Toma el siguiente trabajo pendiente de esas etapas, de cualquier propietario."""
    return contenedor.trabajos.reclamar(etapas)


@acceso_global
def reencolar_vencidos(contenedor: Contenedor) -> int:
    """Devuelve a `pendiente` los trabajos `en_curso` cuyo latido venció; cuenta como intento.

    Una `clasificacion` sin intentos propone su `extraccion`, como al cerrarla `fallido`.
    """
    umbrales = contenedor.umbrales
    return contenedor.trabajos.reencolar_vencidos(
        umbrales.latido_vencimiento_s,
        umbrales.intentos_max,
        lambda trabajo: _tras_clasificacion_fallida(contenedor, trabajo),
    )


def _siguiente(contenedor: Contenedor, trabajo: Trabajo, etapa: Etapa, unidad_id: UUID) -> NuevoTrabajo:
    return NuevoTrabajo(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=trabajo.owner_id,
        ambito=trabajo.ambito,
        ambito_id=trabajo.ambito_id,
        etapa=etapa,
        unidad_id=unidad_id,
        version_prompt=contenedor.etapas.version_prompt(etapa),  # la de su etapa, no la del anterior
        version_ambito=trabajo.version_ambito,
        traceparent=trabajo.traceparent,
    )


def _tras_clasificacion_fallida(contenedor: Contenedor, trabajo: Trabajo) -> list[NuevoTrabajo]:
    """La `extraccion` que propone una `clasificacion` fallida; nada en las demás etapas."""
    if trabajo.etapa is not Etapa.clasificacion or Etapa.extraccion not in contenedor.etapas.activas():
        return []
    return [_siguiente(contenedor, trabajo, Etapa.extraccion, trabajo.unidad_id)]


def cerrar(
    contenedor: Contenedor,
    trabajo: Trabajo,
    estado: EstadoTrabajo,
    causa: str | None = None,
    resultado: ResultadoEtapa | None = None,
) -> Cierre:
    """Cierra con el `token_reclamo` del trabajo. Si queda `hecho`, escribe su `resultado` y encola la etapa siguiente.

    Tras expandir un ZIP se encola la `lectura` de cada uno de sus archivos, y nada más para el ZIP. Lo que se subió
    y no quedó escrito (licitación publicada, ZIP retirado, duplicado o cierre fallido) se borra.

    Si la `clasificacion` falla, se propone además la `extraccion`: el almacén la encola solo si el usuario ya fijó el
    rol del documento.

    Tras `extraccion` la unidad cambia: se encola una `validacion` por requisito extraído.

    El resultado, el estado y la etapa siguiente van en la misma transacción que comprueba el token (ADR-008 §3.7).
    `perdido` si el trabajo se reencoló mientras tanto: el resultado se descarta entero. `descartado` si la licitación ya
    está publicada (EBI-141): deja el evento `secopilot.escritura_descartada`.
    """
    assert trabajo.token_reclamo is not None  # noqa: S101 - un trabajo reclamado siempre lo trae
    unidades: list[tuple[Etapa, UUID]] = []
    if estado is EstadoTrabajo.hecho:
        if isinstance(resultado, ResultadoExpansion):  # el ZIP no encadena: se lee cada uno de sus archivos
            unidades = [(Etapa.lectura, hijo.documento.id) for hijo in resultado.hijos]
        else:
            siguiente = etapa_siguiente(trabajo.ambito, trabajo.etapa, contenedor.etapas.activas())
            unidades = [(siguiente, trabajo.unidad_id)] if siguiente is not None else []
        if isinstance(resultado, ResultadoExtraccion) and Etapa.validacion in contenedor.etapas.activas():
            unidades += [(Etapa.validacion, requisito.id) for requisito in resultado.requisitos]
    siguientes = [_siguiente(contenedor, trabajo, etapa, unidad_id) for etapa, unidad_id in unidades]
    if estado is EstadoTrabajo.fallido:
        siguientes = _tras_clasificacion_fallida(contenedor, trabajo)
    try:
        cierre = contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, estado, causa, siguientes, resultado)
    finally:
        if isinstance(resultado, ResultadoExpansion):
            limpiar_expansion(contenedor, resultado)  # lo subido que no quedó escrito
    if cierre is Cierre.descartado:
        _avisar_descarte(contenedor, trabajo)
    return cierre


def _avisar_descarte(contenedor: Contenedor, trabajo: Trabajo) -> None:
    """El span del trabajo ya terminó al cerrar: el evento va en uno propio, sin texto (ADR-009 §3.2)."""
    atributos = {
        "session.id": str(trabajo.ambito_id),
        "secopilot.licitacion.id": str(trabajo.ambito_id),
        "secopilot.trabajo.id": str(trabajo.id),
        "secopilot.trabajo.etapa": trabajo.etapa.value,
    }
    with contenedor.tracer.start_as_current_span("cierre descartado", context=Context(), attributes=atributos) as span:
        span.add_event("secopilot.escritura_descartada", {"secopilot.causa": "licitacion_publicada"})
