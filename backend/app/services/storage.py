"""Object storage service supporting Supabase Storage (REST & S3 SigV4) with dev/test local fallback."""
from contextlib import contextmanager
import datetime
import hashlib
import hmac
import os
import tempfile
from typing import Dict, Iterator, Optional
from urllib.parse import quote, urlparse
import uuid

import httpx

from app.core.config import get_settings


class StorageError(RuntimeError):
    """Raised when persistent document storage fails or a stored file cannot be retrieved."""


def _is_real_secret(value: str) -> bool:
    cleaned = (value or "").strip()
    return bool(cleaned and cleaned not in {"value", "<your-supabase-service-role-key>", "REPLACE_WITH_SUPABASE_SERVICE_ROLE_KEY"})


def active_storage_backend() -> str:
    settings = get_settings()
    if (
        (settings.SUPABASE_S3_ENDPOINT or "").strip()
        and _is_real_secret(settings.SUPABASE_S3_ACCESS_KEY_ID)
        and _is_real_secret(settings.SUPABASE_S3_SECRET_ACCESS_KEY)
    ):
        return "supabase_s3"
    if (settings.SUPABASE_URL or "").strip() and _is_real_secret(settings.SUPABASE_SERVICE_ROLE_KEY):
        return "supabase_rest"
    if settings.ENVIRONMENT.lower() == "production":
        raise StorageError(
            "Persistent Supabase Storage is required in production. "
            "Configure SUPABASE_S3_ENDPOINT/SUPABASE_S3_ACCESS_KEY_ID/SUPABASE_S3_SECRET_ACCESS_KEY "
            "or SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY."
        )
    return "local"


def build_object_key(project_id: int, ext: str) -> str:
    return f"projects/{project_id}/{project_id}_{uuid.uuid4().hex}{ext}"


def _s3_signed_request(
    method: str,
    bucket: str,
    object_key: str,
    data: bytes = b"",
    content_type: Optional[str] = None,
) -> httpx.Response:
    settings = get_settings()
    endpoint = settings.SUPABASE_S3_ENDPOINT.strip().rstrip("/")
    parsed = urlparse(endpoint)
    host = parsed.netloc
    base_path = parsed.path.rstrip("/")
    canonical_uri = f"{base_path}/{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    region = (settings.SUPABASE_S3_REGION or "ap-northeast-1").strip()
    access_key = settings.SUPABASE_S3_ACCESS_KEY_ID.strip()
    secret_key = settings.SUPABASE_S3_SECRET_ACCESS_KEY.strip()

    now = datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(data).hexdigest()

    canonical_headers = (
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical_request = f"{method}\n{canonical_uri}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
    scope = f"{date_stamp}/{region}/s3/aws4_request"
    string_to_sign = (
        f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n"
        + hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
    )

    def _sign(k: bytes, msg: str) -> bytes:
        return hmac.new(k, msg.encode("utf-8"), hashlib.sha256).digest()

    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, "s3")
    signing_key = _sign(k_service, "aws4_request")
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    headers = {
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed_headers}, Signature={signature}",
    }
    if content_type and method == "PUT":
        headers["Content-Type"] = content_type

    url = f"{parsed.scheme}://{host}{canonical_uri}"
    return httpx.request(method, url, headers=headers, content=data if data else None, timeout=30.0)


def _rest_request(
    method: str,
    bucket: str,
    object_key: str,
    data: bytes = b"",
    content_type: Optional[str] = None,
) -> httpx.Response:
    settings = get_settings()
    base = settings.SUPABASE_URL.strip().rstrip("/")
    service_key = settings.SUPABASE_SERVICE_ROLE_KEY.strip()
    path = f"/storage/v1/object/{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    if method == "HEAD":
        path = f"/storage/v1/object/info/{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    headers = {
        "Authorization": f"Bearer {service_key}",
        "apikey": service_key,
    }
    if content_type and method in ("POST", "PUT"):
        headers["Content-Type"] = content_type
    if method == "POST":
        headers["x-upsert"] = "true"
    return httpx.request(method, f"{base}{path}", headers=headers, content=data if data else None, timeout=30.0)


