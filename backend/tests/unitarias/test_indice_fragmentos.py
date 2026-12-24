"""`IndiceFragmentos` en memoria y sobre Qdrant en modo local (sin servidor ni red): mismo contrato (EBI-131, tarea 1.3).

El modo local de `qdrant-client` ejecuta el mismo código de consulta en proceso; la prueba contra el servidor real es de
G2 (`tests/integracion/test_indice_qdrant.py`).
"""

import inspect
from collections.abc import Callable
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import Fragmento, trocear
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.ia.embebedor import EmbebedorDeterminista
from secopilot.persistencia import indice as modulo_indice
from secopilot.persistencia.indice import IndiceFragmentos, IndiceFragmentosMemoria, IndiceFragmentosQdrant

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect:UserWarning")

EMPRESA_A = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
EMPRESA_B = OwnerId(UUID("00000000-0000-4000-8000-00000000000b"))
EXISTENCIA = "Desarrollo, mantenimiento y soporte de software y consultoría en tecnologías de la información"
CONTRATO = "Desarrollo y mantenimiento de un sistema de información para la gestión documental"


def _fragmentos(owner_id: OwnerId, documento_id: UUID, *lineas: str) -> list[Fragmento]:
    bloques = [
        Bloque(uuid4(), documento_id, 1, i, TipoBloque.fila_tabla, linea, (0.0, 0.0, 1.0, 1.0), "p. 1")
        for i, linea in enumerate(lineas)
    ]
    return trocear(bloques, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id)


def _memoria() -> IndiceFragmentos:
    return IndiceFragmentosMemoria(EmbebedorDeterminista())


def _qdrant() -> IndiceFragmentos:
    return IndiceFragmentosQdrant(QdrantClient(":memory:"), "fragmentos", EmbebedorDeterminista())


@pytest.fixture(params=[_memoria, _qdrant], ids=["memoria", "qdrant-local"])
def indice(request: pytest.FixtureRequest) -> IndiceFragmentos:
    fabrica: Callable[[], IndiceFragmentos] = request.param
    return fabrica()


def test_la_rama_lexica_pone_primero_el_fragmento_que_contiene_el_texto(indice: IndiceFragmentos) -> None:
    doc_a, doc_b = uuid4(), uuid4()
    indice.indexar(_fragmentos(EMPRESA_A, doc_a, EXISTENCIA), owner_id=EMPRESA_A)
    indice.indexar(_fragmentos(EMPRESA_A, doc_b, CONTRATO), owner_id=EMPRESA_A)
    resultado = indice.buscar(EXISTENCIA, owner_id=EMPRESA_A)
    assert resultado.lexica[0].payload["documento_id"] == str(doc_a)
    assert resultado.lexica[0].payload["owner_id"] == str(EMPRESA_A)
    assert resultado.lexica[0].payload["owner_type"] == "empresa"
    assert len(resultado.densa) == 2


def test_otra_empresa_no_ve_nada_en_ninguna_rama(indice: IndiceFragmentos) -> None:
    indice.indexar(_fragmentos(EMPRESA_A, uuid4(), EXISTENCIA), owner_id=EMPRESA_A)
    resultado = indice.buscar(EXISTENCIA, owner_id=EMPRESA_B)
    assert resultado.densa == []
    assert resultado.lexica == []


def test_doc_ids_acota_y_una_lista_vacia_no_devuelve_nada(indice: IndiceFragmentos) -> None:
    doc_a, doc_b = uuid4(), uuid4()
    indice.indexar(_fragmentos(EMPRESA_A, doc_a, EXISTENCIA), owner_id=EMPRESA_A)
    indice.indexar(_fragmentos(EMPRESA_A, doc_b, CONTRATO), owner_id=EMPRESA_A)
    solo_b = indice.buscar("desarrollo", owner_id=EMPRESA_A, doc_ids=[str(doc_b)])
    assert {h.payload["documento_id"] for h in solo_b.lexica + solo_b.densa} == {str(doc_b)}
    por_uuid = indice.buscar("desarrollo", owner_id=EMPRESA_A, doc_ids=[doc_b])
    assert {h.payload["documento_id"] for h in por_uuid.lexica} == {str(doc_b)}
    vacio = indice.buscar("desarrollo", owner_id=EMPRESA_A, doc_ids=[])
    assert (vacio.densa, vacio.lexica) == ([], [])


