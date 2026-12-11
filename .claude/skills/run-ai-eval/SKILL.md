---
name: run-ai-eval
description: Prepara la petición de evaluación local con el modelo real (HITL-4) y, cuando la persona deja el informe agregado, lo compara con eval/linea-base.json. Nunca llama al modelo ni lee el gold set.
argument-hint: "--split dev|test [<PR>]"
---
<!-- ADR-007 §5.1 (HITL-4), §11.1 y §12.3. Los agentes no leen el gold set ni eval/gold-publico/. -->
`$ARGUMENTS`

**Preparar la petición** (para la persona que ejecuta HITL-4):
1. Qué cambió: rutas de `ai_sensitive_paths` y paquetes de `ai_sensitive_packages` del perfil que toca el PR.
2. Partición: `dev` en las historias de IA; `test` solo en el cierre del sprint.
3. Comandos que la persona ejecuta en su máquina, con la clave en su `.env`: `make grabar` para las grabaciones
   que faltan y la evaluación del harness del producto sobre el gold set local (comando de ADR-008).
4. Qué debe dejar: las grabaciones en la rama de la historia y la sección `## Evaluación local` en el PR, solo con
   métricas agregadas (sin texto de documentos ni datos personales). Recuérdale que `hitl-approved` la pone el
   otro ingeniero.

**Leer el resultado** (cuando la persona avisa):
1. Lee la sección `## Evaluación local` del PR (o el informe agregado que indique) y `eval/linea-base.json`.
2. Compara cada métrica con su línea base y con las tolerancias de `eval/thresholds.yaml`. Una regresión es que la
   media de las `r` repeticiones empeora más allá de la tolerancia; nunca una única ejecución.
3. Resume: métricas, diferencias, regresiones y si procede actualizar la línea base (lo decide la persona).
