"""G3 del flujo de empresa (EBI-134, change `interfaz-empresa`; FR-01 y FR-33).

El mismo recorrido que hace la interfaz de la empresa, por HTTP contra la API y el worker: `SINT-A` ve la licitación
publicada de `pliego_sint_s1()` en el catálogo, aplica, carga un certificado en cada uno de los dos requisitos de
S1-11b, espera a que su repositorio los procese, confirma y sondea el avance hasta que `etapa_en_curso` es `null`.

El resultado se comprueba con lo que garantizan las grabaciones: el requisito sin documentos queda `sin_evidencia`
por regla, y todo requisito valorado (estado distinto de `no_analizado`) trae explicación y página citada. La
valoración del modelo sale de `tests/grabaciones/valoracion`, grabada en la aceptación de S1-11b con la extracción
simulada: si la petición de este recorrido no coincide con ninguna grabación, el requisito queda `no_analizado` con la
causa `modelo:grabacion_faltante` (ver la descripción del PR).
"""

import time
from typing import Any

import httpx

from tests.e2e.conftest import Aplicacion
from tests.fabricas.pdf import (
    REQUISITO_EXISTENCIA_S1_11,
    REQUISITO_EXPERIENCIA_S1_11,
    certificado_existencia_sint_a,
    certificado_experiencia_sint_a,
    pliego_sint_s1,
)

CODIGO = "CO1.NTC.10633812"
CSRF = {"X-Requested-With": "secopilot-web"}
ESPERA_S = 180
SONDEO_S = 1.0
VALORADOS = {"cumple", "no_cumple", "insuficiente", "incierto"}


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _esperar(descripcion: str, comprobar: Any) -> Any:
    limite = time.monotonic() + ESPERA_S
    ultimo = None
    while time.monotonic() < limite:
        listo, ultimo = comprobar()
        if listo:
            return ultimo
        time.sleep(SONDEO_S)
    raise AssertionError(f"{descripcion}: no terminó en {ESPERA_S} s; último estado: {ultimo}")


def _sin_trabajo(cliente: httpx.Client, ruta: str) -> tuple[bool, dict[str, Any]]:
    avance: dict[str, Any] = cliente.get(f"{ruta}/avance").json()
    activos = sum(e["pendiente"] + e["en_curso"] for e in avance["etapas"])
    return bool(avance["etapas"]) and activos == 0, avance


def _licitacion_publicada(aplicacion: Aplicacion) -> str:
    """La licitación publicada de `CO1.NTC.10633812`; si no existe aún (esta prueba sola), la publica administración."""
    with httpx.Client(base_url=aplicacion.url, headers=CSRF, timeout=30) as admin:
        sesion = admin.post("/api/v1/sesion", json={"usuario": "admin", "clave": aplicacion.claves["admin"]})
        assert sesion.status_code == 200, sesion.text
        url_proceso = admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO}).json()["fichas"][0]["url"]
        licitacion = admin.post("/api/v1/licitaciones", json={"codigo": CODIGO, "url_proceso": url_proceso}).json()
        ruta = f"/api/v1/licitaciones/{licitacion['id']}"
        if licitacion["estado"] == "borrador":
            if not admin.get(f"{ruta}/documentos").json()["elementos"]:
                partes = [("archivos", ("SINT-pliego.pdf", pliego_sint_s1(), "application/pdf"))]
                assert admin.post(f"{ruta}/documentos", files=partes).status_code == 201
            _esperar("procesar el pliego", lambda: _sin_trabajo(admin, ruta))
            assert admin.post(f"{ruta}/requisitos/confirmar-pendientes").status_code == 200
            publicada = admin.post(f"{ruta}/publicar")
            assert publicada.status_code == 200, publicada.text
        admin.delete("/api/v1/sesion")
        return str(licitacion["id"])


