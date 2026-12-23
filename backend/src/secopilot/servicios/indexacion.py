"""Etapa `indexacion` (FR-11): de los bloques del documento del repositorio a los fragmentos del índice.

Solo existe en el ámbito `repositorio` y va después de `lectura`. Decisión de ADR-008 §3.7 para un índice que no es
MariaDB: la escritura en Qdrant va en la etapa y no en `cerrar`, porque no cabe en la transacción del token. Es segura
porque es idempotente: los ids salen de `dominio.fragmentos.trocear`. La etapa escribe (upsert) los fragmentos nuevos y
solo después borra los del documento que ya no están en el conjunto nuevo: si el embebedor o el índice fallan, el documento
conserva los fragmentos anteriores, y un trabajo reencolado por latido vencido, o repetido tras un fallo, deja el mismo índice. Lo que sí
va por `cerrar` es el recuento (`ResultadoIndexacion`), junto con el estado del trabajo.
"""

import logging
from typing import TYPE_CHECKING, Any

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import CAUSA_DOCUMENTO_RETIRADO, ResultadoIndexacion, trocear
from secopilot.dominio.trabajos import Trabajo
from secopilot.servicios.etapas import EtapaFallida

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor

registro = logging.getLogger(__name__)

PAGINA_DE_BLOQUES = 500  # bloques que se piden de una vez al repositorio


def _bloques_del_documento(contenedor: "Contenedor", trabajo: Trabajo, owner_id: OwnerId) -> list[Bloque]:
    bloques: list[Bloque] = []
    while True:
        pagina, total = contenedor.bloques.listar(
            trabajo.unidad_id,
            ambito_id=trabajo.ambito_id,
            owner_id=owner_id,
            limite=PAGINA_DE_BLOQUES,
            desplazamiento=len(bloques),
        )
        bloques += pagina
        if not pagina or len(bloques) >= total:
            return bloques


def indexar_documento(contenedor: "Contenedor", trabajo: Trabajo) -> ResultadoIndexacion:
    """Trocea los bloques del documento y los escribe en el índice. `EtapaFallida` si el documento se retiró.

    Un fallo del embebedor o del índice se propaga: es de infraestructura y la cola lo reintenta.
    """
    propietario = OwnerId(trabajo.owner_id)
    documento_id = trabajo.unidad_id
    if contenedor.documentos_empresa.obtener(documento_id, owner_id=propietario) is None:
        raise EtapaFallida(CAUSA_DOCUMENTO_RETIRADO)
    fragmentos = trocear(
        [b for b in _bloques_del_documento(contenedor, trabajo, propietario) if b.tipo is not TipoBloque.marca_agua],
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
    )
    contenedor.indice.indexar(fragmentos, owner_id=propietario)  # primero lo nuevo: si falla, lo previo sigue buscable
    contenedor.indice.borrar_salvo(documento_id, {f.id for f in fragmentos}, owner_id=propietario)
    return ResultadoIndexacion(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=trabajo.ambito_id,
        documento_id=documento_id,
        fragmentos=len(fragmentos),
    )


def etapa_indexacion(contexto: Any, trabajo: Trabajo) -> ResultadoIndexacion:
    """La función de la etapa `indexacion` que registra el `Contenedor`: `contexto.contenedor` es el de la ejecución."""
    resultado: ResultadoIndexacion = indexar_documento(contexto.contenedor, trabajo)
    return resultado


def limpiar_si_retirado(contenedor: "Contenedor", resultado: ResultadoIndexacion) -> None:
    """Borra del índice los fragmentos de un documento que se retiró mientras la etapa los escribía.

    La llama el worker tras `cerrar`. La etapa comprueba que el documento existe antes de escribir, pero el cierre es
    quien lo vuelve a comprobar en su transacción y, si ya no está, deja el trabajo `fallido` con
    `indexacion:documento_retirado`; en ese caso lo escrito en medio queda huérfano. Se limpia aquí y no en la etapa
    porque solo tras el cierre se sabe que el documento ya no está y que nadie lo va a reindexar. Si el borrado falla se
    registra: el cierre ya está hecho y no se reintenta.
    """
    propietario = OwnerId(resultado.owner_id)
    if contenedor.documentos_empresa.obtener(resultado.documento_id, owner_id=propietario) is not None:
        return
    try:
        contenedor.indice.borrar(resultado.documento_id, owner_id=propietario)
    except Exception:
        registro.exception("No se pudieron borrar los fragmentos huérfanos del documento %s", resultado.documento_id)
