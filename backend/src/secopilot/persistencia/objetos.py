"""Almacén de objetos sobre Versity S3 Gateway (ADR-001, ADR-008 §3.4): los originales, tal cual.

Cada operación recibe `owner_id` de palabra clave y rechaza una clave que no cuelga del prefijo de ese propietario.
"""

from collections.abc import Iterator
from typing import Any, BinaryIO

import boto3
from botocore.client import Config as ConfigBoto
from botocore.exceptions import ClientError
from pydantic_settings import BaseSettings, SettingsConfigDict

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import ClaveAjena, prefijo_objetos

TAMANO_TROZO = 1024 * 1024


class ConfigS3(BaseSettings):
    """Variables `SECOPILOT_S3_*` del entorno o de `.env`. Los valores por defecto son los de desarrollo (`.env.example`)."""

    model_config = SettingsConfigDict(env_prefix="SECOPILOT_S3_", env_file=".env", extra="ignore")

    endpoint: str = "http://127.0.0.1:7070"
    clave_acceso: str = "secopilot_dev"
    clave_secreta: str = "secopilot_dev_secreto"
    bucket: str = "secopilot"


def _ausente(error: ClientError) -> bool:
    return str(error.response.get("Error", {}).get("Code")) in {"NoSuchKey", "404", "NotFound"}


class AlmacenObjetosS3:
    """`AlmacenObjetos` (`servicios.puertos`) sobre un bucket de Versity. Crea el bucket al guardar por primera vez si falta."""

    def __init__(self, cliente: Any, bucket: str) -> None:
        self._cliente = cliente
        self._bucket = bucket
        self._bucket_listo = False

    @classmethod
    def desde_config(cls, config: ConfigS3 | None = None) -> "AlmacenObjetosS3":
        """Cliente de `config` (por defecto, el del entorno). No conecta hasta la primera operación."""
        config = config or ConfigS3()
        cliente = boto3.client(
            "s3",
            endpoint_url=config.endpoint,
            aws_access_key_id=config.clave_acceso,
            aws_secret_access_key=config.clave_secreta,
            region_name="us-east-1",
            config=ConfigBoto(s3={"addressing_style": "path"}),
        )
        return cls(cliente, config.bucket)

    @staticmethod
    def _comprobar(clave: str, owner_id: OwnerId) -> None:
        if not clave.startswith(prefijo_objetos(owner_id)):
            raise ClaveAjena(clave)

    def _asegurar_bucket(self) -> None:
        existentes = {b["Name"] for b in self._cliente.list_buckets().get("Buckets", [])}
        if self._bucket not in existentes:
            self._cliente.create_bucket(Bucket=self._bucket)
        self._bucket_listo = True

    def guardar(self, clave: str, contenido: BinaryIO, *, owner_id: OwnerId) -> None:
        """Guarda el objeto tal cual, leyendo `contenido` desde su posición actual."""
        self._comprobar(clave, owner_id)
        if not self._bucket_listo:
            self._asegurar_bucket()
        self._cliente.upload_fileobj(contenido, self._bucket, clave)

    def abrir(self, clave: str, *, owner_id: OwnerId) -> Iterator[bytes] | None:
        """Los bytes del objeto por trozos, o `None` si no existe."""
        self._comprobar(clave, owner_id)
        try:
            cuerpo = self._cliente.get_object(Bucket=self._bucket, Key=clave)["Body"]
        except ClientError as error:
            if _ausente(error):
                return None
            raise

        def trozos() -> Iterator[bytes]:
            try:
                yield from cuerpo.iter_chunks(TAMANO_TROZO)
            finally:
                cuerpo.close()

        return trozos()

    def eliminar(self, clave: str, *, owner_id: OwnerId) -> None:
        """Borra el objeto; si no existe, no hace nada."""
        self._comprobar(clave, owner_id)
        self._cliente.delete_object(Bucket=self._bucket, Key=clave)
