# Spike S0-04 · Memoria y arranque del stack completo

Generado por `make spike-memoria` (2026-12-11 17:45). Equipo: Apple M5 Pro, **48 GB** de memoria unificada, macOS 27.2.1. **No es la máquina objetivo de 32 GB**: la memoria libre en 32 GB se estima abajo.

Huella física = `phys_footprint` de macOS, que incluye la memoria Metal/MPS (el RSS no la ve, ver `results/memory_probe.txt` del PoC de ADR-003). Muestreo cada 0,5 s.

## Decisión del autor (2026-12-12)

No hay un Mac de 32 GB disponible. El autor fija como **máquina de referencia** este Mac M5 Pro de **48 GB** y da por buena esta medición. Con ella, la puerta del issue se cumple: la memoria disponible mínima fue **10.17 GB** (fase «ocr»), por encima de los 10 GB pedidos, con el stack completo cargado y las apps del ingeniero abiertas (28.90 GB en uso en reposo). El margen es pequeño (0.17 GB), así que se mantiene `OCR_CONCURRENCIA_MAX` = 1 (ADR-008) y el OCR no corre a la vez que las consultas con reranker cuando la máquina va justa. Las estimaciones para 32 GB de la sección siguiente quedan como referencia histórica.

## Puerta

- Stack completo (suma de picos de huella física: proceso Python, OCR y VM de Docker): **18.05 GB**.
- Caída de la memoria disponible del sistema durante la corrida: 8.93 GB (de 19.10 GB en reposo con los contenedores arriba a 10.17 GB, fase «ocr»).
- Para dejar ≥ 10 GB libres en el Mac de 32 GB, macOS y el resto de apps abiertas pueden ocupar como máximo **3.95 GB** (contando la suma de picos) o 13.07 GB (contando la caída de memoria disponible). Aquí, en reposo, el sistema con las apps del ingeniero ocupaba 28.90 GB de 48 GB: con ese mismo uso la puerta **no** se cumpliría. Confirmarlo con el mismo comando en el Mac de 32 GB, con solo lo necesario abierto.
- OCR: correcto.
- Swap usado: 0.00 GB al inicio, 0.00 GB de máximo.
- Memoria Metal reservada por PyTorch (MPS) en el pico: 5.98 GB, incluida en el proceso Python.

Si la puerta no se cumple en el Mac de 32 GB, opciones para el issue de decisión (no medidas aquí): cargar bge-m3 y el reranker en float16 (cada modelo ocupa ~2,2 GB en float32); liberar la caché de MPS (`torch.mps.empty_cache()`) tras indexar; no correr el OCR a la vez que las consultas con reranker (por turnos, con `OCR_CONCURRENCIA_MAX` = 1); y limitar la memoria de la VM de Docker en Docker Desktop.

## Pico de memoria por componente

| Componente | Pico (GB) | Nota |
|---|---|---|
| Proceso Python: bge-m3 + bge-reranker-v2-m3 (mps) | 7.56 | huella física |
| OCR (PaddleOCR-VL 1.6, proceso aparte) | 4.97 | huella del proceso y sus hijos |
| VM de Docker (lo que la VM ocupa en el Mac) | 5.52 | huella de la VM |
| Contenedor mariadb | 0.13 | `docker stats`; en reposo 0.12 |
| Contenedor mlflow | 1.84 | `docker stats`; en reposo 1.84 |
| Contenedor qdrant | 0.28 | `docker stats`; en reposo 0.22 |
| Contenedor versity | 0.02 | `docker stats`; en reposo 0.01 |

Memoria disponible mínima por fase (GB):

| Fase | Disponible mínima |
|---|---|
| inicio | 18.98 |
| carga bge-m3 | 14.83 |
| carga reranker | 15.32 |
| lectura del pliego | 15.22 |
| indexado | 14.40 |
| consultas | 13.07 |
| ocr | 10.17 |
| fin | 15.61 |

## Tiempos

| Paso | Segundos |
|---|---|
| Carga de bge-m3 | 4.9 |
| Carga del reranker | 1.1 |
| Lectura y fragmentación del pliego (pdfplumber) | 3.6 |
| Indexado de 200 fragmentos (vectores + upsert) | 8.2 |
| 20 consultas con reranker (total) | 16.8 |
| OCR de 2 páginas (proceso aparte) | 68.6 |
| Consulta con reranker de 20 candidatos: mediana / máximo | 0.82 / 1.12 |

## Instalación en arm64

Python 3.12.13 (arm64). Versiones usadas:

- torch: 2.15.0
- sentence-transformers: 6.3.0
- transformers: 5.24.1
- qdrant-client: 1.20.0
- pdfplumber: 0.11.11
- psutil: 7.2.2

bge-m3 y bge-reranker-v2-m3 instalan y corren en Python 3.12 sobre arm64 con aceleración MPS. La instalación de PaddleOCR-VL la documenta S0-05.
