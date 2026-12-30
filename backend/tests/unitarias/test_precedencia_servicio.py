"""Bordes de `encolar_pendientes`, de la extracción omitida y de las carreras con el worker (EBI-79)."""

from typing import Any

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.documentos import RolDocumento, Vigencia
from secopilot.dominio.licitaciones import EstadoLicitacion, LicitacionPublicada
from secopilot.dominio.trabajos import EstadoTrabajo, Etapa
from secopilot.ia.modelo import FalloModelo
from secopilot.servicios.documentos import corregir_documento
from secopilot.servicios.precedencia import encolar_pendientes, es_vigente
from secopilot.servicios.publicacion import publicar_licitacion
from secopilot.trabajos import cola
from tests.unitarias.publicar import publicar_en_almacen
from tests.unitarias.test_clasificacion_servicio import PLIEGO, SIN_ROL, _Montaje

ADMIN = OWNER_ADMINISTRACION


def _encolar(montaje: _Montaje) -> int:
    return encolar_pendientes(montaje.contenedor, montaje.licitacion, owner_id=ADMIN)


def _vigencia(montaje: _Montaje, vigencia: Vigencia | None) -> None:
    corregir_documento(
        montaje.contenedor, montaje.licitacion, montaje.documento_id, {"vigencia": vigencia}, owner_id=ADMIN
    )


def _estados(montaje: _Montaje) -> list[EstadoTrabajo]:
    return [t.estado for t in montaje.trabajos(Etapa.extraccion)]


def test_no_encola_sin_lectura_ni_clasificacion_terminadas() -> None:
    montaje = _Montaje()
    assert _encolar(montaje) == 0  # sin leer
    montaje.paso()  # lectura
    assert _encolar(montaje) == 0  # clasificacion pendiente
    assert _estados(montaje) == []


def test_un_sin_clasificar_no_se_encola() -> None:
    montaje = _Montaje([SIN_ROL])
    montaje.drenar()

    assert _encolar(montaje) == 0


def test_encolar_dos_veces_no_duplica_ni_reintenta_una_extraccion_fallida() -> None:
    fallo = FalloModelo("api", prompt_id="extraccion", huella="-")
    montaje = _Montaje([PLIEGO], [fallo])
    montaje.drenar()
    assert _estados(montaje) == [EstadoTrabajo.fallido]

    assert _encolar(montaje) == 0


def test_una_extraccion_fallida_no_se_reencola_aunque_cambie_la_version_del_prompt() -> None:
    fallo = FalloModelo("api", prompt_id="extraccion", huella="-")
    montaje = _Montaje([PLIEGO], [fallo])
    montaje.drenar()
    etapas = montaje.contenedor.etapas
    etapas.registrar(Etapa.extraccion, etapas.funcion(Etapa.extraccion), version_prompt="SINT-v2")

    _vigencia(montaje, Vigencia.vigente)

    assert _estados(montaje) == [EstadoTrabajo.fallido]
    publicada = publicar_licitacion(montaje.contenedor, montaje.licitacion, owner_id=ADMIN)
    assert publicada.estado is EstadoLicitacion.publicada  # un fallo de extracción no impide publicar


def test_en_una_publicada_o_sin_la_etapa_no_encola() -> None:
    sin_etapa = _Montaje(etapas=("lectura",))
    sin_etapa.drenar()
    assert _encolar(sin_etapa) == 0

    montaje = _Montaje(etapas=("lectura", "extraccion"))
    montaje.paso()
    publicar_en_almacen(montaje.contenedor, montaje.licitacion, montaje.reloj())
    assert _encolar(montaje) == 0


def test_sin_la_etapa_extraccion_un_documento_leido_no_impide_publicar() -> None:
    montaje = _Montaje(etapas=("lectura",))
    montaje.drenar()

    publicada = publicar_licitacion(montaje.contenedor, montaje.licitacion, owner_id=ADMIN)

    assert publicada.estado is EstadoLicitacion.publicada


def test_si_se_publica_mientras_encola_devuelve_cero(monkeypatch: Any) -> None:
    montaje = _Montaje(etapas=("lectura",))
    montaje.drenar()
    montaje.contenedor.etapas._activas = None  # ahora la extracción está activa y falta la del documento

    def publicada(*_: Any, **__: Any) -> None:
        raise LicitacionPublicada(montaje.licitacion)

    monkeypatch.setattr("secopilot.servicios.borrador.escribir_en_borrador", publicada)

    assert _encolar(montaje) == 0


def test_si_recupera_la_vigencia_mientras_se_omite_se_vuelve_a_encolar(monkeypatch: Any) -> None:
    montaje = _Montaje(etapas=("lectura", "extraccion"))
    montaje.paso()
    _vigencia(montaje, Vigencia.sustituido)
    etapa = montaje.contenedor.etapas.funcion(Etapa.extraccion)

    def omitir_y_recuperar(contexto: Any, trabajo: Any) -> Any:
        resultado = etapa(contexto, trabajo)
        _vigencia(montaje, None)  # con el trabajo aún en curso no se encola otro
        return resultado

    version = montaje.contenedor.etapas.version_prompt(Etapa.extraccion)
    montaje.contenedor.etapas.registrar(Etapa.extraccion, omitir_y_recuperar, version_prompt=version)

    montaje.paso()

    assert _estados(montaje) == [EstadoTrabajo.pendiente]


def test_una_clasificacion_agotada_de_un_documento_sustituido_no_pide_su_extraccion() -> None:
    montaje = _Montaje()
    montaje.paso()  # lectura
    contenedor = montaje.contenedor
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"intentos_max": 1})
    assert cola.reclamar(contenedor, {Etapa.clasificacion}) is not None
    corregir_documento(
        contenedor,
        montaje.licitacion,
        montaje.documento_id,
        {"rol": RolDocumento.pliego, "vigencia": Vigencia.sustituido},
        owner_id=ADMIN,
    )
    montaje.reloj.ahora = montaje.reloj.ahora.replace(hour=23)

    assert cola.reencolar_vencidos(contenedor) == 1

    assert _estados(montaje) == []
    _vigencia(montaje, None)
    assert _estados(montaje) == [EstadoTrabajo.pendiente]


def test_un_documento_que_ya_no_existe_cuenta_como_vigente() -> None:
    montaje = _Montaje()

    assert es_vigente(montaje.contenedor, montaje.licitacion, montaje.licitacion, owner_id=ADMIN)


def test_el_rol_fijado_mientras_vence_el_latido_pide_la_extraccion(monkeypatch: Any) -> None:
    montaje = _Montaje()
    montaje.paso()  # lectura
    contenedor = montaje.contenedor
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"intentos_max": 1})
    assert cola.reclamar(contenedor, {Etapa.clasificacion}) is not None
    original = contenedor.trabajos.reencolar_vencidos

    def fijar_el_rol_despues(*argumentos: Any) -> int:
        vencidos = original(*argumentos)
        # El `PATCH` se confirmó sin que el cierre viera el rol, y su encolado vio aún la clasificación en curso.
        contenedor.documentos.corregir(
            montaje.documento_id, {"rol": RolDocumento.pliego}, licitacion_id=montaje.licitacion, owner_id=ADMIN
        )
        assert _estados(montaje) == []
        return vencidos

    monkeypatch.setattr(contenedor.trabajos, "reencolar_vencidos", fijar_el_rol_despues)
    montaje.reloj.ahora = montaje.reloj.ahora.replace(hour=23)

    assert cola.reencolar_vencidos(contenedor) == 1

    assert _estados(montaje) == [EstadoTrabajo.pendiente]
