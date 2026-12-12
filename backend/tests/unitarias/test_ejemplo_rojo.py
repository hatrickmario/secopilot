"""PR de ejemplo de S0-03: una prueba que falla a propósito. La CI debe bloquear el PR (G1). No se fusiona."""


def test_ejemplo_que_falla() -> None:
    assert 1 + 1 == 3
