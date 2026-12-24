import logging
from typing import Protocol

from app.core.config import settings
from app.core.supabase import create_admin_client

logger = logging.getLogger(__name__)


class StorageProvider(Protocol):
    def upload(self, path: str, data: bytes, content_type: str) -> None: ...

    def download(self, path: str) -> bytes: ...

    def delete(self, path: str) -> None: ...


class SupabaseStorageProvider:
    """Tenant-isolated private Supabase Storage adapter."""

    def __init__(self, bucket: str | None = None) -> None:
        self.bucket = bucket or settings.STORAGE_BUCKET_IMPORTS
        self._bucket_checked = False

    def _ensure_private_bucket(self, client) -> None:
        if self._bucket_checked:
            return
        try:
            buckets = client.storage.list_buckets()
            existing = {getattr(b, "name", None) or getattr(b, "id", None) for b in buckets}
            if self.bucket not in existing:
                client.storage.create_bucket(
                    self.bucket,
                    options={"public": False, "file_size_limit": settings.MAX_UPLOAD_SIZE_BYTES},
                )
        except Exception:
            logger.warning("Could not verify/create private storage bucket %s", self.bucket, exc_info=True)
        finally:
            self._bucket_checked = True

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        client = create_admin_client()
        self._ensure_private_bucket(client)
        client.storage.from_(self.bucket).upload(
            path=path,
            file=data,
            file_options={"content-type": content_type, "upsert": "false"},
        )

    def download(self, path: str) -> bytes:
        client = create_admin_client()
        return client.storage.from_(self.bucket).download(path)

    def delete(self, path: str) -> None:
        client = create_admin_client()
        try:
            client.storage.from_(self.bucket).remove([path])
        except Exception:
            logger.warning("Failed to delete storage object %s from %s", path, self.bucket, exc_info=True)


def get_storage_provider() -> StorageProvider:
    return SupabaseStorageProvider()
