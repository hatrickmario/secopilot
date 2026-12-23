"""Aceptación de quitar evidencias y de la evidencia ilegible (EBI-142, change `quitar-evidencia`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface`, `## Decisions` y «Respuestas de la
lectura en frío»).

Supuestos de interfaz, además de los del design:
- El contenedor tiene las etapas `lectura`, `extraccion`, `validacion` e `indexacion`; la valoración no corre.
- La lectura fallida se provoca con `pdf_ilegible()` (con un sufijo para tener documentos distintos) y la indexación
  fallida con un embebedor que siempre falla para el certificado de experiencia, como en `indexar-repositorio`.
- El orden de la lista solo se exige en la respuesta del `PUT`; en `GET /postulaciones/{p}` se compara como conjunto.
- Un documento vinculado a dos requisitos aparece una sola vez en `documento_ids` del 409.
"""

import importlib
from typing import Any

import pytest

from tests.aceptacion.conftest import licitacion_publicada_s1
from tests.fabricas.pdf import (
    REQUISITO_EXISTENCIA_S1_11,
    REQUISITO_EXPERIENCIA_S1_11,
    certificado_existencia_sint_a,
    certificado_experiencia_sint_a,
    pdf_ilegible,
    pliego_sint,
)

RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
MARCA_EXPERIENCIA = "SINT-C-001"


