"""Cola de trabajos sobre la tabla `trabajos` (ADR-008 §3.7).

Solo `reclamar`, `reencolar_vencidos` y `reconciliar_documentos_sin_trabajo` operan sobre todos los propietarios (§3.4):
van marcadas con `@acceso_global`.
"""

import logging
from collections.abc import Callable, Collection, Sequence
from typing import TypeVar
from uuid import UUID

from opentelemetry.context import Context

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import Documento, ResultadoClasificacion
from secopilot.dominio.requisitos import EtapaOmitida, ExtraccionOmitida, ResultadoExtraccion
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
from secopilot.servicios.precedencia import encolar_pendientes, es_vigente
from secopilot.servicios.reconciliacion import encolar_lectura_perdida
from secopilot.servicios.zip import limpiar_expansion

registro = logging.getLogger(__name__)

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
    agotadas: list[Trabajo] = []

    def tras_agotar(trabajo: Trabajo) -> list[NuevoTrabajo]:
        agotadas.append(trabajo)
        return _tras_clasificacion_fallida(contenedor, trabajo)

    vencidos = contenedor.trabajos.reencolar_vencidos(umbrales.latido_vencimiento_s, umbrales.intentos_max, tras_agotar)
    # Ya confirmado: si administración fijó el rol mientras el latido vencía, aquí se ve.
    for ambito_id, owner_id in sorted({(t.ambito_id, t.owner_id) for t in agotadas if t.etapa is Etapa.clasificacion}):
        encolar_pendientes(contenedor, ambito_id, owner_id=OwnerId(owner_id))
    return vencidos


@acceso_global
def reconciliar_documentos_sin_trabajo(contenedor: Contenedor) -> int:
    """Encola lo que un fallo dejó sin pedir y devuelve cuántos trabajos encoló.

    La `lectura` de cada documento sin retirar, de una licitación en borrador o de un repositorio, que no tiene ningún
    trabajo (S2-plan §4.1: fallaron a la vez el encolado y la compensación) y la `extraccion` de los vigentes y
    clasificados que no la tienen (§4.11). Un fallo en uno se registra y no detiene a los demás.
    """
    encolados = 0
    versiones: dict[OwnerId, int] = {}
    for documento in contenedor.trabajos.documentos_sin_trabajo():
        try:
            encolados += encolar_lectura_perdida(contenedor, documento, versiones)
        except Exception:
            registro.exception("no se pudo reconciliar el documento %s", documento.documento_id)
    for licitacion_id, owner_id in contenedor.trabajos.borradores():
        try:
            encolados += encolar_pendientes(contenedor, licitacion_id, owner_id=owner_id)
        except Exception:
            registro.exception("no se pudo reconciliar la licitación %s", licitacion_id)
    return encolados


def _siguiente(
    contenedor: Contenedor, trabajo: Trabajo, etapa: Etapa, unidad_id: UUID, revision: int | None = None
) -> NuevoTrabajo:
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
        revision_unidad=trabajo.revision_unidad if revision is None else revision,
    )


def _tras_clasificacion_fallida(contenedor: Contenedor, trabajo: Trabajo) -> list[NuevoTrabajo]:
    """La `extraccion` que propone una `clasificacion` fallida; nada en las demás etapas."""
    if trabajo.etapa is not Etapa.clasificacion or Etapa.extraccion not in contenedor.etapas.activas():
        return []
    if not es_vigente(contenedor, trabajo.ambito_id, trabajo.unidad_id, owner_id=OwnerId(trabajo.owner_id)):
        return []
    return [_siguiente(contenedor, trabajo, Etapa.extraccion, trabajo.unidad_id)]


def _sin_extraccion_de_no_vigentes(
    contenedor: Contenedor, trabajo: Trabajo, siguiente: Etapa | None, resultado: ResultadoEtapa | None
) -> Etapa | None:
    """`None` en lugar de la `extraccion` de un documento de licitación que no está vigente."""
    if siguiente is not Etapa.extraccion or trabajo.ambito is not Ambito.licitacion:
        return siguiente
    clasificacion = resultado if isinstance(resultado, ResultadoClasificacion) else None
    owner_id = OwnerId(trabajo.owner_id)
    vigente = es_vigente(
        contenedor, trabajo.ambito_id, trabajo.unidad_id, owner_id=owner_id, clasificacion=clasificacion
    )
    return siguiente if vigente else None


_LEIDO = (Etapa.lectura, EstadoTrabajo.hecho)


