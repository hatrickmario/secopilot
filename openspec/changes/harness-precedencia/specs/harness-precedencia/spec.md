# Harness: partición dev, precedencia y OCR

## ADDED Requirements

### Requirement: Recorrer la partición dev

`python -m secopilot.harness.eval --conjunto dev` SHALL recorrer todos los procesos con gold de extracción en la
partición `dev` de la carpeta local del gold set, subir todos los documentos de cada proceso y escribir un informe por
proceso y otro de la partición, solo con valores agregados (FR-26).

#### Scenario: Dos procesos en dev

- **WHEN** se ejecuta con `--conjunto dev` sobre una carpeta sintética con dos procesos anotados en `dev/anotaciones/` y un archivo de pares `<código>__<perfil>.json`
- **THEN** se crea un borrador por proceso y repetición con todos los archivos de su `1-Pliegos/`, los pares se ignoran, y quedan `<fecha>-<código>.md` y `.json` de cada proceso y `<fecha>-dev.md` y `.json` con los dos

#### Scenario: Sin carpeta del gold set

- **WHEN** se ejecuta con `--conjunto dev` y la variable de la carpeta del gold set no está definida o la carpeta no existe
- **THEN** termina con código 1 y un mensaje que nombra la variable, sin crear ningún borrador

#### Scenario: Partición test

- **WHEN** se ejecuta con `--conjunto test`
- **THEN** termina con un error de uso que dice que la partición `test` solo se ejecuta en S8-02

#### Scenario: Conjunto y proceso a la vez

- **WHEN** se ejecuta con `--conjunto dev` y `--proceso`, `--pliego`, `--gold` o `--tramo`
- **THEN** termina con un error de uso

### Requirement: Precedencia por documento de origen

El informe SHALL dar la precedencia: de los requisitos del gold cuyo documento está en versión definitiva y tiene en
el proceso otro documento de su mismo rol en versión proyecto, la proporción cuya propuesta emparejada que cuenta
procede del definitivo y ninguna que cuenta del sustituido, con numerador y denominador y sin objetivo, medida sobre
todas las propuestas de la API (FR-26, H1).

#### Scenario: Precedencia aplicada

- **WHEN** el proceso sintético tiene un pliego en versión proyecto y su definitivo, con tres requisitos del gold en el definitivo, y las propuestas que cuentan de esos tres textos solo salen del definitivo
- **THEN** la precedencia es 3 de 3

#### Scenario: Requisito duplicado desde el sustituido

- **WHEN** una de esas tres propuestas cuenta también desde el documento en versión proyecto
- **THEN** la precedencia es 2 de 3 y el informe cuenta 1 requisito con propuesta del sustituido

#### Scenario: Propuesta del sustituido que no cuenta

- **WHEN** una de esas tres propuestas sale también del documento en versión proyecto, pero no cuenta porque está sustituido
- **THEN** la precedencia es 3 de 3 y el informe cuenta 1 propuesta del sustituido sin contar

#### Scenario: Sin proyecto y definitivo

- **WHEN** ningún rol del proceso tiene versión proyecto y versión definitiva
- **THEN** la precedencia sale como «no aplica», con denominador 0

### Requirement: Desglose por texto nativo y OCR

El informe SHALL desglosar la precisión y el recall de extracción por página con texto nativo o leída por OCR, y dar
los segundos de OCR por página y las páginas en paralelo de cada ejecución (FR-26, H1).

#### Scenario: Páginas nativas y de OCR

- **WHEN** el proceso sintético tiene requisitos del gold en páginas con texto nativo y en páginas leídas por OCR
- **THEN** el informe da precisión, recall, anotados y propuestas para `nativo` y para `ocr` por separado, y su suma coincide con el total

#### Scenario: Tiempos de OCR

- **WHEN** la ejecución registra segundos de OCR por página y páginas en paralelo
- **THEN** cada repetición del informe los recoge; sin páginas de OCR salen como `null`

### Requirement: Celdas de tabla leídas por OCR

El informe SHALL dar la proporción de celdas de tabla leídas por OCR con el valor correcto bajo el encabezado y en la
fila correctos, si el gold trae celdas anotadas, y contar aparte las que solo coinciden al quitar las tildes (S2-04).

#### Scenario: Celdas anotadas

- **WHEN** el gold trae cuatro celdas de una tabla de una página de OCR y la lectura da tres en su fila y bajo su encabezado, una de ellas con una tilde de más
- **THEN** la proporción de celdas correctas es 3 de 4 y el informe cuenta 1 con tildes distintas

#### Scenario: Gold sin celdas

- **WHEN** el gold no trae celdas
- **THEN** la métrica de celdas sale como «no medido»
