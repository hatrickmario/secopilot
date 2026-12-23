"""Servicio de sesiones, dependencias de perfil, errores RFC 9457 y `crear_cuenta`, con reloj inyectado."""

import hashlib
import warnings
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore", message=r"The opentelemetry\._logs module is deprecated", category=DeprecationWarning
    )
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient

from secopilot.api import crear_cuenta
from secopilot.api.app import crear_app
from secopilot.api.dependencias import administracion_actual, declarar, empresa_actual, exigir_perfil
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.sesiones import CuentaExistente

CSRF = {"X-Requested-With": "secopilot-web"}
EMPRESA = UUID("00000000-0000-4000-8000-00000000000a")
T0 = datetime(2026, 12, 15, 8, 0, tzinfo=UTC)


class Reloj:
    def __init__(self) -> None:
        self.ahora = T0

    def __call__(self) -> datetime:
        return self.ahora

    def avanzar(self, **tiempo: float) -> None:
        self.ahora += timedelta(**tiempo)


@pytest.fixture
def reloj() -> Reloj:
    return Reloj()


@pytest.fixture
def contenedor(reloj: Reloj) -> Contenedor:
    instancia = Contenedor.en_memoria(reloj=reloj)
    instancia.crear_cuenta("admin", "SINT-admin", "administracion")
    instancia.crear_cuenta("SINT-A", "SINT-a", Perfil.EMPRESA, str(EMPRESA))
    return instancia


def _cliente(contenedor: Contenedor, usuario: str | None = None, clave: str = "") -> TestClient:
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    if usuario:
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave}).status_code == 200
    return cliente


# --- vigencia de la sesión -------------------------------------------------------------------------------------


def test_la_sesion_vence_a_las_8_horas_sin_uso(contenedor: Contenedor, reloj: Reloj) -> None:
    cliente = _cliente(contenedor, "admin", "SINT-admin")

    reloj.avanzar(hours=7, minutes=59)
    assert cliente.get("/api/v1/sesion").status_code == 200
    reloj.avanzar(hours=8)
    respuesta = cliente.get("/api/v1/sesion")

    assert respuesta.status_code == 401
    assert respuesta.json()["type"].endswith("/no-autenticado")


def test_cada_uso_renueva_la_inactividad_pero_no_pasa_de_24_horas(contenedor: Contenedor, reloj: Reloj) -> None:
    cliente = _cliente(contenedor, "admin", "SINT-admin")

    for _ in range(3):
        reloj.avanzar(hours=7)
        assert cliente.get("/api/v1/sesion").status_code == 200
    # A las 28 h pasó el máximo de 24 h, aunque el último uso fue hace solo 7 h.
    reloj.avanzar(hours=7)
    assert cliente.get("/api/v1/sesion").status_code == 401


def test_el_reloj_puede_devolver_horas_sin_zona(contenedor: Contenedor) -> None:
    ingenuo = Contenedor.en_memoria(reloj=lambda: datetime(2026, 12, 15, 8, 0))  # noqa: DTZ001
    ingenuo.crear_cuenta("admin", "SINT-admin", "administracion")

    assert _cliente(ingenuo, "admin", "SINT-admin").get("/api/v1/sesion").status_code == 200


def test_cerrar_una_sesion_ya_cerrada_no_falla(contenedor: Contenedor) -> None:
    sesion = contenedor.sesiones.iniciar("admin", "SINT-admin")
    assert sesion is not None
    actual = contenedor.sesiones.resolver(sesion[0])
    assert actual is not None

    contenedor.sesiones.cerrar(actual.token_hash)
    contenedor.sesiones.cerrar(actual.token_hash)
    contenedor.sesiones.cerrar("no-existe")

    assert contenedor.sesiones.resolver(sesion[0]) is None


def test_sin_token_no_hay_sesion(contenedor: Contenedor) -> None:
    assert contenedor.sesiones.resolver(None) is None
    assert contenedor.sesiones.resolver("") is None


