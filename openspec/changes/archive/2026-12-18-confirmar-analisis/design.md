# Design: confirmar-analisis

## Context

ADR-008 §3.4 (al confirmar se fijan requisitos y vínculos), §3.5 (rutas) y §3.7 (ámbito `postulacion`, efecto del
fallo de `valoracion`). PRD §5.2 (estados). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `POST /api/v1/postulaciones/{postulacion_id}/confirmar` (empresa) → 202 `{"ejecucion_id"}`. Si ya está `enviada`:
  409 `postulacion-enviada`.
- Con la postulación `enviada`, `PUT` y `POST` de evidencias dan 409 `postulacion-enviada`.
- `GET /api/v1/postulaciones/{postulacion_id}/resultados` → `{"elementos": [Resultado], "total"}`. Con la
  postulación en borrador devuelve `{"elementos": [], "total": 0}`. `Resultado`:
  `{"requisito_id", "estado": "cumple" | "no_cumple" | "insuficiente" | "sin_evidencia" | "incierto" |
  "no_analizado" | null, "explicacion", "cita_requisito", "cita_evidencia": {"documento_id", "pagina", "texto"} |
  null, "origen": "ia" | "regla" | null, "causa_fallo": str | null, "subcondiciones": [...]}`. `null` mientras el
  trabajo no termina.
- `secopilot.dominio.cumplimiento.estado_sin_modelo(evidencias: int) -> EstadoCumplimiento | None`: `sin_evidencia`
  si no hay evidencias; `None` si hay que valorar.
- `secopilot.trabajos.etapas.valoracion`: función registrada de la etapa. Llama a un `Valorador` (`Protocol`) que
  S1-11b implementa con el modelo; en esta historia el `Contenedor` lo resuelve con `ClienteSimulado`.
- `Postulacion.sin_evidencia` ya lo da `abrir-postulacion`; antes de confirmar la interfaz lo muestra.

## Decisions

- Un fallo del valorador agotados sus reintentos deja el trabajo `fallido` y el resultado `no_analizado` con su
  causa; nunca otro estado.
- «Sin evidencia» lo decide la política sin encolar llamada al modelo: el trabajo de `valoracion` termina `hecho`
  con `origen = regla`.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **`Valorador`** (`secopilot.servicios.valoracion`, `Protocol`).
   - Firma: `valorar(requisito: RequisitoFijado, documento_ids: list[UUID], contexto: Contexto) -> Valoracion`.
   - `Valoracion` = `{estado, explicacion, cita_evidencia: Cita | None, confianza: float | None, subcondiciones:
     list[Subcondicion], motivo: str | None}`. `motivo` rellena `Resultado.motivo`: el motivo al bajar un estado y la
     causa de «No analizado».
   - En esta historia la implementación es `ValoradorFijo(valoraciones: dict[UUID, Valoracion])`. Para un requisito
     sin entrada lanza `FalloModelo("sin_valoracion")`, y `Contenedor.en_memoria()` lo usa vacío. Un requisito con
     evidencias y sin valoración queda «No analizado».
2. **Fallo.** Se aplica la regla de `cola-trabajos` (respuesta 6): un `FalloModelo` pasa directo a `fallido`, con
   `causa_fallo = "modelo:<causa>"`; cualquier otra excepción se reintenta hasta `intentos_max`.
3. **Qué se fija al confirmar.**
   - Se crea una fila en `resultados` por requisito: `postulacion_id`, `version_analisis`, `requisito_id`,
     `huella_requisito` y estado `null`.
   - Se crea una fila en `vinculos_fijados` por cada (`resultado_id`, `documento_id`).
   - Las dos tablas van en la migración de esta historia, que también crea las columnas `confianza` y
     `subcondiciones` (JSON).
4. **`Resultado` completo.** Lo fija esta historia y S1-11b lo rellena.
   ```
   Resultado {requisito_id, texto_literal, tipo, categoria,
              estado: cumple|no_cumple|insuficiente|sin_evidencia|incierto|no_analizado|null,
              origen: ia|regla|null, motivo: str|null, explicacion: str|null,
              cita_requisito: Cita, cita_evidencia: Cita|null, confianza: float|null,
              subcondiciones: [Subcondicion]}
   Cita {documento_id, pagina, texto}
   Subcondicion {nombre, resultado: cumple|no_cumple|incierto, explicacion, cita: Cita|null}
   ```
   - `cita_requisito` sale siempre del propio requisito.
   - Un resultado `no_analizado` lleva `origen: "regla"` y `motivo` igual a la causa.
5. **Contrato.** `confianza` y `subcondiciones` se publican ya en `openapi.json`, vacíos. `valorar-requisitos` pasa
   a `Contracts changed: none`.
6. **Detalles.**
   - Si la postulación no existe o es de otra empresa: 404 `postulacion-no-encontrada`.
   - `GET …/resultados` se pagina con `limite` y `desplazamiento` (ADR-008 §3.5).
   - `ejecucion_id` es la `Ejecucion` de (`postulacion`, `id`, `version_analisis`).
7. **Evidencias sin procesar.** Si se confirma con alguna evidencia vinculada que no está `procesado`, la respuesta
   es 409 `evidencias-en-proceso`. Se añade el escenario.
