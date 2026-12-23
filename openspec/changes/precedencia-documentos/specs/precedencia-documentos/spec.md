# Precedencia entre documentos y avisos del borrador

## ADDED Requirements

### Requirement: Vigencia calculada

La vigencia de cada documento de una licitación SHALL calcularse con reglas de código a partir del estado actual de
la licitación. Un documento en versión proyecto SHALL quedar «Sustituido» solo si hay exactamente un documento de su
rol en versión proyecto y exactamente uno en versión definitivo, y la vigencia fijada por administración SHALL
respetarse (FR-06, PRD §5.5).

#### Scenario: Proyecto sustituido por su definitivo

- **WHEN** corre la precedencia sobre el juego de documentos `SINT-` ya clasificado, con un pliego en versión proyecto y su definitivo
- **THEN** el pliego en versión proyecto queda `sustituido`, el resto queda `vigente` y la extracción no recibe el documento sustituido

#### Scenario: Proyecto sin definitivo

- **WHEN** corre la precedencia sobre un documento en versión proyecto sin otro de su rol en versión definitivo
- **THEN** el documento sigue `vigente`

#### Scenario: Varias versiones de un mismo rol

- **WHEN** corre la precedencia sobre dos documentos con rol `anexo_tecnico` en versión proyecto y uno en versión definitivo
- **THEN** los tres siguen `vigente` y el borrador devuelve el aviso `versiones_ambiguas` con el rol `anexo_tecnico` en su detalle

#### Scenario: Vigencia fijada por administración

- **WHEN** administración fija en `vigente` la vigencia de un documento en versión proyecto y después corre la precedencia con su definitivo
- **THEN** el documento sigue `vigente`

#### Scenario: Adenda vigente

- **WHEN** el borrador tiene un documento con rol `adenda`
- **THEN** está `vigente`, la extracción lo recibe como cualquier otro documento vigente, sus propuestas no llevan una marca propia y el borrador no genera un aviso de adendas

#### Scenario: Resultado independiente del orden

- **WHEN** el pliego definitivo llega después de que el pliego en versión proyecto ya se extrajo
- **THEN** las vigencias y las propuestas que cuentan son las mismas que si los dos documentos hubieran llegado juntos

### Requirement: Propuestas de documentos no vigentes

Las propuestas de un documento que no está vigente SHALL dejar de contar sin borrarse, y el borrador SHALL indicarlo.
Un documento que pasa a vigente sin haberse extraído SHALL extraerse (FR-06).

#### Scenario: Documento sustituido con propuestas

- **WHEN** un documento que ya tenía propuestas extraídas pasa a `sustituido`
- **THEN** sus propuestas siguen en la lista con `documento_vigente` en falso, no cuentan para publicar ni las ven las empresas, y el borrador devuelve el aviso `propuestas_de_documento_no_vigente` con el documento en su detalle

#### Scenario: Documento que vuelve a estar vigente

- **WHEN** administración fija en `vigente` un documento sustituido que nunca se extrajo
- **THEN** se encola su extracción y sus propuestas cuentan al terminar

### Requirement: Avisos del borrador

El borrador SHALL devolver, como una lista de código y texto, los avisos de fuente faltante del cuestionario y de
reglas para proponentes plurales, buscando los términos de `prompts/reglas/avisos.yaml` en los documentos vigentes con
rol `pliego` (FR-06, PRD §5.5 regla 3).

#### Scenario: Fuente faltante del cuestionario

- **WHEN** un pliego vigente contiene «cuestionario» y ningún documento tiene rol `cuestionario`
- **THEN** el borrador devuelve el aviso `fuente_faltante_cuestionario` con el texto «Fuente faltante: cuestionario de SECOP II»

#### Scenario: Cuestionario adjunto

- **WHEN** un pliego vigente contiene «cuestionario» y un documento tiene rol `cuestionario`
- **THEN** el borrador no devuelve el aviso `fuente_faltante_cuestionario`

#### Scenario: Proponentes plurales

- **WHEN** un pliego vigente contiene «consorcio»
- **THEN** el borrador devuelve el aviso `proponentes_plurales` con el texto «El pliego tiene reglas para consorcios o uniones temporales; el análisis no las valora»

#### Scenario: Términos en un documento sustituido

- **WHEN** el único pliego que contiene «consorcio» está `sustituido`
- **THEN** el borrador no devuelve el aviso `proponentes_plurales`
