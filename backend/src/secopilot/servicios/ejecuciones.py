"""Apertura y lectura de ejecuciones (ADR-008 §3.12).

La cola abre la ejecución al encolar el primer trabajo de `(ámbito, version_ambito)`. El worker solo la busca. Las
etapas, el término y la duración no se escriben al cerrar un trabajo: `consultar_ejecucion` los calcula al leer desde
los trabajos de la versión, así que dos cierres a la vez, un reencolado por latido o un error tras cerrar no pueden
dejarlos viejos.
"""

from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import NuevaEjecucion, RegistroEjecucion, componer_registro, propietario_de_ejecucion
from secopilot.dominio.trabajos import Ambito, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.servicios.contenedor import Contenedor

# Los umbrales que gobiernan cómo corre una ejecución; se guardan al abrirla (ADR-008 §3.12: «los parámetros»).
UMBRALES_DE_EJECUCION = frozenset(
    {
        "TRABAJOS_CONCURRENTES",
        "MODELO_CONCURRENCIA_MAX",
        "intentos_max",
        "modelo_timeout_s",
        "latido_intervalo_s",
        "latido_vencimiento_s",
        "calidad_lectura_umbral",
    }
)


def _propietario(trabajo: NuevoTrabajo | Trabajo) -> OwnerId:
    return propietario_de_ejecucion(trabajo.tipo_propietario, OwnerId(trabajo.owner_id))


def abrir_ejecucion(contenedor: Contenedor, trabajo: NuevoTrabajo | Trabajo) -> UUID:
    """Abre la ejecución del ámbito y la versión del trabajo, o devuelve la que ya hay. Idempotente.

    La fecha de los precios sale de `contenedor.cliente_modelo` y se fija aquí, una sola vez. Lanza `EjecucionAjena` si
    la que ya existe es de otro propietario.
    """
    return contenedor.ejecuciones.abrir(
        NuevaEjecucion(
            tipo_propietario=trabajo.tipo_propietario,
            owner_id=_propietario(trabajo),
            ambito=trabajo.ambito,
            ambito_id=trabajo.ambito_id,
            version_ambito=trabajo.version_ambito,
            commit=contenedor.commit,
            hash_prompts=contenedor.huella_prompts,
            hash_umbrales=contenedor.huella_umbrales,
            hash_precios=contenedor.huella_precios,
            iniciada_en=contenedor.reloj(),
            precios_fecha=getattr(contenedor.cliente_modelo, "precios_fecha", None),
            parametros={"umbrales": contenedor.umbrales.model_dump(include=set(UMBRALES_DE_EJECUCION))},
        )
    )


def ejecucion_del_trabajo(contenedor: Contenedor, trabajo: Trabajo) -> UUID:
    """La ejecución del trabajo: la que abrió la cola al encolar. Solo si falta (trabajo encolado por otro camino) la abre."""
    existente = contenedor.ejecuciones.buscar(
        trabajo.ambito,
        trabajo.ambito_id,
        trabajo.version_ambito,
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=_propietario(trabajo),
    )
    return existente.id if existente is not None else abrir_ejecucion(contenedor, trabajo)


def ultima_ejecucion_id(contenedor: Contenedor, licitacion_id: UUID) -> UUID | None:
    """El identificador de la ejecución más reciente de la licitación, o `None`."""
    ejecucion = contenedor.ejecuciones.ultima(
        Ambito.licitacion,
        licitacion_id,
        tipo_propietario=TipoPropietario.administracion,
        owner_id=OWNER_ADMINISTRACION,
    )
    return ejecucion.id if ejecucion is not None else None


def consultar_ejecucion(contenedor: Contenedor, licitacion_id: UUID, ejecucion_id: UUID) -> RegistroEjecucion | None:
    """El registro de la ejecución, o `None` si no existe o no es de esa licitación.

    Etapas, término y duración salen de los trabajos de esa versión del ámbito, leídos en este momento.
    """
    tipo = TipoPropietario.administracion
    ejecucion = contenedor.ejecuciones.obtener(ejecucion_id, tipo_propietario=tipo, owner_id=OWNER_ADMINISTRACION)
    if ejecucion is None or (ejecucion.ambito, ejecucion.ambito_id) != (Ambito.licitacion, licitacion_id):
        return None
    llamadas = contenedor.ejecuciones.listar_llamadas(
        ejecucion_id, tipo_propietario=tipo, owner_id=OWNER_ADMINISTRACION
    )
    trabajos = contenedor.trabajos.listar_version(
        ejecucion.ambito, ejecucion.ambito_id, ejecucion.version_ambito, tipo_propietario=ejecucion.tipo_propietario
    )
    validados = [t.unidad_id for t in trabajos if t.etapa is Etapa.validacion]
    por_estado = contenedor.requisitos.recuento_validacion(
        validados, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION
    )
    tiempos = contenedor.bloques.tiempos_ocr(
        [t.unidad_id for t in trabajos if t.etapa is Etapa.lectura],
        ambito_id=licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
    )
    return componer_registro(ejecucion, llamadas, trabajos, por_estado, tiempos_ocr=tiempos)