class _EmbebedorQueFalla:
    """El determinista, salvo para los textos del certificado de experiencia, que fallan siempre."""

    def __init__(self) -> None:
        self._base = importlib.import_module("secopilot.ia.embebedor").EmbebedorDeterminista()
        self.dimension = self._base.dimension

    def embeber(self, textos: list[str]) -> list[list[float]]:
        if any(MARCA_EXPERIENCIA in texto for texto in textos):
            raise RuntimeError("SINT-fallo del embebedor")
        vectores: list[list[float]] = self._base.embeber(textos)
        return vectores


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria de la lista de pruebas; el helper de la licitación pone el cliente simulado."""
    from tests.aceptacion.conftest import (
        CLAVE_ADMIN,
        CLAVE_SINT_A,
        CLAVE_SINT_B,
        EMPRESA_SINT_A,
        EMPRESA_SINT_B,
    )

    modulo = importlib.import_module("secopilot.servicios.contenedor")
    instancia = modulo.Contenedor.en_memoria(
        etapas={"lectura", "extraccion", "validacion", "indexacion"}, embebedor=_EmbebedorQueFalla()
    )
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


class Caso:
    """Postulación en borrador de `SINT-A` sobre la licitación publicada, con sus dos requisitos y sin evidencias."""

    def __init__(self, cliente: Any, contenedor: Any, licitacion_id: str) -> None:
        self.cliente = cliente
        self.contenedor = contenedor
        abierta = cliente.post(RUTA_POSTULACIONES, json={"licitacion_id": licitacion_id})
        assert abierta.status_code == 201, f"aplicar devolvió {abierta.status_code}"
        self.id = str(abierta.json()["id"])
        listado = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
        assert listado.status_code == 200
        ids = {" ".join(r["texto_literal"].split()): str(r["id"]) for r in listado.json()["elementos"]}
        self.existencia = ids[" ".join(REQUISITO_EXISTENCIA_S1_11.split())]
        self.experiencia = ids[" ".join(REQUISITO_EXPERIENCIA_S1_11.split())]

    def drenar(self) -> None:
        importlib.import_module("secopilot.trabajos.worker").drenar(self.contenedor)

    def ruta(self, requisito_id: str) -> str:
        return f"{RUTA_POSTULACIONES}/{self.id}/requisitos/{requisito_id}/evidencias"

    def poner(self, requisito_id: str, documento_ids: list[str]) -> Any:
        return self.cliente.put(self.ruta(requisito_id), json={"documento_ids": documento_ids})

    def guardar(self, requisito_id: str, documento_ids: list[str]) -> None:
        """`PUT` que debe aceptarse y devolver exactamente `documento_ids`."""
        respuesta = self.poner(requisito_id, documento_ids)
        assert respuesta.status_code == 200, f"el PUT devolvió {respuesta.status_code}: {respuesta.text}"
        assert respuesta.json() == {"documento_ids": documento_ids}

    def cargar(self, nombre: str, contenido: bytes) -> str:
        """Carga al repositorio sin drenar: el documento queda `en_cola`."""
        partes = [("archivos", (nombre, contenido, "application/octet-stream"))]
        respuesta = self.cliente.post(RUTA_REPOSITORIO, files=partes)
        assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
        return str(respuesta.json()["guardados"][0]["id"])

    def subir(self, requisito_id: str, nombre: str, contenido: bytes) -> str:
        """Evidencia nueva con `POST …/evidencias`: se vincula antes de leerse."""
        partes = [("archivos", (nombre, contenido, "application/octet-stream"))]
        respuesta = self.cliente.post(self.ruta(requisito_id), files=partes)
        assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
        assert respuesta.json()["rechazados"] == []
        return str(respuesta.json()["guardados"][0]["id"])

    def evidencias(self) -> dict[str, list[str]]:
        """`{requisito_id: [documento_id] ordenados}` del detalle de la postulación."""
        respuesta = self.cliente.get(f"{RUTA_POSTULACIONES}/{self.id}")
        assert respuesta.status_code == 200
        return {str(r["requisito_id"]): sorted(map(str, r["evidencias"])) for r in respuesta.json()["requisitos"]}

    def detalle(self) -> dict[str, Any]:
        respuesta = self.cliente.get(f"{RUTA_POSTULACIONES}/{self.id}")
        assert respuesta.status_code == 200
        cuerpo: dict[str, Any] = respuesta.json()
        return cuerpo

    def repositorio(self) -> dict[str, dict[str, Any]]:
        respuesta = self.cliente.get(RUTA_REPOSITORIO)
        assert respuesta.status_code == 200
        return {str(e["id"]): e for e in respuesta.json()["elementos"]}

    def confirmar(self) -> Any:
        return self.cliente.post(f"{RUTA_POSTULACIONES}/{self.id}/confirmar")


@pytest.fixture
def caso(contenedor: Any, cliente_admin: Any, cliente_sint_a: Any) -> Caso:
    return Caso(cliente_sint_a, contenedor, licitacion_publicada_s1(contenedor, cliente_admin))


def _problema(respuesta: Any, estado: int, tipo: str) -> dict[str, Any]:
    assert respuesta.status_code == estado, f"se esperaba {estado} `{tipo}` y devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["type"].endswith(f"/{tipo}"), f"problema {cuerpo['type']}"
    return cuerpo


def _procesados(caso: Caso) -> tuple[str, str]:
    """Carga los dos certificados y los deja `procesado`."""
    existencia = caso.cargar("SINT-existencia.pdf", certificado_existencia_sint_a())
    experiencia = caso.cargar("SINT-experiencia.pdf", pliego_sint(texto="SINT soporte de experiencia"))
    caso.drenar()
    estados = {i: d["estado"] for i, d in caso.repositorio().items()}
    assert estados == {existencia: "procesado", experiencia: "procesado"}
    return existencia, experiencia


def _ilegible(numero: int) -> bytes:
    return pdf_ilegible() + f"SINT-{numero}".encode()


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:quitar-una-evidencia")
def test_quitar_una_evidencia(caso: Caso) -> None:
    primero, segundo = _procesados(caso)
    caso.guardar(caso.existencia, [primero, segundo])
    caso.guardar(caso.experiencia, [primero])

    caso.guardar(caso.existencia, [segundo])

    # Solo cambia el requisito pedido: el mismo documento sigue en el otro.
    assert caso.evidencias() == {caso.existencia: [segundo], caso.experiencia: [primero]}


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:quitar-una-evidencia")
def test_una_lista_vacia_quita_todas_las_evidencias(caso: Caso) -> None:
    primero, segundo = _procesados(caso)
    caso.guardar(caso.existencia, [primero, segundo])
    assert caso.detalle()["sin_evidencia"] == 1

    caso.guardar(caso.existencia, [])

    assert caso.evidencias() == {caso.existencia: [], caso.experiencia: []}
    assert caso.detalle()["sin_evidencia"] == 2


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:quitar-una-evidencia")
def test_la_respuesta_va_en_el_orden_pedido_y_sin_repetidos(caso: Caso) -> None:
    primero, segundo = _procesados(caso)

    for pedido, esperado in (
        ([primero, segundo, primero], [primero, segundo]),
        ([segundo, primero, segundo], [segundo, primero]),
        ([segundo, segundo], [segundo]),
    ):
        respuesta = caso.poner(caso.existencia, pedido)

        assert respuesta.status_code == 200, f"el PUT de {pedido} devolvió {respuesta.status_code}"
        assert respuesta.json() == {"documento_ids": esperado}
        assert caso.evidencias()[caso.existencia] == sorted(esperado)


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:quitar-una-evidencia")
def test_un_documento_nuevo_no_vinculable_no_quita_nada(caso: Caso) -> None:
    primero, segundo = _procesados(caso)
    ilegible = caso.cargar("SINT-ilegible.pdf", _ilegible(1))
    caso.drenar()
    en_cola = caso.cargar("SINT-pendiente.pdf", pliego_sint(texto="SINT pendiente de leer"))
    caso.guardar(caso.existencia, [primero, segundo])

    pendiente = caso.poner(caso.existencia, [segundo, en_cola])
    fallido = caso.poner(caso.existencia, [ilegible])

    assert _problema(pendiente, 409, "documento-no-vinculable")["estado"] == "en_cola"
    assert _problema(fallido, 409, "documento-no-vinculable")["estado"] == "error_lectura"
    assert caso.evidencias()[caso.existencia] == sorted([primero, segundo])


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:quitar-una-evidencia")
def test_una_evidencia_ya_vinculada_puede_seguir_en_la_lista_aunque_no_sea_legible(caso: Caso) -> None:
    primero, _ = _procesados(caso)
    ilegible = caso.subir(caso.existencia, "SINT-ilegible.pdf", _ilegible(1))
    caso.drenar()
    assert caso.poner(caso.existencia, [ilegible, primero]).status_code == 200

    caso.guardar(caso.existencia, [ilegible])

    assert caso.evidencias()[caso.existencia] == [ilegible]


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:quitar-una-evidencia")
def test_otra_empresa_no_quita_evidencias(caso: Caso, cliente_sint_b: Any) -> None:
    # Ya se cumple en `master`: fija que el reemplazo no abre la postulación a otra empresa.
    primero, _ = _procesados(caso)
    caso.guardar(caso.existencia, [primero])

    respuesta = cliente_sint_b.put(caso.ruta(caso.existencia), json={"documento_ids": []})

    _problema(respuesta, 404, "postulacion-no-encontrada")
    assert caso.evidencias()[caso.existencia] == [primero]


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:el-documento-sigue-en-el-repositorio")
def test_el_documento_sigue_en_el_repositorio(caso: Caso) -> None:
    primero, _ = _procesados(caso)
    caso.guardar(caso.existencia, [primero])
    antes = caso.repositorio()

    caso.guardar(caso.existencia, [])

    despues = caso.repositorio()
    assert set(despues) == set(antes)
    assert despues[primero]["estado"] == antes[primero]["estado"] == "procesado"
    # Sigue sirviendo como evidencia sin volver a cargarlo.
    caso.guardar(caso.experiencia, [primero])


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("quitar-evidencia:postulacion-enviada")
def test_postulacion_enviada(caso: Caso) -> None:
    # Ya se cumple en `master`: fija que el reemplazo no alcanza a las postulaciones enviadas.
    primero, segundo = _procesados(caso)
    caso.guardar(caso.existencia, [primero, segundo])
    confirmada = caso.confirmar()
    assert confirmada.status_code == 202, f"confirmar devolvió {confirmada.status_code}"

    for lista in ([], [segundo]):
        _problema(caso.poner(caso.existencia, lista), 409, "postulacion-enviada")

    assert caso.evidencias()[caso.existencia] == sorted([primero, segundo])


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("quitar-evidencia:confirmar-con-una-evidencia-ilegible")
def test_confirmar_con_una_evidencia_ilegible(caso: Caso) -> None:
    primero, _ = _procesados(caso)
    caso.guardar(caso.existencia, [primero])
    ilegible = caso.subir(caso.experiencia, "SINT-ilegible.pdf", _ilegible(1))
    caso.drenar()
    assert caso.repositorio()[ilegible]["estado"] == "error_lectura"

    respuesta = caso.confirmar()

    cuerpo = _problema(respuesta, 409, "evidencia-ilegible")
    assert cuerpo["documento_ids"] == [ilegible]
    assert caso.detalle()["estado"] == "borrador"


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("quitar-evidencia:confirmar-con-una-evidencia-ilegible")
def test_la_evidencia_ilegible_gana_a_la_que_esta_en_proceso(caso: Caso) -> None:
    ilegible = caso.subir(caso.existencia, "SINT-ilegible.pdf", _ilegible(1))
    caso.drenar()
    en_cola = caso.subir(caso.experiencia, "SINT-pendiente.pdf", pliego_sint(texto="SINT pendiente de leer"))
    assert caso.repositorio()[en_cola]["estado"] == "en_cola"

    respuesta = caso.confirmar()

    # Solo se nombra la ilegible: la que está en cola no exige nada de la empresa.
    assert _problema(respuesta, 409, "evidencia-ilegible")["documento_ids"] == [ilegible]
    assert caso.detalle()["estado"] == "borrador"


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("quitar-evidencia:confirmar-con-una-evidencia-ilegible")
def test_documento_ids_incluye_indexacion_fallida_y_va_ordenado_por_id(caso: Caso) -> None:
    sin_indice = caso.cargar("SINT-experiencia.pdf", certificado_experiencia_sint_a())
    ilegibles = [caso.cargar(f"SINT-ilegible-{n}.pdf", _ilegible(n)) for n in range(1, 5)]
    caso.drenar()
    estados = {i: d["estado"] for i, d in caso.repositorio().items()}
    assert estados[sin_indice] == "indexacion_fallida"
    assert [estados[i] for i in ilegibles] == ["error_lectura"] * 4
    # Ya en `error_lectura` o `indexacion_fallida` no se vinculan con `PUT`: se suben de nuevo y se deduplican.
    subidos = [caso.subir(caso.existencia, "SINT-experiencia.pdf", certificado_experiencia_sint_a())]
    for n in sorted(range(1, 5), key=lambda n: ilegibles[n - 1], reverse=True):
        subidos.append(caso.subir(caso.existencia, f"SINT-ilegible-{n}.pdf", _ilegible(n)))
    assert sorted(subidos) == sorted([sin_indice, *ilegibles])
    # El mismo documento en los dos requisitos se nombra una vez.
    caso.subir(caso.experiencia, "SINT-ilegible-1.pdf", _ilegible(1))

    respuesta = caso.confirmar()

    assert _problema(respuesta, 409, "evidencia-ilegible")["documento_ids"] == sorted([sin_indice, *ilegibles])


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("quitar-evidencia:confirmar-tras-quitar-la-evidencia-ilegible")
def test_confirmar_tras_quitar_la_evidencia_ilegible(caso: Caso) -> None:
    primero, _ = _procesados(caso)
    caso.guardar(caso.existencia, [primero])
    ilegible = caso.subir(caso.existencia, "SINT-ilegible.pdf", _ilegible(1))
    caso.drenar()
    assert caso.confirmar().status_code == 409

    caso.guardar(caso.existencia, [primero])
    respuesta = caso.confirmar()

    assert respuesta.status_code == 202, f"confirmar devolvió {respuesta.status_code}: {respuesta.text}"
    assert caso.detalle()["estado"] == "enviada"
    assert caso.evidencias()[caso.existencia] == [primero]
    assert caso.repositorio()[ilegible]["estado"] == "error_lectura"


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("quitar-evidencia:evidencias-en-proceso")
def test_evidencias_en_proceso(caso: Caso) -> None:
    # Escenario MODIFIED de `confirmar-analisis`: sin ilegibles, lo que hay en cola solo hay que esperarlo.
    primero, _ = _procesados(caso)
    caso.guardar(caso.existencia, [primero])
    en_cola = caso.subir(caso.experiencia, "SINT-pendiente.pdf", pliego_sint(texto="SINT pendiente de leer"))
    assert caso.repositorio()[en_cola]["estado"] == "en_cola"

    respuesta = caso.confirmar()

    _problema(respuesta, 409, "evidencias-en-proceso")
    assert caso.detalle()["estado"] == "borrador"
