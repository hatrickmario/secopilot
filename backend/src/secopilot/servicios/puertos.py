"""Puertos de los servicios: lo que un caso de uso necesita de la persistencia (ADR-008 §3.14 y §3.15).

Cada puerto es un `Protocol`. G1 prueba los servicios con la implementación en memoria (`servicios.memoria`); la real
vive en `persistencia`. Los puertos solo hablan con tipos de `dominio`, nunca con filas de SQLAlchemy.
"""

from collections.abc import Callable, Collection, Iterator, Sequence
from datetime import datetime
from typing import Any, BinaryIO, Protocol
from uuid import UUID

from secopilot.dominio.bloques import AvanceOcr, Bloque, ResumenLectura, TiemposOcr
from secopilot.dominio.cuentas import OwnerId, RegistroCuenta, RegistroSesion
from secopilot.dominio.cumplimiento import RequisitoFijado, ResultadoAnalisis
from secopilot.dominio.documentos import CorreccionClasificacion, Documento, DocumentoEmpresa, RechazadoZip
from secopilot.dominio.ejecuciones import Ejecucion, LlamadaModelo, NuevaEjecucion
from secopilot.dominio.licitaciones import CorreccionUsuario, EstadoLicitacion, Licitacion
from secopilot.dominio.postulaciones import Postulacion, Vinculo
from secopilot.dominio.publicacion import ResultadoPublicar
from secopilot.dominio.requisitos import Decision, EstadoRevision, Requisito, RequisitoConDocumento, ResumenExtraccion
from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import (
    Ambito,
    Cierre,
    DocumentoSinTrabajo,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
)


class AlmacenCuentas(Protocol):
    """Cuentas y sesiones de la plataforma (no llevan `owner_id`). Cada método es atómico."""

    def cuenta_por_usuario(self, usuario: str) -> RegistroCuenta | None:
        """La cuenta con ese usuario, distinguiendo mayúsculas, o `None`."""
        ...

    def cuenta_por_id(self, cuenta_id: UUID) -> RegistroCuenta | None:
        """La cuenta con ese identificador, o `None`."""
        ...

    def guardar_cuenta(self, cuenta: RegistroCuenta) -> None:
        """Crea la cuenta o, si ya existe una con su `id`, la sustituye.

        Lanza `CuentaExistente` si otra cuenta ya tiene ese `usuario` o ese `empresa_id`.
        """
        ...

    def sesion_por_token(self, token_hash: str) -> RegistroSesion | None:
        """La sesión cuyo token tiene ese SHA-256, o `None`."""
        ...

    def guardar_sesion(self, sesion: RegistroSesion) -> None:
        """Crea la sesión o, si ya existe una con su `token_hash`, la sustituye."""
        ...


