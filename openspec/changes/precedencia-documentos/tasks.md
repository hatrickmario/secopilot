## 1. Tareas

- [x] 1.1 `calcular_vigencia`, `codigos_en_texto` y `avisos` en `dominio/precedencia.py` (100 % de ramas)
- [x] 1.2 Migración de `documentos.codigos_aviso`; los códigos se calculan en la etapa `lectura` y viajan en
  `ResultadoLectura`
- [x] 1.3 `servicios.precedencia`: `cargar_reglas`, `vigencias` y `encolar_pendientes`; la cola encola la
  `extraccion` de un documento de licitación a través de `encolar_pendientes`, y la etapa comprueba la vigencia al
  empezar (`ExtraccionOmitida`: `cerrar` borra el trabajo y emite `secopilot.extraccion_omitida`)
- [x] 1.4 `Documento.vigencia` calculada, `Requisito.documento_vigente`, filtro `solo_vigentes`, `confirmar-pendientes`,
  condiciones de publicación y catálogo con solo los vigentes
- [x] 1.5 `Licitacion.avisos`; regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_precedencia_documentos.py`, con `@pytest.mark.fr("FR-06")` (y `FR-01`
en la de publicar) y `@pytest.mark.scenario`. Sin modelo ni OCR: la clasificación se siembra con `PATCH …/documentos/{d}`
(S2-05) o en el almacén, y los bloques con la fábrica `carpeta_proceso_sint()`. La extracción, cuando hace falta, usa
`ClienteSimulado`.

- `precedencia-documentos:proyecto-sustituido-por-su-definitivo`
- `precedencia-documentos:proyecto-sin-definitivo`
- `precedencia-documentos:varias-versiones-de-un-mismo-rol`
- `precedencia-documentos:vigencia-fijada-por-administracion`
- `precedencia-documentos:adenda-vigente`
- `precedencia-documentos:resultado-independiente-del-orden`
- `precedencia-documentos:documento-sustituido-con-propuestas`
- `precedencia-documentos:documento-que-vuelve-a-estar-vigente`
- `precedencia-documentos:fuente-faltante-del-cuestionario`
- `precedencia-documentos:cuestionario-adjunto`
- `precedencia-documentos:proponentes-plurales`
- `precedencia-documentos:terminos-en-un-documento-sustituido`
- `publicar-licitacion:pendientes-de-un-documento-sustituido` → `fr("FR-01")`

Unitarias (del dev): tabla de casos de `calcular_vigencia` (cero, uno o varios proyectos y definitivos por rol,
retirados, vigencia del usuario, sin rol) y de `codigos_en_texto` (mayúsculas, espacios, subcadena).

Integración (G2, del dev): `encolar_pendientes` en la cola real y el recálculo tras un `PATCH`.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/tests/unitarias/**`
- `backend/tests/integracion/**`
- `backend/tests/e2e/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- GET /api/v1/licitaciones/{licitacion_id}: campo `avisos` (`Aviso`)
- GET /api/v1/licitaciones/{licitacion_id}/requisitos: campo `documento_vigente` y filtro `solo_vigentes`
- POST /api/v1/licitaciones/{licitacion_id}/requisitos/confirmar-pendientes: solo documentos vigentes
- POST /api/v1/licitaciones/{licitacion_id}/publicar: las condiciones cuentan solo los documentos vigentes
- `Documento.vigencia`: el valor del sistema pasa a ser el calculado
- POST y PATCH de licitación, y POST …/publicar: la respuesta incluye `avisos`
- GET y PATCH /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}: campo `documento_vigente`

## Desviaciones

- `vigencia.sistema` es la calculada sin la corrección de administración de ese documento; `efectivo` es la del usuario
  si existe. Las correcciones de los demás documentos solo cambian el emparejado por sus valores efectivos de rol y
  versión.
- Los avisos repetidos «por rol» siguen el orden del enumerado `RolDocumento`; dentro, por nombre del documento. Un
  documento sin rol (con vigencia fijada a mano) va al final.
- Un documento no vigente sin propuestas no genera aviso.
- La cola no deja toda la extracción a `encolar_pendientes` (tarea 1.3): el cierre de `lectura` o `clasificacion` sigue
  encolando en su misma transacción la del documento del trabajo, si está vigente, y después llama a
  `encolar_pendientes` para los demás. Así no se abre una ventana en la que se pueda publicar sin haberla pedido, ni se
  pierde por una caída antes de la reconciliación de S2-08.
- `encolar_pendientes` tampoco cuenta un documento que ya tiene un trabajo con la misma huella (una extracción
  `fallido` no se reabre: se reintenta). La condición es «sin ningún trabajo de `extraccion` en la versión vigente
  de la licitación»: un `PATCH` no la reencola aunque cambie `version_prompt`.
- `publicar` cuenta como `documentos_en_proceso`, con la etapa `extraccion` activa, todo documento vigente, leído, no
  `sin_clasificar` y listo para extraer que no tiene trabajo de `extraccion` en su versión: la vigencia se confirma en
  una transacción y la extracción se encola en otra.
- `encolar_pendientes` llama a `escribir_en_borrador` con un `deshacer` vacío (S2-plan §4.2 pide quitar el trabajo).
  No hace falta: solo crea extracciones de documentos que, sin ellas, ya impiden publicar, así que la publicación no
  puede colarse; en una publicada el cierre las descarta, y en un borrador hacen falta aunque falle la anotación.
- `RepositorioRequisitos.listar` añade `excluidos` para filtrar antes de paginar.
- `avisos` también viene en la respuesta de `POST`, `PATCH` y `publicar` de una licitación.
- Los resultados de una postulación muestran todo lo que fijó su confirmación, sin volver a filtrar por vigencia.
