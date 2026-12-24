"""Worker de G3: el de `secopilot.trabajos.worker`, con el embebedor, el reordenador y el OCR deterministas.

`Contenedor.desde_config()` usa bge-m3 y bge-reranker, que necesitan el extra `modelos` (sentence-transformers y
torch) y descargan los pesos. En G3 no hay ninguno de los dos, y las pruebas usan los deterministas (ADR-008 §3.11),
igual que la aceptación de `valorar-requisitos`. Todo lo demás (MariaDB, Versity, Qdrant y el `ClienteReproductor`)
es lo del worker real. Se lanza con `python -m tests.e2e.worker_determinista` desde `backend/`.
"""

import logging
import signal
import threading

from secopilot.config import Config
from secopilot.ia.embebedor import EmbebedorDeterminista
from secopilot.ia.reordenador import ReordenadorDeterminista
from secopilot.lectores.ocr import MotorOcrDeterminista
from secopilot.persistencia.indice import IndiceFragmentosQdrant
from secopilot.servicios.valorador import ValoradorModelo
from secopilot.trabajos import worker


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parar = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())
    contenedor, _ = worker.preparar_worker()
    contenedor.motor_ocr = MotorOcrDeterminista()  # como `SECOPILOT_MOTOR_OCR=determinista`
    contenedor.indice = IndiceFragmentosQdrant.desde_config(Config(), EmbebedorDeterminista())
    contenedor.valorador = ValoradorModelo(ReordenadorDeterminista())
    try:
        worker.ejecutar(contenedor, parar)
    finally:
        contenedor.cerrar()


if __name__ == "__main__":
    main()
