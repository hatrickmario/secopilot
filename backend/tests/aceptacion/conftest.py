"""Pruebas de aceptación: una por FR, con `@pytest.mark.fr("FR-NN")` y `@pytest.mark.scenario` (ADR-007 §8.4).

Un FR que se construye en varios issues tiene una prueba por issue. Cada issue añade sus escenarios y no
modifica los que ya existen.
"""
