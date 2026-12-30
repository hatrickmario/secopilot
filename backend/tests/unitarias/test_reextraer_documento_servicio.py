"""Reextraer un documento (EBI-156): lo que la aceptación no mira."""

import io
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import Perfil
from secopilot.dominio.documentos import (
    DocumentoEnProceso,
    DocumentoNoReextraible,
    Vigencia,
    clave_objeto,
)
from secopilot.dominio.licitaciones import LicitacionPublicada
from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    EstadoRevision,
    Requisito,
    ResultadoExtraccion,
    TipoRequisito,
    huella_requisito,
)
from secopilot.dominio.revision import ResultadoValidacion
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.lectores.ocr import MotorOcrDeterminista
from secopilot.servicios.avance import obtener_avance, obtener_avance_de
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import reextraer_documento
from secopilot.servicios.memoria import AlmacenTrabajosMemoria
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.requisitos import listar_requisitos, resolver_requisito
from secopilot.servicios.trabajos import TrabajoNoFallido, reintentar_trabajo
from secopilot.trabajos.cola import cerrar, reconciliar_documentos_sin_trabajo
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pdf_cifrado, pliego_sint
from tests.fabricas.zip import zip_sint
from tests.rutas import RAIZ
from tests.unitarias.test_extraccion_servicio import RECHAZO, _SimuladoQueRechaza
from tests.unitarias.test_operar_documentos_servicio import (
    ADMIN,
    _hijo_de,
    _Montaje,
    _pdf,
    _reemplazar,
    _zip,
    crear_borrador,
)

LINEA = "SINT El proponente puede presentarse como consorcio."
ILEGIBLE = "xz qk zzt xz qk zzt xz qk zzt"
CON_LINEA: dict[str, Any] = {
    "requisitos": [{"texto_literal": LINEA, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}]
}
SIN_REQUISITOS: dict[str, Any] = {"requisitos": []}
TODAS = ("lectura", "extraccion", "validacion")


def _reextraer(montaje: _Montaje, documento_id: UUID) -> Any:
    return reextraer_documento(montaje.contenedor, montaje.id, documento_id, owner_id=ADMIN)


def _de_revision(montaje: _Montaje, revision: int) -> list[Trabajo]:
    return [t for t in montaje.trabajos() if t.revision_unidad == revision]


def _requisito(documento_id: UUID, texto: str = "SINT cita") -> Requisito:
    return Requisito(
        uuid4(),
        documento_id,
        texto,
        1,
        uuid4(),
        TipoRequisito.habilitante,
        CategoriaRequisito.documental,
        huella_requisito(documento_id, 1, texto),
        texto,
        "p. 1",
    )


def _extraccion(montaje: _Montaje, documento_id: UUID, revision: int, *requisitos: Requisito) -> ResultadoExtraccion:
    return ResultadoExtraccion(
        TipoPropietario.administracion, ADMIN, montaje.id, documento_id, requisitos, 0, revision=revision
    )


def _cerrar_extraccion(montaje: _Montaje, resultado: ResultadoExtraccion) -> None:
    trabajo = montaje.contenedor.trabajos.reclamar({Etapa.extraccion})
    assert trabajo is not None
    cerrar(montaje.contenedor, trabajo, EstadoTrabajo.hecho, resultado=resultado)


def _requisitos(montaje: _Montaje) -> list[Requisito]:
    elementos, _ = montaje.contenedor.requisitos.listar(montaje.id, owner_id=ADMIN, limite=None)
    return [x.requisito for x in elementos]


def test_el_almacen_comprueba_de_nuevo_y_no_sube_dos_revisiones() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    lectura = NuevoTrabajo(
        TipoPropietario.administracion, ADMIN, Ambito.licitacion, montaje.id, Etapa.lectura, documento
    )

    assert montaje.contenedor.trabajos.reextraer(lectura) == 2
    with pytest.raises(DocumentoEnProceso):
        montaje.contenedor.trabajos.reextraer(lectura)

    assert montaje.estado(documento).documento.revision == 2


