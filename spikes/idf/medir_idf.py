"""Spike S1-11b · ¿Cambia el IDF compartido de Qdrant las evidencias que ve el modelo? (opción A del PR #76).

Qdrant calcula el IDF de la rama léxica (`modifier: idf`) sobre toda la colección, también cuando la consulta filtra por
`owner_id` y `documento_id`. Con muchas empresas en la misma colección, el peso de cada palabra de un requisito depende
de lo que cargaron las demás. Este spike mide el efecto con datos sintéticos: empresas `SINT-` con la evidencia
sembrada en páginas conocidas, la misma empresa objetivo en una colección sola y en colecciones compartidas.

Métricas por escenario, sobre los requisitos sembrados de la empresa objetivo:
- recall@20: parte de las páginas que responden al requisito que están entre los 20 candidatos de `fusionar`;
- recall@6 sin reordenar: lo mismo entre los 6 primeros de la fusión, la parte que más depende del IDF;
- recall@6: lo mismo entre los 6 que ve el modelo, después del reordenador;
- iguales@6: parte de los 6 fragmentos que ve el modelo que son los mismos que en la colección sola.

Uso (desde `backend/`):
    uv run python ../spikes/idf/medir_idf.py                       # Qdrant en memoria y modelos deterministas
    uv run --extra modelos python ../spikes/idf/medir_idf.py --modelos reales --qdrant-url http://localhost:6333

Con `--qdrant-url` crea colecciones `sint_idf_<escenario>` y las borra al terminar; no toca la del producto.
El código del producto nunca importa este archivo.
"""

import argparse
import random
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid5

from qdrant_client import QdrantClient

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import Fragmento
from secopilot.dominio.recuperacion import CANDIDATOS_POR_RAMA, FRAGMENTOS_AL_MODELO, FragmentoRecuperado, fusionar
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.ia.embebedor import EmbebedorDeterminista
from secopilot.ia.reordenador import Reordenador, ReordenadorDeterminista
from secopilot.persistencia.indice import IndiceFragmentosQdrant

ESPACIO = UUID("5b1d0c3e-7a8f-4b2c-9d1e-0f2a3b4c5d6e")
SALIDA = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "idf-compartido.md"

SECTORES = {
    "software": [
        "desarrollo de software a la medida",
        "mantenimiento y soporte de sistemas de información",
        "implementación de una plataforma tecnológica de gestión documental",
        "consultoría en tecnologías de la información y las comunicaciones",
        "licenciamiento y soporte de aplicaciones de software",
    ],
    "construccion": [
        "construcción y pavimentación de vías urbanas",
        "obra civil para la adecuación de sedes administrativas",
        "mejoramiento de la infraestructura vial rural",
        "interventoría técnica de obras de infraestructura",
    ],
    "salud": [
        "prestación de servicios de salud de baja complejidad",
        "suministro de medicamentos y dispositivos médicos",
        "atención prehospitalaria y traslado asistencial",
    ],
    "aseo": [
        "servicio integral de aseo y cafetería",
        "suministro de insumos de aseo y limpieza",
        "mantenimiento de zonas verdes y jardinería",
    ],
    "vigilancia": [
        "servicio de vigilancia y seguridad privada con medios humanos",
        "monitoreo de alarmas y circuito cerrado de televisión",
    ],
}
OBJETIVO = "SINT-A"


@dataclass(frozen=True)
class Pagina:
    """Una página de un documento sintético: sus párrafos, cada uno un fragmento."""

    documento: str
    numero: int
    parrafos: tuple[str, ...]


@dataclass(frozen=True)
class Requisito:
    """Un requisito del pliego y las páginas `(documento, página)` de la empresa objetivo que lo responden."""

    clave: str
    texto: str
    respuestas: frozenset[tuple[str, int]]


def _valor(rng: random.Random) -> str:
    return f"${rng.randint(80, 4_000):,}.{rng.randint(100, 999)}.000".replace(",", ".")


