"""File storage: local disk (dev) or Azure Blob (cloud).

Containers have ephemeral disks, so production files live in object storage.
Callers go through get_storage() and refer to files by an opaque key
("{user_id}/{name}.ext"), never a raw filesystem path.
"""

from __future__ import annotations

import contextlib
import tempfile
import uuid
from functools import lru_cache
from pathlib import Path
from typing import AsyncIterator, Protocol

from ..config import get_settings

settings = get_settings()


class Storage(Protocol):
    async def save(self, key: str, data: bytes) -> None: ...
    async def read_bytes(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    def localize(self, key: str) -> "contextlib.AbstractAsyncContextManager[Path]": ...


class LocalStorage:
    """Files under upload_dir, for local dev only."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / key

    async def save(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    async def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    async def delete(self, key: str) -> None:
        with contextlib.suppress(OSError):
            self._path(key).unlink()

    @contextlib.asynccontextmanager
    async def localize(self, key: str) -> AsyncIterator[Path]:
        yield self._path(key)


class AzureBlobStorage:
    """Files in an Azure Blob container. Keys map 1:1 to blob names."""

    def __init__(self, connection_string: str, container: str) -> None:
        from azure.storage.blob.aio import BlobServiceClient

        self._service = BlobServiceClient.from_connection_string(connection_string)
        self._container = container
        self._ensured = False

    async def _ensure_container(self) -> None:
        if self._ensured:
            return
        from azure.core.exceptions import ResourceExistsError

        with contextlib.suppress(ResourceExistsError):
            await self._service.create_container(self._container)
        self._ensured = True

    def _blob(self, key: str):
        return self._service.get_blob_client(self._container, key)

    async def save(self, key: str, data: bytes) -> None:
        await self._ensure_container()
        async with self._blob(key) as blob:
            await blob.upload_blob(data, overwrite=True)

    async def read_bytes(self, key: str) -> bytes:
        async with self._blob(key) as blob:
            stream = await blob.download_blob()
            return await stream.readall()

    async def delete(self, key: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        with contextlib.suppress(ResourceNotFoundError):
            async with self._blob(key) as blob:
                await blob.delete_blob()

    @contextlib.asynccontextmanager
    async def localize(self, key: str) -> AsyncIterator[Path]:
        """Download the blob to a temp file so text extraction can read it."""
        data = await self.read_bytes(key)
        tmp = Path(tempfile.gettempdir()) / f"{uuid.uuid4().hex}_{Path(key).name}"
        tmp.write_bytes(data)
        try:
            yield tmp
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()


@lru_cache
def get_storage() -> Storage:
    if settings.storage_backend == "azure_blob":
        if not settings.azure_blob_connection_string:
            raise RuntimeError(
                "STORAGE_BACKEND=azure_blob but AZURE_BLOB_CONNECTION_STRING is empty."
            )
        return AzureBlobStorage(
            settings.azure_blob_connection_string, settings.azure_blob_container
        )
    return LocalStorage(settings.upload_dir)