def test_un_token_desconocido_no_es_sesion(contenedor: Contenedor) -> None:
    assert contenedor.sesiones.resolver("no-lo-emitimos") is None


def test_el_token_no_se_guarda_en_claro(contenedor: Contenedor) -> None:
    resultado = contenedor.sesiones.iniciar("admin", "SINT-admin")
    assert resultado is not None

    assert contenedor.almacen_cuentas.sesion_por_token(resultado[0]) is None
    guardada = contenedor.almacen_cuentas.sesion_por_token(hashlib.sha256(resultado[0].encode()).hexdigest())
    assert guardada is not None
    assert len(guardada.token_hash) == 64


def test_una_cuenta_inactiva_no_inicia_sesion_ni_conserva_la_sesion(contenedor: Contenedor) -> None:
    resultado = contenedor.sesiones.iniciar("SINT-A", "SINT-a")
    assert resultado is not None
    cuenta = contenedor.almacen_cuentas.cuenta_por_usuario("SINT-A")
    assert cuenta is not None
    contenedor.almacen_cuentas.guardar_cuenta(replace(cuenta, activa=False))

    assert contenedor.sesiones.resolver(resultado[0]) is None
    assert contenedor.sesiones.iniciar("SINT-A", "SINT-a") is None


# --- cuentas ---------------------------------------------------------------------------------------------------


def test_usuario_repetido_o_empresa_repetida(contenedor: Contenedor) -> None:
    with pytest.raises(CuentaExistente):
        contenedor.crear_cuenta("admin", "SINT-x", "administracion")
    with pytest.raises(CuentaExistente):
        contenedor.crear_cuenta("SINT-C", "SINT-x", "empresa", EMPRESA)


def test_actualizar_cambia_la_clave(contenedor: Contenedor) -> None:
    contenedor.sesiones.crear_cuenta("admin", "SINT-nueva", Perfil.ADMINISTRACION, actualizar=True)

    assert contenedor.sesiones.iniciar("admin", "SINT-admin") is None
    assert contenedor.sesiones.iniciar("admin", "SINT-nueva") is not None


def test_perfil_y_empresa_deben_ser_coherentes(contenedor: Contenedor) -> None:
    with pytest.raises(ValueError, match="necesita"):
        contenedor.crear_cuenta("SINT-C", "SINT-x", "empresa")


def test_el_usuario_distingue_mayusculas(contenedor: Contenedor) -> None:
    assert contenedor.sesiones.iniciar("ADMIN", "SINT-admin") is None
    contenedor.crear_cuenta("ADMIN", "SINT-otra", "administracion")
    assert contenedor.sesiones.iniciar("ADMIN", "SINT-admin") is None
    assert contenedor.sesiones.iniciar("admin", "SINT-admin") is not None


def test_desde_config_no_conecta() -> None:
    from secopilot.config import Config
    from secopilot.persistencia.cuentas import AlmacenCuentasSql

    config = Config(base_datos_url="mariadb+pymysql://u:p@127.0.0.1:3306/x")  # no se conecta hasta la primera consulta
    contenedor = Contenedor.desde_config(config)

    assert isinstance(contenedor.almacen_cuentas, AlmacenCuentasSql)


# --- perfiles: rutas de prueba con la misma dependencia de producción -------------------------------------------


def _app_con_rutas(contenedor: Contenedor) -> FastAPI:
    app = crear_app(contenedor)

    @app.get("/api/v1/prueba/admin", **declarar("administracion"))
    def solo_admin(_: Any = Depends(exigir_perfil(Perfil.ADMINISTRACION))) -> dict[str, str]:  # noqa: B008
        return {"ok": "admin"}

    @app.post("/api/v1/prueba/empresa", **declarar("empresa"))
    def solo_empresa(propietario: OwnerId = Depends(empresa_actual)) -> dict[str, str]:  # noqa: B008
        return {"owner": str(propietario)}

    @app.get("/api/v1/prueba/propietario", **declarar("administracion"))
    def propietario_admin(propietario: OwnerId = Depends(administracion_actual)) -> dict[str, str]:  # noqa: B008
        return {"owner": str(propietario)}

    return app


