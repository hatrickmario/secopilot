# ADR-002: Selección de la base de datos relacional para el MVP

- **Estado:** Aceptado (2026-12-11)
- **Fecha:** 2026-11-26
- **Revisión:** 2026-12-12 (S0-14). Las cifras de escala y de latencia son referencias, no metas (ver «Valores de referencia»). 2026-12-11: la versión del servidor pasa de MariaDB 11.8 LTS a **MariaDB 12.3 LTS**. El motor elegido no cambia. Detalle en «Versión del servidor», dentro de «Decisión».
- **Responsables de la decisión:** Autor del TFM (pendiente de validación por la dirección del TFM)

> Leyenda de evidencia: **[Doc]** documentación oficial verificada · **[Ext]** fuente externa no oficial · **[PoC]** medido en este trabajo · **[Sup]** supuesto o valoración propia.

## Contexto

El MVP persiste información estructurada de **empresas** (datos societarios, estados financieros/P&L, productos y servicios, capacidades) y de **licitaciones públicas** (descripción, fechas, presupuesto, requisitos, CPV). Un sistema agéntico de IA consulta y relaciona ambas entidades para hacer un *gap analysis* y recomendar si participar. Un proceso previo ya extrae y normaliza los documentos (PDF, HTML, DOCX, XLSX), así que esta decisión cubre solo la capa de persistencia.

Restricciones: motor relacional y open source; despliegue en Docker en un equipo local con **2 núcleos y 4 GB de RAM**; Python como único lenguaje confirmado, sin framework ni ORM decididos; escala inicial de **50 empresas y 200 licitaciones**; **1 a 30 agentes** concurrentes; objetivo orientativo de **≤ 2 s** por consulta típica. La seguridad avanzada queda fuera de alcance.

## Factores de decisión

Criterios de exclusión (eliminatorios), aplicados en la investigación:
licencia open source verificada, imagen Docker oficial o mantenida, driver Python maduro, SQL relacional con transacciones ACID y FK, y ejecución viable en 2 CPU / 4 GB.

Criterios ponderados. Los pesos derivan de las prioridades del enunciado: el 80% recae en integridad, latencia, concurrencia y recursos.

| # | Criterio | Peso | Evidencia principal |
|---|---|---:|---|
| C1 | Integridad y corrección transaccional bajo concurrencia | 25 | PoC (tests I1–I4 y consistencia) + Doc |
| C2 | Latencia (p95/p99 y colas por sesión de agente) | 20 | PoC |
| C3 | Comportamiento concurrente (1–30 agentes, lectura y mixta, errores, degradación) | 20 | PoC |
| C4 | Consumo de CPU (sesiones por núcleo) | 8 | PoC |
| C5 | Consumo de memoria | 7 | PoC |
| C6 | Idoneidad funcional para el modelo y los agentes (acceso en red, JSON, extensibilidad) | 10 | Doc + Sup |
| C7 | Integración con Python | 5 | Doc + PoC |
| C8 | Operación y despliegue en Docker | 5 | Doc + PoC |

## Opciones consideradas

**Investigación y exclusiones.** **MySQL 8.4 LTS** (GPLv2 [Doc]) es viable pero comparte familia y motor (InnoDB) con MariaDB. En un cribado medido en reposo ocupó **487 MiB frente a 233 MiB de MariaDB** con el mismo buffer pool de 512 MB, por tener Performance Schema activo por defecto [PoC][Doc]. Se escogió MariaDB como representante de la familia por su menor huella y por su gobierno a través de una fundación. **CockroachDB** queda excluido: desde noviembre de 2024 su licencia es *source available*, no open source [Doc]. También se excluyen **YugabyteDB** y **TiDB** (distribuidos, sobredimensionados para 2 CPU / 4 GB) y **DuckDB** (orientado a OLAP, no a acceso transaccional concurrente) [Sup].

