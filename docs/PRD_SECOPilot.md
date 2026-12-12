# PRD — SECOPilot (MVP), versión corta autónoma

Los estados, permisos y reglas de publicación y revisión se detallan en el [flujo de licitaciones](workflows/tender-management.md).

| Campo | Valor |
|---|---|
| Versión | 1.6-autónoma, 2026-12-12 (completada en S0-09 con las decisiones del autor del 11 de diciembre) |
| Alcance del documento | Documento completo en sí mismo: no depende de ningún otro PRD. Contiene lo necesario para diseñar, construir y evaluar el MVP |
| Origen | Propuesta del TFM (`Propuesta_TFM_SECOPilot_V1.pdf`), cinco rondas de preguntas con el autor y contraste con 21 procesos reales (sección 12) |
| Estado | Borrador sin validar con un experto de dominio ni con usuarios |

**Cambios de la versión 1.6** (decisión del autor, 2026-12-11)

| Cambio | Secciones |
|---|---|
| Las adendas cargadas en el borrador de la licitación, antes de publicarla, se procesan como un documento vigente más: producen requisitos, y lo que choque con otro documento vigente es una contradicción (FR-10) que administración resuelve antes de publicar. Sigue fuera del MVP reabrir una licitación publicada para añadir adendas | 2, FR-06, 5.4, 5.5, 7.1, 9, 11, 12, 13 |
| Hay autorización para enviar al modelo por API los documentos reales del gold set; la anonimización de PII antes del envío se evalúa en un sprint final opcional, si hay capacidad | 8, 9 |
| La evaluación es reproducible en tres niveles: gold set público versionado (cualquiera, desde un clon limpio), gold set completo verificable con el manifiesto de cada corrida, y gold set anonimizado si la anonimización funciona | 7.1, 7.3 |
| El gold set usa documentos reales con datos personales. Esos documentos y sus anotaciones solo se guardan en local, en las máquinas del equipo: nunca en el repositorio, en la integración continua ni en servicios compartidos. El repositorio, las pruebas y las demostraciones usan solo documentos públicos y sintéticos (`SINT-`) | 1, 7.1, 7.3, 8, 9 |
| *S0-09 (2026-12-12).* El equipo de trabajo sigue en el alcance: se listan los perfiles exigidos para verificación humana y, solo si el pliego exige hojas de vida, se ofrece cargarlas y comprobarlas | 2, 5.1, 9, 10 |
| *S0-09.* Los ponderables se extraen y se clasifican, pero no se valoran | 2, FR-15, 5.2, 9, 10 |
| *S0-09.* Se comprueba quién firma: un revisor fiscal distinto del registrado o un representante suplente sin autorización | 5.3 |
| *S0-09.* Quedan fuera del MVP los documentos en otro idioma y la excepción de documentos técnicos no subsanables | 2 |
| *S0-09.* Los informes de evaluación de las entidades son referencia al anotar, no verdad | 2, 7.1 |
| *S0-09.* Para el gold set basta un proceso mayoritariamente escaneado. Regla 5 del §7.1 nueva; preanotación con el propio producto, anotación por par con el documento que sustenta el estado, confirmación en bloque de los datos del perfil y un solo perfil base con documentos reales | 7.1 |
| *S0-09.* Reanálisis tras enviar: una postulación enviada no se modifica; se abre una nueva versión | 3, FR-24, FR-29, 9 |
| *S0-09.* FR-11 se alinea con FR-32: las evidencias se buscan solo entre los archivos asociados al requisito | FR-11 |
| *S0-09.* Capacidad: 125 horas humanas (100 firmes y 25 variables), en lugar de «unas 65». Inventario de la carpeta local de procesos | 10, FR-05 |
| *S0-11 (2026-12-12).* Gold set inicial de 6 procesos (2 de desarrollo y 4 de prueba) de la carpeta local, que crece después del Sprint 5; perfiles por partición; RUP sintético en desarrollo; congelación de la partición de prueba el 3 de enero de 2027. Se quita la lista de procesos de `sample-dataset/` de la regla 6 | 7.1, 9 |

**Cambios de la versión 1.5** (decisión del autor, 2026-12-09)

