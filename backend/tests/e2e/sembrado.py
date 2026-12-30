"""Siembra los borradores de las pruebas e2e directamente en MariaDB y S3, sin modelo ni OCR (S2-plan §4.11, P10).

Escribe con SQLAlchemy Core sobre las tablas, sin tipos de dominio: las columnas que añadan otras historias con valor
por defecto o que admitan nulos no lo tocan.

CLI del e2e de navegador, desde `backend/` y con la `Config` del entorno:
`uv run python -m tests.e2e.sembrado licitacion-con-requisitos [--n 250]` y
`uv run python -m tests.e2e.sembrado borrador-documentos [--publicada]`.
"""

import argparse
import hashlib
import io
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import insert

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.documentos import clave_objeto
from secopilot.persistencia.base import Base, crear_motor, importar_modelos
from secopilot.persistencia.objetos import AlmacenObjetosS3
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint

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


@dataclass(frozen=True)
class BorradorSembrado:
    licitacion_id: UUID
    codigo: str
    documentos: dict[str, UUID]  # por papel


@dataclass(frozen=True)
class _Papel:
    """Un documento del borrador de documentos: lo que se guarda y los trabajos que le dan su estado."""

    nombre: str
    rol: str | None = None
    version: str | None = None
    categorias: tuple[str, ...] | None = None
    trabajos: tuple[tuple[str, str | None], ...] = (("lectura", None), ("clasificacion", None), ("extraccion", None))
    calidades: tuple[float, ...] | None = (0.99, 0.98, 0.99)  # una por página; `None`: sin leer
    codigos_aviso: tuple[str, ...] | None = None


# `trabajos` son (etapa, causa): con causa, `fallido`; sin ella, `hecho`.
_PAPELES: dict[str, _Papel] = {
    "definitivo": _Papel(
        "SINT-pliego-definitivo.pdf",
        "pliego",
        "definitivo",
        ("juridica", "financiera", "experiencia"),
        codigos_aviso=("fuente_faltante_cuestionario", "proponentes_plurales"),
    ),
    "proyecto": _Papel("SINT-pliego-proyecto.pdf", "pliego", "proyecto", ("juridica",)),
    "zip": _Papel("SINT-anexos.zip", trabajos=(("lectura", None),), calidades=None),
    "desde_zip": _Papel("SINT-anexos.zip/SINT-anexo-tecnico-1.pdf", "anexo_tecnico", "proyecto", ("tecnica",)),
    "deficiente": _Papel(
        "SINT-anexo-tecnico-2.pdf", "anexo_tecnico", "proyecto", ("tecnica",), calidades=(0.98, 0.356, 0.95)
    ),
    "fallido": _Papel("SINT-estudio-previo.pdf", trabajos=(("lectura", "lectura:pdf_ilegible"),), calidades=None),
    "adenda": _Papel("SINT-adenda-1.pdf", "adenda", "unica", ("financiera",)),
    "sin_clasificar": _Papel(
        "SINT-otro.pdf",
        trabajos=(("lectura", None), ("clasificacion", "clasificacion:informacion_insuficiente")),
    ),
}
ENTRADA_RECHAZADA = "SINT-formato.doc"
TEXTO_PLIEGO = "SINT el consorcio debe diligenciar el cuestionario de SECOP II"


def _originales(codigo: str) -> dict[str, bytes]:
    """El original de cada papel: PDF legibles (así reintentar y reextraer pueden leerlos) y el ZIP con su hijo."""
    originales = {
        papel: pliego_sint(3, f"SINT {codigo} {papel}" if papel != "definitivo" else f"{TEXTO_PLIEGO} {codigo}")
        for papel in _PAPELES
        if papel != "zip"
    }
    originales["zip"] = zip_sint(
        {"SINT-anexo-tecnico-1.pdf": originales["desde_zip"], ENTRADA_RECHAZADA: b"SINT formato antiguo"}
    )
    return originales


