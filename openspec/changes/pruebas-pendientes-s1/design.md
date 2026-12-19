# Design: pruebas-pendientes-s1

## Context

Hallazgos 24, 29, 30 y 34 de `backlog/sprints/S1-findings.md`. ADR-009 (eventos sin texto de documentos), ADR-008
§3.5 (lista paginada con `total`). Código de partida: `servicios/extraccion.py` (`_verificar`),
`servicios/requisitos.py` (`listar_requisitos` y `_con_documento`), `persistencia/requisitos.py` (`listar`),
`harness/comprobaciones_locales.py` (`ESPERA_PROCESAMIENTO_S`) y `harness/informe.py` (`metricas_gold`).

## Public interface

- Evento `secopilot.cita_descartada` en el span `validacion salida`, con estos atributos:
  - `secopilot.documento.id`;
  - `secopilot.pagina`, la página enviada, como hoy;
  - `secopilot.pagina_propuesta`, la que dijo el modelo y que es nueva;
  - `secopilot.causa`.
- `GET /api/v1/licitaciones/{licitacion_id}/requisitos` (sin cambio de esquema): `elementos` y `total` salen de una
  sola consulta que une `requisitos` con `documentos`. El repositorio devuelve el requisito con su `documento_nombre`
  (`RequisitoConDocumento`, nuevo en `dominio/requisitos.py`).
  `RepositorioRequisitos.listar(...)` pasa a devolver `tuple[list[RequisitoConDocumento], int]`; lo usan
  `servicios/requisitos.py` y `servicios/postulaciones.py`. La versión en memoria hace lo mismo.
- `harness.comprobaciones_locales`: las rutinas reciben la espera máxima por el `Contexto` (`espera_s`, por defecto
  `ESPERA_PROCESAMIENTO_S` = 3600) y el intervalo de consulta (`intervalo_s`, por defecto 5).
- `harness.informe.metricas_gold(r, anotados, tramo)` sin cambio de firma. `VALIDADOS` ya incluye `confirmado`: la prueba lo fija.
- Datos de prueba: `ClienteSimulado` en el caso de aceptación; `tests.fabricas.pdf` para un pliego de dos páginas.
  `httpx.MockTransport` para la comprobación local (sin red).

## Decisions

- Un requisito cuyo documento ya no existe no cuenta en la lista ni en el total. En MariaDB no hay huérfanos (la
  clave foránea borra en cascada); el caso solo se puede dar en el almacén en memoria, y el arreglo real es que lista y
  total salgan de la misma consulta.
- El hallazgo 34 es solo de pruebas: `metricas_gold` y `emparejar` no cambian salvo que la prueba destape un fallo,
  que se anota en `## Desviaciones`.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Sin rojo en aceptación.** Es una historia de solo pruebas (S2-plan P22, §4.10): las dos pruebas del tester
   pasan en verde y su commit lleva `Red-Evidence: no aplica: …` con la justificación. El rojo está en las
   unitarias del dev (hallazgos 24, 29 y 30).
2. **`RequisitoConDocumento`.** Va en `dominio/requisitos.py`, para que `persistencia` lo pueda devolver. Firma
   nueva de `listar` arriba; el dev ajusta también `servicios/postulaciones.py`.
3. **Integración.** Prueba que `elementos` y `total` salen de la misma consulta: con varios documentos y requisitos
   en MariaDB, `total` es igual al número de filas recorriendo todas las páginas, también tras borrar un documento
   (cascada). No hay fila huérfana que montar.
4. **Espera agotada.** La prueba fija `espera_s` e `intervalo_s` pequeños (p. ej. 0,05 y 0,01). Las dos esperas
   (`_esperar_ejecucion` y `_esperar_procesado`) leen `espera_s`, y la prueba que hoy parchea
   `ESPERA_PROCESAMIENTO_S` pasa a usar `espera_s`.
5. **Métricas del gold.** Las unitarias van en `tests/unitarias/test_harness_metricas.py`, que ya existe. «Por la
   API» quiere decir propuestas con la forma que devuelve la API (`Requisito` del contrato); no hace falta una prueba
   contra la API.
6. **Archivo compartido con EBI-150.** EBI-150 pasa al lote 1, detrás de esta historia (S2-plan P23).
