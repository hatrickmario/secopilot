"""Índice de fragmentos (ADR-003 §2.2, ADR-008 §3.4): denso y léxico, siempre filtrado por `owner_id` (FR-27).

`IndiceFragmentos` es el puerto; `IndiceFragmentosQdrant` es el real y `IndiceFragmentosMemoria` el de G1 (el léxico es un
BM25 propio, `dominio.fragmentos.puntuar_bm25`). Las dos ramas de la búsqueda se devuelven por separado, sin fusionar: la
fusión y el reranker son de S1-11b.

Toda operación recibe `owner_id` de palabra clave y sin valor por defecto, y sin él no hay forma de leer ni de borrar: el
filtro es parte de la consulta, no un paso posterior. Escribir es idempotente: el id de cada punto sale de
`dominio.fragmentos.trocear`, así que indexar dos veces lo mismo no duplica nada.
"""

import math
import threading
from collections.abc import Collection, Sequence
from typing import Protocol
from uuid import UUID

from qdrant_client import QdrantClient, models

from secopilot.config import Config
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import Fragmento, Hit, ResultadoBusqueda, puntuar_bm25, vector_disperso

DENSO = "denso"
LEXICO = "lexico"
LOTE = 128  # puntos por upsert


class Vectorizador(Protocol):
    """Lo que el índice necesita de un embebedor (`secopilot.ia.embebedor.Embebedor` lo cumple sin importarlo)."""

    dimension: int

    def embeber(self, textos: list[str]) -> list[list[float]]: ...


class IndiceFragmentos(Protocol):
    """Fragmentos indexados por propietario. Cada operación es atómica para un documento y recibe el `owner_id`."""

    def indexar(self, fragmentos: Sequence[Fragmento], *, owner_id: OwnerId) -> None:
        """Escribe los fragmentos (todos del propietario `owner_id`); mismo fragmento, mismo punto: es idempotente.

        Los vectores se calculan antes de escribir: si el embebedor falla no se escribe nada.
        """
        ...

    def borrar(self, documento_id: UUID, *, owner_id: OwnerId) -> None:
        """Quita los fragmentos del documento de ese propietario; si no hay, no hace nada."""
        ...

    def borrar_salvo(self, documento_id: UUID, conservar: Collection[UUID], *, owner_id: OwnerId) -> None:
        """Quita los fragmentos del documento de ese propietario cuyo id no está en `conservar`.

        Con `conservar` vacío equivale a `borrar`. Es lo que cierra una reindexación: primero se escriben los puntos
        nuevos y luego se retiran los viejos, así un fallo a medias nunca deja el documento sin fragmentos.
        """
        ...

    def buscar(
        self, texto: str, *, owner_id: OwnerId, doc_ids: Sequence[UUID | str] | None = None, limite: int = 30
    ) -> ResultadoBusqueda:
        """Las dos ramas (densa y léxica) de los fragmentos de ese propietario, y solo de `doc_ids` si se da.

        `doc_ids=[]` no es «sin filtro»: no hay documentos y no hay resultados.
        """
        ...


def _exigir_propios(fragmentos: Sequence[Fragmento], owner_id: OwnerId) -> None:
    ajenos = [f for f in fragmentos if str(f.owner_id) != str(owner_id)]
    if ajenos:
        raise ValueError(f"{len(ajenos)} fragmentos no son del propietario {owner_id}")


