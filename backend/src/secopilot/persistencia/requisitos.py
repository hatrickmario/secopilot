"""Tablas `requisitos` y `extracciones` y su repositorio sobre MariaDB (FR-07, FR-08, ADR-008 §3.4).

Como en `bloques`, la escritura no es de este repositorio: `escribir_extraccion` la llama `AlmacenTrabajosSql.cerrar` con
la sesión que ya comprobó el token de reclamo.
"""

from collections.abc import Collection, Sequence
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    ColumnElement,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    delete,
    false,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import EstadoLicitacion, LicitacionPublicada, en_utc
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    Decision,
    DecisionExistente,
    EstadoRevision,
    Requisito,
    RequisitoConDocumento,
    ResultadoExtraccion,
    ResumenExtraccion,
    TipoRequisito,
    con_decision,
)
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.base import HORA, Base
from secopilot.persistencia.bloques import TEXTO_LARGO
from secopilot.persistencia.documentos import DocumentoFila
from secopilot.persistencia.licitaciones import bloquear_licitacion


class ExtraccionFila(Base):
    """Fila de `extracciones`: lo que se sabe de la extracción de un documento. Una por documento."""

    __tablename__ = "extracciones"
    __table_args__ = (Index("ix_extracciones_ambito", "ambito_id"),)

    documento_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"), primary_key=True
    )
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    requisitos_descartados: Mapped[int] = mapped_column(Integer)
    paginas_sin_extraer: Mapped[list[int]] = mapped_column(JSON, server_default="[]")
    revision: Mapped[int] = mapped_column(Integer, server_default="1")  # la del documento en la última extracción


class RequisitoFila(Base):
    """Fila de `requisitos`. `orden` es la posición en el documento; la huella es única por documento.

    `bloque_id` no es clave foránea: repetir la lectura sustituye los bloques, y la propuesta que ya no aparece sigue
    apuntando al que había (su `fragmento_citado` se conserva).
    """

    __tablename__ = "requisitos"
    __table_args__ = (
        UniqueConstraint("documento_id", "huella", name="uq_requisitos_documento_huella"),
        Index("ix_requisitos_ambito", "ambito_id"),
        Index("ix_requisitos_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    documento_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"))
    orden: Mapped[int] = mapped_column(Integer)
    texto_literal: Mapped[str] = mapped_column(TEXTO_LARGO)
    pagina: Mapped[int] = mapped_column(Integer)
    bloque_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    tipo: Mapped[str] = mapped_column(String(30))
    categoria: Mapped[str] = mapped_column(String(30))
    estado_revision: Mapped[str | None] = mapped_column(String(30))
    huella: Mapped[str] = mapped_column(String(64))
    fragmento_citado: Mapped[str] = mapped_column(TEXTO_LARGO)
    motivo_revision: Mapped[str | None] = mapped_column(TEXTO_LARGO)
    lectura_deficiente: Mapped[bool] = mapped_column(Boolean, server_default=false())
    localizador: Mapped[str] = mapped_column(String(255), server_default="")  # ver `BloqueFila.localizador`
    revision_extraccion: Mapped[int] = mapped_column(Integer, server_default="1")


