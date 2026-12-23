"""Etapa `indexacion` del repositorio, almacenes en memoria (EBI-131, tarea 1.4). La aceptación está en `tests/aceptacion`."""

import io
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import Fragmento, ResultadoIndexacion
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoDocumento, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.persistencia.indice import IndiceFragmentosMemoria, IndiceFragmentosQdrant
from secopilot.servicios import contenedor as modulo_contenedor
from secopilot.servicios import indexacion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.repositorio import cargar, listar_documentos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a, pliego_sint

EMPRESA_A = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
EMPRESA_B = OwnerId(UUID("00000000-0000-4000-8000-00000000000b"))


def _cargar(contenedor: Contenedor, owner_id: OwnerId, contenido: bytes) -> UUID:
    resultado = cargar(contenedor, [ArchivoSubido("SINT-a.pdf", io.BytesIO(contenido))], owner_id=owner_id)
    return resultado.guardados[0].documento.id


def _trabajos(contenedor: Contenedor, owner_id: OwnerId) -> list[Any]:
    return contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )


def test_la_indexacion_se_encadena_tras_la_lectura_y_deja_el_recuento() -> None:
    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    assert drenar(contenedor) == 2
    assert [t.etapa for t in _trabajos(contenedor, EMPRESA_A)] == [Etapa.lectura, Etapa.indexacion]
    (documento,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    assert documento.estado is EstadoDocumento.procesado
    assert documento.lectura is not None
    assert documento.lectura.fragmentos == len(contenedor.indice.buscar("software", owner_id=EMPRESA_A).densa) >= 1


def test_antes_de_indexar_los_fragmentos_son_nulos() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    (documento,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    assert documento.lectura is not None
    assert documento.lectura.fragmentos is None


def test_sin_la_etapa_activa_no_se_encadena_la_indexacion() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    assert drenar(contenedor) == 1
    assert [t.etapa for t in _trabajos(contenedor, EMPRESA_A)] == [Etapa.lectura]


def test_el_recuento_de_cada_empresa_es_el_suyo_y_el_indice_no_se_mezcla() -> None:
    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    _cargar(contenedor, EMPRESA_B, certificado_experiencia_sint_a())
    drenar(contenedor)
    (de_a,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    (de_b,) = listar_documentos(contenedor, owner_id=EMPRESA_B)
    assert de_a.lectura is not None
    assert de_b.lectura is not None
    assert contenedor.indice.buscar("software", owner_id=EMPRESA_B).lexica == []
    assert len(contenedor.indice.buscar("sint", owner_id=EMPRESA_B).densa) == de_b.lectura.fragmentos


def test_un_documento_retirado_falla_sin_reintento_y_no_escribe_en_el_indice() -> None:
    contenedor = Contenedor.en_memoria()
    documento_id = _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor, etapas={"lectura"})
    contenedor.documentos_empresa.eliminar(documento_id, owner_id=EMPRESA_A)
    drenar(contenedor)
    indexacion_ = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)
    assert indexacion_.estado is EstadoTrabajo.fallido
    assert indexacion_.causa_fallo == "indexacion:documento_retirado"
    assert indexacion_.intentos == 1
    assert contenedor.indice.buscar("software", owner_id=EMPRESA_A).densa == []


def test_reindexar_el_mismo_documento_deja_el_mismo_indice() -> None:
    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    trabajo = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)
    antes = contenedor.indice.buscar("software", owner_id=EMPRESA_A)
    resultado = indexacion.indexar_documento(contenedor, trabajo)
    despues = contenedor.indice.buscar("software", owner_id=EMPRESA_A)
    assert isinstance(resultado, ResultadoIndexacion)
    assert resultado.fragmentos == len(antes.densa) == len(despues.densa)
    assert [h.id for h in antes.lexica] == [h.id for h in despues.lexica]


