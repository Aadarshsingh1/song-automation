from __future__ import annotations

import mimetypes
import shutil
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig

from src.config import Settings


class BaseStorage:
    def upload_file(self, local_path: Path, key: str, content_type: str | None = None) -> str:
        raise NotImplementedError

    def download_file(self, key: str, local_path: Path) -> Path:
        raise NotImplementedError

    def delete_object(self, key: str) -> None:
        raise NotImplementedError


class LocalStorage(BaseStorage):
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _target(self, key: str) -> Path:
        safe_key = key.lstrip("/").replace("..", "_")
        target = self.base_dir / safe_key
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def upload_file(self, local_path: Path, key: str, content_type: str | None = None) -> str:
        target = self._target(key)
        shutil.copy2(local_path, target)
        return key.lstrip("/")

    def download_file(self, key: str, local_path: Path) -> Path:
        src = self._target(key)
        if not src.exists():
            raise FileNotFoundError(f"Local storage object not found: {src}")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, local_path)
        return local_path

    def delete_object(self, key: str) -> None:
        target = self._target(key)
        if target.exists():
            target.unlink()


class CloudflareR2Storage(BaseStorage):
    def __init__(
        self,
        bucket_name: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        if not (bucket_name and endpoint_url and access_key_id and secret_access_key):
            raise ValueError(
                "R2 storage requires R2_BUCKET_NAME, R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY"
            )
        self.bucket_name = bucket_name
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            config=BotoConfig(signature_version="s3v4"),
        )

    def upload_file(self, local_path: Path, key: str, content_type: str | None = None) -> str:
        clean_key = key.lstrip("/")
        ctype = content_type or mimetypes.guess_type(str(local_path))[0] or "application/octet-stream"
        self.client.upload_file(
            str(local_path),
            self.bucket_name,
            clean_key,
            ExtraArgs={"ContentType": ctype},
        )
        return clean_key

    def download_file(self, key: str, local_path: Path) -> Path:
        clean_key = key.lstrip("/")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket_name, clean_key, str(local_path))
        return local_path

    def delete_object(self, key: str) -> None:
        clean_key = key.lstrip("/")
        self.client.delete_object(Bucket=self.bucket_name, Key=clean_key)


def create_storage(settings: Settings) -> BaseStorage:
    if settings.storage_backend == "r2":
        return CloudflareR2Storage(
            bucket_name=settings.r2_bucket_name,
            endpoint_url=settings.r2_endpoint_url,
            access_key_id=settings.r2_access_key_id,
            secret_access_key=settings.r2_secret_access_key,
        )
    return LocalStorage(settings.local_storage_dir)
