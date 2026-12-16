"""Barreras de ADR-008 §3.4 (G1): `owner_id` en los repositorios y `@lectura_publicada` solo en `CatalogoPublicado`."""

import importlib
import inspect
import pkgutil

import secopilot.persistencia as paquete
from secopilot.persistencia.licitaciones import LECTURA_PUBLICADA, CatalogoPublicado


def _clases_de_persistencia() -> list[type]:
    clases: list[type] = []
    for modulo in pkgutil.iter_modules(paquete.__path__):
        importado = importlib.import_module(f"{paquete.__name__}.{modulo.name}")
        clases += [c for _, c in inspect.getmembers(importado, inspect.isclass) if c.__module__ == importado.__name__]
    return clases


def _exigen_owner_id(clases: list[type]) -> None:
    for clase in clases:
        metodos = [m for n, m in inspect.getmembers(clase, inspect.isfunction) if not n.startswith("_")]
        assert metodos, clase.__name__  # los constructores y los `classmethod` de construcción no cuentan
        for metodo in metodos:
            parametro = inspect.signature(metodo).parameters.get("owner_id")
            assert parametro is not None, f"{clase.__name__}.{metodo.__name__} no recibe `owner_id`"
            assert parametro.kind is inspect.Parameter.KEYWORD_ONLY, f"{clase.__name__}.{metodo.__name__}"
            assert parametro.default is inspect.Parameter.empty, f"{clase.__name__}.{metodo.__name__}"


def test_todo_repositorio_exige_owner_id_de_palabra_clave_sin_valor_por_defecto() -> None:
    repositorios = [c for c in _clases_de_persistencia() if c.__name__.endswith("Repositorio")]
    assert repositorios, "no hay ningún repositorio que comprobar"
    _exigen_owner_id(repositorios)


def test_todo_almacen_de_objetos_exige_owner_id_de_palabra_clave_sin_valor_por_defecto() -> None:
    almacenes = [c for c in _clases_de_persistencia() if c.__name__.startswith("AlmacenObjetos")]
    assert almacenes, "no hay ningún almacén de objetos que comprobar"
    _exigen_owner_id(almacenes)


def test_lectura_publicada_solo_marca_metodos_de_catalogo_publicado_sin_owner_id() -> None:
    assert LECTURA_PUBLICADA, "ningún método lleva `@lectura_publicada`"
    prefijo = f"{CatalogoPublicado.__module__}.{CatalogoPublicado.__qualname__}."
    assert all(nombre.startswith(prefijo) for nombre in LECTURA_PUBLICADA)
    publicos = {n for n, m in inspect.getmembers(CatalogoPublicado, inspect.isfunction) if not n.startswith("_")}
    assert {nombre.removeprefix(prefijo) for nombre in LECTURA_PUBLICADA} == publicos
    for nombre in publicos:
        assert "owner_id" not in inspect.signature(getattr(CatalogoPublicado, nombre)).parameters


def test_todo_indice_de_fragmentos_exige_owner_id_de_palabra_clave_sin_valor_por_defecto_salvo_close() -> None:
    indices = [c for c in _clases_de_persistencia() if c.__name__.startswith("IndiceFragmentos")]
    assert {c.__name__ for c in indices} >= {"IndiceFragmentos", "IndiceFragmentosMemoria", "IndiceFragmentosQdrant"}
    for clase in indices:
        metodos = [
            m for n, m in inspect.getmembers(clase, inspect.isfunction) if not n.startswith("_") and n != "close"
        ]
        assert metodos, clase.__name__
        for metodo in metodos:
            parametro = inspect.signature(metodo).parameters.get("owner_id")
            assert parametro is not None, f"{clase.__name__}.{metodo.__name__} no recibe `owner_id`"
            assert parametro.kind is inspect.Parameter.KEYWORD_ONLY, f"{clase.__name__}.{metodo.__name__}"
            assert parametro.default is inspect.Parameter.empty, f"{clase.__name__}.{metodo.__name__}"
