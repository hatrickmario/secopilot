# Spike S0-05 · Tiempo y fidelidad del OCR

Pregunta: ¿hay una configuración de PaddleOCR-VL 1.6 con una media de 75 s por página o menos en el Mac, contando el paralelismo? ¿Qué valor de `OCR_CONCURRENCIA_MAX` conviene? ¿Puede el OCR correr en segundo plano?

## Requisitos en el Mac

- `SECOPILOT_GOLD_DIR` en `.env` (usa `FIJACION DE INDICADORES.pdf`, `ESTUDIOS PREVIOS.pdf` y el pliego definitivo de CO1.NTC.10633812).
- `brew install llama.cpp tesseract tesseract-lang`.
- Pesos GGUF oficiales de PaddleOCR-VL 1.6 en `~/.cache/secopilot/modelos/paddleocr-vl-1.6` (o en `$SPIKE_PADDLE_GGUF_DIR`); ver `spikes/memoria/README.md` o la ficha `PaddlePaddle/PaddleOCR-VL-1.6-GGUF` en Hugging Face.
- Para Tesseract como en ADR-006 (`spa` best 4.1.0), `spa.traineddata` y `osd.traineddata` de `tesseract-ocr/tessdata_best` (etiqueta 4.1.0) en `~/.cache/secopilot/tessdata_best` (o en `SPIKE_TESSDATA`).
- `docs/spikes/ocr-comprobaciones.md` con las 15 comprobaciones, escrito y revisado **antes** de ejecutar.

## Ejecución

```bash
make spike-ocr
```

Escribe `docs/spikes/ocr.md`. El texto reconocido completo queda en `spikes/ocr/salidas/`, que no se versiona. PaddlePaddle va en un entorno aparte (`uv run --no-project`), fuera del lock del backend.
