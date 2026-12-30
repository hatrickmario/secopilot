"""Repetir una transacción que InnoDB aborta por interbloqueo (ADR-008 §3.7)."""

import random
from collections.abc import Callable

from sqlalchemy.exc import DBAPIError

ER_LOCK_DEADLOCK = 1213  # InnoDB abortó la transacción por interbloqueo y pide repetirla
ER_CHECKREAD = 1020  # con `innodb_snapshot_isolation`, otra confirmó la fila tras la instantánea (ADR-002)
INTENTOS_INTERBLOQUEO = 3  # transacciones como mucho, la primera incluida
ESPERA_INTERBLOQUEO_S = 0.05  # base de la espera entre intentos; crece con cada uno y lleva algo de azar


def es_interbloqueo(error: BaseException) -> bool:
    """El error es, o viene de, el 1213 o el 1020 de MariaDB: repetir la transacción entera los resuelve.

    Son `Deadlock found when trying to get lock` y `Record has changed since last read`.

    Dentro de un punto de salvaguarda llega envuelto: el aborto ya lo borró y deshacerlo falla con otro código.
    """
    actual: BaseException | None = error
    while actual is not None:
        if isinstance(actual, DBAPIError):
            argumentos: tuple[object, ...] = getattr(actual.orig, "args", ())
            if argumentos and argumentos[0] in (ER_LOCK_DEADLOCK, ER_CHECKREAD):
                return True
        actual = actual.__context__
    return False


def repetir_si_hay_interbloqueo[T](
    transaccion: Callable[[], T], errores: type[DBAPIError], esperar: Callable[[float], None]
) -> T:
    """Ejecuta `transaccion`; si falla por interbloqueo, la repite entera. Es seguro: el aborto deshace todo."""
    intento = 1
    while True:
        try:
            return transaccion()
        except errores as error:
            if not es_interbloqueo(error) or intento >= INTENTOS_INTERBLOQUEO:
                raise
        esperar(ESPERA_INTERBLOQUEO_S * intento * (1 + random.random()))  # noqa: S311 (no es criptografía)
        intento += 1
