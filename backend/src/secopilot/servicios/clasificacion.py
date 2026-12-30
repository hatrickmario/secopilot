"""Etapa `clasificacion` (FR-06): el modelo propone el rol, la versión y las categorías de un documento.

Como las demás etapas, no escribe: devuelve el `ResultadoClasificacion` y `cerrar` lo guarda con el token de reclamo
(ADR-008 §3.7). Un fallo del modelo o una respuesta sin rol dejan el documento `sin_clasificar`: nunca hay rol por
defecto.
"""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from secopilot.dominio.bloques import TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import ResultadoClasificacion
from secopilot.dominio.requisitos import EtapaOmitida
from secopilot.dominio.trabajos import Trabajo
from secopilot.ia.clasificacion import SalidaClasificacion, cargar_sistema, peticion_de_clasificacion
from secopilot.servicios.etapas import EtapaFallida

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor

CAUSA_SIN_INFORMACION = "clasificacion:informacion_insuficiente"
UNIDADES = 3  # las primeras unidades de extracción que se envían al modelo
BLOQUES_POR_UNIDAD = 10_000


def _textos(contenedor: "Contenedor", documento_id: UUID, ambito_id: UUID, owner_id: OwnerId) -> list[str]:
    """El texto de los bloques de las primeras unidades, en orden.

    Sin las marcas de agua: como en la extracción y en la calidad, no son texto del documento, y un escaneo que solo
    las tiene se clasifica por su nombre.
    """
    textos: list[str] = []
    for unidad in range(1, UNIDADES + 1):
        bloques, _ = contenedor.bloques.listar(
            documento_id, ambito_id=ambito_id, owner_id=owner_id, pagina=unidad, limite=BLOQUES_POR_UNIDAD
        )
        textos += [b.texto_extraccion or b.texto for b in bloques if b.tipo is not TipoBloque.marca_agua]
    return textos


def etapa_clasificacion(contexto: Any, trabajo: Trabajo) -> ResultadoClasificacion | EtapaOmitida:
    """La función de la etapa `clasificacion` que registra el `Contenedor`.

    `EtapaFallida` si el documento se retiró o el modelo responde sin rol; `FalloModelo` si no da una salida válida.
    """
    contenedor = contexto.contenedor
    ambito_id, documento_id, propietario = trabajo.ambito_id, trabajo.unidad_id, OwnerId(trabajo.owner_id)
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=ambito_id, owner_id=propietario)
    if documento is None:  # antes de gastar la llamada
        raise EtapaFallida(ResultadoClasificacion.causa_retirado)
    if documento.retirado_en is not None:
        return EtapaOmitida(trabajo.tipo_propietario, propietario, ambito_id, documento_id)
    peticion = peticion_de_clasificacion(
        cargar_sistema(contenedor.directorio_prompts),
        documento.nombre,
        _textos(contenedor, documento_id, ambito_id, propietario),
    )
    modelo = contexto.modelo or contenedor.cliente_modelo
    salida = SalidaClasificacion.model_validate(modelo.completar_json(peticion).datos)
    if salida.rol is None:
        raise EtapaFallida(CAUSA_SIN_INFORMACION)
    return ResultadoClasificacion(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=ambito_id,
        documento_id=documento_id,
        rol=salida.rol,
        version=salida.version,
        categorias=tuple(dict.fromkeys(salida.categorias)),
    )
