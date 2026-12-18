# leer-pdf Specification

## Purpose

Leer un PDF con texto y guardar sus bloques con página, caja y orden, filas de tabla incluidas; marcar las páginas que requieren OCR (FR-05). Creada al archivar el change `leer-pdf` (EBI-66, S1-05, Sprint 1).

## Requirements

### Requirement: Bloques con localizador

La lectura de un PDF con texto SHALL producir bloques por página con su página y su caja, y SHALL conservar cada
fila de una tabla en un bloque propio (FR-05).

#### Scenario: Bloques por página

- **WHEN** termina la lectura de un PDF sintético de 3 páginas con texto y una tabla
- **THEN** hay bloques en las 3 páginas, cada uno con su página y su caja

#### Scenario: Fragmentos con su página

- **WHEN** se buscan entre los bloques 3 fragmentos fijados en la prueba
- **THEN** cada fragmento aparece como subcadena de un bloque de la página donde se escribió

#### Scenario: Filas de tabla sin intercalar

- **WHEN** se lee la página con la tabla
- **THEN** cada fila es un bloque propio que contiene el texto de sus celdas y ningún texto de otra fila

### Requirement: Páginas sin texto y lecturas fallidas

Una página sin texto SHALL quedar marcada «requiere OCR» sin bloques, y un PDF que no se puede leer SHALL dejar el
documento `error_lectura` con su causa sin afectar a los demás documentos.

#### Scenario: Página sin texto

- **WHEN** se lee un PDF con una página sin capa de texto
- **THEN** esa página queda marcada `requiere_ocr` y no tiene bloques

#### Scenario: PDF ilegible

- **WHEN** una licitación tiene un PDF corrupto y otro válido y se drena la cola
- **THEN** el corrupto queda `error_lectura` con su causa y el válido queda `procesado` con sus bloques
