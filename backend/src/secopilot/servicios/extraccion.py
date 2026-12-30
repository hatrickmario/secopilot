"""Etapa `extraccion` (FR-07, FR-08): de los bloques de un documento a sus requisitos con cita verificada.

Se pide al modelo página a página, en orden. Una página que el modelo se niega a responder queda «sin extraer» y se
guardan las demás. Con cualquier otro fallo tras el reintento del cliente, o si rechaza todas las páginas, falla el
trabajo y no se guarda nada. Como la lectura, la etapa no escribe: devuelve el
`ResultadoExtraccion` y `cerrar` lo guarda con el token de reclamo (ADR-008 §3.7).
"""

from dataclasses import replace
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from opentelemetry import trace
from opentelemetry.trace import Tracer

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.calidad import paginas_deficientes
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.requisitos import (
    CausaDescarte,
    ExtraccionOmitida,
    Requisito,
    ResultadoExtraccion,
    verificar_propuesta,
)
from secopilot.dominio.trabajos import Trabajo
from secopilot.ia.extraccion import SalidaExtraccion, cargar_sistema, peticion_de_pagina
from secopilot.ia.modelo import CAUSA_RECHAZO, ClienteModelo, FalloModelo
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.precedencia import es_vigente

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor

LOTE_BLOQUES = 1000


def _bloques_por_pagina(
    contenedor: "Contenedor", documento_id: UUID, ambito_id: UUID, owner_id: OwnerId
) -> dict[int, list[Bloque]]:
    """Los bloques del documento, por página y en orden, sin las marcas de agua.

    Una página sin texto, o con solo marcas de agua, no aparece: ni se envía al modelo ni se verifican citas contra ella.
    """
    paginas: dict[int, list[Bloque]] = {}
    desde, total = 0, 1
    while desde < total:
        lote, total = contenedor.bloques.listar(
            documento_id, ambito_id=ambito_id, owner_id=owner_id, limite=LOTE_BLOQUES, desplazamiento=desde
        )
        for bloque in lote:
            if bloque.tipo is TipoBloque.marca_agua:
                continue
            paginas.setdefault(bloque.pagina, []).append(bloque)
        desde += LOTE_BLOQUES
    return paginas


def _verificar(
    salida: SalidaExtraccion, documento_id: UUID, linaje_id: UUID, pagina: int, bloques: list[Bloque], tracer: Tracer
) -> tuple[list[Requisito], int]:
    """Los requisitos con cita verificada y cuántas propuestas se descartan; cada descarte deja un evento sin texto.

    `bloques` son los de `pagina`, la que se envió al modelo. Una propuesta que cita otra página no se puede verificar.
    """
    requisitos: list[Requisito] = []
    descartados = 0
    with tracer.start_as_current_span("validacion salida") as span:
        for propuesta in salida.requisitos:
            resultado = verificar_propuesta(
                uuid4(),
                documento_id,
                linaje_id=linaje_id,
                bloques=bloques if propuesta.pagina == pagina else [],
                **propuesta.model_dump(),
            )
            if isinstance(resultado, CausaDescarte):
                descartados += 1
                span.add_event(
                    "secopilot.cita_descartada",
                    {
                        "secopilot.documento.id": str(documento_id),
                        "secopilot.pagina": pagina,
                        "secopilot.pagina_propuesta": propuesta.pagina,
                        "secopilot.causa": resultado.value,
                    },
                )
            else:
                requisitos.append(resultado)
        span.set_attribute("secopilot.citas.total", len(salida.requisitos))
        span.set_attribute("secopilot.citas.descartadas", descartados)
    return requisitos, descartados


def _paginas_mal_leidas(contenedor: "Contenedor", documento_id: UUID, ambito_id: UUID, owner_id: OwnerId) -> set[int]:
    """Las páginas con «Lectura deficiente» con el umbral de ahora; ninguna si la lectura no guardó calidades."""
    lectura = contenedor.bloques.resumen(documento_id, ambito_id=ambito_id, owner_id=owner_id)
    if lectura is None or lectura.calidades is None:
        return set()
    return set(paginas_deficientes(lectura.calidades, contenedor.umbrales.calidad_lectura_umbral))


