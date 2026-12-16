"""Aceptación de confirmar e iniciar el análisis (EBI-98, change `confirmar-analisis`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface` y «Respuestas de la lectura en frío»).

Supuestos de interfaz que fija este archivo, además de los del design:
- El contenedor se construye con `etapas={"lectura", "extraccion", "validacion", "indexacion", "valoracion"}`. El
  valorador por defecto es `ValoradorFijo({})`; las pruebas asignan `contenedor.valorador` con un espía propio que
  cumple el `Protocol` `Valorador` (`valorar(requisito, documento_ids, contexto)`) y registra cada llamada. El
  `requisito` que recibe tiene `requisito_id` (UUID o texto) y `documento_ids` es la lista de vínculos fijados.
- `POST …/confirmar` y `GET …/resultados` se prueban con la petición HTTP primero; los módulos nuevos
  (`secopilot.servicios.valoracion`, `secopilot.dominio.cumplimiento`) se importan después, dentro de la prueba.
- `Resultado` tiene exactamente las claves de la respuesta 4 del design. `cita_requisito` y `cita_evidencia` son
  `{documento_id, pagina, texto}`. Antes de drenar, `estado`, `origen`, `motivo`, `explicacion`,
  `cita_evidencia` y `confianza` son `null` y `subcondiciones` es `[]`.
- Con la postulación en borrador `GET …/resultados` da `{"elementos": [], "total": 0}` (el design no lo fija).
- Los resultados se ordenan de forma estable entre llamadas (la paginación no repite ni omite elementos).
- Una excepción que no es `FalloModelo` se reintenta `umbrales.intentos_max` veces y el resultado queda `no_analizado`
  con `origen: "regla"` y un `motivo` no vacío (su valor exacto no está fijado).
- Los errores se identifican por el final de `type`, como en el resto de historias.
"""

import importlib
from collections.abc import Callable
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_SINT_A, licitacion_publicada_s1
from tests.fabricas.pdf import REQUISITO_EXISTENCIA_S1_11, REQUISITO_EXPERIENCIA_S1_11

RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
CLAVES_RESULTADO = {
    "requisito_id",
    "texto_literal",
    "tipo",
    "categoria",
    "estado",
    "origen",
    "motivo",
    "explicacion",
    "cita_requisito",
    "cita_evidencia",
    "confianza",
    "subcondiciones",
}
CLAVES_CITA = {"documento_id", "pagina", "texto"}
INEXISTENTE = "00000000-0000-4000-8000-0000000000ff"


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria con las etapas de la historia; el helper pone el cliente simulado."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B
    from tests.rutas import RAIZ

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
        ia = importlib.import_module("secopilot.ia.modelo")
    except ImportError:
        return None
    cliente = ia.ClienteValidado(ia.ClienteSimulado([]), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml")
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion", "indexacion", "valoracion"})
    instancia.cliente_modelo = cliente
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


@pytest.fixture
def publicada(contenedor: Any, cliente_admin: Any) -> str:
    return licitacion_publicada_s1(contenedor, cliente_admin)


def _fabrica(nombre: str) -> bytes:
    try:
        modulo = importlib.import_module("tests.fabricas.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.pdf`: {error}")
    contenido: bytes = getattr(modulo, nombre)()
    return contenido


def _drenar(contenedor: Any) -> None:
    try:
        worker = importlib.import_module("secopilot.trabajos.worker")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.trabajos.worker`: {error}")
    worker.drenar(contenedor)


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _problema(respuesta: Any, estado: int, tipo: str) -> dict[str, Any]:
    assert respuesta.status_code == estado, f"se esperaba {estado} `{tipo}` y devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["type"].endswith(f"/{tipo}"), f"problema {cuerpo['type']}"
    return cuerpo


def _cargar_procesado(cliente: Any, contenedor: Any, nombre: str, contenido: bytes) -> str:
    partes = [("archivos", (nombre, contenido, "application/octet-stream"))]
    respuesta = cliente.post(RUTA_REPOSITORIO, files=partes)
    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    documento_id = str(respuesta.json()["guardados"][0]["id"])
    _drenar(contenedor)
    listado = cliente.get(RUTA_REPOSITORIO).json()["elementos"]
    assert {str(e["id"]): e["estado"] for e in listado}[documento_id] == "procesado"
    return documento_id


def _requisito_ids(cliente: Any, licitacion_id: str) -> dict[str, str]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    return {_normalizado(r["texto_literal"]): str(r["id"]) for r in respuesta.json()["elementos"]}


def _ruta_evidencias(postulacion_id: str, requisito_id: str) -> str:
    return f"{RUTA_POSTULACIONES}/{postulacion_id}/requisitos/{requisito_id}/evidencias"


def _abrir(cliente: Any, licitacion_id: str) -> str:
    respuesta = cliente.post(RUTA_POSTULACIONES, json={"licitacion_id": licitacion_id})
    assert respuesta.status_code in (200, 201), f"aplicar devolvió {respuesta.status_code}"
    return str(respuesta.json()["id"])


class Preparada:
    """Postulación de `SINT-A` con la existencia vinculada (documento procesado) y la experiencia sin evidencias."""

    def __init__(self, postulacion_id: str, documento_id: str, existencia_id: str, experiencia_id: str) -> None:
        self.id = postulacion_id
        self.documento_id = documento_id
        self.existencia_id = existencia_id
        self.experiencia_id = experiencia_id


@pytest.fixture
def preparada(cliente_sint_a: Any, contenedor: Any, publicada: str) -> Preparada:
    documento_id = _cargar_procesado(
        cliente_sint_a, contenedor, "SINT-existencia.pdf", _fabrica("certificado_existencia_sint_a")
    )
    postulacion_id = _abrir(cliente_sint_a, publicada)
    ids = _requisito_ids(cliente_sint_a, publicada)
    existencia_id = ids[_normalizado(REQUISITO_EXISTENCIA_S1_11)]
    experiencia_id = ids[_normalizado(REQUISITO_EXPERIENCIA_S1_11)]
    vinculo = cliente_sint_a.put(
        _ruta_evidencias(postulacion_id, existencia_id), json={"documento_ids": [documento_id]}
    )
    assert vinculo.status_code == 200, f"el PUT devolvió {vinculo.status_code}"
    return Preparada(postulacion_id, documento_id, existencia_id, experiencia_id)


def _confirmar(cliente: Any, postulacion_id: str) -> Any:
    return cliente.post(f"{RUTA_POSTULACIONES}/{postulacion_id}/confirmar")


def _confirmada(cliente: Any, postulacion_id: str) -> str:
    respuesta = _confirmar(cliente, postulacion_id)
    assert respuesta.status_code == 202, f"confirmar devolvió {respuesta.status_code}"
    return str(respuesta.json()["ejecucion_id"])


def _resultados(cliente: Any, postulacion_id: str, **params: int) -> dict[str, Any]:
    respuesta = cliente.get(f"{RUTA_POSTULACIONES}/{postulacion_id}/resultados", params=params)
    assert respuesta.status_code == 200, f"los resultados devolvieron {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _por_requisito(cuerpo: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["requisito_id"]): r for r in cuerpo["elementos"]}


def _estado_postulacion(cliente: Any, postulacion_id: str) -> str:
    respuesta = cliente.get(f"{RUTA_POSTULACIONES}/{postulacion_id}")
    assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
    return str(respuesta.json()["estado"])


def _espia(contenedor: Any, preparada: Preparada, *, falla: Exception | None = None) -> Any:
    """Asigna a `contenedor.valorador` un valorador espía.

    Registra `(requisito_id, documento_ids)` de cada llamada. Si `falla` es `None` valora como `cumple` el requisito de
    existencia, con la cita de su documento, y lanza `FalloModelo("sin_valoracion")` para cualquier otro; si no, lanza
    siempre `falla`.
    """
    valoracion = importlib.import_module("secopilot.servicios.valoracion")
    cumplimiento = importlib.import_module("secopilot.dominio.cumplimiento")
    modelo = importlib.import_module("secopilot.ia.modelo")
    from uuid import UUID

    class Espia:
        def __init__(self) -> None:
            self.llamadas: list[tuple[str, list[str]]] = []

        def valorar(self, requisito: Any, documento_ids: list[Any], contexto: Any) -> Any:
            self.llamadas.append((str(requisito.requisito_id), [str(d) for d in documento_ids]))
            if falla is not None:
                raise falla
            if str(requisito.requisito_id) != preparada.existencia_id:
                raise modelo.FalloModelo("sin_valoracion", prompt_id="-", huella="-")
            return valoracion.Valoracion(
                estado=cumplimiento.EstadoCumplimiento.cumple,
                explicacion="SINT el certificado acredita la existencia",
                cita_evidencia=cumplimiento.Cita(UUID(preparada.documento_id), 1, "SINT certificado de existencia"),
                confianza=0.9,
                subcondiciones=[],
            )

    espia = Espia()
    contenedor.valorador = espia
    return espia


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_postulacion_confirmada(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    respuesta = _confirmar(cliente_sint_a, preparada.id)

    assert respuesta.status_code == 202, f"confirmar devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert set(cuerpo) == {"ejecucion_id"}
    assert cuerpo["ejecucion_id"]
    assert _estado_postulacion(cliente_sint_a, preparada.id) == "enviada"


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_la_postulacion_enviada_esta_en_solo_lectura(
    cliente_sint_a: Any, contenedor: Any, preparada: Preparada
) -> None:
    _confirmada(cliente_sint_a, preparada.id)

    asociar = cliente_sint_a.put(
        _ruta_evidencias(preparada.id, preparada.experiencia_id), json={"documento_ids": [preparada.documento_id]}
    )
    partes = [("archivos", ("SINT-experiencia.pdf", _fabrica("certificado_experiencia_sint_a"), "application/pdf"))]
    subir = cliente_sint_a.post(_ruta_evidencias(preparada.id, preparada.experiencia_id), files=partes)
    quitar = cliente_sint_a.put(_ruta_evidencias(preparada.id, preparada.existencia_id), json={"documento_ids": []})

    _problema(asociar, 409, "postulacion-enviada")
    _problema(subir, 409, "postulacion-enviada")
    _problema(quitar, 409, "postulacion-enviada")
    detalle = cliente_sint_a.get(f"{RUTA_POSTULACIONES}/{preparada.id}").json()
    assert detalle["estado"] == "enviada"
    assert detalle["sin_evidencia"] == 1


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_confirmar_dos_veces(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    _confirmada(cliente_sint_a, preparada.id)

    segunda = _confirmar(cliente_sint_a, preparada.id)

    _problema(segunda, 409, "postulacion-enviada")
    # No se crean resultados de más: sigue habiendo uno por requisito.
    assert _resultados(cliente_sint_a, preparada.id)["total"] == 2


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_confirmar_una_postulacion_ajena_o_inexistente(
    cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any, preparada: Preparada
) -> None:
    _problema(_confirmar(cliente_sint_b, preparada.id), 404, "postulacion-no-encontrada")
    _problema(_confirmar(cliente_sint_a, INEXISTENTE), 404, "postulacion-no-encontrada")
    assert _estado_postulacion(cliente_sint_a, preparada.id) == "borrador"


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_administracion_no_confirma(
    cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, preparada: Preparada
) -> None:
    _problema(_confirmar(cliente_admin, preparada.id), 403, "perfil-no-autorizado")
    assert _estado_postulacion(cliente_sint_a, preparada.id) == "borrador"


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_confirmar_fija_un_resultado_vacio_por_requisito(
    cliente_sint_a: Any, contenedor: Any, preparada: Preparada
) -> None:
    _confirmada(cliente_sint_a, preparada.id)

    cuerpo = _resultados(cliente_sint_a, preparada.id)

    assert cuerpo["total"] == 2
    por_requisito = _por_requisito(cuerpo)
    assert set(por_requisito) == {preparada.existencia_id, preparada.experiencia_id}
    textos = {_normalizado(r["texto_literal"]) for r in cuerpo["elementos"]}
    assert textos == {_normalizado(REQUISITO_EXISTENCIA_S1_11), _normalizado(REQUISITO_EXPERIENCIA_S1_11)}
    for resultado in cuerpo["elementos"]:
        assert set(resultado) == CLAVES_RESULTADO
        # El trabajo aún no corrió: nada decidido, solo la cita del requisito.
        for clave in ("estado", "origen", "motivo", "explicacion", "cita_evidencia", "confianza"):
            assert resultado[clave] is None, f"`{clave}` debe ser null antes de drenar"
        assert resultado["subcondiciones"] == []
        assert set(resultado["cita_requisito"]) == CLAVES_CITA


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:postulacion-confirmada")
def test_los_vinculos_quedan_fijados_al_confirmar(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    espia = _espia(contenedor, preparada)

    _drenar(contenedor)

    # El valorador recibe exactamente los documentos vinculados al confirmar, y solo para el requisito con evidencias.
    assert espia.llamadas == [(preparada.existencia_id, [preparada.documento_id])]


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:requisitos-sin-evidencia-antes-de-confirmar")
def test_requisitos_sin_evidencia_antes_de_confirmar(cliente_sint_a: Any, preparada: Preparada) -> None:
    respuesta = cliente_sint_a.get(f"{RUTA_POSTULACIONES}/{preparada.id}")

    assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "borrador"
    assert cuerpo["sin_evidencia"] == 1
    por_texto = {_normalizado(r["texto_literal"]): r["evidencias"] for r in cuerpo["requisitos"]}
    assert por_texto[_normalizado(REQUISITO_EXPERIENCIA_S1_11)] == []


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("confirmar-analisis:requisito-sin-evidencias")
def test_requisito_sin_evidencias(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    espia = _espia(contenedor, preparada)

    _drenar(contenedor)

    resultado = _por_requisito(_resultados(cliente_sint_a, preparada.id))[preparada.experiencia_id]
    assert resultado["estado"] == "sin_evidencia"
    assert resultado["origen"] == "regla"
    assert resultado["cita_evidencia"] is None
    assert preparada.experiencia_id not in [requisito for requisito, _ in espia.llamadas]


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("confirmar-analisis:requisito-sin-evidencias")
def test_requisito_con_evidencias_valorado_por_el_valorador(
    cliente_sint_a: Any, contenedor: Any, preparada: Preparada
) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    _espia(contenedor, preparada)

    _drenar(contenedor)

    resultado = _por_requisito(_resultados(cliente_sint_a, preparada.id))[preparada.existencia_id]
    assert set(resultado) == CLAVES_RESULTADO
    assert resultado["estado"] == "cumple"
    assert resultado["origen"] == "ia"
    assert resultado["explicacion"] == "SINT el certificado acredita la existencia"
    assert resultado["confianza"] == pytest.approx(0.9)
    assert resultado["subcondiciones"] == []
    cita = resultado["cita_evidencia"]
    assert set(cita) == CLAVES_CITA
    assert str(cita["documento_id"]) == preparada.documento_id
    assert cita["pagina"] == 1
    assert cita["texto"] == "SINT certificado de existencia"


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("confirmar-analisis:valoracion-fallida")
def test_valoracion_fallida_con_el_valorador_por_defecto(
    cliente_sint_a: Any, contenedor: Any, preparada: Preparada
) -> None:
    _confirmada(cliente_sint_a, preparada.id)

    _drenar(contenedor)  # `ValoradorFijo({})` lanza `FalloModelo("sin_valoracion")`

    por_requisito = _por_requisito(_resultados(cliente_sint_a, preparada.id))
    fallido = por_requisito[preparada.existencia_id]
    assert fallido["estado"] == "no_analizado"
    assert fallido["origen"] == "regla"
    assert fallido["motivo"] == "modelo:sin_valoracion"
    assert fallido["cita_evidencia"] is None
    # El fallo de uno no arrastra al requisito sin evidencias: lo decide la regla.
    assert por_requisito[preparada.experiencia_id]["estado"] == "sin_evidencia"


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("confirmar-analisis:valoracion-fallida")
def test_valoracion_fallida_en_todos_los_intentos(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    espia = _espia(contenedor, preparada, falla=RuntimeError("SINT caída"))

    _drenar(contenedor)

    # Una excepción que no es `FalloModelo` se reintenta hasta `intentos_max` antes de dar el requisito por fallido.
    assert [r for r, _ in espia.llamadas] == [preparada.existencia_id] * contenedor.umbrales.intentos_max
    resultado = _por_requisito(_resultados(cliente_sint_a, preparada.id))[preparada.existencia_id]
    assert resultado["estado"] == "no_analizado"
    assert resultado["origen"] == "regla"
    assert resultado["motivo"]
    assert resultado["cita_evidencia"] is None


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:resultado-en-otra-sesion")
def test_resultado_en_otra_sesion(
    cliente_sint_a: Any, nuevo_cliente: Callable[[], Any], contenedor: Any, preparada: Preparada
) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    _espia(contenedor, preparada)
    _drenar(contenedor)
    assert cliente_sint_a.delete("/api/v1/sesion").status_code == 204

    nuevo = nuevo_cliente()
    entrada = nuevo.post("/api/v1/sesion", json={"usuario": "SINT-A", "clave": CLAVE_SINT_A})
    assert entrada.status_code == 200, f"el nuevo inicio de sesión devolvió {entrada.status_code}"
    cuerpo = _resultados(nuevo, preparada.id)

    assert cuerpo["total"] == 2
    por_requisito = _por_requisito(cuerpo)
    assert set(por_requisito) == {preparada.existencia_id, preparada.experiencia_id}
    assert por_requisito[preparada.existencia_id]["estado"] == "cumple"
    assert por_requisito[preparada.existencia_id]["origen"] == "ia"
    assert por_requisito[preparada.experiencia_id]["estado"] == "sin_evidencia"
    assert por_requisito[preparada.experiencia_id]["origen"] == "regla"
    for resultado in cuerpo["elementos"]:
        assert set(resultado) == CLAVES_RESULTADO
        cita = resultado["cita_requisito"]
        assert set(cita) == CLAVES_CITA
        assert cita["pagina"] >= 1
        assert cita["texto"]
        assert cita["documento_id"]


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:resultado-en-otra-sesion")
def test_los_resultados_son_privados_de_la_empresa(
    cliente_sint_a: Any, cliente_sint_b: Any, cliente_admin: Any, contenedor: Any, preparada: Preparada
) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    ruta = f"{RUTA_POSTULACIONES}/{preparada.id}/resultados"

    _problema(cliente_sint_b.get(ruta), 404, "postulacion-no-encontrada")
    _problema(cliente_sint_a.get(f"{RUTA_POSTULACIONES}/{INEXISTENTE}/resultados"), 404, "postulacion-no-encontrada")
    _problema(cliente_admin.get(ruta), 403, "perfil-no-autorizado")


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:resultado-en-otra-sesion")
def test_los_resultados_se_paginan(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    _confirmada(cliente_sint_a, preparada.id)
    _espia(contenedor, preparada)
    _drenar(contenedor)

    primera = _resultados(cliente_sint_a, preparada.id, limite=1, desplazamiento=0)
    segunda = _resultados(cliente_sint_a, preparada.id, limite=1, desplazamiento=1)
    tercera = _resultados(cliente_sint_a, preparada.id, limite=1, desplazamiento=2)

    assert primera["total"] == segunda["total"] == tercera["total"] == 2
    assert len(primera["elementos"]) == 1
    assert len(segunda["elementos"]) == 1
    assert tercera["elementos"] == []
    assert {primera["elementos"][0]["requisito_id"], segunda["elementos"][0]["requisito_id"]} == {
        preparada.existencia_id,
        preparada.experiencia_id,
    }


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:resultado-en-otra-sesion")
def test_sin_confirmar_no_hay_resultados(cliente_sint_a: Any, preparada: Preparada) -> None:
    # Hallazgo: el design no fija este caso; se supone lista vacía y total 0 con la postulación en borrador.
    assert _resultados(cliente_sint_a, preparada.id) == {"elementos": [], "total": 0}


@pytest.mark.fr("FR-32")
@pytest.mark.scenario("confirmar-analisis:evidencias-en-proceso")
def test_evidencias_en_proceso(cliente_sint_a: Any, contenedor: Any, preparada: Preparada) -> None:
    partes = [("archivos", ("SINT-experiencia.pdf", _fabrica("certificado_experiencia_sint_a"), "application/pdf"))]
    subida = cliente_sint_a.post(_ruta_evidencias(preparada.id, preparada.experiencia_id), files=partes)
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"

    respuesta = _confirmar(cliente_sint_a, preparada.id)

    _problema(respuesta, 409, "evidencias-en-proceso")
    assert _estado_postulacion(cliente_sint_a, preparada.id) == "borrador"
    assert _resultados(cliente_sint_a, preparada.id)["total"] == 0

    # Una vez procesada la evidencia, confirmar sí se puede.
    _drenar(contenedor)
    assert _confirmar(cliente_sint_a, preparada.id).status_code == 202
    assert _estado_postulacion(cliente_sint_a, preparada.id) == "enviada"