def _sesion(contenedor: Contenedor, usuario: str, clave: str) -> TestClient:
    cliente = TestClient(_app_con_rutas(contenedor), headers=dict(CSRF))
    assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave}).status_code == 200
    return cliente


def test_empresa_en_ruta_de_administracion_da_403(contenedor: Contenedor) -> None:
    respuesta = _sesion(contenedor, "SINT-A", "SINT-a").get("/api/v1/prueba/admin")

    assert respuesta.status_code == 403
    assert respuesta.headers["content-type"] == "application/problem+json"
    assert respuesta.json()["type"] == "https://secopilot.local/problemas/perfil-no-autorizado"


def test_administracion_en_ruta_de_empresa_da_403(contenedor: Contenedor) -> None:
    assert _sesion(contenedor, "admin", "SINT-admin").post("/api/v1/prueba/empresa").status_code == 403


def test_el_perfil_correcto_pasa_y_da_su_owner(contenedor: Contenedor) -> None:
    assert _sesion(contenedor, "admin", "SINT-admin").get("/api/v1/prueba/admin").json() == {"ok": "admin"}
    assert _sesion(contenedor, "SINT-A", "SINT-a").post("/api/v1/prueba/empresa").json() == {"owner": str(EMPRESA)}
    assert _sesion(contenedor, "admin", "SINT-admin").get("/api/v1/prueba/propietario").json() == {
        "owner": str(OWNER_ADMINISTRACION)
    }


def test_sin_sesion_da_401_antes_que_csrf_y_con_sesion_sin_cabecera_da_403_csrf(contenedor: Contenedor) -> None:
    anonimo = TestClient(_app_con_rutas(contenedor))
    assert anonimo.post("/api/v1/prueba/empresa").json()["type"].endswith("/no-autenticado")

    cliente = _sesion(contenedor, "SINT-A", "SINT-a")
    del cliente.headers["X-Requested-With"]
    respuesta = cliente.post("/api/v1/prueba/empresa")
    assert respuesta.status_code == 403
    assert respuesta.json()["type"].endswith("/csrf")


def test_iniciar_sesion_sin_cabecera_da_403_csrf(contenedor: Contenedor) -> None:
    respuesta = TestClient(crear_app(contenedor)).post("/api/v1/sesion", json={"usuario": "admin", "clave": "x"})

    assert respuesta.status_code == 403
    assert respuesta.json()["type"].endswith("/csrf")


def test_las_operaciones_declaran_perfil_401_y_403(contenedor: Contenedor) -> None:
    documento = _app_con_rutas(contenedor).openapi()

    for ruta, item in documento["paths"].items():
        for metodo, operacion in item.items():
            if operacion["x-perfil"] != "publico":
                assert {"401", "403"} <= set(operacion["responses"]), f"{metodo} {ruta}"
    assert documento["paths"]["/api/v1/prueba/admin"]["get"]["x-perfil"] == "administracion"
    assert documento["paths"]["/api/v1/prueba/empresa"]["post"]["x-perfil"] == "empresa"


# --- errores RFC 9457 ------------------------------------------------------------------------------------------


def test_404_405_y_422_son_problemas(contenedor: Contenedor) -> None:
    cliente = _cliente(contenedor)

    inexistente = cliente.get("/api/v1/no-existe")
    metodo = cliente.post("/api/v1/salud")
    invalido = cliente.post("/api/v1/sesion", json={"usuario": "admin"})

    for respuesta, estado, codigo in ((inexistente, 404, "no-encontrado"), (metodo, 405, "metodo-no-permitido")):
        assert respuesta.status_code == estado
        assert respuesta.headers["content-type"] == "application/problem+json"
        assert respuesta.json()["type"] == f"https://secopilot.local/problemas/{codigo}"
    assert invalido.status_code == 422
    assert invalido.json()["type"].endswith("/validacion")
    assert "usuario" not in invalido.json()["detail"] or "clave" in invalido.json()["detail"]


