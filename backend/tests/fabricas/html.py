"""Página HTML sintética (`SINT-`) con la forma de la de un proceso de SECOP II (S2-03, ADR-008 §3.13).

No contiene ningún dato real.
"""

# (numeral, texto, sección)
PREGUNTAS_HTML: list[tuple[str, str, str]] = [
    ("1.1", "SINT Acepta las condiciones del pliego de condiciones?", "SINT Requisitos habilitantes"),
    ("1.2", "SINT Adjunta el certificado de existencia y representacion legal?", "SINT Requisitos habilitantes"),
    ("2.1", "SINT Cual es el indice de liquidez del proponente?", "SINT Capacidad financiera"),
    ("3", "SINT Indique la experiencia en contratos similares.", "SINT Experiencia"),
]


def pagina_proceso_sint() -> bytes:
    """Encabezados de sección, preguntas en filas de tabla y en listas, texto suelto, `nav` y `script`."""
    secciones: dict[str, list[tuple[str, str]]] = {}
    for numeral, texto, seccion in PREGUNTAS_HTML:
        secciones.setdefault(seccion, []).append((numeral, texto))
    cuerpo = []
    for n, (seccion, preguntas) in enumerate(secciones.items()):
        cuerpo.append(f"<h2>{seccion}</h2>\n<p>SINT Responda cada pregunta de esta seccion.</p>\n")
        if n % 2:
            elementos = "".join(f"<li>{numeral}. {texto}</li>\n" for numeral, texto in preguntas)
            cuerpo.append(f"<ul>\n{elementos}</ul>\n")
        else:
            filas = "".join(
                f"<tr><td>{numeral}</td><td>{texto}</td><td><input type='text'></td></tr>\n"
                for numeral, texto in preguntas
            )
            cuerpo.append(f"<table>\n{filas}</table>\n")
    return (
        "<!DOCTYPE html>\n<html><head><meta charset='utf-8'><title>SINT proceso</title></head>\n<body>\n"
        "<nav><ul><li>SINT menu</li></ul></nav>\n<h1>SINT Cuestionario del proceso</h1>\n"
        f"{''.join(cuerpo)}<script>var sint = 1;</script>\n</body></html>\n"
    ).encode()