| Cambio | Secciones |
|---|---|
| Se definen los flujos de administración y empresa. Administración prepara y publica licitaciones. Cada empresa gestiona su repositorio privado y sus postulaciones | 2, 3, D2, [Flujo de licitaciones](workflows/tender-management.md) |
| Administración busca la licitación por código en SECOP II, selecciona la ficha recuperada y adjunta los pliegos para crear el borrador | 3, FR-01, FR-28, D22 |
| Administración puede agregar, reemplazar y retirar documentos en el borrador. Para publicar, debe haber documentos vigentes, el procesamiento debe haber terminado y los requisitos pendientes deben estar resueltos. La ficha publicada queda en solo lectura | 3, [Flujo de administración](workflows/tender-management.md#flujo-de-administración) |
| Un agente comprueba los requisitos extraídos contra sus fuentes. Administración revisa los que queden pendientes y puede corregir la lista antes de publicar | FR-09, FR-20, FR-30, 5.6, D23 |
| Cada empresa puede asociar documentos reutilizables o nuevos a cada requisito, confirmar su postulación y consultar el análisis de brechas | 3, FR-31, FR-32, [Flujo de empresa](workflows/tender-management.md#flujo-de-empresa) |
| Se define la autenticación como requisito obligatorio para ambos roles. Las cuentas pueden iniciar y cerrar sesión, y el acceso respeta los permisos de cada rol y el aislamiento entre empresas | FR-27, FR-33, 8 |

**Cambios de la versión 1.4** (decisión del autor, 2026-12-08)

| Cambio | Secciones |
|---|---|
| El RUP entra en el MVP cuando la empresa lo aporta en PDF: sus indicadores y contratos se extraen del certificado y mandan sobre los calculados. Sin RUP se mantiene el cálculo desde los demás documentos de la empresa. Lo que no existe es acceso al sistema del RUP para consultarlo o descargarlo por internet | 1, 2, FR-03, FR-04, 5.3, 5.4, 5.7, 6, 7.1, 9, 10, 11, 13 |

**Cambios de la versión 1.3** (feedback del autor, 2026-11-25)

| Cambio | Secciones |
|---|---|
| Sin RUP en el MVP: el perfil se construye con documentos de la empresa, reales públicos y sintéticos (revisado en la versión 1.4) | 2, 5.3, 5.7, 7.1, 11 |
| Los procesos con adendas quedan fuera del MVP y pasan a la versión 2 | 2, 3, 4, 5.5, 7.1, 13 |
| Descomprimir ZIP pasa a Must | FR-02 |
| Reanálisis Must, en dos modos: por categorías y completo | 2, 3, FR-24, FR-29 |

**Etiquetas**

| Etiqueta | Significado |
|---|---|
| **[Decidido]** | Decisión del autor del TFM |
| **[Supuesto]** | Hipótesis razonable sin validar |
| **[Pliegos]** | Observado en los procesos reales de `sample-dataset/`. Es evidencia documental, no confirmación de un experto |
| **[Dominio-NV]** | Conocimiento de contratación colombiana aportado por el asistente y no validado |

**Glosario mínimo**

| Término | Significado |
|---|---|
| SECOP II | Plataforma de contratación pública de Colombia, donde las entidades publican sus procesos |
| Pliego / invitación pública | Documento con las reglas del proceso. En mínima cuantía se llama invitación pública |
| Adenda | Documento posterior que modifica el pliego |
| Habilitante | Condición que el proponente debe acreditar para que su oferta se evalúe. No da puntaje |
| Ponderable | Criterio que otorga puntaje |
| Subsanable | Requisito cuya falta puede corregirse después de presentar la oferta, dentro del plazo que da la entidad |
| RUP | Registro Único de Proponentes: certificado de la cámara de comercio con los indicadores financieros y los contratos ejecutados de la empresa. Los pliegos lo exigen. El MVP lo lee cuando la empresa lo aporta en PDF; no lo consulta en línea (sección 5.3) |
| RUT | Registro Único Tributario de la empresa |
| PyG | Estado de pérdidas y ganancias (estado de resultados) |
| UNSPSC | Clasificador de bienes y servicios con el que se codifican los objetos contractuales y la experiencia |
| SMMLV | Salario mínimo mensual legal vigente; unidad en que se expresan montos y experiencia |
| Mipyme | Micro, pequeña o mediana empresa. Los pliegos le dan umbrales más favorables |
| Proponente plural | Consorcio o unión temporal de varias empresas |
| Gold set | Conjunto de procesos anotados a mano contra el que se mide el sistema |
| Harness | Programa que ejecuta el sistema sobre el gold set y calcula las métricas |

---

## 1. Producto e hipótesis

SECOPilot recibe los documentos de un proceso de SECOP II y los documentos de una empresa. Extrae los requisitos, los contrasta con las evidencias y da a cada uno un estado explicado y citado. Muestra las brechas y una recomendación de participación derivada por reglas. La persona revisa, corrige y decide.

- **Usuario**: quien decide o prepara la participación de una empresa de tecnología, sea micro, pequeña, mediana o grande **[Decidido]**. El tamaño no cambia el flujo, pero sí algunos umbrales: los pliegos dan condiciones más favorables a las Mipyme (sección 5.3), que una empresa grande no puede usar.
- **Trabajo principal**: decidir pronto si vale la pena participar, con la lista de brechas como salida **[Decidido]**.
- **Prioridad del TFM**: rigor de evaluación, después aplicación, después memoria **[Decidido]**.
- **Valor esperado**: un análisis trazable y revisable que reduce el riesgo de pasar por alto un requisito. No se afirma ahorro de tiempo, porque no hay usuarios reales con quienes medirlo **[Decidido]**.

**Contexto y restricciones**

- Entrega del TFM: 5 de enero de 2027. Equipo: 2 ingenieros, 5 horas semanales cada uno más asistentes de IA; las horas pueden aumentar **[Decidido]**.
- Hay dos clases de datos **[Decidido]**:
  - **Públicos y sintéticos** (prefijo `SINT-` en los sintéticos): son los únicos que entran en el repositorio, las pruebas, la integración continua y las demostraciones. Pueden enviarse a servicios externos de IA.
  - **Reales del gold set**: documentos reales con datos personales y sus anotaciones. Solo se guardan en local, en las máquinas del equipo, fuera del repositorio (sección 7.1).
- No hay acceso al sistema del RUP para consultar o descargar la información por internet (API). El RUP solo entra cuando la empresa aporta su certificado en PDF; entonces el sistema extrae de él los indicadores y los contratos. El resto de la información de la empresa llega en documentos reales públicos y sintéticos: acta de constitución, certificado de existencia y representación legal, RUT, estados financieros (balance y PyG), certificados de experiencia, página web, certificaciones y similares **[Decidido]**.
- No hay acceso a un experto real en licitaciones: la validación de dominio se hará con un experto sintético, que no permite dar por validada ninguna regla **[Decidido]**.
- La elección de modelos, embeddings y almacenamiento se documenta durante la implementación; este documento no la fija.

**Hipótesis que el MVP debe poder responder**

| ID | Hipótesis | Métrica que la responde |
|---|---|---|
| H1 | El sistema extrae la gran mayoría de los requisitos sin inventarlos | Precisión y recall de extracción; exactitud de clasificación y atributos |
| H2 | El estado por requisito coincide con el de un anotador y casi nunca da un falso "Cumple" | Exactitud de estado; tasa de falsos "Cumple"; recall de "Cumple" |
| H3 | Las citas apuntan al fragmento que sustenta la conclusión | Precisión de citas; fundamentación |
| H4 | Cuando el sistema no sabe, lo dice | Calibración; comportamiento de abstención |
| H5 | Revisar la salida cuesta menos que analizar desde cero | Minutos de revisión frente a minutos de anotación manual (indicativo) |

---

## 2. Alcance

**Dentro**

- Procesos de tecnología en licitación pública, selección abreviada de menor cuantía y mínima cuantía.
- Documentos PDF (nativo o escaneado), DOCX y XLSX cargados por el usuario, y la página del proceso guardada desde SECOP II (HTML), que contiene el cuestionario electrónico **[Pliegos]**.
- Regla de precedencia entre proyecto y definitivo (sección 5.5) **[Pliegos]**. Las adendas cargadas en el borrador de la licitación, antes de publicarla, se procesan como un documento vigente más **[Decidido]**.
- Cuatro tipos de requisito **[Decidido]**: habilitantes, documentos obligatorios, criterios ponderables y especificaciones técnicas. Las especificaciones que el pliego acepta con una carta firmada se extraen pero no se contrastan (FR-16).
- Seis categorías: jurídica, financiera, técnica, experiencia, equipo de trabajo y documental.
- Dos roles en la interfaz, administración y empresa. Cada empresa tiene un repositorio y postulaciones propios. El proponente sigue siendo singular.
- Perfil de empresa: certificado RUP en PDF cuando la empresa lo aporta (opcional), acta de constitución, existencia y representación legal, RUT, balance, PyG, certificados de experiencia o contratos, certificaciones, página web, catálogo, tamaño empresarial (Mipyme) y, de forma opcional, documentos de personas del equipo. Con RUP, los indicadores financieros y los contratos de experiencia se extraen del certificado; sin él, los indicadores se calculan y los contratos se extraen de los demás documentos (sección 5.3).
- Reanálisis por categorías y completo, conservando las correcciones (FR-24, FR-29).
- Revisión humana con citas; harness de evaluación, gold set y API.

**Fuera, con salvaguarda**

| Excluido | Qué hace el producto |
|---|---|
| Adendas posteriores a la publicación de la licitación (versión 2, sección 13) | Una licitación publicada no se reabre para añadir adendas. El producto tampoco lee los mensajes de adenda de SECOP II ni enlaza cada modificación con el requisito que cambia. Aviso permanente: hay que comprobar en SECOP II si el proceso tiene adendas que no estén entre los documentos cargados |
| Consulta o descarga del RUP por internet | El sistema no se conecta al RUP: solo lee el certificado en PDF que cargue el usuario. Si no se carga, los requisitos que el pliego exige acreditar con el RUP se evalúan con los demás documentos de la empresa. Su resultado no se presenta como certificado, y el RUP aparece como documento que falta (sección 5.3) |
| Proponentes plurales | Avisa si el pliego tiene reglas para consorcios o uniones temporales; esas reglas quedan "No aplica". Cuando una condición no se cumple, la recomendación recuerda que participar en plural es una vía que el producto no analiza |
| Puntaje total, ranking, probabilidad de adjudicación, porcentaje global de confianza | No se muestra ninguno |
| Factores de desempate y evaluación de la oferta económica | No se valoran. Sus documentos aparecen en la lista de tareas de la oferta |

**Fuera, sin salvaguarda**

| Excluido | Motivo |
|---|---|
| Subasta inversa, concurso de méritos y acuerdos marco | Alcance. Parte de la compra pública de tecnología usa estas vías, lo que limita la representatividad de los resultados |
| Descarga automática desde SECOP II | El portal exige CAPTCHA; el usuario carga los documentos |
| Redacción o presentación de la oferta | Fuera del propósito del producto |
| Informes de evaluación como insumo del análisis | No existen cuando el usuario decide; solo sirven de referencia al anotar el gold set, no como verdad **[Decidido]** |
| Documentos en otro idioma **[Decidido]** | Alcance: los pliegos y los perfiles del MVP están en español |
| Excepción de documentos técnicos no subsanables **[Decidido]** | Alcance: el MVP aplica la regla general de subsanabilidad (sección 5.4) y no modela esa excepción |

**Deliberadamente simple en el MVP**

| Elemento | Cómo queda |
|---|---|
| Pendientes de revisión | Filtro de la tabla de requisitos, no una vista propia |
| Brechas | Filtro "Con brecha" y resumen, no una vista propia |
| Duplicados entre documentos | Sin fusión ni vista comparada: solo la regla de contradicción (FR-10) |
| Historial de cambios | Se guarda el último valor del sistema y el del usuario, no la serie completa |
| Exportación | La produce el harness; la interfaz no exporta |

Ninguna de estas simplificaciones interviene en las métricas de H1 a H5.

---

## 3. Flujo principal

La preparación y el análisis de una postulación ocurren dentro de SECOPilot. La presentación oficial de la oferta permanece fuera del alcance.

```mermaid
flowchart TD
    A[Administración busca el proceso por su código en SECOP II] --> B[Selecciona la ficha y adjunta pliegos y anexos]
    B --> C[SECOPilot crea el borrador y extrae requisitos con citas]
    C --> V[Un agente comprueba si la fuente respalda cada requisito]
    V --> D[Administración resuelve los requisitos pendientes]
    D --> P[Administración publica la licitación]
    P --> E[Empresa consulta la licitación publicada y sus requisitos]
    E --> F[Abrir postulación como borrador]
    R[Empresa carga su repositorio reutilizable] --> G[Asociar evidencias a cada requisito]
    F --> G
    G --> H[Guardar vínculos o subir evidencia para el requisito]
    H --> I[Enviar postulación para análisis interno]
    I --> J[Leer y contrastar solo evidencias asociadas]
    J --> K[Consultar resultados y brechas con citas]
```

1. **Administración.** Ingresa el código del proceso y consulta la ficha recuperada de la fuente oficial de SECOP II. Selecciona el proceso y adjunta los pliegos para crear un borrador privado. Después de la extracción, un agente verifica qué requisitos están respaldados por su fuente. Los que no pueda comprobar quedan pendientes de revisión humana. En el borrador se pueden agregar, retirar o reemplazar documentos, y confirmar o descartar requisitos pendientes de forma individual o en bloque. **Publicar licitación** requiere documentos vigentes, ningún documento en procesamiento o en cola y ningún requisito vigente pendiente. La ficha publicada queda en solo lectura.
2. **Empresa.** Carga documentos en un repositorio propio y consulta el catálogo de licitaciones publicadas. **Aplicar a esta licitación** abre o recupera un borrador de la empresa para ese proceso. Por requisito, la empresa puede asociar archivos del repositorio o cargar archivos nuevos y asociarlos directamente. Los nuevos archivos quedan también en el repositorio.
3. **Análisis.** **Confirmar e iniciar análisis** fija los requisitos y vínculos de la postulación y solicita el análisis de las evidencias asociadas. La empresa puede volver a consultar el resultado y su fuente. Los requisitos sin archivos asociados muestran «Sin evidencia». **Reintentar pendientes** vuelve a analizar los requisitos en estado «No analizado».
4. **Reanálisis tras enviar [Decidido].** Una postulación enviada no se modifica. La empresa abre una **nueva versión**, cambia evidencias y, al confirmar, se reanalizan las categorías cuya evidencia cambió, o todo si lo elige (FR-24, FR-29). Lo que no cambió conserva su estado y su versión de análisis. Los disparadores del lado de la licitación (documentos, presupuesto, fecha de cierre) no aplican después de publicar. «Solo lectura» fija requisitos y evidencias, pero permite confirmar o corregir un estado (FR-21).

**Vistas**. Listado y detalle de licitaciones, formulario de nueva licitación, repositorio de empresa y postulación con evidencias y brechas. Los fallos de lectura de un documento se muestran en el detalle sin invalidar los demás.

---

## 4. Requisitos funcionales

Las operaciones de FR-02 y FR-03 en la entrega actual se detallan en [documentos de la licitación](workflows/tender-management.md#documentos-y-requisitos) y en el [repositorio de empresa](workflows/tender-management.md#repositorio-de-documentos-de-empresa).

Todos son Must salvo indicación. Los identificadores se conservan entre versiones del documento. La columna H indica a qué hipótesis sirve. "Flujo" identifica los requisitos necesarios para completar el flujo principal.

| ID | Requisito | Reglas esenciales | Criterio de aceptación | H |
|---|---|---|---|---|
| FR-01 | Crear y listar licitaciones y postulaciones | Administración busca un proceso por código en la fuente oficial de SECOP II, selecciona la ficha y adjunta sus documentos. Cada empresa prepara una postulación independiente por licitación | Administración puede crear el borrador con el código y los documentos. Dos empresas pueden consultar postulaciones independientes para la misma licitación | Flujo |
| FR-02 | Cargar documentos del proceso y de la empresa | PDF, DOCX, XLSX y la página HTML del proceso. Sin duplicados por huella. Un ZIP se descomprime y cada archivo se trata como un documento independiente, con la ruta dentro del ZIP como parte de su nombre; un ZIP dentro de otro se descomprime también. RAR, .doc, .xls y .xlsb se rechazan con mensaje, también dentro de un ZIP | Un ZIP con tres archivos válidos y uno inválido produce tres documentos y un aviso con el nombre del inválido | Flujo |
| FR-03 | Gestionar documentos de la empresa | Cada documento tiene tipo, titular (la empresa o una persona del equipo) y las categorías que puede acreditar; el sistema los propone y el usuario los corrige. Tipos mínimos: acta de constitución, existencia y representación legal, RUT, certificado RUP, balance, PyG, certificado de experiencia o contrato, certificación, página web, catálogo, documento de persona | Cambiar un documento marca como desactualizadas sus categorías | Flujo |
| FR-04 | Confirmar datos estructurados del perfil | Ningún dato se usa en una regla sin confirmar. Origen visible: extraído del RUP o de otro documento (con su cita), calculado o introducido por el usuario. Incluye los indicadores financieros, los contratos de experiencia (sección 5.3) y el tamaño empresarial. Los datos extraídos del RUP también se confirman | Un dato sin confirmar deja el requisito "Incierto", no "Cumple" ni "No cumple" | H2 |
| FR-05 | Lectura con calidad por página | Calidad de 0 a 1. Bajo el umbral se marca como "Lectura deficiente". El localizador depende del formato. En PDF se usa página y zona, en DOCX se usa párrafo, fila o referencia de nota, en XLSX se usa hoja y rango y en HTML se usa el numeral del cuestionario o el encabezado. El 11 % de las páginas de la carpeta local de procesos son imagen y requieren OCR (556 de 5.051, en 20 procesos; el contraste de la sección 12 dio un 17 % sobre otro conjunto) **[Pliegos]** | Ningún requisito extraído carece de localizador | H1, H3 |
| FR-06 | Clasificar rol, versión y categorías de cada documento | Rol: pliego o complemento, anexo técnico, formato, estudio previo, adenda, cuestionario, otro. Versión: proyecto, definitivo o única. Además, las categorías de requisito que contiene; las usa el reanálisis por categorías (FR-29). Precedencia en la sección 5.5. El usuario puede cambiar todo. Una adenda cargada en el borrador es un documento vigente y produce requisitos. Avisa si hay reglas para plurales | Un documento marcado "Sustituido" no produce requisitos; un documento con rol "Adenda" cargado en el borrador sí los produce; cada documento muestra su rol, versión, categorías y si está vigente | H1 |
| FR-07 | Extraer requisitos estructurados | Solo de documentos vigentes. Una obligación verificable por requisito, salvo la experiencia, que es un requisito compuesto (5.3). Texto literal y localizador obligatorios; umbrales, fechas y unidades como valores. Se extrae además si el requisito es subsanable (5.4) | El 100 % de los extraídos tiene cita | H1, H3 |
| FR-08 | Clasificar por tipo y categoría | Regla de decisión del tipo en la sección 5.1 | Ningún requisito sin tipo o categoría; ambos editables | H1 |
| FR-09 | Editar, añadir y descartar requisitos | Administración puede revisar los requisitos del borrador, incluidos los validados automáticamente, y agregar los que falten. Todo cambio humano queda atribuido al usuario | Administración puede descartar una propuesta y registrar un requisito faltante con su fuente. El requisito añadido recibe un estado en el siguiente análisis | Flujo, H5 |
| FR-10 | Contradicciones entre documentos vigentes | Si dos documentos vigentes dan valores distintos para el mismo requisito y la precedencia no lo resuelve, el sistema no elige: "Incierto" con ambas citas | Un requisito contradictorio muestra los dos textos y sus fuentes | H2, H4 |
| FR-11 | Recuperar evidencias | Solo de los archivos que la postulación asocia al requisito (FR-32); asociación manual | Sin candidatas, el estado es "Sin evidencia", nunca "No cumple" | H2 |
| FR-12 | Validación determinista | Comparación numérica, vigencia por fecha, existencia de documento y experiencia compuesta. Reglas en la sección 5.3 | Mismos datos, mismo resultado; la operación es visible | H2 |
| FR-13 | Valoración interpretativa | Explicación, citas y confianza; solo se apoya en fragmentos recuperados | "Cumple", "No cumple" e "Insuficiente" llevan cita del requisito y de la evidencia | H2, H3, H4 |
| FR-14 | Asignar estado | Origen visible: Regla, IA o Usuario. Si regla e IA discrepan, "Incierto" | Cada requisito valorable tiene un estado de cumplimiento y uno de revisión | H2 |
| FR-15 | Criterios ponderables | Se extraen y se clasifican; en el MVP **no se valoran [Decidido]**. Sin suma de puntos. Llevan la marca "Debe ir en la oferta" porque no son subsanables, y sus documentos van a la lista de tareas de la oferta | Ningún ponderable aparece como bloqueante ni recibe estado de cumplimiento | H1 |
| FR-16 | Especificaciones técnicas | Se extraen y clasifican todas. Si el pliego las acepta con una carta o formato firmado, quedan "No valorable" con motivo "se acepta con carta" **[Pliegos]**. Solo se contrastan las que exigen un soporte con la oferta. En esas, el usuario puede declarar cumplimiento: sigue "Sin evidencia" con la marca "Declarado, sin soporte" | Las declaraciones y las aceptadas con carta tienen contadores propios | H1, H2 |
| FR-17 | Brechas (como filtro) | Requisitos valorables que no están en "Cumple" u "Obtenible", con criticidad, naturaleza (falta la condición o falta el documento) y qué falta | Orden por criticidad descendente | Flujo |
| FR-18 | Distribución por estado | Recuentos por estado, tipo y categoría; cobertura de requisitos como cifra secundaria | La suma de recuentos coincide con los requisitos valorables | Flujo |
| FR-19 | Recomendación por reglas | Sección 5.4; nunca la genera el modelo | Mismos estados, misma recomendación; sin porcentaje global | Flujo |
| FR-20 | Pendientes de revisión (como filtro) | Antes de publicar, los requisitos que el agente no pudo validar quedan pendientes. En el análisis de una postulación, se marcan los estados "Incierto" o "No analizado", la lectura deficiente, las brechas bloqueantes y los cambios de evidencia o texto | Administración puede filtrar los pendientes del borrador y la empresa puede identificar los casos que requieren revisión en su análisis | H4, H5 |
| FR-21 | Confirmar o corregir | Motivo obligatorio al corregir; el valor del usuario es el efectivo; se conserva el del sistema | No se guarda una corrección sin motivo | H5 |
| FR-22 | Visor de fuente | Toda cita abre el documento en su localizador | La cita abre la página u hoja correcta | H3, H5 |
| FR-24 | Reanálisis completo | A petición del usuario se repite todo el análisis: lectura, clasificación, extracción y valoración. Los requisitos se emparejan por texto literal y localizador y conservan sus correcciones, marcadas "Revisar de nuevo" si cambió su texto o su evidencia. Tras enviar la postulación, el reanálisis se hace sobre una nueva versión (sección 3, paso 4) | Un requisito sin cambios en sus fuentes conserva la corrección del usuario | Flujo |
| FR-26 | Harness de evaluación | Registra código, modelos, prompts y parámetros; analiza un proceso con varios perfiles | Informe con todas las métricas e intervalos, reproducible | H1–H5 |
| FR-27 | API | Las operaciones respetan el rol de la sesión autenticada (FR-33) y limitan el acceso de cada empresa a su propio repositorio y postulaciones. La cobertura del portal por el harness sigue pendiente | Dos perfiles contra un mismo proceso dan resultados independientes | H1–H5 |
| FR-28 | Datos generales mínimos | Se recuperan de SECOP II el nombre, la descripción, la referencia, la entidad, la fase, la fecha de cierre y el presupuesto oficial disponibles. En el borrador, administración puede corroborar y corregir la fecha de cierre y el presupuesto con el expediente. El presupuesto se usa para los umbrales expresados como porcentaje de él | La ficha se completa con los datos informados por la fuente. Cuando falta un dato, la ficha lo indica | H2 |
| FR-29 | Reanálisis por categorías | Al cargar, cambiar o quitar un documento, el sistema marca como desactualizadas las categorías asociadas a él (FR-03, FR-06) y propone reanalizarlas; el usuario puede añadir o quitar categorías. Solo se reextraen los documentos del proceso que cambiaron. Solo se revaloran los requisitos de las categorías elegidas; el resto conserva su estado. Las correcciones se conservan como en FR-24. Si cambia el presupuesto o la fecha de cierre (FR-28), se marcan todas las categorías; esos disparadores no aplican después de publicar. Tras enviar la postulación, el reanálisis se hace sobre una nueva versión (sección 3, paso 4) | Cambiar el PyG de la empresa marca "financiera"; tras reanalizarla, los requisitos de las demás categorías conservan su estado y su versión de análisis | Flujo |
| FR-30 | Consultar extracción y validación de la licitación | Después de la extracción, un agente comprueba si la fuente respalda el requisito y sus condiciones. El detalle muestra los documentos, las citas y el estado de revisión de cada propuesta | Una propuesta respaldada se distingue como validada automáticamente. Una propuesta sin respaldo suficiente queda pendiente para administración. Se pueden consultar las fuentes y reintentar lecturas fallidas en el borrador | Flujo |
| FR-31 | Guardar evidencias por requisito | Una postulación vincula empresa y licitación. Cada vínculo identifica requisito y documento de la misma empresa. Los archivos nuevos también se pueden reutilizar | Al volver a la postulación se conservan sus asociaciones y ninguna empresa puede leer evidencias de otra | Flujo |
| FR-32 | Enviar para análisis interno | Se fija el conjunto de requisitos y evidencias del borrador. El análisis usa solo archivos asociados y guarda el resultado por requisito | La empresa puede consultar el resultado al volver a iniciar sesión. Un requisito sin archivos muestra «Sin evidencia» | Flujo |
| FR-33 | Autenticar usuarios | Las cuentas de administración y empresa pueden iniciar y cerrar sesión. El acceso al catálogo, a sus fuentes y a las operaciones del portal requiere una sesión autenticada | Una cuenta con credenciales válidas puede iniciar sesión. Las credenciales inválidas no dan acceso. Tras cerrar sesión, el portal vuelve a requerir autenticación | Flujo |

---

## 5. Estados y reglas

### 5.1 Tipo y categoría de requisito

El tipo se decide por el efecto, en este orden: (1) otorga puntaje → criterio ponderable; (2) describe el bien o servicio a contratar → especificación técnica; (3) exige acreditar una condición de la empresa o de su equipo → habilitante; (4) exige entregar un documento sin acreditar con él una condición → documento obligatorio.

Los pliegos llaman "habilitante jurídico" a casi todo lo documental **[Pliegos]**; la clasificación sigue la regla anterior, no el título del pliego.

**Equipo de trabajo** (categoría nueva) **[Pliegos]**: perfiles exigidos con título, experiencia y certificaciones personales. Aparece como habilitante y como ponderable.

- La extracción y la clasificación son Must.
- **[Decidido]** Se listan los perfiles exigidos para verificación humana. Solo si el pliego exige hojas de vida se ofrece cargarlas y comprobarlas (Should); sin ellas, el estado es "Sin evidencia".
- Si el pliego pide los soportes solo al adjudicatario, el requisito es "No valorable" (compromiso de ejecución).

### 5.2 Estados

**Cumplimiento** (habilitantes, documentos obligatorios y especificaciones técnicas que exigen soporte)

| Estado | Cuándo | Qué hace el usuario |
|---|---|---|
| Cumple | La evidencia, vigente y del titular correcto, acredita todo el requisito | Nada |
| No cumple | Hay evidencia y contradice el requisito | Replantear la participación |
| Insuficiente | Hay evidencia relacionada que no acredita del todo (vencida, parcial, otro titular) | Corregir o completar |
| Sin evidencia | No se encontró nada pertinente | Conseguir o cargar el documento |
| Incierto | El sistema no puede determinarlo | Leer y decidir |
| No analizado | El análisis falló o no se ha ejecutado | Reintentar |

**Ponderables**: en el MVP se extraen y se clasifican, sin valorarse **[Decidido]**. Los estados Obtenible, Parcial, No obtenible, Incierto y No analizado quedan para cuando se valoren.

**Revisión** (eje independiente): Sin revisión requerida, Pendiente, Confirmado, Corregido, Revisar de nuevo.

**Aplicabilidad**: Aplica, No aplica, Por determinar (queda "Incierto"), No valorable. "No valorable" lleva uno de estos motivos:

| Motivo | Ejemplos **[Pliegos]** |
|---|---|
| Compromiso de ejecución | Obligaciones del contratista; soportes del equipo que solo aporta el adjudicatario |
| Depende de la oferta | Precio, apoyo a la industria nacional, ofrecimientos adicionales |
| Se elabora para la oferta | Carta de presentación, formatos del pliego, garantía de seriedad |
| Se obtiene para este proceso | Existencia y representación de menos de 30 días, antecedentes, parafiscales, certificación del fabricante dirigida a la entidad |
| Se acepta con carta | Especificaciones técnicas que el pliego da por cumplidas con un formato firmado |

Los "No aplica" y "No valorable" no tienen estado, no generan brechas y no entran en ningún denominador. Los dos motivos de documentos (se elabora, se obtiene) alimentan la **lista de tareas de la oferta** del resumen, con la marca "No subsanable" cuando corresponda.

**Estado efectivo**: el del usuario si lo corrigió; si no, el del sistema.

### 5.3 Reglas deterministas

- **Dato único bajo el umbral** (un indicador financiero): "No cumple".
- **Evidencia vencida** en la fecha de referencia: "Insuficiente". La fecha de referencia es la de cierre (FR-28); si falta, la del análisis.
- **Requisitos que el pliego acredita con RUP** **[Decidido]**. Los 11 procesos de licitación y selección abreviada leídos toman del RUP en firme los indicadores financieros y la experiencia **[Pliegos]**. El sistema no consulta el RUP en línea: lo lee cuando la empresa aporta el certificado en PDF. El MVP separa la **condición** (indicador o experiencia) del **documento** (RUP vigente y en firme, que es un requisito documental propio) y admite dos vías:
  - **Con RUP en PDF**. Los indicadores y los contratos se extraen del certificado, con cita, y el usuario los confirma (FR-04). La condición se valora con esos datos y no lleva la marca "Calculado, no certificado". El documento se valora con las reglas de existencia y vigencia.
  - **Sin RUP**. La condición se valora con los demás documentos de la empresa: indicadores calculados desde balance y PyG, y contratos extraídos de certificados. Puede dar "Cumple" si los datos están confirmados (FR-04) y lleva siempre la marca "Calculado, no certificado". El documento queda "Sin evidencia", con brecha "falta el documento". Por eso, sin RUP, la recomendación no llega a "Documentación lista" en un proceso que lo exige.
  - **Las dos fuentes a la vez**. Manda el RUP. Si además hay balance y PyG del mismo año y el indicador calculado no coincide con el certificado, el requisito queda "Incierto", con la marca "contradicción" y las dos cifras con sus citas; decide el usuario (FR-21). Dos valores coinciden si el calculado, redondeado a los decimales que muestra el RUP, es igual al certificado **[Supuesto]**. Lo mismo vale para un contrato que figura en el RUP y en un certificado de experiencia con valores distintos.
  - **RUP vencido o que no está en firme** en la fecha de referencia **[Supuesto]**. No manda: el documento queda "Insuficiente" (regla de evidencia vencida) y la condición se valora por la vía sin RUP.
  - **Año de la información financiera**. Se usa la del año que el pliego indica, sea la fecha de corte del RUP o el ejercicio de los estados financieros. Si no consta el año o la información es de otro, el indicador queda "Incierto".
  - **Qué trae el certificado**. Los dos RUP de `data/sample/empresas/` son PDF con capa de texto, de 62 y 106 páginas. Declaran la firmeza de la información y traen los indicadores financieros y organizacionales con su fecha de corte. De cada contrato traen el contratante, el valor en SMMLV y los códigos del clasificador de bienes y servicios en el tercer nivel; no traen el objeto ni la fecha de terminación. Es lo observado en dos certificados, no una validación de experto.
- **Quién firma [Decidido]**. Un documento firmado por un revisor fiscal distinto del registrado, o por un representante legal suplente sin autorización que conste, queda "Insuficiente" (evidencia de otro titular), con la cita de la firma y del registro. Si la firma o el registro no se pueden leer, "Incierto". Es una comparación de nombres y cargos: la hace una regla, no la IA.
- **Mínima cuantía**: no exige RUP ni indicadores financieros **[Pliegos]**; estas reglas no se ejercitan en esa modalidad.
- **Umbral como porcentaje del presupuesto oficial** (capital de trabajo, experiencia): se calcula con el presupuesto de FR-28; si falta, "Incierto".
- **Indicador indeterminado o umbral mal redactado en el pliego**: "Incierto". Las excepciones que el pliego declare (sin gastos de intereses, pasivo corriente cero) se extraen como condición del requisito.

**Experiencia como requisito compuesto** **[Pliegos]**. El requisito de experiencia se extrae como una unidad con subcondiciones, y se valida contra los contratos del perfil:

| Subcondición | Naturaleza |
|---|---|
| Número máximo (y mínimo) de contratos | Regla |
| Suma mínima, en SMMLV o como porcentaje del presupuesto. Puede ser fija o por tramos según el número de contratos aportados (por ejemplo, 75 % con 1 o 2 contratos y 100 % con 3 o 4) | Regla |
| Códigos UNSPSC exigidos y cuántos deben cubrirse | Regla |
| Antigüedad máxima y estado terminado o liquidado | Regla |
| Objeto igual o similar al del proceso | IA, por contrato y con cita |
| Umbral diferencial para Mipyme o empresas de mujeres | Regla, según el tamaño empresarial del perfil |

- Cada contrato del perfil tiene: contratante, objeto, códigos UNSPSC, valor, fecha de terminación, porcentaje de participación y el documento del que se extrajo. La IA extrae estos datos del RUP cuando se aporta y, si no, de certificados de experiencia o contratos; el usuario los confirma (FR-04).
- El RUP no trae el objeto ni la fecha de terminación de cada contrato. Las subcondiciones de objeto similar y de antigüedad y estado se valoran con el certificado de experiencia del mismo contrato, que el usuario empareja y confirma (FR-04); sin ese certificado quedan "Incierto" para ese contrato **[Supuesto]**.
- El RUP trae los códigos del clasificador de cada contrato; los certificados de experiencia no suelen traerlos **[Dominio-NV]**. Si un contrato no tiene códigos confirmados, la subcondición de códigos queda "Incierto" para ese contrato, y el usuario puede introducirlos.
- El sistema filtra los contratos elegibles y elige, dentro del tope, los de mayor valor. Si el umbral es por tramos, prueba cada tramo y se queda con la primera combinación que cumple. La operación muestra qué contratos y qué tramo usó.
- Si los tramos del pliego se solapan o dejan huecos, el requisito queda "Incierto".
- Si la suma no alcanza: "Insuficiente" con el déficit, porque el perfil puede estar incompleto. Si el usuario confirma que no tiene más contratos, lo corrige a "No cumple".
- El valor en pesos del certificado se convierte a SMMLV con el salario mínimo del año de terminación, y la conversión es visible. El RUP ya expresa el valor en SMMLV y se usa sin convertir.

### 5.4 Subsanabilidad, criticidad y recomendación

**Subsanable** es un atributo de cada requisito: Sí, No o No determinado. Se extrae del pliego. Cuando el pliego no lo dice, se aplica esta regla por defecto **[Pliegos]**, que todos los procesos leídos repiten: lo que no otorga puntaje es subsanable; no lo son los documentos que acreditan puntaje o desempate, la garantía de seriedad ni la oferta económica.

**Naturaleza de la brecha**:

- **Falta la condición**: la empresa no reúne lo exigido (estado "No cumple"). Subsanar no lo resuelve.
- **Falta el documento**: la condición puede cumplirse, pero no está acreditada ("Sin evidencia", "Insuficiente", "Incierto").

Criticidad, aplicando la primera condición que se cumpla:

| Criticidad | Condición |
|---|---|
| Bloqueante | Habilitante en "No cumple" (falta la condición) |
| Alta | Habilitante, documento obligatorio o especificación con soporte exigido en "Sin evidencia", "Insuficiente", "Incierto" o "No analizado" |
| Media | Ponderable en "No obtenible", "Parcial" o "Incierto" |
| Informativa | Requisito opcional no acreditado; "Declarado, sin soporte" |

Toda brecha cuyo requisito no es subsanable lleva la marca **"Debe ir en la oferta"**: si el documento no se presenta con ella, no hay segunda oportunidad.

Recomendación, aplicando la primera condición que se cumpla:

1. **No participar como proponente singular: condición no cumplida** — existe una brecha bloqueante. El texto recuerda que la participación en consorcio o unión temporal queda fuera del análisis.
2. **Documentación lista** — todos los habilitantes, documentos obligatorios y especificaciones con soporte exigido aplicables están en "Cumple".
3. **Participar con brechas por cerrar** — cualquier otro caso. Se indica cuántas brechas deben ir en la oferta y cuántas son subsanables.

Va con la lista de requisitos que la causan, el avance del análisis y el avance de la revisión. Lleva la marca "Preliminar" si hay brechas bloqueantes o altas sin revisar. No se muestra si el perfil está vacío.

**Aviso permanente**: el análisis mide preparación documental frente a los documentos cargados. No es un concepto jurídico y no garantiza la habilitación. No refleja las adendas que no estén entre los documentos cargados antes de publicar la licitación, ni analiza proponentes plurales. Cuando no se aporta el RUP, los datos que el pliego exige con él se calculan desde los documentos de la empresa y no están certificados. La subsanabilidad mostrada es la que declara el pliego, no una garantía de que la entidad la conceda.

### 5.5 Precedencia entre documentos

**[Pliegos]** Nueve de los 18 procesos revisados el 22 de noviembre traen proyecto y definitivo del mismo documento. Ocho de los 21 procesos tienen adendas que cambian umbrales o requisitos.

1. Un documento en versión **proyecto** queda "Sustituido" si existe su versión definitiva, y no produce requisitos.
2. El pliego o su complemento manda sobre el estudio previo. Si dos documentos vigentes del mismo rango se contradicen, aplica FR-10.
3. Si el pliego remite al cuestionario electrónico y la página del proceso no está cargada, el análisis muestra el aviso "Fuente faltante: cuestionario de SECOP II".
4. Un documento clasificado como **adenda** y cargado en el borrador es un documento vigente más **[Decidido]**: sus requisitos se extraen como los de cualquier documento. Si una adenda y otro documento vigente dan valores distintos para el mismo requisito, aplica FR-10 y administración lo resuelve antes de publicar. El sistema no enlaza la adenda con el requisito que modifica ni elige entre los dos textos (sección 13).
5. Una licitación publicada no se reabre para añadir adendas **[Decidido]**. Las adendas posteriores a la publicación, y las que SECOP II publica solo como mensaje, no entran en el análisis (sección 13).

El usuario puede cambiar el rol, la versión y la vigencia de cualquier documento; el análisis se marca desactualizado.

---

### 5.6 Revisión humana

En el borrador de una licitación, los requisitos comprobados por el agente se identifican como validados automáticamente. Administración resuelve las propuestas pendientes y conserva la facultad de revisar las ya comprobadas y de agregar las que falten. Un requisito pendiente impide la publicación.

En el análisis de una postulación se aplican estas reglas:

- **Entrada**: un requisito pasa a "Pendiente" por cualquiera de los cuatro disparadores de FR-20. El resto queda en "Sin revisión requerida", aunque el usuario puede confirmarlo o corregirlo igualmente.
- **Confirmar o corregir**: lleva a "Confirmado" o "Corregido". Corregir exige un motivo. Deshacer devuelve el requisito a su estado de revisión anterior.
- **Revisar de nuevo**: un requisito confirmado o corregido vuelve a pedir revisión si un reanálisis, por categorías o completo, cambia su texto o su evidencia. La corrección del usuario no se sobrescribe.
- **Prevalencia**: la corrección del usuario manda sobre el sistema y es la que cuenta en brechas, distribución y recomendación **[Decidido]**.

### 5.7 Información mínima que guarda el sistema

No es un esquema de base de datos; es lo que debe poder consultarse.

| Entidad | Atributos esenciales |
|---|---|
| Licitación | Código de SECOP II, nombre, referencia, descripción, entidad, fase, fecha de cierre, presupuesto, estado de lectura por documento y fecha de publicación |
| Postulación | Empresa y licitación, estado, fechas de envío y análisis, requisitos evaluados y documentos asociados a cada uno |
| Documento del proceso | Nombre (con la ruta dentro del ZIP si viene de uno), huella, rol, versión, vigencia, categorías, calidad de lectura por página |
| Requisito | Texto literal y enunciado normalizado; localizadores; tipo y categoría; obligatoriedad y condición; aplicabilidad y su motivo; subsanable; efecto del incumplimiento; umbral (magnitud, operador, valor, unidad); fechas exigidas; puntos máximos y tramos si es ponderable; subcondiciones si es de experiencia; marcas; origen (IA o usuario); estado y origen de la decisión de revisión |
| Documento de la empresa | Tipo, titular (empresa o persona), categorías que acredita, fechas de expedición y vencimiento, origen (real público o sintético) |
| Dato estructurado del perfil | Valor, origen (extraído del RUP, extraído de otro documento, calculado o introducido), confirmado o no, fragmento de procedencia |
| Contrato de experiencia | Contratante, objeto, códigos UNSPSC, valor en pesos y en SMMLV, fecha de terminación, porcentaje de participación, documento de procedencia (RUP o certificado) |
| Valoración | Estado de cumplimiento y de revisión; origen (Regla, IA o Usuario); explicación; citas; confianza si es de IA; operación si es de regla; motivo si la corrigió el usuario; versión del análisis y tipo de reanálisis (por categorías o completo) |

**Marcas** que pueden acompañar a cualquier estado: lectura deficiente, redacción ambigua, fuente faltante, contradicción, calculado no certificado, declarado sin soporte, debe ir en la oferta.

---

## 6. Comportamiento de la IA

| Capacidad | Naturaleza | Garantía |
|---|---|---|
| Lectura y OCR | Probabilística | Calidad por página; lo dudoso se marca |
| Rol, versión y categorías de cada documento | IA | Editable; la precedencia y las categorías a reanalizar se aplican por regla |
| Extracción, clasificación, atributos, subsanabilidad | IA | Texto literal y cita obligatorios; editable |
| Validación de requisitos antes de publicar | IA | Confirma solo las propuestas respaldadas por su fuente. Las dudas quedan pendientes para administración |
| Datos del perfil desde documentos, incluido el RUP en PDF (indicadores, contratos, tamaño) | IA | Cita del documento; no se usan sin confirmar |
| Recuperación de evidencias | IA | Solo del repositorio de la empresa |
| Comparaciones, vigencias, existencia, experiencia compuesta, coincidencia entre el RUP y el dato calculado | Regla | Reproducible; operación visible |
| Suficiencia no numérica, objeto similar y explicación | IA | Citas y confianza; nada fuera de los fragmentos |
| Criticidad, distribución, recomendación | Regla | Derivadas del estado efectivo |
| Confirmar, corregir, declarar | Usuario | Prevalece y queda atribuido |

- **Abstención**: "Incierto" ante redacción ambigua, documentos vigentes contradictorios, lectura deficiente, fuente faltante, confianza bajo el umbral, dato del perfil sin confirmar o dato del RUP que no coincide con el calculado. Entre "Cumple" e "Incierto", se elige "Incierto".
- **Confianza**: número de 0 a 1 que estima la probabilidad de que el estado coincida con el de un anotador experto. Al usuario se le muestra en tres bandas (alta, media, baja). Las bandas y el umbral de abstención se fijan con los procesos de desarrollo y se verifican con los de prueba. Las reglas no llevan confianza: muestran la operación realizada.
- **Documentos como datos**: un texto dentro de un documento que intente dirigir al sistema no altera el análisis.
- **Titular**: una evidencia de empresa cuyo titular no es la empresa del perfil no acredita. Una evidencia de una persona solo acredita requisitos de equipo de trabajo.
- **Extracción fiel**: se extrae lo que el documento exige, no lo que suele exigirse. El texto literal manda sobre el enunciado normalizado.
- **Fallos**: ante un fallo o una salida mal formada del modelo se reintenta; si persiste, el requisito queda "No analizado". Nunca se muestra un estado por defecto.
- **Texto ajeno**: los pliegos arrastran plantillas y manuales que no son requisitos del proceso **[Pliegos]**; un documento sin obligaciones para el proponente no produce requisitos.

---

## 7. Evaluación

### 7.1 Gold set

| Elemento | Objetivo | Mínimo defendible |
|---|---|---|
| Procesos | 10 (3 de desarrollo, 7 de prueba) | 6 (2 y 4) |
| Requisitos anotados | 500–700 | unos 300 |
| Perfiles | 4 base con 5 variantes | 3 base con 4 variantes |
| Pares requisito-perfil | 800–1.000; al menos 50 por estado | unos 500; al menos 30 por estado |
| Doble anotación a ciegas | 20–25 % de los pares | 15 % |

**Ubicación y datos [Decidido]**: el gold set contiene documentos reales con datos personales. Sus documentos, perfiles y anotaciones solo se guardan en local, en una carpeta fuera del repositorio que cada miembro del equipo indica en su configuración local. No se suben al repositorio, a la integración continua ni a servicios compartidos. Las corridas de evaluación sobre el gold set las ejecuta una persona en su máquina. Al repositorio solo llegan métricas agregadas, sin datos personales ni texto de los documentos. Los ejemplos del análisis de errores que se citen en el informe se anonimizan.

**Reproducibilidad en tres niveles [Decidido]**:

| Nivel | Quién lo reproduce | Qué se versiona |
|---|---|---|
| 1. Gold set público | Cualquiera, desde un clon limpio, con su propia clave de la API | Un subconjunto del gold set con pliegos públicos de SECOP II, perfiles sintéticos `SINT-` y sus anotaciones. El harness completo da métricas reales sobre ese subconjunto |
| 2. Gold set completo | El equipo, en local | El manifiesto de cada corrida: commit, hash de `prompts/`, modelo y parámetros, SHA-256 de cada archivo del gold set y resultados por par requisito-perfil con identificadores opacos, sin texto. Sin ver los datos, un tercero recalcula las métricas y comprueba con qué archivos se obtuvieron |
| 3. Gold set anonimizado | Cualquiera | Solo si la anonimización de PII (sección 8) funciona: el gold set anonimizado se publica y el nivel 2 pasa a ser reproducible por terceros |

El gold set público respeta las mismas particiones (desarrollo y prueba) y la misma fecha de congelación que el completo.

Reglas de construcción:

1. Guía de anotación escrita antes de anotar. Incluye la precedencia de la sección 5.5 (se anota el requisito vigente, no el del proyecto; de una adenda cargada se anotan sus requisitos y, si chocan con otro documento vigente, la contradicción) y la separación entre la condición y el documento RUP, con sus dos vías (sección 5.3).
2. Perfiles con y sin RUP en PDF, construidos con documentos reales públicos y sintéticos (sección 2); al menos un perfil base de cada clase. **Un solo perfil base lleva documentos reales [Decidido]**; los demás son sintéticos. Variantes controladas por perfil: cumple todo, falta un certificado, indicador bajo el umbral, certificado vencido, evidencia de otro titular, experiencia parcial, contratos sin los códigos UNSPSC exigidos, estados financieros de un año distinto al exigido, RUP vencido o sin firmeza, RUP que no coincide con los estados financieros.
3. La preanotación es la salida del propio producto, lanzada por una persona **[Decidido]**; la doble anotación se hace a ciegas, sin ver ninguna salida de modelo. El gold anota, por cada par requisito-perfil, el estado esperado y el documento del perfil que lo sustenta. El harness confirma en bloque los datos que el sistema extrajo del perfil e informa aparte de su exactitud.
4. Doble extracción completa, sin preanotación, de al menos un proceso de prueba.
5. Perfiles base distintos en desarrollo y en prueba. La partición de prueba no se usa para ajustar prompts, umbrales ni reglas; se congela en una fecha fijada y se ejecuta una sola vez, en la evaluación final. Los procesos usados en los PoC de los ADR pueden entrar en el gold set: esos PoC eligieron herramientas y no ajustaron el producto. Van a la partición de desarrollo cuando es posible, y el informe declara los que queden en la de prueba **[Decidido]**.
6. Composición **[Pliegos]**: al menos 7 de los 10 procesos son de licitación o selección abreviada, porque la mínima cuantía no tiene ponderables ni indicadores financieros. Al menos 1 mayoritariamente escaneado **[Decidido]** y 2 con proyecto y definitivo. Tener adendas no excluye un proceso **[Decidido]**: se anota frente a los documentos cargados, adendas incluidas.
   - Al descargar cada proceso hay que comprobar en su página si tiene mensajes de adenda que no estén entre los documentos descargados: el análisis no los refleja.
7. Las especificaciones técnicas se anotan por muestreo: hasta 30 por proceso. Un pliego real tiene entre 30 y 130, y sin tope dominarían el conjunto.
8. Los procesos de telecomunicaciones (conectividad) quedan fuera; los de desarrollo web y software se mantienen.

Un proceso real tiene entre 80 y 350 requisitos **[Pliegos]**, así que el objetivo de 500–700 se alcanza con el muestreo anterior. El mínimo de casos por estado para "No cumple" depende de las variantes de perfil, no de los pliegos.

**Composición inicial [Decidido, S0-11]**. Seis procesos de la carpeta local, el mínimo defendible de la tabla. Se citan solo por su identificador público de SECOP II; ningún documento entra al repositorio.

| Partición | Procesos | Perfiles |
|---|---|---|
| Desarrollo | CO1.NTC.10633812 y 10203660 (licitación y selección abreviada, con proyecto y definitivo) | SINT-B, con un RUP sintético en PDF y su versión escaneada |
| Prueba | CO1.NTC.7850126, 8064830, 9085292 y 8647934 (8647934 escaneado al 98 %; 8064830 solo con pliego definitivo) | El perfil base real y SINT-A |

- Los seis cumplen la regla 6: todos son licitación o selección abreviada, uno está mayoritariamente escaneado y cinco tienen proyecto y definitivo.
- **Reemplazos** si alguno falla al anotar: en prueba, 9004246 (selección abreviada, proyecto y definitivo, 19 % escaneado); en desarrollo, 9137344 o 9148478. 9148478 tiene adenda y avisos, y se declara si entra.
- **Crecimiento**. El gold set crece después del Sprint 5: los ingenieros exploran pliegos con la app SODA3 y los descargan a mano. Cada proceso nuevo cumple las reglas de esta sección y entra antes de la congelación; ninguno entra en la partición de prueba después de ella.
- **Congelación de la partición de prueba**: 3 de enero de 2027, al cerrar S7-07, antes de la ejecución final del 4 de enero. Deja dentro la doble anotación del Sprint 7 y un día para revisar el hash y corregir errores de anotación.
- **RUP en desarrollo**. Un PDF de RUP sintético (`SINT-`), con la estructura de los certificados reales de la carpeta local pero sin ningún dato real, y una versión escaneada del mismo para probar las dos rutas de extracción.
- **Lo que el plan de evaluación declara**: 9085292 trae un `.xls` dentro de un ZIP que FR-02 rechaza, así que las respuestas que dependan de él salen "Sin evidencia" y bajan el recall; es una pérdida esperada, no un fallo. Ninguno de los seis tiene adendas ni avisos de modificación, así que el MVP no se mide con adendas. Hay informes de evaluación de la entidad para 10633812, 7850126, 8064830 y 9085292, que se usan como referencia al anotar, no como verdad. Falta comprobar con los objetos de proceso de S0-07 que ninguno es de telecomunicaciones (regla 8).

**Limitaciones que el informe debe declarar**: los perfiles sintéticos son más limpios que los reales; dos o tres procesos de desarrollo son pocos para fijar umbrales con seguridad; con dos personas en el equipo, la doble anotación a ciegas es la única defensa frente al sesgo propio.

### 7.2 Métricas

Los objetivos son hipótesis **[Supuesto]**, no condiciones de entrega.

| Hipótesis | Métrica | Objetivo |
|---|---|---|
| H1 | Precisión y recall de extracción | ≥ 0,85 cada una |
| H1 | Exactitud de clasificación y de atributos (incluida la subsanabilidad) | ≥ 0,90 |
| H1 | Precedencia: requisitos con el valor vigente tras proyecto y definitivo | ≥ 0,90 |
| H2 | Exactitud del estado y macro-F1 por estado | Exactitud ≥ 0,80 |
| H2 | Tasa de falsos "Cumple" | ≤ 0,05 |
| H2 | Recall de "Cumple" | ≥ 0,70 |
| H2 | Recuperación de la evidencia correcta | ≥ 0,90 |
| H3 | Precisión de citas y fundamentación | ≥ 0,90 |
| H4 | Error de calibración (10 intervalos) | ≤ 0,10 |
| H4 | Proporción de "Incierto" y acierto sobre casos indeterminables | Se informa |
| H5 | Minutos de revisión frente a minutos de anotación manual | Se informa |
| Todas | Coincidencia entre dos ejecuciones idénticas | ≥ 0,95 |
| Todas | Coincidencia entre reanálisis por categorías y reanálisis completo tras el mismo cambio | Se informa |

- **Emparejamiento**: mismo documento y página u hoja, con solapamiento de texto de al menos la mitad, uno a uno. Divisiones y fusiones se informan aparte.
- **Intervalos**: al 95 %, por remuestreo a nivel de proceso, contando una vez los pares idénticos entre variantes.
- **Desglose**: por tipo de requisito y por tipo de página (texto nativo u OCR). Ponderables, equipo de trabajo y especificaciones técnicas se informan aparte.
- **Por etapas y de extremo a extremo**, para separar errores propios de heredados.
- **Unidad de evaluación**: el requisito y el par requisito-perfil, no el proceso.
- **Acuerdo entre anotadores**: kappa de Cohen sobre los estados (por debajo de 0,7 se revisa la guía y se reanota) y F1 entre anotadores sobre la extracción.
- **Falsos "Cumple"**: con unos 150 casos "Cumple", el objetivo de 0,05 solo puede afirmarse si la tasa observada ronda 0,02; si no, se informa el intervalo sin afirmar el objetivo.

### 7.3 Aceptación del MVP

1. Los requisitos Must de la sección 4 superan su criterio de aceptación.
2. El harness produce el informe completo sobre el conjunto de prueba de forma reproducible en una máquina del equipo, que es donde está el gold set, y deja el manifiesto de la corrida en el repositorio (sección 7.1).
3. El informe incluye un análisis de errores con los falsos "Cumple" revisados uno a uno.
4. Un tercero puede instalar y ejecutar el sistema y la evaluación con la documentación entregada: desde un clon limpio reproduce las métricas del gold set público, y recalcula las del gold set completo a partir de su manifiesto (sección 7.1).

Los objetivos numéricos son hipótesis del TFM: no alcanzarlos es un resultado que se informa, no un fallo de entrega.

---

## 8. Requisitos no funcionales mínimos

- **Reproducibilidad**: cada análisis y cada evaluación registra modelos, prompts, parámetros y versión del código.
- **Fiabilidad**: un fallo en un documento o requisito no invalida el resto.
- **Privacidad**: aviso visible de que el contenido se envía a servicios externos de IA y de que no deben cargarse documentos confidenciales. En el repositorio, las pruebas y las demostraciones solo se usan documentos públicos y sintéticos. Los documentos reales con datos personales del gold set solo se guardan en local (sección 7.1). Hay autorización para enviarlos al modelo por API en las corridas de evaluación **[Decidido]**. En un sprint final opcional, si hay capacidad, se evalúa anonimizar la PII antes de cada envío. Si se adopta, se mide con y sin anonimización sobre el conjunto de desarrollo, y la corrida final sobre el conjunto de prueba se hace con la opción elegida, para que las cifras del informe sean comparables.
- **Acceso**. Las operaciones y los documentos del portal se rigen por la autenticación de FR-33 y los permisos de FR-27.
- **Trazabilidad**: todo requisito, evidencia y valoración conserva su fuente y su origen.
- **Mantenibilidad**: prompts, umbrales y reglas versionados y separados del código de aplicación.
- **Observabilidad**: duración, errores, reintentos, tokens y coste por análisis.
- **Rendimiento**: procesamiento asíncrono; se mide e informa el tiempo por proceso. Un proceso real tiene entre 36 y 680 páginas **[Pliegos]**.

---

## 9. Riesgos y preguntas abiertas

| Riesgo | Mitigación |
|---|---|
| Falso "Cumple" | Preferencia por "Incierto"; métrica propia con recall mínimo |
| Requisito no extraído | Recall medido; alta manual; aviso de que la lista puede ser incompleta |
| Una propuesta confunde una mención con un requisito | El agente exige respaldo en la fuente y deja pendientes las propuestas que no puede comprobar. Administración puede revisar y descartar las propuestas del borrador |
| Ficha oficial con datos incompletos o de otra fase | La ficha muestra la entidad y la fase disponibles para identificar el proceso, e indica qué datos faltan. Administración puede cotejar el presupuesto y la fecha de cierre con el expediente |
| Umbral derogado por una versión definitiva | Precedencia (5.5); métrica propia |
| Proceso con adendas analizado como si no las tuviera | Una adenda cargada en el borrador se procesa como documento vigente y sus choques con el pliego salen como contradicción (FR-10). Si no se carga, o llega después de publicar, el producto no la detecta. Aviso permanente |
| Sin RUP, un indicador calculado difiere del certificado | Marca "Calculado, no certificado"; el RUP queda como brecha propia; "Incierto" si el año de los estados no coincide |
| Datos del RUP en PDF mal extraídos (certificados de más de 100 páginas, con decenas de contratos en tablas de texto) | Cita obligatoria y confirmación del usuario (FR-04); "Incierto" si no coinciden con los estados financieros |
| Contratos de experiencia sin códigos UNSPSC en el certificado | Subcondición "Incierto" y códigos introducidos por el usuario |
| Reanálisis por categorías que no detecta una dependencia entre categorías | Cambios de presupuesto o fecha de cierre marcan todas las categorías; el reanálisis completo siempre está disponible; métrica de coincidencia entre ambos |
| Umbral o fecha mal leídos | Valores editables con la página original a la vista |
| Recomendación leída como garantía | Sin porcentaje global; aviso permanente; causas visibles |
| Alcance superior a las horas del equipo | Si no alcanza: equipo de trabajo solo con extracción; después ponderables sin valoración; después gold set mínimo |
| Reglas de dominio sin validar | Etiquetas **[Pliegos]** y **[Dominio-NV]**; revisión de una hora con un profesional real |
| Sesgo de la preanotación | Doble anotación y doble extracción a ciegas |
| Fuga de datos personales del gold set (commit accidental, integración continua, lectura por un agente de desarrollo) | Carpeta fuera del repositorio; detección de secretos y datos en los commits; los agentes de desarrollo no tienen acceso a esa carpeta y solo reciben métricas agregadas |
| Exposición de evidencias entre empresas | Cada empresa solo puede consultar y asociar documentos de su propio repositorio a sus postulaciones |
| El HTML guardado contiene referencias a anexos o datos cargados dinámicamente | Se conserva el HTML original y se extrae el contenido ya guardado. Los anexos se cargan como documentos propios. Las citas abren la sección extraída como texto |

**Preguntas abiertas**

Resuelta en S0-09: una postulación ya analizada no se modifica; la empresa abre una nueva versión para cambiar evidencias y reanalizar (sección 3, paso 4).

1. Resuelta en S0-09: el equipo de trabajo se extrae y sus perfiles se listan para verificación humana; las hojas de vida se comprueban solo si el pliego las exige (sección 5.1).
2. ¿Se acepta "Abierto" como equivalente de "Publicado" en los candidatos?
3. Resuelta en S0-11: la partición de prueba se congela el 3 de enero de 2027, al cerrar S7-07 (sección 7.1).
4. Resuelta en S0-09: los ponderables se extraen y se clasifican, sin valorarse (FR-15).
5. Resuelta en S0-09: 125 horas humanas en total, 100 firmes y 25 variables (sección 10).
7. Resuelta en la versión 1.6: hay autorización para enviar al modelo por API los documentos reales del gold set. En un sprint final opcional, si hay capacidad, se evalúa anonimizar la PII antes de enviarla (sección 8).
6. Resuelta en la versión 1.4: se separa la condición del documento RUP. Con el RUP en PDF mandan sus datos; sin él, la condición puede dar "Cumple" con la marca "Calculado, no certificado" y el RUP queda como brecha (sección 5.3).

**Siguiente paso**: piloto de anotación de 30 requisitos sobre uno de los dos procesos de desarrollo (sección 7.1) por los dos ingenieros, para medir tiempo, acuerdo y validez de las reglas de la sección 5.

---

## 10. Prioridad y orden de recorte

La evaluación de habilitantes y documentos obligatorios no se recorta. Si el plazo no alcanza, se recorta en este orden:

1. Equipo de trabajo: extracción y lista de perfiles, sin comprobar hojas de vida.
2. Ponderables: ya están en extracción y clasificación, sin valoración (FR-15); no queda nada que recortar aquí.
3. Gold set al mínimo defendible (sección 7.1).

**Advertencia de viabilidad.** Hasta la entrega hay **125 horas humanas: 100 firmes y 25 variables [Decidido]**. El reparto por sprint y el orden de recorte detallado están en el plan de sprints, no en este documento. Solo el gold set mínimo puede consumir entre 40 y 50; es una estimación sin medir. El piloto de anotación de la sección 9 sirve para medirla antes de comprometer el alcance. La versión 1.3 quita trabajo (adendas) y añade trabajo:
- descomprimir ZIP y el reanálisis por categorías pasan a Must;
- los perfiles se construyen con documentos en lugar de un RUP sintético;
- hay que descargar 8 procesos nuevos.

La versión 1.4 añade la lectura del RUP en PDF (indicadores, contratos, vigencia y firmeza) y la regla de coincidencia con los datos calculados. Su coste no está medido.

---

## 11. Decisiones y supuestos

**Decisiones del autor**

| # | Decisión | Motivo |
|---|---|---|
| D1 | El trabajo principal es decidir si participar, con las brechas como salida | Es el momento de mayor valor y admite un análisis revisable |
| D2 | Administración y cuentas de empresa con repositorios y postulaciones aislados | Cada empresa prepara su postulación con sus propias evidencias sobre una licitación publicada |
| D3 | Cuatro tipos de requisito | Decisión del autor, asumiendo más horas y modelos de frontera |
| D4 | Proponente singular, con aviso para plurales | Reduce complejidad sin ocultar la limitación |
| D5 | Prioridad: evaluación, aplicación, memoria | Criterio del TFM |
| D6 | Dos ejes de estado (cumplimiento y revisión) y estado "Sin evidencia" | Un solo eje mezclaba cumplir con estar revisado |
| D7 | Distribución por estado en lugar de un porcentaje único de cobertura | Un porcentaje único se lee como probabilidad de quedar habilitado |
| D8 | El RUP entra cuando la empresa lo aporta en PDF y manda sobre lo calculado. Sin él, indicadores calculados y contratos extraídos de los demás documentos de la empresa. Si las dos fuentes no coinciden, "Incierto" (revisada en la versión 1.4) | Algunas empresas aportan el RUP en PDF; no hay acceso al sistema del RUP para consultarlo por internet |
| D9 | La corrección del usuario prevalece, con motivo obligatorio | Supervisión humana efectiva y auditable |
| D10 | Recomendación por reglas, sin porcentaje global de confianza | No podría calibrarse: los perfiles son sintéticos |
| D11 | Las correcciones se conservan al reanalizar, por categorías o completo; ambos modos son Must (versión 1.3) | No destruir trabajo humano; no repetir el análisis entero por un cambio acotado |
| D12 | No se afirma ahorro de tiempo | No hay usuarios reales para medirlo |
| D13 | Precedencia proyecto-definitivo dentro del alcance. Las adendas cargadas en el borrador se procesan como un documento vigente más; enlazarlas con el requisito que modifican y reabrir una licitación publicada quedan para la versión 2 (revisada en las versiones 1.3 y 1.6) | Reduce el alcance; enlazar adendas con requisitos es el punto más incierto |
| D14 | Equipo de trabajo como categoría; documentos de personas opcionales | Es habilitante en la mayoría de los procesos leídos |
| D15 | Criticidad según "falta la condición" o "falta el documento", con subsanabilidad | Los pliegos declaran subsanable lo que no da puntaje |
| D16 | Las especificaciones aceptadas con carta no se contrastan | Los pliegos las dan por cumplidas con un formato firmado |
| D17 | La página del proceso en SECOP II se acepta como documento | Los pliegos remiten al cuestionario electrónico |
| D18 | Experiencia como requisito compuesto; tamaño empresarial en el perfil | Topes, sumas, códigos y umbrales diferenciales |
| D19 | El usuario es una empresa de tecnología micro, pequeña, mediana o grande | Decisión del autor |
| D20 | Un ZIP se descomprime y cada archivo es un documento independiente (Must) | Los procesos publican anexos y formatos en ZIP |
| D21 | Reanálisis por categorías, según los documentos y metadatos identificados en la carga, además del completo | Decisión del autor |
| D22 | La ficha se recupera de SECOP II por código y administración adjunta los documentos del proceso | Evitar la transcripción manual de los datos de la licitación |
| D23 | Un agente valida los requisitos extraídos y deriva a administración los casos pendientes | Concentrar la revisión humana en las propuestas que no se pudieron comprobar |
| D24 | Ponderables extraídos y clasificados, sin valorar (S0-09) | Pocos casos valorables y alto coste para el tiempo disponible |
| D25 | Equipo de trabajo: perfiles listados para verificación humana; hojas de vida solo si el pliego las exige (S0-09) | Mantiene la categoría sin el coste de contrastar documentos de personas en todos los procesos |
| D26 | Quién firma se comprueba con una regla determinista (S0-09) | Es una comparación de nombres y cargos; las reglas van antes que la IA |
| D27 | Una postulación enviada no se modifica; se reanaliza en una nueva versión (S0-09) | Conserva el resultado enviado y hace trazable cada cambio de evidencia |

**Supuestos por validar**

| Supuesto | Cómo validarlo |
|---|---|
| Quien usa el producto es el responsable comercial o de licitaciones | Entrevista con 2 o 3 profesionales |
| Las seis categorías cubren los requisitos reales | Piloto de anotación |
| Separar la condición (calculada desde documentos) del documento RUP refleja cómo se evalúa el requisito | Norma vigente; experto |
| Un RUP vencido o sin firmeza no debe mandar sobre los datos calculados | Norma vigente; experto |
| Redondear a los decimales del RUP basta para decidir si un dato calculado coincide con el certificado | Procesos de desarrollo |
| El objeto y la fecha de terminación de un contrato del RUP pueden completarse con su certificado de experiencia | Construcción de los perfiles del gold set |
| Los certificados de experiencia y los estados financieros públicos bastan para construir perfiles realistas | Construcción de los perfiles del gold set |
| Las categorías asignadas a un documento en la carga bastan para decidir qué reanalizar | Coincidencia entre reanálisis por categorías y completo |
| La regla por defecto de subsanabilidad refleja cómo actúan las entidades | Experto; informes de evaluación |
| Los documentos que se elaboran u obtienen para la oferta deben quedar fuera de las brechas | Experto |
| El cuestionario de la página guardada es completo y estable entre procesos | Revisión de las páginas del dataset |
| La regla de decisión del tipo y la frontera entre "No cumple" e "Insuficiente" son aplicables sin ambigüedad | Acuerdo entre anotadores en el piloto |
| Umbrales de lectura y de confianza, y objetivos de las métricas | Procesos de desarrollo |

---

## 12. Contraste con pliegos reales

El 22 de noviembre de 2026 se revisaron 18 procesos de `sample-dataset/` (4 licitaciones, 7 selecciones abreviadas, 7 mínimas cuantías; 5.288 páginas), y el 24 de noviembre tres mínimas cuantías más, solo en sus invitaciones y cuestionarios. La lectura la hicieron asistentes de IA por modalidad, con comprobación de las citas clave. No intervino ningún experto, y los anexos técnicos, los estudios previos escaneados y los ZIP no se leyeron completos.

| Hallazgo | Evidencia | Cambio en esta versión |
|---|---|---|
| Las versiones y adendas cambian umbrales | Experiencia de 5.720 a 5.506 SMMLV entre proyecto y definitivo (CO1.NTC.8183227); de 347,74 a 283,30 (9527165); una adenda añade un habilitante (8535114) | Precedencia proyecto-definitivo (5.5); adendas a la versión 2 (sección 13). Desde la versión 1.6, las cargadas en el borrador se procesan como documento vigente (5.5) |
| Ocho de los 21 procesos tienen adendas | Seis con el documento descargado; en 8599982 y 8863458 solo como mensaje en la página (revisado el 25 de noviembre) | Exclusión de los ocho del gold set y 8 reemplazos (7.1). Desde la versión 1.6 no se excluyen |
| El equipo de trabajo es habilitante y ponderable | "Equipo de trabajo mínimo habilitante" con 10 perfiles (8183227); presente en unos 10 de 18 procesos | Categoría nueva (5.1), FR-03 |
| Lo no subsanable es el puntaje, no el habilitante | "No podrá rechazarse una propuesta por la ausencia de requisitos…"; los documentos de desempate "tampoco podrán ser subsanados" (9287390) | Subsanabilidad y criticidad (5.4) |
| Parte de los requisitos está en el cuestionario de SECOP II | "Remitir al cuestionario electrónico" (8843479); la página guardada lo contiene en los 18 procesos | FR-02, FR-05, FR-28 |
| La experiencia es un requisito compuesto | Tope de contratos, suma en SMMLV, códigos UNSPSC y umbral distinto para Mipyme en todos los procesos con RUP | Experiencia compuesta (5.3), FR-04 |
| El umbral de experiencia puede ir por tramos | 75 %, 100 % o 150 % del presupuesto según el número de contratos, con otra tabla para Mipyme (10386762, revisado el 24 de noviembre) | Experiencia compuesta (5.3) |
| Las especificaciones se aceptan con carta | "Se entenderá cumplido con la suscripción y presentación del Anexo…" (8863458) | FR-16, motivo "se acepta con carta" (5.2) |
| El 17 % de las páginas es imagen | 902 de 5.288; tres procesos casi enteros | FR-05, composición del gold set (7.1) |
| La mínima cuantía no tiene ponderables ni RUP | Selección por menor precio en los 7 procesos | Composición del gold set (7.1), 5.3 |
| Dos documentos vigentes pueden contradecirse | La invitación pide 3 años de experiencia al gerente de proyecto y el Anexo 6 pide 6 (10367218) | FR-10 |

---

## 13. Versión 2 (fuera del MVP)

**Adendas: enlace con el requisito modificado y adendas posteriores a la publicación.** Desde la versión 1.6, el MVP procesa las adendas cargadas en el borrador como un documento vigente más (sección 5.5). Quedan para la versión 2 reabrir una licitación publicada para añadir adendas y la regla diseñada hasta la versión 1.2, que se conserva para retomarla:

1. Una adenda modifica el documento vigente. Cada modificación se enlaza con el requisito que cambia, por numeral o por texto. El requisito toma el valor de la adenda, conserva la cita del texto anterior y recibe la marca "Modificado por adenda".
2. Entre adendas, manda la más reciente.
3. Lo que una adenda añade sin un requisito previo identificable se crea como requisito nuevo, con la marca "De adenda".
4. Un requisito modificado por una adenda pasa a revisión. Es un quinto disparador de FR-20.
5. Métrica: requisitos con el valor vigente tras las adendas. Gold set: al menos 2 procesos con adendas, tomados de los ocho de la sección 7.1.
6. Detección: las adendas pueden publicarse como documento o solo como mensaje en SECOP II. En la versión 2 hay que leer también los mensajes de la página del proceso.

**RUP en línea.** Consultar o descargar el RUP desde su sistema, sin que el usuario cargue el PDF. La lectura del certificado en PDF pasó al MVP en la versión 1.4 (sección 5.3).
