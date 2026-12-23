"""Cuerpos JSON cuyos números con decimales o exponente llegan como `Decimal`, sin pasar por `float` (EBI-81)."""

import json
from collections.abc import Callable, Coroutine
from decimal import Decimal
from typing import Any

from fastapi import Request, Response
from fastapi.routing import APIRoute


class _PeticionExacta(Request):
    async def json(self) -> Any:
        return json.loads(await self.body(), parse_float=Decimal)


class RutaJsonExacto(APIRoute):
    """Ruta que lee su cuerpo sin redondear: un `float` pierde las cifras a partir de la decimoséptima."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        manejar = super().get_route_handler()

        async def manejar_exacto(peticion: Request) -> Response:
            return await manejar(_PeticionExacta(peticion.scope, peticion.receive))

        return manejar_exacto
