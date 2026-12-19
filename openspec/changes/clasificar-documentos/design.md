# Design: clasificar-documentos

## Context

ADR-008 §3.5 (rutas: `PATCH /licitaciones/{l}/documentos/{d}` con rol, versión y vigencia), §3.7 (etapa
`clasificacion` y estado `sin_clasificar`), §3.11 (modelo en las pruebas) y §3.12 (prompts versionados). Diseño común
en `backlog/sprints/S2-plan.md` §4.2 (escritura en un borrador), §4.3 (unidad de extracción) y §4.7 (documento
clasificado y vigencia). La precedencia que calcula la vigencia es de S2-06 (`precedencia-documentos`).

## Public interface

**API**

- `Documento` (esquema de `GET /api/v1/licitaciones/{licitacion_id}/documentos` y de las respuestas que lo devuelven)
  añade cuatro campos. Valen `null` en un documento del repositorio de una empresa, y en uno de licitación antes de
  clasificarse:
  - `rol: ValorCorregible[RolDocumento] | null`. `RolDocumento`: `pliego`, `anexo_tecnico`, `formato`,
    `estudio_previo`, `adenda`, `cuestionario`, `otro`.
  - `version: ValorCorregible[VersionDocumento] | null`. `VersionDocumento`: `proyecto`, `definitivo`, `unica`.
  - `categorias: ValorCorregible[list[CategoriaRequisito]] | null`, con las seis categorías de
    `secopilot.dominio.requisitos.CategoriaRequisito`.
  - `vigencia: ValorCorregible[Vigencia] | null`. `Vigencia`: `vigente`, `sustituido`, `retirado`. En esta historia
    el valor del sistema es siempre `vigente`.
- `ValorCorregible[T] = {"sistema": T | null, "usuario": T | null, "efectivo": T | null}`. `efectivo` es `usuario` si
  no es `null` y, si lo es, `sistema`. El genérico lo crea S2-07 (`corregir-ficha`) en
  `secopilot/contrato/valores.py`, junto a sus subclases concretas `FechaCorregible` e `ImporteCorregible`. Esta
  historia añade allí cuatro subclases concretas, para que el OpenAPI tenga nombres limpios: `RolCorregible`,
  `VersionCorregible`, `CategoriasCorregibles` y `VigenciaCorregible`. Los campos de `Documento` usan esas
  subclases.
- `PATCH /api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}` (administración). El cuerpo es
  `CorreccionDocumento`, con cualquiera de `rol`, `version`, `categorias` y `vigencia`:
  - Un campo ausente no cambia.
  - Un campo con un valor fija el del usuario.
  - Un campo con `null` borra el del usuario.
  - Respuesta: 200 `Documento`.
  - Errores (RFC 9457):
    - 404 `documento-no-encontrado`, si no es de esa licitación;
    - 409 `licitacion-publicada`;
    - 422 si el cuerpo está vacío, si un valor no es del enumerado o si la vigencia es `retirado`, que solo deja
      `DELETE` (S2-08).
- `POST /api/v1/licitaciones/{licitacion_id}/publicar`: `condiciones_incumplidas` admite `documentos_sin_clasificar`.
  Orden fijo: `sin_documentos_vigentes`, `documentos_en_proceso`, `documentos_sin_clasificar`,
  `requisitos_pendientes`, `cambios_concurrentes` (este último lo añade EBI-141).
- Estado del documento: `sin_clasificar` cuando su trabajo de `clasificacion` está `fallido` y no tiene rol del
  usuario. La causa (`causa_fallo`) es:
  - `clasificacion:informacion_insuficiente`, si el modelo respondió sin rol;
  - `modelo:…`, si el modelo falló, con los mismos valores que en `extraccion`.

**Dominio y servicios (los usan las pruebas)**

- `secopilot.dominio.documentos`: `RolDocumento`, `VersionDocumento`, `Vigencia` (`StrEnum`), y
  `efectivo(sistema, usuario)`.
