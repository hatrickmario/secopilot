# Design: interfaz-empresa

## Context

Parte del proyecto, el cliente de la API, la sesión y `AvisoIA` que deja S1-13a (`interfaz-administracion`). Usa
las rutas de `abrir-postulacion`, `confirmar-analisis` y `valorar-requisitos`. Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- Rutas de la aplicación: `/catalogo`, `/postulaciones/:id`, `/postulaciones/:id/resultado`.
- Tras confirmar, la pantalla consulta `GET …/avance` cada 2 s hasta que termina y luego muestra
  `GET …/resultados`.
- Los requisitos sin valoración se muestran con la etiqueta de API de «Sin evidencia».

## Decisions

- **Trazabilidad**, como en S1-13a: aceptación en Vitest con el id del escenario al principio del nombre del caso,
  leída por `trace` desde el JUnit de `make frontend-test`.
- **Verificación G3**, como pide el issue: `backend/tests/e2e/test_flujo_empresa.py` recorre el mismo flujo contra
  la API y el worker con `ClienteReproductor` y la grabación de S1-11b. La lanza un ingeniero o la CI con `make e2e`.
- El flujo con navegador (Playwright) se añade a `frontend/e2e/` para `make e2e-navegador`, fuera de la CI (P5).

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **G3.** `test_flujo_empresa.py` es la única G3 de la postulación, porque `valorar-requisitos` ya no tiene e2e.
   Usa el `conftest.py` de e2e de S1-13a y las grabaciones de S1-06, S1-07 y S1-11b, con
   `SECOPILOT_CLIENTE_MODELO=reproducir`.
2. **Endpoints de la carga.**
   - Se usa `POST /postulaciones/{p}/requisitos/{r}/evidencias` (S1-10), que guarda el archivo en el repositorio y lo vincula en un
     paso.
   - La pantalla, o la prueba, consulta `GET /repositorio/documentos` cada 2 s hasta que los dos documentos están
     `procesado`. Mientras tanto, «Confirmar» está deshabilitado.
3. **Estados.** La interfaz muestra la etiqueta del PRD §5.2 a partir del nombre de la API:
   - `cumple` → «Cumple»;
   - `no_cumple` → «No cumple»;
   - `insuficiente` → «Insuficiente»;
   - `sin_evidencia` → «Sin evidencia»;
   - `incierto` → «Incierto»;
   - `no_analizado` → «No analizado»;
   - `null` → «En análisis».

   Esto corrige la frase «con la etiqueta de API».
4. **Fin del sondeo.** Termina cuando `etapa_en_curso` es `null`. Los fallidos se muestran con su causa junto al
   requisito.
5. **Tras iniciar sesión.** Lo fija `interfaz-administracion` (respuesta 7).
6. **Linear.** EBI-134 queda bloqueada también por EBI-132.
