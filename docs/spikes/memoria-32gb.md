# Spike S0-04 · Memoria y arranque del stack completo

Generado por `make spike-memoria` (2026-12-11 13:55). Equipo: Apple M5 Pro, **48 GB** de memoria unificada, macOS 27.2.1. **No es la máquina objetivo de 32 GB**: la memoria libre en 32 GB se estima abajo.

Huella física = `phys_footprint` de macOS, que incluye la memoria Metal/MPS (el RSS no la ve, ver `results/memory_probe.txt` del PoC de ADR-003). Muestreo cada 0,5 s.

## Puerta

- Stack completo (suma de picos de huella física: proceso Python, OCR y VM de Docker): **16.04 GB**.
- Caída de la memoria disponible del sistema durante la corrida: 7.05 GB (de 18.95 GB en reposo con los contenedores arriba a 11.90 GB, fase «ocr»).
- Para dejar ≥ 10 GB libres en el Mac de 32 GB, macOS y el resto de apps abiertas pueden ocupar como máximo **5.96 GB** (contando la suma de picos) o 14.95 GB (contando la caída de memoria disponible). Aquí, en reposo, el sistema con las apps del ingeniero ocupaba 29.05 GB de 48 GB: con ese mismo uso la puerta **no** se cumpliría. Confirmarlo con el mismo comando en el Mac de 32 GB, con solo lo necesario abierto.
- OCR: correcto.
- Swap usado: 0.00 GB al inicio, 0.00 GB de máximo.
- Memoria Metal reservada por PyTorch (MPS) en el pico: 5.98 GB, incluida en el proceso Python.

Si la puerta no se cumple en el Mac de 32 GB, opciones para el issue de decisión (no medidas aquí): cargar bge-m3 y el reranker en float16 (cada modelo ocupa ~2,2 GB en float32); liberar la caché de MPS (`torch.mps.empty_cache()`) tras indexar; no correr el OCR a la vez que las consultas con reranker (por turnos, con `OCR_CONCURRENCIA_MAX` = 1); y limitar la memoria de la VM de Docker en Docker Desktop.

## Pico de memoria por componente

| Componente | Pico (GB) | Nota |
|---|---|---|
| Proceso Python: bge-m3 + bge-reranker-v2-m3 (mps) | 7.56 | huella física |
| OCR (PaddleOCR-VL 1.6, proceso aparte) | 4.98 | huella del proceso y sus hijos |
| VM de Docker (lo que la VM ocupa en el Mac) | 3.50 | huella de la VM |
| Contenedor mariadb | 0.17 | `docker stats`; en reposo 0.17 |
| Contenedor phoenix | 0.82 | `docker stats`; en reposo 0.82 |
| Contenedor qdrant | 0.50 | `docker stats`; en reposo 0.46 |
| Contenedor versity | 0.07 | `docker stats`; en reposo 0.07 |

Memoria disponible mínima por fase (GB):

| Fase | Disponible mínima |
|---|---|
| inicio | 18.71 |
| carga bge-m3 | 14.65 |
| carga reranker | 13.15 |
| lectura del pliego | 13.60 |
| indexado | 13.92 |
| consultas | 12.33 |
| ocr | 11.90 |
| fin | 17.03 |

## Tiempos

| Paso | Segundos |
|---|---|
| Carga de bge-m3 | 7.0 |
| Carga del reranker | 1.8 |
| Lectura y fragmentación del pliego (pdfplumber) | 3.7 |
| Indexado de 200 fragmentos (vectores + upsert) | 10.9 |
| 20 consultas con reranker (total) | 21.2 |
| OCR de 2 páginas (proceso aparte) | 31.3 |
| Consulta con reranker de 20 candidatos: mediana / máximo | 1.05 / 1.42 |

## Instalación en arm64

Python 3.12.13 (arm64). Versiones usadas:

- torch: 2.15.0
- sentence-transformers: 6.3.0
- transformers: 5.24.1
- qdrant-client: 1.20.0
- pdfplumber: 0.11.11
- psutil: 7.2.2

bge-m3 y bge-reranker-v2-m3 instalan y corren en Python 3.12 sobre arm64 con aceleración MPS. La instalación de PaddleOCR-VL la documenta S0-05.
