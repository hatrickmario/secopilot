## 1. Tareas

- [ ] 1.1 Fábrica: `marca_agua`, `angulo_marca` e `inclinacion_texto` en `pliego_sint`
- [ ] 1.2 `lectores/pdf.py`: detectar los caracteres diagonales, sacarlos de líneas y celdas y devolverlos como
  bloques `marca_agua` al final de la página
- [ ] 1.3 `TipoBloque.marca_agua` en dominio y contrato; regenerar `backend/openapi.json`
- [ ] 1.4 La etapa `extraccion` omite los bloques `marca_agua` en la petición y en la verificación de citas (una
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

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
