"""Casos de uso de licitaciones sobre los almacenes en memoria y el catálogo de publicadas (FR-01, FR-28)."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.licitaciones import EstadoLicitacion, Licitacion, LicitacionExistente
from secopilot.persistencia.secop import FuenteNoDisponible
from secopilot.servicios.contenedor import GRABACIONES_SECOP, Contenedor
from secopilot.servicios.licitaciones import (
    FichaNoCoincide,
    FuenteSecopNoDisponible,
    ProcesoNoEncontrado,
    consultar_fichas,
    crear_borrador,
    listar_licitaciones,
    obtener_licitacion,
)
from secopilot.servicios.memoria import LicitacionRepositorioMemoria
from tests.rutas import BACKEND

BASE = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID="
EMPRESA = OwnerId(uuid4())
AHORA = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _fila(codigo: str, nombre: str) -> dict[str, Any]:
    return {"nombre_del_procedimiento": nombre, "entidad": "SINT-ENTIDAD", "urlproceso": {"url": f"{BASE}{codigo}"}}


class _Fuente:
    def __init__(self, filas: list[dict[str, Any]] | None = None, *, caida: bool = False) -> None:
        self.filas = filas or []
        self.caida = caida
        self.consultas = 0

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        self.consultas += 1
        if self.caida:
            raise FuenteNoDisponible("SINT-")
        return self.filas


def _contenedor(fuente: _Fuente) -> Contenedor:
    return Contenedor.en_memoria(reloj=lambda: AHORA, cliente_secop=fuente)


def test_consultar_fichas_no_crea_nada() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno"), _fila("SINT-0011", "Prefijo")]))

    fichas = consultar_fichas(contenedor, " SINT-001 ")

    assert [f.nombre for f in fichas] == ["Uno"]
    assert contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION) == []


def test_sin_filas_del_codigo_no_se_encuentra() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-0011", "Prefijo")]))

    with pytest.raises(ProcesoNoEncontrado):
        consultar_fichas(contenedor, "SINT-001")


def test_un_codigo_no_valido_no_llega_a_la_fuente() -> None:
    fuente = _Fuente([_fila("SINT-001", "Uno")])

    with pytest.raises(ProcesoNoEncontrado):
        consultar_fichas(_contenedor(fuente), "x' OR 1=1")
    assert fuente.consultas == 0


def test_fuente_caida_en_la_consulta() -> None:
    with pytest.raises(FuenteSecopNoDisponible):
        consultar_fichas(_contenedor(_Fuente(caida=True)), "SINT-001")


def test_crear_borrador_guarda_la_ficha_elegida() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno"), _fila("SINT-001", "Dos")]))
    url = f"{BASE}SINT-001"

    licitacion, creada = crear_borrador(contenedor, "SINT-001", url, owner_id=OWNER_ADMINISTRACION)

    assert creada is True
    assert (licitacion.estado, licitacion.codigo, licitacion.ficha.nombre) == (
        EstadoLicitacion.borrador,
        "SINT-001",
        "Uno",
    )
    assert (licitacion.creada_en, licitacion.publicada_en) == (AHORA, None)
    assert contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION) == [licitacion]


def test_crear_dos_veces_devuelve_la_existente_sin_consultar() -> None:
    fuente = _Fuente([_fila("SINT-001", "Uno")])
    contenedor = _contenedor(fuente)
    primera, _ = crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)
    consultas = fuente.consultas

    segunda, creada = crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)

    assert creada is False
    assert segunda == primera
    assert fuente.consultas == consultas
    assert len(contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION)) == 1


@pytest.mark.parametrize("codigo", ["SINT-001", "x' OR 1=1"])
def test_una_url_que_la_fuente_no_devuelve_no_crea_nada(codigo: str) -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno")]))

    with pytest.raises(FichaNoCoincide):
        crear_borrador(contenedor, codigo, f"{BASE}SINT-AJENA", owner_id=OWNER_ADMINISTRACION)
    assert contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION) == []


def test_fuente_caida_al_crear() -> None:
    contenedor = _contenedor(_Fuente(caida=True))

    with pytest.raises(FuenteSecopNoDisponible):
        crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)
    assert contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION) == []


def test_si_otra_peticion_crea_la_licitacion_a_la_vez_se_devuelve_esa() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno")]))
    repositorio = contenedor.licitaciones
    ganadora: list[Licitacion] = []

    class _Carrera(LicitacionRepositorioMemoria):
        """Entre la consulta de existencia y la inserción, otra petición ya la creó."""

        def crear(self, licitacion: Licitacion, *, owner_id: OwnerId) -> None:
            if not ganadora:
                ganadora.append(replace(licitacion, id=uuid4()))
                super().crear(ganadora[0], owner_id=owner_id)
            super().crear(licitacion, owner_id=owner_id)

    contenedor.licitaciones = _Carrera()
    assert repositorio is not contenedor.licitaciones

    licitacion, creada = crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)

    assert creada is False
    assert licitacion == ganadora[0]


def test_el_listado_por_perfil_y_el_catalogo() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno")]))
    borrador, _ = crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)
    publicada = replace(borrador, id=uuid4(), codigo="SINT-002", estado=EstadoLicitacion.publicada, publicada_en=AHORA)
    contenedor.licitaciones.crear(publicada, owner_id=OWNER_ADMINISTRACION)

    todas = listar_licitaciones(contenedor, Perfil.ADMINISTRACION)
    visibles = listar_licitaciones(contenedor, Perfil.EMPRESA)

    assert [x.codigo for x in todas] == ["SINT-001", "SINT-002"]
    assert [x.codigo for x in visibles] == ["SINT-002"]
    assert obtener_licitacion(contenedor, Perfil.ADMINISTRACION, borrador.id) == borrador
    assert obtener_licitacion(contenedor, Perfil.EMPRESA, borrador.id) is None
    assert obtener_licitacion(contenedor, Perfil.EMPRESA, publicada.id) == publicada
    assert obtener_licitacion(contenedor, Perfil.EMPRESA, uuid4()) is None


def test_el_repositorio_en_memoria_filtra_por_propietario_y_estado_y_exige_codigo_unico() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno")]))
    licitacion, _ = crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)
    repositorio = contenedor.licitaciones

    assert repositorio.listar(owner_id=EMPRESA) == []
    assert repositorio.obtener(licitacion.id, owner_id=EMPRESA) is None
    assert repositorio.obtener_por_codigo("SINT-001", owner_id=EMPRESA) is None
    assert repositorio.listar(owner_id=OWNER_ADMINISTRACION, estado=EstadoLicitacion.publicada) == []
    assert repositorio.obtener_por_codigo("SINT-001", owner_id=OWNER_ADMINISTRACION) == licitacion
    with pytest.raises(LicitacionExistente):
        repositorio.crear(replace(licitacion, id=uuid4()), owner_id=OWNER_ADMINISTRACION)


def test_en_memoria_usa_las_grabaciones_del_repositorio_sin_leer_env_ni_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ni un `.env` en el directorio actual ni `SECOPILOT_CLIENTE_SECOP` cambian la fuente de las pruebas."""
    (tmp_path / ".env").write_text(f"SECOPILOT_GRABACIONES_SECOP_DIR={tmp_path}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SECOPILOT_GRABACIONES_SECOP_DIR", raising=False)
    monkeypatch.setenv("SECOPILOT_CLIENTE_SECOP", "real")

    fichas = consultar_fichas(Contenedor.en_memoria(), "CO1.NTC.10633812")

    assert [f.codigo for f in fichas] == ["CO1.NTC.10633812"]


