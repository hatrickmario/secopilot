## 1. Tareas

- [x] 1.1 (tester) `_licitacion_publicada_grabada` y los dos escenarios con `usa_modelo` sobre la extracción grabada;
  prueba del escenario nuevo; evidencia de rojo (falta la grabación)
- [x] 1.2 (tester) Comprobar la categoría de la extracción grabada para los requisitos de S1-11b (Decisions)
- [x] 1.3 `make grabar PRUEBA=…` por la sesión del run con la autorización de MJ (P7, §4.11); commit `Role: dev` con
  las grabaciones nuevas y sin las que nadie reproduce
- [x] 1.4 (dev) G3 de empresa exige estados exactos: quitar el `TODO(HITL-4)` de `test_flujo_empresa.py`
- [ ] 1.5 PR con `hitl-approved` (HITL-3 por `backend/tests/grabaciones/**`)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_valorar_requisitos.py`, con `@pytest.mark.scenario`,
`@pytest.mark.usa_modelo` y `ClienteReproductor`:

- `valoracion-extraccion-real:valoracion-sobre-la-extraccion-grabada` → FR-14
- `valorar-requisitos:existencia-y-representacion-legal` y `valorar-requisitos:objeto-de-la-experiencia` (existentes)
  pasan al helper grabado, sin cambiar sus aserciones

E2E (G3, del dev): `backend/tests/e2e/test_flujo_empresa.py` exige un estado valorado en los requisitos de
existencia y de experiencia, sin la tolerancia a `grabacion_faltante`. No es un escenario de la spec, porque `trace`
solo lee el JUnit de G1, pero la CI lo corre en G3.

## Contact set

- `backend/tests/aceptacion/test_valorar_requisitos.py`
- `backend/tests/grabaciones/valoracion/**`
- `backend/tests/e2e/test_flujo_empresa.py`

## Contracts changed

none

## Desviaciones

- El helper de la aceptación no descarta el requisito sembrado: con la validación grabada queda
  `validado_automaticamente` y el descarte responde 409. Publica los tres requisitos, como G3.
- El embebedor y el reordenador del helper ya coinciden con los de `worker_determinista.py`.
