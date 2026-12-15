"""Apertura, cierre y lectura de ejecuciones (ADR-008 §3.12).

La cola abre la ejecución al encolar el primer trabajo de `(ámbito, version_ambito)` y la cierra cuando ya no queda ninguno
`pendiente` ni `en_curso`.
"""

from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import (
    NuevaEjecucion,
    RegistroEjecucion,
    componer_registro,
    ejecucion_terminada,
    propietario_de_ejecucion,
    resumir_etapas,
)
from secopilot.dominio.trabajos import Ambito, NuevoTrabajo, TipoPropietario, Trabajo, hora_utc_sin_zona
from secopilot.servicios.contenedor import Contenedor


def abrir_ejecucion(contenedor: Contenedor, trabajo: NuevoTrabajo | Trabajo) -> UUID:
    """Abre la ejecución del ámbito y la versión del trabajo, o devuelve la que ya hay. Idempotente."""
    return contenedor.ejecuciones.abrir(
        NuevaEjecucion(
            tipo_propietario=trabajo.tipo_propietario,
            owner_id=propietario_de_ejecucion(trabajo.tipo_propietario, OwnerId(trabajo.owner_id)),
            ambito=trabajo.ambito,
            ambito_id=trabajo.ambito_id,
            version_ambito=trabajo.version_ambito,
            commit=contenedor.commit,
            hash_prompts=contenedor.huella_prompts,
            hash_umbrales=contenedor.huella_umbrales,
            hash_precios=contenedor.huella_precios,
            iniciada_en=contenedor.reloj(),
        )
    )


def actualizar_ejecucion(contenedor: Contenedor, trabajo: Trabajo) -> None:
    """Tras cerrar un trabajo: guarda el resumen por etapa y, si ya no queda nada en marcha, la hora de término."""
    ejecucion_id = abrir_ejecucion(contenedor, trabajo)
    trabajos = [
        t
        for t in contenedor.trabajos.listar_ambito(
            trabajo.ambito,
            trabajo.ambito_id,
            tipo_propietario=trabajo.tipo_propietario,
            owner_id=OwnerId(trabajo.owner_id),
        )
        if t.version_ambito == trabajo.version_ambito
    ]
    termino = hora_utc_sin_zona(contenedor.reloj()) if ejecucion_terminada(trabajos) else None
    contenedor.ejecuciones.actualizar_resumen(ejecucion_id, resumir_etapas(trabajos), termino)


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
    """El registro de la ejecución, o `None` si no existe o no es de esa licitación."""
    tipo = TipoPropietario.administracion
    ejecucion = contenedor.ejecuciones.obtener(ejecucion_id, tipo_propietario=tipo, owner_id=OWNER_ADMINISTRACION)
    if ejecucion is None or (ejecucion.ambito, ejecucion.ambito_id) != (Ambito.licitacion, licitacion_id):
        return None
    llamadas = contenedor.ejecuciones.listar_llamadas(
        ejecucion_id, tipo_propietario=tipo, owner_id=OWNER_ADMINISTRACION
    )
    return componer_registro(ejecucion, llamadas)
