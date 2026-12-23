## 1. Tareas

- [x] 1.1 `dominio/calidad.py` con la tabla de casos del `design.md` (100 % de ramas)
- [x] 1.2 `calidad_lectura_umbral: 0.80` en `prompts/umbrales.yaml` y en `Umbrales`
- [x] 1.3 La etapa `lectura` calcula la calidad por página en los dos orígenes; migración de la columna en `lecturas`
- [x] 1.4 `Documento.calidad`, `calidades` y `paginas_lectura_deficiente`; `Requisito.lectura_deficiente` (migración
  en `requisitos`); regenerar `backend/openapi.json`
- [x] 1.5 Extracción: marcar `lectura_deficiente`; validación: no llamar al modelo y dejar `pendiente_revision` con
  motivo `lectura_deficiente`
- [x] 1.6 Fábrica `paginas_degradadas` y `TEXTO_CALIDAD_MEDIA` en `backend/tests/fabricas/pdf.py`
- [x] 1.7 Rutina `S2-04c-calidad` en `harness/comprobaciones_locales.py`: espera al final de la `lectura` (no a la
  extracción) y da la calidad por página (mínimo, mediana y páginas bajo el umbral) del pliego definitivo y, desde
  S2-04, de `FIJACION DE INDICADORES.pdf` de CO1.NTC.10633812; solo valores agregados
- [ ] 1.8 PR con `## Evaluación local`: fila `S2-04c-calidad` y `S1-06-extraccion` sin regresión

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_calidad_lectura.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario` (las dos de herencia, además, `fr("FR-30")`). La lectura se dispara adjuntando y drenando la
cola; la extracción y la validación usan `ClienteSimulado`.

- `calidad-lectura:pagina-nativa-limpia`
- `calidad-lectura:pagina-degradada`
- `calidad-lectura:pagina-que-requiere-ocr`
- `calidad-lectura:mismo-resultado-en-el-repositorio-de-la-empresa`
- `calidad-lectura:cambiar-el-umbral`
- `calidad-lectura:propuesta-de-una-pagina-deficiente`
- `calidad-lectura:propuesta-de-una-pagina-limpia`

Unitarias (dev): la tabla de casos de `calidad_unidad`; `calidad_documento` con `None`; propiedad (hypothesis): la
calidad está siempre entre 0 y 1.

Integración (G2, dev): la calidad se guarda y se lee en MariaDB. Comprobación local (ingeniero): fila
`S2-04c-calidad`.

## Contact set

- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/ia/umbrales.py`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/pdf.py`
- `prompts/umbrales.yaml`
- `backend/tests/integracion/**`

## Contracts changed

- `Documento`: campos `calidad`, `calidades` y `paginas_lectura_deficiente`
- `CalidadPagina` (nuevo)
- `Requisito`: campo `lectura_deficiente`; `motivo_revision` admite `lectura_deficiente`

## Desviaciones

- A una empresa, `Requisito.lectura_deficiente` le llega como `false` (mantiene el tipo `bool`) y `motivo_revision`,
  como `null`. El design solo dice que se oculta.
- Antes de contar, el texto se normaliza a NFC y las ligaduras de fuente (U+FB00 a U+FB06) se separan en sus letras,
  para que una tilde combinada o una `fi` ligada no cuenten como ilegibles.
- `docs/adr/ADR-008-backend-api.md` (rutas de §3.5 y umbrales de §3.12) documenta los campos y el umbral nuevos; no está en el Contact set
  (S2-plan §4.11).
- `dominio/calidad.py` añade `paginas_deficientes(calidades, umbral)`, que usan el contrato y la extracción.
- `Documento.desde_dominio` exige `umbral_calidad` por nombre; cambian sus llamadas en `api/` (`documentos`,
  `repositorio` y `postulaciones`), que no están en el Contact set.
- `Documento.calidades` se guarda en la columna `lecturas.calidades` y la marca del requisito en
  `requisitos.lectura_deficiente` (migración `0018`).
- La rutina `S2-04c-calidad` procesa desde ya los dos archivos de su fila: antes de S2-04 las páginas escaneadas de
  `FIJACION DE INDICADORES.pdf` salen sin calidad.
