## 1. Tareas

- [x] 1.1 Enumerados `RolDocumento`, `VersionDocumento` y `Vigencia`, y `efectivo` en `dominio` (100 % de ramas)
- [x] 1.2 Migración de las columnas de clasificación de `documentos`
- [x] 1.3 Prompt y esquema en `prompts/clasificacion/v1/` y `secopilot.ia.clasificacion`
- [x] 1.4 Etapa `clasificacion` registrada con `RegistroEtapas.registrar(..., version_prompt="v1")` y su resultado
  escrito por `cerrar`; ajustar las pruebas de S1 que drenan con el contenedor por defecto (anotarlo en Desviaciones)
- [x] 1.5 Estado `sin_clasificar` y la condición `documentos_sin_clasificar` al publicar
- [x] 1.6 `PATCH …/documentos/{d}` con `escribir_en_borrador`; al fijar el rol de un `sin_clasificar`, encolar su
  extracción. Regenerar `backend/openapi.json`
- [x] 1.7 Fábrica `carpeta_proceso.py`
- [x] 1.8 Detenerse y pedir `make grabar PRUEBA=clasificar` a la sesión del run (S2-plan P7 y §4.11; commit
  `Role: dev` solo en `backend/tests/grabaciones/**`); seguir con la grabación subida
- [x] 1.9 Rutina `S2-05-clasificacion` en `harness/comprobaciones_locales.py`
- [ ] 1.10 PR con `## Evaluación local` (HITL-4): fila `S2-05-clasificacion`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_clasificar_documentos.py`, con `@pytest.mark.fr("FR-06")` (y `FR-01` en
la de publicar) y `@pytest.mark.scenario`:

- `clasificar-documentos:clasificar-el-juego-sintetico` → `ClienteReproductor`, `usa_modelo`; también clasifica
  `pliego_sint_s1()` subido como `SINT-pliego.pdf`, para la grabación que usa G3
- `clasificar-documentos:clasificar-solo-por-el-nombre` → `ClienteSimulado`; comprueba la petición enviada
- `clasificar-documentos:sin-informacion-suficiente` → `ClienteSimulado` (`rol: null`); afirma `sin_clasificar` y
  `paginas_lectura_deficiente` no vacía
- `clasificar-documentos:rol-otro-propuesto-por-el-modelo` → `ClienteSimulado`
- `clasificar-documentos:fallo-del-modelo-al-clasificar` → `ClienteSimulado` (salida mal formada dos veces)
- `clasificar-documentos:vigencia-inicial`
- `clasificar-documentos:corregir-rol-version-categorias-y-vigencia`
- `clasificar-documentos:quitar-una-correccion`
- `clasificar-documentos:fijar-el-rol-de-un-documento-sin-clasificar`
- `clasificar-documentos:corregir-en-una-licitacion-publicada`
- `clasificar-documentos:publicar-con-un-documento-sin-clasificar` → `fr("FR-01")`

Unitarias (del dev): `efectivo`, la petición de clasificación (recorte a 6.000 caracteres y solo nombre) y el estado
derivado con un `fallido` de clasificación y rol del usuario.

Integración (G2, del dev): la etapa `clasificacion` en la cola real y las columnas en MariaDB.

E2E (G3, del dev): el flujo de administración pasa por `clasificacion` con la grabación.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/ia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `prompts/clasificacion/**`
- `backend/tests/fabricas/**`
- `backend/tests/grabaciones/clasificacion/**`
- `backend/tests/unitarias/**`
- `backend/tests/integracion/**`
- `backend/tests/e2e/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- PATCH /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}
- POST /api/v1/licitaciones/{licitacion_id}/publicar: condición `documentos_sin_clasificar`
- `Documento`: campos `rol`, `version`, `categorias` y `vigencia` (`RolCorregible`, `VersionCorregible`,
  `CategoriasCorregibles` y `VigenciaCorregible`, subclases de `ValorCorregible`)
- `CorreccionDocumento` (nuevo)

## Desviaciones

- El `PATCH` no escribe con `escribir_en_borrador`: usa `RepositorioDocumentos.corregir`, que como `corregir_ficha`
  exige el borrador, escribe y sube `version_cambios` en una sola operación. Con dos pasos, borrar un rol podía quedar
  escrito en una licitación ya publicada.
- `sin_clasificar` deja de contar el fallo con rol del usuario solo si además la extracción ya está encolada: nunca
  queda `procesado` un documento cuyos requisitos no se han pedido.
- Si el rol se fija mientras la clasificación está en cola o en curso y después falla, lo encola el cierre del trabajo
  (`cerrar`) y, si agota los intentos por latido vencido, `reencolar_vencidos`, en la misma transacción. El puerto
  `AlmacenTrabajos.reencolar_vencidos` recibe para ello una función que propone esa extracción.
- Si la clasificación ya había fallado, el `PATCH` encola la extracción en otra transacción que la que guarda el rol.
  Si el proceso cae o el encolado falla entre las dos, el rol queda guardado y el documento sigue `sin_clasificar`
  (bloquea la publicación); repetir el `PATCH` con el rol la encola, y no la duplica.
- El `PATCH` admite el documento ZIP contenedor, como cualquier otro de la licitación: guarda sus valores del usuario y
  no encola nada, porque un ZIP no se clasifica. Queda para S2-06, que calcula la vigencia.
- Borrar (`null`) el rol fijado de un documento cuya clasificación falló lo devuelve a `sin_clasificar` y bloquea la
  publicación. La extracción ya encolada o hecha y sus requisitos se conservan; volver a fijarlo no los duplica.
- El cierre de una `clasificacion` en una licitación ya publicada es `descartado`, como el de una `extraccion`.
- `clasificacion` sale de las etapas del ámbito `repositorio` en `dominio.trabajos` (llega en S4).
- La petición no lleva los bloques `marca_agua` (no son texto del documento, como en la extracción y la calidad) ni
  los que no tienen ninguna letra ni cifra. Si el primer bloque pasa él solo de 6.000 caracteres, se trunca.
- El avance (`…/avance`) deriva el estado con el rol del usuario, como el listado de documentos.
- Pruebas de S1: `test_cola_worker.py` limita `etapas` en dos pruebas que usaban el contenedor por defecto.
