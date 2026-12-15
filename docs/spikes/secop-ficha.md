# Spike S0-07 · Ficha del proceso desde SECOP II

Fuente: API SODA de datos.gov.co, conjunto `p6dx-8zbt`. Generado por `make spike-secop` (2026-12-11). Respuestas reales en `spikes/secop/respuestas/`.

Columnas del conjunto según sus metadatos: 60.

## Cómo se localizó cada proceso

| Código | Consulta | HTTP | Filas | Filas con el código exacto | Columnas que contienen el código | Segundos |
|---|---|---|---|---|---|---|
| CO1.NTC.10367218 | id_del_proceso = código | 200 | 0 | 0 | — | 2.10 |
| CO1.NTC.10367218 | referencia_del_proceso = código | 200 | 0 | 0 | — | 2.32 |
| CO1.NTC.10367218 | id_del_portafolio = código | 200 | 0 | 0 | — | 2.45 |
| CO1.NTC.10367218 | urlproceso.url contiene el código | 200 | 1 | 1 | urlproceso | 10.28 |
| CO1.NTC.10367218 | búsqueda de texto $q | 200 | 0 | 0 | — | 3.61 |
| CO1.NTC.10633812 | id_del_proceso = código | 200 | 0 | 0 | — | 0.75 |
| CO1.NTC.10633812 | referencia_del_proceso = código | 200 | 0 | 0 | — | 1.18 |
| CO1.NTC.10633812 | id_del_portafolio = código | 200 | 0 | 0 | — | 0.57 |
| CO1.NTC.10633812 | urlproceso.url contiene el código | 200 | 1 | 1 | urlproceso | 9.61 |
| CO1.NTC.10633812 | búsqueda de texto $q | 200 | 0 | 0 | — | 6.01 |
| CO1.NTC.8183227 | id_del_proceso = código | 200 | 0 | 0 | — | 5.68 |
| CO1.NTC.8183227 | referencia_del_proceso = código | 200 | 0 | 0 | — | 1.11 |
| CO1.NTC.8183227 | id_del_portafolio = código | 200 | 0 | 0 | — | 5.97 |
| CO1.NTC.8183227 | urlproceso.url contiene el código | 200 | 1 | 1 | urlproceso | 23.16 |
| CO1.NTC.8183227 | búsqueda de texto $q | 200 | 0 | 0 | — | 4.28 |
| CO1.NTC.8843479 | id_del_proceso = código | 200 | 0 | 0 | — | 4.88 |
| CO1.NTC.8843479 | referencia_del_proceso = código | 200 | 0 | 0 | — | 4.88 |
| CO1.NTC.8843479 | id_del_portafolio = código | 200 | 0 | 0 | — | 3.08 |
| CO1.NTC.8843479 | urlproceso.url contiene el código | 200 | 1 | 1 | urlproceso | 4.73 |
| CO1.NTC.8843479 | búsqueda de texto $q | 200 | 0 | 0 | — | 2.75 |
| CO1.NTC.8863458 | id_del_proceso = código | 200 | 0 | 0 | — | 3.91 |
| CO1.NTC.8863458 | referencia_del_proceso = código | 200 | 0 | 0 | — | 5.07 |
| CO1.NTC.8863458 | id_del_portafolio = código | 200 | 0 | 0 | — | 4.92 |
| CO1.NTC.8863458 | urlproceso.url contiene el código | 200 | 1 | 1 | urlproceso | 4.67 |
| CO1.NTC.8863458 | búsqueda de texto $q | 200 | 0 | 0 | — | 0.88 |

## Regla única

Localizan los 5 procesos: `urlproceso.url contiene el código`.
- `urlproceso.url contiene el código`: 5 de 5 (CO1.NTC.10367218, CO1.NTC.10633812, CO1.NTC.8183227, CO1.NTC.8843479, CO1.NTC.8863458)

## Datos de FR-28 por proceso

