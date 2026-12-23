# Design: unificar-subida

## Context

ADR-008 §3.5 (rutas de subida), §3.7 (trabajos y ejecuciones) y §3.4 (propietario en S3). Diseño común en
`backlog/sprints/S2-plan.md` §4.1. Código de partida: `servicios/documentos.py` (`adjuntar`, `_guardar`,
`_compensar`, `_reparar_duplicado`, `_encolar_lectura`) y `servicios/repositorio.py` (`cargar` y las mismas
funciones privadas, con la versión de la carga).

## Public interface

Las pruebas de aceptación usan solo la API, que no cambia:

- `POST /api/v1/licitaciones/{licitacion_id}/documentos` (administración) y `POST /api/v1/repositorio/documentos`
  (empresa), multipart con `archivos`. Responden 201 `ResultadoSubida` con `guardados` y `rechazados`, como hoy.

Interfaz de servicio nueva, que usarán S2-02, S2-03 y S2-08:

```python
# secopilot/servicios/subida.py
@dataclass(frozen=True)
class DestinoLicitacion:
    licitacion_id: UUID

@dataclass(frozen=True)
class DestinoRepositorio:
    version: int  # versión de la ejecución del ámbito `repositorio`, calculada una vez por carga

DestinoSubida = DestinoLicitacion | DestinoRepositorio

def subir(
    contenedor: Contenedor, destino: DestinoSubida, archivos: Sequence[ArchivoSubido], *, owner_id: OwnerId
) -> ResultadoAdjuntar: ...
```

`subir` recorre los archivos y, para cada admitido, llama a dos fases públicas que EBI-141 envuelve con
`escribir_en_borrador` (S2-plan §4.2 y §4.11):

```python
def guardar(
    contenedor: Contenedor, destino: DestinoSubida, archivo: ArchivoSubido, *, owner_id: OwnerId
) -> DocumentoGuardado | RechazoArchivo: ...  # valida, deduplica, objeto y fila; compensa si falla

def encolar_lectura(contenedor: Contenedor, destino: DestinoSubida, guardado: DocumentoGuardado, *, owner_id: OwnerId) -> None:
    ...  # ejecución y trabajo `lectura`; si falla, compensa la fila y el objeto y relanza

def deshacer(contenedor: Contenedor, destino: DestinoSubida, guardado: DocumentoGuardado, *, owner_id: OwnerId) -> None:
    ...  # borra la fila y el objeto (y el trabajo si existe); lo usa EBI-141
```

`DocumentoGuardado` lleva el documento de dominio y su clave de S3. Un duplicado al que le falta el trabajo
`lectura` lo repara `guardar` encolándolo dentro de la misma fase (comportamiento actual).

- `servicios.documentos.adjuntar(contenedor, licitacion_id, archivos, *, owner_id)` sigue exigiendo el borrador
  (`LicitacionInexistente`, `LicitacionPublicada`) y llama a `subir(DestinoLicitacion(licitacion_id), …)`.
- `servicios.repositorio.cargar(contenedor, archivos, *, owner_id)` calcula la versión y llama a
  `subir(DestinoRepositorio(version), …)`. Sus rechazos por `duplicado` siguen trayendo el `documento_id` existente.
- `ArchivoSubido`, `RechazoArchivo`, `ResultadoAdjuntar` y `DocumentoConEstado` no cambian de módulo, para no romper
  las importaciones de `api/` ni de `servicios/postulaciones.py`.

## Decisions

- El destino solo decide cuatro cosas: el repositorio de filas (`documentos` o `documentos_empresa`), la clave de S3
  (`clave_objeto` o `clave_objeto_empresa`), el trabajo (`Ambito.licitacion` con `version_extraccion`, o
  `Ambito.repositorio` con la versión de la carga) y el documento de dominio que se construye. El resto del flujo es
  uno solo.
- La comprobación del borrador se queda en `documentos.adjuntar`. EBI-141 la sustituye por `escribir_en_borrador`
  (S2-plan §4.2).
- Prueba de no regresión: las pruebas de aceptación de `adjuntar-pdf`, `repositorio-empresa` y `abrir-postulacion`
  (cargar evidencia) pasan **sin tocarlas**. Los escenarios nuevos del tester solo comparan los dos orígenes.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Encolado fallido.** El `TestClient` relanza la excepción: la prueba usa `pytest.raises` con la excepción del
   almacén de trabajos que falla, y después afirma que no hay fila ni objeto. La ejecución que `abrir_ejecucion` abre
   no cuenta como resto (el registro se calcula al leer y sin trabajos no muestra nada); la prueba no la mira.
2. **FR.** Los escenarios llevan `fr("FR-02")`; el del repositorio de la empresa lleva además `fr("FR-03")`.
3. **Duplicado.** El rechazo del repositorio sigue trayendo `existente_id` y el de la licitación no: la prueba compara
   `nombre` y `causa`, no ese campo.
4. **Unitarias.** Van en `backend/tests/unitarias/test_subida_servicio.py`, plano como el resto. El Contact set lo dice.
5. **Fases.** `subir` expone `guardar`, `encolar_lectura` y `deshacer` (arriba), que EBI-141 envuelve con
   `escribir_en_borrador` sin cambiar la firma de `subir`.