def sembrar_borrador_documentos(config: Config, *, publicada: bool = False) -> BorradorSembrado:
    """Un borrador `SINT-E2E-…` (o ya publicado) con los ocho documentos del detalle (design.md de
    `detalle-licitacion`, «Datos de prueba»), sus originales en S3 y ningún trabajo pendiente."""
    licitacion_id = uuid4()
    codigo = f"SINT-E2E-{uuid4().hex[:8]}"
    ahora = datetime.now(UTC).replace(tzinfo=None)
    propio = {"tipo_propietario": PROPIETARIO, "owner_id": OWNER_ADMINISTRACION}
    ids = {papel: uuid4() for papel in _PAPELES}
    originales = _originales(codigo)

    documentos: list[dict[str, object]] = []
    lecturas: list[dict[str, object]] = []
    extracciones: list[dict[str, object]] = []
    trabajos: list[dict[str, object]] = []
    for orden, (papel, datos) in enumerate(_PAPELES.items()):
        formato = "zip" if papel == "zip" else "pdf"
        desde_zip = papel == "desde_zip"
        documentos.append(
            {
                **propio,
                "id": ids[papel],
                "licitacion_id": licitacion_id,
                "nombre": datos.nombre,
                "huella_sha256": hashlib.sha256(originales[papel]).hexdigest(),
                "tamano_bytes": len(originales[papel]),
                "creado_en": ahora + timedelta(milliseconds=orden),
                "tipo_contenido": "zip" if papel == "zip" else "archivo",
                "formato": formato,
                "origen_zip_id": ids["zip"] if desde_zip else None,
                "ruta_interna": datos.nombre.partition("/")[2] if desde_zip else None,
                "rol_sistema": datos.rol,
                "version_sistema": datos.version,
                "categorias_sistema": None if datos.categorias is None else list(datos.categorias),
                "codigos_aviso": None if datos.codigos_aviso is None else list(datos.codigos_aviso),
            }
        )
        if datos.calidades is not None:
            lecturas.append(
                {
                    **propio,
                    "documento_id": ids[papel],
                    "ambito_id": licitacion_id,
                    "paginas": len(datos.calidades),
                    "paginas_requieren_ocr": [],
                    "calidades": list(datos.calidades),
                }
            )
        for etapa, causa in datos.trabajos:
            if etapa == "extraccion":
                extracciones.append(
                    {
                        **propio,
                        "documento_id": ids[papel],
                        "ambito_id": licitacion_id,
                        "requisitos_descartados": 0,
                        "paginas_sin_extraer": [],
                    }
                )
            trabajos.append(
                {
                    **propio,
                    "id": uuid4(),
                    "ambito": "licitacion",
                    "ambito_id": licitacion_id,
                    "version_ambito": 1,
                    "etapa": etapa,
                    "unidad_id": ids[papel],
                    "version_prompt": "-",
                    "estado": "hecho" if causa is None else "fallido",
                    "causa_fallo": causa,
                    "intentos": 1,
                    "huella_trabajo": hashlib.sha256(
                        f"licitacion|{licitacion_id}|{etapa}|{ids[papel]}|-|1".encode()
                    ).hexdigest(),
                    "creado_en": ahora,
                    "actualizado_en": ahora,
                }
            )

    # Los originales van antes que las filas: si S3 falla, no queda un borrador a medias.
    almacen = AlmacenObjetosS3.desde_config(config)
    for papel, original in originales.items():
        almacen.guardar(clave_objeto(licitacion_id, ids[papel]), io.BytesIO(original), owner_id=OWNER_ADMINISTRACION)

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
                    estado="publicada" if publicada else "borrador",
                    nombre="SINT licitación con documentos",
                    descripcion="SINT objeto de prueba",
                    referencia="SINT-REF-E2E",
                    entidad="SINT Entidad Pública",
                    fase="Presentación de oferta",
                    fecha_cierre=datetime.fromisoformat("2027-01-27T22:00:00"),  # UTC sin zona: las 17:00 en Bogotá
                    presupuesto_oficial=Decimal("160000000"),
                    url=f"https://sint.invalid/proceso/{codigo}",
                    creada_en=ahora,
                    publicada_en=ahora if publicada else None,
                )
            )
            for documento in documentos:  # de uno en uno: el ZIP va antes que su hijo
                conexion.execute(insert(tablas["documentos"]).values(documento))
            conexion.execute(
                insert(tablas["rechazos_zip"]).values(
                    **propio,
                    id=uuid4(),
                    documento_id=ids["zip"],
                    ambito_id=licitacion_id,
                    orden=0,
                    ruta_interna=ENTRADA_RECHAZADA,
                    causa="formato_no_admitido",
                )
            )
            conexion.execute(insert(tablas["lecturas"]), lecturas)
            conexion.execute(insert(tablas["extracciones"]), extracciones)
            for trabajo in trabajos:
                conexion.execute(insert(tablas["trabajos"]).values(trabajo))
    finally:
        motor.dispose()
    return BorradorSembrado(licitacion_id=licitacion_id, codigo=codigo, documentos=ids)


def main(argumentos: list[str] | None = None) -> None:
    """Imprime en una línea el JSON de lo sembrado."""
    analizador = argparse.ArgumentParser(prog="tests.e2e.sembrado")
    ordenes = analizador.add_subparsers(dest="orden", required=True)
    ordenes.add_parser("licitacion-con-requisitos").add_argument("--n", type=int, default=250)
    ordenes.add_parser("borrador-documentos").add_argument("--publicada", action="store_true")
    opciones = analizador.parse_args(argumentos)
    sembrada: LicitacionSembrada | BorradorSembrado
    if opciones.orden == "borrador-documentos":
        sembrada = sembrar_borrador_documentos(Config(), publicada=opciones.publicada)
    else:
        sembrada = sembrar_licitacion_con_requisitos(Config(), n=opciones.n)
    print(json.dumps(asdict(sembrada), default=str))  # noqa: T201


if __name__ == "__main__":
    main()
