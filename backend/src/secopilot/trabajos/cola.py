"""Cola de trabajos sobre la tabla `trabajos` (ADR-008 §3.7).

Solo `reclamar` y `reencolar_vencidos` operan sobre todos los propietarios (§3.4): van marcadas con `@acceso_global`.
"""

from collections.abc import Callable, Collection
from typing import TypeVar
from uuid import UUID

from secopilot.dominio.bloques import ResultadoLectura
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    etapa_siguiente,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import abrir_ejecucion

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
    """Devuelve a `pendiente` los trabajos `en_curso` cuyo latido venció; cuenta como intento."""
    umbrales = contenedor.umbrales
    return contenedor.trabajos.reencolar_vencidos(umbrales.latido_vencimiento_s, umbrales.intentos_max)


def cerrar(
    contenedor: Contenedor,
    trabajo: Trabajo,
    estado: EstadoTrabajo,
    causa: str | None = None,
    resultado: ResultadoLectura | None = None,
) -> bool:
    """Cierra con el `token_reclamo` del trabajo. Si queda `hecho`, escribe su `resultado` y encola la etapa siguiente.

    El resultado, el estado y la etapa siguiente van en la misma transacción que comprueba el token (ADR-008 §3.7).
    `False` si el trabajo se reencoló mientras tanto: el resultado se descarta entero.
    """
    assert trabajo.token_reclamo is not None  # noqa: S101 - un trabajo reclamado siempre lo trae
    siguientes: list[NuevoTrabajo] = []
    if estado is EstadoTrabajo.hecho:
        siguiente = etapa_siguiente(trabajo.ambito, trabajo.etapa, contenedor.etapas.activas())
        if siguiente is not None:
            siguientes.append(
                NuevoTrabajo(
                    tipo_propietario=trabajo.tipo_propietario,
                    owner_id=trabajo.owner_id,
                    ambito=trabajo.ambito,
                    ambito_id=trabajo.ambito_id,
                    etapa=siguiente,
                    unidad_id=trabajo.unidad_id,
                    # Sin `version_prompt`: la del trabajo anterior es la de su etapa, no la de la siguiente. Hasta que
                    # `registrar_etapa` declare el prompt de cada etapa (S1-12b), vale el valor neutro `"-"`.
                    version_ambito=trabajo.version_ambito,
                    traceparent=trabajo.traceparent,
                )
            )
    return contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, estado, causa, siguientes, resultado)
