"""Contenedor de dependencias de la aplicación (diseño común de `backlog/sprints/S1-plan.md` §4).

Cada historia añade sus piezas. `en_memoria()` da implementaciones deterministas para G1 y `desde_config()` las reales.
"""

import os
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from uuid import UUID

from opentelemetry import trace
from opentelemetry.trace import Tracer, TracerProvider

from secopilot.config import Config
from secopilot.contrato.huellas import huella_archivo, huella_prompts
from secopilot.contrato.sesion import Cuenta
from secopilot.dominio.cuentas import Perfil
from secopilot.dominio.trabajos import Etapa
from secopilot.ia.clasificacion import VERSION_PROMPT as VERSION_CLASIFICACION
from secopilot.ia.embebedor import Embebedor, EmbebedorBgeM3, EmbebedorDeterminista
from secopilot.ia.extraccion import VERSION_PROMPT as VERSION_EXTRACCION
from secopilot.ia.modelo import ClienteModelo, ClienteSimulado, ClienteValidado, crear_cliente_modelo
from secopilot.ia.reordenador import ReordenadorBge
from secopilot.ia.umbrales import RUTA_UMBRALES, Umbrales, cargar_umbrales
from secopilot.ia.validacion import VERSION_PROMPT as VERSION_VALIDACION
from secopilot.ia.valoracion import VERSION_PROMPT as VERSION_VALORACION
from secopilot.lectores.ocr import TIEMPO_LECTURA_WORKER_S, MotorOcr, MotorOcrDeterminista, MotorOcrHttp
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.bloques import BloqueRepositorio
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.documentos import DocumentoEmpresaRepositorio, DocumentoRepositorio
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.persistencia.indice import IndiceFragmentos, IndiceFragmentosMemoria, IndiceFragmentosQdrant
from secopilot.persistencia.licitaciones import CatalogoPublicado, LicitacionRepositorio
from secopilot.persistencia.objetos import AlmacenObjetosS3
from secopilot.persistencia.ocr import OcrRepositorio
from secopilot.persistencia.postulaciones import PostulacionRepositorio
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.persistencia.secop import ClienteSecop, ClienteSecopReal, ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.clasificacion import etapa_clasificacion
from secopilot.servicios.etapas import RegistroEtapas
from secopilot.servicios.extraccion import etapa_extraccion
from secopilot.servicios.indexacion import etapa_indexacion
from secopilot.servicios.lectura import etapa_lectura
from secopilot.servicios.memoria import (
    AlmacenCuentasMemoria,
    AlmacenEjecucionesMemoria,
    AlmacenObjetosMemoria,
    AlmacenTrabajosMemoria,
    BloqueRepositorioMemoria,
    DocumentoEmpresaRepositorioMemoria,
    DocumentoRepositorioMemoria,
    LicitacionRepositorioMemoria,
    OcrRepositorioMemoria,
    PostulacionRepositorioMemoria,
    RequisitoRepositorioMemoria,
)
from secopilot.servicios.ocr import ControlOcr
from secopilot.servicios.puertos import (
    AlmacenCuentas,
    AlmacenEjecuciones,
    AlmacenObjetos,
    AlmacenTrabajos,
    RepositorioBloques,
    RepositorioDocumentos,
    RepositorioDocumentosEmpresa,
    RepositorioLicitaciones,
    RepositorioOcr,
    RepositorioPostulaciones,
    RepositorioRequisitos,
)
from secopilot.servicios.sesiones import Reloj, ServicioSesiones
from secopilot.servicios.validacion import etapa_validacion
from secopilot.servicios.valoracion import Valorador, ValoradorFijo, etapa_valoracion
from secopilot.servicios.valorador import ValoradorModelo

# Las grabaciones del repositorio (`backend/tests/grabaciones/secop`), resueltas desde este archivo: no dependen del
# directorio actual. Son la fuente por defecto de `Contenedor.en_memoria()`.
GRABACIONES_SECOP = Path(__file__).resolve().parents[3] / "tests" / "grabaciones" / "secop"


def _grabaciones_secop() -> Path:
    """La carpeta de grabaciones de `en_memoria()`.

    Es `SECOPILOT_GRABACIONES_SECOP_DIR` si está en el entorno del proceso (así se apunta a otra carpeta) y, si no, la
    del repositorio. No lee `Config` ni `.env`, y el directorio actual no cuenta.
    """
    directorio = os.environ.get("SECOPILOT_GRABACIONES_SECOP_DIR")
    return Path(directorio) if directorio else GRABACIONES_SECOP