| Opción | Licencia | Arquitectura | Ventajas | Desventajas |
|---|---|---|---|---|
| **PostgreSQL 18.7** | PostgreSQL License, permisiva tipo BSD/MIT [Doc] | Servidor, un proceso por conexión, MVCC | Tipado estricto, JSONB indexable, FTS, ecosistema de extensiones (p. ej. pgvector), psycopg 3 con *wheels* | Más CPU por consulta en el PoC; READ COMMITTED por defecto permite *lost updates* si la aplicación hace read-modify-write sin bloqueo [Doc][PoC] |
| **MariaDB 11.8.9 LTS** | GPLv2 (servidor); conectores LGPL [Doc] | Servidor, un hilo por conexión, InnoDB MVCC | Mayor rendimiento por núcleo en el PoC; `innodb_snapshot_isolation=ON` por defecto detecta *lost updates* [Doc][PoC]; MariaDB Vector desde 11.8 [Doc] | ~100 MiB más de RAM que PostgreSQL; JSON sin tipo binario indexable; `mysqlclient` requiere compilar y es GPLv2 |
| **SQLite 3.46.1** | Dominio público [Doc] | Embebida en el proceso, WAL | Cero servidor, latencia mínima con un agente, `sqlite3` en la biblioteca estándar | Un único escritor a la vez [Doc]; sin acceso en red (los agentes deben compartir host y fichero); FK desactivadas por defecto; sin `DECIMAL` exacto (afinidad REAL) |

## Evidencia de evaluación

**Metodología del PoC** (reproducible en [`poc/`](poc/README.md)):
- **Modelo y SQL:** el mismo modelo lógico (10 tablas, mismas PK/FK/UNIQUE/índices) y el mismo SQL en los tres motores. Solo cambia la sintaxis del upsert.
- **Datos:** sintéticos y deterministas en dos escalas: **S1** (50/200, el tamaño real del MVP; 3.900 filas) y **S2** (×50: 2.500/10.000; 180.300 filas) para hacer visibles las diferencias.
- **Recursos:** BD y cliente fijados a **los mismos 2 núcleos** y a un presupuesto total de 4 GB.
- **Cargas:** cada agente es un hilo en bucle cerrado **sin tiempo de reflexión** (peor caso). Una sesión ejecuta **10 consultas de contexto**: perfil, financieros, productos+CPV, capacidades, benchmark sectorial, descubrimiento por solape CPV, licitación+requisitos, CPV de la licitación, *gap analysis* empresa×licitación y solape agregado. La carga mixta añade un upsert de la evaluación y, en el 10% de las sesiones, un update de la empresa.
- **Concurrencia:** 1, 5, 10, 20 y 30 agentes con conexión dedicada, más una variante de 30 agentes sobre un pool de 5 conexiones.
- **Medición:** 5 s de calentamiento, 20 s de medición y 3 repeticiones; CPU y RAM leídas de la API de Docker.

Resultados clave (S2, 30 agentes salvo indicación; latencias por **sesión de agente** de 10 consultas):

| Métrica [PoC] | PostgreSQL | MariaDB | SQLite |
|---|---:|---:|---:|
| Lectura: sesiones/s · p95 · p99 (ms) | 1.383 · 31,8 · 35,7 | **1.831 · 24,9 · 29,0** | 3.157 · 30,4 · 46,5 |
| Mixta: sesiones/s · p95 · p99 (ms) | 1.227 · 35,1 · 41,5 | **1.673 · 26,5 · 31,0** | 1.330 · 86,4 · 235,3 |
| Mixta: peor sesión (ms) | 76,5 | 89,6 | **2.037,7** |
| Caída de rendimiento lectura → mixta | −11% | −9% | −58% |
| 1 agente, lectura: p95 sesión (ms) | 1,80 | 1,27 | **0,48** |
| Pool de 5 conexiones (30 agentes, lectura): p95 (ms) | 6,8 | 4,6 | 3,9 |
| Sesiones/s por núcleo (lectura) | 692 | **916** | 1.580 (solo lectura) / 756 (mixta) |
| RAM de la BD en reposo con datos (MiB) | 139 | 318 | **~70** (estimación: proceso embebido menos el arnés) |
| RAM pico de la BD con 30 conexiones (MiB) | **265** | 361 | ~270 (estimación) |
| Ingesta de 180.300 filas (s) | 1,49 | 1,83 | **0,58** |
| Escritura, alta de agregado de empresa (tx/s, 1 cliente) | 1.588 | 913 | **3.067** |
| Tests de integridad I1–I4 + consistencia (S1 y S2) | Todos OK | Todos OK | Todos OK |
| RMW sin bloqueo, 30×100 (informativo) | 2.852 actualizaciones perdidas | 0 perdidas (11.407 reintentos, error 1020) | 0 perdidas (8.741 reintentos, *busy*) |
| Errores en la carga concurrente | 0 | 0 | 0 |

