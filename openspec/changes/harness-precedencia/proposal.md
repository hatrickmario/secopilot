# Proposal: harness-precedencia

Issue: [EBI-102](https://linear.app/ebis-lab/issue/EBI-102) · S2-10 · Sprint 2 (lote 3, #2). PRD §7.2 (FR-26, H1).

## Why

El §7.2 del PRD pide la métrica de precedencia (requisitos con el valor vigente tras proyecto y definitivo) y el
desglose por página con texto nativo u OCR. Con S2-02 a S2-06, un proceso entra completo: el harness tiene que medirlo
así, con todos los documentos del proceso, y recorrer con un solo comando todos los procesos de la partición `dev` del
gold set.

## What Changes

- `python -m secopilot.harness.eval --conjunto dev`:
  - lee la carpeta local del gold set de la variable `SECOPILOT_GOLD_DIR` (la exporta el `Makefile`; los agentes nunca
    la leen);
  - recorre los procesos con gold de extracción en `dev/anotaciones/`;
  - por cada uno sube todos los archivos de `<código>/1-Pliegos/` (ZIP incluidos) a un borrador y espera a que se
    procesen, se extraigan y se validen;
  - escribe un informe por proceso y uno de la partición.
- El informe añade:
  - la **precedencia por documento de origen**, con su numerador y su denominador, sin objetivo: el 0,90 se comprueba
    en S3-08;
  - la precisión y el recall desglosados por página con **texto nativo u OCR**;
  - los **segundos de OCR por página** y las páginas en paralelo de cada ejecución;
  - la proporción de **celdas de tabla leídas por OCR** con el valor correcto bajo el encabezado correcto, o «no
    medido» si el gold no trae celdas.
- El modo de un proceso (`--proceso`, `--pliego`, `--gold` y `--tramo`, de `harness-v0`) no cambia.

## Out of scope

- Intervalos de confianza (S3-08). Estados frente a perfiles (S5-08). La partición `test`, que se ejecuta una sola vez
  en S8-02: `--conjunto test` se rechaza.
- Anotar el gold (S2-11) y el objetivo `make eval CONJUNTO=dev`, que deja el PR de planning (`S2-plan.md` §5.6).
