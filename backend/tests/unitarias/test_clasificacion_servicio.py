"""Bordes de la clasificación y de su corrección (EBI-78): carreras entre el `PATCH`, el worker y la publicación."""

import io
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from secopilot.api.app import crear_app
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.documentos import Documento, RolDocumento
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion, LicitacionPublicada
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa, TipoPropietario, Trabajo
from secopilot.ia.clasificacion import cargar_sistema
from secopilot.ia.extraccion import VERSION_PROMPT as VERSION_EXTRACCION
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado, FalloModelo, PeticionModelo
from secopilot.lectores.ocr import MotorOcrDeterminista
from secopilot.servicios.avance import obtener_avance_de
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    ArchivoSubido,
    DocumentoConEstado,
    DocumentoInexistente,
    adjuntar,
    corregir_documento,
    listar_documentos,
)
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar, procesar_siguiente
from tests.fabricas.docx import docx_sint
from tests.fabricas.html import pagina_proceso_sint
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint
from tests.rutas import RAIZ
from tests.unitarias.publicar import publicar_en_almacen

AHORA = datetime(2026, 12, 29, 8, 0, tzinfo=UTC)
ADMIN = OWNER_ADMINISTRACION
LINEA = "SINT El proponente debe aportar el registro mercantil vigente."
SIN_ROL: dict[str, Any] = {"rol": None, "version": None, "categorias": [], "motivo": "SINT"}
PLIEGO: dict[str, Any] = {"rol": "pliego", "version": "unica", "categorias": ["tecnica", "tecnica"], "motivo": "SINT"}
REQUISITOS: dict[str, Any] = {
    "requisitos": [{"texto_literal": LINEA, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}]
}


class _Reloj:
    def __init__(self) -> None:
        self.ahora = AHORA

    def __call__(self) -> datetime:
        return self.ahora


class _Modelo(ClienteSimulado):
    def __init__(self, clasificaciones: Sequence[Any], extracciones: Sequence[Any]) -> None:
        super().__init__([])
        self.colas = {
            "clasificacion": ClienteSimulado(list(clasificaciones)),
            "extraccion": ClienteSimulado(list(extracciones)),
        }
        self.peticiones: list[PeticionModelo] = []

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Any:
        self.peticiones.append(peticion)
        return self.colas[peticion.prompt_id].completar(peticion, intento)


class _Montaje:
    def __init__(
        self,
        clasificaciones: Sequence[Any] = (PLIEGO,),
        extracciones: Sequence[Any] = (REQUISITOS,),
        contenido: bytes | None = None,
        etapas: tuple[str, ...] = ("lectura", "clasificacion", "extraccion"),
        nombre: str = "SINT-a.pdf",
    ) -> None:
        self.reloj = _Reloj()
        self.modelo = _Modelo(clasificaciones, extracciones)
        self.contenedor = Contenedor.en_memoria(
            reloj=self.reloj,
            etapas=set(etapas),
            cliente_modelo=ClienteValidado(self.modelo, concurrencia_max=1, precios=RAIZ / "prompts/precios.yaml"),
            motor_ocr=MotorOcrDeterminista(),
        )
        ficha = FichaSecop("SINT-1", "SINT", None, None, None, None, None, None, "https://sint.invalid/1")
        self.licitacion = uuid4()
        self.contenedor.licitaciones.crear(
            Licitacion(self.licitacion, "SINT-1", EstadoLicitacion.borrador, ficha, AHORA, None), owner_id=ADMIN
        )
        archivo = ArchivoSubido(nombre, io.BytesIO(contenido or pliego_sint(1, LINEA)))
        (guardado,) = adjuntar(self.contenedor, self.licitacion, [archivo], owner_id=ADMIN).guardados
        self.documento_id = guardado.documento.id

    def drenar(self) -> None:
        drenar(self.contenedor)

    def paso(self) -> None:
        assert procesar_siguiente(self.contenedor)

    def documento(self) -> DocumentoConEstado:
        (x,) = listar_documentos(self.contenedor, self.licitacion, owner_id=ADMIN)
        return x

    def rol(self, rol: RolDocumento | None) -> DocumentoConEstado:
        return corregir_documento(self.contenedor, self.licitacion, self.documento_id, {"rol": rol}, owner_id=ADMIN)

    def trabajos(self, etapa: Etapa) -> list[Trabajo]:
        todos = self.contenedor.trabajos.listar_ambito(
            Ambito.licitacion, self.licitacion, tipo_propietario=TipoPropietario.administracion, owner_id=ADMIN
        )
        return [t for t in todos if t.etapa is etapa]

    def requisitos(self) -> int:
        _, total = self.contenedor.requisitos.listar(self.licitacion, owner_id=ADMIN, limite=None)
        return total

    def version_cambios(self) -> int:
        licitacion = self.contenedor.licitaciones.obtener(self.licitacion, owner_id=ADMIN)
        assert licitacion is not None
        return licitacion.version_cambios

    def condiciones(self) -> list[str]:
        with pytest.raises(PublicacionNoPermitida) as error:
            publicar_licitacion(self.contenedor, self.licitacion, owner_id=ADMIN)
        return [str(c) for c in error.value.condiciones]


