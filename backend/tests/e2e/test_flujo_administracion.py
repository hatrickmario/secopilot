"""G3 del flujo de administración (EBI-113, change `interfaz-administracion`; FR-01 y FR-33).

El mismo recorrido que hace la interfaz, por HTTP contra la API y el worker reales: inicio de sesión con cookie,
borrador desde el código de SECOP II grabado, un ZIP `SINT-` con `pliego_sint_s1()`, un PDF de una página imagen (S2-04,
con el OCR determinista y sin texto incrustado: no pide nada al modelo) y un archivo inválido (S2-02), avance por sondeo hasta que termina,
propuestas con tipo, categoría, página y estado, pendientes resueltos y publicación. Después, la licitación es de solo
lectura y la sesión cerrada ya no vale.

Con las grabaciones de `validacion`, el agente respalda los tres requisitos del pliego (también el sembrado de S1-07,
pendiente de decidir en `S1-status.md`), así que no queda ninguno pendiente: el descarte con motivo de un pendiente lo
cubren la aceptación de `publicar-licitacion` y las pruebas de la interfaz.
"""

import time
from typing import Any

import httpx

from tests.e2e.conftest import Aplicacion
from tests.fabricas.pdf import pliego_sint, pliego_sint_s1
from tests.fabricas.zip import zip_sint

CODIGO = "CO1.NTC.10633812"
CSRF = {"X-Requested-With": "secopilot-web"}
ESPERA_PROCESO_S = 180
SONDEO_S = 1.0
ETAPAS_LICITACION = {"lectura", "clasificacion", "extraccion", "validacion"}


def _esperar_fin(cliente: httpx.Client, licitacion_id: str) -> dict[str, Any]:
    """Sondea el avance hasta que no queda ningún trabajo pendiente ni en curso (ADR-008 §3.9)."""
    limite = time.monotonic() + ESPERA_PROCESO_S
    etag: str | None = None
    avance: dict[str, Any] = {}
    while time.monotonic() < limite:
        respuesta = cliente.get(
            f"/api/v1/licitaciones/{licitacion_id}/avance", headers={"If-None-Match": etag} if etag else {}
        )
        assert respuesta.status_code in (200, 304), respuesta.text
        if respuesta.status_code == 200:
            avance = respuesta.json()
            etag = respuesta.headers.get("ETag")
            activos = sum(e["pendiente"] + e["en_curso"] for e in avance["etapas"])
            if avance["etapas"] and activos == 0:
                return avance
        time.sleep(SONDEO_S)
    raise AssertionError(f"el procesamiento no terminó en {ESPERA_PROCESO_S} s; último avance: {avance}")


