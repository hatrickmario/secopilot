# Pruebas pendientes del Sprint 1

## ADDED Requirements

### Requirement: Cita de otra página

Una propuesta del modelo que cita una página distinta de la que se le envió SHALL descartarse por cita no verificada,
y el evento de descarte SHALL llevar la página enviada y la que dijo el modelo (FR-08, ADR-009).

#### Scenario: Cita de otra página

- **WHEN** al extraer la página 1 de un pliego sintético el modelo propone un requisito cuyo texto está en la página
  2 y dice que es de la página 2
- **THEN** la propuesta no se guarda y el documento cuenta un requisito descartado

#### Scenario: Evento con la página enviada

- **WHEN** se descarta una propuesta que cita otra página
- **THEN** el evento `secopilot.cita_descartada` lleva `secopilot.pagina` con la página enviada y
  `secopilot.pagina_propuesta` con la que dijo el modelo, sin texto del documento

### Requirement: Lista de requisitos coherente con su total

La lista de requisitos de una licitación y su `total` SHALL salir de la misma lectura, de modo que las páginas
recorridas sumen el `total` y cada requisito traiga el nombre de su documento (FR-30).

#### Scenario: Páginas que suman el total

- **WHEN** administración recorre los requisitos de una licitación con `limite=1` hasta el final
- **THEN** el número de requisitos recibidos es igual al `total` de cada respuesta y todos traen `documento_nombre`

#### Scenario: Requisito sin documento

- **WHEN** el almacén tiene un requisito cuyo documento ya no existe
- **THEN** ese requisito no aparece en la lista ni cuenta en el `total`

### Requirement: Pruebas del harness rápidas y completas

La comprobación local SHALL aceptar la espera máxima como parámetro, y las métricas del gold SHALL tratar como
validadas las propuestas `confirmado` y desempatar por `orden`.

#### Scenario: Espera agotada en segundos

- **WHEN** una rutina de la comprobación local espera una ejecución que no termina, con una espera de 0,2 s
- **THEN** falla con «la ejecución no terminó al agotarse la espera» en menos de 2 s

#### Scenario: Propuestas confirmadas en las métricas del gold

- **WHEN** `metricas_gold` recibe una repetición con propuestas `confirmado` y `validado_automaticamente`
- **THEN** las dos cuentan en `validadas`

#### Scenario: Desempate por orden

- **WHEN** dos propuestas tienen el mismo solape con una anotación de su página
- **THEN** se empareja la de menor `orden`, y la otra queda sin anotación
