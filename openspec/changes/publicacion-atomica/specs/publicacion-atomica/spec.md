# Publicación atómica

## ADDED Requirements

### Requirement: Publicar y escribir en el borrador son atómicos

Cada escritura sobre una licitación en borrador (adjuntar, confirmar o descartar un requisito y confirmar los
pendientes) SHALL ocurrir entera antes de la publicación o no ocurrir. La publicación SHALL rechazarse si alguna
escritura se coló entre la comprobación de sus condiciones y el paso a `publicada` (FR-01, FR-20).

#### Scenario: Documento adjuntado mientras se publica

- **WHEN** administración publica un borrador y otra sesión adjunta un documento después de que la publicación
  comprobó sus condiciones y antes de que pase a `publicada`
- **THEN** el documento queda en el borrador y la publicación responde 409 `publicacion-no-permitida` con
  `cambios_concurrentes` en `condiciones_incumplidas`

#### Scenario: Publicación terminada durante una subida

- **WHEN** la licitación pasa a `publicada` mientras otra sesión está subiendo un documento, antes de que la subida
  guarde su fila
- **THEN** la subida responde 409 `licitacion-publicada` y no queda ni la fila del documento, ni su objeto en S3, ni
  su trabajo `lectura`

#### Scenario: Decisión sobre un requisito mientras se publica

- **WHEN** administración confirma o descarta un requisito, o confirma todos los pendientes, mientras otra sesión
  publica la licitación
- **THEN** o la decisión se guarda y la publicación responde 409 con `cambios_concurrentes`, o la publicación termina
  y la decisión responde 409 `licitacion-publicada` sin guardarse

#### Scenario: Nada posterior a la publicación

- **WHEN** se publica una licitación después de cualquiera de las carreras anteriores
- **THEN** la licitación no tiene documentos, decisiones ni trabajos creados después de su `publicada_en`

### Requirement: Una licitación publicada no reescribe sus requisitos

Ninguna extracción, validación, reintento ni reextracción SHALL borrar, reinsertar ni cambiar los requisitos de una
licitación publicada, para que las evidencias de las postulaciones sigan apuntando a ellos.

#### Scenario: Extracción sobre una licitación publicada

- **WHEN** termina un trabajo de `extraccion` o de `validacion` de una licitación que ya está publicada
- **THEN** sus requisitos conservan sus ids, textos y estados, y las evidencias de las postulaciones siguen vinculadas