def test_doc_ids_ajeno_no_filtra_el_propietario(indice: IndiceFragmentos) -> None:
    doc = uuid4()
    indice.indexar(_fragmentos(EMPRESA_A, doc, EXISTENCIA), owner_id=EMPRESA_A)
    resultado = indice.buscar(EXISTENCIA, owner_id=EMPRESA_B, doc_ids=[doc])
    assert (resultado.densa, resultado.lexica) == ([], [])


def test_el_limite_acota_cada_rama(indice: IndiceFragmentos) -> None:
    indice.indexar(_fragmentos(EMPRESA_A, uuid4(), *[f"software {i}" for i in range(5)]), owner_id=EMPRESA_A)
    resultado = indice.buscar("software", owner_id=EMPRESA_A, limite=2)
    assert len(resultado.densa) == 2
    assert len(resultado.lexica) == 2


def test_una_consulta_sin_terminos_no_da_rama_lexica(indice: IndiceFragmentos) -> None:
    indice.indexar(_fragmentos(EMPRESA_A, uuid4(), EXISTENCIA), owner_id=EMPRESA_A)
    resultado = indice.buscar("¿?", owner_id=EMPRESA_A)
    assert resultado.lexica == []
    assert len(resultado.densa) == 1


def test_sin_fragmentos_la_busqueda_va_vacia(indice: IndiceFragmentos) -> None:
    resultado = indice.buscar("software", owner_id=EMPRESA_A)
    assert (resultado.densa, resultado.lexica) == ([], [])
    indice.indexar([], owner_id=EMPRESA_A)  # sin fragmentos no hay nada que escribir


def test_indexar_dos_veces_lo_mismo_no_duplica(indice: IndiceFragmentos) -> None:
    fragmentos = _fragmentos(EMPRESA_A, uuid4(), EXISTENCIA, CONTRATO)
    indice.indexar(fragmentos, owner_id=EMPRESA_A)
    indice.indexar(fragmentos, owner_id=EMPRESA_A)
    assert len(indice.buscar("desarrollo", owner_id=EMPRESA_A).lexica) == 2


def test_borrar_quita_solo_el_documento_de_esa_empresa(indice: IndiceFragmentos) -> None:
    doc = uuid4()
    otro = uuid4()
    indice.indexar(_fragmentos(EMPRESA_A, doc, EXISTENCIA), owner_id=EMPRESA_A)
    indice.indexar(_fragmentos(EMPRESA_A, otro, CONTRATO), owner_id=EMPRESA_A)
    indice.indexar(_fragmentos(EMPRESA_B, doc, EXISTENCIA), owner_id=EMPRESA_B)
    indice.borrar(doc, owner_id=EMPRESA_A)
    restantes = indice.buscar("desarrollo", owner_id=EMPRESA_A).lexica
    assert {h.payload["documento_id"] for h in restantes} == {str(otro)}
    assert indice.buscar("desarrollo", owner_id=EMPRESA_B).lexica  # el de la otra empresa sigue
    indice.borrar(uuid4(), owner_id=EMPRESA_A)  # sin fragmentos, no hace nada


def test_borrar_salvo_conserva_los_ids_dados_y_solo_toca_ese_documento_y_esa_empresa(
    indice: IndiceFragmentos,
) -> None:
    doc = uuid4()
    fragmentos = _fragmentos(EMPRESA_A, doc, EXISTENCIA, CONTRATO)
    indice.indexar(fragmentos, owner_id=EMPRESA_A)
    otro = _fragmentos(
        EMPRESA_A, uuid4(), "certificado de existencia y representación legal", "póliza de seriedad de la oferta"
    )
    indice.indexar(otro, owner_id=EMPRESA_A)
    indice.indexar(_fragmentos(EMPRESA_B, uuid4(), EXISTENCIA, CONTRATO), owner_id=EMPRESA_B)

    indice.borrar_salvo(doc, {fragmentos[0].id}, owner_id=EMPRESA_A)

    propios = indice.buscar("desarrollo", owner_id=EMPRESA_A).lexica
    assert {h.id for h in propios if h.payload["documento_id"] == str(doc)} == {str(fragmentos[0].id)}
    assert indice.buscar("certificado", owner_id=EMPRESA_A).lexica  # el otro documento de la empresa sigue
    assert indice.buscar("desarrollo", owner_id=EMPRESA_B).lexica


