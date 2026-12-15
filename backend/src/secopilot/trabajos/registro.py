"""`ClienteRegistrado`: el cliente del modelo que ve cada etapa, con una fila de `llamadas_modelo` por llamada."""

from datetime import datetime
from time import monotonic
from uuid import UUID, uuid4

from secopilot.dominio.ejecuciones import LlamadaModelo, coste_de_llamada_fallida
from secopilot.ia.modelo import ClienteModelo, FalloModelo, PeticionModelo, RespuestaModelo
from secopilot.servicios.puertos import AlmacenEjecuciones
from secopilot.servicios.sesiones import Reloj


class ClienteRegistrado:
    """Envuelve `contenedor.cliente_modelo` y guarda en `llamadas_modelo` los datos de cada llamada, sin texto.

    También registra las llamadas que fallan: gastaron tokens. Un fallo sin coste ni tokens (por ejemplo, de transporte)
    cuesta `0.0`. La fecha de los precios no se registra aquí: la ejecución la fija al abrirse. Solo inserta filas, así
    que varias llamadas a la vez no se bloquean entre sí.
    """

    def __init__(
        self, modelo: ClienteModelo, almacen: AlmacenEjecuciones, ejecucion_id: UUID, trabajo_id: UUID, reloj: Reloj
    ) -> None:
        self._modelo = modelo
        self._almacen = almacen
        self._ejecucion_id = ejecucion_id
        self._trabajo_id = trabajo_id
        self._reloj = reloj

    def completar_json(self, peticion: PeticionModelo) -> RespuestaModelo:
        inicio = monotonic()
        try:
            respuesta = self._modelo.completar_json(peticion)
        except FalloModelo as fallo:
            tokens = (
                fallo.tokens_entrada,
                fallo.tokens_salida,
                fallo.tokens_cache_lectura,
                fallo.tokens_cache_creacion,
            )
            self._guardar(
                peticion,
                modelo=peticion.modelo,
                tokens=tokens,
                coste_usd=coste_de_llamada_fallida(fallo.coste_usd, tokens),
                duracion_s=max(monotonic() - inicio, 0.0),
                reintentos_http=fallo.reintentos_http,
            )
            raise
        self._guardar(
            peticion,
            modelo=respuesta.modelo,
            tokens=(
                respuesta.tokens_entrada,
                respuesta.tokens_salida,
                respuesta.tokens_cache_lectura,
                respuesta.tokens_cache_creacion,
            ),
            coste_usd=respuesta.coste_usd,
            duracion_s=respuesta.duracion_s,
            reintentos_http=respuesta.reintentos_http,
        )
        return respuesta

    def _guardar(
        self,
        peticion: PeticionModelo,
        *,
        modelo: str,
        tokens: tuple[int, int, int, int],
        coste_usd: float | None,
        duracion_s: float,
        reintentos_http: int,
    ) -> None:
        momento: datetime = self._reloj()
        self._almacen.registrar_llamada(
            LlamadaModelo(
                id=uuid4(),
                ejecucion_id=self._ejecucion_id,
                trabajo_id=self._trabajo_id,
                prompt_id=peticion.prompt_id,
                prompt_version=peticion.version_prompt,
                modelo=modelo,
                tokens_entrada=tokens[0],
                tokens_salida=tokens[1],
                tokens_cache_lectura=tokens[2],
                tokens_cache_creacion=tokens[3],
                coste_usd=coste_usd,
                duracion_s=duracion_s,
                reintentos_http=reintentos_http,
                creada_en=momento,
            )
        )