- `secopilot.ia.clasificacion`:
  - `PROMPT_ID = "clasificacion"` y `VERSION_PROMPT = "v1"`.
  - `SalidaClasificacion{rol: RolDocumento | None, version: VersionDocumento | None, categorias:
    list[CategoriaRequisito], motivo: str}`.
  - `peticion_de_clasificacion(sistema: str, nombre: str, textos: Sequence[str]) -> PeticionModelo`.
- `secopilot.servicios.clasificacion.etapa_clasificacion(contexto, trabajo) -> ResultadoClasificacion`. La registra
  `Contenedor.__init__` con `RegistroEtapas.registrar(Etapa.clasificacion, ..., version_prompt="v1")`, como ya
  registra `extraccion`; `trabajos.etapas.registrar_etapa` no cambia.
- `secopilot.servicios.documentos.corregir_documento(contenedor, licitacion_id, documento_id, correccion, *,
  owner_id) -> DocumentoConEstado`. Escribe con `escribir_en_borrador` (S2-plan §4.2).
- `Contenedor.en_memoria(etapas={"lectura", "clasificacion", "extraccion", ...})`. Sin `clasificacion` en `etapas`,
  la cadena sigue de `lectura` a `extraccion` como hoy. Ojo: `en_memoria()` sin `etapas` activa todas, así que las
  pruebas de S1 que drenan con el contenedor por defecto pasan a clasificar; el dev las ajusta (con `etapas=` o con
  una respuesta de clasificación en su `ClienteSimulado`) y lo anota en `## Desviaciones`.

**Fábricas y grabaciones**

- `backend/tests/fabricas/carpeta_proceso.py`: `carpeta_proceso_sint() -> list[tuple[str, bytes]]`, siete archivos
  `SINT-` que usan las fábricas de PDF, DOCX y HTML (S2-03):
  - `SINT-PROYECTO PLIEGO DE CONDICIONES.pdf`
  - `SINT-PLIEGO DE CONDICIONES DEFINITIVO.pdf`
  - `SINT-ANEXO TECNICO 1.pdf`
  - `SINT-ANEXO TECNICO 2.pdf`
  - `SINT-FORMATO 1 CARTA DE PRESENTACION.docx`
  - `SINT-ADENDA 1.pdf`
  - `SINT-Index.html`
- Contenido fijado:
  - Los dos pliegos tienen el mismo título («PLIEGO DE CONDICIONES SINT-SAMC-001»), y el proyecto lleva «PROYECTO DE
    PLIEGO» en su primera línea. El definitivo contiene, en páginas distintas, las palabras «consorcio» y
    «cuestionario», que S2-06 necesita para sus avisos.
  - Los anexos técnicos llevan «ANEXO TÉCNICO» y una especificación; el formato es una carta de presentación en DOCX;
    la adenda dice «ADENDA No. 1» y modifica un plazo; `SINT-Index.html` imita la página del proceso con tres
    preguntas numeradas.
  - `CLASIFICACION_ESPERADA` trae los siete archivos: proyecto (`pliego`, `proyecto`), definitivo (`pliego`,
    `definitivo`), anexos (`anexo_tecnico`, `unica`), formato (`formato`, `unica`), adenda (`adenda`, `unica`) e
    `Index.html` (`cuestionario`, `unica`). El escenario solo afirma los cuatro que nombra; los demás se informan.
- La misma fábrica da `CLASIFICACION_ESPERADA: dict[str, tuple[RolDocumento, VersionDocumento]]` y
  `pdf_sin_texto_sint() -> bytes`, un PDF cuya página imagen no tiene texto, ni siquiera tras el OCR determinista.
- Grabaciones en `backend/tests/grabaciones/clasificacion/`, hechas con `make grabar PRUEBA=…` (`usa_modelo`) por la
  sesión del run, con la autorización de MJ (S2-plan P7 y §4.11), en un commit `Role: dev` que solo toca
  `backend/tests/grabaciones/**`. Ni el `tester` ni el `dev` lo lanzan. Las pruebas que necesitan una respuesta verosímil usan `ClienteReproductor`; las
  defensas usan `ClienteSimulado`.
- Comprobación local: la rutina `S2-05-clasificacion` en `secopilot.harness.comprobaciones_locales` informa del rol y
  la versión de cada archivo de la fila.

