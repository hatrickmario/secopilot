# Proposal: sesion-perfiles

Issue: [EBI-41](https://linear.app/ebis-lab/issue/EBI-41) · S1-02 · Sprint 1. Recoge los hallazgos de S0-boot
[EBI-125](https://linear.app/ebis-lab/issue/EBI-125) y [EBI-127](https://linear.app/ebis-lab/issue/EBI-127).

## Why

Todo el portal exige sesión (FR-33) y cada operación respeta el perfil de la sesión (FR-27). Es la base de las
demás historias del sprint: dos perfiles, administración y empresa, y el `owner_id` de cada empresa (ADR-008 §3.4
y §3.8).

## What Changes

- Tablas `cuentas` y `sesiones` con la primera migración de Alembic (crea la configuración de Alembic).
- `POST`, `GET` y `DELETE /api/v1/sesion`, con la cookie `secopilot_sesion` y claves con scrypt.
- Dependencias `sesion_actual()`, `administracion_actual()` y `empresa_actual()`; 401 sin sesión y 403 con el perfil
  equivocado. CSRF con `X-Requested-With: secopilot-web`.
- `python -m secopilot.api.crear_cuenta` y las cuentas de desarrollo de `make cuentas` (el objetivo ya está en el
  `Makefile`, decisión P2 del planning).
- Errores RFC 9457 en toda la API.
- `Contenedor` con `en_memoria()` y `desde_config()`, y el fixture común de clientes de prueba (diseño común,
  `backlog/sprints/S1-plan.md` §4).
- G4 exige 401 y 403 declarados en toda operación que no sea `publico` (EBI-127). La prueba «salud sin sesión»
  pasa a comprobarse también con una sesión cerrada (EBI-125).

## Out of scope

- Registro de cuentas desde la interfaz, recuperación de contraseña, varias personas por empresa y permisos finos.
- La pantalla de inicio de sesión (S1-13a).
- Que dos perfiles contra un mismo proceso den resultados independientes (S5-08).
