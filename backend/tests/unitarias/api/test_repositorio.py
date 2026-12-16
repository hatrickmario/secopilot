"""Rutas del repositorio: perfil, orden de las comprobaciones, límites de la petición y 404 (change `repositorio-empresa`)."""

import warnings
from typing import Any
from uuid import UUID, uuid4

from secopilot.servicios.contenedor import Contenedor
from tests.fabricas.pdf import certificado_existencia_sint_a

CSRF = {"X-Requested-With": "secopilot-web"}
MB = 1024 * 1024
RUTA = "/api/v1/repositorio/documentos"
EMPRESA = "00000000-0000-4000-8000-00000000000a"


def _contenedor(**umbrales: int) -> Contenedor:
    contenedor = Contenedor.en_memoria()
    contenedor.umbrales = contenedor.umbrales.model_copy(update=umbrales)
    contenedor.crear_cuenta("SINT-A", "SINT-clave", "empresa", empresa_id=EMPRESA)
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    return contenedor


def _cliente(contenedor: Contenedor, usuario: str | None = "SINT-A") -> Any:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    if usuario is not None:
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": "SINT-clave"}).status_code == 200
    return cliente


def test_un_anonimo_recibe_401_aunque_la_peticion_pase_del_limite_y_administracion_403() -> None:
    contenedor = _contenedor(subida_max_peticion_mb=1)

    anonimo = _cliente(contenedor, None).post(RUTA, content=b"x" * (2 * MB))
    administracion = _cliente(contenedor, "admin").post(RUTA, content=b"x" * (2 * MB))
    empresa = _cliente(contenedor).post(RUTA, content=b"x" * (2 * MB))

    assert (anonimo.status_code, administracion.status_code, empresa.status_code) == (401, 403, 413)


def test_el_limite_tambien_se_aplica_mientras_llega_el_cuerpo_sin_content_length() -> None:
    contenedor = _contenedor(subida_max_peticion_mb=1)

    def cuerpo() -> Any:
        for _ in range(4):
            yield b"x" * (MB // 2)

    respuesta = _cliente(contenedor).post(
        RUTA, content=cuerpo(), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )

    assert respuesta.status_code == 413
    assert respuesta.json()["type"].endswith("/peticion-demasiado-grande")


def test_sin_archivos_es_una_peticion_invalida() -> None:
    respuesta = _cliente(_contenedor()).post(RUTA, data={"otro": "x"})

    assert respuesta.status_code == 422


def test_un_documento_que_no_existe_da_404() -> None:
    respuesta = _cliente(_contenedor()).get(f"{RUTA}/{uuid4()}/contenido")

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("/documento-no-encontrado")


def test_el_original_se_descarga_con_cabeceras_seguras() -> None:
    cliente = _cliente(_contenedor())
    contenido = certificado_existencia_sint_a()
    guardado = cliente.post(RUTA, files=[("archivos", ("SINT-ñandú.pdf", contenido, "application/pdf"))]).json()[
        "guardados"
    ][0]

    respuesta = cliente.get(f"{RUTA}/{guardado['id']}/contenido")

    assert respuesta.content == contenido
    assert respuesta.headers["content-type"] == "application/octet-stream"
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["content-length"] == str(len(contenido))
    assert "filename*=UTF-8''SINT-%C3%B1and%C3%BA.pdf" in respuesta.headers["content-disposition"]


def test_cargar_deja_un_trabajo_de_lectura_pendiente_del_ambito_repositorio() -> None:
    from secopilot.dominio.trabajos import Ambito, Etapa

    contenedor = _contenedor()
    guardado = (
        _cliente(contenedor)
        .post(RUTA, files=[("archivos", ("SINT-a.pdf", certificado_existencia_sint_a(), "application/pdf"))])
        .json()["guardados"][0]
    )

    (trabajo,) = contenedor.trabajos.listar_ambito_global(Ambito.repositorio, UUID(EMPRESA))
    assert (trabajo.etapa, str(trabajo.unidad_id)) == (Etapa.lectura, guardado["id"])