def test_la_clasificacion_escribe_los_valores_del_sistema_sin_repetir_categorias() -> None:
    montaje = _Montaje()

    montaje.drenar()

    clasificacion = montaje.documento().documento.clasificacion  # type: ignore[union-attr]
    assert clasificacion.rol_sistema is RolDocumento.pliego
    assert clasificacion.categorias_sistema == ("tecnica",)
    (trabajo,) = montaje.trabajos(Etapa.clasificacion)
    assert (trabajo.estado, trabajo.version_prompt) == (EstadoTrabajo.hecho, "v1")


def test_fijar_el_rol_dos_veces_encola_una_sola_extraccion() -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.drenar()
    antes = montaje.version_cambios()

    montaje.rol(RolDocumento.pliego)
    montaje.rol(RolDocumento.otro)

    assert len(montaje.trabajos(Etapa.extraccion)) == 1
    assert montaje.version_cambios() == antes + 3  # las dos correcciones y la extracción encolada
    montaje.drenar()
    montaje.rol(RolDocumento.otro)
    assert (len(montaje.trabajos(Etapa.extraccion)), montaje.requisitos()) == (1, 1)


def test_borrar_el_rol_fijado_bloquea_la_publicacion_y_volver_a_fijarlo_no_duplica() -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.drenar()
    montaje.rol(RolDocumento.pliego)

    borrado = montaje.rol(None)

    assert borrado.estado is EstadoDocumento.sin_clasificar
    assert borrado.causa_fallo == "clasificacion:informacion_insuficiente"
    assert montaje.condiciones() == ["documentos_en_proceso", "documentos_sin_clasificar"]
    montaje.drenar()  # la extracción ya encolada corre
    assert montaje.documento().estado is EstadoDocumento.sin_clasificar
    assert "documentos_sin_clasificar" in montaje.condiciones()
    montaje.rol(RolDocumento.pliego)
    montaje.drenar()
    assert montaje.documento().estado is EstadoDocumento.procesado
    assert (len(montaje.trabajos(Etapa.extraccion)), montaje.requisitos()) == (1, 1)


def test_un_rol_fijado_antes_de_que_falle_la_clasificacion_tambien_extrae() -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.paso()  # lectura
    assert montaje.rol(RolDocumento.pliego).estado is EstadoDocumento.en_cola
    assert montaje.trabajos(Etapa.extraccion) == []

    montaje.drenar()

    assert montaje.documento().estado is EstadoDocumento.procesado
    assert montaje.requisitos() == 1


def test_sin_rol_del_usuario_una_clasificacion_fallida_no_encola_extraccion() -> None:
    montaje = _Montaje([SIN_ROL])

    montaje.drenar()

    assert montaje.trabajos(Etapa.extraccion) == []
    assert montaje.condiciones() == ["documentos_sin_clasificar"]


def _agotar_la_clasificacion(montaje: _Montaje, rol: RolDocumento | None) -> None:
    """Deja sin latido todos los intentos de la clasificación; el rol se fija mientras está en curso."""
    montaje.paso()  # lectura
    umbrales = montaje.contenedor.umbrales
    for _ in range(umbrales.intentos_max):
        assert cola.reclamar(montaje.contenedor, {Etapa.clasificacion}) is not None
        if rol is not None:
            montaje.rol(rol)
        montaje.reloj.ahora += timedelta(seconds=umbrales.latido_vencimiento_s + 1)
        cola.reencolar_vencidos(montaje.contenedor)
    (trabajo,) = montaje.trabajos(Etapa.clasificacion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "infraestructura:LatidoVencido")


def test_si_el_latido_vence_tras_fijar_el_rol_se_encola_la_extraccion() -> None:
    montaje = _Montaje()

    _agotar_la_clasificacion(montaje, RolDocumento.pliego)

    (extraccion,) = montaje.trabajos(Etapa.extraccion)
    assert (extraccion.estado, extraccion.version_prompt) == (EstadoTrabajo.pendiente, VERSION_EXTRACCION)
    assert montaje.documento().estado is EstadoDocumento.en_cola
    montaje.drenar()
    assert montaje.requisitos() == 1


def test_si_el_latido_vence_sin_rol_no_se_encola_la_extraccion() -> None:
    montaje = _Montaje()

    _agotar_la_clasificacion(montaje, None)

    assert montaje.trabajos(Etapa.extraccion) == []
    assert montaje.documento().estado is EstadoDocumento.sin_clasificar