## Decisions

- **Entrada del modelo.** El nombre del archivo y el texto de las tres primeras unidades de extracción (§4.3), hasta
  6.000 caracteres, cortado entre bloques. Si el documento no tiene ningún bloque con texto, la petición lleva solo el
  nombre. Un documento no se clasifica nunca por su ruta dentro de un ZIP: va el nombre completo, ruta incluida (S2-02).
- **El esquema JSON enumera los valores.** Un valor fuera del enumerado es una salida mal formada: el cliente la
  reintenta una vez y después el trabajo falla (ADR-008 §3.7). `rol: null` es una respuesta válida que significa
  «no basta la información». `otro` es un rol más, nunca el valor por defecto.
- **Columnas de `documentos`** (migración nueva): `rol_sistema`, `rol_usuario`, `version_sistema`, `version_usuario`,
  `categorias_sistema` (JSON), `categorias_usuario` (JSON) y `vigencia_usuario`. Son nulas en los documentos del
  repositorio. El resultado de la etapa (`ResultadoClasificacion`) lo escribe `cerrar` en la transacción que comprueba
  el token.
- **Fijar el rol de un `sin_clasificar`.** El `PATCH` con `rol` deja de contar el `fallido` de su clasificación al
  derivar el estado, y en la misma escritura encola la `extraccion` de ese documento con la `version_extraccion`
  vigente. Así S2-05 no depende de `reintentar` (S2-08). Desde S2-06, ese encolado lo hace
  `precedencia.encolar_pendientes`.
- **Grabación y G3.** La prueba de aceptación que graba también clasifica `pliego_sint_s1()`. Así `make grabar` deja
  la respuesta que pide G3 con la etapa `clasificacion` activa, y G3 no queda con una grabación faltante (lección de
  EBI-145).

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo.

1. **`make grabar`.** Lo lanza la sesión del run (modo B), con la autorización de MJ en el momento, como en S1
   (commits `5d07da3` y `0f6c2e2`; S2-plan §4.11). Hace commit `Role: dev` que solo toca `backend/tests/grabaciones/**`.
   El `dev` se detiene en la tarea 1.8 y lo pide; no cambia `.claude/**` ni el `Makefile`.
2. **Sin información suficiente y la marca.** Rige S2-plan §4.4: una página que sigue sin palabras después del OCR
   tiene calidad 0 y lleva la marca. `pdf_sin_texto_sint()` pasa por el OCR determinista y no da texto, así que la
   prueba afirma `estado == "sin_clasificar"`, causa `clasificacion:informacion_insuficiente` y
   `paginas_lectura_deficiente` no vacía.
3. **Código.** `documento-no-encontrado`, como `api/errores.py` y ADR-008 §3.5.
4. **Registro.** `RegistroEtapas.registrar(..., version_prompt="v1")`, como `extraccion`; `registrar_etapa` no cambia.
5. **Pruebas de S1 con el contenedor por defecto.** Las ajusta el dev (con `etapas=` o una respuesta de clasificación)
   y lo anota en `## Desviaciones`.
6. **Nombre en la prueba que graba.** Sube el pliego como `SINT-pliego.pdf`, igual que `tests/e2e/test_flujo_*.py`,
   para que G3 encuentre la grabación (está en la lista de pruebas).
7. **`carpeta_proceso.py`.** Contenido y `CLASIFICACION_ESPERADA` de los siete archivos fijados en «Fábricas y
   grabaciones».
8. **Orden de condiciones.** `sin_documentos_vigentes`, `documentos_en_proceso`, `documentos_sin_clasificar`,
   `requisitos_pendientes`, `cambios_concurrentes`.
9. **`PATCH` en cualquier estado.** Se admite con el documento `en_cola`, `en_procesamiento` o con un fallo: solo
   guarda los valores del usuario. Lo necesita S2-06 para sembrar la clasificación.
10. **ADR-008 §3.5.** Se añade `categorias` al `PATCH /{d}` en el PR de la historia: `docs/adr/ADR-008-backend-api.md`
    entra en el Contact set.
