"""El almacén de cuentas contra MariaDB real: los contratos de G1, repetidos sobre `AlmacenCuentasSql` (G2)."""

from collections.abc import Callable

import pytest

from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.servicios.puertos import AlmacenCuentas
from tests.unitarias.test_almacen_memoria import CONTRATOS


@pytest.mark.parametrize("contrato", CONTRATOS, ids=lambda f: f.__name__)
def test_contrato_del_almacen_sql(
    almacen_cuentas: AlmacenCuentasSql, contrato: Callable[[AlmacenCuentas], None]
) -> None:
    contrato(almacen_cuentas)
