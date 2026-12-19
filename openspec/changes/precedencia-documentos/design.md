# Design: precedencia-documentos

## Context

PRD §5.5 (reglas 1, 3, 4 y 5) y §6, FR-06, ADR-008 §3.15 (`dominio` guarda la precedencia). Diseño común en
`backlog/sprints/S2-plan.md` §4.2 y §4.7. Parte del rol, la versión, las categorías y la vigencia del usuario que deja
S2-05 (`clasificar-documentos`). El texto de los avisos y el criterio de FR-06 son los del issue EBI-79.

## Public interface

**API**

- `Documento.vigencia: ValorCorregible[Vigencia]` (S2-05). Desde esta historia, `sistema` es la vigencia calculada
  (`vigente` o `sustituido`). `retirado` lo deja `DELETE` (S2-08) y manda sobre todo.
- `Licitacion` (respuesta de `GET /api/v1/licitaciones/{licitacion_id}`) añade `avisos: list[Aviso]`, en el orden de
  `prompts/reglas/avisos.yaml`:
  - `Aviso = {codigo: str, texto: str, detalle: dict | null}`.
  - Códigos y su `detalle`:

    | Código | `detalle` |
    |---|---|
    | `fuente_faltante_cuestionario` | `null` |
    | `proponentes_plurales` | `null` |
    | `versiones_ambiguas` | `{"rol": RolDocumento}`, el rol afectado |
    | `propuestas_de_documento_no_vigente` | `{"documento_id": UUID, "propuestas": int}` |

  - Una empresa recibe la lista vacía.
- `Requisito` añade `documento_vigente: bool`.
- `GET …/requisitos` sigue devolviendo todas las propuestas. El filtro `solo_vigentes=true` (por defecto `false` para
  administración) deja solo las de documentos vigentes; para una empresa siempre lo está.
- `POST …/requisitos/confirmar-pendientes` solo confirma los pendientes de documentos vigentes.
- `POST …/publicar`:
  - `requisitos_pendientes` solo cuenta los de documentos vigentes;
  - `sin_documentos_vigentes` cuenta los documentos con vigencia efectiva `vigente`.

**Dominio y servicios (los usan las pruebas)**

- `secopilot.dominio.precedencia`:
  - `DocumentoPrecedencia{id, rol: RolDocumento | None, version: VersionDocumento | None, vigencia_usuario:
    Vigencia | None, retirado: bool}`, con los valores efectivos de rol y versión.
  - `calcular_vigencia(documentos: Sequence[DocumentoPrecedencia]) -> dict[UUID, Vigencia]`.
  - `ReglaAviso{codigo, texto, terminos: tuple[str, ...]}` y `codigos_en_texto(texto: str, reglas) -> frozenset[str]`.
  - `avisos(documentos, vigencias, codigos_por_documento, propuestas_no_vigentes, reglas) -> list[Aviso]`.
- `secopilot.servicios.precedencia`:
  - `cargar_reglas(directorio_prompts) -> list[ReglaAviso]` lee `prompts/reglas/avisos.yaml`.
  - `vigencias(contenedor, licitacion_id, *, owner_id) -> dict[UUID, Vigencia]`.
  - `encolar_pendientes(contenedor, licitacion_id, *, owner_id) -> int` encola la `extraccion` de los documentos
    vigentes, leídos y no `sin_clasificar`, que no tienen una extracción `pendiente`, `en_curso` o `hecho` para su
    revisión actual (1 hasta S2-08b, que añade `documentos.revision`), y devuelve cuántas.

**Formato de `prompts/reglas/avisos.yaml`** (lo crea el PR de planning, S2-plan §5.6):

```yaml
# Avisos del borrador (S2-06, EBI-79; FR-06 y PRD §5.5). Los lee secopilot.servicios.precedencia; el modelo no los lee.
# Búsqueda por subcadena en el texto de los documentos vigentes con rol `pliego`, sin distinguir mayúsculas y tras
# normalizar espacios (NFKC, minúsculas y espacios colapsados). Un aviso sin términos no se busca: lo genera una regla.
version: 1
avisos:
  - codigo: fuente_faltante_cuestionario
    texto: "Fuente faltante: cuestionario de SECOP II"
    terminos: ["cuestionario"]
  - codigo: proponentes_plurales
    texto: "El pliego tiene reglas para consorcios o uniones temporales; el análisis no las valora"
    terminos: ["consorcio", "unión temporal", "union temporal", "proponente plural"]
  - codigo: versiones_ambiguas
    texto: "Hay varias versiones de un mismo tipo de documento; revisa cuál está vigente"
    terminos: []
  - codigo: propuestas_de_documento_no_vigente
    texto: "Las propuestas de este documento no cuentan porque no está vigente"
    terminos: []
```