def _existencia(empresa: str, objetos: Sequence[str], rng: random.Random) -> list[list[str]]:
    gerente = rng.choice(["SINT Laura Gómez", "SINT Andrés Ruiz", "SINT Marta Díaz", "SINT Jorge Peña"])
    limite = "sin límite de cuantía" if empresa == OBJETIVO else f"hasta por {rng.randint(100, 800)} SMMLV"
    return [
        [
            f"Cámara de Comercio de SINT Bogotá. Certificado de existencia y representación legal de {empresa} S.A.S.",
            f"Fecha de expedición: {rng.randint(1, 28)} de noviembre de 2026. Matrícula mercantil {rng.randint(10**6, 10**7)}.",
            f"Constitución: por documento privado del {rng.randint(1, 28)} de marzo de {rng.randint(1995, 2018)}.",
        ],
        [
            "Objeto social: la sociedad tendrá como objeto principal " + ", ".join(objetos) + ".",
            "Podrá además celebrar todo acto o contrato relacionado con su objeto social.",
            f"Duración de la sociedad: indefinida. Domicilio principal: SINT Bogotá D.C. Capital autorizado {_valor(rng)}.",
        ],
        [
            f"Representación legal: la sociedad tendrá un gerente, cargo que ocupa {gerente}.",
            f"Facultades del representante legal: celebrar y ejecutar contratos {limite}.",
            "Limitaciones: requiere autorización de la junta de socios para enajenar activos fijos.",
        ],
    ]


def _experiencia(empresa: str, objeto: str, n: int, rng: random.Random) -> list[list[str]]:
    entidad = rng.choice(["SINT Alcaldía de Prueba", "SINT Gobernación Ficticia", "SINT Hospital Sintético"])
    return [
        [
            f"{entidad} certifica que {empresa} S.A.S. ejecutó el contrato No. SINT-C-{n:03d}-{rng.randint(2015, 2025)}.",
            f"Objeto del contrato: {objeto}. Valor ejecutado: {_valor(rng)} equivalentes a {rng.randint(150, 2500)} SMMLV.",
            f"Plazo de ejecución: {rng.randint(3, 24)} meses, con fecha de terminación el {rng.randint(1, 28)} de junio.",
        ],
        [
            "El contratista cumplió a satisfacción las obligaciones del contrato y no tuvo sanciones ni multas.",
            "Para la suscripción presentó certificado de existencia y representación legal vigente y póliza de cumplimiento.",
            f"Se expide a solicitud del interesado. Supervisor del contrato: SINT {rng.choice(['Ana', 'Luis', 'Rosa'])}.",
        ],
    ]


def _financieros(empresa: str, rng: random.Random, liquidez: float) -> list[list[str]]:
    return [
        [
            f"Estados financieros de {empresa} S.A.S. a 31 de diciembre de 2025, certificados por el contador público.",
            f"Activo corriente {_valor(rng)}; activo total {_valor(rng)}. Pasivo corriente {_valor(rng)}.",
        ],
        [
            f"Indicadores financieros: índice de liquidez {liquidez:.2f}; nivel de endeudamiento {rng.uniform(0.2, 0.7):.2f}.",
            f"Razón de cobertura de intereses {rng.uniform(1, 30):.1f}; rentabilidad del patrimonio {rng.uniform(0.01, 0.3):.2f}.",
        ],
        [
            f"Patrimonio líquido a 31 de diciembre de 2025: {_valor(rng)}. Capital social pagado {_valor(rng)}.",
            "Dictamen del revisor fiscal: los estados financieros presentan razonablemente la situación financiera.",
        ],
    ]


def _rup(empresa: str, sector: str, rng: random.Random) -> list[list[str]]:
    codigos = {"software": "81111500 81112200 43231500", "construccion": "72141100 72101500", "salud": "85101500"}
    return [
        [
            f"Registro único de proponentes de {empresa} S.A.S. Inscripción vigente y en firme desde {rng.randint(2010, 2024)}.",
            f"Clasificación en el clasificador de bienes y servicios UNSPSC: {codigos.get(sector, '76111500 92101501')}.",
        ],
        [
            "Capacidad financiera reportada: índice de liquidez y patrimonio según estados financieros de 2025.",
            f"Capacidad organizacional: rentabilidad del activo {rng.uniform(0.01, 0.2):.2f}.",
        ],
        [
            f"Experiencia acreditada: {rng.randint(3, 25)} contratos inscritos en el registro y clasificados.",
            "Multas y sanciones: el registro no reporta multas ni sanciones en los últimos cinco años.",
        ],
    ]


