"""Precedencia entre los documentos de una licitación y avisos de su borrador (FR-06, EBI-79).

La vigencia no se guarda: cada lectura la calcula sobre los documentos actuales con `dominio.precedencia`. La extracción
solo se pide para los documentos vigentes.
"""

from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

import yaml

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    Documento,
    ResultadoClasificacion,
    TipoContenido,
    Vigencia,
    efectivo,
)
from secopilot.dominio.licitaciones import EstadoLicitacion, LicitacionPublicada
from secopilot.dominio.precedencia import Aviso, DocumentoPrecedencia, ReglaAviso, avisos, calcular_vigencia
from secopilot.dominio.publicacion import sin_extraccion_pedida
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
)

if TYPE_CHECKING:  # el contenedor registra las etapas que usan este módulo: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor

RUTA_REGLAS = Path("reglas") / "avisos.yaml"


def cargar_reglas(directorio_prompts: Path) -> list[ReglaAviso]:
    """Las reglas de `reglas/avisos.yaml`, en su orden."""
    contenido = yaml.safe_load((directorio_prompts / RUTA_REGLAS).read_text(encoding="utf-8"))
    return [ReglaAviso(r["codigo"], r["texto"], tuple(r["terminos"])) for r in contenido["avisos"]]


def _a_precedencia(documento: Documento) -> DocumentoPrecedencia:
    clasificacion = documento.clasificacion
    return DocumentoPrecedencia(
        id=documento.id,
        rol=efectivo(clasificacion.rol_sistema, clasificacion.rol_usuario),
        version=efectivo(clasificacion.version_sistema, clasificacion.version_usuario),
        vigencia_usuario=clasificacion.vigencia_usuario,
        retirado=documento.retirado_en is not None,
    )


def _documentos(contenedor: "Contenedor", licitacion_id: UUID, owner_id: OwnerId) -> list[Documento]:
    """Los documentos que tienen vigencia: un ZIP es solo un contenedor y cuentan sus hijos."""
    return [
        d
        for d in contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
        if d.tipo_contenido is not TipoContenido.zip
    ]


def vigencias(contenedor: "Contenedor", licitacion_id: UUID, *, owner_id: OwnerId) -> dict[UUID, Vigencia]:
    """La vigencia efectiva de cada documento de la licitación; los ZIP no aparecen."""
    return calcular_vigencia([_a_precedencia(d) for d in _documentos(contenedor, licitacion_id, owner_id)])


def vigencias_del_sistema(documentos: Sequence[Documento]) -> dict[UUID, Vigencia]:
    """La vigencia calculada de cada documento, sin la corrección de administración."""
    return calcular_vigencia(
        [
            replace(_a_precedencia(d), vigencia_usuario=None)
            for d in documentos
            if d.tipo_contenido is not TipoContenido.zip
        ]
    )


def documentos_no_vigentes(contenedor: "Contenedor", licitacion_id: UUID, *, owner_id: OwnerId) -> set[UUID]:
    """Los que no cuentan: los de vigencia distinta de `vigente` y los ZIP retirados."""
    calculadas = vigencias(contenedor, licitacion_id, owner_id=owner_id)
    zips_retirados = {
        d.id
        for d in contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
        if d.tipo_contenido is TipoContenido.zip and d.retirado_en is not None
    }
    return zips_retirados | {documento_id for documento_id, v in calculadas.items() if v is not Vigencia.vigente}


def esta_retirado(contenedor: "Contenedor", licitacion_id: UUID, documento_id: UUID, *, owner_id: OwnerId) -> bool:
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    return documento is not None and documento.retirado_en is not None


def es_vigente(
    contenedor: "Contenedor",
    licitacion_id: UUID,
    documento_id: UUID,
    *,
    owner_id: OwnerId,
    clasificacion: ResultadoClasificacion | None = None,
) -> bool:
    """Si el documento está vigente; uno que ya no existe cuenta como vigente y lo resuelve su etapa.

    `clasificacion` es la que se va a escribir: la vigencia se calcula como si ya estuviera guardada.
    """
    documentos = _documentos(contenedor, licitacion_id, owner_id)
    if clasificacion is not None:
        documentos = [
            replace(
                d,
                clasificacion=replace(
                    d.clasificacion, rol_sistema=clasificacion.rol, version_sistema=clasificacion.version
                ),
            )
            if d.id == clasificacion.documento_id
            else d
            for d in documentos
        ]
    calculadas = calcular_vigencia([_a_precedencia(d) for d in documentos])
    return calculadas.get(documento_id, Vigencia.vigente) is Vigencia.vigente


