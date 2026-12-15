"""`ClienteRegistrado`: el cliente del modelo que ve cada etapa, con una fila de `llamadas_modelo` por llamada."""

from datetime import datetime
from uuid import UUID, uuid4

from secopilot.dominio.ejecuciones import LlamadaModelo
from secopilot.ia.modelo import ClienteModelo, ClienteValidado, FalloModelo, PeticionModelo, RespuestaModelo
from secopilot.servicios.puertos import AlmacenEjecuciones
from secopilot.servicios.sesiones import Reloj


class ClienteRegistrado:
    """Envuelve `contenedor.cliente_modelo` y guarda en `llamadas_modelo` los datos de cada llamada, sin texto.

    También registra las llamadas que fallan: gastaron tokens. La fecha de los precios es la que declare el cliente
    de la respuesta (`RespuestaModelo.precios_fecha`) o, si la llamada falla, la de `ClienteValidado`.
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
        try:
            respuesta = self._modelo.completar_json(peticion)
        except FalloModelo as fallo:
            self._guardar(
                peticion,
                modelo=peticion.modelo,
                tokens=(
                    fallo.tokens_entrada,
                    fallo.tokens_salida,
                    fallo.tokens_cache_lectura,
                    fallo.tokens_cache_creacion,
                ),
                coste_usd=fallo.coste_usd,
                duracion_s=0.0,
                reintentos_http=fallo.reintentos_http,
                precios_fecha=self._fecha_precios(),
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
            precios_fecha=respuesta.precios_fecha,
        )
        return respuesta

    def _fecha_precios(self) -> str | None:
        return self._modelo.precios_fecha if isinstance(self._modelo, ClienteValidado) else None

    def _guardar(
        self,
        peticion: PeticionModelo,
        *,
        modelo: str,
        tokens: tuple[int, int, int, int],
        coste_usd: float | None,
        duracion_s: float,
        reintentos_http: int,
        precios_fecha: str | None,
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
            ),
            precios_fecha=precios_fecha,
        )