`fuente_faltante_cuestionario` solo sale si además ningún documento con vigencia efectiva `vigente` tiene rol
`cuestionario`.

## Decisions

- **Emparejado (regla a del issue).** Por cada rol se cuentan los documentos no retirados en versión `proyecto` y en
  versión `definitivo`, con los valores efectivos:
  - Con exactamente uno de cada, el de proyecto queda `sustituido`.
  - Con más de uno de alguno, todos siguen `vigente` y sale `versiones_ambiguas` con ese rol.
  - La vigencia del usuario manda sobre la calculada.
  - Un documento sin rol (clasificación no activa o `sin_clasificar`) se calcula como `vigente`.
- **Al leer, no al escribir.** La vigencia no tiene columna: `vigencias()` la calcula en cada lectura sobre los
  documentos actuales (S2-plan §4.7). Así no hace falta recalcular tras cada cambio, y el resultado no depende del
  orden.
- **Términos guardados por documento.** `codigos_en_texto` corre sobre el texto del documento (sus bloques unidos por
  espacios) **en la etapa `lectura`** (`servicios`), y los códigos viajan en `ResultadoLectura.codigos_aviso`; `cerrar`
  solo los escribe, porque `persistencia` no puede importar `servicios` (ADR-008 §3.15). Los códigos encontrados se guardan en la columna
  nueva `documentos.codigos_aviso` (JSON). Una relectura (S2-08b) los recalcula. Al leer la licitación solo se filtran
  por rol y vigencia, sin recorrer los bloques. Si cambian los términos del YAML, los documentos ya leídos conservan los
  códigos antiguos hasta releerse.
- **Las tildes no se normalizan,** como dice el issue. Por eso la lista de términos trae «unión temporal» y «union
  temporal».
- **Quién encola la extracción.** Tras `lectura` (o `clasificacion`, si está activa), la cola ya no encola la
  `extraccion` de un documento de licitación por sí misma: llama a `encolar_pendientes`. También la llaman el `PATCH`
  de S2-05 y las operaciones de S2-08 y S2-08b, dentro de `escribir_en_borrador`. La etapa `extraccion` vuelve a
  comprobar la vigencia al empezar: si el documento ya no está vigente, no llama al modelo y devuelve
  `ExtraccionOmitida`. `cerrar` **borra ese trabajo** y la cola emite `secopilot.extraccion_omitida`, así que si el
  documento recupera la vigencia, `encolar_pendientes` vuelve a encolarlo con la misma huella (S2-plan §4.11).
- **Requisitos.** `documento_vigente` se une al leer con `vigencias()`. Ninguna propuesta se borra por la vigencia.

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo.

1. **Extracción omitida.** Si al empezar el documento no está vigente, la etapa devuelve `ExtraccionOmitida` y
   `cerrar` borra el trabajo (evento `secopilot.extraccion_omitida`). Así no queda un `hecho` sin extraer y
   `encolar_pendientes` lo vuelve a encolar si el documento recupera la vigencia (S2-plan §4.11).
2. **Revisión.** La condición de `encolar_pendientes` es «sin extracción `pendiente`, `en_curso` o `hecho` para la
   revisión actual del documento». Hasta S2-08b la revisión es siempre 1; S2-08b añade la columna y amplía la
   condición (lo dice su `design.md`).
3. **Códigos de aviso.** Se calculan en la etapa `lectura` y viajan en `ResultadoLectura.codigos_aviso`; `cerrar`
   solo los escribe.
4. **Caída entre `cerrar` y `encolar_pendientes`.** La cubre la reconciliación de S2-08, que también encola la
   extracción de los documentos vigentes y clasificados que no la tienen.
5. **Cómo se comprueba «la extracción no recibe el sustituido».** La clasificación se siembra con `PATCH` antes de
   drenar la `lectura`. La prueba afirma que no queda trabajo `extraccion` del proyecto y que `ClienteSimulado` no
   recibió ninguna petición con su texto.
6. **`retirado`.** Siempre `False` hasta S2-08, que añade `retirado_en`.
7. **Condiciones de publicación.** `documentos_en_proceso` y `documentos_sin_clasificar` solo cuentan los documentos
   vigentes: un sustituido o un retirado no bloquea.
8. **Avisos repetidos.** Un `versiones_ambiguas` por rol y un `propuestas_de_documento_no_vigente` por documento. Dentro
   de cada código, por rol y después por nombre del documento.
9. **Catálogo de las empresas.** Solo cuentan las propuestas de documentos vigentes en el `GET …/requisitos` de una
   empresa, al abrir la postulación (los requisitos que se le muestran) y al encolar la `valoracion`.

Además: `propuestas_de_documento_no_vigente` solo sale para documentos no vigentes; no sale por propuestas que ya no
están en la última extracción de un documento vigente (S2-08b).