class IndiceFragmentosMemoria:
    """`IndiceFragmentos` en memoria para G1: coseno para la rama densa y BM25 para la léxica."""

    def __init__(self, vectorizador: Vectorizador) -> None:
        self._vectorizador = vectorizador
        self._cerrojo = threading.RLock()
        self._puntos: dict[UUID, tuple[Fragmento, list[float]]] = {}

    def indexar(self, fragmentos: Sequence[Fragmento], *, owner_id: OwnerId) -> None:
        _exigir_propios(fragmentos, owner_id)
        vectores = self._vectorizador.embeber([f.texto for f in fragmentos])
        with self._cerrojo:
            for fragmento, vector in zip(fragmentos, vectores, strict=True):
                self._puntos[fragmento.id] = (fragmento, vector)

    def borrar(self, documento_id: UUID, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            for identificador, (fragmento, _) in list(self._puntos.items()):
                if fragmento.documento_id == documento_id and str(fragmento.owner_id) == str(owner_id):
                    del self._puntos[identificador]

    def borrar_salvo(self, documento_id: UUID, conservar: Collection[UUID], *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            for identificador, (fragmento, _) in list(self._puntos.items()):
                if (
                    fragmento.documento_id == documento_id
                    and str(fragmento.owner_id) == str(owner_id)
                    and identificador not in conservar
                ):
                    del self._puntos[identificador]

    def buscar(
        self, texto: str, *, owner_id: OwnerId, doc_ids: Sequence[UUID | str] | None = None, limite: int = 30
    ) -> ResultadoBusqueda:
        with self._cerrojo:
            propios = [(f, v) for f, v in self._puntos.values() if str(f.owner_id) == str(owner_id)]
        if not propios:
            return ResultadoBusqueda([], [])
        consulta = self._vectorizador.embeber([texto])[0]
        permitidos = None if doc_ids is None else {str(d) for d in doc_ids}
        puntuaciones = puntuar_bm25(texto, [f.texto for f, _ in propios])
        densa = [(_coseno(consulta, v), f) for f, v in propios]
        lexica = [(p, f) for p, (f, _) in zip(puntuaciones, propios, strict=True) if p > 0]
        return ResultadoBusqueda(_hits(densa, permitidos, limite), _hits(lexica, permitidos, limite))


def _coseno(a: Sequence[float], b: Sequence[float]) -> float:
    norma = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norma if norma else 0.0


def _hits(puntuados: list[tuple[float, Fragmento]], permitidos: set[str] | None, limite: int) -> list[Hit]:
    elegidos = [(p, f) for p, f in puntuados if permitidos is None or str(f.documento_id) in permitidos]
    elegidos.sort(key=lambda par: (-par[0], par[1].pagina, par[1].orden))
    return [Hit(str(f.id), p, f.payload) for p, f in elegidos[:limite]]


class IndiceFragmentosQdrant:
    """`IndiceFragmentos` sobre una colección de Qdrant con un vector denso y uno disperso léxico (`modifier: idf`).

    No conecta hasta la primera operación; la colección y los índices de payload (`owner_id`, `owner_type`, `documento_id` y `level`) se crean entonces si faltan.
    """

    def __init__(self, cliente: QdrantClient, coleccion: str, vectorizador: Vectorizador) -> None:
        self._cliente = cliente
        self._coleccion = coleccion
        self._vectorizador = vectorizador
        self._cerrojo = threading.Lock()
        self._preparada = False

    @classmethod
    def desde_config(cls, config: Config, vectorizador: Vectorizador) -> "IndiceFragmentosQdrant":
        """El índice de la colección y el servidor de `config`. No conecta hasta la primera operación."""
        cliente = QdrantClient(url=config.qdrant_url, check_compatibility=False)
        return cls(cliente, config.qdrant_coleccion, vectorizador)

    def _preparar(self) -> None:
        with self._cerrojo:
            if self._preparada:
                return
            if not self._cliente.collection_exists(self._coleccion):
                self._cliente.create_collection(
                    self._coleccion,
                    vectors_config={
                        DENSO: models.VectorParams(size=self._vectorizador.dimension, distance=models.Distance.COSINE)
                    },
                    sparse_vectors_config={LEXICO: models.SparseVectorParams(modifier=models.Modifier.IDF)},
                )
            for campo in ("owner_id", "owner_type", "documento_id", "level"):
                self._cliente.create_payload_index(self._coleccion, campo, models.PayloadSchemaType.KEYWORD)
            self._preparada = True

    @staticmethod
    def _condiciones(owner_id: OwnerId) -> list[models.Condition]:
        return [models.FieldCondition(key="owner_id", match=models.MatchValue(value=str(owner_id)))]

    def indexar(self, fragmentos: Sequence[Fragmento], *, owner_id: OwnerId) -> None:
        _exigir_propios(fragmentos, owner_id)
        if not fragmentos:
            return
        vectores = self._vectorizador.embeber([f.texto for f in fragmentos])  # antes de tocar nada
        self._preparar()
        puntos = []
        for fragmento, vector in zip(fragmentos, vectores, strict=True):
            lexico = vector_disperso(fragmento.texto)
            puntos.append(
                models.PointStruct(
                    id=str(fragmento.id),
                    vector={
                        DENSO: vector,
                        LEXICO: models.SparseVector(indices=list(lexico), values=list(lexico.values())),
                    },
                    payload=fragmento.payload,
                )
            )
        for desde in range(0, len(puntos), LOTE):
            self._cliente.upsert(self._coleccion, points=puntos[desde : desde + LOTE], wait=True)

    def borrar(self, documento_id: UUID, *, owner_id: OwnerId) -> None:
        self.borrar_salvo(documento_id, (), owner_id=owner_id)

    def borrar_salvo(self, documento_id: UUID, conservar: Collection[UUID], *, owner_id: OwnerId) -> None:
        self._preparar()
        condiciones = [
            *self._condiciones(owner_id),
            models.FieldCondition(key="documento_id", match=models.MatchValue(value=str(documento_id))),
        ]
        excluir = [models.HasIdCondition(has_id=[str(i) for i in conservar])] if conservar else None
        filtro = models.Filter(must=condiciones, must_not=excluir)
        self._cliente.delete(self._coleccion, points_selector=models.FilterSelector(filter=filtro), wait=True)

    def buscar(
        self, texto: str, *, owner_id: OwnerId, doc_ids: Sequence[UUID | str] | None = None, limite: int = 30
    ) -> ResultadoBusqueda:
        if doc_ids is not None and not doc_ids:
            return ResultadoBusqueda([], [])
        self._preparar()
        condiciones = self._condiciones(owner_id)
        if doc_ids is not None:
            condiciones.append(
                models.FieldCondition(key="documento_id", match=models.MatchAny(any=[str(d) for d in doc_ids]))
            )
        filtro = models.Filter(must=condiciones)
        densa = self._consultar(self._vectorizador.embeber([texto])[0], DENSO, filtro, limite)
        lexico = vector_disperso(texto)
        if not lexico:  # una consulta sin términos no puntúa nada
            return ResultadoBusqueda(densa, [])
        consulta = models.SparseVector(indices=list(lexico), values=list(lexico.values()))
        return ResultadoBusqueda(densa, self._consultar(consulta, LEXICO, filtro, limite))

    def _consultar(
        self, consulta: list[float] | models.SparseVector, usando: str, filtro: models.Filter, limite: int
    ) -> list[Hit]:
        respuesta = self._cliente.query_points(
            self._coleccion, query=consulta, using=usando, query_filter=filtro, limit=limite, with_payload=True
        )
        return [Hit(str(p.id), float(p.score), dict(p.payload or {})) for p in respuesta.points]

    def close(self) -> None:
        """Cierra la conexión con Qdrant."""
        self._cliente.close()