- **Objetivo de 2 s.** A escala MVP (S1) ninguna sesión supera los 2 s. El p95 de sesión con 30 agentes sin tiempo de reflexión es 9–16 ms en lectura y 12–34 ms en mixta. En S2 **solo SQLite** lo supera, con una sesión de 2,04 s en carga mixta causada por la serialización de escritores. Expectativa realista con PostgreSQL o MariaDB: **p95 < 50 ms por sesión completa y < 20 ms por consulta** incluso a ×50 de escala. Con pool de conexiones, menos de 10 ms.
- **Integridad.** Los tres rechazan FK y UNIQUE, revierten transacciones de forma atómica y conservan todas las escrituras concurrentes. SUM(runs) coincide con los upserts confirmados: entre 413.510 y 2.008.690 según motor y escala, con 0 huérfanos.
- **Diferencias de comportamiento** ante código de aplicación incorrecto (read-modify-write sin bloqueo):
  - PostgreSQL pierde actualizaciones en silencio, como corresponde a READ COMMITTED [Doc].
  - MariaDB 11.8 las detecta y aborta con el error 1020 [Doc].
  - SQLite las serializa.
- **CPU.** Con 2 núcleos, la CPU es el recurso que limita: los tres motores llegan a ~200% en saturación. La RAM no limita: ningún motor pasa del 10% de los 4 GB.

**¿Confirma la investigación?** Sí, en tres puntos:
1. SQLite destaca con un solo cliente o en lecturas, pero se degrada con escritores concurrentes [Doc → PoC].
2. PostgreSQL es el servidor con menos memoria.
3. MySQL 8.4 tiene una huella mayor que MariaDB por Performance Schema.

Contradice un supuesto: el modelo de un proceso por conexión de PostgreSQL **no** penaliza con 30 conexiones. Con pool rinde igual (1.399 frente a 1.383 sesiones/s); su menor rendimiento viene del coste por consulta.

**Matriz de decisión** (puntuación 1–5; total sobre 100):

| Criterio (peso) | PostgreSQL | MariaDB | SQLite |
|---|---:|---:|---:|
| C1 Integridad (25) | 5 | 5 | 3 |
| C2 Latencia (20) | 4 | 5 | 3 |
| C3 Concurrencia (20) | 4 | 5 | 3 |
| C4 CPU (8) | 3 | 5 | 4 |
| C5 Memoria (7) | 5 | 4 | 5 |
| C6 Idoneidad funcional (10) | 5 | 4 | 2 |
| C7 Python (5) | 5 | 4 | 5 |
| C8 Operación/Docker (5) | 4 | 4 | 5 |
| **Total** | **87,8** | **94,6** | **66,4** |

**Análisis de sensibilidad:**

| Escenario | PostgreSQL | MariaDB | SQLite | Ganador |
|---|---:|---:|---:|---|
| Base | 87,8 | 94,6 | 66,4 | MariaDB |
| Peso funcional/IA duplicado (C6 = 20, C2 = 10) | 89,8 | 92,6 | 64,4 | MariaDB |
| Más peso a recursos (C4 = C5 = 15; C2 = 10; C3 = 15) | 88,0 | 93,0 | 71,0 | MariaDB |
| Rendimiento puntuado como "cumple el objetivo de 2 s con margen" (C2 = C3 = 5 para ambos servidores) | **95,8** | 94,6 | 66,4 | PostgreSQL (por la mínima) |

SQLite queda último en todos los escenarios. Su límite de un único escritor y la falta de acceso en red chocan con el uso concurrente por agentes que pueden vivir en otros contenedores. MariaDB gana salvo que se ignoren las diferencias de rendimiento medidas, y en ese caso PostgreSQL gana por solo 1,2 puntos.

## Decisión

Se selecciona **MariaDB 12.3 LTS** (imagen oficial `mariadb:12.3`, motor InnoDB) como base de datos relacional del MVP.

