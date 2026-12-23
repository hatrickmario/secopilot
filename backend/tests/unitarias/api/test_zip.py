"""ZIP en la API (EBI-46): no es evidencia, no se vincula y sus archivos se descargan sin la ruta."""

import io
import warnings
from typing import Any

from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.repositorio import cargar, listar_documentos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a
from tests.fabricas.zip import zip_sint
from tests.unitarias.test_postulaciones_servicio import EMPRESA, _con_postulacion

CSRF = {"X-Requested-With": "secopilot-web"}


def test_un_zip_no_es_evidencia_y_sus_archivos_se_descargan_sin_la_ruta() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    contenedor.crear_cuenta("SINT-A", "SINT-clave", "empresa", empresa_id=EMPRESA)
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    assert cliente.post("/api/v1/sesion", json={"usuario": "SINT-A", "clave": "SINT-clave"}).status_code == 200
    contenido = zip_sint({"SINT-carpeta/SINT-a.pdf": certificado_existencia_sint_a()})
    ruta = f"/api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias"

    evidencia: Any = cliente.post(ruta, files=[("archivos", ("SINT-a.zip", contenido))])
    cargar(contenedor, [ArchivoSubido("SINT-a.zip", io.BytesIO(contenido))], owner_id=EMPRESA)
    drenar(contenedor)
    documentos = {d.documento.nombre: d.documento.id for d in listar_documentos(contenedor, owner_id=EMPRESA)}
    vinculo = cliente.put(ruta, json={"documento_ids": [str(documentos["SINT-a.zip"])]})
    hijo = documentos["SINT-a.zip/SINT-carpeta/SINT-a.pdf"]
    descarga = cliente.get(f"/api/v1/repositorio/documentos/{hijo}/contenido")

    assert [r["causa"] for r in evidencia.json()["rechazados"]] == ["formato_no_admitido"]
    assert evidencia.json()["guardados"] == []
    assert vinculo.status_code == 409
    assert vinculo.json()["type"].endswith("documento-no-vinculable")
    assert descarga.headers["content-disposition"] == "attachment; filename*=UTF-8''SINT-a.pdf"
