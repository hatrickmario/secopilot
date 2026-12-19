# Reextraer los requisitos de un documento

## ADDED Requirements

### Requirement: Reextraer con relectura

Cuando administración pide reextraer los requisitos de un documento del borrador, el documento SHALL volver a leerse
desde su original guardado, y SHALL repetirse su extracción y su validación, solo para ese documento (FR-30, FR-02).

#### Scenario: Reextraer un documento

- **WHEN** administración pide reextraer los requisitos de un documento de un borrador con dos documentos procesados
- **THEN** ese documento se vuelve a leer desde su original y se vuelven a extraer y validar sus requisitos, y los trabajos del otro documento no se repiten

#### Scenario: Documento en procesamiento durante la reextracción

- **WHEN** administración intenta publicar mientras se reextrae un documento
- **THEN** el documento está `en_procesamiento` o `en_cola` y la respuesta es 409 con la condición `documentos_en_proceso`

### Requirement: Conservación por huella

La reextracción SHALL conservar la decisión de las propuestas cuya huella no cambia, sin duplicarlas. Las propuestas
que ya no aparecen SHALL conservarse sin contar. Si el texto leído cambia, las propuestas afectadas SHALL quedar como
propuestas nuevas (FR-30).

#### Scenario: Propuesta con la misma huella

- **WHEN** la reextracción vuelve a proponer el texto literal, en la misma unidad, de una propuesta confirmada y de una descartada
- **THEN** las dos conservan su decisión y su identificador, y no aparece ninguna propuesta duplicada

#### Scenario: Propuesta que ya no aparece

- **WHEN** la reextracción no vuelve a proponer una propuesta de la extracción anterior
- **THEN** la propuesta sigue en la lista con `en_ultima_extraccion` en falso, conserva su decisión y no cuenta para publicar ni la ven las empresas

#### Scenario: Texto leído distinto

- **WHEN** la relectura da otro texto para la unidad de una propuesta y el modelo la propone con el texto nuevo
- **THEN** la propuesta tiene otra huella, queda como propuesta nueva sin decisión, y la anterior deja de contar

### Requirement: Solo en borrador

Reextraer SHALL rechazarse en una licitación publicada, y una licitación publicada SHALL no reescribir nunca sus
requisitos (FR-01).

#### Scenario: Reextraer en una licitación publicada

- **WHEN** administración pide reextraer un documento de una licitación publicada
- **THEN** la respuesta es 409 con el problema `licitacion-publicada` y sus requisitos no cambian