def test_flujo_de_empresa_de_punta_a_punta(aplicacion: Aplicacion) -> None:
    licitacion_id = _licitacion_publicada(aplicacion)
    with httpx.Client(base_url=aplicacion.url, headers=CSRF, timeout=30) as cliente:
        sesion = cliente.post("/api/v1/sesion", json={"usuario": "SINT-A", "clave": aplicacion.claves["SINT-A"]})
        assert sesion.status_code == 200, sesion.text
        assert sesion.json()["perfil"] == "empresa"

        catalogo = cliente.get("/api/v1/licitaciones").json()["elementos"]
        assert [(x["id"], x["estado"]) for x in catalogo] == [(licitacion_id, "publicada")]
        alta = cliente.post("/api/v1/postulaciones", json={"licitacion_id": licitacion_id})
        assert alta.status_code == 201, alta.text
        postulacion = alta.json()
        assert postulacion["estado"] == "borrador"
        ruta = f"/api/v1/postulaciones/{postulacion['id']}"
        por_texto = {_normalizado(r["texto_literal"]): r["requisito_id"] for r in postulacion["requisitos"]}
        existencia = por_texto[_normalizado(REQUISITO_EXISTENCIA_S1_11)]
        experiencia = por_texto[_normalizado(REQUISITO_EXPERIENCIA_S1_11)]

        cargas = [
            (existencia, "SINT-A-existencia.pdf", certificado_existencia_sint_a()),
            (experiencia, "SINT-A-experiencia.pdf", certificado_experiencia_sint_a()),
        ]
        vinculados = []
        for requisito_id, nombre, contenido in cargas:
            partes = [("archivos", (nombre, contenido, "application/pdf"))]
            subida = cliente.post(f"{ruta}/requisitos/{requisito_id}/evidencias", files=partes)
            assert subida.status_code == 201, subida.text
            assert subida.json()["rechazados"] == []
            vinculados += [d["id"] for d in subida.json()["guardados"]]
        assert len(vinculados) == 2

        def _procesados() -> tuple[bool, list[tuple[str, str]]]:
            documentos = cliente.get("/api/v1/repositorio/documentos").json()["elementos"]
            estados = [(d["nombre"], d["estado"]) for d in documentos if d["id"] in vinculados]
            return all(e == "procesado" for _, e in estados) and len(estados) == 2, estados

        _esperar("procesar las evidencias", _procesados)
        confirmada = cliente.post(f"{ruta}/confirmar")
        assert confirmada.status_code == 202, confirmada.text
        assert cliente.get(ruta).json()["estado"] == "enviada"

        def _fin_del_analisis() -> tuple[bool, dict[str, Any]]:
            avance: dict[str, Any] = cliente.get(f"{ruta}/avance").json()
            return avance["etapa_en_curso"] is None and bool(avance["etapas"]), avance

        avance = _esperar("analizar la postulación", _fin_del_analisis)
        assert "valoracion" in {e["etapa"] for e in avance["etapas"]}

        resultados = cliente.get(f"{ruta}/resultados", params={"limite": 200}).json()["elementos"]
        assert {r["requisito_id"] for r in resultados} == set(por_texto.values())
        for resultado in resultados:
            assert resultado["estado"] is not None, resultado
            if resultado["requisito_id"] not in (existencia, experiencia):
                assert resultado["estado"] == "sin_evidencia", resultado
                assert resultado["origen"] == "regla", resultado
            elif resultado["estado"] in VALORADOS:
                assert resultado["explicacion"], resultado
                assert resultado["cita_evidencia"]["pagina"] >= 1, resultado
            else:
                # Solo se admite la falta de grabación (ver el docstring); cualquier otro fallo del valorador es un error.
                # TODO(HITL-4): grabar la valoración de este recorrido y exigir estados exactos.
                assert resultado["estado"] == "no_analizado", resultado
                assert "grabacion_faltante" in (resultado["motivo"] or ""), resultado

        assert cliente.post(f"{ruta}/confirmar").status_code == 409