class DecisionFila(Base):
    """Fila de `decisiones_requisito`: lo que administración decidió sobre un requisito, por licitación y huella.

    `decidido_por` no es clave foránea: la decisión se conserva aunque la cuenta desaparezca.
    """

    __tablename__ = "decisiones_requisito"
    __table_args__ = (
        UniqueConstraint("licitacion_id", "huella", name="uq_decisiones_requisito_licitacion_huella"),
        Index("ix_decisiones_requisito_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    licitacion_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("licitaciones.id", ondelete="CASCADE")
    )
    huella: Mapped[str] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(String(30))
    motivo_descarte: Mapped[str | None] = mapped_column(TEXTO_LARGO)
    decidido_por: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    decidido_en: Mapped[datetime] = mapped_column(HORA)


def a_decision(fila: DecisionFila) -> Decision:
    return Decision(
        licitacion_id=fila.licitacion_id,
        huella=fila.huella,
        estado=EstadoRevision(fila.estado),
        motivo_descarte=fila.motivo_descarte,
        decidido_por=fila.decidido_por,
        decidido_en=en_utc(fila.decidido_en),
    )


def a_fila_decision(decision: Decision, owner_id: OwnerId) -> DecisionFila:
    tipo = TipoPropietario.administracion if owner_id == OWNER_ADMINISTRACION else TipoPropietario.empresa
    return DecisionFila(
        id=uuid4(),
        tipo_propietario=tipo.value,
        owner_id=owner_id,
        licitacion_id=decision.licitacion_id,
        huella=decision.huella,
        estado=decision.estado.value,
        motivo_descarte=decision.motivo_descarte,
        decidido_por=decision.decidido_por,
        decidido_en=en_utc(decision.decidido_en).replace(tzinfo=None),
    )


# Un requisito con su decisión, si la hay, y el estado que resulta: manda la decisión.
_DECIDIDO = (DecisionFila.licitacion_id == RequisitoFila.ambito_id) & (DecisionFila.huella == RequisitoFila.huella)
_ESTADO = func.coalesce(DecisionFila.estado, RequisitoFila.estado_revision)
_DOCUMENTO = (DocumentoFila.id == RequisitoFila.documento_id) & (DocumentoFila.owner_id == RequisitoFila.owner_id)
_EXTRACCION = (ExtraccionFila.documento_id == RequisitoFila.documento_id) & (
    ExtraccionFila.owner_id == RequisitoFila.owner_id
)
# La propuso la última extracción de su documento (sin fila de extracción no hay con qué comparar).
_EN_ULTIMA = func.coalesce(ExtraccionFila.revision, RequisitoFila.revision_extraccion) == (
    RequisitoFila.revision_extraccion
)


def a_requisito(fila: RequisitoFila, en_ultima: bool = True) -> Requisito:
    return Requisito(
        id=fila.id,
        documento_id=fila.documento_id,
        texto_literal=fila.texto_literal,
        pagina=fila.pagina,
        bloque_id=fila.bloque_id,
        tipo=TipoRequisito(fila.tipo),
        categoria=CategoriaRequisito(fila.categoria),
        huella=fila.huella,
        fragmento_citado=fila.fragmento_citado,
        estado_revision=EstadoRevision(fila.estado_revision) if fila.estado_revision is not None else None,
        motivo_revision=fila.motivo_revision,
        lectura_deficiente=bool(fila.lectura_deficiente),
        localizador=fila.localizador or f"p. {fila.pagina}",
        revision_extraccion=fila.revision_extraccion,
        en_ultima_extraccion=en_ultima,
    )


def valores_de_requisitos(resultado: ResultadoExtraccion) -> list[dict[str, object]]:
    """Las filas de `requisitos` del resultado, listas para un INSERT múltiple."""
    return [
        {
            "id": r.id,
            "tipo_propietario": resultado.tipo_propietario.value,
            "owner_id": resultado.owner_id,
            "ambito_id": resultado.ambito_id,
            "documento_id": r.documento_id,
            "orden": orden,
            "texto_literal": r.texto_literal,
            "pagina": r.pagina,
            "bloque_id": r.bloque_id,
            "tipo": r.tipo.value,
            "categoria": r.categoria.value,
            "estado_revision": r.estado_revision.value if r.estado_revision is not None else None,
            "huella": r.huella,
            "fragmento_citado": r.fragmento_citado,
            "motivo_revision": r.motivo_revision,
            "lectura_deficiente": r.lectura_deficiente,
            "localizador": r.localizador,
            "revision_extraccion": resultado.revision,
        }
        for orden, r in enumerate(resultado.requisitos)
    ]


def escribir_extraccion(sesion: Session, resultado: ResultadoExtraccion) -> None:
    """Escribe la extracción del documento dentro de la transacción de `sesion`, que ya bloqueó su fila.

    La propuesta cuya huella ya tenía fila la conserva (su `id` y, por huella, su decisión) con los datos nuevos y sin
    validar; las demás se insertan. Las de una revisión anterior que no aparecen se quedan como estaban, detrás: nunca
    se borran (EBI-156). Las de esta misma revisión que no aparecen se sustituyen.
    """
    propios = (RequisitoFila.documento_id == resultado.documento_id, RequisitoFila.owner_id == resultado.owner_id)
    anteriores = sesion.execute(
        select(RequisitoFila.huella, RequisitoFila.id, RequisitoFila.revision_extraccion)
        .where(*propios)
        .order_by(RequisitoFila.orden, RequisitoFila.id)
        .with_for_update()
    ).all()
    propuestas = {r.huella for r in resultado.requisitos}
    repetidas = [
        fila.id
        for fila in anteriores
        if fila.revision_extraccion >= resultado.revision and fila.huella not in propuestas
    ]
    if repetidas:
        sesion.execute(delete(RequisitoFila).where(RequisitoFila.id.in_(repetidas), *propios))
    ids = {fila.huella: fila.id for fila in anteriores if fila.id not in repetidas}
    sesion.execute(
        delete(ExtraccionFila).where(
            ExtraccionFila.documento_id == resultado.documento_id, ExtraccionFila.owner_id == resultado.owner_id
        )
    )
    sesion.execute(
        insert(ExtraccionFila).values(
            documento_id=resultado.documento_id,
            tipo_propietario=resultado.tipo_propietario.value,
            owner_id=resultado.owner_id,
            ambito_id=resultado.ambito_id,
            requisitos_descartados=resultado.descartados,
            paginas_sin_extraer=list(resultado.paginas_sin_extraer),
            revision=resultado.revision,
        )
    )
    nuevas: list[dict[str, object]] = []
    for valores in valores_de_requisitos(resultado):
        requisito_id = ids.pop(str(valores["huella"]), None)
        if requisito_id is None:
            nuevas.append(valores)
            continue
        del valores["id"]
        sesion.execute(update(RequisitoFila).where(RequisitoFila.id == requisito_id, *propios).values(**valores))
    for orden, requisito_id in enumerate(ids.values(), start=len(resultado.requisitos)):
        sesion.execute(update(RequisitoFila).where(RequisitoFila.id == requisito_id, *propios).values(orden=orden))
    if nuevas:
        sesion.execute(insert(RequisitoFila), nuevas)


def escribir_validacion(
    sesion: Session, requisito_id: UUID, *, owner_id: UUID, estado: EstadoRevision, motivo: str, revision: int
) -> None:
    """Guarda lo que decidió la validación dentro de la transacción de `sesion`.

    Si una extracción posterior a la que la pidió reescribió la propuesta, no hace nada: la validará la suya.
    """
    sesion.execute(
        update(RequisitoFila)
        .where(
            RequisitoFila.id == requisito_id,
            RequisitoFila.owner_id == owner_id,
            RequisitoFila.revision_extraccion <= revision,
        )
        .values(estado_revision=estado.value, motivo_revision=motivo)
    )


def _con_decision(requisito: RequisitoFila, decision: DecisionFila | None, en_ultima: object) -> Requisito:
    return con_decision(a_requisito(requisito, bool(en_ultima)), a_decision(decision) if decision is not None else None)


class RequisitoRepositorio:
    """`RepositorioRequisitos` (`servicios.puertos`) sobre `requisitos`, `extracciones` y `decisiones_requisito`.

    Todo filtra por `owner_id`.
    """

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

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
        """Los requisitos de la licitación (de un documento o en esos estados, si se pide) y cuántos hay con ese filtro.

        Los elementos, el nombre de su documento y el total salen de una sola consulta; el total es una ventana sobre
        las filas que cumplen el filtro, antes de paginar.
        """
        condiciones: list[ColumnElement[bool]] = [
            RequisitoFila.ambito_id == ambito_id,
            RequisitoFila.owner_id == owner_id,
        ]
        if documento_id is not None:
            condiciones.append(RequisitoFila.documento_id == documento_id)
        if excluidos:
            condiciones.append(RequisitoFila.documento_id.not_in(list(excluidos)))
        if solo_ultima:
            condiciones.append(_EN_ULTIMA)
        if estados is not None:
            condiciones.append(_ESTADO.in_([e.value for e in estados]))
        consulta = (
            select(RequisitoFila, DecisionFila, _EN_ULTIMA, DocumentoFila.nombre, func.count().over())
            .join(DocumentoFila, _DOCUMENTO)
            .outerjoin(DecisionFila, _DECIDIDO)
            .outerjoin(ExtraccionFila, _EXTRACCION)
            .where(*condiciones)
            .order_by(RequisitoFila.documento_id, RequisitoFila.orden)
            .limit(limite)
            .offset(desplazamiento)
        )
        with self._fabrica() as sesion:
            filas = sesion.execute(consulta).all()
            if filas:
                total = filas[0][4]
            else:  # una página sin filas no trae la ventana: se cuenta aparte, con la misma unión
                total = sesion.execute(
                    select(func.count())
                    .select_from(RequisitoFila)
                    .join(DocumentoFila, _DOCUMENTO)
                    .outerjoin(DecisionFila, _DECIDIDO)
                    .outerjoin(ExtraccionFila, _EXTRACCION)
                    .where(*condiciones)
                ).scalar_one()
            elementos = [RequisitoConDocumento(_con_decision(r, d, u), nombre) for r, d, u, nombre, _ in filas]
            return elementos, int(total)

    def pendientes(self, ambito_id: UUID, *, owner_id: OwnerId) -> list[Requisito]:
        """De la última extracción, los que no tienen decisión y la validación no dio por buenos (o no los vio)."""
        consulta = (
            select(RequisitoFila, DecisionFila, _EN_ULTIMA)
            .outerjoin(DecisionFila, _DECIDIDO)
            .outerjoin(ExtraccionFila, _EXTRACCION)
            .where(
                _EN_ULTIMA,
                RequisitoFila.ambito_id == ambito_id,
                RequisitoFila.owner_id == owner_id,
                _ESTADO.is_(None) | (EstadoRevision.pendiente_revision.value == _ESTADO),
            )
            .order_by(RequisitoFila.documento_id, RequisitoFila.orden)
        )
        with self._fabrica() as sesion:
            return [_con_decision(*fila) for fila in sesion.execute(consulta)]

    def decidir(self, decisiones: Sequence[Decision], *, owner_id: OwnerId) -> None:
        """Guarda todas las decisiones o ninguna; `DecisionExistente` si alguno de los requisitos ya tenía una.

        La licitación queda bloqueada hasta el commit y debe seguir en borrador (`LicitacionPublicada` si no): así
        una publicación terminada entre la anotación del cambio y esta escritura no recibe decisiones.
        """
        try:
            with self._fabrica.begin() as sesion:
                for licitacion_id in sorted({d.licitacion_id for d in decisiones}):
                    if bloquear_licitacion(sesion, licitacion_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                        raise LicitacionPublicada(licitacion_id)
                sesion.add_all([a_fila_decision(d, owner_id) for d in decisiones])
        except IntegrityError:
            raise DecisionExistente from None

    def borrar_decisiones(self, ambito_id: UUID, huellas: Collection[str], *, owner_id: OwnerId) -> None:
        with self._fabrica.begin() as sesion:
            sesion.execute(
                delete(DecisionFila).where(
                    DecisionFila.licitacion_id == ambito_id,
                    DecisionFila.huella.in_(list(huellas)),
                    DecisionFila.owner_id == owner_id,
                )
            )

    def obtener(self, requisito_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> Requisito | None:
        consulta = (
            select(RequisitoFila, DecisionFila, _EN_ULTIMA)
            .outerjoin(DecisionFila, _DECIDIDO)
            .outerjoin(ExtraccionFila, _EXTRACCION)
            .where(
                RequisitoFila.id == requisito_id,
                RequisitoFila.ambito_id == ambito_id,
                RequisitoFila.owner_id == owner_id,
            )
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).first()
            return _con_decision(*fila) if fila is not None else None

    def recuento_validacion(
        self, requisito_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId
    ) -> dict[EstadoRevision, int]:
        """Cuántos de esos requisitos dejó la validación por agente en cada estado, sin mirar las decisiones posteriores."""
        if not requisito_ids:
            return {}
        consulta = (
            select(RequisitoFila.estado_revision, func.count())
            .where(
                RequisitoFila.id.in_(list(requisito_ids)),
                RequisitoFila.ambito_id == ambito_id,
                RequisitoFila.owner_id == owner_id,
            )
            .group_by(RequisitoFila.estado_revision)
        )
        with self._fabrica() as sesion:
            return {EstadoRevision(estado): int(n) for estado, n in sesion.execute(consulta) if estado is not None}

    def resumenes(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, ResumenExtraccion]:
        """El resumen de cada documento ya extraído de la licitación, por `documento_id`."""
        consulta = select(ExtraccionFila).where(
            ExtraccionFila.ambito_id == ambito_id, ExtraccionFila.owner_id == owner_id
        )
        with self._fabrica() as sesion:
            return {
                x.documento_id: ResumenExtraccion(x.requisitos_descartados, tuple(x.paginas_sin_extraer))
                for x in sesion.execute(consulta).scalars()
            }
