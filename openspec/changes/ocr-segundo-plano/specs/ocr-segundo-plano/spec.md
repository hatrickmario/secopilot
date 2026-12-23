# OCR en segundo plano

## ADDED Requirements

### Requirement: Páginas escaneadas con texto y localizador

La lectura de un PDF con motor de OCR SHALL leer por OCR cada página sin capa de texto y SHALL dejarle bloques con su
página y su zona, y una calidad entre 0 y 1 (FR-05).

#### Scenario: PDF con cuatro páginas imagen

- **WHEN** termina la lectura, con el motor de OCR determinista, de un PDF sintético con 4 páginas imagen
- **THEN** cada página tiene bloques con su texto, su página y su caja, y una calidad entre 0 y 1, y las 4 siguen en
  `paginas_requieren_ocr`, que dice qué páginas se leyeron por OCR

#### Scenario: Página escaneada degradada

- **WHEN** el motor de OCR devuelve para una página un texto con la mayoría de sus palabras ilegibles
- **THEN** esa página queda con una calidad por debajo del umbral y la marca «Lectura deficiente»

#### Scenario: Requisitos de una página escaneada

- **WHEN** se extraen con `ClienteSimulado` los requisitos de un PDF con una página imagen
- **THEN** los requisitos de esa página tienen su cita verificada contra el texto del OCR

### Requirement: OCR en segundo plano

El OCR SHALL correr dentro del trabajo de lectura del documento, sin bloquear los demás documentos, y el avance SHALL
mostrar las páginas de OCR hechas sobre el total (FR-05).

#### Scenario: Otros documentos sin esperar

- **WHEN** un borrador tiene un PDF escaneado y uno con texto, y el OCR del escaneado sigue en curso
- **THEN** el PDF con texto queda `procesado` con sus requisitos extraídos mientras el escaneado sigue
  `en_procesamiento`

#### Scenario: Avance del OCR

- **WHEN** se consulta el documento escaneado mientras el OCR ha terminado 2 de sus 4 páginas
- **THEN** su avance de OCR es 2 hechas de 4

#### Scenario: Fallo del motor de OCR

- **WHEN** el motor de OCR no responde durante la lectura de un documento
- **THEN** el motor reintenta la petición y, si se agotan sus intentos, el documento queda `error_lectura` con la
  causa `lectura:ocr_no_disponible` sin afectar a los demás

### Requirement: Caché por huella y propietario

El OCR de un documento con la misma huella y el mismo propietario SHALL no repetirse; dos propietarios distintos SHALL
no compartir resultados.

#### Scenario: Mismo documento en otra licitación

- **WHEN** administración adjunta el mismo PDF escaneado a una segunda licitación y se drena la cola
- **THEN** el motor de OCR no se llama otra vez y las páginas tienen los mismos bloques

#### Scenario: Mismo documento en dos empresas

- **WHEN** `SINT-A` y `SINT-B` cargan el mismo PDF escaneado en su repositorio
- **THEN** el motor de OCR se llama una vez por cada empresa

### Requirement: Tiempos de OCR en la ejecución

La ejecución SHALL registrar los segundos de OCR por página y el número de páginas en paralelo.

#### Scenario: Tiempos registrados

- **WHEN** termina la lectura del PDF con 4 páginas imagen
- **THEN** el registro de la ejecución muestra los segundos de OCR por página (no nulos y ≥ 0) y las páginas en
  paralelo (iguales a `OCR_CONCURRENCIA_MAX`)

### Requirement: Mismo OCR en el repositorio de la empresa

Un PDF escaneado del repositorio de la empresa SHALL pasar por el mismo OCR, con la misma calidad por página, y sus
fragmentos SHALL indexarse con su `owner_id` (FR-05).

#### Scenario: PDF escaneado de la empresa

- **WHEN** `SINT-A` carga el PDF con 4 páginas imagen y se drena la cola
- **THEN** sus páginas tienen los mismos bloques y la misma calidad que en una licitación y sus fragmentos se indexan
  con el `owner_id` de `SINT-A`
