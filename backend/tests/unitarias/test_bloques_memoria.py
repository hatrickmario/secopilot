"""Bloques en memoria: el resultado de la lectura se escribe en `cerrar`, con la comprobación del token (EBI-66)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from secopilot.dominio.bloques import Bloque, ResultadoLectura, ResumenLectura, TipoBloque
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import DocumentoEmpresa
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.servicios.memoria import (
    AlmacenTrabajosMemoria,
    BloqueRepositorioMemoria,
    DocumentoEmpresaRepositorioMemoria,
    DocumentoRepositorioMemoria,
)
from tests.unitarias.test_almacen_trabajos_memoria import AMBITO_ID, Reloj

EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-0000000000e1"))
DOCUMENTO = UUID("00000000-0000-4000-8000-0000000000d1")


def _bloque(pagina: int, orden: int, documento: UUID = DOCUMENTO) -> Bloque:
    return Bloque(
        uuid4(),
        documento,
        pagina,
        orden,
        TipoBloque.texto,
        f"SINT p{pagina} o{orden}",
        (1.0, 2.0, 3.0, 4.0),
        f"p. {pagina}",
    )


def _resultado(*bloques: Bloque, ocr: tuple[int, ...] = (), paginas: int = 3) -> ResultadoLectura:
    return ResultadoLectura(
        TipoPropietario.administracion,
        OWNER_ADMINISTRACION,
        AMBITO_ID,
        DOCUMENTO,
        ResumenLectura(paginas, ocr),
        bloques,
    )


def _montar() -> tuple[AlmacenTrabajosMemoria, BloqueRepositorioMemoria, Reloj]:
    reloj = Reloj()
    bloques = BloqueRepositorioMemoria()
    return AlmacenTrabajosMemoria(reloj, bloques), bloques, reloj


def _reclamar(almacen: AlmacenTrabajosMemoria) -> tuple[UUID, UUID]:
    almacen.encolar(
        NuevoTrabajo(
            TipoPropietario.administracion, OWNER_ADMINISTRACION, Ambito.licitacion, AMBITO_ID, Etapa.lectura, DOCUMENTO
        )
    )
    trabajo = almacen.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    return trabajo.id, trabajo.token_reclamo


def _listar(bloques: BloqueRepositorioMemoria, **extra: object) -> tuple[list[Bloque], int]:
    parametros: dict[str, object] = {"ambito_id": AMBITO_ID, "owner_id": OWNER_ADMINISTRACION, "limite": 50}
    return bloques.listar(DOCUMENTO, **{**parametros, **extra})  # type: ignore[arg-type]


def test_cerrar_con_su_token_escribe_los_bloques_y_el_resumen() -> None:
    almacen, bloques, _ = _montar()
    trabajo_id, token = _reclamar(almacen)
    escritos = (_bloque(1, 0), _bloque(1, 1), _bloque(3, 0))

    assert (
        almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado(*escritos, ocr=(2,)))
        is Cierre.escrito
    )

    assert _listar(bloques) == (list(escritos), 3)
    resumen = bloques.resumen(DOCUMENTO, ambito_id=AMBITO_ID, owner_id=OWNER_ADMINISTRACION)
    assert resumen == ResumenLectura(3, (2,))
    assert bloques.resumenes(AMBITO_ID, owner_id=OWNER_ADMINISTRACION) == {DOCUMENTO: resumen}


def test_un_worker_vencido_que_cierra_tarde_no_deja_bloques() -> None:
    almacen, bloques, reloj = _montar()
    trabajo_id, lento = _reclamar(almacen)
    reloj.ahora += timedelta(seconds=1000)
    assert almacen.reencolar_vencidos(120, 3) == 1

    assert almacen.cerrar(trabajo_id, lento, EstadoTrabajo.hecho, resultado=_resultado(_bloque(1, 0))) is Cierre.perdido

    assert _listar(bloques) == ([], 0)
    assert bloques.resumen(DOCUMENTO, ambito_id=AMBITO_ID, owner_id=OWNER_ADMINISTRACION) is None
    rapido = almacen.reclamar({Etapa.lectura})
    assert rapido is not None
    assert rapido.token_reclamo is not None
    assert (
        almacen.cerrar(trabajo_id, rapido.token_reclamo, EstadoTrabajo.hecho, resultado=_resultado(_bloque(1, 5)))
        is Cierre.escrito
    )
    assert [b.orden for b in _listar(bloques)[0]] == [5]


def test_un_resultado_nuevo_reemplaza_el_anterior() -> None:
    almacen, bloques, _ = _montar()
    trabajo_id, token = _reclamar(almacen)
    almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado(_bloque(1, 0), _bloque(1, 1)))
    trabajo_id, token = _reclamar_otra_version(almacen)

    almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado(_bloque(2, 0), paginas=2))

    assert [(b.pagina, b.orden) for b in _listar(bloques)[0]] == [(2, 0)]


def _reclamar_otra_version(almacen: AlmacenTrabajosMemoria) -> tuple[UUID, UUID]:
    almacen.encolar(
        NuevoTrabajo(
            TipoPropietario.administracion,
            OWNER_ADMINISTRACION,
            Ambito.licitacion,
            AMBITO_ID,
            Etapa.lectura,
            DOCUMENTO,
            version_ambito=2,
        )
    )
    trabajo = almacen.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    return trabajo.id, trabajo.token_reclamo


def test_un_trabajo_fallido_no_escribe_bloques() -> None:
    almacen, bloques, _ = _montar()
    trabajo_id, token = _reclamar(almacen)

    almacen.cerrar(
        trabajo_id, token, EstadoTrabajo.fallido, "lectura:pdf_ilegible", resultado=_resultado(_bloque(1, 0))
    )

    assert _listar(bloques) == ([], 0)


def test_listar_filtra_por_pagina_pagina_y_propietario() -> None:
    almacen, bloques, _ = _montar()
    trabajo_id, token = _reclamar(almacen)
    todos = [_bloque(p, o) for p in (1, 2) for o in range(3)]
    almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado(*reversed(todos)))

    assert _listar(bloques)[0] == todos  # por página y orden, no por escritura
    assert _listar(bloques, pagina=2) == (todos[3:], 3)
    assert _listar(bloques, limite=2, desplazamiento=1) == (todos[1:3], 6)
    assert _listar(bloques, pagina=9) == ([], 0)
    assert _listar(bloques, owner_id=EMPRESA) == ([], 0)
    assert _listar(bloques, ambito_id=uuid4()) == ([], 0)
    assert bloques.resumen(DOCUMENTO, ambito_id=AMBITO_ID, owner_id=EMPRESA) is None
    assert bloques.resumenes(AMBITO_ID, owner_id=EMPRESA) == {}
    assert bloques.resumenes(uuid4(), owner_id=OWNER_ADMINISTRACION) == {}


def test_sin_resultado_cerrar_no_toca_los_bloques() -> None:
    almacen, bloques, _ = _montar()
    trabajo_id, token = _reclamar(almacen)

    assert almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho) is Cierre.escrito

    assert _listar(bloques) == ([], 0)


def test_si_el_documento_se_retiro_se_cierra_fallido_sin_escribir_nada() -> None:
    almacen, bloques, _ = _montar()
    almacen.documentos = DocumentoRepositorioMemoria()  # vacío: el documento ya no existe
    trabajo_id, token = _reclamar(almacen)

    assert almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado(_bloque(1, 0))) is Cierre.escrito

    trabajo = almacen.obtener(trabajo_id)
    assert trabajo is not None
    assert (trabajo.estado, trabajo.causa_fallo, trabajo.token_reclamo) == (
        EstadoTrabajo.fallido,
        "lectura:documento_retirado",
        None,
    )
    assert _listar(bloques) == ([], 0)
    assert bloques.resumen(DOCUMENTO, ambito_id=AMBITO_ID, owner_id=OWNER_ADMINISTRACION) is None


def _resultado_de_empresa(*bloques: Bloque) -> ResultadoLectura:
    return ResultadoLectura(TipoPropietario.empresa, EMPRESA, EMPRESA, DOCUMENTO, ResumenLectura(3, ()), bloques)


def _reclamar_de_empresa(almacen: AlmacenTrabajosMemoria) -> tuple[UUID, UUID]:
    almacen.encolar(
        NuevoTrabajo(TipoPropietario.empresa, EMPRESA, Ambito.repositorio, EMPRESA, Etapa.lectura, DOCUMENTO)
    )
    trabajo = almacen.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    return trabajo.id, trabajo.token_reclamo


def _montar_empresa(con_documento: bool) -> tuple[AlmacenTrabajosMemoria, BloqueRepositorioMemoria]:
    almacen, bloques, _ = _montar()
    almacen.documentos = DocumentoRepositorioMemoria()  # el documento no es de una licitación
    empresa = DocumentoEmpresaRepositorioMemoria()
    if con_documento:
        empresa.crear(
            DocumentoEmpresa(DOCUMENTO, "SINT-certificado.pdf", "a" * 64, 10, datetime(2026, 12, 16, tzinfo=UTC)),
            owner_id=EMPRESA,
        )
    almacen.documentos_empresa = empresa
    return almacen, bloques


def test_un_documento_de_empresa_que_sigue_en_su_repositorio_no_cuenta_como_retirado() -> None:
    almacen, bloques = _montar_empresa(con_documento=True)
    trabajo_id, token = _reclamar_de_empresa(almacen)

    assert (
        almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado_de_empresa(_bloque(1, 0)))
        is Cierre.escrito
    )

    trabajo = almacen.obtener(trabajo_id)
    assert trabajo is not None
    assert trabajo.estado is EstadoTrabajo.hecho
    assert bloques.listar(DOCUMENTO, ambito_id=EMPRESA, owner_id=EMPRESA, limite=50)[1] == 1


def test_un_documento_de_empresa_retirado_antes_de_cerrar_falla_sin_bloques() -> None:
    almacen, bloques = _montar_empresa(con_documento=False)
    trabajo_id, token = _reclamar_de_empresa(almacen)

    assert (
        almacen.cerrar(trabajo_id, token, EstadoTrabajo.hecho, resultado=_resultado_de_empresa(_bloque(1, 0)))
        is Cierre.escrito
    )

    trabajo = almacen.obtener(trabajo_id)
    assert trabajo is not None
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "lectura:documento_retirado")
    assert bloques.listar(DOCUMENTO, ambito_id=EMPRESA, owner_id=EMPRESA, limite=50) == ([], 0)
