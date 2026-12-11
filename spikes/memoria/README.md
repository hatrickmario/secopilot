# Spike S0-04 · Memoria del stack completo

Pregunta: ¿cabe el stack (contenedores, incluido MLflow (ADR-009), bge-m3, bge-reranker-v2-m3 y PaddleOCR-VL 1.6) en el Mac M5 Pro de 32 GB dejando al menos 10 GB libres?

## Requisitos en el Mac

- `make up-observabilidad`: los servicios sanos, incluido MLflow (ADR-009).
- `SECOPILOT_GOLD_DIR` en `.env` (usa el pliego definitivo y `FIJACION DE INDICADORES.pdf` de CO1.NTC.10633812).
- `llama-server` en el PATH: `brew install llama.cpp`.
- Pesos GGUF oficiales de PaddleOCR-VL 1.6 en `~/.cache/secopilot/modelos/paddleocr-vl-1.6` (o en `$SPIKE_PADDLE_GGUF_DIR`):

  ```bash
  D=~/.cache/secopilot/modelos/paddleocr-vl-1.6; mkdir -p $D
  for f in PaddleOCR-VL-1.6-GGUF.gguf PaddleOCR-VL-1.6-GGUF-mmproj.gguf; do
    curl -L -o $D/$f https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF/resolve/main/$f; done
  ```

bge-m3 y el reranker se descargan de Hugging Face la primera vez; PP-DocLayoutV3 lo descarga PaddleOCR.

## Ejecución

```bash
make up-observabilidad && make spike-memoria
```

Escribe `docs/spikes/memoria-32gb.md`. Mide la huella física (`phys_footprint`, que incluye la memoria Metal) cada 0,5 s. El OCR corre en un proceso aparte con su propio entorno (PaddlePaddle no entra en el lock del backend) y arranca `llama-server` como hijo, para atribuirle su memoria.
