# Design: borrador-desde-secop

## Context

`docs/spikes/secop-ficha.md`: la regla única es `urlproceso.url` contiene el código, y da la columna de cada dato de
FR-28. Las respuestas reales del spike están en `backend/tests/grabaciones/secop/` (las copia el PR de planning,
decisión P2). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `Ficha` (contrato): `{"codigo", "nombre", "descripcion", "referencia", "entidad", "fase", "fecha_cierre",
  "presupuesto_oficial", "url"}`. Cada dato que la fuente no informa es `null`; la interfaz lo muestra como
  «No informado».
- `GET /api/v1/secop/procesos?codigo=CO1.NTC.10633812` (administración) → 200 `{"fichas": [Ficha]}`, una por fila
  de la fuente que contiene el código exacto. Sin filas: 404 problema `proceso-no-encontrado`. Fuente caída o
  timeout: 502 problema `fuente-no-disponible`.
- `POST /api/v1/licitaciones` (administración) con `{"codigo": str, "ficha": Ficha}` → 201 `Licitacion` en estado
  `borrador`. Si el código ya tiene licitación: 200 con la existente, sin crear otra.
- `GET /api/v1/licitaciones` → `{"elementos": [LicitacionResumen], "total"}`; administración ve borradores y
  publicadas, una empresa solo publicadas (vía `CatalogoPublicado`).
- `GET /api/v1/licitaciones/{licitacion_id}` → `Licitacion`; una empresa recibe 404 si está en borrador.
- `ClienteSecopReproductor(directorio)` lee `<directorio>/<codigo>.json` (la respuesta tal cual de la fuente).
  Un código sin archivo se comporta como «no encontrado»; el archivo `fuente-caida.json` no existe: la caída se
  prueba con un `ClienteSecop` de prueba que lanza `FuenteNoDisponible`.

## Decisions

- **Varias fichas o ninguna.** S0-07 midió una fila por código en los cinco procesos y dejó sin completar qué hacer
  con varias. Se aplica el criterio del issue: con varias filas, administración ve la lista y elige; no se crea
  nada hasta que elige. Con ninguna, 404. Se anota en `docs/spikes/secop-ficha.md`.
- El escenario de varias fichas usa una respuesta de la fuente construida en la prueba con datos `SINT-`, no una
  grabación real, porque no hay ninguna con varias filas.
- La regla de una licitación por código se apoya en un índice único sobre `codigo`.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Grabación.** `backend/tests/grabaciones/secop/<codigo>.json` es el array JSON tal cual lo devuelve la consulta
   SODA `urlproceso.url contiene <codigo>`, la única de S0-07 que encuentra fichas. El PR de planning la descargó de
   datos.gov.co el 15-dic (`CO1.NTC.10633812.json`), con la misma consulta del spike.
2. **Esquemas.**
   - `LicitacionResumen {id, codigo, estado, entidad, objeto, fecha_cierre, creada_en}`.
   - `Licitacion {id, codigo, estado, ficha: Ficha, creada_en, publicada_en: datetime | null}`.
   - `estado` ∈ {`borrador`, `publicada`}.
3. **Tipos de `Ficha`.**
   - `fecha_cierre`: `datetime` con zona. La fuente la da sin zona y se interpreta como `America/Bogota`; se
     serializa con `-05:00`.
   - `presupuesto_oficial`: `Decimal`, serializado como cadena.
   - «No informado» (`null`) es una clave ausente, una cadena vacía o «No Definido» (sin distinguir mayúsculas).
     Un 0 se queda en 0.
4. **El servidor no se fía de la ficha del cliente.**
   - `POST /api/v1/licitaciones` recibe `{codigo, url_proceso}`, donde `url_proceso` es el `urlproceso.url` de la
     ficha elegida.
   - El servidor vuelve a consultar la fuente y toma esa fila.
   - Si no la encuentra: 422 `ficha-no-coincide`. Si la fuente cae: 502 `fuente-no-disponible`.
   - Cambia `Contracts changed`.
5. **Código exacto.** Hay coincidencia si el código aparece en la URL sin un carácter alfanumérico ni un punto
   pegado a ninguno de sus dos lados: regex `(?<![A-Za-z0-9.])<codigo>(?![A-Za-z0-9])`. El escenario de varias
   fichas usa `ClienteSecopFijo(filas)` en la prueba, no un archivo.
6. **Configuración.**
   - `SECOPILOT_CLIENTE_SECOP` ∈ {`real`, `reproducir`} (por defecto `real`), y `SECOPILOT_GRABACIONES_SECOP_DIR`
     (por defecto `tests/grabaciones/secop`). `Contenedor.en_memoria()` usa el reproductor sobre ese directorio.
   - El cliente real usa un timeout total de 30 s; si lo pasa, cuenta como «fuente caída». El plazo cubre hasta que
     llega la respuesta (#107, EBI-137). Si la fuente se queda a mitad del cuerpo, la lectura del cuerpo tiene su propio
     plazo, y en el peor caso la petición del borrador tarda unos 60 s. Se acepta así (close de S1, revisión de
     Fabián en #107).
   - `.env.example` entra en el Contact set.
   - `SECOPILOT_SECOP_API_KEY_ID` y `SECOPILOT_SECOP_API_KEY_SECRET` (opcionales, solo en el `.env` local): si las
     dos tienen valor, el cliente real se autentica en SODA con HTTP Basic (id como usuario, secreto como contraseña)
     para tener un límite de peticiones más alto. Si falta alguna, consulta sin autenticar, como el spike S0-07.
     Nunca se registran en logs ni en trazas, y la CI no las usa (las pruebas reproducen grabaciones).
