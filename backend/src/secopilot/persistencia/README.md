Capa 3. Modelos SQLAlchemy y repositorios de MariaDB, S3 y Qdrant, siempre filtrados por `owner_id` (ADR-008 §3.4 y §3.15).

- `base.py`: `Base`, `crear_motor(url)`, `crear_fabrica(motor)` e `importar_modelos()`. Este último importa todos los
  módulos del paquete, y `alembic/env.py` lo llama: un modelo nuevo entra en `Base.metadata` sin tocar `env.py`.
- Los almacenes implementan los `Protocol` de `servicios.puertos` (por estructura, sin importarlos) y devuelven tipos de
  `dominio`, no filas de SQLAlchemy.
