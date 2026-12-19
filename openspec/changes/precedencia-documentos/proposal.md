# Proposal: precedencia-documentos

Issue: [EBI-79](https://linear.app/ebis-lab/issue/EBI-79) · S2-06 · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Documentos y requisitos»](../../../docs/workflows/tender-management.md#documentos-y-requisitos)
y «Validar requisitos antes de publicar». Diseño común en `backlog/sprints/S2-plan.md` §4.7.

## Why

Segunda mitad de FR-06 y PRD §5.5: un documento en versión proyecto queda «Sustituido» por su definitivo y no produce
requisitos, una adenda cargada en el borrador es un documento vigente más (decisión del autor del 11-dic, PRD 1.6) y el
borrador avisa de lo que el análisis no cubre: fuente faltante del cuestionario y reglas para proponentes plurales.
Todo es regla en código, sin modelo (PRD §6).

## What Changes

- `secopilot.dominio.precedencia`: la vigencia calculada de cada documento a partir del estado actual de la
  licitación, con las reglas de emparejado del issue, y los avisos del borrador.
- **La vigencia se calcula al leer**, nunca se guarda (S2-plan §4.7). El resultado depende solo del estado actual, no
  del orden en que llegaron los documentos.
- La extracción solo se encola para los documentos vigentes (`servicios.precedencia.encolar_pendientes`), y la etapa
  `extraccion` lo comprueba al empezar.
- Las propuestas de un documento no vigente no se borran: `Requisito.documento_vigente = false`. Las condiciones de
  publicación, los pendientes, `confirmar-pendientes` y el catálogo de las empresas solo cuentan las de documentos
  vigentes.
- `Licitacion.avisos`: lista de código y texto con los avisos del borrador. Los términos y los textos viven en
  `prompts/reglas/avisos.yaml`, que deja el PR de planning (S2-plan §5.6).

## Out of scope

- Detectar contradicciones entre una adenda y otro documento vigente, y que el pliego mande sobre el estudio previo
  (S3-06).
- Dejar «No aplica» los requisitos sobre proponentes plurales (S3-03).
- Leer los mensajes de modificación de la página del proceso (PRD §13).
- Reabrir una licitación publicada para añadir adendas (fuera del MVP).
- `DELETE` y reemplazar un documento (S2-08), que dejan la vigencia `retirado`.
- La interfaz (S2-09).

## HITL

- No es HITL-4: no toca `ia/**`, `lectores/**` ni `prompts/**`. `prompts/reglas/avisos.yaml` llega en el PR de
  planning y esta historia solo lo lee.
- Sin rutas protegidas.
