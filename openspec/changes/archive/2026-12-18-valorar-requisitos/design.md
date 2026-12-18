# Design: valorar-requisitos

## Context

ADR-003 §2.2 (parámetros congelados), ADR-008 §3.11 (cliente, `Reordenador`, grabaciones), PRD §5.2, §5.3 y §6.
Se apoya en `confirmar-analisis` (etapa y política), `indexar-repositorio` (índice) y `extraer-requisitos` (pliego
sintético). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `prompts/valoracion/v1/sistema.md` y `esquema.json`: `{"estado_propuesto": "cumple" | "no_cumple" |
  "insuficiente" | "incierto", "explicacion", "cita_requisito", "cita_evidencia": {"fragmento_id": "E1" … "E6", "texto"},
  "confianza": number, "subcondiciones": [{"nombre": "objeto_relacionado", "resultado": "relacionado" |
  "no_relacionado" | "indeterminado", "explicacion", "cita": {"fragmento_id", "texto"}}]}`.
- `secopilot.dominio.cumplimiento.estado_final(propuesta, citas_verificadas: bool, es_compuesto: bool) ->
  (EstadoCumplimiento, motivo)`: si alguna cita no se verifica, nunca `cumple`; si el requisito es compuesto (la
  experiencia), como mucho `incierto` con el motivo «faltan subcondiciones por valorar».
- `secopilot.ia.reordenador.Reordenador(Protocol)`: `reordenar(consulta, fragmentos) -> list[Fragmento]`;
  `ReordenadorBge` (real, extra `modelos`) y `ReordenadorDeterminista` (solapamiento léxico, ADR-008 §3.11).
- `Resultado` (de `confirmar-analisis`) se rellena con `origen = "ia"`, `confianza` y `subcondiciones`.

## Decisions

- El requisito de experiencia se marca compuesto por su categoría `experiencia`; en este sprint es la única regla.
- Los fragmentos se ordenan antes del prompt por puntuación redondeada a 4 decimales y, a igualdad, por el orden del
  documento en las evidencias vinculadas, luego por la página y luego por el texto (ADR-008 §3.11, #76), para que la
  huella de la grabación sea estable. Ya no se desempata por id.
- El modelo recibe alias de posición `E1` a `E6`, no el id del fragmento. El servicio traduce el alias antes de
  verificar la cita (#76).
- Riesgo aceptado (MJ, #76): las instrucciones escondidas en un documento de la empresa se resuelven en la v2 del
  prompt de valoración, para no regrabar ahora.
- Escenarios verosímiles con `ClienteReproductor` y `usa_modelo`; defensas con `ClienteSimulado`. Cuando prompt y
  esquema estén listos, el agente se detiene y pide `make grabar`.
- La fila de S1-11b en `eval/comprobaciones-locales.md` (documentos de CO1.RPL.4734927) no tiene valor esperado: la
  lanza un ingeniero y su resultado solo se informa. Es la evaluación local de HITL-4 de esta historia.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Motivo y persistencia.** `Resultado.motivo` ya existe (`confirmar-analisis`, respuesta 4), y las columnas las
   crea S1-11a. Esta historia no tiene migración y `Contracts changed` queda en `none`. El motivo de la experiencia
   es «faltan subcondiciones por valorar».
2. **Cita de una subcondición.** En la API es `Cita {documento_id, pagina, texto}`. El servicio la traduce desde el
   `fragmento_id` del modelo.
3. **Cita no verificada.**
   - `cita_evidencia` queda `null`. Un estado `cumple`, `no_cumple` o `insuficiente` pasa a `incierto`, con motivo
     «cita no verificada». Por eso nunca hay un `cumple` sin cita.
   - Sin cita de evidencia (el modelo no da ninguna), `insuficiente` e `incierto` se respetan; `cumple` y
     `no_cumple` pasan a `incierto` (#76).
   - `cita_requisito` no se verifica, porque sale del requisito y no del modelo.
   - Si no se verifica la cita de una subcondición, la subcondición queda `incierto`.
4. **Recuperación.**
   - La consulta es el `texto_literal` del requisito.
   - `IndiceFragmentos.buscar(…, limite=30)` da las dos ramas (`indexar-repositorio`, respuesta 1).
   - En `servicios`, cada rama se normaliza por mín-máx y se calcula `0,2·densa + 0,8·léxica`. Se quedan los 20
     mejores, y el reordenador deja 6.
5. **Los 3 fragmentos del proceso.** Siguen la regla de `validar-requisitos` (respuesta 2).
6. **Dependencias.**
   - En Linear se añaden los bloqueos de EBI-131 y EBI-69.
   - `ReordenadorBge` usa `CrossEncoder` de sentence-transformers (extra `modelos`) con `BAAI/bge-reranker-v2-m3`.
     No hace falta ninguna dependencia nueva.
   - El e2e de punta a punta sale de esta historia: lo cubre `interfaz-empresa`
     (`backend/tests/e2e/test_flujo_empresa.py`). La tarea 1.6 se queda en `make integracion`.
