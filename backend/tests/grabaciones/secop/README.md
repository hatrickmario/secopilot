Grabaciones de la API SODA de SECOP II (datos.gov.co, conjunto `p6dx-8zbt`) para `ClienteSecopReproductor` (S1-03).

- `<codigo>.json` es el array JSON tal cual lo devuelve la consulta `$where=urlproceso.url like '%<codigo>%'`, la
  única regla de S0-07 que localiza los procesos (`docs/spikes/secop-ficha.md`).
- `CO1.NTC.10633812.json`: respuesta real, descargada el 15-dic-2026 sin autenticar. Es dato público de Datos Abiertos.
- `SINT-HUMO-001.json`: ficha sintética con las mismas columnas que usa FR-28, para el humo del harness (S1-14). No
  existe en SECOP II.

Para regrabar una ficha real, el ingeniero repite la consulta con la API key de su `.env`
(`SECOPILOT_SECOP_API_KEY_ID` y `SECOPILOT_SECOP_API_KEY_SECRET`). Nadie edita estos archivos a mano.