def test_los_bloques_se_piden_por_paginas(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, certificado_experiencia_sint_a())
    drenar(contenedor, etapas={"lectura"})
    esperado = len(
        contenedor.bloques.listar(
            next(iter(contenedor.bloques.resumenes(EMPRESA_A, owner_id=EMPRESA_A))),
            ambito_id=EMPRESA_A,
            owner_id=EMPRESA_A,
            limite=1000,
        )[0]
    )
    monkeypatch.setattr(indexacion, "PAGINA_DE_BLOQUES", 2)
    visto: list[int] = []
    original = contenedor.bloques.listar

    def espiar(*args: Any, **kwargs: Any) -> Any:
        visto.append(kwargs["limite"])
        return original(*args, **kwargs)

    monkeypatch.setattr(contenedor.bloques, "listar", espiar)
    drenar(contenedor)
    assert esperado > 2
    assert len(visto) >= 2
    assert set(visto) == {2}
    (documento,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    assert documento.estado is EstadoDocumento.procesado
    assert documento.lectura is not None
    assert documento.lectura.fragmentos is not None
    assert documento.lectura.fragmentos >= 1


def test_registrar_fragmentos_de_un_documento_sin_lectura_no_hace_nada() -> None:
    contenedor = Contenedor.en_memoria()
    ajeno = ResultadoIndexacion(TipoPropietario.empresa, EMPRESA_A, EMPRESA_A, uuid4(), 3)
    contenedor.bloques.escribir(ajeno)  # type: ignore[attr-defined]
    assert contenedor.bloques.resumenes(EMPRESA_A, owner_id=EMPRESA_A) == {}


def test_registrar_fragmentos_de_la_lectura_de_otro_propietario_no_la_toca() -> None:
    contenedor = Contenedor.en_memoria()
    documento_id = _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor, etapas={"lectura"})
    ajeno = ResultadoIndexacion(TipoPropietario.empresa, EMPRESA_B, EMPRESA_B, documento_id, 9)

    contenedor.bloques.escribir(ajeno)  # type: ignore[attr-defined]

    (resumen,) = contenedor.bloques.resumenes(EMPRESA_A, owner_id=EMPRESA_A).values()
    assert resumen.fragmentos is None
    assert contenedor.bloques.resumenes(EMPRESA_B, owner_id=EMPRESA_B) == {}


def test_escribir_un_resultado_desconocido_en_el_almacen_en_memoria_falla() -> None:
    contenedor = Contenedor.en_memoria()
    with pytest.raises(AssertionError):
        contenedor.bloques.escribir(object())  # type: ignore[attr-defined]


def test_el_contenedor_en_memoria_usa_el_embebedor_dado() -> None:
    llamadas: list[list[str]] = []

    class Espia:
        dimension = 4

        def embeber(self, textos: list[str]) -> list[list[float]]:
            llamadas.append(textos)
            return [[1.0, 0.0, 0.0, 0.0] for _ in textos]

    contenedor = Contenedor.en_memoria(embebedor=Espia())
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    assert isinstance(contenedor.indice, IndiceFragmentosMemoria)
    assert llamadas


def test_desde_config_usa_qdrant_sin_conectar_y_cerrar_lo_libera() -> None:
    from secopilot.config import Config

    contenedor = Contenedor.desde_config(Config(qdrant_url="http://127.0.0.1:1", qdrant_coleccion="SINT-coleccion"))
    assert isinstance(contenedor.indice, IndiceFragmentosQdrant)
    assert not hasattr(modulo_contenedor, "QdrantClient")  # el contenedor no construye clientes de Qdrant
    contenedor.cerrar()
    contenedor.cerrar()


def test_si_el_embebedor_falla_en_cada_intento_el_documento_queda_indexacion_fallida() -> None:
    class Roto:
        dimension = 4

        def embeber(self, textos: list[str]) -> list[list[float]]:
            raise RuntimeError("SINT-fallo")

    contenedor = Contenedor.en_memoria(embebedor=Roto())
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    (documento,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    indexacion_ = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)
    assert documento.estado is EstadoDocumento.indexacion_fallida
    assert documento.causa_fallo == "indexacion:infraestructura:RuntimeError"
    assert indexacion_.intentos == contenedor.umbrales.intentos_max
    assert documento.lectura is not None
    assert documento.lectura.fragmentos is None


def test_si_el_embebedor_falla_al_reindexar_los_fragmentos_previos_siguen_buscables() -> None:
    class Interruptor:
        dimension = 4
        roto = False

        def embeber(self, textos: list[str]) -> list[list[float]]:
            if self.roto:
                raise RuntimeError("SINT-fallo")
            return [[1.0, 0.0, 0.0, 0.0] for _ in textos]

    embebedor = Interruptor()
    contenedor = Contenedor.en_memoria(embebedor=embebedor)
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    antes = contenedor.indice.buscar("software", owner_id=EMPRESA_A).lexica
    assert antes
    trabajo = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)

    embebedor.roto = True
    with pytest.raises(RuntimeError):
        indexacion.indexar_documento(contenedor, trabajo)

    embebedor.roto = False  # buscar también embebe la consulta
    assert contenedor.indice.buscar("software", owner_id=EMPRESA_A).lexica == antes


