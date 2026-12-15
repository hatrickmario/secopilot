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

- La etapa de prueba de los escenarios se registra desde la propia prueba (`registrar_etapa` sobre una etapa de
  `Etapa`, con una función que falla o termina según el caso). No se añade ninguna etapa de producto.
- Los escenarios de dos workers y latido vencido son de G2 (`make integracion`): necesitan MariaDB real por
  `SKIP LOCKED`. En G1 se prueban la idempotencia, los reintentos y el avance con el repositorio en memoria.
- `intentos_max` y el latido (15 s y 2 min) se leen de `prompts/umbrales.yaml`.
