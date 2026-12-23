## 1. Tareas

- [x] 1.1 Migración: `licitaciones.version_cambios` y la clave foránea `vinculos.requisito_id ON DELETE RESTRICT`
- [x] 1.2 `servicios/borrador.py` con `escribir_en_borrador` y sus dos órdenes, en memoria y en MariaDB
- [x] 1.3 `publicar` con la versión leída y `cambios_concurrentes`; regenerar `backend/openapi.json`
- [x] 1.4 Adjuntar, `PATCH …/requisitos/{r}` y `confirmar-pendientes` escriben con `escribir_en_borrador`
- [x] 1.5 El cierre de `extraccion` y `validacion` no escribe en una licitación publicada (`Cierre.descartado` y evento)
- [x] 1.6 ADR-008 §3.5 y etiqueta de `cambios_concurrentes` en la interfaz

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_publicacion_atomica.py`, con `@pytest.mark.fr("FR-01")` (publicar) o
`fr("FR-20")` (decisiones) y `@pytest.mark.scenario`. Requisitos con `licitacion_con_requisitos` (`ClienteSimulado`,
sin grabaciones). Costuras de `design.md`.

- `publicacion-atomica:documento-adjuntado-mientras-se-publica` → FR-01
- `publicacion-atomica:publicacion-terminada-durante-una-subida` → FR-01
- `publicacion-atomica:decision-sobre-un-requisito-mientras-se-publica` → FR-20 (confirmar uno, descartar y
  confirmar pendientes, en los dos órdenes)
- `publicacion-atomica:nada-posterior-a-la-publicacion` → FR-01
- `publicacion-atomica:extraccion-sobre-una-licitacion-publicada` → FR-01 (el tester encola un trabajo `extraccion`
  sobre la publicada con `contenedor.trabajos.encolar` y drena)

Integración (G2, del dev): dos sesiones de SQLAlchemy contra MariaDB. Una publica y la otra adjunta o decide entre
la comprobación y el `UPDATE`, en los dos órdenes. Además, la clave foránea rechaza borrar un requisito vinculado.

## Contact set

- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/api/**`
- `backend/alembic/versions/**`
- `backend/src/secopilot/trabajos/**`
- `backend/tests/integracion/**`
- `backend/openapi.json`
- `docs/adr/ADR-008-backend-api.md`
- `frontend/src/api/cliente.ts`
- `frontend/src/etiquetas.ts`

## Contracts changed

- POST /api/v1/licitaciones/{licitacion_id}/publicar: condición `cambios_concurrentes` en `condiciones_incumplidas`
- `CondicionPublicacion`: valor `cambios_concurrentes`

## Desviaciones

- La escritura de decisiones (`requisitos.decidir`, que usan resolver y confirmar pendientes) comprueba dentro de su
  transacción que la licitación sigue en borrador (`SELECT … FOR UPDATE`; igual en memoria) y lanza
  `LicitacionPublicada`. Cierra la ventana de `anotar_antes`: otra sesión publica entre la anotación y la escritura.
  Por eso `LicitacionPublicada` pasa a `dominio/licitaciones.py` (`servicios.licitaciones` la reexporta).
- La costura de «publicar primero, decidir después» envuelve `contenedor.licitaciones.anotar_cambio`, no
  `requisitos.decidir`: con el requisito aún pendiente, la publicación no puede terminar dentro de `decidir`.
- El servicio que el design llama `decidir_requisito` es `servicios.requisitos.resolver_requisito`.
- `decidir` es atómico, así que no hay escrituras de decisiones a medias: `borrar_decisiones` se pasa como `deshacer`,
  que `anotar_antes` no llama, y no se invoca ante un error (borraría las decisiones de otra sesión).
- `escribir_antes` deshace también si la anotación falla con un error, no solo si no afecta a ninguna fila.
- El cierre de `extraccion` y `validacion` sobre una publicada queda `hecho` y `descartado` también si la etapa había
  fallado. `reencolar_vencidos` deja `hecho` el que agota intentos, sin evento (no pasa por `trabajos/cola.py`).
- `cerrar` y `reencolar_vencidos` averiguan la licitación en una sesión aparte, antes de su transacción: una lectura sin
  bloqueo dentro de ella fijaba la instantánea y MariaDB respondía 1020 (G2).
- `escribir_en_borrador` añade `escribio` (por defecto, siempre): con `escribir_antes`, un archivo rechazado no anota
  nada y solo vuelve a exigir el borrador. `confirmar-pendientes` sin pendientes tampoco anota.
- La reparación de un duplicado sin trabajo, que sigue dentro de `guardar`, anota el cambio antes de encolar.
- La migración 0015 para antes del primer DDL si hay vínculos sin requisito (no lo comprueba con `--sql`).
- Fuera del Contact set: `DetalleLicitacion.tsx` vuelve a leer documentos, avance y requisitos tras
  `cambios_concurrentes`, con su prueba `DetalleLicitacion.test.tsx`.
