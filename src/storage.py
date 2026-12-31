from __future__ import annotations

import mimetypes
import shutil
from pathlib import Path

import boto3
import requests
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


class GitHubReleasesStorage(BaseStorage):
    """Card-free $0 private storage backed by GitHub Release assets.

    Keys use format `gh:<asset_id>:<filename>` so both the Cloudflare Worker
    and GitHub Actions can stream, download, or delete assets in 1 API call.
    """

    def __init__(self, repo: str, token: str) -> None:
        if not (repo and "/" in repo and token):
            raise ValueError("GitHub Releases storage requires GITHUB_REPOSITORY (owner/repo) and GITHUB_TOKEN")
        self.repo = repo.strip()
        self.api_base = f"https://api.github.com/repos/{self.repo}"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self._release_cache: dict[str, dict[str, str]] = {}

    @staticmethod
    def _parse_key(key: str) -> tuple[str, str]:
        parts = key.split(":", 2)
        if len(parts) != 3 or parts[0] != "gh" or not parts[1].isdigit():
            raise ValueError(f"Invalid GitHub Release asset key: {key!r}")
        return parts[1], parts[2]

    def _get_or_create_release(self, tag: str) -> dict[str, str]:
        if tag in self._release_cache:
            return self._release_cache[tag]
        resp = requests.get(f"{self.api_base}/releases/tags/{tag}", headers=self.headers, timeout=30)
        if resp.status_code == 404:
            resp = requests.post(
                f"{self.api_base}/releases",
                headers=self.headers,
                json={
                    "tag_name": tag,
                    "name": f"Media Batch {tag.removeprefix('media-')}",
                    "body": "Temporary private media assets for daily song review. Auto-deleted after upload or 7 days.",
                    "prerelease": True,
                },
                timeout=30,
            )
        resp.raise_for_status()
        data = resp.json()
        info = {
            "id": str(data["id"]),
            "upload_url": str(data["upload_url"]).split("{", 1)[0],
        }
        self._release_cache[tag] = info
        return info

    def upload_file(self, local_path: Path, key: str, content_type: str | None = None) -> str:
        clean_key = key.lstrip("/")
        batch_part, _, asset_name = clean_key.partition("/")
        if not asset_name:
            batch_part, asset_name = "misc", batch_part
        tag = f"media-{batch_part}"
        release = self._get_or_create_release(tag)
        ctype = content_type or mimetypes.guess_type(str(local_path))[0] or "application/octet-stream"
        upload_headers = {**self.headers, "Content-Type": ctype}
        with open(local_path, "rb") as fh:
            resp = requests.post(
                release["upload_url"],
                params={"name": asset_name},
                headers=upload_headers,
                data=fh,
                timeout=300,
            )
        resp.raise_for_status()
        asset_id = str(resp.json()["id"])
        return f"gh:{asset_id}:{asset_name}"

    def download_file(self, key: str, local_path: Path) -> Path:
        asset_id, _ = self._parse_key(key)
        # Do NOT forward GitHub Authorization header to signed CDN redirect
        dl_headers = {**self.headers, "Accept": "application/octet-stream"}
        meta = requests.get(
            f"{self.api_base}/releases/assets/{asset_id}",
            headers=dl_headers,
            allow_redirects=False,
            timeout=30,
        )
        if meta.status_code in {301, 302, 303, 307, 308} and meta.headers.get("Location"):
            stream_resp = requests.get(meta.headers["Location"], stream=True, timeout=300)
        else:
            meta.raise_for_status()
            stream_resp = meta
        stream_resp.raise_for_status()
        local_path.parent.mkdir(parents=True, exist_ok=True)
        with open(local_path, "wb") as out:
            for chunk in stream_resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    out.write(chunk)
        return local_path

    def delete_object(self, key: str) -> None:
        asset_id, _ = self._parse_key(key)
        resp = requests.delete(f"{self.api_base}/releases/assets/{asset_id}", headers=self.headers, timeout=30)
        if resp.status_code not in {200, 204, 404}:
            resp.raise_for_status()


def create_storage(settings: Settings) -> BaseStorage:
    if settings.storage_backend == "github":
        return GitHubReleasesStorage(
            repo=settings.github_repository,
            token=settings.github_token,
        )
    if settings.storage_backend == "r2":
        return CloudflareR2Storage(
            bucket_name=settings.r2_bucket_name,
            endpoint_url=settings.r2_endpoint_url,
            access_key_id=settings.r2_access_key_id,
            secret_access_key=settings.r2_secret_access_key,
        )
    return LocalStorage(settings.local_storage_dir)