def test_el_405_lleva_allow(contenedor: Contenedor) -> None:
    respuesta = _cliente(contenedor).post("/api/v1/salud")

    assert respuesta.status_code == 405
    assert "GET" in respuesta.headers["allow"]


def test_un_error_http_conserva_las_cabeceras_que_trae(contenedor: Contenedor) -> None:
    app = crear_app(contenedor)
    from fastapi import HTTPException

    @app.get("/api/v1/prueba/limite")
    def limite() -> None:
        raise HTTPException(429, "despacio", headers={"Retry-After": "7"})

    respuesta = TestClient(app).get("/api/v1/prueba/limite")

    assert respuesta.status_code == 429
    assert respuesta.headers["retry-after"] == "7"
    assert respuesta.headers["content-type"] == "application/problem+json"


def test_un_error_inesperado_es_un_problema_sin_detalles(contenedor: Contenedor) -> None:
    app = crear_app(contenedor)

    @app.get("/api/v1/prueba/falla")
    def falla() -> None:
        raise RuntimeError("SINT-secreto: no debe salir")

    respuesta = TestClient(app, raise_server_exceptions=False).get("/api/v1/prueba/falla")

    assert respuesta.status_code == 500
    assert respuesta.headers["content-type"] == "application/problem+json"
    assert respuesta.json() == {
        "type": "https://secopilot.local/problemas/error-interno",
        "title": "Error interno",
        "status": 500,
        "detail": "Ocurrió un error inesperado. Inténtalo de nuevo.",
    }
    assert "SINT-secreto" not in respuesta.text


def test_otro_error_http_conserva_su_estado(contenedor: Contenedor) -> None:
    app = crear_app(contenedor)
    from fastapi import HTTPException

    @app.get("/api/v1/prueba/teapot")
    def teapot() -> None:
        raise HTTPException(418, "soy una tetera")

    respuesta = TestClient(app).get("/api/v1/prueba/teapot")

    assert respuesta.status_code == 418
    assert respuesta.json()["type"].endswith("/error-http")


# --- python -m secopilot.api.crear_cuenta ------------------------------------------------------------------------


def _entorno() -> dict[str, str]:
    return {"SECOPILOT_CLAVE_ADMIN": "SINT-1", "SECOPILOT_CLAVE_SINT_A": "SINT-2", "SECOPILOT_CLAVE_SINT_B": "SINT-3"}


def test_desarrollo_crea_las_tres_cuentas_y_es_idempotente(contenedor: Contenedor) -> None:
    vacio = Contenedor.en_memoria()
    crear_cuenta.crear_cuentas_desarrollo(vacio, _entorno())
    entorno = _entorno() | {"SECOPILOT_CLAVE_ADMIN": "SINT-nueva"}
    assert crear_cuenta.crear_cuentas_desarrollo(vacio, entorno) == ["admin", "SINT-A", "SINT-B"]

    assert vacio.sesiones.iniciar("admin", "SINT-1") is None
    assert vacio.sesiones.iniciar("admin", "SINT-nueva") is not None
    b = vacio.sesiones.iniciar("SINT-B", "SINT-3")
    assert b is not None
    assert b[1].empresa_id == UUID("00000000-0000-4000-8000-00000000000b")


def test_desarrollo_sin_una_variable_no_crea_nada() -> None:
    vacio = Contenedor.en_memoria()
    entorno = _entorno()
    del entorno["SECOPILOT_CLAVE_SINT_B"]

    with pytest.raises(ValueError, match="SECOPILOT_CLAVE_SINT_B"):
        crear_cuenta.crear_cuentas_desarrollo(vacio, entorno)
    assert vacio.sesiones.iniciar("admin", "SINT-1") is None