def test_si_falla_el_encolado_no_cambia_la_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    assert isinstance(montaje.contenedor.trabajos, AlmacenTrabajosMemoria)

    def fallar(nuevo: NuevoTrabajo) -> UUID:
        raise RuntimeError("SINT sin base de datos")

    monkeypatch.setattr(montaje.contenedor.trabajos, "_insertar", fallar)
    with pytest.raises(RuntimeError):
        _reextraer(montaje, documento)

    assert montaje.estado(documento).documento.revision == 1
    assert [t.revision_unidad for t in montaje.trabajos()] == [1]


def test_un_zip_no_se_reextrae() -> None:
    montaje = _Montaje("lectura")
    contenedor_zip = montaje.adjuntar("SINT.zip", zip_sint({"SINT-a.pdf": _pdf()}))

    with pytest.raises(DocumentoNoReextraible):  # también antes de expandirse
        _reextraer(montaje, contenedor_zip)


def test_la_reconciliacion_encola_la_lectura_de_la_revision_actual() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    montaje.contenedor.documentos.fijar_revision(documento, 2)  # type: ignore[attr-defined]

    assert reconciliar_documentos_sin_trabajo(montaje.contenedor) == 1
    assert [(t.etapa, t.unidad_id) for t in _de_revision(montaje, 2)] == [(Etapa.lectura, documento)]
    assert reconciliar_documentos_sin_trabajo(montaje.contenedor) == 0


