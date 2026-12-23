# Proposal: ocr-segundo-plano

Issue: [EBI-48](https://linear.app/ebis-lab/issue/EBI-48) · S2-04 · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Crear la licitación»](../../../docs/workflows/tender-management.md) y
[«Repositorio de documentos de empresa»](../../../docs/workflows/tender-management.md#repositorio-de-documentos-de-empresa).

## Why

El 11 al 17 % de las páginas del dataset son imagen (PRD §12) y tres procesos son casi enteros escaneados. Hasta ahora
esas páginas quedaban «requiere OCR» sin bloques, así que sus requisitos no existían. ADR-006 eligió PaddleOCR-VL 1.6 y
el spike S0-05 lo midió en el Mac de referencia (10,4 s por página, `OCR_CONCURRENCIA_MAX` = 1).

## What Changes

- `lectores/ocr.py`: el `Protocol` `MotorOcr`, `MotorOcrDeterminista` para G1 a G3 (ADR-008 §3.11) y `MotorOcrHttp`,
  que llama al servidor local de OCR (P2).
- La etapa `lectura` de un PDF hace OCR de sus páginas sin texto, en segundo plano, con el semáforo
  `OCR_CONCURRENCIA_MAX`. Cada documento es su propio trabajo: los demás se leen y se extraen sin esperar.
- Las páginas leídas por OCR tienen bloques con localizador de página y zona, y su calidad se calcula con la regla de
  S2-04c.
- Caché por huella y propietario: el OCR de un documento ya procesado no se repite, y dos empresas no comparten
  resultados.
- Avance: páginas de OCR hechas sobre el total, por documento.
- La ejecución registra los segundos de OCR por página y las páginas en paralelo.
- Proyecto nuevo `ocr/` (uv propio, P12) con el servidor que arranca `make ocr` (lo deja el PR de planning).
- Fila `S2-04-ocr` de comprobaciones locales y su rutina.

## Out of scope

- Las tablas leídas por OCR con su estructura, la herencia de encabezados y las comprobaciones de tipo celda e
  identificador: pasan a EBI-135 (P9).
- La calidad y la marca «Lectura deficiente»: S2-04c.
- Gráficos sin rótulos. Cambiar de motor de OCR (revisión de ADR-006). OCR de páginas con una capa de texto degradada:
  se leen con su texto y S2-04c las marca.

## HITL y rutas protegidas

**HITL-4:** toca `lectores/**`. El PR lleva `## Evaluación local` con la fila `S2-04-ocr` en el Mac de referencia (48
GB) y `S1-06-extraccion` sin regresión. `make ocr` (`Makefile`) y la fila de `eval/comprobaciones-locales.md` los deja
el PR de planning. `ocr/` no es ruta protegida y no entra en el `uv.lock` del backend ni en la CI.