def test_main_desarrollo_y_errores(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    vacio = Contenedor.en_memoria()
    for variable in _entorno():
        monkeypatch.delenv(variable, raising=False)

    assert crear_cuenta.main(["--desarrollo"], vacio) == 1
    assert "faltan variables" in capsys.readouterr().err
    for variable, valor in _entorno().items():
        monkeypatch.setenv(variable, valor)
    assert crear_cuenta.main(["--desarrollo"], vacio) == 0
    assert "admin" in capsys.readouterr().out


def test_main_pide_la_clave_sin_eco(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    vacio = Contenedor.en_memoria()
    pedidos: list[str] = []

    def pedir(pregunta: str) -> str:
        pedidos.append(pregunta)
        return "SINT-clave"

    monkeypatch.setattr("getpass.getpass", pedir)
    empresa = str(uuid4())

    assert crear_cuenta.main(["--usuario", "SINT-Z", "--perfil", "empresa", "--empresa-id", empresa], vacio) == 0
    assert pedidos
    assert vacio.sesiones.iniciar("SINT-Z", "SINT-clave") is not None
    assert crear_cuenta.main(["--usuario", "SINT-Z", "--perfil", "empresa", "--empresa-id", empresa], vacio) == 1
    assert crear_cuenta.main(["--usuario", "SINT-Y", "--perfil", "empresa"], vacio) == 1
    assert "necesita" in capsys.readouterr().err


def test_main_sin_argumentos_es_un_error_de_uso(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as salida:
        crear_cuenta.main([], Contenedor.en_memoria())

    assert salida.value.code == 2
    assert "--usuario" in capsys.readouterr().err


# --- el OpenAPI declara los errores como application/problem+json -----------------------------------------------


def _respuestas(contenedor: Contenedor) -> dict[str, dict[str, Any]]:
    documento = _app_con_rutas(contenedor).openapi()
    return {
        f"{metodo.upper()} {ruta}": operacion["responses"]
        for ruta, item in documento["paths"].items()
        for metodo, operacion in item.items()
    }


def test_401_403_y_422_son_problemas_en_el_openapi(contenedor: Contenedor) -> None:
    referencia = {"$ref": "#/components/schemas/Problema"}
    for nombre, respuestas in _respuestas(contenedor).items():
        for codigo in ("401", "403", "422"):
            if codigo in respuestas:
                assert respuestas[codigo]["content"] == {"application/problem+json": {"schema": referencia}}, (
                    nombre,
                    codigo,
                )
    respuestas = _respuestas(contenedor)
    for nombre in ("GET /api/v1/sesion", "DELETE /api/v1/sesion", "POST /api/v1/sesion", "GET /api/v1/prueba/admin"):
        assert {"401", "403"} <= set(respuestas[nombre]), nombre


def test_la_422_por_defecto_de_fastapi_ya_no_esta(contenedor: Contenedor) -> None:
    documento = _app_con_rutas(contenedor).openapi()

    assert {"HTTPValidationError", "ValidationError"}.isdisjoint(documento["components"]["schemas"])
    assert documento["components"]["schemas"]["Problema"]["required"] == ["type", "title", "status", "detail"]
    assert "422" in _respuestas(contenedor)["POST /api/v1/sesion"]


def test_pedir_el_openapi_dos_veces_da_lo_mismo(contenedor: Contenedor) -> None:
    app = crear_app(contenedor)

    assert app.openapi() == app.openapi()
    assert app.openapi() is app.openapi_schema


def test_iniciar_sesion_describe_sus_propios_401_y_403(contenedor: Contenedor) -> None:
    respuestas = _respuestas(contenedor)["POST /api/v1/sesion"]

    assert respuestas["401"]["description"] == "Credenciales inválidas"
    assert respuestas["403"]["description"] == "Falta la cabecera CSRF"


def test_el_problema_vive_en_contrato() -> None:
    from secopilot.contrato.problema import Problema

    assert Problema.model_fields.keys() == {
        "type",
        "title",
        "status",
        "detail",
        "condiciones_incumplidas",  # extensión de `publicacion-no-permitida` (S1-08)
        "estado",  # extensión de `documento-no-vinculable` (S1-10)
        "documento_ids",  # extensión de `evidencia-ilegible` (EBI-142)
    }
