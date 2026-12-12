# Decisiones del Sprint 0

Resumen de lo que decidió el Sprint 0 y dónde está escrito. Manda siempre el documento enlazado.

## S0-09 · PRD 1.6 completado con las decisiones del autor (2026-12-12)

Fuente: [PRD](../PRD_SECOPilot.md), tabla «Cambios de la versión 1.6» (filas S0-09), D24 a D27.

| Tema | Decisión |
|---|---|
| Precedencia | Si el PRD y un ADR discrepan, manda el PRD, y se revisa en cada sprint planning. Entre ADR, el ADR-007 manda en el proceso y el ADR-008 en el producto |
| Equipo de trabajo | Se extrae y sus perfiles se listan para verificación humana; las hojas de vida se comprueban solo si el pliego las exige |
| Ponderables | Se extraen y se clasifican, sin valorarse |
| Quién firma | Regla determinista en §5.3: revisor fiscal distinto del registrado o suplente sin autorización → «Insuficiente»; ilegible → «Incierto» |
| Fuera del MVP | Documentos en otro idioma y la excepción de documentos técnicos no subsanables |
| Informes de las entidades | Referencia al anotar, no verdad |
| Gold set | Basta un proceso mayoritariamente escaneado; regla 5 del §7.1 nueva; preanotación con el propio producto; un solo perfil base con documentos reales |
| Reanálisis | Una postulación enviada no se modifica: se abre una nueva versión y se reanaliza lo que cambió o todo |
| Evidencias (FR-11) | Solo entre los archivos asociados al requisito (FR-32) |
| Capacidad | 125 horas humanas: 100 firmes y 25 variables |

## S0-14 · ADR-002, ADR-003 y ADR-007 alineados con las decisiones del autor (2026-12-12)

Fuentes: [ADR-007](ADR-007-agentic-software-factory.md) v1.7 (§6.1, §6.2, §7.3, §10.2, §15.1 y §15.4), [ADR-003](ADR-003-seleccion-setup-rag.md) §2.4 y [ADR-002](ADR-002-seleccion-bd-relacional.md) «Valores de referencia».

| Tema | Decisión |
|---|---|
| Orquestación | Plan B: la sesión principal orquesta el run (`orchestration_mode: B`). Un subagente no puede lanzar ni reanudar subagentes (V1) |
| Workers | Un agente `dev` nuevo por historia, con el resumen del lote en `S<n>-status.md` (V4) |
| Bash de los agentes | `safe-bash` limita cada subagente de la factory a los comandos de su campo `tools` (V5) |
| Gold set | Sandbox de Bash con `denyRead` sobre la carpeta, `failIfUnavailable` y sin reintentos fuera del sandbox, con `make proteger-gold`. El hook queda como primera línea (V8) |
| Ventana de 5 h | Decide el ingeniero que lanzó el run (V10) |
| Sprint 0 por la factory | Solo `S0-boot`; el resto del Sprint 0 va por PRs de la sesión principal. El primer sprint completo es el Sprint 1 |
| Evaluación del close | Partición `dev` en cada close; `test` solo en la ejecución final |
| Estados | Tabla de correspondencia entre los estados del PoC y los del PRD §5.2. `evidencia_insuficiente` se separa en «Insuficiente» y «Sin evidencia», y «No analizado» lo pone el código |
| Confianza | La declara el modelo en el JSON y S7-04 la calibra con la partición `dev`. Si el error de calibración no baja de 0,10, se repite la valoración solo en la banda media |
| Valores de referencia | Las cifras de los PoC (repetibilidad de 0,889 a 0,941; 50 empresas, 30 agentes y ≤ 2 s) son referencias. Las metas son las del PRD (repetibilidad ≥ 0,95) y se revisan al final de cada sprint |
| Precedencia | Si el PRD y un ADR discrepan, manda el PRD, y se revisa en cada planning |

## S0-13 · Dos perfiles en el ADR-008 (2026-12-12)

Fuente: [ADR-008](ADR-008-backend-api.md) §3.4, §3.5, §3.7, §3.8 y §3.9.

