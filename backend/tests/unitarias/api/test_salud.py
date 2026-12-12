"""Unitarias del router de salud (ADR-008 §3.5)."""

import warnings


def test_la_ruta_de_salud_declara_el_perfil_publico() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning
        )
        from secopilot.api.salud import Salud, router

    (ruta,) = router.routes
    assert getattr(ruta, "openapi_extra", None) == {"x-perfil": "publico"}
    # `estado` es obligatorio en el contrato: el cliente generado no lo trata como opcional.
    assert Salud.model_json_schema()["required"] == ["estado"]
