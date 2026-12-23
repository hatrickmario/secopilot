# Proposal: descomprimir-zip

Issue: [EBI-46](https://linear.app/ebis-lab/issue/EBI-46) · S2-02 · Sprint 2. Flujo:
[`docs/workflows/tender-management.md`, «Crear la licitación», paso 3](../../../docs/workflows/tender-management.md)
(adjuntar los pliegos) y [«Repositorio de documentos de empresa»](../../../docs/workflows/tender-management.md#repositorio-de-documentos-de-empresa).

## Why

FR-02 hace obligatorio descomprimir ZIP: tres procesos del dataset traen ZIP (uno con ZIP anidados y un `.xls`). Cada
archivo de dentro es un documento independiente con su ruta interna en el nombre, y lo que no se admite se rechaza con
mensaje sin parar el resto. Los ZIP pueden ser hostiles (ADR-008 §3.12 y §3.13).

## What Changes

- La subida común (`servicios/subida.py`, EBI-147) admite `.zip` en los dos orígenes: el borrador de una licitación y
  el repositorio de la empresa. El ZIP se guarda tal cual en S3 como documento contenedor y se encola su `lectura`.
- En la etapa `lectura` de un ZIP, el worker lo expande (`servicios/zip.py`, P4 del planning: fuera de `lectores/`):
  crea un documento por archivo admitido, con la ruta interna en el nombre, lo guarda en S3 y encola su `lectura`. Los
  ZIP anidados se expanden también, hasta el límite de anidamiento.
- Los archivos rechazados dentro del ZIP (formato, firma, tamaño, duplicado, ruta insegura, límites) se guardan con su
  causa y la API los devuelve en el documento ZIP.
- Límites de `prompts/umbrales.yaml` (ya existen): 1.000 entradas, 3 niveles, 2 GB descomprimidos y razón 100:1.
- Toda escritura sobre el borrador pasa por `escribir_en_borrador` (EBI-141): un ZIP que termina de expandirse en una
  licitación ya publicada no deja documentos.
- Fila `S2-02-zip` de comprobaciones locales y su rutina.

## Out of scope

- Leer el contenido de los archivos de dentro (S2-03, S2-04): aquí solo se crean y se encola su `lectura`.
- Convertir los formatos rechazados (RAR, `.doc`, `.xls`, `.xlsb`).
- Mostrar los rechazados en la interfaz (S2-09).

## HITL y rutas protegidas

No es HITL-4: la descompresión vive en `servicios/` (P4) y no cambia lo que lee el modelo. La fila
`S2-02-zip` de `eval/comprobaciones-locales.md` la deja el PR de planning. ADR-008 §3.15 ya lo recoge (PR de planning).