def test_reindexar_quita_los_fragmentos_que_ya_no_estan_en_el_documento() -> None:
    contenedor = Contenedor.en_memoria()
    documento_id = _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    viejo = Fragmento(uuid4(), TipoPropietario.empresa, EMPRESA_A, documento_id, 9, 0, "texto obsoleto de software")
    contenedor.indice.indexar([viejo], owner_id=EMPRESA_A)
    trabajo = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)

    indexacion.indexar_documento(contenedor, trabajo)

    ids = {h.id for h in contenedor.indice.buscar("software", owner_id=EMPRESA_A).lexica}
    assert str(viejo.id) not in ids
    assert ids


def test_el_contrato_del_documento_lleva_los_fragmentos() -> None:
    from secopilot.contrato.documentos import Documento

    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    (listado,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    assert (
        Documento.desde_dominio(listado.documento, listado.estado, listado.lectura, umbral_calidad=0.8).fragmentos
        is not None
    )
    assert Documento.desde_dominio(listado.documento, listado.estado, umbral_calidad=0.8).fragmentos is None


def test_cerrar_con_el_documento_retirado_falla_con_la_causa_de_indexacion() -> None:
    contenedor = Contenedor.en_memoria()
    documento_id = _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor, etapas={"lectura"})
    trabajo = contenedor.trabajos.reclamar({Etapa.indexacion})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    resultado = indexacion.indexar_documento(contenedor, trabajo)
    contenedor.documentos_empresa.eliminar(documento_id, owner_id=EMPRESA_A)
    assert (
        contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, resultado=resultado)
        is Cierre.escrito
    )
    cerrado = contenedor.trabajos.obtener(trabajo.id)
    assert cerrado is not None
    assert (cerrado.estado, cerrado.causa_fallo) == (EstadoTrabajo.fallido, "indexacion:documento_retirado")


def _retirar_al_indexar(contenedor: Contenedor, documento_id: UUID) -> None:
    """El documento se retira mientras la etapa escribe en el índice: el cierre lo detecta."""
    indexar = contenedor.indice.indexar

    def indexar_y_retirar(fragmentos: Any, *, owner_id: OwnerId) -> None:
        indexar(fragmentos, owner_id=owner_id)
        contenedor.documentos_empresa.eliminar(documento_id, owner_id=EMPRESA_A)

    contenedor.indice.indexar = indexar_y_retirar  # type: ignore[method-assign]


def test_un_documento_retirado_durante_la_indexacion_no_deja_fragmentos_huerfanos() -> None:
    contenedor = Contenedor.en_memoria()
    documento_id = _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor, etapas={"lectura"})
    _retirar_al_indexar(contenedor, documento_id)

    drenar(contenedor)

    cerrado = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)
    assert (cerrado.estado, cerrado.causa_fallo) == (EstadoTrabajo.fallido, "indexacion:documento_retirado")
    assert contenedor.indice.buscar("software", owner_id=EMPRESA_A).lexica == []


def test_si_borrar_los_huerfanos_falla_el_cierre_no_se_pierde(caplog: pytest.LogCaptureFixture) -> None:
    contenedor = Contenedor.en_memoria()
    documento_id = _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor, etapas={"lectura"})
    _retirar_al_indexar(contenedor, documento_id)

    def roto(documento: UUID, *, owner_id: OwnerId) -> None:
        raise RuntimeError("SINT-indice-caido")

    contenedor.indice.borrar_salvo = lambda *a, **k: None  # type: ignore[method-assign]
    contenedor.indice.borrar = roto  # type: ignore[method-assign,assignment]

    assert drenar(contenedor) == 1
    cerrado = next(t for t in _trabajos(contenedor, EMPRESA_A) if t.etapa is Etapa.indexacion)
    assert cerrado.causa_fallo == "indexacion:documento_retirado"
    assert "huérfanos" in caplog.text


def test_un_documento_vigente_conserva_sus_fragmentos_tras_el_cierre() -> None:
    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, certificado_existencia_sint_a())
    drenar(contenedor)
    assert contenedor.indice.buscar("software", owner_id=EMPRESA_A).lexica


def test_una_marca_de_agua_no_se_indexa() -> None:
    contenedor = Contenedor.en_memoria()
    _cargar(contenedor, EMPRESA_A, pliego_sint(1, "SINT certificado de software", marca_agua="SINT-BORRADOR"))
    drenar(contenedor)
    hits = contenedor.indice.buscar("software borrador", owner_id=EMPRESA_A).densa
    assert hits
    assert not [h for h in hits if "BORRADOR" in h.payload["texto"]]
