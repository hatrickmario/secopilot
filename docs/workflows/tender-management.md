# Flujo de licitaciones y postulaciones

Administración prepara y publica las licitaciones. Cada empresa consulta las licitaciones publicadas, prepara su postulación y analiza sus brechas. [Requisitos funcionales del PRD](../PRD_SECOPilot.md#4-requisitos-funcionales)

## Flujo de administración

```mermaid
flowchart TD
    Inicio["Consultar el catálogo"] -->|Nueva licitación| Buscar["Buscar el proceso por código en SECOP II"]
    Buscar --> Crear["Seleccionar la ficha y adjuntar los pliegos"]
    Crear --> Guardar["Guardar el borrador privado"]
    Guardar --> Validar["Extraer y validar requisitos"]
    Inicio -->|Borrador existente| Revisar["Consultar documentos y requisitos del borrador"]
    Inicio -->|Licitación publicada| Lectura["Consultar la ficha en solo lectura"]
    Validar --> Revisar
    Revisar -->|Cambios en documentos| Archivos["Agregar, reemplazar, retirar o solicitar otra extracción"]
    Archivos -->|Documentos nuevos, reemplazados o por releer| Validar
    Archivos -->|Documento retirado| Revisar
    Revisar -->|Ajustes en requisitos| Resolver["Confirmar, descartar, restaurar o agregar requisitos"]
    Resolver --> Revisar
    Revisar --> Listo{"¿Hay documentos vigentes y terminaron el procesamiento y la revisión?"}
    Listo -->|Sí| Publicar["Confirmar la publicación"]
    Listo -->|No| Revisar
    Publicar --> Lectura
    Publicar --> Disponible["Habilitar la consulta y la postulación de empresas"]
```

### Crear una licitación

1. Ingresar el código del proceso para recuperar la ficha oficial de SECOP II. La consulta aporta el nombre, la descripción, la referencia, la entidad, la fase, el presupuesto oficial y la fecha de cierre que estén disponibles. [Datos Abiertos de SECOP II](https://www.datos.gov.co/d/p6dx-8zbt)
2. Elegir la ficha que corresponde a los pliegos si la búsqueda devuelve varias coincidencias.
3. Adjuntar los pliegos y anexos y guardar la licitación como **Borrador** privado. La ficha debe indicar qué datos quedaron sin informar.

### Documentos y requisitos

- **Agregar documentos** para completar el expediente con archivos individuales o un ZIP. Los archivos admitidos de un ZIP cuentan como documentos independientes. Los duplicados se excluyen de la carga.
- **Reemplazar un documento** que se cargó por error o quedó desactualizado. Su versión anterior y los requisitos derivados de ella quedan fuera del borrador vigente.
- **Eliminar un documento** y confirmar su retiro. Sus requisitos quedan fuera del borrador vigente y de las condiciones de publicación, aunque ya estuvieran confirmados. Si era el último archivo, hay que adjuntar otro antes de publicar.
- **Reextraer requisitos** de un documento cuando falten requisitos o haya dudas sobre la extracción. La reextracción conserva las decisiones sobre los requisitos que siguen vigentes y evita duplicarlos.

### Validar requisitos antes de publicar

1. Tras la extracción, un agente debe comprobar si el documento respalda cada requisito y sus condiciones. Una mención a un documento solo cuenta como requisito si la fuente establece que el oferente debe presentarlo.
2. Consultar los requisitos y sus fuentes. Las propuestas comprobadas quedan **Validadas automáticamente**. Las que el agente no pueda comprobar quedan **Pendientes de revisión**.
3. Resolver los pendientes con **Confirmar** o **Descartar**. El descarte requiere un motivo. **Confirmar todos los pendientes** abarca la licitación completa y conserva las decisiones previas.
4. Si hace falta, revisar un requisito ya validado, devolver un descarte a pendiente con **Restaurar** o **Agregar requisito** con su cita y localizador. El requisito agregado por administración queda confirmado.

### Publicar la licitación

Para pasar de **Borrador** a **Publicada**, la licitación debe tener al menos un documento vigente, ningún documento vigente en cola o en procesamiento y ningún requisito vigente pendiente. Publicar deja la ficha, los documentos y los requisitos en solo lectura y habilita la consulta por parte de las empresas.

## Flujo de empresa

```mermaid
flowchart TD
    Inicio["Ingresar como empresa"] --> Catalogo["Consultar las licitaciones publicadas"]
    Inicio --> Repositorio["Gestionar documentos propios reutilizables"]
    Catalogo --> Ficha["Consultar la ficha, los documentos y los requisitos"]
    Ficha -->|Con requisitos activos| Postular["Abrir o retomar la postulación"]
    Postular --> Estado{"¿En qué estado está la postulación?"}
    Estado -->|Borrador| Evidencias["Asociar documentos del repositorio o subir evidencias por requisito"]
    Repositorio -.->|Documentos disponibles| Evidencias
    Evidencias --> Confirmar["Confirmar las evidencias e iniciar el análisis"]
    Confirmar --> Analisis["Contrastar los requisitos con las evidencias asociadas"]
    Analisis --> Resultado["Consultar el estado del análisis y sus resultados"]
    Estado -->|Enviada| Resultado
```

### Repositorio de documentos de empresa

- **Subir documentos** al repositorio privado para reutilizarlos en distintas licitaciones.
- **Reemplazar un documento** para actualizar también las asociaciones de las postulaciones en borrador.
- **Eliminar un documento** tras confirmar su retiro. El documento deja de estar disponible para nuevas asociaciones y se desvincula de los borradores. Las postulaciones ya enviadas conservan la evidencia original.

### Postulación de empresa

1. Consultar una licitación publicada y revisar sus documentos y requisitos activos. Si hay al menos un requisito activo, la empresa puede abrir su postulación. Cada empresa dispone de una postulación propia por licitación y puede retomarla después.
2. Asociar a cada requisito un documento del repositorio o subir uno desde la postulación. Los archivos nuevos quedan disponibles para reutilizarse. Quitar una asociación conserva el archivo en el repositorio.
3. Seleccionar **Confirmar e iniciar análisis**. La empresa debe poder identificar cuántos requisitos quedaron sin archivos y decidir si continúa. Al confirmar, se fijan los requisitos y las evidencias asociadas y la postulación queda en solo lectura.
4. Consultar el resultado por requisito, incluidas las brechas y sus fuentes. Los requisitos sin archivos asociados se identifican como **Sin evidencia**.
