# ocr/ · servidor local de OCR

PaddleOCR-VL 1.6 (ADR-006) detrás de HTTP, para el worker del backend (S2-04). Tiene su propio proyecto de uv
(PaddlePaddle no entra en el lock del backend) y la CI no lo instala.

## Requisitos en el Mac

- `brew install llama.cpp`.
- Pesos GGUF oficiales de PaddleOCR-VL 1.6 en `~/.cache/secopilot/modelos/paddleocr-vl-1.6`:

  ```bash
  D=~/.cache/secopilot/modelos/paddleocr-vl-1.6; mkdir -p $D
  for f in PaddleOCR-VL-1.6-GGUF.gguf PaddleOCR-VL-1.6-GGUF-mmproj.gguf; do
    curl -L -o $D/$f https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF/resolve/main/$f; done
  ```

PP-DocLayoutV3 lo descarga PaddleOCR en el primer arranque.

## Arrancar

En una terminal, llama-server (un hueco: `OCR_CONCURRENCIA_MAX` = 1):

```bash
D=~/.cache/secopilot/modelos/paddleocr-vl-1.6
llama-server -m $D/PaddleOCR-VL-1.6-GGUF.gguf --mmproj $D/PaddleOCR-VL-1.6-GGUF-mmproj.gguf \
  --host 127.0.0.1 --port 8080 --temp 0 -np 1
```

En otra, desde la raíz del repositorio:

```bash
make ocr                 # OCR_PUERTO=8765 por defecto; SECOPILOT_LLAMA_URL si llama-server está en otro sitio
curl http://127.0.0.1:8765/salud
```

Y el worker, con `SECOPILOT_MOTOR_OCR=http` (y `SECOPILOT_OCR_URL` si no es `http://127.0.0.1:8765`).

## Interfaz

- `POST /ocr`: el cuerpo es un PNG (la página a 300 DPI). Devuelve
  `{"bloques": [{"texto", "caja"}], "tablas": [{"html", "caja"}], "dpi": 300}`, con las cajas en píxeles.
- `GET /salud`: `{"estado": "ok", "version": "paddleocr-vl-1.6"}`.

Escucha solo en `127.0.0.1` y rechaza cuerpos de más de 128 MB. Si cambia el modelo o la pipeline de forma que el
resultado sea otro, hay que cambiar la versión aquí y `VERSION_HTTP` en `backend/src/secopilot/lectores/ocr.py`: es la
clave de la caché del backend.