Justificación:
1. Iguala a PostgreSQL en integridad (todos los tests superados) y su aislamiento por defecto es **más seguro ante *lost updates***, el error típico de código agéntico que lee y luego escribe.
2. Ofrece la **mejor latencia y el mejor comportamiento concurrente** entre los servidores: p95 entre un 22% y un 25% menor y rendimiento entre un 32% y un 36% mayor que PostgreSQL en S2, sin errores con 1–30 agentes.
3. Hace un **uso más eficiente de la CPU** (+32% de sesiones por núcleo), el recurso que realmente limita en una máquina de 2 núcleos compartida con la aplicación agéntica. La desventaja de memoria (~100 MiB más que PostgreSQL) es irrelevante dentro de 4 GB.

**Versión del servidor.** El PoC midió MariaDB 11.8.9 LTS, y con esa versión se tomó la decisión del 26 de noviembre. El 11 de diciembre de 2026 el autor fijó para el MVP la versión **12.3 LTS**. Desarrollo y pruebas usan la misma versión. Sobre 12.3 hay estos hechos documentados:
- Es la primera versión LTS después de 11.8. Su primera GA fue la 12.3.2, el 28 de mayo de 2026, y se mantiene hasta junio de 2029 [Doc].
- Mantiene `innodb_snapshot_isolation=ON` por defecto [Doc]. Por eso sigue valiendo la justificación 1: las transacciones read-modify-write concurrentes fallan con el error 1020 en lugar de perder actualizaciones.
- Cambios de la actualización que afectan a la aplicación [Doc]:
  - `CONVERSION` y `TO_DATE` pasan a ser palabras reservadas, así que no se usan como identificadores sin comillas.
  - Desaparecen las variables de sistema `big_tables`, `large_page_size` y `storage_engine`, que no deben aparecer en la configuración.
- Las funciones JSON ya no tienen el límite de 32 niveles de anidamiento, y existe el predicado `IS JSON` [Doc]. La falta de un tipo JSON binario indexable no cambia.

Las cifras del PoC no se han vuelto a medir con 12.3. Se toman como referencia del mismo motor y del mismo modelo de aislamiento, no como valores garantizados [Sup]. Cuando el entorno de desarrollo esté levantado con 12.3, se repite el PoC de [`poc/`](poc/README.md) con S1 y 30 agentes, en lectura y mixta. Si el p95 de sesión empeora más de un 25 % respecto a 11.8.9, o aparecen errores distintos del 1020, la versión se revisa. El umbral del 25 % es propio de esta revisión [Sup]. Volver a 11.8 LTS es barato: es el mismo motor y el mismo SQL.

### Valores de referencia

Decisión del autor (S0-14): la escala del PoC (**50 empresas, 200 licitaciones, de 1 a 30 agentes concurrentes**) y el objetivo de **≤ 2 s** por consulta son **referencias** que sirvieron para comparar motores. No son metas del producto. Las metas las fija el PRD: §8 pide procesamiento asíncrono y medir e informar el tiempo por proceso. Si el PRD y este ADR discrepan, manda el PRD. Los valores se revisan al final de cada sprint con lo medido en el entorno de desarrollo, y cualquier cambio se registra en una revisión de este ADR.

**Alternativa documentada:** PostgreSQL 18 queda como segunda opción técnicamente válida y prácticamente empatada si el rendimiento se trata solo como requisito de umbral. Revertir la decisión cuesta poco: el PoC usa el mismo SQL en ambos motores salvo el upsert.

## Consecuencias

**Positivas**
- Margen de rendimiento de dos órdenes de magnitud sobre el objetivo de 2 s a escala MVP, y holgura de ×50 en volumen de datos.
- Huella moderada (~320 MiB en reposo, ~360 MiB con 30 conexiones), dentro de 4 GB junto a la aplicación.
- Licencia GPLv2 sin restricciones prácticas para usarlo como servidor independiente sin redistribuirlo; versión LTS mantenida hasta junio de 2029 [Doc].

