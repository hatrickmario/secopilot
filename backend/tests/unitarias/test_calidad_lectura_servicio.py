"""La calidad por página en la etapa `lectura` y en `lecturas` (change `calidad-lectura`), con almacenes en memoria."""

from types import SimpleNamespace
from uuid import uuid4

from secopilot.dominio.bloques import ResumenLectura
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.persistencia.bloques import LecturaFila, a_resumen
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import listar_documentos
from secopilot.servicios.lectura import calidad_de_pagina
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.unitarias.test_lectura_servicio import _adjuntar, _licitacion


def _bloque(texto: str, tipo: str = "texto") -> SimpleNamespace:
    return SimpleNamespace(texto=texto, tipo=tipo)


def test_la_calidad_de_una_pagina_no_cuenta_las_marcas_de_agua() -> None:
    bloques = [_bloque("el proponente"), _bloque("xz qk", "marca_agua"), _bloque("RUT | NIT", "fila_tabla")]

    assert calidad_de_pagina(bloques) == 1.0  # type: ignore[arg-type]
    assert calidad_de_pagina([_bloque("COPIA", "marca_agua")]) is None  # type: ignore[list-item]
    assert calidad_de_pagina([]) is None


def test_una_marca_de_agua_leida_del_pdf_no_cambia_la_calidad() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    marcado = pliego_sint(1, marca_agua="XZQK-ZZT QRS")
    _adjuntar(contenedor, licitacion_id, ("SINT-marca.pdf", marcado))

    drenar(contenedor)

    (leido,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert leido.lectura is not None
    assert leido.lectura.calidades == (1.0,)


def test_la_lectura_guarda_una_calidad_por_pagina_y_nula_en_la_que_requiere_ocr() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(3, paginas_sin_texto=[2])))

    drenar(contenedor)

    (leido,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert leido.lectura is not None
    assert leido.lectura.calidades == (1.0, None, 1.0)


def test_una_lectura_anterior_a_la_calidad_no_tiene_calidades() -> None:
    fila = LecturaFila(documento_id=uuid4(), paginas=2, paginas_requieren_ocr=[], calidades=None)

    assert a_resumen(fila) == ResumenLectura(2, ())
    assert a_resumen(fila).calidades is None


def test_las_calidades_de_la_fila_vuelven_como_tupla_con_sus_nulos() -> None:
    fila = LecturaFila(documento_id=uuid4(), paginas=2, paginas_requieren_ocr=[2], calidades=[0.25, None])

    assert a_resumen(fila).calidades == (0.25, None)