def test_flujo_de_administracion_de_punta_a_punta(aplicacion: Aplicacion) -> None:
    with httpx.Client(base_url=aplicacion.url, headers=CSRF, timeout=30) as cliente:
        assert cliente.get("/api/v1/licitaciones").status_code == 401

        sesion = cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": aplicacion.claves["admin"]})
        assert sesion.status_code == 200, sesion.text
        assert sesion.json()["perfil"] == "administracion"
        cookie = cliente.cookies.get("secopilot_sesion")
        assert cookie

        fichas = cliente.get("/api/v1/secop/procesos", params={"codigo": CODIGO})
        assert fichas.status_code == 200, fichas.text
        url_proceso = fichas.json()["fichas"][0]["url"]
        creada = cliente.post("/api/v1/licitaciones", json={"codigo": CODIGO, "url_proceso": url_proceso}, headers=CSRF)
        assert creada.status_code == 201, creada.text
        licitacion = creada.json()
        assert licitacion["estado"] == "borrador"
        ruta = f"/api/v1/licitaciones/{licitacion['id']}"

        lote = zip_sint(
            {
                "SINT-pliego.pdf": pliego_sint_s1(),
                "SINT-escaneado.pdf": pliego_sint(1, paginas_sin_texto=(1,)),
                "SINT-anexos.rar": b"Rar!\x1a\x07\x00 SINT",
            }
        )
        partes = [("archivos", ("SINT-lote.zip", lote, "application/zip"))]
        subida = cliente.post(f"{ruta}/documentos", files=partes, headers=CSRF)
        assert subida.status_code == 201, subida.text
        assert subida.json()["rechazados"] == []
        (documento,) = subida.json()["guardados"]
        assert documento["estado"] == "en_cola"

        avance = _esperar_fin(cliente, licitacion["id"])
        documentos = cliente.get(f"{ruta}/documentos").json()["elementos"]
        # El modelo puede no dar rol al escaneado, que solo tiene nombre: administración se lo fija antes de publicar.
        for dudoso in [d for d in documentos if d["estado"] == "sin_clasificar"]:
            assert dudoso["nombre"].endswith("SINT-escaneado.pdf"), dudoso
            fijado = cliente.patch(f"{ruta}/documentos/{dudoso['id']}", json={"rol": "otro"}, headers=CSRF)
            assert fijado.status_code == 200, fijado.text
            avance = _esperar_fin(cliente, licitacion["id"])
            documentos = cliente.get(f"{ruta}/documentos").json()["elementos"]
        assert {e["etapa"] for e in avance["etapas"]} >= ETAPAS_LICITACION
        # El único fallo admisible es el de esa clasificación sin rol.
        fallidos = [(e["etapa"], f["causa"]) for e in avance["etapas"] for f in e["fallidos"]]
        assert set(fallidos) <= {("clasificacion", "clasificacion:informacion_insuficiente")}, avance
        assert sorted((d["nombre"], d["estado"]) for d in documentos) == [
            ("SINT-lote.zip", "procesado"),
            ("SINT-lote.zip/SINT-escaneado.pdf", "procesado"),
            ("SINT-lote.zip/SINT-pliego.pdf", "procesado"),
        ]
        (escaneado,) = [d for d in documentos if d["nombre"].endswith("SINT-escaneado.pdf")]
        assert escaneado["paginas_ocr"] == {"hechas": 1, "total": 1}
        (expandido,) = [d for d in documentos if d["tipo_contenido"] == "zip"]
        assert [(r["ruta_interna"], r["causa"]) for r in expandido["rechazados"]] == [
            ("SINT-anexos.rar", "formato_no_admitido")
        ]

        requisitos = cliente.get(f"{ruta}/requisitos", params={"limite": 200}).json()["elementos"]
        assert requisitos, "la extracción no dejó propuestas"
        for requisito in requisitos:
            assert requisito["tipo"]
            assert requisito["categoria"]
            assert requisito["pagina"] >= 1
            assert requisito["estado_revision"] in {"validado_automaticamente", "pendiente_revision"}
        pendientes = cliente.get(
            f"{ruta}/requisitos", params={"estado_revision": "pendiente_revision", "limite": 200}
        ).json()["elementos"]
        if pendientes:
            descarte = cliente.patch(
                f"{ruta}/requisitos/{pendientes[0]['id']}",
                json={"accion": "descartar", "motivo": "SINT no aplica a esta contratación"},
                headers=CSRF,
            )
            assert descarte.status_code == 200, descarte.text
            assert descarte.json()["estado_revision"] == "descartado"
        confirmados = cliente.post(f"{ruta}/requisitos/confirmar-pendientes", headers=CSRF)
        assert confirmados.status_code == 200, confirmados.text
        assert confirmados.json()["confirmados"] == max(len(pendientes) - 1, 0)

        publicada = cliente.post(f"{ruta}/publicar", headers=CSRF)
        assert publicada.status_code == 200, publicada.text
        assert publicada.json()["estado"] == "publicada"
        listado = cliente.get("/api/v1/licitaciones").json()["elementos"]
        assert [(x["codigo"], x["estado"]) for x in listado] == [(CODIGO, "publicada")]

        otra = cliente.post(f"{ruta}/documentos", files=partes, headers=CSRF)
        assert otra.status_code == 409, otra.text
        assert cliente.post(f"{ruta}/requisitos/confirmar-pendientes", headers=CSRF).status_code == 409
        descarte_tardio = cliente.patch(
            f"{ruta}/requisitos/{requisitos[0]['id']}",
            json={"accion": "descartar", "motivo": "SINT tarde"},
            headers=CSRF,
        )
        assert descarte_tardio.status_code == 409, descarte_tardio.text

        assert cliente.delete("/api/v1/sesion", headers=CSRF).status_code == 204
    with httpx.Client(base_url=aplicacion.url, cookies={"secopilot_sesion": cookie}, timeout=30) as reutilizado:
        assert reutilizado.get("/api/v1/licitaciones").status_code == 401