PROFESIONES = {
    "software": ["ingeniero de sistemas", "ingeniera de software", "ingeniero electrónico"],
    "construccion": ["ingeniero civil", "arquitecta"],
}
OTRAS_PROFESIONES = ["administrador de empresas", "contadora pública", "abogado", "profesional en salud ocupacional"]
# Contratos de SINT-A que no responden al requisito de experiencia (no son de software ni de sistemas de información).
OTROS_CONTRATOS = [
    "suministro de equipos de cómputo y periféricos",
    "capacitación en ofimática a servidores públicos",
    "suministro de papelería y elementos de oficina",
    "arrendamiento de vehículos para transporte de personal",
    "organización logística de eventos institucionales",
    "digitalización y custodia de archivos físicos",
    "consultoría en gestión administrativa y de procesos",
]


def _hoja_de_vida(empresa: str, profesion: str, n: int, rng: random.Random) -> list[str]:
    return [
        f"Hoja de vida del personal propuesto por {empresa}: SINT persona {n}, {profesion}, con tarjeta profesional vigente.",
        f"Experiencia específica de {rng.randint(1, 12)} años como director de proyecto o coordinador en el sector.",
        "Formación: especialización en gerencia de proyectos. Disponibilidad de tiempo completo para el contrato.",
    ]


def _poliza(empresa: str, rng: random.Random) -> list[list[str]]:
    return [
        [
            f"Póliza de seguro de cumplimiento a favor de entidades estatales. Tomador: {empresa} S.A.S.",
            f"Amparo de seriedad de la oferta por el 10% del presupuesto oficial, valor asegurado {_valor(rng)}.",
        ],
        [
            f"Vigencia desde el {rng.randint(1, 28)} de noviembre de 2026 por noventa días. Aseguradora SINT Seguros S.A.",
            "Condiciones generales de la póliza: la aseguradora pagará el siniestro con la declaratoria de incumplimiento.",
        ],
    ]


def _iso(empresa: str) -> list[list[str]]:
    return [
        [
            f"SINT Certificadora otorga a {empresa} S.A.S. la certificación del sistema de gestión de la calidad.",
            "Norma ISO 9001:2015, vigente hasta diciembre de 2028, para el alcance de su objeto social.",
        ]
    ]


def empresa(nombre: str, sector: str, rng: random.Random, *, grande: bool = False) -> list[Pagina]:
    """Los documentos de una empresa: existencia, experiencia, financieros, RUP, hojas de vida, póliza y a veces ISO.

    `SINT-A` tiene sembradas las respuestas de `requisitos()`; `grande` le añade contratos y hojas de vida que no las
    responden (unas 100 páginas en vez de 23).
    """
    objetos = SECTORES[sector]
    documentos: dict[str, list[list[str]]] = {f"{nombre}-existencia": _existencia(nombre, objetos[:3], rng)}
    if nombre == OBJETIVO:
        otros = 30 if grande else 2
        contratos = [objetos[0], objetos[1], *(OTROS_CONTRATOS[n % len(OTROS_CONTRATOS)] for n in range(otros))]
        profesiones = PROFESIONES["software"] + [OTRAS_PROFESIONES[n % 4] for n in range(15 if grande else 0)]
    else:
        contratos = [rng.choice(objetos) for _ in range(rng.randint(2, 8))]
        disponibles = PROFESIONES.get(sector, OTRAS_PROFESIONES)
        profesiones = [rng.choice(disponibles) for _ in range(rng.randint(1, 6))]
    for n, objeto in enumerate(contratos, start=1):
        documentos[f"{nombre}-experiencia-{n}"] = _experiencia(nombre, objeto, n, rng)
    liquidez = 2.35 if nombre == OBJETIVO else rng.uniform(0.6, 4.0)
    documentos[f"{nombre}-financieros"] = _financieros(nombre, rng, liquidez)
    documentos[f"{nombre}-rup"] = _rup(nombre, sector, rng)
    documentos[f"{nombre}-hojas-de-vida"] = [
        _hoja_de_vida(nombre, profesion, n, rng) for n, profesion in enumerate(profesiones, start=1)
    ]
    documentos[f"{nombre}-poliza"] = _poliza(nombre, rng)
    if nombre == OBJETIVO or rng.random() < 0.5:
        documentos[f"{nombre}-iso"] = _iso(nombre)
    return [
        Pagina(documento, numero, tuple(parrafos))
        for documento, paginas in documentos.items()
        for numero, parrafos in enumerate(paginas, start=1)
    ]


