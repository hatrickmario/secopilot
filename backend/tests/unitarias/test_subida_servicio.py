"""Fases de la subida común con los dos destinos, almacenes en memoria (change `unificar-subida`)."""

import hashlib
import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Causa, DocumentoExistente
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.trabajos import Ambito, TipoPropietario, Trabajo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, RechazoArchivo
from secopilot.servicios.licitaciones import LicitacionPublicada
from secopilot.servicios.subida import (
    DestinoLicitacion,
    DestinoRepositorio,
    DestinoSubida,
    DocumentoGuardado,
    deshacer,
    encolar_lectura,
    guardar,
    subir,
)
from tests.fabricas.pdf import pliego_sint
from tests.unitarias.publicar import publicar_en_almacen

EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
AHORA = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
ORIGENES = ("licitacion", "repositorio")


class Escena:
    """Un contenedor con el destino de un origen y las consultas que dependen de él."""

    def __init__(self, origen: str) -> None:
        self.contenedor = Contenedor.en_memoria()
        self.destino: DestinoSubida
        if origen == "licitacion":
            ficha = FichaSecop("SINT-001", None, None, None, None, None, None, None, "https://x/SINT-001")
            licitacion = Licitacion(uuid4(), "SINT-001", EstadoLicitacion.borrador, ficha, AHORA, None)
            self.contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
            self.owner_id = OWNER_ADMINISTRACION
            self.destino = DestinoLicitacion(licitacion.id)
            self.ambito, self.ambito_id = Ambito.licitacion, licitacion.id
            self.tipo = TipoPropietario.administracion
            self.filas: Any = self.contenedor.documentos
        else:
            self.owner_id = EMPRESA
            self.destino = DestinoRepositorio(version=3)
            self.ambito, self.ambito_id = Ambito.repositorio, EMPRESA
            self.tipo = TipoPropietario.empresa
            self.filas = self.contenedor.documentos_empresa

    def documentos(self) -> list[Any]:
        if isinstance(self.destino, DestinoLicitacion):
            return list(self.filas.listar(self.destino.licitacion_id, owner_id=self.owner_id))
        return list(self.filas.listar(owner_id=self.owner_id))

    def trabajos(self) -> list[Trabajo]:
        return self.contenedor.trabajos.listar_ambito(
            self.ambito, self.ambito_id, tipo_propietario=self.tipo, owner_id=self.owner_id
        )

    def claves(self) -> set[str]:
        return self.contenedor.objetos.claves()  # type: ignore[attr-defined, no-any-return]


def _archivo(nombre: str = "SINT-a.pdf") -> ArchivoSubido:
    return ArchivoSubido(nombre, io.BytesIO(pliego_sint(texto="SINT subida")))


def _guardado(escena: Escena) -> DocumentoGuardado:
    resultado = guardar(escena.contenedor, escena.destino, _archivo(), owner_id=escena.owner_id)
    assert isinstance(resultado, DocumentoGuardado)
    return resultado


@pytest.fixture(params=ORIGENES)
def escena(request: pytest.FixtureRequest) -> Escena:
    return Escena(request.param)


def test_guardar_deja_objeto_y_fila_sin_trabajo_y_deshacer_los_borra(escena: Escena) -> None:
    guardado = _guardado(escena)

    assert escena.claves() == {guardado.clave}
    assert escena.documentos() == [guardado.documento]
    assert escena.trabajos() == []

    deshacer(escena.contenedor, escena.destino, guardado, owner_id=escena.owner_id)

    assert escena.claves() == set()
    assert escena.documentos() == []


def test_encolar_lectura_usa_el_ambito_y_la_version_del_destino(escena: Escena) -> None:
    guardado = _guardado(escena)

    encolar_lectura(escena.contenedor, escena.destino, guardado, owner_id=escena.owner_id)

    (trabajo,) = escena.trabajos()
    esperada = 3 if isinstance(escena.destino, DestinoRepositorio) else 1
    assert (trabajo.unidad_id, trabajo.version_ambito) == (guardado.documento.id, esperada)


def test_si_falla_el_encolado_se_compensa_y_sale_el_error(escena: Escena, monkeypatch: pytest.MonkeyPatch) -> None:
    guardado = _guardado(escena)

    def romper(*_: object, **__: object) -> UUID:
        raise RuntimeError("cola caída")

    monkeypatch.setattr(escena.contenedor.trabajos, "encolar", romper)

    with pytest.raises(RuntimeError, match="cola caída"):
        encolar_lectura(escena.contenedor, escena.destino, guardado, owner_id=escena.owner_id)
    assert escena.claves() == set()
    assert escena.documentos() == []


