G2: repositorios, migraciones, cola y aislamiento contra servicios reales de `compose.test.yml` (ADR-008 §5.2).

`make integracion` levanta los servicios y lanza esta carpeta con `--allow-hosts=127.0.0.1`. Las bases las crea
`conftest.py`: `secopilot_test` (cuentas, cada prueba dentro de una transacción que se revierte), `secopilot_test_cola`
(la cola con transacciones reales y varios hilos) y `secopilot_test_migraciones` (`upgrade` → `downgrade base` →
`upgrade`). Los contratos `contrato_*` de `tests/unitarias/` se repiten aquí sobre las implementaciones SQL.