def test_si_no_se_pudo_encolar_tras_guardar_el_rol_repetirlo_la_encola(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.drenar()

    def caida(_: object) -> None:
        raise RuntimeError("SINT")

    with monkeypatch.context() as parche:
        parche.setattr(montaje.contenedor.trabajos, "encolar", caida)
        with pytest.raises(RuntimeError):
            montaje.rol(RolDocumento.pliego)

    assert montaje.documento().estado is EstadoDocumento.sin_clasificar
    assert montaje.condiciones() == ["documentos_sin_clasificar"]
    assert montaje.rol(RolDocumento.pliego).estado is EstadoDocumento.en_cola


def test_si_el_documento_se_retira_al_corregirlo_da_documento_inexistente(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    documentos = montaje.contenedor.documentos
    corregir = documentos.corregir

    def corregir_y_retirar(documento_id: UUID, cambios: Any, **claves: Any) -> None:
        corregir(documento_id, cambios, **claves)
        documentos.eliminar(documento_id, licitacion_id=montaje.licitacion, owner_id=ADMIN)

    monkeypatch.setattr(documentos, "corregir", corregir_y_retirar)

    with pytest.raises(DocumentoInexistente):
        montaje.rol(RolDocumento.otro)


def test_sin_la_etapa_de_extraccion_activa_no_se_encola() -> None:
    montaje = _Montaje([SIN_ROL], etapas=("lectura", "clasificacion"))
    montaje.drenar()

    assert montaje.rol(RolDocumento.pliego).estado is EstadoDocumento.sin_clasificar
    assert montaje.trabajos(Etapa.extraccion) == []


def test_clasificar_una_licitacion_publicada_no_escribe() -> None:
    montaje = _Montaje()
    montaje.paso()
    assert publicar_en_almacen(montaje.contenedor, montaje.licitacion, AHORA)

    montaje.drenar()

    (trabajo,) = montaje.trabajos(Etapa.clasificacion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.hecho, None)
    assert montaje.documento().documento.clasificacion.rol_sistema is None  # type: ignore[union-attr]
    assert montaje.trabajos(Etapa.extraccion) == []


def test_un_documento_retirado_falla_sin_llamar_al_modelo() -> None:
    montaje = _Montaje()
    montaje.paso()
    montaje.contenedor.documentos.eliminar(montaje.documento_id, licitacion_id=montaje.licitacion, owner_id=ADMIN)

    montaje.paso()

    (trabajo,) = montaje.trabajos(Etapa.clasificacion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "lectura:documento_retirado")
    assert montaje.modelo.peticiones == []
    assert montaje.trabajos(Etapa.extraccion) == []


def test_corregir_un_documento_que_no_existe() -> None:
    montaje = _Montaje()

    with pytest.raises(DocumentoInexistente):
        corregir_documento(montaje.contenedor, montaje.licitacion, uuid4(), {"rol": RolDocumento.otro}, owner_id=ADMIN)


def test_el_repositorio_no_escribe_si_la_licitacion_se_publico_entre_tanto() -> None:
    montaje = _Montaje()
    assert publicar_en_almacen(montaje.contenedor, montaje.licitacion, AHORA)
    documentos = montaje.contenedor.documentos

    with pytest.raises(LicitacionPublicada):
        documentos.corregir(
            montaje.documento_id, {"rol": RolDocumento.otro}, licitacion_id=montaje.licitacion, owner_id=ADMIN
        )

    (documento,) = documentos.listar(montaje.licitacion, owner_id=ADMIN)
    assert documento.clasificacion.rol_usuario is None


def test_solo_se_envian_las_tres_primeras_paginas_sin_marcas_de_agua() -> None:
    pdf = pliego_sint(4, "SINT texto repetido", marca_agua="SINT-MARCA")
    montaje = _Montaje(contenido=pdf)

    montaje.drenar()

    (peticion, *_) = montaje.modelo.peticiones
    contenido = peticion.mensajes[0].contenido
    assert "Pagina 3 de 4" in contenido
    assert "Pagina 4 de 4" not in contenido
    assert "SINT-MARCA" not in contenido


def test_el_avance_respeta_el_rol_fijado() -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.drenar()

    def estado() -> tuple[EstadoDocumento, str | None]:
        resultado = obtener_avance_de(
            montaje.contenedor,
            Ambito.licitacion,
            montaje.licitacion,
            tipo_propietario=TipoPropietario.administracion,
            owner_id=ADMIN,
            si_no_coincide=None,
        )
        assert resultado.avance is not None
        (documento,) = resultado.avance.documentos
        return documento.estado, documento.causa

    assert estado() == (EstadoDocumento.sin_clasificar, "clasificacion:informacion_insuficiente")
    montaje.rol(RolDocumento.pliego)
    assert estado() == (EstadoDocumento.en_cola, None)


def test_un_documento_leido_antes_de_esta_etapa_no_bloquea_la_publicacion() -> None:
    montaje = _Montaje(etapas=("lectura", "extraccion"))
    montaje.drenar()

    documento = montaje.documento()

    assert documento.estado is EstadoDocumento.procesado
    assert isinstance(documento.documento, Documento)
    assert documento.documento.clasificacion.rol is None
    assert montaje.condiciones() == ["requisitos_pendientes"]  # sin validación; nada por la clasificación


def test_la_extraccion_que_encola_la_correccion_lleva_la_version_del_prompt_de_extraccion() -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.drenar()

    montaje.rol(RolDocumento.pliego)

    (trabajo,) = montaje.trabajos(Etapa.extraccion)
    assert trabajo.version_prompt == VERSION_EXTRACCION


@pytest.mark.parametrize(
    ("nombre", "contenido", "texto"),
    [
        ("SINT-a.docx", docx_sint(), "SINT Anexo tecnico del proceso"),
        ("SINT-Index.html", pagina_proceso_sint(), "SINT Cuestionario del proceso"),
    ],
)
def test_la_peticion_lleva_el_texto_de_un_docx_y_de_un_html(nombre: str, contenido: bytes, texto: str) -> None:
    montaje = _Montaje(nombre=nombre, contenido=contenido)

    montaje.drenar()

    enviado = montaje.modelo.peticiones[0].mensajes[0].contenido
    assert "<texto>\n" in enviado
    assert texto in enviado


def test_la_peticion_lleva_la_ruta_dentro_del_zip_y_el_prompt_de_sistema() -> None:
    ruta = "SINT carpeta/SINT-b.pdf"
    montaje = _Montaje(nombre="SINT-a.zip", contenido=zip_sint({ruta: pliego_sint(1, LINEA)}))

    montaje.drenar()

    peticion = montaje.modelo.peticiones[0]
    assert peticion.mensajes[0].contenido.startswith(f"<nombre_archivo>\nSINT-a.zip/{ruta}\n</nombre_archivo>")
    assert peticion.sistema == cargar_sistema(montaje.contenedor.directorio_prompts)


def test_un_rechazo_del_modelo_deja_el_documento_sin_clasificar() -> None:
    class _Rechaza:
        def completar(self, peticion: PeticionModelo, intento: int = 0) -> Any:
            raise FalloModelo("rechazo", prompt_id=peticion.prompt_id, huella="SINT")

    montaje = _Montaje()
    montaje.modelo.colas["clasificacion"] = _Rechaza()  # type: ignore[assignment]

    montaje.drenar()

    documento = montaje.documento()
    assert (documento.estado, documento.causa_fallo) == (EstadoDocumento.sin_clasificar, "modelo:rechazo")
    assert montaje.trabajos(Etapa.extraccion) == []


def test_cada_clasificacion_se_escribe_solo_en_su_documento() -> None:
    otro = {**PLIEGO, "rol": "adenda"}
    montaje = _Montaje([PLIEGO, otro], [REQUISITOS, REQUISITOS])
    archivo = ArchivoSubido("SINT-b.pdf", io.BytesIO(pliego_sint(1, "SINT otra linea")))
    adjuntar(montaje.contenedor, montaje.licitacion, [archivo], owner_id=ADMIN)

    montaje.drenar()

    roles = {
        x.documento.nombre: x.documento.clasificacion.rol_sistema  # type: ignore[union-attr]
        for x in listar_documentos(montaje.contenedor, montaje.licitacion, owner_id=ADMIN)
    }
    assert roles == {"SINT-a.pdf": RolDocumento.pliego, "SINT-b.pdf": RolDocumento.adenda}


def test_corregir_por_la_api_un_documento_de_otro_borrador_da_404() -> None:
    montaje = _Montaje()
    otra = uuid4()
    ficha = FichaSecop("SINT-2", "SINT", None, None, None, None, None, None, "https://sint.invalid/2")
    montaje.contenedor.licitaciones.crear(
        Licitacion(otra, "SINT-2", EstadoLicitacion.borrador, ficha, AHORA, None), owner_id=ADMIN
    )
    montaje.contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    cliente = TestClient(crear_app(montaje.contenedor), headers={"X-Requested-With": "secopilot-web"})
    assert cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": "SINT-clave"}).status_code == 200

    respuesta = cliente.patch(f"/api/v1/licitaciones/{otra}/documentos/{montaje.documento_id}", json={"rol": "otro"})

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("documento-no-encontrado")
    assert montaje.documento().documento.clasificacion.rol_usuario is None  # type: ignore[union-attr]