**Negativas y riesgos**
- **Reintentos obligatorios:** con `innodb_snapshot_isolation=ON`, las transacciones read-modify-write concurrentes pueden fallar con el error 1020 y la aplicación debe reintentarlas. Mitigación: preferir escrituras atómicas (`UPDATE … SET x = x + 1`, `INSERT … ON DUPLICATE KEY UPDATE`) o `SELECT … FOR UPDATE`, todas validadas en el PoC sin reintentos, más un decorador de reintento [Doc][Ext].
- **Driver Python:** `mysqlclient` (C, el más rápido y el usado en el PoC) requiere compilación y es GPLv2. Si se fuera a distribuir la aplicación con otra licencia, conviene usar PyMySQL (MIT) o MariaDB Connector/Python (LGPL) y volver a medir. SQLAlchemy soporta los tres mediante el dialecto `mariadb` [Doc].
- **JSON:** MariaDB valida JSON pero no tiene un tipo binario indexable como JSONB. Si los agentes necesitan consultar atributos semiestructurados, habrá que indexarlos mediante columnas generadas. Si se llega a requerir búsqueda vectorial, MariaDB Vector (desde 11.8) cubre el caso básico, pero el ecosistema de pgvector es más maduro: revisar esta decisión si la búsqueda semántica en BD pasa a ser central [Sup].
- **Conexiones:** usar un **pool de 5–10 conexiones** en lugar de una por agente. En el PoC reduce el p95 de sesión de 24,9 a 4,6 ms con el mismo rendimiento.

**Limitaciones de la evidencia**
- El PoC se ejecutó con MariaDB 11.8.9 y la versión elegida es la 12.3. No hay medida propia de 12.3 hasta que se repita el PoC (véase «Versión del servidor»).
- Mediciones en Apple Silicon (arm64) con Docker Desktop: el coste de `fsync` en la VM no representa un SSD físico y los valores absolutos pueden variar en x86.
- Cliente Python (GIL) compartiendo núcleos con la BD.
- Configuración proporcional, no optimizada a fondo para ningún motor.
- Carga sin tiempo de reflexión: con la latencia real de un LLM entre consultas, la presión sobre la BD será mucho menor y las diferencias aún menos relevantes.

## Referencias

1. PostgreSQL License. https://www.postgresql.org/about/licence/
2. PostgreSQL 18.7 Release Notes. https://www.postgresql.org/docs/18/release-18-7.html
3. PostgreSQL — Transaction Isolation. https://www.postgresql.org/docs/current/transaction-iso.html
4. MariaDB Licensing FAQ. https://mariadb.com/kb/en/licensing-faq/
5. MariaDB 11.8 LTS Released. https://mariadb.org/11-8-lts-released/
6. MariaDB Error 1020 / `innodb_snapshot_isolation`. https://mariadb.com/docs/server/reference/error-codes/mariadb-error-codes-1000-to-1099/e1020
7. Percona — MariaDB's Snapshot Isolation (análisis crítico) [Ext]. https://www.percona.com/blog/mariadbs-snapshot-isolation-a-fix-that-breaks-more-than-it-fixes/
8. Imágenes oficiales Docker: https://hub.docker.com/_/mariadb · https://hub.docker.com/_/postgres
9. SQLite Copyright (dominio público). https://www.sqlite.org/copyright.html
10. SQLite Write-Ahead Logging. https://www.sqlite.org/wal.html
11. MySQL 8.4 Community Licensing Information. https://docs.oracle.com/cd/E17952_01/mysqld-8.4-license-gpl-en/licensing-information.html
12. MySQL 8.4 Performance Schema Memory Model. https://dev.mysql.com/doc/refman/8.4/en/performance-schema-memory-model.html
13. CockroachDB Enterprise License Update. https://www.cockroachlabs.com/enterprise-license-update/
14. SQLAlchemy 2.0 — MySQL and MariaDB dialects. https://docs.sqlalchemy.org/en/20/dialects/mysql.html
15. PoC de este ADR: [`poc/README.md`](poc/README.md) (metodología y reproducción) y [`poc/results/SUMMARY.md`](poc/results/SUMMARY.md) (resultados completos).
16. MariaDB Server 12.3 LTS Released. https://mariadb.org/mariadb-server-12-3-lts-released/
17. MariaDB 12.3 Changes and Improvements. https://mariadb.com/docs/release-notes/community-server/12.3/mariadb-12.3-changes-and-improvements/
