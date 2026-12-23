"""`calidad_lectura_umbral` en `prompts/umbrales.yaml` y en `Umbrales` (change `calidad-lectura`)."""

import pytest
from pydantic import ValidationError

from secopilot.ia.umbrales import Umbrales, cargar_umbrales


def test_el_umbral_versionado_es_el_del_plan() -> None:
    assert cargar_umbrales().calidad_lectura_umbral == 0.80


@pytest.mark.parametrize("valor", [float("nan"), float("inf"), -0.1, 1.01])
def test_un_umbral_que_no_esta_entre_0_y_1_no_se_carga(valor: float) -> None:
    datos = cargar_umbrales().model_dump() | {"calidad_lectura_umbral": valor}

    with pytest.raises(ValidationError):
        Umbrales.model_validate(datos)
