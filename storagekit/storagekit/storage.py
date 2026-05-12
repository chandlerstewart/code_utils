"""
Async S3-compatible file storage — works with AWS S3 and Cloudflare R2.
"""

from __future__ import annotations

from typing import IO, Any, Union

import aioboto3
from botocore.exceptions import ClientError


class StorageError(Exception):
    """Raised when a storage operation fails."""

    def __init__(self, message: str, *, key: str | None = None) -> None:
        super().__init__(message)
        self.key = key


class FileNotFoundError(StorageError):
    """Raised when a requested key does not exist."""


class Storage:
    """
    Async S3-compatible storage client.

    Works with AWS S3, Cloudflare R2, MinIO, or any S3-compatible service.

    Parameters
    ----------
    bucket:
        Default bucket name.
    access_key_id:
        AWS access key ID (or R2 equivalent).
    secret_access_key:
        AWS secret access key (or R2 equivalent).
    region:
        AWS region. Defaults to ``"us-east-1"``.
    endpoint_url:
        Custom endpoint URL. Set this for Cloudflare R2:
        ``"https://<account_id>.r2.cloudflarestorage.com"``
        Leave ``None`` for standard AWS S3.

    Examples
    --------
    AWS S3::

        storage = Storage(
            bucket="my-bucket",
            access_key_id="AKIA...",
            secret_access_key="...",
            region="us-east-1",
        )

    Cloudflare R2::

        storage = Storage(
            bucket="my-bucket",
            access_key_id="...",
            secret_access_key="...",
            endpoint_url="https://<account_id>.r2.cloudflarestorage.com",
        )
    """

    def __init__(
        self,
        bucket: str,
        *,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
        endpoint_url: str | None = None,
    ) -> None:
        self._bucket = bucket
        self._endpoint_url = endpoint_url
        self._region = region
        self._session = aioboto3.Session(
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )
        self._client_cm: Any = None
        self._s3: Any = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def startup(self) -> None:
        """Open the S3 client. Call once on application startup."""
        self._client_cm = self._session.client(
            "s3", endpoint_url=self._endpoint_url
        )
        self._s3 = await self._client_cm.__aenter__()

    async def shutdown(self) -> None:
        """Close the S3 client. Call on application shutdown."""
        if self._client_cm is not None:
            await self._client_cm.__aexit__(None, None, None)
            self._client_cm = None
            self._s3 = None

    async def __aenter__(self) -> "Storage":
        await self.startup()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.shutdown()

    def _check_started(self) -> None:
        if self._s3 is None:
            raise RuntimeError("Storage not started. Call startup() first.")

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    async def upload(
        self,
        key: str,
        data: bytes | IO[bytes],
        *,
        content_type: str | None = None,
        metadata: dict[str, str] | None = None,
        bucket: str | None = None,
    ) -> None:
        """
        Upload a file.

        Parameters
        ----------
        key:
            Object key (path in the bucket), e.g. ``"avatars/user_123.jpg"``.
        data:
            File bytes or a file-like object opened in binary mode.
        content_type:
            MIME type, e.g. ``"image/jpeg"``.  Set this so browsers serve
            the file correctly when accessed via a presigned URL.
        metadata:
            Custom key-value metadata stored alongside the object.
        bucket:
            Override the default bucket.
        """
        self._check_started()
        kwargs: dict[str, Any] = {
            "Bucket": bucket or self._bucket,
            "Key": key,
            "Body": data,
        }
        if content_type:
            kwargs["ContentType"] = content_type
        if metadata:
            kwargs["Metadata"] = metadata

        try:
            await self._s3.put_object(**kwargs)
        except ClientError as e:
            raise StorageError(str(e), key=key) from e

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------

    async def download(self, key: str, *, bucket: str | None = None) -> bytes:
        """
        Download a file and return its contents as bytes.

        Raises
        ------
        FileNotFoundError:
            If the key does not exist.
        """
        self._check_started()
        try:
            response = await self._s3.get_object(
                Bucket=bucket or self._bucket, Key=key
            )
            return await response["Body"].read()
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code in ("NoSuchKey", "404"):
                raise FileNotFoundError(f"Key not found: {key!r}", key=key) from e
            raise StorageError(str(e), key=key) from e

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    async def delete(self, key: str, *, bucket: str | None = None) -> None:
        """Delete a file. Silently succeeds if the key does not exist."""
        self._check_started()
        try:
            await self._s3.delete_object(Bucket=bucket or self._bucket, Key=key)
        except ClientError as e:
            raise StorageError(str(e), key=key) from e

    # ------------------------------------------------------------------
    # Exists
    # ------------------------------------------------------------------

    async def exists(self, key: str, *, bucket: str | None = None) -> bool:
        """Return ``True`` if the key exists, ``False`` otherwise."""
        self._check_started()
        try:
            await self._s3.head_object(Bucket=bucket or self._bucket, Key=key)
            return True
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code in ("404", "NoSuchKey"):
                return False
            raise StorageError(str(e), key=key) from e

    # ------------------------------------------------------------------
    # Presigned URLs
    # ------------------------------------------------------------------

    async def presigned_download_url(
        self,
        key: str,
        *,
        expires_in: int = 3600,
        bucket: str | None = None,
    ) -> str:
        """
        Generate a presigned URL for downloading a file.

        The URL grants temporary read access to the object without
        requiring AWS credentials.

        Parameters
        ----------
        expires_in:
            URL expiry in seconds. Defaults to 1 hour.
        """
        self._check_started()
        return await self._s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket or self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    async def presigned_upload_url(
        self,
        key: str,
        *,
        expires_in: int = 3600,
        content_type: str | None = None,
        bucket: str | None = None,
    ) -> str:
        """
        Generate a presigned URL for uploading a file directly from the browser.

        The client PUTs the file body to this URL with the correct
        ``Content-Type`` header — no server round-trip required.

        Parameters
        ----------
        expires_in:
            URL expiry in seconds. Defaults to 1 hour.
        content_type:
            If provided, the ``Content-Type`` header must match when uploading.
        """
        self._check_started()
        params: dict[str, Any] = {"Bucket": bucket or self._bucket, "Key": key}
        if content_type:
            params["ContentType"] = content_type
        return await self._s3.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=expires_in,
        )

    # ------------------------------------------------------------------
    # List
    # ------------------------------------------------------------------

    async def list_keys(
        self,
        prefix: str = "",
        *,
        bucket: str | None = None,
        max_keys: int = 1000,
    ) -> list[str]:
        """
        List object keys under a prefix.

        Parameters
        ----------
        prefix:
            Filter keys that start with this prefix, e.g. ``"avatars/"``.
        max_keys:
            Maximum number of keys to return (up to 1000).
        """
        self._check_started()
        try:
            response = await self._s3.list_objects_v2(
                Bucket=bucket or self._bucket,
                Prefix=prefix,
                MaxKeys=max_keys,
            )
            return [obj["Key"] for obj in response.get("Contents", [])]
        except ClientError as e:
            raise StorageError(str(e)) from e

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def bucket(self) -> str:
        return self._bucket
