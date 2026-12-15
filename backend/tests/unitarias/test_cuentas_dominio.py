"""Reglas puras de cuentas, claves y vigencia de la sesión."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from secopilot.dominio.cuentas import (
    HASH_FICTICIO,
    Perfil,
    comprobar_cuenta,
    hashear_clave,
    sesion_vigente,
    verificar_clave,
)

INICIO = datetime(2026, 12, 15, 8, 0)  # noqa: DTZ001
INACTIVIDAD = timedelta(hours=8)


def test_empresa_sin_empresa_id_es_invalida() -> None:
    with pytest.raises(ValueError, match="necesita"):
        comprobar_cuenta(Perfil.EMPRESA, None)


def test_administracion_con_empresa_id_es_invalida() -> None:
    with pytest.raises(ValueError, match="no lleva"):
        comprobar_cuenta(Perfil.ADMINISTRACION, uuid4())


def test_cuentas_validas() -> None:
    comprobar_cuenta(Perfil.EMPRESA, uuid4())
    comprobar_cuenta(Perfil.ADMINISTRACION, None)


def test_formato_del_hash_y_verificacion() -> None:
    almacenado = hashear_clave("SINT-clave")

    assert almacenado.startswith("scrypt$16384$8$1$")
    assert len(almacenado.split("$")) == 6
    assert verificar_clave("SINT-clave", almacenado)
    assert not verificar_clave("SINT-otra", almacenado)


def test_la_sal_es_aleatoria() -> None:
    assert hashear_clave("SINT-clave") != hashear_clave("SINT-clave")


@pytest.mark.parametrize(
    "almacenado", ["", "basura", "md5$1$2$3$4$5", "scrypt$x$8$1$AAAA$AAAA", "scrypt$16384$8$1$!!$AAAA"]
)
def test_un_hash_mal_formado_no_verifica(almacenado: str) -> None:
    assert not verificar_clave("SINT-clave", almacenado)


def test_el_hash_ficticio_no_verifica_nada() -> None:
    assert not verificar_clave("SINT-clave", HASH_FICTICIO)


def _vigente(ahora: datetime, *, ultimo_uso: datetime = INICIO, cerrada: datetime | None = None) -> bool:
    return sesion_vigente(
        ahora=ahora,
        ultimo_uso_en=ultimo_uso,
        expira_en=INICIO + timedelta(hours=24),
        cerrada_en=cerrada,
        inactividad=INACTIVIDAD,
    )


def test_vigente_dentro_de_los_limites() -> None:
    assert _vigente(INICIO + timedelta(hours=7, minutes=59), ultimo_uso=INICIO)


def test_vence_a_las_8_horas_de_inactividad() -> None:
    assert not _vigente(INICIO + timedelta(hours=8))


def test_vence_a_las_24_horas_aunque_haya_uso() -> None:
    ahora = INICIO + timedelta(hours=24)

    assert not _vigente(ahora, ultimo_uso=ahora - timedelta(minutes=1))
    assert _vigente(ahora - timedelta(minutes=1), ultimo_uso=ahora - timedelta(minutes=2))


def test_cerrada_no_es_vigente() -> None:
    assert not _vigente(INICIO + timedelta(minutes=1), cerrada=INICIO)
