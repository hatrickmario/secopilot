Capa 2. Casos de uso; definen los límites de transacción (ADR-008 §3.15).

- `puertos.py`: los `Protocol` que un caso de uso necesita de la persistencia (hoy `AlmacenCuentas` y `AlmacenTrabajos`). Solo hablan con
  tipos de `dominio`.
- `memoria.py`: sus implementaciones en memoria, deterministas y sin E/S, para G1 (ADR-008 §3.14: SQLite está
  descartado). Las reales viven en `persistencia`.
- `contenedor.py`: `Contenedor.en_memoria()` usa las de memoria y `Contenedor.desde_config()` las de `persistencia`.
  Cada historia añade su almacén como argumento del constructor, su `Protocol` a `puertos.py` y su implementación a
  `memoria.py`.
- `etapas.py`: `RegistroEtapas`, las funciones de cada etapa del worker y las que están activas.
- `avance.py`: avance por ámbito y su ETag; lee la cola solo por `AlmacenTrabajos`. `obtener_avance_de` (el de las
  rutas) exige `tipo_propietario` y `owner_id`; `obtener_avance`, sin propietario, es solo para pruebas.