class AlmacenTrabajos(Protocol):
    """Cola de trabajos (ADR-008 §3.4 y §3.7). Cada método es atómico y nunca deja una transacción abierta entre llamadas.

    La hora sale del reloj que se inyecta al construir la implementación. Las lecturas por ámbito reciben el
    propietario (`tipo_propietario` y `owner_id`, de palabra clave y obligatorios). Solo `reclamar` y
    `reencolar_vencidos` operan sobre todos los propietarios (`@acceso_global` en `trabajos.cola`); `obtener` y
    `listar_ambito_global` son lecturas sin propietario que solo usan las pruebas (ver su docstring).
    """

    def encolar(self, nuevo: NuevoTrabajo) -> UUID:
        """Encola el trabajo `pendiente`; si ya hay uno con la misma `huella_trabajo`, devuelve el existente.

        Es idempotente también cuando dos procesos encolan lo mismo a la vez: ambos reciben el mismo identificador.
        """
        ...

    def obtener(self, trabajo_id: UUID) -> Trabajo | None:
        """El trabajo con ese identificador (un UUID v4 opaco), o `None`. Sin propietario: solo para pruebas."""
        ...

    def listar_ambito(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[Trabajo]:
        """Los trabajos de un ámbito que son de ese propietario, por orden de creación."""
        ...

    def listar_version(
        self, ambito: Ambito, ambito_id: UUID, version_ambito: int, *, tipo_propietario: TipoPropietario
    ) -> list[Trabajo]:
        """Los trabajos de esa versión del ámbito de ese tipo de propietario, de cualquier `owner_id`, por orden de creación.

        Es la lectura del registro de ejecuciones: la ejecución (única por ámbito y versión) ya comprobó al
        propietario, y los trabajos de administración no siempre llevan `OWNER_ADMINISTRACION`. El filtro por versión
        va en la consulta.
        """
        ...

    def listar_ambito_global(self, ambito: Ambito, ambito_id: UUID) -> list[Trabajo]:
        """Los trabajos de un ámbito de cualquier propietario.

        Solo para pruebas y herramientas internas: ninguna ruta de la API ni función de producto lo llama (una prueba
        de arquitectura lo comprueba).
        """
        ...

    def reclamar(self, etapas: Collection[Etapa]) -> Trabajo | None:
        """Toma el trabajo `pendiente` más antiguo de esas etapas: pasa a `en_curso`, suma un intento y recibe un token.

        Dos llamadas concurrentes nunca reciben el mismo trabajo. `None` si no hay ninguno o `etapas` está vacío.
        """
        ...

    def latir(self, tokens: Collection[UUID]) -> int:
        """Renueva el latido de los trabajos `en_curso` con esos tokens; devuelve cuántos renovó."""
        ...

    def reabrir(self, trabajo_id: UUID, *, ambito_id: UUID, documento_id: UUID, owner_id: OwnerId) -> Trabajo | None:
        """Devuelve a `pendiente`, sin intentos ni causa, un trabajo `fallido` de la licitación y anota el cambio.

        `None` si no está `fallido`. `documento_id` es el del trabajo: `DocumentoRetirado` si está retirado y
        `LicitacionPublicada` si la licitación no es un borrador; sin tocar nada.
        """
        ...

    def reextraer(self, nuevo: NuevoTrabajo) -> int:
        """Sube la revisión del documento `nuevo.unidad_id` y encola `nuevo`, su `lectura`, con ella; da la revisión.

        Todo en una operación, que también anota el cambio en el borrador. `LicitacionPublicada`, `DocumentoRetirado` o
        `DocumentoEnProceso` (tiene un trabajo de documento sin terminar), sin tocar nada.
        """
        ...

    def borradores(self) -> list[tuple[UUID, OwnerId]]:
        """Cada licitación en borrador con su propietario, de todos: solo para la reconciliación."""
        ...

    def documentos_sin_trabajo(self) -> list[DocumentoSinTrabajo]:
        """Los documentos sin retirar, de todos, que no tienen trabajo: solo para la reconciliación.

        En una licitación, que debe ser un borrador, se miran los trabajos de su versión vigente y de la revisión actual
        del documento.
        """
        ...

    def cerrar(
        self,
        trabajo_id: UUID,
        token_reclamo: UUID,
        estado: EstadoTrabajo,
        causa: str | None = None,
        siguientes: Sequence[NuevoTrabajo] = (),
        resultado: ResultadoEtapa | None = None,
    ) -> Cierre:
        """Cierra el trabajo, escribe su `resultado` y encola `siguientes` en la misma operación, solo si el token es suyo.

        Libera el token y el latido. `perdido` (sin escribir nada, tampoco el resultado) si el trabajo ya no está
        `en_curso` con ese token, por ejemplo porque se reencoló mientras se ejecutaba. El cierre de `extraccion`,
        `validacion` o la expansión de un ZIP de una licitación ya publicada es `descartado`: el trabajo queda `hecho`, sin escribir en los
        requisitos ni encolar `siguientes`; en un borrador sube `version_cambios`.

        Con `fallido`, `siguientes` (la `extraccion` tras una `clasificacion` fallida) solo se encola si el documento
        tiene rol del usuario. El cierre de `clasificacion` de una publicada también es `descartado`.

        El `resultado` se escribe según
        su tipo: el de una lectura o una extracción reemplaza lo que el documento tuviera de esa etapa, el de una
        indexación guarda su recuento y el de una validación, el estado de su requisito.
        """
        ...

    def reencolar_vencidos(
        self,
        vencimiento_s: int,
        intentos_max: int,
        tras_agotar: Callable[[Trabajo], Sequence[NuevoTrabajo]] | None = None,
    ) -> int:
        """Los `en_curso` sin latido desde hace más de `vencimiento_s` vuelven a `pendiente`, sin token.

        Si ya agotaron `intentos_max` pasan a `fallido` con la causa `infraestructura:LatidoVencido`; una
        `clasificacion` que acaba así encola, en la misma transacción, lo que dé `tras_agotar` si el documento tiene rol
        del usuario, como `cerrar`.
        Devuelve cuántos trató.
        """
        ...


class RepositorioLicitaciones(Protocol):
    """Licitaciones (tabla de producto, ADR-008 §3.4): toda operación recibe y filtra por `owner_id`."""

    def crear(self, licitacion: Licitacion, *, owner_id: OwnerId) -> None:
        """Guarda la licitación. Lanza `LicitacionExistente` si el código ya tiene una (de cualquier propietario)."""
        ...

    def obtener(
        self, licitacion_id: UUID, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        """La licitación de ese propietario, y con ese estado si se pide; o `None`."""
        ...

    def obtener_por_codigo(
        self, codigo: str, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        """La licitación de ese propietario con ese código, o `None`."""
        ...

    def listar(self, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None) -> list[Licitacion]:
        """Las licitaciones de ese propietario por orden de creación; con `estado`, solo las de ese estado."""
        ...

    def anotar_cambio(self, licitacion_id: UUID, *, owner_id: OwnerId) -> bool:
        """Sube `version_cambios` del borrador; `False` (sin tocar nada) si no es un borrador de ese propietario."""
        ...

    def corregir_ficha(self, licitacion_id: UUID, cambios: CorreccionUsuario, *, owner_id: OwnerId) -> None:
        """Escribe los valores del usuario que trae `cambios` y sube `version_cambios`, exigiendo el borrador.

        Todo en una sola operación.

        `LicitacionPublicada` (sin tocar nada) si no es un borrador de ese propietario.
        """
        ...

    def publicar(
        self, licitacion_id: UUID, *, owner_id: OwnerId, publicada_en: datetime, version_cambios: int
    ) -> ResultadoPublicar:
        """Pasa el borrador a `publicada` solo si su `version_cambios` sigue siendo esa."""
        ...


class AlmacenEjecuciones(Protocol):
    """Ejecuciones y llamadas al modelo (ADR-008 §3.10 y §3.12). Cada método es atómico.

    Las lecturas reciben el propietario (`tipo_propietario` y `owner_id`, de palabra clave y obligatorios). Una
    ejecución de administración es siempre de `OWNER_ADMINISTRACION` (`propietario_de_ejecucion`).
    """

    def abrir(self, nueva: NuevaEjecucion) -> UUID:
        """Abre la ejecución de `(ámbito, ambito_id, version_ambito)`; si ya existe, devuelve su identificador.

        La fecha de los precios y los parámetros se fijan aquí, una sola vez: la primera apertura manda. Lanza
        `EjecucionAjena` si la que ya existe es de otro propietario.
        """
        ...

    def buscar(
        self,
        ambito: Ambito,
        ambito_id: UUID,
        version_ambito: int,
        *,
        tipo_propietario: TipoPropietario,
        owner_id: OwnerId,
    ) -> Ejecucion | None:
        """La ejecución de esa versión del ámbito si es de ese propietario; solo lee, nunca abre."""
        ...

    def registrar_llamada(self, llamada: LlamadaModelo) -> None:
        """Guarda la llamada. Solo inserta: no toca la fila de la ejecución (evita interbloqueos con la clave foránea).

        Falla si la ejecución no existe.
        """
        ...

    def obtener(self, ejecucion_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId) -> Ejecucion | None:
        """La ejecución de ese propietario, o `None`."""
        ...

    def ultima(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> Ejecucion | None:
        """La ejecución más reciente (mayor `version_ambito`) del ámbito de ese propietario, o `None`."""
        ...

    def listar_llamadas(
        self, ejecucion_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[LlamadaModelo]:
        """Las llamadas de la ejecución de ese propietario, por orden de registro."""
        ...


class RepositorioDocumentos(Protocol):
    """Documentos adjuntos a una licitación (tabla de producto, ADR-008 §3.4): toda operación filtra por `owner_id`."""

    def crear(self, documento: Documento, *, owner_id: OwnerId) -> None:
        """Guarda el documento. Lanza `DocumentoExistente` si la licitación ya tiene esa huella."""
        ...

    def obtener(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> Documento | None:
        """El documento de esa licitación y ese propietario, o `None`."""
        ...

    def obtener_por_huella(self, licitacion_id: UUID, huella_sha256: str, *, owner_id: OwnerId) -> Documento | None:
        """El documento de esa licitación y ese propietario con esa huella, o `None`. No lista los demás."""
        ...

    def eliminar(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> None:
        """Borra el documento de esa licitación y ese propietario; si no existe, no hace nada.

        Es la compensación de `crear` cuando lo que viene después (el encolado) falla.
        """
        ...

    def rechazados(self, licitacion_id: UUID, *, owner_id: OwnerId) -> dict[UUID, list[RechazadoZip]]:
        """Los rechazos de los ZIP de la licitación, por id del ZIP; el que no rechazó nada no aparece."""
        ...

    def listar(self, licitacion_id: UUID, *, owner_id: OwnerId) -> list[Documento]:
        """Los documentos de la licitación de ese propietario, por orden de creación."""
        ...

    def retirar(
        self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId, retirado_en: datetime
    ) -> list[UUID]:
        """Retira el documento y, si es un ZIP, sus hijos, y sube `version_cambios`, todo en una operación.

        Da los que no estaban ya retirados. `LicitacionPublicada` (sin tocar nada) si la licitación no es un borrador.
        """
        ...

    def reemplazar(self, nuevo: Documento, *, owner_id: OwnerId, retirado_en: datetime) -> list[UUID]:
        """Crea `nuevo` y retira `nuevo.reemplaza_a` como `retirar`, dejándole `reemplazado_por`, todo o nada.

        `LicitacionPublicada`, `DocumentoRetirado` o `DocumentoExistente`.
        """
        ...

    def deshacer_reemplazo(self, nuevo: Documento, retirados: Collection[UUID], *, owner_id: OwnerId) -> None:
        """Borra `nuevo` y devuelve `retirados` a como estaban: la compensación de `reemplazar`."""
        ...

    def huellas_en_uso(self, huellas: Collection[str], *, owner_id: OwnerId) -> set[str]:
        """Cuáles de esas huellas tiene algún documento sin retirar de ese propietario."""
        ...

    def corregir(
        self, documento_id: UUID, cambios: CorreccionClasificacion, *, licitacion_id: UUID, owner_id: OwnerId
    ) -> None:
        """Escribe los valores del usuario que trae `cambios` y sube `version_cambios`, exigiendo el borrador.

        Todo en una sola operación; si el documento no existe, no escribe en él.

        `LicitacionPublicada` (sin tocar nada) si la licitación no es un borrador de ese propietario.
        """
        ...


class RepositorioDocumentosEmpresa(Protocol):
    """Documentos del repositorio de una empresa (misma tabla que los de licitación, `licitacion_id` nulo).

    El propietario es la empresa y es obligatorio en toda operación: otra empresa nunca los ve (ADR-008 §3.4).
    """

    def crear(self, documento: DocumentoEmpresa, *, owner_id: OwnerId) -> None:
        """Guarda el documento. Lanza `DocumentoExistente` si el repositorio de esa empresa ya tiene esa huella."""
        ...

    def obtener(self, documento_id: UUID, *, owner_id: OwnerId) -> DocumentoEmpresa | None:
        """El documento de ese repositorio, o `None` (también si es de otra empresa)."""
        ...

    def obtener_por_huella(self, huella_sha256: str, *, owner_id: OwnerId) -> DocumentoEmpresa | None:
        """El documento de ese repositorio con esa huella, o `None`."""
        ...

    def eliminar(self, documento_id: UUID, *, owner_id: OwnerId) -> None:
        """Borra el documento de ese repositorio; si no existe, no hace nada (compensación de `crear`)."""
        ...

    def rechazados(self, *, owner_id: OwnerId) -> dict[UUID, list[RechazadoZip]]:
        """Los rechazos de los ZIP del repositorio, por id del ZIP; el que no rechazó nada no aparece."""
        ...

    def listar(self, *, owner_id: OwnerId) -> list[DocumentoEmpresa]:
        """Los documentos del repositorio por orden de creación."""
        ...


class RepositorioPostulaciones(Protocol):
    """Postulaciones y evidencias de una empresa (ADR-008 §3.4): toda operación filtra por la empresa."""

    def crear(self, postulacion: Postulacion, *, owner_id: OwnerId) -> None:
        """Guarda la postulación. Lanza `PostulacionExistente` si la empresa ya tiene una a esa licitación."""
        ...

    def obtener(self, postulacion_id: UUID, *, owner_id: OwnerId) -> Postulacion | None:
        """La postulación de esa empresa, o `None` (también si es de otra)."""
        ...

    def obtener_por_licitacion(self, licitacion_id: UUID, *, owner_id: OwnerId) -> Postulacion | None:
        """La postulación de esa empresa a esa licitación, o `None`."""
        ...

    def listar(self, *, owner_id: OwnerId) -> list[Postulacion]:
        """Las postulaciones de la empresa por orden de creación."""
        ...

    def vinculos(self, postulacion_id: UUID, *, owner_id: OwnerId) -> list[Vinculo]:
        """Las evidencias de la postulación, en el orden en que se vincularon."""
        ...

    def vincular(
        self,
        postulacion_id: UUID,
        requisito_id: UUID,
        documento_ids: Sequence[UUID],
        *,
        owner_id: OwnerId,
        creado_en: datetime,
    ) -> None:
        """Añade todas las evidencias al requisito o ninguna. Las que ya estaban no cambian ni se repiten.

        `PostulacionEnviada` si ya se confirmó.
        """
        ...

    def reemplazar(
        self,
        postulacion_id: UUID,
        requisito_id: UUID,
        documento_ids: Sequence[UUID],
        *,
        owner_id: OwnerId,
        creado_en: datetime,
        conservados: Collection[UUID] = (),
    ) -> None:
        """Deja como evidencias del requisito exactamente `documento_ids` (sin repetidos), en ese orden, o no cambia nada.

        Las que no estén en la lista se desvinculan: gana la última escritura. `conservados` son las que el llamante da
        por vinculadas; `EvidenciasCambiadas` si alguna ya no lo está. `PostulacionEnviada` si ya se confirmó: sus
        evidencias no cambian.
        """
        ...

    def confirmar(
        self,
        postulacion_id: UUID,
        requisitos: Sequence[RequisitoFijado],
        vinculos: Sequence[Vinculo],
        trabajos: Sequence[NuevoTrabajo],
        *,
        owner_id: OwnerId,
        version_analisis: int,
        confirmada_en: datetime,
    ) -> None:
        """Deja la postulación `enviada`, fija sus requisitos y evidencias y encola los `trabajos`. Todo o nada.

        `PostulacionEnviada` si ya lo estaba y `EvidenciasCambiadas` si sus vínculos ya no son los de `vinculos`, en
        ese orden.
        """
        ...

    def resultado(
        self, postulacion_id: UUID, requisito_id: UUID, *, version_analisis: int, owner_id: OwnerId
    ) -> ResultadoAnalisis | None:
        """El resultado de un requisito fijado, o `None`."""
        ...

    def resultados(
        self, postulacion_id: UUID, *, version_analisis: int, owner_id: OwnerId, limite: int, desplazamiento: int = 0
    ) -> tuple[list[ResultadoAnalisis], int]:
        """Los resultados de esa versión, en el orden en que se fijaron, y cuántos hay en total."""
        ...


class RepositorioBloques(Protocol):
    """Bloques de los documentos leídos (tabla de producto, ADR-008 §3.4): toda lectura filtra por `owner_id`.

    No hay escritura aquí: el resultado de la lectura lo escribe `AlmacenTrabajos.cerrar` en la transacción que
    comprueba el token de reclamo.
    """

    def listar(
        self,
        documento_id: UUID,
        *,
        ambito_id: UUID,
        owner_id: OwnerId,
        pagina: int | None = None,
        limite: int,
        desplazamiento: int = 0,
    ) -> tuple[list[Bloque], int]:
        """Los bloques del documento (de esa pagina, si se pide) por página y orden, y el total sin paginar."""
        ...

    def resumen(self, documento_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> ResumenLectura | None:
        """Páginas y páginas sin texto del documento, o `None` si no se ha leído."""
        ...

    def resumenes(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, ResumenLectura]:
        """El resumen de cada documento leído de la licitación, por `documento_id`."""
        ...

    def tiempos_ocr(self, documento_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId) -> list[TiemposOcr]:
        """Los tiempos de OCR de las lecturas de esos documentos que usaron el motor."""
        ...


class RepositorioOcr(Protocol):
    """Caché y avance del OCR (S2-plan §4.5): toda operación filtra por `owner_id`. Cada método es atómico."""

    def cache(self, huella_sha256: str, version_motor: str, pagina: int, *, owner_id: OwnerId) -> dict[str, Any] | None:
        """El resultado guardado de esa página, o `None`."""
        ...

    def guardar_cache(
        self, huella_sha256: str, version_motor: str, pagina: int, resultado: dict[str, Any], *, owner_id: OwnerId
    ) -> None:
        """Guarda el resultado de la página; si ya había uno (dos lecturas a la vez), gana el último."""
        ...

    def purgar_cache(self, huellas: Collection[str], *, owner_id: OwnerId) -> None:
        """Borra lo que el motor leyó de esos archivos de ese propietario."""
        ...

    def empezar(self, documento_id: UUID, total: int, *, owner_id: OwnerId) -> None:
        """Deja el avance del documento en 0 de `total`, también si ya tenía uno."""
        ...

    def avanzar(self, documento_id: UUID, hechas: int, *, owner_id: OwnerId) -> None:
        """Fija las páginas hechas del documento."""
        ...

    def progresos(self, documento_ids: Collection[UUID], *, owner_id: OwnerId) -> dict[UUID, AvanceOcr]:
        """El avance de cada uno de esos documentos que tenga OCR."""
        ...


class RepositorioRequisitos(Protocol):
    """Requisitos extraídos (tabla de producto, ADR-008 §3.4): toda lectura filtra por `owner_id`.

    Como los bloques, los escribe `AlmacenTrabajos.cerrar`. Cada requisito se lee con la decisión de administración
    unida, si la hay: su estado manda sobre el de la validación.
    """

    def listar(
        self,
        ambito_id: UUID,
        *,
        owner_id: OwnerId,
        documento_id: UUID | None = None,
        estados: Collection[EstadoRevision] | None = None,
        limite: int | None,
        desplazamiento: int = 0,
        excluidos: Collection[UUID] = (),
        solo_ultima: bool = False,
    ) -> tuple[list[RequisitoConDocumento], int]:
        """Los de la licitación (de ese documento o en esos estados, si se pide) por documento y orden, y el total sin paginar.

        `excluidos` son documentos cuyos requisitos no se devuelven ni se cuentan. Con `solo_ultima`, tampoco los que la
        última extracción de su documento ya no propuso (`en_ultima_extraccion`).

        Cada uno trae el nombre de su documento. Elementos y total salen de la misma lectura: un requisito sin documento
        no está en ninguno de los dos.
        """
        ...

    def obtener(self, requisito_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> Requisito | None: ...

    def pendientes(self, ambito_id: UUID, *, owner_id: OwnerId) -> list[Requisito]:
        """De la última extracción, los requisitos sin decisión que la validación no dio por buenos o no ha visto."""
        ...

    def decidir(self, decisiones: Sequence[Decision], *, owner_id: OwnerId) -> None:
        """Guarda todas las decisiones o ninguna. `DecisionExistente` si alguno de los requisitos ya tenía una.

        `LicitacionPublicada` si la licitación dejó de ser un borrador: se comprueba en la misma transacción.
        """
        ...

    def borrar_decisiones(self, ambito_id: UUID, huellas: Collection[str], *, owner_id: OwnerId) -> None:
        """Quita las decisiones de esas huellas (compensación de `decidir`)."""
        ...

    def recuento_validacion(
        self, requisito_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId
    ) -> dict[EstadoRevision, int]:
        """Cuántos de esos requisitos dejó la validación por agente en cada estado, sin mirar las decisiones posteriores."""
        ...

    def resumenes(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, ResumenExtraccion]:
        """El resumen de cada documento ya extraído de la licitación, por `documento_id`."""
        ...


class AlmacenObjetos(Protocol):
    """Originales en el almacenamiento de objetos (ADR-001). La clave debe colgar del prefijo del propietario."""

    def guardar(self, clave: str, contenido: BinaryIO, *, owner_id: OwnerId) -> None:
        """Guarda el objeto tal cual, leyendo `contenido` desde su posición actual."""
        ...

    def abrir(self, clave: str, *, owner_id: OwnerId) -> Iterator[bytes] | None:
        """Los bytes del objeto por trozos, o `None` si no existe."""
        ...

    def eliminar(self, clave: str, *, owner_id: OwnerId) -> None:
        """Borra el objeto; si no existe, no hace nada."""
        ...