def test_la_extraccion_de_una_revision_anterior_se_omite() -> None:
    montaje = _Montaje("lectura", "extraccion", "validacion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor, etapas={"lectura"})
    montaje.contenedor.documentos.fijar_revision(documento, 2)  # type: ignore[attr-defined]

    _cerrar_extraccion(montaje, _extraccion(montaje, documento, 1, _requisito(documento)))

    assert _requisitos(montaje) == []
    assert [t.etapa for t in montaje.trabajos()] == [Etapa.lectura], "sin trabajo ni validaciones que encadenar"


@pytest.mark.parametrize("estado", [EstadoTrabajo.hecho, EstadoTrabajo.fallido])
def test_la_validacion_de_una_extraccion_anterior_no_pisa_la_fila_reescrita(estado: EstadoTrabajo) -> None:
    montaje = _Montaje("lectura", "extraccion", "validacion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor, etapas={"lectura"})
    propuesta = _requisito(documento)
    _cerrar_extraccion(montaje, _extraccion(montaje, documento, 1, propuesta))
    vieja = montaje.contenedor.trabajos.reclamar({Etapa.validacion})
    assert vieja is not None
    _reextraer(montaje, documento)
    drenar(montaje.contenedor, etapas={"lectura"})
    _cerrar_extraccion(montaje, _extraccion(montaje, documento, 2, replace(propuesta, id=uuid4())))

    resultado = ResultadoValidacion(
        TipoPropietario.administracion,
        ADMIN,
        montaje.id,
        documento,
        propuesta.id,
        EstadoRevision.validado_automaticamente,
        "SINT",
    )
    cerrar(montaje.contenedor, vieja, estado, "modelo:SINT", resultado if estado is EstadoTrabajo.hecho else None)

    (fila,) = _requisitos(montaje)
    assert (fila.id, fila.revision_extraccion) == (propuesta.id, 2), "conserva el id que ya tenía"
    assert (fila.estado_revision, fila.motivo_revision) == (None, None)


def test_una_relectura_de_un_documento_sustituido_no_escribe_en_una_publicada() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    vigente = montaje.adjuntar("SINT-otro.pdf", _pdf("SINT dos"))
    drenar(montaje.contenedor)
    montaje.contenedor.documentos.corregir(
        documento, {"vigencia": Vigencia.sustituido}, licitacion_id=montaje.id, owner_id=ADMIN
    )
    bloques, _ = montaje.contenedor.bloques.listar(documento, ambito_id=montaje.id, owner_id=ADMIN, limite=50)
    _reextraer(montaje, documento)

    publicar_licitacion(montaje.contenedor, montaje.id, owner_id=ADMIN)  # no está vigente: no la impide
    drenar(montaje.contenedor)

    despues, _ = montaje.contenedor.bloques.listar(documento, ambito_id=montaje.id, owner_id=ADMIN, limite=50)
    assert despues == bloques
    assert {t.estado for t in montaje.trabajos()} == {EstadoTrabajo.hecho}
    assert vigente != documento
    with pytest.raises(LicitacionPublicada):
        _reextraer(montaje, documento)


def test_reintentar_el_trabajo_de_una_revision_anterior_y_el_avance_no_lo_cuenta() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    montaje.fallar(Etapa.lectura)
    (fallido,) = montaje.trabajos()
    _reextraer(montaje, documento)

    with pytest.raises(TrabajoNoFallido):
        reintentar_trabajo(montaje.contenedor, montaje.id, fallido.id, owner_id=ADMIN)
    almacen = montaje.contenedor.trabajos
    assert almacen.reabrir(fallido.id, ambito_id=montaje.id, documento_id=documento, owner_id=ADMIN) is None

    avance = obtener_avance(montaje.contenedor, Ambito.licitacion, montaje.id, si_no_coincide=None).avance
    assert avance is not None
    (lectura,) = avance.etapas
    assert (lectura.total, lectura.fallido, lectura.pendiente) == (1, 0, 1)


# --- Gate 2 ---------------------------------------------------------------------------------------------------------


def _con_modelo(*respuestas: dict[str, Any], etapas: tuple[str, ...] = TODAS) -> _Montaje:
    montaje = _Montaje(*etapas)
    montaje.contenedor = Contenedor.en_memoria(
        etapas=set(etapas),
        cliente_modelo=ClienteValidado(
            ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
        ),
    )
    montaje.id = crear_borrador(montaje.contenedor)
    return montaje


def _sustituir_original(montaje: _Montaje, documento_id: UUID, contenido: bytes) -> None:
    clave = clave_objeto(montaje.id, documento_id)
    montaje.contenedor.objetos.guardar(clave, io.BytesIO(contenido), owner_id=ADMIN)


def _lectura(montaje: _Montaje, documento_id: UUID) -> NuevoTrabajo:
    return NuevoTrabajo(
        TipoPropietario.administracion, ADMIN, Ambito.licitacion, montaje.id, Etapa.lectura, documento_id
    )


def test_reextraer_entre_la_anotacion_y_la_comprobacion_impide_publicar(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    original = montaje.contenedor.requisitos.pendientes
    revisiones: list[int] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not revisiones:  # solo la escritura del almacén: la anotación previa del servicio ya se habría leído
            revisiones.append(montaje.contenedor.trabajos.reextraer(_lectura(montaje, documento)))
        return original(*args, **kwargs)

    monkeypatch.setattr(montaje.contenedor.requisitos, "pendientes", envoltura)

    with pytest.raises(PublicacionNoPermitida) as error:
        montaje.publicar()

    assert revisiones == [2]
    assert error.value.condiciones == [CondicionPublicacion.cambios_concurrentes]


def test_la_validacion_de_una_propuesta_que_sigue_contando_se_puede_reintentar() -> None:
    montaje = _con_modelo(CON_LINEA)
    documento = montaje.adjuntar("SINT.pdf", _pdf(LINEA))
    drenar(montaje.contenedor, etapas={"lectura", "extraccion"})
    montaje.fallar(Etapa.validacion)
    (fallida,) = [t for t in montaje.trabajos() if t.etapa is Etapa.validacion]
    _sustituir_original(montaje, documento, pdf_cifrado())
    _reextraer(montaje, documento)
    drenar(montaje.contenedor)  # la relectura falla: la propuesta es la de la revisión 1 y sigue contando

    reabierta = reintentar_trabajo(montaje.contenedor, montaje.id, fallida.id, owner_id=ADMIN)

    assert (reabierta.id, reabierta.estado) == (fallida.id, EstadoTrabajo.pendiente)


def test_la_validacion_de_una_extraccion_anterior_no_se_reintenta() -> None:
    montaje = _con_modelo(CON_LINEA, CON_LINEA)
    documento = montaje.adjuntar("SINT.pdf", _pdf(LINEA))
    drenar(montaje.contenedor, etapas={"lectura", "extraccion"})
    montaje.fallar(Etapa.validacion)
    (fallida,) = [t for t in montaje.trabajos() if t.etapa is Etapa.validacion]
    _reextraer(montaje, documento)
    drenar(montaje.contenedor, etapas={"lectura", "extraccion"})

    with pytest.raises(TrabajoNoFallido):
        reintentar_trabajo(montaje.contenedor, montaje.id, fallida.id, owner_id=ADMIN)
    almacen = montaje.contenedor.trabajos
    assert almacen.reabrir(fallida.id, ambito_id=montaje.id, documento_id=documento, owner_id=ADMIN) is None


def test_la_validacion_pendiente_de_una_propuesta_que_ya_no_aparece_no_cuenta() -> None:
    montaje = _con_modelo(CON_LINEA, SIN_REQUISITOS)
    documento = montaje.adjuntar("SINT.pdf", _pdf(LINEA))
    drenar(montaje.contenedor, etapas={"lectura", "extraccion"})
    _reextraer(montaje, documento)
    drenar(montaje.contenedor, etapas={"lectura", "extraccion"})
    (vieja,) = [t for t in montaje.trabajos() if t.etapa is Etapa.validacion]
    assert vieja.estado is EstadoTrabajo.pendiente

    avance = obtener_avance_de(
        montaje.contenedor,
        Ambito.licitacion,
        montaje.id,
        tipo_propietario=TipoPropietario.administracion,
        owner_id=ADMIN,
        si_no_coincide=None,
    ).avance
    assert avance is not None
    assert [e.etapa for e in avance.etapas] == [Etapa.lectura, Etapa.extraccion]
    assert avance.etapa_en_curso is None
    montaje.publicar()


def test_la_relectura_recalcula_los_avisos_y_la_calidad() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    antes = montaje.estado(documento)
    assert antes.documento.codigos_aviso == ()
    assert antes.lectura is not None
    _sustituir_original(montaje, documento, _pdf("\n".join([LINEA, *[ILEGIBLE] * 4])))

    _reextraer(montaje, documento)
    drenar(montaje.contenedor)

    despues = montaje.estado(documento)
    assert despues.documento.codigos_aviso == ("proponentes_plurales",)
    assert despues.lectura is not None
    assert despues.lectura.calidades is not None
    assert antes.lectura.calidades is not None
    assert despues.lectura.calidades[0] < antes.lectura.calidades[0]


def test_la_fila_conservada_toma_el_fragmento_y_la_marca_de_lectura_nuevos() -> None:
    montaje = _con_modelo(CON_LINEA, CON_LINEA, etapas=("lectura", "extraccion"))
    documento = montaje.adjuntar("SINT.pdf", _pdf(LINEA))
    drenar(montaje.contenedor)
    (antes,) = _requisitos(montaje)
    assert not antes.lectura_deficiente
    _sustituir_original(montaje, documento, _pdf("\n".join([LINEA, *[ILEGIBLE] * 4])))

    _reextraer(montaje, documento)
    drenar(montaje.contenedor)

    (despues,) = _requisitos(montaje)
    assert despues.id == antes.id
    assert despues.lectura_deficiente
    assert despues.fragmento_citado != antes.fragmento_citado
    assert ILEGIBLE in despues.fragmento_citado


def test_un_hijo_de_zip_recuperado_vuelve_a_pedir_la_lectura_de_su_revision() -> None:
    montaje = _Montaje("lectura")
    v1 = montaje.adjuntar("SINT-v1.zip", _zip(a="a", b="b"))
    drenar(montaje.contenedor)
    hijo = _hijo_de(montaje, v1, "SINT-a.pdf")
    _reextraer(montaje, hijo.id)
    v2 = _reemplazar(montaje, v1, "SINT-v2.zip", _zip(a="a", b="c"))

    drenar(montaje.contenedor)  # la relectura se omite por retirado y el ZIP nuevo recupera al hijo

    assert _hijo_de(montaje, v2, "SINT-a.pdf").id == hijo.id
    lecturas = [(t.revision_unidad, t.estado) for t in montaje.trabajos() if t.unidad_id == hijo.id]
    assert lecturas == [(1, EstadoTrabajo.hecho), (2, EstadoTrabajo.hecho)]


class _MotorQueFallaUnaVez:
    """El determinista, que anota las páginas pedidas y falla la primera vez que le piden la 2 estando `roto`."""

    def __init__(self) -> None:
        self._motor = MotorOcrDeterminista()
        self.version = self._motor.version
        self.paginas: list[int] = []
        self.roto = False

    def reconocer(self, entrada: Any) -> Any:
        self.paginas.append(entrada.numero_pagina)
        if self.roto and entrada.numero_pagina == 2:
            self.roto = False
            raise RuntimeError("SINT el motor se cayó")
        return self._motor.reconocer(entrada)


def test_el_reintento_de_una_relectura_no_repite_las_paginas_ya_leidas() -> None:
    motor = _MotorQueFallaUnaVez()
    montaje = _Montaje("lectura")
    montaje.contenedor = Contenedor.en_memoria(etapas={"lectura"}, motor_ocr=motor)
    montaje.id = crear_borrador(montaje.contenedor)
    contenido = pliego_sint(2, paginas_sin_texto=(1, 2), texto_ocr={1: "SINT uno", 2: "SINT dos"})
    documento = montaje.adjuntar("SINT.pdf", contenido)
    drenar(montaje.contenedor)
    motor.roto = True

    _reextraer(montaje, documento)
    drenar(montaje.contenedor)

    assert montaje.estado(documento).estado.value == "procesado"
    assert motor.paginas == [1, 2, 1, 2, 2], "la relectura pide las dos, y su reintento solo la que faltaba"

    _reextraer(montaje, documento)
    drenar(montaje.contenedor)

    assert motor.paginas[5:] == [1, 2], "otra revisión vuelve a pedirlas"


# --- Página rechazada al reextraer (decisión de MJ, 30-dic) ---------------------------------------------------------


def _de_pagina(pagina: int) -> dict[str, Any]:
    return {"requisitos": [CON_LINEA["requisitos"][0] | {"pagina": pagina}]}


def _con_rechazo(*respuestas: str | dict[str, Any]) -> tuple[_Montaje, UUID]:
    """Un documento de dos páginas, con `LINEA` en cada una, ya extraído con las dos primeras respuestas."""
    montaje = _Montaje("lectura", "extraccion")
    montaje.contenedor = Contenedor.en_memoria(
        etapas={"lectura", "extraccion"},
        cliente_modelo=ClienteValidado(
            _SimuladoQueRechaza([_de_pagina(1), _de_pagina(2), *respuestas]),
            concurrencia_max=1,
            precios=RAIZ / "prompts" / "precios.yaml",
        ),
    )
    montaje.id = crear_borrador(montaje.contenedor)
    documento = montaje.adjuntar("SINT.pdf", pliego_sint(2, LINEA))
    drenar(montaje.contenedor)
    return montaje, documento


def _releer(montaje: _Montaje, documento_id: UUID) -> None:
    _reextraer(montaje, documento_id)
    drenar(montaje.contenedor)


def _por_pagina(montaje: _Montaje) -> dict[int, Requisito]:
    return {r.pagina: r for r in _requisitos(montaje)}


def _para_empresa(montaje: _Montaje) -> list[UUID]:
    listado = listar_requisitos(montaje.contenedor, Perfil.EMPRESA, montaje.id, limite=50)
    assert listado is not None
    return [x.requisito.id for x in listado[0]]


def test_una_pagina_rechazada_al_reextraer_conserva_sus_requisitos_y_su_decision() -> None:
    montaje, documento = _con_rechazo(_de_pagina(1), RECHAZO)
    antes = _por_pagina(montaje)
    resolver_requisito(montaje.contenedor, montaje.id, antes[1].id, owner_id=ADMIN, cuenta_id=uuid4())
    resolver_requisito(montaje.contenedor, montaje.id, antes[2].id, owner_id=ADMIN, cuenta_id=uuid4())

    _releer(montaje, documento)

    despues = _por_pagina(montaje)
    assert montaje.estado(documento).paginas_sin_extraer == (2,)
    assert [r.pagina for r in _requisitos(montaje)] == [1, 2]
    conservado = despues[2]
    assert (conservado.id, conservado.estado_revision) == (antes[2].id, EstadoRevision.confirmado)
    assert (conservado.revision_extraccion, conservado.en_ultima_extraccion) == (2, True)
    assert conservado.bloque_id != antes[2].bloque_id, "el bloque es el de la relectura"
    bloques, _ = montaje.contenedor.bloques.listar(documento, ambito_id=montaje.id, owner_id=ADMIN, limite=50)
    assert conservado.bloque_id in [b.id for b in bloques if b.pagina == 2]
    montaje.publicar()
    assert _para_empresa(montaje) == [antes[1].id, antes[2].id]


def test_un_requisito_conservado_sin_decision_impide_publicar() -> None:
    montaje, documento = _con_rechazo(SIN_REQUISITOS, RECHAZO)
    antes = _por_pagina(montaje)

    _releer(montaje, documento)

    assert [r.id for r in _requisitos(montaje) if r.en_ultima_extraccion] == [antes[2].id]
    with pytest.raises(PublicacionNoPermitida) as error:
        montaje.publicar()
    assert error.value.condiciones == [CondicionPublicacion.requisitos_pendientes]


def test_si_la_relectura_cambio_el_texto_de_la_pagina_rechazada_deja_de_contar() -> None:
    montaje, documento = _con_rechazo(SIN_REQUISITOS, RECHAZO)
    _sustituir_original(montaje, documento, pliego_sint(2, "SINT Otro texto."))

    _releer(montaje, documento)

    assert montaje.estado(documento).paginas_sin_extraer == (2,)
    assert [r.en_ultima_extraccion for r in _requisitos(montaje)] == [False, False]
    montaje.publicar()


def test_en_una_pagina_no_rechazada_lo_que_ya_no_aparece_sigue_sin_contar() -> None:
    montaje, documento = _con_rechazo(SIN_REQUISITOS, RECHAZO)
    antes = _por_pagina(montaje)

    _releer(montaje, documento)

    despues = _por_pagina(montaje)
    assert (despues[1].id, despues[1].en_ultima_extraccion) == (antes[1].id, False)
    assert despues[2].en_ultima_extraccion


def test_dos_rechazos_seguidos_conservan_los_requisitos_de_la_pagina() -> None:
    montaje, documento = _con_rechazo(_de_pagina(1), RECHAZO, _de_pagina(1), RECHAZO)
    antes = _por_pagina(montaje)

    _releer(montaje, documento)
    _releer(montaje, documento)

    conservado = _por_pagina(montaje)[2]
    assert (conservado.id, conservado.revision_extraccion, conservado.en_ultima_extraccion) == (antes[2].id, 3, True)


def test_lo_que_ya_no_contaba_no_vuelve_porque_se_rechace_su_pagina() -> None:
    montaje, documento = _con_rechazo(_de_pagina(1), SIN_REQUISITOS, _de_pagina(1), RECHAZO)

    _releer(montaje, documento)
    _releer(montaje, documento)

    assert not _por_pagina(montaje)[2].en_ultima_extraccion