def test_guardar_repara_el_duplicado_sin_trabajo_y_no_lo_borra_si_falla(
    escena: Escena, monkeypatch: pytest.MonkeyPatch
) -> None:
    anterior = _guardado(escena)  # quedó sin trabajo

    def romper(*_: object, **__: object) -> UUID:
        raise RuntimeError("cola caída")

    with monkeypatch.context() as parche:
        parche.setattr(escena.contenedor.trabajos, "encolar", romper)
        with pytest.raises(RuntimeError, match="cola caída"):
            guardar(escena.contenedor, escena.destino, _archivo(), owner_id=escena.owner_id)
    assert escena.documentos() == [anterior.documento]
    assert escena.claves() == {anterior.clave}

    resultado = guardar(escena.contenedor, escena.destino, _archivo(), owner_id=escena.owner_id)

    existente = anterior.documento.id if isinstance(escena.destino, DestinoRepositorio) else None
    assert resultado == RechazoArchivo("SINT-a.pdf", Causa.duplicado, existente)
    assert [t.unidad_id for t in escena.trabajos()] == [anterior.documento.id]


def test_una_carrera_en_la_insercion_rechaza_y_repara_al_ganador(
    escena: Escena, monkeypatch: pytest.MonkeyPatch
) -> None:
    ganador = _guardado(escena)
    huella = hashlib.sha256(pliego_sint(texto="SINT subida")).hexdigest()
    original = escena.filas.obtener_por_huella
    consultas: list[int] = []

    def aun_no(*args: Any, **kwargs: Any) -> Any:
        consultas.append(1)
        return None if len(consultas) == 1 else original(*args, **kwargs)

    def perder(*_: object, **__: object) -> None:
        raise DocumentoExistente(huella)

    monkeypatch.setattr(escena.filas, "obtener_por_huella", aun_no)
    monkeypatch.setattr(escena.filas, "crear", perder)

    resultado = guardar(escena.contenedor, escena.destino, _archivo(), owner_id=escena.owner_id)

    assert isinstance(resultado, RechazoArchivo)
    assert resultado.causa is Causa.duplicado
    assert escena.claves() == {ganador.clave}
    assert [t.unidad_id for t in escena.trabajos()] == [ganador.documento.id]


def test_subir_sigue_con_los_demas_archivos_tras_un_rechazo(escena: Escena) -> None:
    resultado = subir(
        escena.contenedor,
        escena.destino,
        [ArchivoSubido("SINT-x.rar", io.BytesIO(b"Rar!")), _archivo()],
        owner_id=escena.owner_id,
    )

    assert [r.causa for r in resultado.rechazados] == [Causa.formato_no_admitido]
    assert [g.documento.nombre for g in resultado.guardados] == ["SINT-a.pdf"]
    assert len(escena.trabajos()) == 1


def _version_cambios(escena: Escena) -> int:
    assert isinstance(escena.destino, DestinoLicitacion)
    licitacion = escena.contenedor.licitaciones.obtener(escena.destino.licitacion_id, owner_id=escena.owner_id)
    assert licitacion is not None
    return licitacion.version_cambios


def test_un_rechazo_no_anota_un_cambio() -> None:
    escena = Escena("licitacion")
    subir(escena.contenedor, escena.destino, [_archivo()], owner_id=escena.owner_id)
    antes = _version_cambios(escena)

    resultado = subir(
        escena.contenedor,
        escena.destino,
        [ArchivoSubido("SINT-x.rar", io.BytesIO(b"Rar!")), _archivo()],
        owner_id=escena.owner_id,
    )

    assert [r.causa for r in resultado.rechazados] == [Causa.formato_no_admitido, Causa.duplicado]
    assert _version_cambios(escena) == antes


def test_reparar_un_duplicado_anota_el_cambio_antes_de_encolar(monkeypatch: pytest.MonkeyPatch) -> None:
    escena = Escena("licitacion")
    _guardado(escena)  # quedó sin trabajo
    original = escena.contenedor.trabajos.encolar
    versiones: list[int] = []

    def encolar(*args: Any) -> UUID:
        versiones.append(_version_cambios(escena))
        return original(*args)

    monkeypatch.setattr(escena.contenedor.trabajos, "encolar", encolar)

    subir(escena.contenedor, escena.destino, [_archivo()], owner_id=escena.owner_id)

    assert versiones == [1]
    assert _version_cambios(escena) == 1


def test_una_publicada_mientras_tanto_no_recibe_el_trabajo_de_la_reparacion(monkeypatch: pytest.MonkeyPatch) -> None:
    """Otra petición escribió la fila sin anotarla todavía y la publicación terminó: no se encola nada."""
    escena = Escena("licitacion")
    _guardado(escena)
    assert isinstance(escena.destino, DestinoLicitacion)
    licitacion_id = escena.destino.licitacion_id
    original = escena.filas.obtener_por_huella

    def publicar_y_buscar(*args: Any, **kwargs: Any) -> Any:
        assert publicar_en_almacen(escena.contenedor, licitacion_id, AHORA)
        return original(*args, **kwargs)

    monkeypatch.setattr(escena.filas, "obtener_por_huella", publicar_y_buscar)

    with pytest.raises(LicitacionPublicada):
        subir(escena.contenedor, escena.destino, [_archivo()], owner_id=escena.owner_id)

    assert escena.trabajos() == []
