## 1. Tareas

- [ ] 1.1 `servicios/zip.py`: `expandir` con rutas inseguras, enlaces, límites por entrada y totales, anidados y
  archivos ignorados (100 % de ramas en las reglas puras que extraiga a `dominio/`)
- [ ] 1.2 Causas `zip_ruta_insegura`, `zip_limite_excedido` y `zip_ilegible` en `dominio/documentos.py` y en el
  contrato; `nombre_con_ruta`
- [ ] 1.3 Migración: `documentos` y `documentos_empresa` con `tipo_contenido`, `origen_zip_id` y `ruta_interna`;
  `nombre` y `ruta_interna` a `String(1000)`; tabla `rechazos_zip` (`documento_id`, `ruta_interna`, `causa`,
  `existente_id`, propietario). Columnas nuevas con valor por defecto o nulas (S2-plan §4.11)
- [ ] 1.4 `servicios/subida.py`: admitir `.zip` por extensión y firma en los dos destinos
- [ ] 1.5 Etapa `lectura` de un documento ZIP: expandir, subir los hijos, devolver `ResultadoExpansion`;
  `AlmacenTrabajos.cerrar` lo escribe con `SELECT … FOR UPDATE` del estado de la licitación y encola la `lectura` de
  cada hijo; publicada: `hecho` sin escribir, evento `secopilot.escritura_descartada` y borrado de los objetos. El ZIP
  no encadena más etapas
- [ ] 1.6 Campos nuevos de `Documento` en la API; regenerar `backend/openapi.json`
- [ ] 1.7 Fábricas `backend/tests/fabricas/zip.py` con las firmas del `design.md`
- [ ] 1.9 ADR-008: §3.5 (campos de `Documento`) y §3.12 (orden de comprobaciones por entrada)
- [ ] 1.8 Rutina `S2-02-zip` en `harness/comprobaciones_locales.py` (la fila ya está en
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

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
