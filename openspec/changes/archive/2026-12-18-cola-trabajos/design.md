# Design: cola-trabajos

## Context

ADR-008 §3.7 fija la tabla, los ámbitos, las etapas, los pasos reclamar, procesar y cerrar, el latido, la huella, los
reintentos por capa y los estados. Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `secopilot.dominio.trabajos`: enumeraciones `Ambito` (`licitacion`, `repositorio`, `postulacion`), `Etapa`
  (`lectura`, `clasificacion`, `extraccion`, `validacion`, `indexacion`, `valoracion`, `resumen`) y `EstadoTrabajo`
  (`pendiente`, `en_curso`, `hecho`, `fallido`); `estado_documento(trabajos) -> EstadoDocumento` con la regla de
  ADR-008 §3.7.
- `secopilot.trabajos.cola.encolar(contenedor, *, tipo_propietario, owner_id, ambito, ambito_id, etapa, unidad_id,
  version_prompt="-", version_ambito=1, traceparent=None) -> uuid.UUID`: idempotente por `huella_trabajo`.
- `secopilot.trabajos.etapas.registrar_etapa(etapa: Etapa, funcion: Callable[[Contexto, Trabajo], None])`: la
  función recibe el contexto del trabajo; si lanza, cuenta como fallo de esa ejecución.
- `secopilot.trabajos.worker.drenar(contenedor) -> int`.
- `python -m secopilot.trabajos.worker`: bucle con `TRABAJOS_CONCURRENTES` hilos y el hilo de latido.
- `GET /api/v1/licitaciones/{licitacion_id}/avance` (administración) y `GET /api/v1/postulaciones/{postulacion_id}/avance`
  (empresa): `{"etapa_en_curso": Etapa | null, "etapas": [{"etapa", "hechos", "total", "fallidos"}],
  "documentos": [{"documento_id", "estado"}]}` con cabecera `ETag`; con `If-None-Match` igual, 304. Las rutas se
  declaran aquí y devuelven 404 mientras su ámbito no exista (lo crean S1-03 y S1-10).

## Decisions

- `reclamar` repite su transacción hasta 3 veces cuando InnoDB la aborta por interbloqueo (error 1213), porque dos
  workers con `SKIP LOCKED` pueden chocar en el índice (#106, EBI-143, MJ, 18-dic).
- La etapa devuelve su resultado y `cerrar(..., resultado=)` lo escribe en la transacción que comprueba
  `token_reclamo` (MJ, 15-dic; ADR-008 §3.7).
- La etapa de prueba de los escenarios se registra desde la propia prueba (`registrar_etapa` sobre una etapa de
  `Etapa`, con una función que falla o termina según el caso). No se añade ninguna etapa de producto.
- Los escenarios de dos workers y latido vencido son de G2 (`make integracion`): necesitan MariaDB real por
  `SKIP LOCKED`. En G1 se prueban la idempotencia, los reintentos y el avance con el repositorio en memoria.
- `intentos_max` y el latido (15 s y 2 min) se leen de `prompts/umbrales.yaml`.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Forma del avance (manda ADR-008 §3.9).**
   ```
   Avance {ambito, ambito_id, version_ambito: int, actualizado_en, etapa_en_curso: str | null,
           etapas: [{etapa, pendiente, en_curso, hecho, fallido, total, fallidos: [{unidad_id, causa}]}],
           documentos: [{documento_id, estado, causa: str | null}]}
   ```
   `documentos[].causa` es la causa del trabajo fallido del documento, o `null` (`DocumentoAvance`, contrato).
   `etapa_en_curso` es la primera etapa del orden de §3.7 con `pendiente + en_curso > 0`, o `null`. `documentos`
   lista las unidades de las etapas por documento; en una postulación va vacía.
2. **Servicio.** `secopilot.servicios.avance.obtener_avance(contenedor, ambito, ambito_id, *, si_no_coincide: str |
   None) -> ResultadoAvance(avance: Avance | None, etag: str, no_modificado: bool)`. ETag = `"` + los primeros 32
   hex del SHA-256 del JSON canónico del avance + `"`. Las rutas devuelven 304 si `no_modificado`. Para un ámbito
   que no existe: 404 `ambito-no-encontrado`.
3. **`estado_documento(trabajos)`**. Recibe solo los trabajos cuya unidad es el documento (`lectura`,
   `clasificacion`, `extraccion`, `indexacion`); los de `validacion` (unidad requisito) no cuentan. Se decide por
   orden de precedencia:
   - Algún `fallido`: el estado de la primera etapa fallida, según la tabla de efectos de §3.7.
   - Si no, algún `en_curso`: `en_procesamiento`.
   - Si no, algún `pendiente`: `en_cola`.
   - Si todos están `hecho` y hay al menos uno: `procesado`.
   - Sin trabajos: `en_cola`.

   Escenario nuevo en la spec: «Documento con un trabajo fallido».
4. **Encadenado.** Al cerrar un trabajo `hecho`, la cola encola en la misma transacción la etapa siguiente del orden
   de §3.7 para la misma unidad, si está registrada; las no registradas se saltan (`clasificacion` en S1). El worker
   solo reclama etapas registradas. Así un trabajo de una etapa aún no implementada se queda `pendiente`, nunca
   `fallido`.
5. **Registro de etapas.** No es global. `registrar_etapa(registro, nombre, funcion)` escribe en
   `contenedor.etapas` (`RegistroEtapas`). `Contenedor.en_memoria(*, etapas: set[str] | None = None)` limita las
   etapas activas; `None` las activa todas. El tester de cada historia activa solo las que sus pruebas necesitan.
   Por ejemplo, S1-05 usa `{"lectura"}`, para que la llegada de `extraccion` no cambie sus resultados.
6. **Reintentos.**
   - Un `FalloModelo` pasa directo a `fallido`, con `causa_fallo = "modelo:<causa>"`.
   - Cualquier otra excepción es de infraestructura: vuelve a `pendiente` mientras `intentos < intentos_max`, y
     después queda `fallido` con `"infraestructura:<NombreDeClase>"`.
   - `causa_fallo` nunca lleva el mensaje, que podría contener texto de un documento.
   - Claves del latido: `latido_intervalo_s` y `latido_vencimiento_s` (las crea S1-16).
7. **Tipos.**
   - `Trabajo` (dataclass congelada) tiene las columnas de §3.7.
   - `Contexto(contenedor, trabajo, tracer)`; S1-12b añade `modelo` y `ejecucion_id`.
   - `drenar(contenedor, *, etapas: set[str] | None = None) -> int`.
