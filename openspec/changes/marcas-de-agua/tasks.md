## 1. Tareas

- [x] 1.1 Fábrica: `marca_agua`, `angulo_marca` e `inclinacion_texto` en `pliego_sint`
- [x] 1.2 `lectores/pdf.py`: detectar los caracteres diagonales, sacarlos de líneas y celdas y devolverlos como
  bloques `marca_agua` al final de la página
- [x] 1.3 `TipoBloque.marca_agua` en dominio y contrato; regenerar `backend/openapi.json`
- [x] 1.4 La etapa `extraccion` omite los bloques `marca_agua` en la petición y en la verificación de citas (una
  página solo con marcas no se envía); la etapa `indexacion` no los indexa
- [ ] 1.5 PR con `## Evaluación local`: `S1-06-extraccion` sin regresión frente al 16-dic

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_marcas_de_agua.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario`. Los PDF salen de `pliego_sint`; la lectura se dispara adjuntando y drenando la cola, y la
extracción usa `ClienteSimulado`.

- `marcas-de-agua:marca-sobre-texto`
- `marcas-de-agua:marca-sobre-una-tabla`
- `marcas-de-agua:marca-a-otros-angulos`
- `marcas-de-agua:pagina-sin-texto-en-diagonal`
- `marcas-de-agua:texto-apenas-inclinado`
- `marcas-de-agua:extraccion-de-una-pagina-con-marca`

El tester genera en su commit de rojo, desde `master`, la instantánea
`backend/tests/aceptacion/instantaneas/marcas-de-agua-sin-diagonal.json` que usa `pagina-sin-texto-en-diagonal`.

Unitarias (dev): tabla de ángulos frontera (14 no, 15 sí, 45 sí, 75 sí, 76 no, 90 no, 135 sí) para la clasificación
de diagonal; indexación sin bloques `marca_agua`.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/dominio/bloques.py`
- `backend/src/secopilot/contrato/documentos.py`
- `backend/src/secopilot/servicios/extraccion.py`
- `backend/src/secopilot/servicios/indexacion.py`
- `backend/openapi.json`
- `backend/tests/fabricas/pdf.py`

## Contracts changed

- `TipoBloque`: valor `marca_agua`

## Desviaciones

- Una página cuyo único texto es la marca (por ejemplo, un escaneo con marca nativa) sigue en
  `paginas_requieren_ocr` y conserva sus bloques `marca_agua`: la marca no cuenta como texto de la página. La descripción
  de ese campo en el contrato cambia en consecuencia.
- Además de `TipoBloque`, cambian descripciones en `openapi.json` (bloque, `orden` y `paginas_requieren_ocr`). La de la
  ruta de bloques (`api/documentos.py`, fuera del Contact set) no se toca y sigue diciendo que una página sin texto no
  tiene bloques.