def _ahora_utc() -> datetime:
    return datetime.now(UTC)


def directorio_de_prompts(config: Config) -> Path:
    """`SECOPILOT_PROMPTS_DIR`, resuelto contra el directorio actual si es relativo."""
    return config.prompts_dir if config.prompts_dir.is_absolute() else Path.cwd() / config.prompts_dir


def crear_cliente_secop(config: Config) -> ClienteSecop:
    """El cliente de SECOP II que dice `SECOPILOT_CLIENTE_SECOP`: `real` (datos.gov.co) o `reproducir` (grabaciones)."""
    if config.cliente_secop == "reproducir":
        return ClienteSecopReproductor(config.grabaciones_secop_dir)
    secreto = config.secop_api_key_secret.get_secret_value() if config.secop_api_key_secret else None
    return ClienteSecopReal(config.secop_api_key_id, secreto)


def crear_motor_ocr(config: Config) -> MotorOcr | None:
    """El motor que dice `SECOPILOT_MOTOR_OCR`; con `ninguno`, las páginas sin texto se quedan sin leer."""
    if config.motor_ocr == "determinista":
        return MotorOcrDeterminista()
    if config.motor_ocr == "http":
        return MotorOcrHttp(config.ocr_url, timeout_s=TIEMPO_LECTURA_WORKER_S)
    return None


