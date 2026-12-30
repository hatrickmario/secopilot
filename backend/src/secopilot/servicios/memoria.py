"""Implementaciones en memoria de los puertos, deterministas y sin E/S, para las pruebas de G1 (ADR-008 §3.14).

Reproducen las restricciones que da la base real (unicidad), para que lo que pasa en G1 pase también en G2.
"""

import threading
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, BinaryIO, assert_never
from uuid import UUID, uuid4

from secopilot.dominio.bloques import AvanceOcr, Bloque, ResultadoLectura, ResumenLectura, TiemposOcr
from secopilot.dominio.cuentas import CuentaExistente, OwnerId, RegistroCuenta, RegistroSesion
from secopilot.dominio.cumplimiento import (
    OrigenResultado,
    RequisitoFijado,
    ResultadoAnalisis,
    ResultadoValoracion,
    valoracion_fallida,
)
from secopilot.dominio.documentos import (
    Causa,
    CorreccionClasificacion,
    Documento,
    DocumentoEmpresa,
    DocumentoEnProceso,
    DocumentoExistente,
    DocumentoRetirado,
    RechazadoZip,
    ResultadoClasificacion,
    corregir_clasificacion,
    exigir_clave_propia,
)
from secopilot.dominio.ejecuciones import Ejecucion, EjecucionAjena, LlamadaModelo, NuevaEjecucion
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.licitaciones import (
    CorreccionUsuario,
    EstadoLicitacion,
    Licitacion,
    LicitacionExistente,
    LicitacionPublicada,
    en_utc,
)
from secopilot.dominio.postulaciones import (
    EstadoPostulacion,
    EvidenciasCambiadas,
    Postulacion,
    PostulacionEnviada,
    PostulacionExistente,
    Vinculo,
)
from secopilot.dominio.publicacion import ResultadoPublicar
from secopilot.dominio.requisitos import (
    Decision,
    DecisionExistente,
    EstadoRevision,
    EtapaOmitida,
    ExtraccionOmitida,
    Requisito,
    RequisitoConDocumento,
    ResultadoExtraccion,
    ResumenExtraccion,
    con_decision,
    esta_pendiente,
)
from secopilot.dominio.resultados import ResultadoDeDocumento, ResultadoEtapa
from secopilot.dominio.revision import ResultadoValidacion, estado_tras_validacion
from secopilot.dominio.trabajos import (
    ETAPAS_DE_DOCUMENTO,
    Ambito,
    Cierre,
    DocumentoSinTrabajo,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    crear_trabajo,
    escribe_en_borrador,
    hora_utc_sin_zona,
    huella_trabajo,
)
from secopilot.dominio.zip import ResultadoExpansion


class AlmacenCuentasMemoria:
    """`AlmacenCuentas` sobre diccionarios. Los registros son inmutables, así que no hace falta copiarlos."""

    def __init__(self) -> None:
        self._cuentas: dict[UUID, RegistroCuenta] = {}
        self._sesiones: dict[str, RegistroSesion] = {}

    def cuenta_por_usuario(self, usuario: str) -> RegistroCuenta | None:
        return next((c for c in self._cuentas.values() if c.usuario == usuario), None)

    def cuenta_por_id(self, cuenta_id: UUID) -> RegistroCuenta | None:
        return self._cuentas.get(cuenta_id)

    def guardar_cuenta(self, cuenta: RegistroCuenta) -> None:
        for otra in self._cuentas.values():
            if otra.id != cuenta.id and (
                otra.usuario == cuenta.usuario
                or (cuenta.empresa_id is not None and otra.empresa_id == cuenta.empresa_id)
            ):
                raise CuentaExistente(cuenta.usuario)
        self._cuentas[cuenta.id] = cuenta

    def sesion_por_token(self, token_hash: str) -> RegistroSesion | None:
        return self._sesiones.get(token_hash)

    def guardar_sesion(self, sesion: RegistroSesion) -> None:
        self._sesiones[sesion.token_hash] = sesion