def requisitos() -> list[Requisito]:
    """Los requisitos del pliego sintético y las páginas de `SINT-A` que los responden (las sembradas)."""
    a = OBJETIVO

    def r(clave: str, texto: str, *paginas: tuple[str, int]) -> Requisito:
        return Requisito(clave, texto, frozenset((f"{a}-{d}", p) for d, p in paginas))

    return [
        r(
            "existencia",
            "Certificado de existencia y representación legal expedido por la Cámara de Comercio con "
            "fecha de expedición no mayor a 30 días",
            ("existencia", 1),
        ),
        r("objeto-social", "El objeto social del proponente debe incluir el desarrollo de software", ("existencia", 2)),
        r(
            "facultades",
            "El representante legal debe estar facultado para contratar sin límite de cuantía",
            ("existencia", 3),
        ),
        r(
            "experiencia",
            "Experiencia en al menos dos contratos cuyo objeto sea desarrollo de software o "
            "mantenimiento de sistemas de información, con valor superior a 500 SMMLV",
            ("experiencia-1", 1),
            ("experiencia-2", 1),
        ),
        r("liquidez", "Índice de liquidez mayor o igual a 1,5", ("financieros", 2)),
        r("patrimonio", "Patrimonio líquido mayor o igual al 50% del presupuesto oficial", ("financieros", 3)),
        r("rup", "Inscripción en el registro único de proponentes con clasificación UNSPSC 81111500", ("rup", 1)),
        r("iso", "Certificación ISO 9001 vigente del sistema de gestión de la calidad", ("iso", 1)),
        r(
            "director",
            "Director de proyecto ingeniero de sistemas con tarjeta profesional y mínimo 5 años de "
            "experiencia específica",
            ("hojas-de-vida", 1),
            ("hojas-de-vida", 2),
            ("hojas-de-vida", 3),
        ),
        r("poliza", "Garantía de seriedad de la oferta por el 10% del presupuesto oficial", ("poliza", 1)),
        # Parafraseados: comparten pocas palabras con la respuesta, así la rama léxica y su IDF pesan más.
        r(
            "p-capacidad-juridica",
            "Acreditar la capacidad jurídica con el documento del registro mercantil vigente",
            ("existencia", 1),
        ),
        r(
            "p-sin-tope",
            "Quien firma la oferta no puede tener restricciones de monto para obligar a la sociedad",
            ("existencia", 3),
        ),
        r(
            "p-liquidez",
            "Activo corriente dividido por pasivo corriente igual o superior a uno coma cinco",
            ("financieros", 2),
        ),
        r("p-calidad", "Contar con un sistema de calidad certificado por un organismo acreditado", ("iso", 1)),
    ]


def _owner(nombre: str) -> OwnerId:
    return OwnerId(uuid5(ESPACIO, f"owner:{nombre}"))


def _doc(documento: str) -> UUID:
    return uuid5(ESPACIO, f"doc:{documento}")


def fragmentos(nombre: str, paginas: Sequence[Pagina]) -> list[Fragmento]:
    """Un fragmento por párrafo, como los hijos cortos del troceado."""
    owner = _owner(nombre)
    return [
        Fragmento(
            id=uuid5(_doc(p.documento), f"{owner}:{p.numero}:{orden}"),
            tipo_propietario=TipoPropietario.empresa,
            owner_id=owner,
            documento_id=_doc(p.documento),
            pagina=p.numero,
            orden=orden,
            texto=texto,
        )
        for p in paginas
        for orden, texto in enumerate(p.parrafos)
    ]


@dataclass(frozen=True)
class Escenario:
    """Qué otras empresas comparten la colección con `SINT-A`."""

    nombre: str
    descripcion: str
    otras: dict[str, str]  # empresa -> sector