def test_borrar_salvo_sin_ids_que_conservar_borra_todo_el_documento(indice: IndiceFragmentos) -> None:
    doc = uuid4()
    indice.indexar(_fragmentos(EMPRESA_A, doc, EXISTENCIA), owner_id=EMPRESA_A)
    indice.borrar_salvo(doc, set(), owner_id=EMPRESA_A)
    assert indice.buscar("desarrollo", owner_id=EMPRESA_A).lexica == []


def test_no_se_escriben_fragmentos_de_otro_propietario(indice: IndiceFragmentos) -> None:
    ajenos = _fragmentos(EMPRESA_B, uuid4(), EXISTENCIA)
    with pytest.raises(ValueError, match="no son del propietario"):
        indice.indexar(ajenos, owner_id=EMPRESA_A)
    assert indice.buscar("desarrollo", owner_id=EMPRESA_B).lexica == []


def test_si_el_embebedor_falla_no_se_escribe_nada(indice: IndiceFragmentos) -> None:
    class Roto:
        dimension = 1024

        def embeber(self, textos: list[str]) -> list[list[float]]:
            raise RuntimeError("SINT-fallo")

    roto = (
        IndiceFragmentosMemoria(Roto())
        if isinstance(indice, IndiceFragmentosMemoria)
        else IndiceFragmentosQdrant(QdrantClient(":memory:"), "x", Roto())
    )
    with pytest.raises(RuntimeError):
        roto.indexar(_fragmentos(EMPRESA_A, uuid4(), EXISTENCIA), owner_id=EMPRESA_A)


def test_la_coleccion_se_crea_una_vez_y_se_reutiliza() -> None:
    cliente = QdrantClient(":memory:")
    primero = IndiceFragmentosQdrant(cliente, "fragmentos", EmbebedorDeterminista())
    primero.indexar(_fragmentos(EMPRESA_A, uuid4(), EXISTENCIA), owner_id=EMPRESA_A)
    segundo = IndiceFragmentosQdrant(cliente, "fragmentos", EmbebedorDeterminista())  # otro proceso: ya existe
    assert segundo.buscar("software", owner_id=EMPRESA_A).lexica
    segundo.close()


def test_el_coseno_de_un_vector_nulo_es_cero() -> None:
    assert modulo_indice._coseno([0.0, 0.0], [1.0, 2.0]) == 0.0


def test_toda_operacion_del_indice_exige_owner_id_de_palabra_clave_sin_valor_por_defecto() -> None:
    for clase in (IndiceFragmentos, IndiceFragmentosMemoria, IndiceFragmentosQdrant):
        metodos = [
            m for n, m in inspect.getmembers(clase, inspect.isfunction) if not n.startswith("_") and n != "close"
        ]
        assert {m.__name__ for m in metodos} >= {"indexar", "borrar", "borrar_salvo", "buscar"}, clase.__name__
        for metodo in metodos:
            parametro = inspect.signature(metodo).parameters.get("owner_id")
            assert parametro is not None, f"{clase.__name__}.{metodo.__name__} no recibe `owner_id`"
            assert parametro.kind is inspect.Parameter.KEYWORD_ONLY, f"{clase.__name__}.{metodo.__name__}"
            assert parametro.default is inspect.Parameter.empty, f"{clase.__name__}.{metodo.__name__}"


def test_la_coleccion_indexa_el_payload_por_los_cuatro_campos_de_filtro() -> None:
    cliente = MagicMock(spec=QdrantClient)
    cliente.collection_exists.return_value = False

    IndiceFragmentosQdrant(cliente, "fragmentos", EmbebedorDeterminista())._preparar()

    campos = [llamada.args[1] for llamada in cliente.create_payload_index.call_args_list]
    assert campos == ["owner_id", "owner_type", "documento_id", "level"]


def test_desde_config_construye_el_indice_de_qdrant_sin_conectar() -> None:
    from secopilot.config import Config

    config = Config(qdrant_url="http://127.0.0.1:1", qdrant_coleccion="SINT-coleccion")

    indice = IndiceFragmentosQdrant.desde_config(config, EmbebedorDeterminista())

    assert isinstance(indice, IndiceFragmentosQdrant)
    assert indice._coleccion == "SINT-coleccion"
    indice.close()
