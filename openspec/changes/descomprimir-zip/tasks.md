## 1. Tareas

- [x] 1.1 `servicios/zip.py`: `expandir` con rutas inseguras, enlaces, límites por entrada y totales, anidados y
  archivos ignorados (100 % de ramas en las reglas puras que extraiga a `dominio/`)
- [x] 1.2 Causas `zip_ruta_insegura`, `zip_limite_excedido` y `zip_ilegible` en `dominio/documentos.py` y en el
  contrato; `nombre_con_ruta`
- [x] 1.3 Migración: `documentos` y `documentos_empresa` con `tipo_contenido`, `origen_zip_id` y `ruta_interna`;
  `nombre` y `ruta_interna` a `String(1000)`; tabla `rechazos_zip` (`documento_id`, `ruta_interna`, `causa`,
  `existente_id`, propietario). Columnas nuevas con valor por defecto o nulas (S2-plan §4.11)
- [x] 1.4 `servicios/subida.py`: admitir `.zip` por extensión y firma en los dos destinos
- [x] 1.5 Etapa `lectura` de un documento ZIP: expandir, subir los hijos, devolver `ResultadoExpansion`;
  `AlmacenTrabajos.cerrar` lo escribe con `SELECT … FOR UPDATE` del estado de la licitación y encola la `lectura` de
  cada hijo; publicada: `hecho` sin escribir, evento `secopilot.escritura_descartada` y borrado de los objetos. El ZIP
  no encadena más etapas
- [x] 1.6 Campos nuevos de `Documento` en la API; regenerar `backend/openapi.json`
- [x] 1.7 Fábricas `backend/tests/fabricas/zip.py` con las firmas del `design.md`
- [x] 1.9 ADR-008: §3.5 (campos de `Documento`) y §3.12 (orden de comprobaciones por entrada)
- [x] 1.8 Rutina `S2-02-zip` en `harness/comprobaciones_locales.py` (la fila ya está en
  `eval/comprobaciones-locales.md`): adjunta `07. Cotizaciones.zip` y `FORMATOS.zip` de CO1.NTC.10040840 y da, por ZIP,
  documentos creados, rechazados por causa y si cada uno lleva su ruta interna (valores agregados)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_descomprimir_zip.py`, con `@pytest.mark.fr("FR-02")` y
`@pytest.mark.scenario`. Los ZIP salen de `tests/fabricas/zip.py` con PDF de `pliego_sint`; la expansión se dispara
adjuntando y drenando la cola.

- `descomprimir-zip:zip-con-un-archivo-invalido`
- `descomprimir-zip:zip-anidado`
- `descomprimir-zip:mismo-resultado-en-el-repositorio-de-la-empresa`
- `descomprimir-zip:formatos-no-admitidos-dentro-del-zip`
- `descomprimir-zip:formatos-no-admitidos-sueltos`
- `descomprimir-zip:archivo-del-zip-ya-adjuntado`
- `descomprimir-zip:ruta-que-sale-del-directorio`
- `descomprimir-zip:enlace-simbolico`
- `descomprimir-zip:bomba-de-descompresion`
- `descomprimir-zip:demasiadas-entradas`
- `descomprimir-zip:anidamiento-excesivo`
- `descomprimir-zip:zip-corrupto`

Unitarias (dev): `cerrar` con la licitación publicada en el almacén en memoria (`hecho` sin escribir, evento
`secopilot.escritura_descartada`, objetos borrados); tabla de rutas inseguras (`..`, absolutas, `C:\`, vacías, enlaces) y de límites; propiedad
(hypothesis): ninguna ruta de entrada produce un archivo fuera del directorio temporal.

Integración (G2, dev): los dos orígenes contra MariaDB, S3 y la cola real, con la expansión en el worker.
E2E (G3): el flujo de administración sube un ZIP `SINT-` con un archivo inválido (ADR-008 §5.2, G3).

Comprobación local (ingeniero): fila `S2-02-zip`, con `make comprobar-local`.

## Contact set

- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/tests/integracion/**`
- `backend/tests/e2e/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- POST /api/v1/licitaciones/{licitacion_id}/documentos (admite `.zip`)
- POST /api/v1/repositorio/documentos (admite `.zip`)
- `Documento`: campos `tipo_contenido`, `origen_zip_id`, `ruta_interna` y `rechazados`
- `Causa`: valores `zip_ruta_insegura`, `zip_limite_excedido` y `zip_ilegible`
- `RechazadoZip` (nuevo)

## Desviaciones

- **`existente_id`.** Un `duplicado` de un archivo que ya estaba en el destino dice su id, también en una licitación. El
  repetido dentro del mismo ZIP lo lleva a `null`: `ArchivoDeZip` no tiene id. El que aparece entre la expansión y el
  cierre lo lleva siempre.
- **`zip_ilegible`** es también la causa de una entrada cifrada o con un método de compresión distinto de *stored* y
  *deflate* (`bzip2` y `lzma` descomprimen sin tope de memoria).
- **Nombres.** Sin la marca de UTF-8, un nombre se lee como UTF-8 si sus bytes lo son y, si no, como cp437. Un ZIP con
  un nombre marcado como UTF-8 que no lo es no se puede abrir entero: es `zip_ilegible`.
- **Descomprimido total.** Cuenta los bytes leídos: de una entrada que se corta por razón o por tamaño, lo leído hasta
  el corte. Por lo mismo, una entrada que pasa del límite por archivo antes de llegar a la razón es `tamano_excedido`.
- **Directorio central.** Antes de abrir un ZIP se cuentan sus registros; con más de 10 veces el límite de entradas
  (más 100), carpetas incluidas, el ZIP entero es `zip_limite_excedido`.
- **Evidencias.** La carga de evidencias de una postulación sigue rechazando `.zip` (`formato_no_admitido`) y un ZIP
  del repositorio no se puede vincular (409 `documento-no-vinculable`): no tiene fragmentos.
- **Publicar.** Un ZIP no es un documento vigente; mientras no se ha expandido sigue contando como en proceso.
- **Descarga.** `Content-Disposition` de un archivo que salió de un ZIP lleva solo su nombre de archivo, sin la ruta.
- **Tipos del frontend** (`frontend/src/api/cliente.ts`): fuera del Contact set, solo tipos.
- **Firma de `expandir`.** `huellas_existentes` es `Mapping[str, UUID]` (huella a id), no `Collection[str]` como dice
  el `design.md`: así todo `duplicado` contra el destino lleva su id sin mirar el tipo en ejecución.
- **Bajar la 0017** borra también los vínculos (y los fijados) de los documentos que borra; la `cita_evidencia` en
  JSON de un resultado anterior se conserva.