class Contenedor:
    """Reúne los almacenes y los servicios que usa la API. Cada historia añade sus almacenes como argumentos."""

    def __init__(
        self,
        almacen_cuentas: AlmacenCuentas,
        almacen_trabajos: AlmacenTrabajos,
        licitaciones: RepositorioLicitaciones,
        cliente_secop: ClienteSecop,
        umbrales: Umbrales,
        reloj: Reloj = _ahora_utc,
        etapas: set[str] | None = None,
        *,
        ejecuciones: AlmacenEjecuciones | None = None,
        documentos: RepositorioDocumentos | None = None,
        documentos_empresa: RepositorioDocumentosEmpresa | None = None,
        bloques: RepositorioBloques | None = None,
        requisitos: RepositorioRequisitos | None = None,
        postulaciones: RepositorioPostulaciones | None = None,
        objetos: AlmacenObjetos | None = None,
        indice: IndiceFragmentos | None = None,
        cliente_modelo: ClienteModelo | None = None,
        valorador: Valorador | None = None,
        tracer_provider: TracerProvider | None = None,
        commit: str = "desconocido",
        directorio_prompts: Path = RUTA_UMBRALES.parent,
        motor_ocr: MotorOcr | None = None,
        ocr: RepositorioOcr | None = None,
    ) -> None:
        self.almacen_cuentas = almacen_cuentas
        self.umbrales = umbrales
        self.reloj = reloj
        self.sesiones = ServicioSesiones(
            almacen_cuentas, reloj, umbrales.sesion_inactividad_h, umbrales.sesion_maxima_h
        )
        self.trabajos = almacen_trabajos
        self.etapas = RegistroEtapas(etapas)
        self.etapas.registrar(Etapa.lectura, etapa_lectura)  # la de S1-05; una prueba puede sustituirla
        self.etapas.registrar(
            Etapa.clasificacion, etapa_clasificacion, version_prompt=VERSION_CLASIFICACION
        )  # solo en el ámbito `licitacion`
        self.etapas.registrar(Etapa.extraccion, etapa_extraccion, version_prompt=VERSION_EXTRACCION)
        self.etapas.registrar(Etapa.validacion, etapa_validacion, version_prompt=VERSION_VALIDACION)
        self.etapas.registrar(
            Etapa.valoracion, etapa_valoracion, version_prompt=VERSION_VALORACION
        )  # solo en el ámbito `postulacion`
        self.etapas.registrar(Etapa.indexacion, etapa_indexacion)  # la de S1-09b; solo en el ámbito `repositorio`
        self.licitaciones = licitaciones
        self.catalogo = CatalogoPublicado(licitaciones)
        self.cliente_secop = cliente_secop
        self.documentos: RepositorioDocumentos = documentos or DocumentoRepositorioMemoria()
        self.documentos_empresa: RepositorioDocumentosEmpresa = (
            documentos_empresa or DocumentoEmpresaRepositorioMemoria()
        )
        if isinstance(
            almacen_trabajos, AlmacenTrabajosMemoria
        ):  # `cerrar` comprueba que el documento sigue, como la FK
            if isinstance(self.documentos, DocumentoRepositorioMemoria):
                almacen_trabajos.documentos = self.documentos
            if isinstance(self.documentos_empresa, DocumentoEmpresaRepositorioMemoria):
                almacen_trabajos.documentos_empresa = self.documentos_empresa
            if isinstance(self.documentos, DocumentoRepositorioMemoria):
                almacen_trabajos.requisitos.documentos = self.documentos
        if isinstance(licitaciones, LicitacionRepositorioMemoria) and isinstance(
            self.documentos, DocumentoRepositorioMemoria
        ):  # `corregir` exige el borrador, como la transacción real
            self.documentos.licitaciones = licitaciones
        self.bloques: RepositorioBloques = self._bloques_de(almacen_trabajos, bloques)
        # Con la cola en memoria, los requisitos son los suyos: `cerrar` escribe en ellos.
        self.requisitos: RepositorioRequisitos = (
            almacen_trabajos.requisitos
            if isinstance(almacen_trabajos, AlmacenTrabajosMemoria)
            else requisitos or RequisitoRepositorioMemoria()
        )
        if isinstance(licitaciones, LicitacionRepositorioMemoria):  # comprueban el borrador, como MariaDB
            if isinstance(almacen_trabajos, AlmacenTrabajosMemoria):
                almacen_trabajos.licitaciones = licitaciones
            if isinstance(self.requisitos, RequisitoRepositorioMemoria):
                self.requisitos.licitaciones = licitaciones
        # Asignable. Sin motor, las páginas sin texto quedan `requiere_ocr` y sin bloques.
        self.motor_ocr: MotorOcr | None = motor_ocr
        self.ocr: RepositorioOcr = ocr or OcrRepositorioMemoria()
        self.control_ocr = ControlOcr(umbrales.OCR_CONCURRENCIA_MAX)
        # Con la cola en memoria, las postulaciones son las suyas: `cerrar` escribe en ellas sus resultados.
        self.postulaciones: RepositorioPostulaciones = (
            almacen_trabajos.postulaciones
            if isinstance(almacen_trabajos, AlmacenTrabajosMemoria)
            else postulaciones or PostulacionRepositorioMemoria(almacen_trabajos.encolar)
        )
        # Asignable. Sin uno con modelo (en memoria), un requisito con evidencias queda «No analizado».
        self.valorador: Valorador = valorador or ValoradorFijo({})
        self.objetos: AlmacenObjetos = objetos or AlmacenObjetosMemoria()
        # Sin índice real, uno en memoria con el embebedor determinista: ni modelo ni Qdrant.
        self.indice: IndiceFragmentos = indice or IndiceFragmentosMemoria(EmbebedorDeterminista())
        self.ejecuciones: AlmacenEjecuciones = ejecuciones or AlmacenEjecucionesMemoria()
        # Asignable: las pruebas ponen un modelo simulado; el worker lo da a cada etapa (`Contexto.modelo`).
        self.cliente_modelo: ClienteModelo = cliente_modelo or ClienteValidado(
            ClienteSimulado([]),
            concurrencia_max=umbrales.MODELO_CONCURRENCIA_MAX,
            precios=directorio_prompts / "precios.yaml",
        )
        self.tracer: Tracer = (tracer_provider or trace.get_tracer_provider()).get_tracer("secopilot.trabajos")
        self.commit = commit
        self.directorio_prompts = directorio_prompts

    @staticmethod
    def _bloques_de(almacen_trabajos: AlmacenTrabajos, bloques: RepositorioBloques | None) -> RepositorioBloques:
        """Con la cola en memoria, el repositorio es el suyo: `cerrar` escribe ahí y el contenedor lee de ahí."""
        if isinstance(almacen_trabajos, AlmacenTrabajosMemoria):
            if bloques is not None and bloques is not almacen_trabajos.bloques:
                raise ValueError("los bloques deben ser los de la cola en memoria: `cerrar` escribe en ellos")
            return almacen_trabajos.bloques
        return bloques or BloqueRepositorioMemoria()

    @cached_property
    def huella_prompts(self) -> str:
        """`secopilot.prompts.sha256` (ADR-009 §4.4): se calcula una vez por proceso."""
        return huella_prompts(self.directorio_prompts)

    @cached_property
    def huella_umbrales(self) -> str | None:
        return huella_archivo(self.directorio_prompts / "umbrales.yaml")

    @cached_property
    def huella_precios(self) -> str | None:
        return huella_archivo(self.directorio_prompts / "precios.yaml")

    @classmethod
    def en_memoria(
        cls,
        *,
        reloj: Reloj | None = None,
        umbrales: Umbrales | None = None,
        etapas: set[str] | None = None,
        cliente_secop: ClienteSecop | None = None,
        cliente_modelo: ClienteModelo | None = None,
        embebedor: Embebedor | None = None,
        tracer_provider: TracerProvider | None = None,
        motor_ocr: MotorOcr | None = None,
    ) -> "Contenedor":
        """Almacenes en memoria (`servicios.memoria`); sin red, sin servicios y sin base de datos.

        `etapas` limita las etapas que el worker ejecuta y a las que encadena la cola; `reloj` es el de todos los
        almacenes y servicios. `cliente_secop` sustituye a la fuente de SECOP II, que por defecto es el reproductor de las
        grabaciones de `SECOPILOT_GRABACIONES_SECOP_DIR` si está en el entorno o, si no, las del repositorio (nunca la red;
        no lee `Config` ni `.env`). `embebedor` es el del índice de fragmentos (por defecto, `EmbebedorDeterminista`: sin
        modelo ni red). `tracer_provider` es el de los spans del worker (por defecto, el global); `cliente_modelo` es el
        modelo que ven las etapas, por defecto un `ClienteSimulado` vacío, y el commit sale de `SECOPILOT_COMMIT`.
        `motor_ocr` lee las páginas sin texto; sin él se quedan como están.
        """
        reloj = reloj or _ahora_utc
        return cls(
            AlmacenCuentasMemoria(),
            AlmacenTrabajosMemoria(reloj),
            LicitacionRepositorioMemoria(),
            cliente_secop or ClienteSecopReproductor(_grabaciones_secop()),
            umbrales or cargar_umbrales(),
            reloj,
            etapas,
            cliente_modelo=cliente_modelo,
            indice=IndiceFragmentosMemoria(embebedor or EmbebedorDeterminista()),
            tracer_provider=tracer_provider,
            commit=os.environ.get("SECOPILOT_COMMIT", "desconocido"),
            motor_ocr=motor_ocr,
        )

    @classmethod
    def desde_config(
        cls, config: Config | None = None, *, tracer_provider: TracerProvider | None = None
    ) -> "Contenedor":
        """Almacenes de `persistencia` sobre MariaDB (`SECOPILOT_BASE_DATOS_URL`). No conecta hasta la primera consulta.

        `tracer_provider` es el de los spans del worker; sin él se usa el global.
        """
        config = config or Config()
        fabrica = crear_fabrica(crear_motor(config.base_datos_url))
        return cls(
            AlmacenCuentasSql(fabrica),
            AlmacenTrabajosSql(fabrica, _ahora_utc),
            LicitacionRepositorio(fabrica),
            crear_cliente_secop(config),
            cargar_umbrales(),
            ejecuciones=AlmacenEjecucionesSql(fabrica),
            documentos=DocumentoRepositorio(fabrica),
            documentos_empresa=DocumentoEmpresaRepositorio(fabrica),
            bloques=BloqueRepositorio(fabrica),
            requisitos=RequisitoRepositorio(fabrica),
            postulaciones=PostulacionRepositorio(fabrica),
            objetos=AlmacenObjetosS3.desde_config(config),
            indice=IndiceFragmentosQdrant.desde_config(config, EmbebedorBgeM3()),  # carga el modelo al indexar
            cliente_modelo=crear_cliente_modelo(config),
            valorador=ValoradorModelo(ReordenadorBge()),  # carga el modelo en la primera valoración
            tracer_provider=tracer_provider,
            commit=config.commit,
            directorio_prompts=directorio_de_prompts(config),
            motor_ocr=crear_motor_ocr(config),
            ocr=OcrRepositorio(fabrica),
        )

    def cerrar(self) -> None:
        """Libera lo que abrió el contenedor (las conexiones de SECOP II y de Qdrant). Se puede llamar dos veces."""
        for recurso in (self.cliente_secop, self.indice):
            cerrar_recurso = getattr(recurso, "close", None)
            if callable(cerrar_recurso):
                cerrar_recurso()

    def crear_cuenta(
        self, usuario: str, clave: str, perfil: str | Perfil, empresa_id: UUID | str | None = None
    ) -> Cuenta:
        """Crea una cuenta (para las pruebas y `crear_cuenta`); acepta el perfil y el UUID como texto."""
        identificador = UUID(str(empresa_id)) if empresa_id is not None else None
        return self.sesiones.crear_cuenta(usuario, clave, Perfil(perfil), identificador)
