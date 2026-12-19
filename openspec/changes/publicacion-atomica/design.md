# Design: publicacion-atomica

## Context

ADR-008 §3.2 (una transacción por operación del almacén), §3.5 (rutas), §3.7 (cerrar un trabajo con su resultado) y
§3.4 (propietario). Diseño común en `backlog/sprints/S2-plan.md` §4.2, que esta historia implementa. Análisis y
alternativas: [comentario en el PR #72](https://github.com/hatrickmario/secopilot/pull/72#issuecomment-7807613434).

## Public interface

- `POST /api/v1/licitaciones/{licitacion_id}/publicar` puede responder además 409 `publicacion-no-permitida` con
  `condiciones_incumplidas: ["cambios_concurrentes"]`. Va la última en el orden fijo de las condiciones
  (`sin_documentos_vigentes`, `documentos_en_proceso`, `requisitos_pendientes`, `cambios_concurrentes`) y solo
  aparece sola: si falla otra condición, la publicación no llega a comparar el contador.
- `CondicionPublicacion` (dominio y contrato) añade `cambios_concurrentes`. Se regenera `backend/openapi.json`.
- Adjuntar (`POST …/documentos`), `PATCH …/requisitos/{r}` y `POST …/requisitos/confirmar-pendientes` responden 409
  `licitacion-publicada` también cuando la publicación termina mientras se ejecutan, y no dejan nada escrito.
- Servicio común, que usarán las historias siguientes del lote:

```python
# secopilot/servicios/borrador.py
def escribir_en_borrador(
    contenedor: Contenedor,
    licitacion_id: UUID,
    *,
    owner_id: OwnerId,
    orden: Literal["escribir_antes", "anotar_antes"],
    escribir: Callable[[], T],
    deshacer: Callable[[T], None],
) -> T:
    """Exige el borrador, escribe y anota el cambio en el orden pedido; si la licitación se publicó, no deja nada.

    1. `exigir_borrador` (falla pronto con `LicitacionInexistente` o `LicitacionPublicada`).
    2. `escribir_antes`: `escribir()` y después `anotar_cambio`; si la anotación no afecta a ninguna fila, llama a
       `deshacer(resultado)` y lanza `LicitacionPublicada`.
       `anotar_antes`: `anotar_cambio` y después `escribir()`; si la anotación no afecta a ninguna fila, lanza
       `LicitacionPublicada` sin escribir.
    `anotar_cambio`: `UPDATE licitaciones SET version_cambios = version_cambios + 1 WHERE id = ? AND estado = 'borrador'`.
    """
```

- `RepositorioLicitaciones` añade `anotar_cambio(licitacion_id, *, owner_id) -> bool` y `publicar(…, version_cambios:
  int) -> ResultadoPublicar` (`publicada` | `cambios_concurrentes` | `no_es_borrador`).
- **Qué orden usa cada escritura** (S2-plan §4.11): `escribir_antes` las que impiden publicar (adjuntar: el
  documento nuevo queda `en_cola`); `anotar_antes` las que pueden cumplir una condición de publicación (confirmar o
  descartar un requisito, confirmar los pendientes y, en S2-08, retirar un documento).
- `RepositorioRequisitos` añade `borrar_decisiones(ambito_id, huellas, *, owner_id)`, que usa el `deshacer` de una
  decisión cuya escritura falló a medias.
- `AlmacenTrabajos.cerrar` devuelve `Cierre` (`escrito` | `descartado` | `perdido`) en lugar de `bool`; con
  `descartado` (licitación publicada) `trabajos/cola.py` emite el evento `secopilot.escritura_descartada`.
- `ResultadoPublicar` vive en `dominio/publicacion.py`.
- **Costuras para las pruebas de aceptación** (sin hilos): el tester provoca la carrera envolviendo un almacén del
  `contenedor` en memoria. Cada envoltura actúa una sola vez y **antes** de delegar en la original, y dentro llama a
  los servicios (`publicar_licitacion`, `adjuntar`, `decidir_requisito`, `confirmar_pendientes`), no a la API.
  - Para «publicar primero, adjuntar después» envuelve `contenedor.objetos.guardar`, que corre antes de la
    transacción de la fila, y publica dentro.
  - Para «publicar primero, decidir después» envuelve `contenedor.requisitos.decidir` y publica dentro.
  - Para «escribir durante la publicación» envuelve `contenedor.requisitos.pendientes`, que `publicar` llama entre la
    comprobación y el paso a `publicada`, y adjunta o decide dentro.

  Estas dos llamadas y su orden son parte de esta interfaz: si el dev las mueve, lo anota en `## Desviaciones`.

## Decisions

- Migración: `licitaciones.version_cambios INT NOT NULL DEFAULT 0`. `Licitacion` de dominio añade
  `version_cambios: int = 0`. No sale en el contrato de la API.
- `publicar` lee `version_cambios` antes de comprobar las condiciones. Después hace `UPDATE licitaciones SET estado =
  'publicada', publicada_en = ? WHERE id = ? AND estado = 'borrador' AND version_cambios = ?`. Con 0 filas, si sigue
  en borrador, es `cambios_concurrentes`; si ya está publicada, `licitacion-publicada`.
- **Por qué dos órdenes.** Con `escribir_antes`, cada escritura W termina antes de su anotación A. Si la publicación P
  hace su `UPDATE` después de A, o leyó la versión antes de A (y su `UPDATE` falla: `cambios_concurrentes`), o la leyó
  después y entonces comprobó sus condiciones con W ya escrita (un documento nuevo está `en_cola` y bloquea; una
  decisión no lo es: ver abajo). Si P hace su `UPDATE` antes de A, A falla y W se deshace. Ese razonamiento falla
  cuando W puede **cumplir** una condición de publicación: si W es la decisión que quita el último pendiente y P
  comprueba después de W pero antes de A, P publica y A ya no puede deshacer a tiempo, porque la licitación quedaría
  publicada con un pendiente. Por eso las decisiones usan `anotar_antes`: si P ve W, A ya estaba hecha y su `UPDATE …
  AND version_cambios = ?` falla. No hace falta una transacción entre
  repositorios, como pedía la opción A del issue.
- Adjuntar: objeto de S3 y fila dentro de `escribir`. El trabajo `lectura` se encola **después** de anotar el cambio,
  para no dejar un trabajo de un documento que se va a deshacer. `deshacer` borra la fila y el objeto (compensación
  de `unificar-subida`).
- Decisiones: con `anotar_antes` no hay nada que deshacer si la licitación ya está publicada; si la escritura de
  `confirmar-pendientes` falla a medias, `borrar_decisiones` quita las que guardó esa llamada.
- El cierre de `extraccion` y `validacion` no puede deshacer una reescritura de requisitos, así que no usa
  `escribir_en_borrador`. Su escritura comprueba el estado dentro de su propia transacción: `SELECT … FOR UPDATE` de
  la fila de la licitación, y escribe y sube `version_cambios` solo si sigue en borrador. Si la licitación ya está
  publicada, el trabajo termina `hecho` sin escribir nada y deja el evento `secopilot.escritura_descartada`
  (`licitacion_publicada`). No pasa a `fallido`, para no dejar un documento de una publicada en `extraccion_fallida`.
- Clave foránea `vinculos.requisito_id → requisitos.id ON DELETE RESTRICT`: si algo intentara borrar un requisito
  vinculado, la base lo impide.
- El repositorio en memoria hace la misma comprobación condicional que MariaDB, para que G1 y G2 den lo mismo.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Decisiones y «escribir primero».** Cierto: una decisión puede cumplir la condición de publicación. Las decisiones,
   confirmar los pendientes y retirar (S2-08) usan `orden="anotar_antes"`; adjuntar usa `escribir_antes` (arriba).
2. **Encaje con `subir` (EBI-147).** Una llamada a `escribir_en_borrador` por archivo: `escribir` es
   `subida.guardar`, después de anotar va `subida.encolar_lectura`, y `deshacer` es `subida.deshacer`. Si la anotación
   falla para un archivo, se deshace ese archivo y la petición responde 409 `licitacion-publicada`; los anteriores ya
   anotados se quedan (no pueden coexistir con una publicación que los vio, porque estaban `en_cola`). El encolado de
   un duplicado sin trabajo sigue dentro de `guardar`.
3. **Integración.** `backend/tests/integracion/**` entra en el Contact set.
4. **Costura de las decisiones.** `contenedor.requisitos.decidir`, envuelta como se describe arriba.
5. **Envoltura de `pendientes`.** Actúa una sola vez y antes de delegar en la original.
6. **Dentro de la costura** se llaman los servicios, no la API.
7. **Extracción sobre una publicada.** El tester encola `extraccion` con `version_ambito = version_extraccion + 1`
   (huella nueva), con un `ClienteSimulado` nuevo con una respuesta de extracción; parte de `licitacion_publicada_s1`
   más `POST /postulaciones` y `PUT …/evidencias` para tener vínculos que comprobar.
8. **Siguientes y fallos.** En una publicada, `cerrar` tampoco encola los `siguientes` (las `validacion`), y el paso
   a `pendiente_revision` de una `validacion` fallida también comprueba el estado y no escribe.
9. **Evento.** `cerrar` devuelve `Cierre` y lo emite `trabajos/cola.py`; `backend/src/secopilot/trabajos/**` entra en
   el Contact set.
10. **Deshacer decisiones.** `RepositorioRequisitos.borrar_decisiones(ambito_id, huellas, *, owner_id)`.
11. **Documentos vivos.** Esta historia actualiza ADR-008 (§3.5, condiciones de publicar) y la etiqueta de
    `cambios_concurrentes` en `frontend/src/api/cliente.ts` y `frontend/src/etiquetas.ts`; entran en el Contact set.
12. **Diferencias con el plan.** Manda esta firma (argumentos de solo palabra clave, con `orden` y `deshacer`). Se
    añade un valor a `CondicionPublicacion`. `ResultadoPublicar` va en `dominio/publicacion.py`.