def escenarios(rng: random.Random) -> list[Escenario]:
    """La colección sola y tres compartidas; las otras empresas salen de `rng`."""
    mixtos = [s for s in SECTORES if s != "software"]
    return [
        Escenario("sola", "solo SINT-A en la colección", {}),
        Escenario(
            "mixta-20",
            "SINT-A y 20 empresas de otros sectores",
            {f"SINT-M{n:02d}": rng.choice(mixtos) for n in range(20)},
        ),
        Escenario(
            "software-20",
            "SINT-A y 20 empresas de software (el peor caso para el IDF)",
            {f"SINT-S{n:02d}": "software" for n in range(20)},
        ),
        Escenario(
            "mixta-100",
            "SINT-A y 100 empresas de todos los sectores",
            {f"SINT-G{n:03d}": rng.choice(list(SECTORES)) for n in range(100)},
        ),
    ]


@dataclass(frozen=True)
class Medida:
    """Lo medido en un escenario, en media sobre los requisitos sembrados."""

    recall_20: float
    recall_6_fusion: float
    recall_6: float
    al_modelo: dict[str, list[FragmentoRecuperado]]
    fragmentos: int
    por_requisito: dict[str, float]  # recall@6 al modelo de cada requisito


def objetivo(grande: bool) -> list[Pagina]:
    """Las páginas de `SINT-A`, iguales en todos los escenarios."""
    return empresa(OBJETIVO, "software", random.Random("objetivo"), grande=grande)  # noqa: S311 - datos, no claves


def medir(
    cliente: QdrantClient,
    coleccion: str,
    escenario: Escenario,
    vectorizador: object,
    reordenador: Reordenador,
    *,
    grande: bool,
) -> Medida:
    """Indexa el escenario en `coleccion` y busca cada requisito en los documentos de `SINT-A`."""
    semilla = random.Random(f"empresas:{escenario.nombre}")  # noqa: S311 - datos sintéticos, no claves
    objetivo_ = objetivo(grande)
    indice = IndiceFragmentosQdrant(cliente, coleccion, vectorizador)  # type: ignore[arg-type]
    total = 0
    for nombre, paginas in [(OBJETIVO, objetivo_), *((n, empresa(n, s, semilla)) for n, s in escenario.otras.items())]:
        propios = fragmentos(nombre, paginas)
        indice.indexar(propios, owner_id=_owner(nombre))
        total += len(propios)
    doc_ids = sorted({_doc(p.documento) for p in objetivo_}, key=str)
    nombres = {_doc(p.documento): p.documento for p in objetivo_}
    recall_20: list[float] = []
    recall_6_fusion: list[float] = []
    recall_6: list[float] = []
    al_modelo: dict[str, list[FragmentoRecuperado]] = {}
    for requisito in requisitos():
        candidatos = fusionar(
            indice.buscar(requisito.texto, owner_id=_owner(OBJETIVO), doc_ids=doc_ids, limite=CANDIDATOS_POR_RAMA),
            doc_ids,
        )
        vistos = reordenador.reordenar(requisito.texto, candidatos)[:FRAGMENTOS_AL_MODELO]
        for destino, lista in (
            (recall_20, candidatos),
            (recall_6_fusion, candidatos[:FRAGMENTOS_AL_MODELO]),
            (recall_6, vistos),
        ):
            halladas = {(nombres[f.documento_id], f.pagina) for f in lista}
            destino.append(len(requisito.respuestas & halladas) / len(requisito.respuestas))
        al_modelo[requisito.clave] = vistos

    def media(valores: list[float]) -> float:
        return sum(valores) / len(valores)

    por_requisito = dict(zip(al_modelo, recall_6, strict=True))
    return Medida(media(recall_20), media(recall_6_fusion), media(recall_6), al_modelo, total, por_requisito)


def _iguales(a: Sequence[FragmentoRecuperado], b: Sequence[FragmentoRecuperado]) -> float:
    return len(set(a) & set(b)) / max(len(a), 1)