def _lo_que_falta_a_los_recuperados(
    contenedor: Contenedor, trabajo: Trabajo, recuperados: Sequence[Documento]
) -> list[tuple[Etapa, UUID, int]]:
    """Lo que se omitió mientras el ZIP anterior de esos hijos estuvo retirado; la `extraccion` se pide aparte.

    La `lectura` de los que no la tienen y, de los leídos, la `clasificacion` y las `validacion` que faltan, cada una
    con la revisión de su documento (la de la `validacion`, con la de la extracción que propuso el requisito).
    """
    if not recuperados:
        return []
    owner_id = OwnerId(trabajo.owner_id)
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, trabajo.ambito_id, tipo_propietario=trabajo.tipo_propietario, owner_id=owner_id
    )
    pedidos = {(t.etapa, t.unidad_id, t.revision_unidad) for t in trabajos}
    leidos = {(t.unidad_id, t.revision_unidad) for t in trabajos if (t.etapa, t.estado) == _LEIDO}
    activas = contenedor.etapas.activas()
    faltan = [(Etapa.lectura, d.id, d.revision) for d in recuperados]
    ids = {d.id for d in recuperados if (d.id, d.revision) in leidos}
    if Etapa.clasificacion in activas:
        faltan += [(Etapa.clasificacion, d.id, d.revision) for d in recuperados if d.id in ids]
    if Etapa.validacion in activas:
        requisitos, _ = contenedor.requisitos.listar(
            trabajo.ambito_id, owner_id=owner_id, limite=None, solo_ultima=True
        )
        faltan += [
            (Etapa.validacion, x.requisito.id, x.requisito.revision_extraccion)
            for x in requisitos
            if x.requisito.documento_id in ids and x.requisito.estado_revision is None
        ]
    return [f for f in faltan if f not in pedidos]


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

    Una etapa omitida (su documento no está vigente o se retiró) borra el trabajo y no encadena nada.

    La `extraccion` solo se encola para un documento vigente. Tras cerrar la lectura o la clasificación de uno, se
    encola además la de los que hayan quedado vigentes (`encolar_pendientes`).

    Tras `extraccion` la unidad cambia: se encola una `validacion` por requisito extraído.

    El resultado, el estado y la etapa siguiente van en la misma transacción que comprueba el token (ADR-008 §3.7).
    `perdido` si el trabajo se reencoló mientras tanto: el resultado se descarta entero. `descartado` si la licitación ya
    está publicada (EBI-141): deja el evento `secopilot.escritura_descartada`.
    """
    assert trabajo.token_reclamo is not None  # noqa: S101 - un trabajo reclamado siempre lo trae
    unidades: list[tuple[Etapa, UUID, int | None]] = []  # la revisión `None` es la del trabajo
    if estado is EstadoTrabajo.hecho and not isinstance(resultado, EtapaOmitida):
        if isinstance(resultado, ResultadoExpansion):  # el ZIP no encadena: se lee cada uno de sus archivos
            unidades = [(Etapa.lectura, hijo.documento.id, 1) for hijo in resultado.hijos]
            unidades += _lo_que_falta_a_los_recuperados(contenedor, trabajo, resultado.recuperados)
        else:
            siguiente = etapa_siguiente(trabajo.ambito, trabajo.etapa, contenedor.etapas.activas())
            siguiente = _sin_extraccion_de_no_vigentes(contenedor, trabajo, siguiente, resultado)
            unidades = [(siguiente, trabajo.unidad_id, None)] if siguiente is not None else []
        if isinstance(resultado, ResultadoExtraccion) and Etapa.validacion in contenedor.etapas.activas():
            unidades += [(Etapa.validacion, requisito.id, None) for requisito in resultado.requisitos]
    siguientes = [_siguiente(contenedor, trabajo, *unidad) for unidad in unidades]
    if estado is EstadoTrabajo.fallido:
        siguientes = _tras_clasificacion_fallida(contenedor, trabajo)
    try:
        cierre = contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, estado, causa, siguientes, resultado)
    finally:
        if isinstance(resultado, ResultadoExpansion):
            limpiar_expansion(contenedor, resultado)  # lo subido que no quedó escrito
    if cierre is Cierre.descartado:
        _avisar_descarte(contenedor, trabajo)
    if cierre is Cierre.escrito and trabajo.ambito is Ambito.licitacion:
        omitida = isinstance(resultado, EtapaOmitida) and estado is EstadoTrabajo.hecho
        if omitida:
            _avisar_omision(contenedor, trabajo, resultado)
        # También tras una omisión: el documento pudo recuperar la vigencia mientras el trabajo estaba en curso.
        terminado = estado is not EstadoTrabajo.pendiente
        if omitida or (terminado and trabajo.etapa in (Etapa.lectura, Etapa.clasificacion)):
            encolar_pendientes(contenedor, trabajo.ambito_id, owner_id=OwnerId(trabajo.owner_id))
    return cierre


def _evento(contenedor: Contenedor, trabajo: Trabajo, nombre: str, evento: str, causa: str) -> None:
    """El span del trabajo ya terminó al cerrar: el evento va en uno propio, sin texto (ADR-009 §3.2)."""
    atributos = {
        "session.id": str(trabajo.ambito_id),
        "secopilot.licitacion.id": str(trabajo.ambito_id),
        "secopilot.trabajo.id": str(trabajo.id),
        "secopilot.trabajo.etapa": trabajo.etapa.value,
    }
    with contenedor.tracer.start_as_current_span(nombre, context=Context(), attributes=atributos) as span:
        span.add_event(evento, {"secopilot.causa": causa})


def _avisar_descarte(contenedor: Contenedor, trabajo: Trabajo) -> None:
    _evento(contenedor, trabajo, "cierre descartado", "secopilot.escritura_descartada", "licitacion_publicada")


def _avisar_omision(contenedor: Contenedor, trabajo: Trabajo, resultado: ResultadoEtapa | None) -> None:
    if isinstance(resultado, ExtraccionOmitida):
        _evento(contenedor, trabajo, "extraccion omitida", "secopilot.extraccion_omitida", "documento_no_vigente")
    else:
        _evento(contenedor, trabajo, "etapa omitida", "secopilot.etapa_omitida", "documento_retirado")