def avisos_del_borrador(contenedor: "Contenedor", licitacion_id: UUID, *, owner_id: OwnerId) -> list[Aviso]:
    documentos = sorted(_documentos(contenedor, licitacion_id, owner_id), key=lambda d: (d.nombre, d.id))
    precedencia = [_a_precedencia(d) for d in documentos]
    calculadas = calcular_vigencia(precedencia)
    propuestas: dict[UUID, int] = {}
    if any(v is not Vigencia.vigente for v in calculadas.values()):
        requisitos, _ = contenedor.requisitos.listar(licitacion_id, owner_id=owner_id, limite=None)
        for x in requisitos:
            propuestas[x.requisito.documento_id] = propuestas.get(x.requisito.documento_id, 0) + 1
    return avisos(
        precedencia,
        calculadas,
        {d.id: d.codigos_aviso for d in documentos},
        {d: n for d, n in propuestas.items() if calculadas.get(d) is not Vigencia.vigente},
        cargar_reglas(contenedor.directorio_prompts),
    )


def lista_para_extraer(documento: Documento, propios: Collection[Trabajo]) -> bool:
    """Leído y no `sin_clasificar`: con clasificación encolada, ya terminada o fallida con rol del usuario.

    Todo ello en su revisión actual: la de `documento.revision`.
    """
    propios = [t for t in propios if t.revision_unidad == documento.revision]
    if not any((t.etapa, t.estado) == (Etapa.lectura, EstadoTrabajo.hecho) for t in propios):
        return False
    estados = {t.estado for t in propios if t.etapa is Etapa.clasificacion}
    if not estados or EstadoTrabajo.hecho in estados:  # sin trabajo: la etapa no está activa
        return True
    return EstadoTrabajo.fallido in estados and documento.clasificacion.rol_usuario is not None


def encolar_pendientes(contenedor: "Contenedor", licitacion_id: UUID, *, owner_id: OwnerId) -> int:
    """Encola la `extraccion` de los documentos vigentes que la necesitan y devuelve cuántas.

    La necesita el leído y no `sin_clasificar` sin trabajo de `extraccion` de su revisión en la versión vigente de la
    licitación; una
    `fallido` no se reabre aunque cambie la versión del prompt. Repetirlo no la duplica. En una licitación publicada o inexistente no encola nada.
    """
    # importación local: esos módulos importan el contenedor
    from secopilot.servicios.borrador import escribir_en_borrador
    from secopilot.servicios.ejecuciones import abrir_ejecucion
    from secopilot.servicios.licitaciones import LicitacionInexistente

    licitacion = contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id)
    if licitacion is None or licitacion.estado is EstadoLicitacion.publicada:
        return 0
    if Etapa.extraccion not in contenedor.etapas.activas():
        return 0
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    calculadas = vigencias(contenedor, licitacion_id, owner_id=owner_id)
    documentos = {d.id: d for d in _documentos(contenedor, licitacion_id, owner_id)}
    propios = {
        d.id: [t for t in trabajos if (t.unidad_id, t.revision_unidad) == (d.id, d.revision)]
        for d in documentos.values()
        if calculadas.get(d.id) is Vigencia.vigente
        and lista_para_extraer(d, [t for t in trabajos if t.unidad_id == d.id])
    }
    sin_pedir = sin_extraccion_pedida(
        propios,
        [t for suyos in propios.values() for t in suyos if t.version_ambito == licitacion.version_extraccion],
    )
    nuevos = [
        NuevoTrabajo(
            tipo_propietario=TipoPropietario.administracion,
            owner_id=owner_id,
            ambito=Ambito.licitacion,
            ambito_id=licitacion_id,
            etapa=Etapa.extraccion,
            unidad_id=documento_id,
            version_prompt=contenedor.etapas.version_prompt(Etapa.extraccion),
            version_ambito=licitacion.version_extraccion,
            traceparent=next((t.traceparent for t in suyos if t.etapa is Etapa.lectura), None),
            revision_unidad=documentos[documento_id].revision,
        )
        for documento_id, suyos in propios.items()
        if documento_id in sin_pedir
    ]
    if not nuevos:
        return 0

    def encolar() -> None:
        for nuevo in nuevos:
            abrir_ejecucion(contenedor, nuevo)
            contenedor.trabajos.encolar(nuevo)

    try:
        escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=owner_id,
            orden="escribir_antes",
            escribir=encolar,
            deshacer=lambda _: None,  # un trabajo de una publicada se cierra sin escribir
        )
    except (LicitacionPublicada, LicitacionInexistente):
        return 0
    return len(nuevos)