| Tema | Decisión |
|---|---|
| Sesión | Sesión en el servidor con cookie `secopilot_sesion` (`HttpOnly`, `SameSite=Strict`). `POST /api/v1/sesion` inicia, `DELETE /api/v1/sesion` cierra y `GET /api/v1/sesion` devuelve la cuenta y su perfil. Vigencia de 8 h desde el último uso y 24 h como máximo. Sustituye a HTTP Basic, que no permite cerrar sesión |
| Cuentas | Tabla `cuentas` con `perfil` (`administracion` o `empresa`) y `empresa_id` para las de empresa. Claves con scrypt. Se crean por consola (`python -m secopilot.api.crear_cuenta`; `make cuentas` para desarrollo); no hay registro desde la interfaz |
| CSRF | `SameSite=Strict`, sin CORS y cabecera `X-Requested-With: secopilot-web` en toda operación que no sea `GET` |
| Autorización | Cada operación declara su perfil en el OpenAPI (`x-perfil`). Sin sesión: 401. Perfil incorrecto: 403. Una prueba recorre todas las operaciones con cada perfil |
| Propiedad | `tipo_propietario` + `owner_id` en cada fila. Licitaciones, sus documentos, requisitos y ejecuciones son de administración (`OWNER_ADMINISTRACION`). Repositorio, postulaciones, vínculos, resultados y resúmenes son de la empresa (`owner_id` = `empresa_id`) |
| Aislamiento | Cada empresa solo ve lo suyo. Lo único que lee sin ser suyo es una licitación publicada, por una sola puerta (`CatalogoPublicado`, `@lectura_publicada`). Administración no tiene rutas hacia los datos de una empresa |
| Rutas | Sin `{empresa_id}` en la ruta: la empresa sale de la sesión. Administración: `/secop/procesos`, `/licitaciones/…`. Empresa: `/licitaciones` (solo publicadas, lectura), `/repositorio/documentos`, `/postulaciones/…`. Tabla completa en ADR-008 §3.5 |
| Validación por agente (FR-30) | Etapa propia `validacion`, un trabajo por requisito, después de la `extraccion` de su documento. Si falla, el requisito queda `pendiente_revision`, nunca validado por defecto |
| Indexación | Etapa `indexacion` para los documentos del repositorio de la empresa (`lectura` → `clasificacion` → `indexacion`), en Qdrant con `owner_type = empresa`. Los documentos de una licitación no se indexan: la extracción y la validación usan sus bloques con localizador |
| Estados | Nombres de API y etiquetas del PRD para trabajos, documentos, revisión de requisitos, licitación y postulación en ADR-008 §3.7. Confirma la tabla propuesta en S1-12 y añade `validacion`, `indexacion` e `indexacion_fallida` |

### Pendiente

- La consulta a SECOP II (`GET /secop/procesos`): el campo que identifica el proceso y los datos disponibles los fija el spike S0-07 (`docs/spikes/secop-ficha.md`). Si no hay una regla única para localizar los procesos, se abre un issue de decisión antes de S1-03.

## S0-10 · DoR y DoD versión 1 (2026-12-12)

Fuente: [`docs/proceso/dor-dod.md`](../proceso/dor-dod.md) versión 1.

| Tema | Decisión |
|---|---|
| Estimación de historias (DoR, punto 7) | Puntos Fibonacci (1, 2, 3, 5, 8, 13), que integran complejidad, esfuerzo e incertidumbre. No se estima en tiempo. Una historia de 13 se divide antes del run. Al principio los propone el agente del planning y los confirma el ingeniero |
| Calibración | Sprints 1 y 2, con una historia de referencia por valor; se revisa en el close del Sprint 2 |
| Features | Talla de camiseta (XS a XL), en una etiqueta `talla:*` de Linear |
| Horas humanas | Se miden en cada close frente a la capacidad de 125 h; no se estiman por issue |
| DoD | Una por tipo: historia de código, historia con IA, factory o documentación, anotación, spike, decisión, planning, close y sprint, cada una con su forma de comprobarla |

## S0-11 · Composición y congelación del gold set (2026-12-12)

Fuente: [PRD](../PRD_SECOPilot.md) §7.1, «Composición inicial», y §9, pregunta 3.

| Tema | Decisión |
|---|---|
| Tamaño | 6 procesos para empezar: 2 en desarrollo (10633812 y 10203660) y 4 en prueba (7850126, 8064830, 9085292 y 8647934). Crece después del Sprint 5 con procesos que los ingenieros exploran con la app SODA3 y descargan a mano |
| 9085292 | Entra en prueba; la pérdida por el `.xls` dentro del ZIP se declara como esperada |
| Adendas | El MVP no se mide con adendas: ninguno de los seis las tiene |
| Perfiles | Prueba: el perfil base real y SINT-A. Desarrollo: SINT-B |
| RUP en desarrollo | PDF sintético `SINT-` con la estructura de los RUP reales de la carpeta local, sin ningún dato real, y su versión escaneada |
| Congelación | 3 de enero de 2027, al cerrar S7-07 |

## S0-04 · Máquina de referencia: Mac M5 Pro de 48 GB (2026-12-12)

Fuente: [informe del spike S0-04](../spikes/memoria-32gb.md), sección «Decisión del autor».

| Tema | Decisión |
|---|---|
| Máquina de referencia | No hay un Mac de 32 GB. Manda el Mac M5 Pro de 48 GB en el que se midieron S0-04 y S0-05. Las corridas que cuentan (evaluación local, HITL-4) se lanzan ahí |
| Puerta de memoria | Cumplida en esa máquina: 10.17 GB disponibles como mínimo con el stack completo y OCR (≥ 10 GB). No se repite la medición |
| Margen | Pequeño: se mantiene `OCR_CONCURRENCIA_MAX` = 1 (ADR-008). Si una corrida baja de 10 GB, primero se cierran apps y luego se aplican las opciones del informe (float16, vaciar la caché de MPS, OCR por turnos) |
| Documentos | ADR-008 §1 y ADR-009 §4.1 citan la nueva máquina. ADR-003 §9 paso 8 queda cumplido con esta medición |
