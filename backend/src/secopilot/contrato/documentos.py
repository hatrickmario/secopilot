"""Documentos adjuntos a una licitación (FR-02)."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from secopilot.contrato.valores import CategoriasCorregibles, RolCorregible, VersionCorregible, VigenciaCorregible
from secopilot.dominio.bloques import AvanceOcr, ResumenLectura, TipoBloque
from secopilot.dominio.bloques import Bloque as BloqueDominio
from secopilot.dominio.calidad import calidad_documento, paginas_deficientes
from secopilot.dominio.documentos import (
    Causa,
    Clasificacion,
    CorreccionClasificacion,
    DocumentoEmpresa,
    Formato,
    RolDocumento,
    TipoContenido,
    ValorDoble,
    VersionDocumento,
    Vigencia,
    efectivo,
)
from secopilot.dominio.documentos import Documento as DocumentoDominio
from secopilot.dominio.documentos import RechazadoZip as RechazadoZipDominio
from secopilot.dominio.requisitos import CategoriaRequisito
from secopilot.dominio.trabajos import EstadoDocumento


class RechazadoZip(BaseModel):
    """Una entrada de un ZIP que no se convirtió en documento, con su causa."""

    ruta_interna: str = Field(description="Ruta dentro del ZIP; vacía si se rechaza el ZIP entero por un límite.")
    causa: Causa
    existente_id: UUID | None = Field(
        default=None, description="Solo en `duplicado`: el documento que ya estaba en el destino, si se conoce."
    )

    @classmethod
    def desde_dominio(cls, rechazo: RechazadoZipDominio) -> "RechazadoZip":
        return cls(ruta_interna=rechazo.ruta_interna, causa=rechazo.causa, existente_id=rechazo.existente_id)


class CalidadPagina(BaseModel):
    """La calidad de lectura de una página."""

    pagina: int = Field(description="Número de página, desde 1.")
    calidad: float | None = Field(
        ge=0,
        le=1,
        description="De 0 a 1; `null` si la página requiere OCR y no hay motor; 0 si tras el OCR sigue sin palabras.",
    )


class PaginasOcr(BaseModel):
    """El avance del OCR de un documento."""

    hechas: int = Field(description="Páginas ya leídas, por el motor o de la caché.")
    total: int = Field(description="Páginas sin texto, las que se leen por OCR.")


def _corregible[C: BaseModel, T](clase: type[C], campo: ValorDoble[T] | None) -> C | None:
    if campo is None:
        return None
    return clase(sistema=campo.sistema, usuario=campo.usuario, efectivo=efectivo(campo.sistema, campo.usuario))


class CorreccionDocumento(BaseModel):
    """Cuerpo de `PATCH …/documentos/{d}`: al menos un campo. Un campo ausente no cambia; `null` borra la corrección."""

    rol: RolDocumento | None = None
    version: VersionDocumento | None = None
    categorias: list[CategoriaRequisito] | None = None
    vigencia: Vigencia | None = Field(default=None, description="`retirado` no se admite: solo lo deja retirar.")

    @field_validator("vigencia")
    @classmethod
    def _sin_retirado(cls, valor: Vigencia | None) -> Vigencia | None:
        if valor is Vigencia.retirado:
            raise ValueError("un documento no se retira corrigiendo su vigencia")
        return valor

    @model_validator(mode="after")
    def _algun_campo(self) -> "CorreccionDocumento":
        if not self.model_fields_set:
            raise ValueError("indica `rol`, `version`, `categorias` o `vigencia`")
        return self

    def cambios(self) -> CorreccionClasificacion:
        """Solo los campos que venían en el cuerpo."""
        cambios: CorreccionClasificacion = {}
        if "rol" in self.model_fields_set:
            cambios["rol"] = self.rol
        if "version" in self.model_fields_set:
            cambios["version"] = self.version
        if "categorias" in self.model_fields_set:
            cambios["categorias"] = self.categorias
        if "vigencia" in self.model_fields_set:
            cambios["vigencia"] = self.vigencia
        return cambios


class Documento(BaseModel):
    """Un documento adjuntado, con su huella y su estado de procesamiento (`en_cola` al adjuntar)."""

    id: UUID
    nombre: str
    huella_sha256: str
    tamano_bytes: int
    estado: EstadoDocumento
    revision: int = Field(default=1, description="Desde 1; sube cada vez que se reextrae el documento.")
    paginas: int | None = Field(
        default=None,
        description="Unidades de extracción: las páginas de un PDF y, en los demás formatos, tramos consecutivos del "
        "documento. `null` mientras no se ha leído.",
    )
    paginas_requieren_ocr: list[int] | None = Field(
        default=None,
        description="Números de página (desde 1) sin capa de texto, que se leen por OCR; `null` sin leer. Siguen en "
        "la lista después de leerse. Sin motor de OCR, sus únicos bloques posibles son los de tipo `marca_agua`.",
    )
    paginas_ocr: PaginasOcr | None = Field(
        default=None,
        description="Avance del OCR; `null` si el documento no tiene páginas que lo requieran, no hay motor o no se ha "
        "empezado a leer.",
    )
    calidad: float | None = Field(
        default=None,
        description="La calidad de lectura de su peor página, de 0 a 1; `null` sin leer o si ninguna tiene calidad.",
    )
    calidades: list[CalidadPagina] | None = Field(
        default=None, description="Una por página leída, en orden; `null` sin leer."
    )
    paginas_lectura_deficiente: list[int] | None = Field(
        default=None,
        description="Números de página con «Lectura deficiente»: calidad bajo `calidad_lectura_umbral`. Vacía si "
        "ninguna; `null` sin leer.",
    )
    fragmentos: int | None = Field(
        default=None,
        description="Fragmentos que dejó la indexación (solo repositorio de la empresa); `null` mientras no se indexa.",
    )
    causa_fallo: str | None = Field(
        default=None,
        description="Solo si falló una etapa: `lectura:pdf_ilegible`, `lectura:pdf_cifrado`, "
        "`lectura:docx_ilegible`, `lectura:xlsx_ilegible`, `lectura:html_ilegible`, `lectura:zip_ilegible` o "
        "`lectura:ocr_no_disponible` con estado `error_lectura`; "
        "`modelo:…` (por ejemplo, `modelo:esquema_incumplido`) con `sin_clasificar` o `extraccion_fallida`; "
        "`clasificacion:informacion_insuficiente` con `sin_clasificar`; `indexacion:…` con `indexacion_fallida`; "
        "`infraestructura:…` con `error_lectura`, `sin_clasificar` o `extraccion_fallida`.",
    )
    requisitos_descartados: int | None = Field(
        default=None,
        description="Propuestas de requisito descartadas porque su cita no se verificó o su tipo o categoría no existen; "
        "`null` mientras no se han extraído los requisitos.",
    )
    paginas_sin_extraer: list[int] | None = Field(
        default=None,
        description="Números de página (desde 1) que el modelo rechazó: la extracción está incompleta y sus requisitos "
        "hay que buscarlos a mano. Vacía si respondió a todas; `null` mientras no se han extraído los requisitos.",
    )
    rol: RolCorregible | None = Field(
        default=None,
        description="Qué es el documento. `rol`, `version`, `categorias` y `vigencia` son `null` en el repositorio de "
        "una empresa y en un documento de licitación sin clasificar ni corregir (salvo `vigencia`, que aparece al "
        "extraer sus requisitos o al retirarlo).",
    )
    version: VersionCorregible | None = None
    categorias: CategoriasCorregibles | None = Field(
        default=None, description="Las categorías de requisito que contiene."
    )
    vigencia: VigenciaCorregible | None = None
    formato: Formato = Field(description="El formato del documento; `zip` en el contenedor.")
    reemplaza_a: UUID | None = Field(default=None, description="El documento al que sustituye; `null` si ninguno.")
    reemplazado_por: UUID | None = Field(
        default=None, description="El documento que lo sustituyó; `null` si no se ha reemplazado."
    )
    trabajo_fallido_id: UUID | None = Field(
        default=None,
        description="El trabajo `fallido` que explica su estado (el de la etapa más temprana), para "
        "`…/trabajos/{t}/reintentar`; `null` si ninguno o si está retirado.",
    )
    tipo_contenido: TipoContenido = Field(
        default=TipoContenido.archivo,
        description="`zip` es solo un contenedor: sin bloques ni requisitos; cuentan los documentos que salen de él.",
    )
    origen_zip_id: UUID | None = Field(default=None, description="El documento ZIP del que sale; `null` si se subió.")
    ruta_interna: str | None = Field(
        default=None,
        description="Ruta dentro del ZIP adjuntado, sin su nombre; los ZIP anidados van separados por `/`.",
    )
    rechazados: list[RechazadoZip] | None = Field(
        default=None,
        description="Solo en un ZIP ya expandido (vacía si no rechazó nada); `null` en lo demás.",
    )

    @classmethod
    def desde_dominio(
        cls,
        documento: DocumentoDominio | DocumentoEmpresa,
        estado: EstadoDocumento,
        lectura: ResumenLectura | None = None,
        causa_fallo: str | None = None,
        requisitos_descartados: int | None = None,
        paginas_sin_extraer: tuple[int, ...] | None = None,
        rechazados: tuple[RechazadoZipDominio, ...] | None = None,
        *,
        umbral_calidad: float,
        paginas_ocr: AvanceOcr | None = None,
        vigencia_sistema: Vigencia | None = None,
        trabajo_fallido_id: UUID | None = None,
    ) -> "Documento":
        """`umbral_calidad` es el vigente: la marca de «Lectura deficiente» se deriva al responder, no se guarda."""
        calidades = lectura.calidades if lectura is not None else None
        clasificacion = documento.clasificacion if isinstance(documento, DocumentoDominio) else Clasificacion()
        return cls(
            id=documento.id,
            nombre=documento.nombre,
            huella_sha256=documento.huella_sha256,
            tamano_bytes=documento.tamano_bytes,
            estado=estado,
            revision=documento.revision if isinstance(documento, DocumentoDominio) else 1,
            paginas=lectura.paginas if lectura is not None else None,
            paginas_requieren_ocr=list(lectura.paginas_requieren_ocr) if lectura is not None else None,
            paginas_ocr=PaginasOcr(hechas=paginas_ocr.hechas, total=paginas_ocr.total)
            if paginas_ocr is not None
            else None,
            calidad=calidad_documento(calidades) if calidades is not None else None,
            calidades=[CalidadPagina(pagina=n, calidad=c) for n, c in enumerate(calidades, start=1)]
            if calidades is not None
            else None,
            paginas_lectura_deficiente=paginas_deficientes(calidades, umbral_calidad)
            if calidades is not None
            else None,
            fragmentos=lectura.fragmentos if lectura is not None else None,
            causa_fallo=causa_fallo,
            requisitos_descartados=requisitos_descartados,
            paginas_sin_extraer=list(paginas_sin_extraer) if paginas_sin_extraer is not None else None,
            rol=_corregible(RolCorregible, clasificacion.rol),
            version=_corregible(VersionCorregible, clasificacion.version),
            categorias=_corregible(CategoriasCorregibles, clasificacion.categorias),
            vigencia=_vigencia(documento, clasificacion, vigencia_sistema, extraido=requisitos_descartados is not None),
            formato=documento.formato,
            tipo_contenido=documento.tipo_contenido,
            origen_zip_id=documento.origen_zip_id,
            ruta_interna=documento.ruta_interna,
            rechazados=[RechazadoZip.desde_dominio(x) for x in rechazados] if rechazados is not None else None,
            reemplaza_a=documento.reemplaza_a if isinstance(documento, DocumentoDominio) else None,
            reemplazado_por=documento.reemplazado_por if isinstance(documento, DocumentoDominio) else None,
            trabajo_fallido_id=trabajo_fallido_id,
        )


def _vigencia(
    documento: DocumentoDominio | DocumentoEmpresa,
    clasificacion: Clasificacion,
    calculada: Vigencia | None,
    *,
    extraido: bool,
) -> VigenciaCorregible | None:
    """La vigencia del documento, con la calculada como `sistema`; un ZIP es solo un contenedor y no tiene.

    Retirado manda sobre todo, también en un ZIP. Un documento sin clasificar ni corregir no la tiene hasta que se
    extraen sus requisitos, que ya cuentan.
    """
    doble = clasificacion.vigencia
    if isinstance(documento, DocumentoDominio) and documento.retirado_en is not None:
        usuario = doble.usuario if doble is not None else None
        return VigenciaCorregible(sistema=Vigencia.retirado, usuario=usuario, efectivo=Vigencia.retirado)
    if doble is None and extraido and calculada is not None:
        doble = ValorDoble(calculada, None)
    if doble is None or documento.tipo_contenido is TipoContenido.zip:
        return None
    return _corregible(VigenciaCorregible, ValorDoble(calculada or doble.sistema, doble.usuario))


class Rechazado(BaseModel):
    """Un archivo que no se guardó, con su causa."""

    nombre: str
    causa: Causa


class ResultadoSubida(BaseModel):
    """Resultado de una subida: lo guardado y lo rechazado. Un rechazo no afecta a los demás archivos."""

    guardados: list[Documento]
    rechazados: list[Rechazado] = Field(
        description="Vacío si todo se guardó. Si todo se rechaza, `guardados` va vacío."
    )


class ListaDocumentos(BaseModel):
    """Documentos de una licitación, por orden de adjunto."""

    elementos: list[Documento]
    total: int


class Bloque(BaseModel):
    """Un fragmento de un documento con su localizador (FR-05)."""

    id: UUID
    documento_id: UUID
    pagina: int = Field(description="Unidad de extracción, desde 1; en un PDF, la página.")
    orden: int = Field(
        description="Posición en la unidad, desde 0: de arriba abajo y de izquierda a derecha, y después las marcas de agua; "
        "en una página leída por OCR, las marcas de agua van primero."
    )
    tipo: TipoBloque
    texto: str = Field(
        description="El texto literal; las celdas de una fila de tabla van unidas con ` | `. La cita se verifica contra él."
    )
    caja: list[float] | None = Field(
        min_length=4,
        max_length=4,
        description="`[x0, top, x1, bottom]` en puntos PDF, con el origen arriba a la izquierda; `null` si no es PDF.",
    )
    localizador: str = Field(
        description="Dónde está: `p. 12`, `párrafo 12`, `tabla 2, fila 3`, `nota 4`, `Hoja1!B3`, `pregunta 3.2`, o el "
        "encabezado de su sección (`inicio` antes del primero). En una tabla de PDF, `p. 12, tabla 1, fila 3` (fila de "
        "datos, desde 1), `p. 12, tabla 1, encabezado` y `p. 12, tabla 1, título` (el de la celda que abarca la "
        "tabla); los documentos leídos antes conservan `p. 12`."
    )
    seccion: str | None = Field(description="El encabezado de la sección de una `pregunta`; `null` en lo demás.")
    texto_extraccion: str | None = Field(
        description="Solo en una `fila_tabla` de PDF cuya tabla tiene encabezado: pares `encabezado: valor` separados "
        "por ` | `, que es lo que recibe el modelo; `null` en lo demás."
    )

    @classmethod
    def desde_dominio(cls, bloque: BloqueDominio) -> "Bloque":
        return cls(
            id=bloque.id,
            documento_id=bloque.documento_id,
            pagina=bloque.pagina,
            orden=bloque.orden,
            tipo=bloque.tipo,
            texto=bloque.texto,
            caja=list(bloque.caja) if bloque.caja is not None else None,
            localizador=bloque.localizador,
            seccion=bloque.seccion,
            texto_extraccion=bloque.texto_extraccion,
        )


class ListaBloques(BaseModel):
    """Bloques de un documento por página y orden. `total` cuenta los que cumplen el filtro, sin paginar."""

    elementos: list[Bloque]
    total: int