def _avisar_sin_extraer(documento_id: UUID, pagina: int) -> None:
    """Deja en el span del trabajo un evento con la página rechazada, sin texto."""
    trace.get_current_span().add_event(
        "secopilot.pagina_sin_extraer",
        {
            "secopilot.documento.id": str(documento_id),
            "secopilot.pagina": pagina,
            "secopilot.causa": f"modelo:{CAUSA_RECHAZO}",
        },
    )


def extraer_requisitos(
    contenedor: "Contenedor", trabajo: Trabajo, modelo: ClienteModelo, tracer: Tracer
) -> ResultadoExtraccion:
    """Extrae los requisitos del documento del trabajo. Una página sin texto no se pide.

    `EtapaFallida` si el documento se retiró; `FalloModelo` si el modelo no da una salida válida para alguna
    página o las rechaza todas.
    """
    ambito_id, documento_id, propietario = trabajo.ambito_id, trabajo.unidad_id, OwnerId(trabajo.owner_id)
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=ambito_id, owner_id=propietario)
    if documento is None:
        raise EtapaFallida(ResultadoExtraccion.causa_retirado)  # antes de gastar llamadas
    paginas = _bloques_por_pagina(contenedor, documento_id, ambito_id, propietario)
    mal_leidas = _paginas_mal_leidas(contenedor, documento_id, ambito_id, propietario)
    sistema = cargar_sistema(contenedor.directorio_prompts)
    por_huella: dict[str, Requisito] = {}  # el modelo puede repetir un requisito: se guarda una vez
    descartados = 0
    sin_extraer: list[int] = []
    for pagina, bloques in paginas.items():
        try:
            respuesta = modelo.completar_json(
                peticion_de_pagina(sistema, pagina, [b.texto_extraccion or b.texto for b in bloques])
            )
        except FalloModelo as fallo:
            if fallo.causa != CAUSA_RECHAZO:
                raise
            sin_extraer.append(pagina)
            if len(sin_extraer) == len(paginas):
                raise  # no respondió a ninguna: no hay nada que guardar
            _avisar_sin_extraer(documento_id, pagina)
            continue
        salida = SalidaExtraccion.model_validate(respuesta.datos)
        requisitos, fuera = _verificar(salida, documento_id, documento.linaje, pagina, bloques, tracer)
        descartados += fuera
        for requisito in requisitos:
            por_huella.setdefault(requisito.huella, replace(requisito, lectura_deficiente=pagina in mal_leidas))
    # La propuesta que ya tenía fila la conserva, y con ella su `id`: la `validacion` que se encola es la suya.
    anteriores, _ = contenedor.requisitos.listar(
        ambito_id, owner_id=propietario, documento_id=documento_id, limite=None
    )
    for anterior in anteriores:
        huella = anterior.requisito.huella
        if huella in por_huella:
            por_huella[huella] = replace(por_huella[huella], id=anterior.requisito.id)
    return ResultadoExtraccion(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=ambito_id,
        documento_id=documento_id,
        requisitos=tuple(por_huella.values()),
        descartados=descartados,
        paginas_sin_extraer=tuple(sin_extraer),
        revision=trabajo.revision_unidad,
    )


def etapa_extraccion(contexto: Any, trabajo: Trabajo) -> ResultadoExtraccion | ExtraccionOmitida:
    """La función de la etapa `extraccion` que registra el `Contenedor`. `contexto.modelo` registra cada llamada.

    Un documento que ya no está vigente no se envía al modelo.
    """
    contenedor = contexto.contenedor
    ambito_id, documento_id, propietario = trabajo.ambito_id, trabajo.unidad_id, OwnerId(trabajo.owner_id)
    if not es_vigente(contenedor, ambito_id, documento_id, owner_id=propietario):
        return ExtraccionOmitida(trabajo.tipo_propietario, propietario, ambito_id, documento_id)
    resultado: ResultadoExtraccion = extraer_requisitos(
        contenedor, trabajo, contexto.modelo or contenedor.cliente_modelo, contenedor.tracer
    )
    return resultado
