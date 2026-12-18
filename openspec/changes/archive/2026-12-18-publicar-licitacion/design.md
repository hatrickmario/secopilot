# Design: publicar-licitacion

## Context

ADR-008 §3.5 (rutas), §3.7 (estados de revisión y de licitación) y §3.4 (`CatalogoPublicado`). Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- `PATCH /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}` (administración) con
  `{"accion": "confirmar"}` o `{"accion": "descartar", "motivo": str}` → 200 `Requisito`. Descartar sin motivo o con
  motivo vacío: 422. Confirmar o descartar algo que no está `pendiente_revision`: 409 `transicion-no-valida`.
- `POST /api/v1/licitaciones/{licitacion_id}/requisitos/confirmar-pendientes` → 200
  `{"confirmados": int}`; solo cambia los `pendiente_revision`.
- `Requisito` añade `decidido_por: str | null`, `decidido_en`, `motivo_descarte: str | null`.
- `POST /api/v1/licitaciones/{licitacion_id}/publicar` → 200 `Licitacion` en estado `publicada`, o 409
  `publicacion-no-permitida` con `condiciones_incumplidas: ["sin_documentos_vigentes" | "documentos_en_proceso" |
  "requisitos_pendientes"]`.
- Con la licitación `publicada`: adjuntar, `PATCH` de requisitos y `confirmar-pendientes` dan 409
  `licitacion-publicada`.
- Para una empresa, `GET /api/v1/licitaciones` y `GET …/requisitos` de una publicada devuelven los requisitos
  activos: `confirmado` y `validado_automaticamente`.

## Decisions

- Las decisiones se guardan por (`licitacion_id`, `huella`) para que sobrevivan a una reextracción (ADR-008 §3.5).
- «Documento en proceso» es `en_cola` o `en_procesamiento` (estado derivado de la cola). Un documento con
  `error_lectura` o `extraccion_fallida` no bloquea la publicación: cuenta como vigente sin requisitos.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Decisiones.**
   - Van en la tabla `decisiones_requisito`: `licitacion_id`, `huella`, `estado` (`confirmado` | `descartado`),
     `motivo_descarte`, `decidido_por` (`cuenta_id`) y `decidido_en`, con índice único por (`licitacion_id`,
     `huella`).
   - El `Requisito` de la API muestra la decisión unida a su fila.
   - Esto sustituye la tarea 1.2, que añadía columnas a `requisitos`.
2. **Pendiente y en proceso.**
   - Un requisito está pendiente si su `estado_revision` es `null` o `pendiente_revision` y no tiene decisión.
   - `documentos_en_proceso` se incumple si hay algún trabajo `pendiente` o `en_curso` en la licitación, para su
     `version_extraccion`. Esto incluye las validaciones.
3. **Documento vigente.** En S1 lo es todo documento adjuntado. La vigencia llega con S2-08. Se añade la condición
   `sin_documentos_vigentes`, que impide publicar una licitación sin ningún documento.
   - Un documento ilegible no impide publicar: la decisión es de administración.
   - Las condiciones de `condiciones_incumplidas` van en este orden fijo: `sin_documentos_vigentes`,
     `documentos_en_proceso`, `requisitos_pendientes`.
4. **Filtro de pendientes.** Su trazabilidad queda en `validar-requisitos:filtro-de-pendientes` (S1-07). El issue
   lo dice en un comentario.
5. **Lectura y catálogo.**
   - `GET /licitaciones` devuelve `LicitacionResumen`, sin requisitos; los requisitos van en `GET …/requisitos`.
   - Con la sesión de una empresa:
     - no se ven los descartados;
     - se ocultan `decidido_por`, `motivo_revision` y `motivo_descarte`;
     - `GET /licitaciones` solo da las publicadas (`CatalogoPublicado`, lo implementa esta historia).
   - S1-10 solo lo prueba.
6. **Datos de prueba.**
   - El tester de esta historia añade al `conftest.py` de aceptación el helper `licitacion_con_requisitos(contenedor,
     cliente_admin, *, validaciones: list[bool])`. Adjunta `pliego_sint_s1()` con `ClienteSimulado`, guionado para
     extraer los tres requisitos y validar cada uno según la lista.
   - `decidido_por` es el `cuenta_id`.
