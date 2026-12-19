# Design: corregir-ficha

## Context

ADR-008 §3.5 (`/licitaciones/{l}`: `GET`; `PATCH` de la fecha de cierre y del presupuesto, FR-28). PRD §5.3 y D22.
Spike S0-07 (`docs/spikes/secop-ficha.md`). Diseño común en `backlog/sprints/S2-plan.md` §4.2
(`escribir_en_borrador`) y §4.7 (`ValorCorregible`, que crea esta historia porque es la primera que lo usa).

## Public interface

- Esquema común nuevo en `secopilot/contrato/valores.py`, que reutilizará S2-05:

```python
class ValorCorregible(BaseModel, Generic[T]):
    """Un dato con el valor del sistema, el del usuario y el que vale. Manda el del usuario si no es `null`."""
    sistema: T | None   # en la ficha, el de SECOP II; en un documento, el del modelo o de la regla
    usuario: T | None
    efectivo: T | None

class FechaCorregible(ValorCorregible[datetime]): ...
class ImporteCorregible(ValorCorregible[Decimal]): ...
```

  Las respuestas usan las subclases concretas, para que el OpenAPI tenga nombres limpios (`FechaCorregible`,
  `ImporteCorregible`) y no `ValorCorregible_datetime_`. S2-05 añadirá las suyas (`RolCorregible`, …).

- `Licitacion` (respuesta de `GET`, `POST /licitaciones` y `PATCH`) añade:
  - `fecha_cierre: FechaCorregible`;
  - `presupuesto_oficial: ImporteCorregible`, serializado como cadena, como hoy en `Ficha`.

  `ficha` no cambia: sigue siendo lo que dio SECOP II, con su `fecha_cierre` y su `presupuesto_oficial`.
- `LicitacionResumen.fecha_cierre` es el efectivo.
- `PATCH /api/v1/licitaciones/{licitacion_id}` (administración), cuerpo `CorreccionFicha`:
  - `{"fecha_cierre"?: datetime con zona | null, "presupuesto_oficial"?: Decimal | null}`. Un campo ausente no
    cambia; `null` borra el valor del usuario. `presupuesto_oficial` se envía como cadena decimal con punto
    (`"1234567.33"`); Pydantic acepta también un número JSON, pero las pruebas envían cadena.
  - Respuestas:
    - 200: `Licitacion`.
    - 422: cuerpo sin ninguno de los dos campos, fecha sin zona, presupuesto 0 o negativo, o con más de 2 decimales.
    - 404: `licitacion-no-encontrada`.
    - 409: `licitacion-publicada`.
  - Para una empresa, 403, como toda ruta de administración.
- Una empresa ve en `GET /licitaciones/{l}` de una publicada los mismos tres valores.

## Decisions

- Migración de `licitaciones`, que conserva las columnas actuales como valor del sistema:
  - `fecha_cierre_usuario` DATETIME(6) en UTC;
  - `fecha_cierre_usuario_desfase_min` SMALLINT, el desfase con que llegó, para devolverlo igual;
  - `presupuesto_usuario` DECIMAL(24,2).
- El presupuesto admite como mucho 2 decimales: es la precisión de la columna de la fuente. Más decimales dan 422, no
  se redondean.
- Si la licitación ya está publicada, el servicio responde 409 `licitacion-publicada` antes de escribir. Además usa
  `escribir_en_borrador(orden="escribir_antes")` (EBI-141) para la carrera con una publicación; su `deshacer`
  restaura los valores anteriores del usuario.
- Los datos vienen de la API en JSON (decimal con punto). Convertir la coma del expediente es cosa de la interfaz
  (S2-09).

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Formato del presupuesto en el `PATCH`.** Cadena decimal con punto; un número JSON también se acepta, pero las
   pruebas envían cadena para que `1234567.33` llegue exacto.
2. **Nombres en el OpenAPI.** Subclases concretas: `FechaCorregible` e `ImporteCorregible` (S2-05 hará las suyas).
3. **Presupuesto 0.** No es válido: debe ser mayor que 0 (422). «Sin presupuesto» es `null`.
4. **Publicada.** El servicio responde 409 antes de escribir; la carrera con una publicación la cubre
   `escribir_en_borrador(orden="escribir_antes")`, cuyo `deshacer` restaura el valor anterior del usuario.