def test_en_memoria_acepta_otra_carpeta_de_grabaciones_por_el_entorno(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "SINT-001.json").write_text(json.dumps([_fila("SINT-001", "Grabada")]), encoding="utf-8")
    monkeypatch.setenv("SECOPILOT_GRABACIONES_SECOP_DIR", str(tmp_path))

    fichas = consultar_fichas(Contenedor.en_memoria(), "SINT-001")

    assert [f.nombre for f in fichas] == ["Grabada"]


def test_el_directorio_de_grabaciones_por_defecto_es_el_del_repositorio() -> None:
    assert GRABACIONES_SECOP.is_dir()
    assert GRABACIONES_SECOP == BACKEND / "tests" / "grabaciones" / "secop"


@pytest.mark.parametrize("codigo", ["sint-001", "  SINT-001  ", " sint-001\n"])
def test_el_codigo_se_guarda_normalizado_y_se_busca_igual_en_memoria_que_en_la_base(codigo: str) -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno")]))

    licitacion, creada = crear_borrador(contenedor, codigo, f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)
    otra, segunda_vez = crear_borrador(contenedor, "Sint-001", f"{BASE}SINT-001", owner_id=OWNER_ADMINISTRACION)

    assert (creada, licitacion.codigo, licitacion.ficha.codigo) == (True, "SINT-001", "SINT-001")
    assert (segunda_vez, otra) == (False, licitacion)
    assert [x.codigo for x in contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION)] == ["SINT-001"]


def test_consultar_con_minusculas_pregunta_a_la_fuente_en_mayusculas() -> None:
    pedidos: list[str] = []

    class _Espia(_Fuente):
        def buscar(self, codigo: str) -> list[dict[str, Any]]:
            pedidos.append(codigo)
            return super().buscar(codigo)

    fichas = consultar_fichas(_contenedor(_Espia([_fila("SINT-001", "Uno")])), " sint-001 ")

    assert pedidos == ["SINT-001"]
    assert [f.codigo for f in fichas] == ["SINT-001"]


def test_el_borrador_es_del_propietario_que_se_le_pasa() -> None:
    contenedor = _contenedor(_Fuente([_fila("SINT-001", "Uno")]))

    crear_borrador(contenedor, "SINT-001", f"{BASE}SINT-001", owner_id=EMPRESA)

    assert contenedor.licitaciones.listar(owner_id=EMPRESA) != []
    assert contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION) == []