def upload_file_bytes(object_key: str, content: bytes, content_type: Optional[str] = None) -> Dict[str, Optional[str]]:
    settings = get_settings()
    backend = active_storage_backend()
    bucket = (settings.SUPABASE_STORAGE_BUCKET or "engiai-documents").strip()

    if backend == "supabase_s3":
        try:
            res = _s3_signed_request("PUT", bucket, object_key, data=content, content_type=content_type or "application/octet-stream")
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase S3 upload request failed: {type(exc).__name__}") from exc
        if res.status_code not in (200, 201):
            raise StorageError(f"Supabase S3 upload failed (HTTP {res.status_code}) for bucket '{bucket}'.")
        return {
            "storage_backend": "supabase_s3",
            "storage_bucket": bucket,
            "object_key": object_key,
            "storage_path": f"s3://{bucket}/{object_key}",
        }

    if backend == "supabase_rest":
        try:
            res = _rest_request("POST", bucket, object_key, data=content, content_type=content_type or "application/octet-stream")
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase REST storage upload failed: {type(exc).__name__}") from exc
        if res.status_code not in (200, 201):
            raise StorageError(f"Supabase Storage upload failed (HTTP {res.status_code}) for bucket '{bucket}'.")
        return {
            "storage_backend": "supabase_rest",
            "storage_bucket": bucket,
            "object_key": object_key,
            "storage_path": f"supabase://{bucket}/{object_key}",
        }

    # Local dev/test fallback
    local_name = os.path.basename(object_key)
    dest = os.path.join(settings.STORAGE_DIR, local_name)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(content)
    return {
        "storage_backend": "local",
        "storage_bucket": None,
        "object_key": local_name,
        "storage_path": dest,
    }


def download_file_bytes(
    storage_backend: Optional[str],
    storage_bucket: Optional[str],
    object_key: Optional[str],
    storage_path: str,
) -> bytes:
    settings = get_settings()
    bucket = (storage_bucket or settings.SUPABASE_STORAGE_BUCKET or "engiai-documents").strip()

    if object_key and storage_backend == "supabase_s3":
        try:
            res = _s3_signed_request("GET", bucket, object_key)
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase S3 download failed: {type(exc).__name__}") from exc
        if res.status_code == 404:
            raise StorageError(f"Stored file '{object_key}' not found in Supabase bucket '{bucket}'.")
        if res.status_code != 200:
            raise StorageError(f"Supabase S3 download failed (HTTP {res.status_code}).")
        return res.content

    if object_key and storage_backend == "supabase_rest":
        try:
            res = _rest_request("GET", bucket, object_key)
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase Storage download failed: {type(exc).__name__}") from exc
        if res.status_code == 404:
            raise StorageError(f"Stored file '{object_key}' not found in Supabase bucket '{bucket}'.")
        if res.status_code != 200:
            raise StorageError(f"Supabase Storage download failed (HTTP {res.status_code}).")
        return res.content

    if storage_path and os.path.exists(storage_path):
        with open(storage_path, "rb") as f:
            return f.read()

    if not object_key or storage_backend in (None, "local"):
        raise StorageError(
            f"Source file missing from persistent storage (no such file: '{storage_path}'). "
            "This legacy record was stored on ephemeral disk; please delete or re-upload the document."
        )
    raise StorageError(f"Unsupported storage backend '{storage_backend}' for object '{object_key}'.")


def object_exists(
    storage_backend: Optional[str],
    storage_bucket: Optional[str],
    object_key: Optional[str],
    storage_path: str,
) -> bool:
    settings = get_settings()
    bucket = (storage_bucket or settings.SUPABASE_STORAGE_BUCKET or "engiai-documents").strip()

    if object_key and storage_backend == "supabase_s3":
        try:
            return _s3_signed_request("HEAD", bucket, object_key).status_code == 200
        except httpx.HTTPError:
            return False

    if object_key and storage_backend == "supabase_rest":
        try:
            return _rest_request("HEAD", bucket, object_key).status_code == 200
        except httpx.HTTPError:
            return False

    return bool(storage_path and os.path.exists(storage_path))


def delete_stored_file(
    storage_backend: Optional[str],
    storage_bucket: Optional[str],
    object_key: Optional[str],
    storage_path: str,
) -> None:
    settings = get_settings()
    bucket = (storage_bucket or settings.SUPABASE_STORAGE_BUCKET or "engiai-documents").strip()

    if object_key and storage_backend == "supabase_s3":
        try:
            _s3_signed_request("DELETE", bucket, object_key)
        except httpx.HTTPError:
            pass
        return

    if object_key and storage_backend == "supabase_rest":
        try:
            _rest_request("DELETE", bucket, object_key)
        except httpx.HTTPError:
            pass
        return

    if storage_path and os.path.exists(storage_path):
        try:
            os.remove(storage_path)
        except OSError:
            pass


@contextmanager
def materialize_temp_file(data: bytes, filename: str) -> Iterator[str]:
    ext = os.path.splitext(os.path.basename(filename or "upload.bin"))[1]
    with tempfile.TemporaryDirectory(prefix="engiai_") as tmpdir:
        tmp_path = os.path.join(tmpdir, f"doc{ext}")
        with open(tmp_path, "wb") as f:
            f.write(data)
        yield tmp_path
