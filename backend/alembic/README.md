Migraciones de Alembic de la base MariaDB (ADR-008 §3.2). `uv run alembic upgrade head` desde `backend/`; la URL sale
de `SECOPILOT_BASE_DATOS_URL`. Una migración por historia, numeradas por orden (`0001_...`).

Prueba en G1 sin base de datos (`tests/unitarias/test_migraciones.py`): `alembic upgrade head --sql` con la URL de
MariaDB debe crear cada tabla de `Base.metadata`. `upgrade`, `downgrade base` y `alembic check` contra MariaDB son de G2.