| Código | nombre | descripcion | referencia | entidad | fase | fecha_cierre | presupuesto_oficial |
|---|---|---|---|---|---|---|---|
| CO1.NTC.10367218 | PLATAFORMA WEB Y APP DE MONITOREO AMBIENTAL COMUN… | Desplegar una solución de interacción binaria par… | CORTOLIMA-MC-0007-2026 | CORTOLIMA | Presentación de oferta | 2026-06-17T14:00:00.000 | 49006667 |
| CO1.NTC.10633812 | ADQUISICIÓN DE UN SOFTWARE PARA LA GESTIÓN Y CONT… | ADQUISICIÓN DE UN SOFTWARE PARA LA GESTIÓN Y CONT… | SAMC-014-2026 (Manifestación de interés (Menor Cu… | ALCALDIA MUNICIPAL DE CHIA | Presentación de oferta | 2026-08-06T08:00:00.000 | 170000000 |
| CO1.NTC.8183227 | Contratar una solución integral para adquirir; ma… | Contratar una solución integral para adquirir, ma… | LP-CNE-003-2025 (Presentación de oferta) | Consejo Nacional Electoral | Presentación de oferta | 2025-06-04T08:00:00.000 | 7838396232 |
| CO1.NTC.8843479 | PRESTAR EL SERVICIO DE DESARROLLO; IMPLEMENTACIÓN… | PRESTAR EL SERVICIO DE DESARROLLO, IMPLEMENTACIÓN… | FGN-NC-LP-0003-2025 (Presentación de oferta) | FISCALÍA GENERAL DE LA NACIÓN NIVEL CENTRAL. | Presentación de oferta | 2025-10-09T15:00:00.000 | 7999968165 |
| CO1.NTC.8863458 | PRESTAR EL SERVICIO DE DESARROLLO E IMPLEMENTACIÓ… | PRESTAR EL SERVICIO DE DESARROLLO E IMPLEMENTACIÓ… | SAMC-APC-04-2025 (Manifestación de interés (Menor… | APC COLOMBIA+ | Presentación de oferta | 2025-10-03T10:00:00.000 | 338775594 |

Columna usada para cada dato de FR-28:

- **nombre**: `nombre_del_procedimiento`
- **descripcion**: `descripci_n_del_procedimiento`
- **referencia**: `referencia_del_proceso`
- **entidad**: `entidad`
- **fase**: `fase`
- **fecha_cierre**: `fecha_de_recepcion_de`
- **presupuesto_oficial**: `precio_base`

## Tiempos, credenciales y límites

- Respuestas 200: 25; mediana 4.28 s, máximo 23.16 s.
- Consultas sin `X-App-Token`.
- Cabeceras de la respuesta relevantes para límites: `X-SODA2-Data-Out-Of-Date: false`, `X-SODA2-Fields: ["entidad","nit_entidad","departamento_…`, `X-SODA2-Secondary-Last-Modified: Thu, 10 Dec 2026 13:11:04 GMT`, `X-SODA2-Truth-Last-Modified: Thu, 10 Dec 2026 13:11:04 GMT`, `X-SODA2-Types: ["text","text","text","text","text","te…`, `X-Socrata-Region: aws-us-east-1-fedramp-prod`, `X-Socrata-RequestId: 374d9baa45785c9fcb523c061c1b8c21`

## Varias filas o ninguna

Decisión de S1-03 (`borrador-desde-secop`, EBI-43):

- **Varias filas.** S0-07 midió una fila por código en los cinco procesos. Si la consulta devuelve varias filas con el
  código exacto, administración recibe todas las fichas, elige una y solo entonces se crea la licitación. No se crea
  nada antes de que elija. El servidor no se fía de la ficha que manda el cliente: `POST /licitaciones` recibe
  `{codigo, url_proceso}` y vuelve a consultar la fuente; si no encuentra esa fila, responde 422 `ficha-no-coincide`.
- **Ninguna fila.** 404 con el problema `proceso-no-encontrado`, y no se crea nada.
- **Fuente caída o más de 30 s.** 502 con el problema `fuente-no-disponible`, y no se crea nada.
- **Código exacto.** Una fila es del código si este aparece en `urlproceso.url` sin un carácter alfanumérico ni un
  punto pegado a ninguno de sus dos lados (`SINT-001` no coincide con `SINT-0011`).
- **Datos no informados.** Una clave ausente, una cadena vacía o «No Definido» (sin distinguir mayúsculas) es `null`
  en la ficha; un 0 se queda en 0. La fecha de cierre llega sin zona y se interpreta como `America/Bogota` (`-05:00`).
- **Autenticación.** Con `SECOPILOT_SECOP_API_KEY_ID` y `SECOPILOT_SECOP_API_KEY_SECRET` el cliente real usa HTTP Basic
  y tiene un límite de peticiones más alto; sin ellas consulta como el spike. Nunca se registran.
