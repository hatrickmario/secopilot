"""Siembra los borradores de las pruebas e2e directamente en MariaDB y S3, sin modelo ni OCR (S2-plan §4.11, P10).

Escribe con SQLAlchemy Core sobre las tablas, sin tipos de dominio: las columnas que añadan otras historias con valor
por defecto o que admitan nulos no lo tocan.

CLI del e2e de navegador, desde `backend/` y con la `Config` del entorno:
`uv run python -m tests.e2e.sembrado licitacion-con-requisitos [--n 250]`.
"""

import argparse
import hashlib
import io
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import insert

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.documentos import clave_objeto
from secopilot.persistencia.base import Base, crear_motor, importar_modelos
from secopilot.persistencia.objetos import AlmacenObjetosS3

NOMBRE_DOCUMENTO = "SINT-pliego-250.pdf"
ESTADOS_POR_DEFECTO = {
    "validado_automaticamente": 100,
    "pendiente_revision": 80,
    "confirmado": 50,
    "descartado": 20,
}
REQUISITOS_POR_PAGINA = 10
PROPIETARIO = "administracion"


@dataclass(frozen=True)
class LicitacionSembrada:
    licitacion_id: UUID
    codigo: str
    documento_id: UUID


def _repartir(n: int, estados: Mapping[str, int] | None) -> list[str]:
    """El estado de cada requisito. Sin `estados`, las proporciones por defecto; el resto va a los validados."""
    if estados is None:
        total = sum(ESTADOS_POR_DEFECTO.values())
        estados = {estado: cuantos * n // total for estado, cuantos in ESTADOS_POR_DEFECTO.items()}
        estados["validado_automaticamente"] += n - sum(estados.values())
    desconocidos = set(estados) - set(ESTADOS_POR_DEFECTO)
    if desconocidos or sum(estados.values()) != n:
        raise ValueError(f"`estados` debe repartir {n} requisitos entre {sorted(ESTADOS_POR_DEFECTO)}: {dict(estados)}")
    return [estado for estado, cuantos in estados.items() for _ in range(cuantos)]


def sembrar_licitacion_con_requisitos(
    config: Config, *, n: int = 250, estados: Mapping[str, int] | None = None
) -> LicitacionSembrada:
    """Un borrador `SINT-E2E-…` con un pliego procesado y `n` requisitos repartidos entre los estados de revisión."""
    reparto = _repartir(n, estados)
    licitacion_id, documento_id = uuid4(), uuid4()
    codigo = f"SINT-E2E-{uuid4().hex[:8]}"
    ahora = datetime.now(UTC).replace(tzinfo=None)
    original = f"%PDF-1.7\n% SINT {codigo}\n%%EOF\n".encode()
    propio = {"tipo_propietario": PROPIETARIO, "owner_id": OWNER_ADMINISTRACION}

    bloques: list[dict[str, object]] = []
    requisitos: list[dict[str, object]] = []
    decisiones: list[dict[str, object]] = []
    for indice, estado in enumerate(reparto):
        texto = f"SINT-requisito-{indice + 1}"
        pagina = indice // REQUISITOS_POR_PAGINA + 1
        bloque_id = uuid4()
        # La huella de `master`: documento, página y texto normalizado (aquí, en minúsculas).
        huella = hashlib.sha256(f"{documento_id}|{pagina}|{texto.lower()}".encode()).hexdigest()
        decidido = estado in ("confirmado", "descartado")
        bloques.append(
            {
                **propio,
                "id": bloque_id,
                "documento_id": documento_id,
                "ambito_id": licitacion_id,
                "pagina": pagina,
                "orden": indice % REQUISITOS_POR_PAGINA,
                "tipo": "texto",
                "texto": texto,
                "caja_x0": 72.0,
                "caja_top": 72.0 + 20 * (indice % REQUISITOS_POR_PAGINA),
                "caja_x1": 500.0,
                "caja_bottom": 84.0 + 20 * (indice % REQUISITOS_POR_PAGINA),
            }
        )
        requisitos.append(
            {
                **propio,
                "id": uuid4(),
                "ambito_id": licitacion_id,
                "documento_id": documento_id,
                "orden": indice,
                "texto_literal": texto,
                "pagina": pagina,
                "bloque_id": bloque_id,
                "tipo": "habilitante",
                "categoria": "juridica",
                # Lo decidido estaba pendiente: manda la decisión.
                "estado_revision": "pendiente_revision" if decidido else estado,
                "huella": huella,
                "fragmento_citado": texto,
                "motivo_revision": None,
            }
        )
        if decidido:
            decisiones.append(
                {
                    **propio,
                    "id": uuid4(),
                    "licitacion_id": licitacion_id,
                    "huella": huella,
                    "estado": estado,
                    "motivo_descarte": "SINT no aplica" if estado == "descartado" else None,
                    "decidido_por": uuid4(),
                    "decidido_en": ahora,
                }
            )

    trabajos = [
        {
            **propio,
            "id": uuid4(),
            "ambito": "licitacion",
            "ambito_id": licitacion_id,
            "version_ambito": 1,
            "etapa": etapa,
            "unidad_id": documento_id,
            "version_prompt": "-",
            "estado": "hecho",
            "intentos": 1,
            "huella_trabajo": hashlib.sha256(
                f"licitacion|{licitacion_id}|{etapa}|{documento_id}|-|1".encode()
            ).hexdigest(),
            "creado_en": ahora,
            "actualizado_en": ahora,
        }
        for etapa in ("lectura", "extraccion")
    ]

    # El original va antes que las filas: si S3 falla, no queda un borrador a medias.
    AlmacenObjetosS3.desde_config(config).guardar(
        clave_objeto(licitacion_id, documento_id), io.BytesIO(original), owner_id=OWNER_ADMINISTRACION
    )

    importar_modelos()
    tablas = Base.metadata.tables
    motor = crear_motor(config.base_datos_url)
    try:
        with motor.begin() as conexion:
            conexion.execute(
                insert(tablas["licitaciones"]).values(
                    **propio,
                    id=licitacion_id,
                    codigo=codigo,
                    estado="borrador",
                    nombre=f"SINT licitación con {n} requisitos",
                    descripcion="SINT objeto de prueba",
                    entidad="SINT Entidad Pública",
                    url=f"https://sint.invalid/proceso/{codigo}",
                    creada_en=ahora,
                )
            )
            conexion.execute(
                insert(tablas["documentos"]).values(
                    **propio,
                    id=documento_id,
                    licitacion_id=licitacion_id,
                    nombre=NOMBRE_DOCUMENTO,
                    huella_sha256=hashlib.sha256(original).hexdigest(),
                    tamano_bytes=len(original),
                    creado_en=ahora,
                )
            )
            paginas = (n + REQUISITOS_POR_PAGINA - 1) // REQUISITOS_POR_PAGINA
            conexion.execute(
                insert(tablas["lecturas"]).values(
                    **propio,
                    documento_id=documento_id,
                    ambito_id=licitacion_id,
                    paginas=paginas,
                    paginas_requieren_ocr=[],
                )
            )
            conexion.execute(
                insert(tablas["extracciones"]).values(
                    **propio,
                    documento_id=documento_id,
                    ambito_id=licitacion_id,
                    requisitos_descartados=0,
                    paginas_sin_extraer=[],
                )
            )
            conexion.execute(insert(tablas["trabajos"]), trabajos)
            if requisitos:
                conexion.execute(insert(tablas["bloques"]), bloques)
                conexion.execute(insert(tablas["requisitos"]), requisitos)
            if decisiones:
                conexion.execute(insert(tablas["decisiones_requisito"]), decisiones)
    finally:
        motor.dispose()
    return LicitacionSembrada(licitacion_id=licitacion_id, codigo=codigo, documento_id=documento_id)


def main(argumentos: list[str] | None = None) -> None:
    """Imprime en una línea el JSON de la `LicitacionSembrada`."""
    analizador = argparse.ArgumentParser(prog="tests.e2e.sembrado")
    ordenes = analizador.add_subparsers(dest="orden", required=True)
    ordenes.add_parser("licitacion-con-requisitos").add_argument("--n", type=int, default=250)
    opciones = analizador.parse_args(argumentos)
    sembrada = sembrar_licitacion_con_requisitos(Config(), n=opciones.n)
    print(json.dumps(asdict(sembrada), default=str))  # noqa: T201


if __name__ == "__main__":
    main()
