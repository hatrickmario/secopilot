## 1. Tareas

- [x] 1.1 `ValorCorregible`, `FechaCorregible` e `ImporteCorregible` en `contrato/valores.py`
- [x] 1.2 Dominio: valor del usuario y efectivo de la fecha de cierre y del presupuesto; validación (zona, decimales)
- [x] 1.3 Migración de `licitaciones` con los valores del usuario y el desfase
- [x] 1.4 `PATCH /licitaciones/{l}` con `escribir_en_borrador`; `Licitacion` y `LicitacionResumen` con el efectivo
- [x] 1.5 Regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_corregir_ficha.py`, con `@pytest.mark.fr("FR-28")` y
`@pytest.mark.scenario`. Borrador de `CO1.NTC.10633812` con el reproductor de SECOP II (grabación existente).
Para el dato no informado, el tester crea el contenedor con `Contenedor.en_memoria(cliente_secop=…)`: un
`ClienteSecop` propio cuyo `buscar` devuelve la fila de `SINT-HUMO-001` sin el campo de fecha de cierre. No toca las
grabaciones.

- `corregir-ficha:ficha-con-tres-valores` → FR-28
- `corregir-ficha:corregir-el-presupuesto` → FR-28
- `corregir-ficha:dato-no-informado` → FR-28
- `corregir-ficha:volver-al-valor-de-la-fuente` → FR-28
- `corregir-ficha:decimales-y-zona-sin-perdida` → FR-28
- `corregir-ficha:ficha-de-una-licitacion-publicada` → FR-28 (`licitacion_publicada_s1`)

Integración (G2, del dev): decimales, hora y desfase en MariaDB (ida y vuelta exacta).

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/alembic/versions/**`
- `backend/tests/integracion/**`
- `backend/openapi.json`

## Contracts changed

- PATCH /api/v1/licitaciones/{licitacion_id} (nuevo)
- `Licitacion`: campos `fecha_cierre` y `presupuesto_oficial` como `ValorCorregible`
- `LicitacionResumen.fecha_cierre`: valor efectivo
- `ValorCorregible`, `FechaCorregible` e `ImporteCorregible` (esquemas nuevos; `ValorCorregible` es común con S2-05)

## Desviaciones

- `## Public interface` sin cambios.
- Decisions y respuesta 4 de la lectura en frío: la corrección usa `escribir_en_borrador(orden="anotar_antes")`, no
  `"escribir_antes"`, y el repositorio exige el borrador en la transacción de la escritura (como `requisitos.decidir`).
  No hay nada que deshacer. Con `"escribir_antes"`, una publicación entre la escritura y la anotación obligaba al
  `deshacer` a cambiar una licitación ya publicada (o a dejar publicado un valor tras responder 409), y restaurar el
  valor anterior podía pisar otra corrección concurrente.
- Fuera del Contact set: `docs/adr/ADR-008` §3.5 (nota de la ruta).
- Además de 422 por lo que dice `design.md`, se rechazan las fechas que no se pueden devolver iguales (año anterior a
  1000 en UTC o desfase con segundos) y los presupuestos de 10^22 o más.
- `tests/unitarias/test_comprobaciones_locales.py`: su `Licitacion` de respuesta se completa con los campos nuevos.