class BloqueRepositorioMemoria:
    """`RepositorioBloques` sobre un diccionario. Solo `AlmacenTrabajosMemoria.cerrar` escribe (`escribir`)."""

    def __init__(self) -> None:
        self._cerrojo = threading.RLock()
        self._lecturas: dict[UUID, ResultadoLectura] = {}  # por documento

    def escribir(self, resultado: ResultadoLectura | ResultadoIndexacion) -> None:
        """Escribe el resultado según su tipo; lo llama `cerrar` con el cerrojo de la cola tomado."""
        match resultado:
            case ResultadoIndexacion():
                self._registrar_fragmentos(resultado)
            case ResultadoLectura():
                self._reemplazar(resultado)
            case _:
                assert_never(resultado)

    def _reemplazar(self, resultado: ResultadoLectura) -> None:
        """Sustituye la lectura del documento: sus fragmentos vuelven a `None` hasta que se indexe de nuevo."""
        with self._cerrojo:
            self._lecturas[resultado.documento_id] = resultado

    def _registrar_fragmentos(self, resultado: ResultadoIndexacion) -> None:
        with self._cerrojo:
            lectura = self._lecturas.get(resultado.documento_id)
            if lectura is not None and lectura.owner_id == resultado.owner_id:
                self._lecturas[resultado.documento_id] = replace(
                    lectura, resumen=replace(lectura.resumen, fragmentos=resultado.fragmentos)
                )

    def _propia(self, documento_id: UUID, ambito_id: UUID, owner_id: OwnerId) -> ResultadoLectura | None:
        lectura = self._lecturas.get(documento_id)
        if lectura is None or (lectura.ambito_id, lectura.owner_id) != (ambito_id, owner_id):
            return None
        return lectura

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
        with self._cerrojo:
            lectura = self._propia(documento_id, ambito_id, owner_id)
        if lectura is None:
            return [], 0
        coinciden = sorted(
            (b for b in lectura.bloques if pagina is None or b.pagina == pagina), key=lambda b: (b.pagina, b.orden)
        )
        return coinciden[desplazamiento : desplazamiento + limite], len(coinciden)

    def resumen(self, documento_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> ResumenLectura | None:
        with self._cerrojo:
            lectura = self._propia(documento_id, ambito_id, owner_id)
        return lectura.resumen if lectura is not None else None

    def resumenes(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, ResumenLectura]:
        with self._cerrojo:
            return {
                documento_id: x.resumen
                for documento_id, x in self._lecturas.items()
                if (x.ambito_id, x.owner_id) == (ambito_id, owner_id)
            }

    def tiempos_ocr(self, documento_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId) -> list[TiemposOcr]:
        with self._cerrojo:
            propias = [self._propia(d, ambito_id, owner_id) for d in documento_ids]
        return [x.ocr for x in propias if x is not None and x.ocr is not None]


class OcrRepositorioMemoria:
    """`RepositorioOcr` sobre diccionarios."""

    def __init__(self) -> None:
        self._cerrojo = threading.RLock()
        self._cache: dict[tuple[OwnerId, str, str, int], dict[str, Any]] = {}
        self._avances: dict[UUID, tuple[OwnerId, AvanceOcr]] = {}

    def cache(self, huella_sha256: str, version_motor: str, pagina: int, *, owner_id: OwnerId) -> dict[str, Any] | None:
        with self._cerrojo:
            return self._cache.get((owner_id, huella_sha256, version_motor, pagina))

    def guardar_cache(
        self, huella_sha256: str, version_motor: str, pagina: int, resultado: dict[str, Any], *, owner_id: OwnerId
    ) -> None:
        with self._cerrojo:
            self._cache[(owner_id, huella_sha256, version_motor, pagina)] = resultado

    def purgar_cache(self, huellas: Collection[str], *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            self._cache = {
                clave: valor
                for clave, valor in self._cache.items()
                if not (clave[0] == owner_id and clave[1] in huellas)
            }

    def empezar(self, documento_id: UUID, total: int, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            self._avances[documento_id] = (owner_id, AvanceOcr(0, total))

    def avanzar(self, documento_id: UUID, hechas: int, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            propietario, avance = self._avances.get(documento_id, (None, None))
            if propietario == owner_id and avance is not None:
                self._avances[documento_id] = (owner_id, replace(avance, hechas=hechas))

    def progresos(self, documento_ids: Collection[UUID], *, owner_id: OwnerId) -> dict[UUID, AvanceOcr]:
        with self._cerrojo:
            return {
                d: self._avances[d][1] for d in documento_ids if d in self._avances and self._avances[d][0] == owner_id
            }


class RequisitoRepositorioMemoria:
    """`RepositorioRequisitos` sobre un diccionario. Solo `AlmacenTrabajosMemoria.cerrar` escribe (`reemplazar`)."""

    def __init__(self) -> None:
        self._cerrojo = threading.RLock()
        self._extracciones: dict[UUID, ResultadoExtraccion] = {}  # por documento
        self._decisiones: dict[tuple[UUID, str], Decision] = {}  # por licitación y huella
        # Lo asigna el `Contenedor`: al retirar un documento dejan de verse sus requisitos, como con el borrado en cascada.
        self.documentos: DocumentoRepositorioMemoria | None = None
        # Lo asigna el `Contenedor`: `decidir` comprueba el borrador, como la transacción real.
        self.licitaciones: LicitacionRepositorioMemoria | None = None

    def reemplazar(self, resultado: ResultadoExtraccion) -> None:
        """Como `escribir_extraccion` en SQL; lo llama `cerrar` con el cerrojo de la cola tomado."""
        with self._cerrojo:
            previa = self._extracciones.get(resultado.documento_id)
            anteriores = {r.huella: r for r in previa.requisitos} if previa is not None else {}
            nuevos = tuple(
                replace(
                    r,
                    id=anteriores.pop(r.huella).id if r.huella in anteriores else r.id,
                    revision_extraccion=resultado.revision,
                )
                for r in resultado.requisitos
            )
            # Las de esta misma revisión que no aparecen se sustituyen; las de una anterior se conservan.
            conservados = (r for r in anteriores.values() if r.revision_extraccion < resultado.revision)
            self._extracciones[resultado.documento_id] = replace(resultado, requisitos=(*nuevos, *conservados))

    def _propias(self, ambito_id: UUID, owner_id: OwnerId) -> list[ResultadoExtraccion]:
        with self._cerrojo:
            propias = [x for x in self._extracciones.values() if (x.ambito_id, x.owner_id) == (ambito_id, owner_id)]
        vigentes = [x for x in propias if self.documentos is None or self.documentos.existe(x.documento_id, x.owner_id)]
        return sorted(vigentes, key=lambda x: x.documento_id)

    def escribir_validacion(self, requisito_id: UUID, *, estado: EstadoRevision, motivo: str, revision: int) -> None:
        """Guarda lo que decidió la validación, salvo que una extracción posterior reescribiera la propuesta."""
        with self._cerrojo:
            for documento_id, x in self._extracciones.items():
                requisitos = tuple(
                    replace(r, estado_revision=estado, motivo_revision=motivo)
                    if r.id == requisito_id and r.revision_extraccion <= revision
                    else r
                    for r in x.requisitos
                )
                self._extracciones[documento_id] = replace(x, requisitos=requisitos)

    def revision_extraccion(self, requisito_id: UUID) -> int | None:
        with self._cerrojo:
            return next(
                (
                    r.revision_extraccion
                    for x in self._extracciones.values()
                    for r in x.requisitos
                    if r.id == requisito_id
                ),
                None,
            )

    def obtener(self, requisito_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> Requisito | None:
        return next((r for r in self._decididos(ambito_id, owner_id) if r.id == requisito_id), None)

    def _decididos(self, ambito_id: UUID, owner_id: OwnerId) -> list[Requisito]:
        """Los requisitos de la licitación con su decisión unida."""
        propios = [
            replace(r, en_ultima_extraccion=r.revision_extraccion == x.revision)
            for x in self._propias(ambito_id, owner_id)
            for r in x.requisitos
        ]
        with self._cerrojo:
            return [con_decision(r, self._decisiones.get((ambito_id, r.huella))) for r in propios]

    def pendientes(self, ambito_id: UUID, *, owner_id: OwnerId) -> list[Requisito]:
        return [r for r in self._decididos(ambito_id, owner_id) if r.en_ultima_extraccion and esta_pendiente(r)]

    def decidir(self, decisiones: Sequence[Decision], *, owner_id: OwnerId) -> None:
        nuevas = {(d.licitacion_id, d.huella): d for d in decisiones}
        repositorio = self.licitaciones
        bloqueo: AbstractContextManager[object] = repositorio.cerrojo if repositorio is not None else nullcontext()
        with bloqueo:
            if repositorio is not None:
                for licitacion_id in {d.licitacion_id for d in decisiones}:
                    estado = EstadoLicitacion.borrador
                    if repositorio.obtener(licitacion_id, owner_id=owner_id, estado=estado) is None:
                        raise LicitacionPublicada(licitacion_id)
            with self._cerrojo:
                if nuevas.keys() & self._decisiones.keys():
                    raise DecisionExistente
                self._decisiones.update(nuevas)

    def borrar_decisiones(self, ambito_id: UUID, huellas: Collection[str], *, owner_id: OwnerId) -> None:
        with self._cerrojo:  # la clave ya es de una sola licitación, que tiene un solo propietario
            for huella in huellas:
                self._decisiones.pop((ambito_id, huella), None)

    def recuento_validacion(
        self, requisito_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId
    ) -> dict[EstadoRevision, int]:
        pedidos = set(requisito_ids)
        return dict(
            Counter(
                r.estado_revision
                for x in self._propias(ambito_id, owner_id)
                for r in x.requisitos
                if r.id in pedidos and r.estado_revision is not None
            )
        )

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
        decididos = [
            r
            for r in self._decididos(ambito_id, owner_id)
            if r.documento_id not in excluidos and (r.en_ultima_extraccion or not solo_ultima)
        ]
        # Una sola lectura de los nombres: con ella se filtra, se cuenta y se nombra.
        nombres = None if self.documentos is None else self.documentos.nombres(owner_id)
        coinciden = [
            RequisitoConDocumento(r, "" if nombres is None else nombres[r.documento_id])
            for r in decididos
            if (documento_id is None or r.documento_id == documento_id)
            and (estados is None or r.estado_revision in estados)
            and (nombres is None or r.documento_id in nombres)
        ]
        fin = None if limite is None else desplazamiento + limite
        return coinciden[desplazamiento:fin], len(coinciden)

    def resumenes(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, ResumenExtraccion]:
        return {x.documento_id: x.resumen for x in self._propias(ambito_id, owner_id)}


class AlmacenTrabajosMemoria:
    """`AlmacenTrabajos` sobre un diccionario, con el reloj inyectado y un cerrojo (el worker usa hilos).

    El orden de reclamo es el de creación y, a igual hora, el de encolado: no depende de los identificadores.
    `cerrar` escribe el resultado de una lectura en `bloques` y el de una extracción en `requisitos`; el `Contenedor` lee
    de esos mismos repositorios.
    """

    def __init__(self, reloj: Callable[[], datetime], bloques: BloqueRepositorioMemoria | None = None) -> None:
        self._reloj = reloj
        self.bloques = bloques if bloques is not None else BloqueRepositorioMemoria()
        self.requisitos = RequisitoRepositorioMemoria()
        self.postulaciones = PostulacionRepositorioMemoria(self.encolar)
        self._cerrojo = threading.RLock()
        self._trabajos: dict[UUID, Trabajo] = {}  # los diccionarios conservan el orden de inserción
        self._por_huella: dict[str, UUID] = {}
        # El `Contenedor` los asigna. Sin el de su tipo de propietario no se comprueba que el documento exista (la
        # tabla real sí lo exige por FK).
        self.documentos: DocumentoRepositorioMemoria | None = None
        self.documentos_empresa: DocumentoEmpresaRepositorioMemoria | None = None
        # Sin él, el cierre no mira si la licitación está publicada.
        self.licitaciones: LicitacionRepositorioMemoria | None = None

    def _escritura_de_cierre(
        self, trabajo: Trabajo, resultado: ResultadoEtapa | None = None
    ) -> AbstractContextManager[bool]:
        """Bloquea la licitación mientras se cierra un trabajo que escribe en ella y da si está publicada.

        Escriben en ella la clasificación, los requisitos, una relectura y los archivos de un ZIP.
        """
        if (
            self.licitaciones is None
            or trabajo.ambito is not Ambito.licitacion
            or not (
                escribe_en_borrador(trabajo.etapa, trabajo.revision_unidad) or isinstance(resultado, ResultadoExpansion)
            )
        ):
            return nullcontext(False)
        return self.licitaciones.escritura_de_cierre(trabajo.ambito_id)

    def _ahora(self) -> datetime:
        return hora_utc_sin_zona(self._reloj())

    def _insertar(self, nuevo: NuevoTrabajo) -> UUID:
        huella = huella_trabajo(nuevo)
        existente = self._por_huella.get(huella)
        if existente is not None:
            return existente
        trabajo = crear_trabajo(nuevo, uuid4(), self._ahora())
        self._trabajos[trabajo.id] = trabajo
        self._por_huella[huella] = trabajo.id
        return trabajo.id

    def encolar(self, nuevo: NuevoTrabajo) -> UUID:
        with self._cerrojo:
            return self._insertar(nuevo)

    def obtener(self, trabajo_id: UUID) -> Trabajo | None:
        with self._cerrojo:
            return self._trabajos.get(trabajo_id)

    def listar_ambito(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[Trabajo]:
        with self._cerrojo:
            propios = [
                t
                for t in self._trabajos.values()
                if t.ambito is ambito
                and t.ambito_id == ambito_id
                and t.tipo_propietario is tipo_propietario
                and t.owner_id == owner_id
            ]
        return sorted(propios, key=lambda t: t.creado_en)  # estable: a igual hora, el orden de encolado

    def listar_version(
        self, ambito: Ambito, ambito_id: UUID, version_ambito: int, *, tipo_propietario: TipoPropietario
    ) -> list[Trabajo]:
        with self._cerrojo:
            propios = [
                t
                for t in self._trabajos.values()
                if t.ambito is ambito
                and t.ambito_id == ambito_id
                and t.version_ambito == version_ambito
                and t.tipo_propietario is tipo_propietario
            ]
        return sorted(propios, key=lambda t: t.creado_en)

    def listar_ambito_global(self, ambito: Ambito, ambito_id: UUID) -> list[Trabajo]:
        with self._cerrojo:
            todos = [t for t in self._trabajos.values() if t.ambito is ambito and t.ambito_id == ambito_id]
        return sorted(todos, key=lambda t: t.creado_en)

    def reclamar(self, etapas: Collection[Etapa]) -> Trabajo | None:
        with self._cerrojo:
            candidatos = [
                t for t in self._trabajos.values() if t.estado is EstadoTrabajo.pendiente and t.etapa in etapas
            ]
            if not candidatos:
                return None
            primero = min(candidatos, key=lambda t: t.creado_en)  # estable: a igual hora, el primero encolado
            ahora = self._ahora()
            reclamado = replace(
                primero,
                estado=EstadoTrabajo.en_curso,
                intentos=primero.intentos + 1,
                token_reclamo=uuid4(),
                latido=ahora,
                actualizado_en=ahora,
            )
            self._trabajos[reclamado.id] = reclamado
            return reclamado

    def latir(self, tokens: Collection[UUID]) -> int:
        with self._cerrojo:
            ahora = self._ahora()
            vivos = [
                t for t in self._trabajos.values() if t.estado is EstadoTrabajo.en_curso and t.token_reclamo in tokens
            ]
            for trabajo in vivos:
                self._trabajos[trabajo.id] = replace(trabajo, latido=ahora)
            return len(vivos)

    def reabrir(self, trabajo_id: UUID, *, ambito_id: UUID, documento_id: UUID, owner_id: OwnerId) -> Trabajo | None:
        with self._cerrojo:
            licitaciones = self.licitaciones
            bloqueo: AbstractContextManager[object] = licitaciones.cerrojo if licitaciones else nullcontext()
            with bloqueo:
                borrador = EstadoLicitacion.borrador
                if licitaciones and licitaciones.obtener(ambito_id, owner_id=owner_id, estado=borrador) is None:
                    raise LicitacionPublicada(ambito_id)
                if self.documentos is not None and self.documentos.retirado(documento_id):
                    raise DocumentoRetirado(documento_id)
                trabajo = self._trabajos.get(trabajo_id)
                revision = self.documentos.revision(documento_id) if self.documentos is not None else 1
                if trabajo is not None and trabajo.etapa is Etapa.validacion:
                    propuesta = self.requisitos.revision_extraccion(trabajo.unidad_id)
                    revision = propuesta if propuesta is not None else revision
                propio = (Ambito.licitacion, ambito_id, TipoPropietario.administracion, owner_id)
                if (
                    trabajo is None
                    or (trabajo.ambito, trabajo.ambito_id, trabajo.tipo_propietario, trabajo.owner_id) != propio
                    or trabajo.estado is not EstadoTrabajo.fallido
                    or trabajo.revision_unidad < revision  # el de una revisión anterior ya no se reintenta
                ):
                    return None
                reabierto = replace(
                    trabajo,
                    estado=EstadoTrabajo.pendiente,
                    intentos=0,
                    token_reclamo=None,
                    latido=None,
                    causa_fallo=None,
                    actualizado_en=self._ahora(),
                )
                self._trabajos[trabajo_id] = reabierto
                if licitaciones:
                    licitaciones.anotar_cambio(ambito_id, owner_id=owner_id)
                return reabierto

    def reextraer(self, nuevo: NuevoTrabajo) -> int:
        documento_id, owner_id = nuevo.unidad_id, OwnerId(nuevo.owner_id)
        assert self.documentos is not None  # noqa: S101 - el `Contenedor` lo asigna
        assert self.licitaciones is not None  # noqa: S101
        with self._cerrojo, self.licitaciones.cerrojo:
            borrador = EstadoLicitacion.borrador
            if self.licitaciones.obtener(nuevo.ambito_id, owner_id=owner_id, estado=borrador) is None:
                raise LicitacionPublicada(nuevo.ambito_id)
            if self.documentos.retirado(documento_id):
                raise DocumentoRetirado(documento_id)
            sin_terminar = (EstadoTrabajo.pendiente, EstadoTrabajo.en_curso)
            if any(
                (t.ambito_id, t.unidad_id) == (nuevo.ambito_id, documento_id)
                and t.etapa in ETAPAS_DE_DOCUMENTO
                and t.estado in sin_terminar
                for t in self._trabajos.values()
            ):
                raise DocumentoEnProceso(documento_id)
            revision = self.documentos.revision(documento_id) + 1
            self._insertar(replace(nuevo, revision_unidad=revision))  # antes de subirla: si falla, no queda nada
            self.documentos.fijar_revision(documento_id, revision)
            self.licitaciones.anotar_cambio_bloqueado(nuevo.ambito_id)
            return revision

    def borradores(self) -> list[tuple[UUID, OwnerId]]:
        return self.licitaciones.borradores() if self.licitaciones is not None else []

    def documentos_sin_trabajo(self) -> list[DocumentoSinTrabajo]:
        with self._cerrojo:
            con_trabajo = {
                (t.ambito_id, t.unidad_id, t.version_ambito, t.revision_unidad) for t in self._trabajos.values()
            }
        unidades = {(ambito_id, unidad_id) for ambito_id, unidad_id, _, _ in con_trabajo}
        administracion, empresa = TipoPropietario.administracion, TipoPropietario.empresa
        versiones = self.licitaciones.versiones_de_borradores() if self.licitaciones is not None else {}
        de_licitacion = [
            DocumentoSinTrabajo(administracion, owner_id, x.licitacion_id, x.id, x.revision)
            for owner_id, x in (self.documentos.todos() if self.documentos is not None else [])
            if x.retirado_en is None
            and x.licitacion_id in versiones
            and (x.licitacion_id, x.id, versiones[x.licitacion_id], x.revision) not in con_trabajo
        ]
        return de_licitacion + [
            DocumentoSinTrabajo(empresa, owner_id, owner_id, x.id)
            for owner_id, x in (self.documentos_empresa.todos() if self.documentos_empresa is not None else [])
            if (owner_id, x.id) not in unidades
        ]

    def cerrar(
        self,
        trabajo_id: UUID,
        token_reclamo: UUID,
        estado: EstadoTrabajo,
        causa: str | None = None,
        siguientes: Sequence[NuevoTrabajo] = (),
        resultado: ResultadoEtapa | None = None,
    ) -> Cierre:
        with self._cerrojo:
            trabajo = self._trabajos.get(trabajo_id)
            if (
                trabajo is None
                or trabajo.estado is not EstadoTrabajo.en_curso
                or trabajo.token_reclamo != token_reclamo
            ):
                return Cierre.perdido
            if estado is EstadoTrabajo.pendiente:
                self._cerrar(trabajo, estado, causa, siguientes, resultado)
                return Cierre.escrito
            with self._escritura_de_cierre(trabajo, resultado) as publicada:
                if publicada:
                    self._cerrar(trabajo, EstadoTrabajo.hecho, None, (), None)
                    return Cierre.descartado
                self._cerrar(trabajo, estado, causa, siguientes, resultado)
                return Cierre.escrito

    def _cerrar(
        self,
        trabajo: Trabajo,
        estado: EstadoTrabajo,
        causa: str | None,
        siguientes: Sequence[NuevoTrabajo],
        resultado: ResultadoEtapa | None,
    ) -> None:
        """Lo que escribe `cerrar`, con el cerrojo de la cola tomado."""
        if isinstance(resultado, ResultadoDeDocumento) and estado is EstadoTrabajo.hecho and self._retirado(resultado):
            estado, causa, siguientes, resultado = EstadoTrabajo.fallido, resultado.causa_retirado, (), None
        if (
            isinstance(resultado, ResultadoExtraccion)
            and self.documentos is not None
            and resultado.revision < self.documentos.revision(resultado.documento_id)
        ):  # la extracción de una revisión anterior llegó después de la reextracción: se omite
            siguientes, resultado = (
                (),
                ExtraccionOmitida(
                    resultado.tipo_propietario, resultado.owner_id, resultado.ambito_id, resultado.documento_id
                ),
            )
        if (
            isinstance(resultado, ResultadoExpansion)
            and estado is EstadoTrabajo.hecho
            and self.documentos is not None
            and self.documentos.retirado(resultado.documento_id)
        ):  # el ZIP se retiró mientras se expandía: sus archivos no se crean
            siguientes, resultado = (
                (),
                EtapaOmitida(
                    resultado.tipo_propietario, resultado.owner_id, resultado.ambito_id, resultado.documento_id
                ),
            )
        if isinstance(resultado, ResultadoExpansion) and estado is EstadoTrabajo.hecho:
            omitidos = self._escribir_expansion(resultado)
            siguientes = [n for n in siguientes if n.unidad_id not in omitidos]
        if isinstance(resultado, EtapaOmitida) and estado is EstadoTrabajo.hecho:
            if type(resultado) is EtapaOmitida and not self._sigue_retirado(resultado.documento_id):
                # Como en SQL: un ZIP nuevo lo recuperó mientras tanto y la etapa se ejecuta otra vez.
                self._trabajos[trabajo.id] = replace(
                    trabajo,
                    estado=EstadoTrabajo.pendiente,
                    intentos=0,
                    token_reclamo=None,
                    latido=None,
                    actualizado_en=self._ahora(),
                )
                return
            del self._trabajos[trabajo.id]
            del self._por_huella[trabajo.huella_trabajo]
            return
        if (
            estado is EstadoTrabajo.fallido
            and siguientes
            and not (trabajo.etapa is Etapa.clasificacion and self._con_rol_del_usuario(siguientes[0].unidad_id))
        ):
            siguientes = ()
        self._trabajos[trabajo.id] = replace(
            trabajo, estado=estado, causa_fallo=causa, token_reclamo=None, latido=None, actualizado_en=self._ahora()
        )
        for nuevo in siguientes:
            self._insertar(nuevo)
        if resultado is not None and not isinstance(resultado, ResultadoExpansion) and estado is EstadoTrabajo.hecho:
            if isinstance(resultado, ResultadoExtraccion):
                self.requisitos.reemplazar(resultado)
            elif isinstance(resultado, ResultadoValidacion):
                self.requisitos.escribir_validacion(
                    resultado.requisito_id,
                    estado=resultado.estado,
                    motivo=resultado.motivo,
                    revision=resultado.revision,
                )
            elif isinstance(resultado, ResultadoValoracion):
                self.postulaciones.escribir_valoracion(resultado)
            elif isinstance(resultado, ResultadoClasificacion):
                if self.documentos is not None:
                    self.documentos.escribir_clasificacion(resultado)
            else:
                assert not isinstance(resultado, EtapaOmitida)  # noqa: S101 - salió antes
                self.bloques.escribir(resultado)
                if isinstance(resultado, ResultadoLectura) and self.documentos is not None:
                    self.documentos.escribir_codigos_aviso(resultado)
        if estado is EstadoTrabajo.fallido:
            self._al_fallar(trabajo, causa)

    def _sigue_retirado(self, documento_id: UUID) -> bool:
        return self.documentos is not None and self.documentos.retirado(documento_id)

    def _con_rol_del_usuario(self, documento_id: UUID) -> bool:
        return self.documentos is not None and self.documentos.con_rol_del_usuario(documento_id)

    def _escribir_expansion(self, resultado: ResultadoExpansion) -> set[UUID]:
        """Como `persistencia.documentos.escribir_expansion`: los ids de los hijos que resultaron duplicados."""
        omitidos: set[UUID] = set()
        rechazados = list(resultado.rechazados)
        if resultado.recuperados:
            assert self.documentos is not None  # noqa: S101 - el `Contenedor` lo asigna
            self.documentos.recuperar(resultado.recuperados, owner_id=resultado.owner_id)
        for hijo in resultado.hijos:
            documento = hijo.documento
            try:
                if isinstance(documento, Documento):
                    assert self.documentos is not None  # noqa: S101 - el `Contenedor` lo asigna
                    self.documentos.crear(documento, owner_id=resultado.owner_id)
                else:
                    assert self.documentos_empresa is not None  # noqa: S101
                    self.documentos_empresa.crear(documento, owner_id=resultado.owner_id)
            except DocumentoExistente:
                omitidos.add(documento.id)
                existente: Documento | DocumentoEmpresa | None
                if isinstance(documento, Documento):
                    assert self.documentos is not None  # noqa: S101
                    existente = self.documentos.obtener_por_huella(
                        documento.licitacion_id, documento.huella_sha256, owner_id=resultado.owner_id
                    )
                else:
                    assert self.documentos_empresa is not None  # noqa: S101
                    existente = self.documentos_empresa.obtener_por_huella(
                        documento.huella_sha256, owner_id=resultado.owner_id
                    )
                existente_id = existente.id if existente is not None else None
                rechazados.append(RechazadoZip(documento.ruta_interna or "", Causa.duplicado, existente_id))
        destino: DocumentoRepositorioMemoria | DocumentoEmpresaRepositorioMemoria | None = (
            self.documentos_empresa if resultado.tipo_propietario is TipoPropietario.empresa else self.documentos
        )
        assert destino is not None  # noqa: S101
        destino.guardar_rechazos(resultado.documento_id, rechazados)
        return omitidos

    def _al_fallar(self, trabajo: Trabajo, causa: str | None) -> None:
        """Lo que deja un trabajo que acaba `fallido`, por lo que sea.

        `validacion` deja su requisito `pendiente_revision` (FR-30) y `valoracion`, su resultado `no_analizado` con la
        causa (FR-14).
        """
        if trabajo.etapa is Etapa.validacion:
            estado, motivo = estado_tras_validacion(None)
            self.requisitos.escribir_validacion(
                trabajo.unidad_id, estado=estado, motivo=motivo, revision=trabajo.revision_unidad
            )
        elif trabajo.etapa is Etapa.valoracion:
            self.postulaciones.escribir_valoracion(
                ResultadoValoracion(
                    tipo_propietario=trabajo.tipo_propietario,
                    owner_id=OwnerId(trabajo.owner_id),
                    ambito_id=trabajo.ambito_id,
                    version_analisis=trabajo.version_ambito,
                    requisito_id=trabajo.unidad_id,
                    valoracion=valoracion_fallida(causa),
                    origen=OrigenResultado.regla,
                )
            )

    def _retirado(self, resultado: ResultadoDeDocumento) -> bool:
        """El documento ya no está en el repositorio de su tipo de propietario; sin ese repositorio, no se comprueba."""
        repositorio: DocumentoRepositorioMemoria | DocumentoEmpresaRepositorioMemoria | None = (
            self.documentos_empresa if resultado.tipo_propietario is TipoPropietario.empresa else self.documentos
        )
        return repositorio is not None and not repositorio.existe(resultado.documento_id, resultado.owner_id)

    def reencolar_vencidos(
        self,
        vencimiento_s: int,
        intentos_max: int,
        tras_agotar: Callable[[Trabajo], Sequence[NuevoTrabajo]] | None = None,
    ) -> int:
        with self._cerrojo:
            ahora = self._ahora()
            limite = ahora - timedelta(seconds=vencimiento_s)
            vencidos = [
                t
                for t in self._trabajos.values()
                if t.estado is EstadoTrabajo.en_curso and t.latido is not None and t.latido < limite
            ]
            for trabajo in vencidos:
                agotado = trabajo.intentos >= intentos_max
                estado, causa = EstadoTrabajo.pendiente, trabajo.causa_fallo
                if agotado:
                    with self._escritura_de_cierre(trabajo) as publicada:
                        if publicada:
                            estado, causa = EstadoTrabajo.hecho, None
                        else:
                            estado, causa = EstadoTrabajo.fallido, "infraestructura:LatidoVencido"
                            self._al_fallar(trabajo, causa)
                            if trabajo.etapa is Etapa.clasificacion and tras_agotar is not None:
                                for nuevo in tras_agotar(trabajo):
                                    if self._con_rol_del_usuario(nuevo.unidad_id):
                                        self._insertar(nuevo)
                self._trabajos[trabajo.id] = replace(
                    trabajo,
                    estado=estado,
                    causa_fallo=causa,
                    token_reclamo=None,
                    latido=None,
                    actualizado_en=ahora,
                )
            return len(vencidos)


class LicitacionRepositorioMemoria:
    """`RepositorioLicitaciones` sobre un diccionario. Reproduce la unicidad del `codigo` de la tabla."""

    def __init__(self) -> None:
        self._licitaciones: dict[UUID, tuple[OwnerId, Licitacion]] = {}  # conserva el orden de creación

        self.cerrojo = threading.RLock()  # las escrituras condicionales, como las filas bloqueadas de MariaDB

    @contextmanager
    def escritura_de_cierre(self, licitacion_id: UUID) -> Iterator[bool]:
        """Bloquea la licitación y da si está publicada; si es un borrador, al salir sube `version_cambios`."""
        with self.cerrojo:
            guardada = self._licitaciones.get(licitacion_id)
            publicada = guardada is not None and guardada[1].estado is EstadoLicitacion.publicada
            yield publicada
            if guardada is not None and not publicada:
                self._subir_version(licitacion_id)

    def _subir_version(self, licitacion_id: UUID) -> None:
        owner_id, licitacion = self._licitaciones[licitacion_id]
        self._licitaciones[licitacion_id] = (
            owner_id,
            replace(licitacion, version_cambios=licitacion.version_cambios + 1),
        )

    def crear(self, licitacion: Licitacion, *, owner_id: OwnerId) -> None:
        if any(propia.codigo == licitacion.codigo for _, propia in self._licitaciones.values()):
            raise LicitacionExistente(licitacion.codigo)
        self._licitaciones[licitacion.id] = (owner_id, licitacion)

    def obtener(
        self, licitacion_id: UUID, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        return next((x for x in self.listar(owner_id=owner_id, estado=estado) if x.id == licitacion_id), None)

    def obtener_por_codigo(
        self, codigo: str, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        return next((x for x in self.listar(owner_id=owner_id, estado=estado) if x.codigo == codigo), None)

    def borradores(self) -> list[tuple[UUID, OwnerId]]:
        """Los de todos los propietarios: solo para la reconciliación."""
        with self.cerrojo:
            return [(x.id, o) for o, x in self._licitaciones.values() if x.estado is EstadoLicitacion.borrador]

    def versiones_de_borradores(self) -> dict[UUID, int]:
        with self.cerrojo:
            return {
                x.id: x.version_extraccion
                for _, x in self._licitaciones.values()
                if x.estado is EstadoLicitacion.borrador
            }

    def anotar_cambio_bloqueado(self, licitacion_id: UUID) -> None:
        """Como `subir_version_cambios`: dentro de la escritura que ya tiene el cerrojo y comprobó el borrador."""
        self._subir_version(licitacion_id)

    def anotar_cambio(self, licitacion_id: UUID, *, owner_id: OwnerId) -> bool:
        with self.cerrojo:
            if self.obtener(licitacion_id, owner_id=owner_id, estado=EstadoLicitacion.borrador) is None:
                return False
            self._subir_version(licitacion_id)
            return True

    def corregir_ficha(self, licitacion_id: UUID, cambios: CorreccionUsuario, *, owner_id: OwnerId) -> None:
        with self.cerrojo:
            borrador = self.obtener(licitacion_id, owner_id=owner_id, estado=EstadoLicitacion.borrador)
            if borrador is None:
                raise LicitacionPublicada(licitacion_id)
            corregida = replace(
                borrador,
                fecha_cierre_usuario=cambios.get("fecha_cierre", borrador.fecha_cierre_usuario),
                presupuesto_usuario=cambios.get("presupuesto_oficial", borrador.presupuesto_usuario),
            )
            self._licitaciones[licitacion_id] = (owner_id, corregida)
            self._subir_version(licitacion_id)

    def publicar(
        self, licitacion_id: UUID, *, owner_id: OwnerId, publicada_en: datetime, version_cambios: int
    ) -> ResultadoPublicar:
        with self.cerrojo:
            borrador = self.obtener(licitacion_id, owner_id=owner_id, estado=EstadoLicitacion.borrador)
            if borrador is None:
                return ResultadoPublicar.no_es_borrador
            if borrador.version_cambios != version_cambios:
                return ResultadoPublicar.cambios_concurrentes
            publicada = replace(borrador, estado=EstadoLicitacion.publicada, publicada_en=en_utc(publicada_en))
            self._licitaciones[licitacion_id] = (owner_id, publicada)
            return ResultadoPublicar.publicada

    def listar(self, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None) -> list[Licitacion]:
        propias = [x for dueno, x in self._licitaciones.values() if dueno == owner_id]
        return sorted(
            (x for x in propias if estado is None or x.estado is estado), key=lambda x: x.creada_en
        )  # estable: a igual hora, el orden de creación


class AlmacenEjecucionesMemoria:
    """`AlmacenEjecuciones` sobre diccionarios, con un cerrojo (el worker usa hilos).

    Reproduce la unicidad de `(ambito, ambito_id, version_ambito)` de la tabla.
    """

    def __init__(self) -> None:
        self._cerrojo = threading.RLock()
        self._ejecuciones: dict[UUID, Ejecucion] = {}
        self._llamadas: list[LlamadaModelo] = []

    def abrir(self, nueva: NuevaEjecucion) -> UUID:
        with self._cerrojo:
            for existente in self._ejecuciones.values():
                if (existente.ambito, existente.ambito_id, existente.version_ambito) == (
                    nueva.ambito,
                    nueva.ambito_id,
                    nueva.version_ambito,
                ):
                    if (existente.tipo_propietario, existente.owner_id) != (nueva.tipo_propietario, nueva.owner_id):
                        raise EjecucionAjena(str(existente.id))
                    return existente.id
            ejecucion = Ejecucion(
                id=uuid4(),
                tipo_propietario=nueva.tipo_propietario,
                owner_id=nueva.owner_id,
                ambito=nueva.ambito,
                ambito_id=nueva.ambito_id,
                version_ambito=nueva.version_ambito,
                commit=nueva.commit,
                hash_prompts=nueva.hash_prompts,
                hash_umbrales=nueva.hash_umbrales,
                hash_precios=nueva.hash_precios,
                iniciada_en=hora_utc_sin_zona(nueva.iniciada_en),
                precios_fecha=nueva.precios_fecha,
                parametros=dict(nueva.parametros),
            )
            self._ejecuciones[ejecucion.id] = ejecucion
            return ejecucion.id

    def buscar(
        self,
        ambito: Ambito,
        ambito_id: UUID,
        version_ambito: int,
        *,
        tipo_propietario: TipoPropietario,
        owner_id: OwnerId,
    ) -> Ejecucion | None:
        with self._cerrojo:
            return next(
                (
                    e
                    for e in self._ejecuciones.values()
                    if (e.ambito, e.ambito_id, e.version_ambito, e.tipo_propietario, e.owner_id)
                    == (ambito, ambito_id, version_ambito, tipo_propietario, owner_id)
                ),
                None,
            )

    def registrar_llamada(self, llamada: LlamadaModelo) -> None:
        with self._cerrojo:
            if llamada.ejecucion_id not in self._ejecuciones:
                raise KeyError(llamada.ejecucion_id)  # como la clave foránea de la tabla
            self._llamadas.append(replace(llamada, creada_en=hora_utc_sin_zona(llamada.creada_en)))

    def obtener(self, ejecucion_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId) -> Ejecucion | None:
        with self._cerrojo:
            ejecucion = self._ejecuciones.get(ejecucion_id)
        if ejecucion is None or (ejecucion.tipo_propietario, ejecucion.owner_id) != (tipo_propietario, owner_id):
            return None
        return ejecucion

    def ultima(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> Ejecucion | None:
        with self._cerrojo:
            propias = [
                e
                for e in self._ejecuciones.values()
                if (e.ambito, e.ambito_id, e.tipo_propietario, e.owner_id)
                == (ambito, ambito_id, tipo_propietario, owner_id)
            ]
        return max(propias, key=lambda e: e.version_ambito, default=None)

    def listar_llamadas(
        self, ejecucion_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[LlamadaModelo]:
        if self.obtener(ejecucion_id, tipo_propietario=tipo_propietario, owner_id=owner_id) is None:
            return []
        with self._cerrojo:
            propias = [x for x in self._llamadas if x.ejecucion_id == ejecucion_id]
        return sorted(propias, key=lambda x: x.creada_en)  # estable: a igual hora, el orden de registro


class DocumentoRepositorioMemoria:
    """`RepositorioDocumentos` sobre una lista. Reproduce la unicidad de `(licitacion_id, huella_sha256)` de la tabla."""

    def __init__(self) -> None:
        self._cerrojo = threading.RLock()
        self._documentos: list[tuple[OwnerId, Documento]] = []  # conserva el orden de creación
        self._rechazos: dict[UUID, list[RechazadoZip]] = {}  # por id del ZIP
        # Lo asigna el `Contenedor`: `corregir` comprueba el borrador, como la transacción real.
        self.licitaciones: LicitacionRepositorioMemoria | None = None

    def retirar(
        self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId, retirado_en: datetime
    ) -> list[UUID]:
        with self._escritura_de_borrador(licitacion_id, owner_id), self._cerrojo:
            return self._retirar(documento_id, licitacion_id, owner_id, retirado_en)

    def reemplazar(self, nuevo: Documento, *, owner_id: OwnerId, retirado_en: datetime) -> list[UUID]:
        anterior_id = nuevo.reemplaza_a
        assert anterior_id is not None  # noqa: S101 - lo construye `subida`
        with self._escritura_de_borrador(nuevo.licitacion_id, owner_id), self._cerrojo:
            anterior = self.obtener(anterior_id, licitacion_id=nuevo.licitacion_id, owner_id=owner_id)
            if anterior is None or anterior.retirado_en is not None:
                raise DocumentoRetirado(anterior_id)
            self.crear(nuevo, owner_id=owner_id)  # antes de retirar: si la huella se repite, no cambia nada
            retirados = self._retirar(anterior_id, nuevo.licitacion_id, owner_id, retirado_en)
            self._cambiar({anterior_id}, reemplazado_por=nuevo.id)
            return retirados

    def deshacer_reemplazo(self, nuevo: Documento, retirados: Collection[UUID], *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            self.eliminar(nuevo.id, licitacion_id=nuevo.licitacion_id, owner_id=owner_id)
            self._cambiar(set(retirados), retirado_en=None, reemplazado_por=None)

    def recuperar(self, documentos: Collection[Documento], *, owner_id: OwnerId) -> None:
        """Como `escribir_expansion` en SQL: los hijos recuperados pasan a su ZIP nuevo, sin retirar."""
        nuevos = {d.id: d for d in documentos}
        with self._cerrojo:
            self._documentos = [
                (
                    dueno,
                    replace(
                        x,
                        origen_zip_id=nuevos[x.id].origen_zip_id,
                        nombre=nuevos[x.id].nombre,
                        ruta_interna=nuevos[x.id].ruta_interna,
                        retirado_en=None,
                        reemplazado_por=None,
                    )
                    if dueno == owner_id and x.id in nuevos
                    else x,
                )
                for dueno, x in self._documentos
            ]

    def huellas_en_uso(self, huellas: Collection[str], *, owner_id: OwnerId) -> set[str]:
        with self._cerrojo:
            return {
                x.huella_sha256
                for dueno, x in self._documentos
                if dueno == owner_id and x.retirado_en is None and x.huella_sha256 in huellas
            }

    def revision(self, documento_id: UUID) -> int:
        with self._cerrojo:
            return next((x.revision for _, x in self._documentos if x.id == documento_id), 1)

    def fijar_revision(self, documento_id: UUID, revision: int) -> None:
        with self._cerrojo:
            self._cambiar({documento_id}, revision=revision)

    def retirado(self, documento_id: UUID) -> bool:
        with self._cerrojo:
            return any(x.id == documento_id and x.retirado_en is not None for _, x in self._documentos)

    def todos(self) -> list[tuple[OwnerId, Documento]]:
        """Los de todos los propietarios: solo para la reconciliación."""
        with self._cerrojo:
            return list(self._documentos)

    @contextmanager
    def _escritura_de_borrador(self, licitacion_id: UUID, owner_id: OwnerId) -> Iterator[None]:
        """Como la transacción real: con la licitación bloqueada y en borrador, y anotando el cambio al terminar."""
        if self.licitaciones is None:
            yield
            return
        with self.licitaciones.escritura_de_cierre(licitacion_id):
            if self.licitaciones.obtener(licitacion_id, owner_id=owner_id, estado=EstadoLicitacion.borrador) is None:
                raise LicitacionPublicada(licitacion_id)
            yield

    def _retirar(self, documento_id: UUID, licitacion_id: UUID, owner_id: OwnerId, ahora: datetime) -> list[UUID]:
        retirados = [
            x.id
            for x in self.listar(licitacion_id, owner_id=owner_id)
            if documento_id in (x.id, x.origen_zip_id) and x.retirado_en is None
        ]
        self._cambiar(set(retirados), retirado_en=ahora)
        return retirados

    def _cambiar(self, documento_ids: set[UUID], **cambios: Any) -> None:
        self._documentos = [
            (dueno, replace(x, **cambios) if x.id in documento_ids else x) for dueno, x in self._documentos
        ]

    def corregir(
        self, documento_id: UUID, cambios: CorreccionClasificacion, *, licitacion_id: UUID, owner_id: OwnerId
    ) -> None:
        repositorio = self.licitaciones
        bloqueo: AbstractContextManager[object] = repositorio.cerrojo if repositorio is not None else nullcontext()
        with bloqueo:
            if repositorio is not None and not repositorio.anotar_cambio(licitacion_id, owner_id=owner_id):
                raise LicitacionPublicada(licitacion_id)
            with self._cerrojo:
                self._documentos = [
                    (dueno, replace(x, clasificacion=corregir_clasificacion(x.clasificacion, cambios)))
                    if (dueno, x.id, x.licitacion_id) == (owner_id, documento_id, licitacion_id)
                    else (dueno, x)
                    for dueno, x in self._documentos
                ]

    def escribir_clasificacion(self, resultado: ResultadoClasificacion) -> None:
        """Guarda los valores del sistema; lo llama `cerrar` con el cerrojo de la cola tomado."""
        with self._cerrojo:
            self._documentos = [
                (
                    dueno,
                    replace(
                        x,
                        clasificacion=replace(
                            x.clasificacion,
                            rol_sistema=resultado.rol,
                            version_sistema=resultado.version,
                            categorias_sistema=resultado.categorias,
                        ),
                    )
                    if (dueno, x.id) == (resultado.owner_id, resultado.documento_id)
                    else x,
                )
                for dueno, x in self._documentos
            ]

    def escribir_codigos_aviso(self, resultado: ResultadoLectura) -> None:
        """Guarda los avisos de la lectura; lo llama `cerrar` con el cerrojo de la cola tomado."""
        with self._cerrojo:
            self._documentos = [
                (dueno, replace(x, codigos_aviso=resultado.codigos_aviso))
                if (dueno, x.id) == (resultado.owner_id, resultado.documento_id)
                else (dueno, x)
                for dueno, x in self._documentos
            ]

    def con_rol_del_usuario(self, documento_id: UUID) -> bool:
        with self._cerrojo:
            return any(x.id == documento_id and x.clasificacion.rol_usuario is not None for _, x in self._documentos)

    def crear(self, documento: Documento, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            if any(
                propio.licitacion_id == documento.licitacion_id and propio.huella_sha256 == documento.huella_sha256
                for _, propio in self._documentos
            ):
                raise DocumentoExistente(documento.huella_sha256)
            self._documentos.append((owner_id, documento))

    def existe(self, documento_id: UUID, owner_id: OwnerId) -> bool:
        with self._cerrojo:
            return any(dueno == owner_id and x.id == documento_id for dueno, x in self._documentos)

    def guardar_rechazos(self, zip_id: UUID, rechazados: Sequence[RechazadoZip]) -> None:
        with self._cerrojo:
            self._rechazos[zip_id] = list(rechazados)

    def rechazados(self, licitacion_id: UUID, *, owner_id: OwnerId) -> dict[UUID, list[RechazadoZip]]:
        with self._cerrojo:
            propios = {x.id for x in self.listar(licitacion_id, owner_id=owner_id)}
            return {i: list(r) for i, r in self._rechazos.items() if i in propios and r}

    def nombres(self, owner_id: OwnerId) -> dict[UUID, str]:
        """El nombre de cada documento de licitación de ese propietario, por id."""
        with self._cerrojo:
            return {x.id: x.nombre for dueno, x in self._documentos if dueno == owner_id}

    def obtener(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> Documento | None:
        return next((x for x in self.listar(licitacion_id, owner_id=owner_id) if x.id == documento_id), None)

    def eliminar(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> None:
        with self._cerrojo:
            self._documentos = [
                (dueno, x)
                for dueno, x in self._documentos
                if not (dueno == owner_id and x.id == documento_id and x.licitacion_id == licitacion_id)
            ]

    def obtener_por_huella(self, licitacion_id: UUID, huella_sha256: str, *, owner_id: OwnerId) -> Documento | None:
        with self._cerrojo:
            return next(
                (
                    x
                    for dueno, x in self._documentos
                    if dueno == owner_id and x.licitacion_id == licitacion_id and x.huella_sha256 == huella_sha256
                ),
                None,
            )

    def listar(self, licitacion_id: UUID, *, owner_id: OwnerId) -> list[Documento]:
        with self._cerrojo:
            propios = [x for dueno, x in self._documentos if dueno == owner_id and x.licitacion_id == licitacion_id]
        return sorted(propios, key=lambda x: x.creado_en)  # estable: a igual hora, el orden de creación


class DocumentoEmpresaRepositorioMemoria:
    """`RepositorioDocumentosEmpresa` sobre una lista. Reproduce la unicidad de `(empresa, huella_sha256)` de la tabla."""

    def __init__(self) -> None:
        self._cerrojo = threading.RLock()
        self._documentos: list[tuple[OwnerId, DocumentoEmpresa]] = []  # conserva el orden de creación
        self._rechazos: dict[UUID, list[RechazadoZip]] = {}  # por id del ZIP

    def crear(self, documento: DocumentoEmpresa, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            if any(
                dueno == owner_id and propio.huella_sha256 == documento.huella_sha256
                for dueno, propio in self._documentos
            ):
                raise DocumentoExistente(documento.huella_sha256)
            self._documentos.append((owner_id, documento))

    def existe(self, documento_id: UUID, owner_id: OwnerId) -> bool:
        return self.obtener(documento_id, owner_id=owner_id) is not None

    def guardar_rechazos(self, zip_id: UUID, rechazados: Sequence[RechazadoZip]) -> None:
        with self._cerrojo:
            self._rechazos[zip_id] = list(rechazados)

    def todos(self) -> list[tuple[OwnerId, DocumentoEmpresa]]:
        """Los de todos los propietarios: solo para la reconciliación."""
        with self._cerrojo:
            return list(self._documentos)

    def rechazados(self, *, owner_id: OwnerId) -> dict[UUID, list[RechazadoZip]]:
        with self._cerrojo:
            propios = {x.id for x in self.listar(owner_id=owner_id)}
            return {i: list(r) for i, r in self._rechazos.items() if i in propios and r}

    def obtener(self, documento_id: UUID, *, owner_id: OwnerId) -> DocumentoEmpresa | None:
        return next((x for x in self.listar(owner_id=owner_id) if x.id == documento_id), None)

    def obtener_por_huella(self, huella_sha256: str, *, owner_id: OwnerId) -> DocumentoEmpresa | None:
        return next((x for x in self.listar(owner_id=owner_id) if x.huella_sha256 == huella_sha256), None)

    def eliminar(self, documento_id: UUID, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            self._documentos = [(d, x) for d, x in self._documentos if not (d == owner_id and x.id == documento_id)]

    def listar(self, *, owner_id: OwnerId) -> list[DocumentoEmpresa]:
        with self._cerrojo:
            propios = [x for dueno, x in self._documentos if dueno == owner_id]
        return sorted(propios, key=lambda x: x.creado_en)  # estable: a igual hora, el orden de creación


class PostulacionRepositorioMemoria:
    """`RepositorioPostulaciones` sobre listas. Reproduce la unicidad de `(empresa, licitacion_id)` y la de los vínculos."""

    def __init__(self, encolar: Callable[[NuevoTrabajo], UUID]) -> None:
        self._cerrojo = threading.RLock()
        self._encolar = encolar  # el de la cola en memoria: la tabla real encola en la misma transacción
        self._postulaciones: list[tuple[OwnerId, Postulacion]] = []  # conserva el orden de creación
        self._vinculos: dict[tuple[OwnerId, UUID], list[Vinculo]] = {}  # por empresa y postulación
        self._resultados: dict[tuple[OwnerId, UUID, int], list[ResultadoAnalisis]] = {}  # y versión del análisis

    def crear(self, postulacion: Postulacion, *, owner_id: OwnerId) -> None:
        with self._cerrojo:
            if self.obtener_por_licitacion(postulacion.licitacion_id, owner_id=owner_id) is not None:
                raise PostulacionExistente(postulacion.licitacion_id)
            self._postulaciones.append((owner_id, postulacion))

    def obtener(self, postulacion_id: UUID, *, owner_id: OwnerId) -> Postulacion | None:
        return next((x for x in self.listar(owner_id=owner_id) if x.id == postulacion_id), None)

    def obtener_por_licitacion(self, licitacion_id: UUID, *, owner_id: OwnerId) -> Postulacion | None:
        return next((x for x in self.listar(owner_id=owner_id) if x.licitacion_id == licitacion_id), None)

    def listar(self, *, owner_id: OwnerId) -> list[Postulacion]:
        with self._cerrojo:
            return [x for dueno, x in self._postulaciones if dueno == owner_id]

    def vinculos(self, postulacion_id: UUID, *, owner_id: OwnerId) -> list[Vinculo]:
        with self._cerrojo:
            return list(self._vinculos.get((owner_id, postulacion_id), []))

    def vincular(
        self,
        postulacion_id: UUID,
        requisito_id: UUID,
        documento_ids: Sequence[UUID],
        *,
        owner_id: OwnerId,
        creado_en: datetime,
    ) -> None:
        with self._cerrojo:
            self._exigir_borrador(postulacion_id, owner_id)
            propios = self._vinculos.setdefault((owner_id, postulacion_id), [])
            nuevos = (Vinculo(requisito_id, d) for d in documento_ids)
            propios.extend(v for v in nuevos if v not in propios)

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
        with self._cerrojo:
            self._exigir_borrador(postulacion_id, owner_id)
            actuales = self.vinculos(postulacion_id, owner_id=owner_id)
            if not set(conservados) <= {v.documento_id for v in actuales if v.requisito_id == requisito_id}:
                raise EvidenciasCambiadas(postulacion_id)
            otros = [v for v in self._vinculos.get((owner_id, postulacion_id), []) if v.requisito_id != requisito_id]
            self._vinculos[(owner_id, postulacion_id)] = otros + [Vinculo(requisito_id, d) for d in documento_ids]

    def _exigir_borrador(self, postulacion_id: UUID, owner_id: OwnerId) -> None:
        postulacion = self.obtener(postulacion_id, owner_id=owner_id)
        if postulacion is None or postulacion.estado is not EstadoPostulacion.borrador:
            raise PostulacionEnviada(postulacion_id)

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
        with self._cerrojo:
            self._exigir_borrador(postulacion_id, owner_id)
            if self.vinculos(postulacion_id, owner_id=owner_id) != list(vinculos):
                raise EvidenciasCambiadas(postulacion_id)
            self._postulaciones = [
                (dueno, replace(x, estado=EstadoPostulacion.enviada) if x.id == postulacion_id else x)
                for dueno, x in self._postulaciones
            ]
            self._resultados[(owner_id, postulacion_id, version_analisis)] = [
                ResultadoAnalisis(
                    fijado,
                    version_analisis,
                    tuple(v.documento_id for v in vinculos if v.requisito_id == fijado.requisito_id),
                )
                for fijado in requisitos
            ]
        # Sin el cerrojo: `cerrar` toma el de la cola y después este, y al revés se bloquearían.
        for nuevo in trabajos:
            self._encolar(nuevo)

    def resultado(
        self, postulacion_id: UUID, requisito_id: UUID, *, version_analisis: int, owner_id: OwnerId
    ) -> ResultadoAnalisis | None:
        with self._cerrojo:
            propios = self._resultados.get((owner_id, postulacion_id, version_analisis), [])
            return next((x for x in propios if x.fijado.requisito_id == requisito_id), None)

    def resultados(
        self, postulacion_id: UUID, *, version_analisis: int, owner_id: OwnerId, limite: int, desplazamiento: int = 0
    ) -> tuple[list[ResultadoAnalisis], int]:
        with self._cerrojo:
            propios = self._resultados.get((owner_id, postulacion_id, version_analisis), [])
            return propios[desplazamiento : desplazamiento + limite], len(propios)

    def escribir_valoracion(self, resultado: ResultadoValoracion) -> None:
        """Guarda el resultado de un requisito fijado; lo llama `cerrar` con el cerrojo de la cola tomado."""
        clave = (resultado.owner_id, resultado.ambito_id, resultado.version_analisis)
        with self._cerrojo:
            self._resultados[clave] = [
                replace(x, valoracion=resultado.valoracion, origen=resultado.origen)
                if x.fijado.requisito_id == resultado.requisito_id
                else x
                for x in self._resultados.get(clave, [])
            ]


class AlmacenObjetosMemoria:
    """`AlmacenObjetos` sobre un diccionario. Rechaza una clave ajena al propietario, como la implementación de S3."""

    def __init__(self) -> None:
        self._objetos: dict[str, bytes] = {}

    def guardar(self, clave: str, contenido: BinaryIO, *, owner_id: OwnerId) -> None:
        exigir_clave_propia(clave, owner_id)
        self._objetos[clave] = contenido.read()

    def abrir(self, clave: str, *, owner_id: OwnerId) -> Iterator[bytes] | None:
        exigir_clave_propia(clave, owner_id)
        datos = self._objetos.get(clave)
        return iter([datos]) if datos is not None else None

    def eliminar(self, clave: str, *, owner_id: OwnerId) -> None:
        exigir_clave_propia(clave, owner_id)
        self._objetos.pop(clave, None)

    def claves(self) -> set[str]:
        """Las claves guardadas (para las pruebas)."""
        return set(self._objetos)