def informe(medidas: dict[tuple[bool, str], tuple[Escenario, Medida]], modelos: str, segundos: float) -> str:
    """El informe en Markdown: una fila por tamaño de `SINT-A` y escenario, y qué requisitos cambian."""
    lineas = [
        "# Spike S1-11b · IDF compartido de Qdrant (opción A del PR #76)",
        "",
        f"Generado por `spikes/idf/medir_idf.py` con modelos {modelos} en {segundos:.0f} s. Datos sintéticos `SINT-`: "
        f"{len(requisitos())} requisitos con sus respuestas sembradas en {OBJETIVO}, que vincula todos sus documentos "
        "a cada requisito (como la rutina S1-11b-valoracion).",
        "",
        f"| {OBJETIVO} | Escenario | Fragmentos en la colección | recall@20 (fusión) | recall@6 (fusión, sin reordenar) "
        "| recall@6 (al modelo) | iguales@6 frente a «sola» |",
        "|---|---|---|---|---|---|---|",
    ]
    cambios = []
    for grande in (False, True):
        paginas = objetivo(grande)
        tamano = f"{len({p.documento for p in paginas})} documentos, {len(paginas)} páginas"
        base = medidas[(grande, "sola")][1]
        for (es_grande, nombre), (escenario, medida) in medidas.items():
            if es_grande != grande:
                continue
            claves = list(base.al_modelo)
            iguales = sum(_iguales(medida.al_modelo[k], base.al_modelo[k]) for k in claves) / len(claves)
            lineas.append(
                f"| {tamano} | {nombre}: {escenario.descripcion} | {medida.fragmentos} | {medida.recall_20:.2f} | "
                f"{medida.recall_6_fusion:.2f} | {medida.recall_6:.2f} | {iguales:.2f} |"
            )
            if nombre != "sola":
                cambian = [k for k in claves if set(medida.al_modelo[k]) != set(base.al_modelo[k])]
                recall = [
                    f"{k} {base.por_requisito[k]:.2f} → {medida.por_requisito[k]:.2f}"
                    for k in claves
                    if medida.por_requisito[k] != base.por_requisito[k]
                ]
                cambios.append(
                    f"- {tamano}, {nombre}: cambian {', '.join(cambian) or 'ninguno'}; "
                    f"recall@6 al modelo distinto en {'; '.join(recall) or 'ninguno'}"
                )
    lineas += [
        "",
        "Requisitos cuyos 6 fragmentos al modelo cambian frente a «sola», y los que cambian de recall:",
        "",
        *cambios,
    ]
    return "\n".join(lineas) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Mide todos los escenarios y escribe el informe en `--salida`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--modelos", choices=["deterministas", "reales"], default="deterministas")
    parser.add_argument("--qdrant-url", default=None, help="sin ella, Qdrant en memoria (qdrant-client local)")
    parser.add_argument("--salida", type=Path, default=SALIDA)
    args = parser.parse_args(argv)

    if args.modelos == "reales":
        from secopilot.ia.embebedor import EmbebedorBgeM3
        from secopilot.ia.reordenador import ReordenadorBge

        vectorizador: object = EmbebedorBgeM3()
        reordenador: Reordenador = ReordenadorBge()
    else:
        vectorizador, reordenador = EmbebedorDeterminista(), ReordenadorDeterminista()

    inicio = time.monotonic()
    medidas: dict[tuple[bool, str], tuple[Escenario, Medida]] = {}
    for grande in (False, True):
        for escenario in escenarios(random.Random("escenarios")):  # noqa: S311 - datos sintéticos
            if args.qdrant_url:
                cliente = QdrantClient(url=args.qdrant_url, check_compatibility=False)
            else:
                cliente = QdrantClient(":memory:")
            coleccion = f"sint_idf_{escenario.nombre.replace('-', '_')}{'_grande' if grande else ''}"
            try:
                medida = medir(cliente, coleccion, escenario, vectorizador, reordenador, grande=grande)
            finally:
                if cliente.collection_exists(coleccion):
                    cliente.delete_collection(coleccion)
                cliente.close()
            medidas[(grande, escenario.nombre)] = (escenario, medida)
            sys.stdout.write(f"{'grande' if grande else 'pequeña'} / {escenario.nombre}: hecho\n")
    texto = informe(medidas, args.modelos, time.monotonic() - inicio)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(texto, encoding="utf-8")
    sys.stdout.write(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
