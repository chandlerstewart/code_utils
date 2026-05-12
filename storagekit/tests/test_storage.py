"""Tests for Storage — S3 client is mocked directly."""

import pytest
from unittest.mock import AsyncMock, MagicMock, call
from botocore.exceptions import ClientError

from storagekit import FileNotFoundError, Storage, StorageError


BUCKET = "test-bucket"


def _client_error(code: str) -> ClientError:
    return ClientError(
        {"Error": {"Code": code, "Message": "mocked error"}},
        "OperationName",
    )


def _make_storage() -> Storage:
    return Storage(
        bucket=BUCKET,
        access_key_id="test",
        secret_access_key="test",
        region="us-east-1",
    )


def _mock_s3(*, get_body: bytes = b"content") -> MagicMock:
    """Build a mock S3 async client with sensible defaults."""
    s3 = MagicMock()
    s3.put_object = AsyncMock(return_value={})
    s3.delete_object = AsyncMock(return_value={})
    s3.head_object = AsyncMock(return_value={})
    s3.list_objects_v2 = AsyncMock(return_value={"Contents": []})
    s3.generate_presigned_url = AsyncMock(
        return_value=f"https://s3.amazonaws.com/{BUCKET}/key?sig=abc"
    )
    # get_object returns a response dict with an async Body
    body = MagicMock()
    body.read = AsyncMock(return_value=get_body)
    s3.get_object = AsyncMock(return_value={"Body": body})
    return s3


@pytest.fixture
def s3():
    return _mock_s3()


@pytest.fixture
def storage(s3):
    st = _make_storage()
    st._s3 = s3
    return st


# ---------------------------------------------------------------------------
# Startup / shutdown
# ---------------------------------------------------------------------------

async def test_startup_sets_s3():
    st = _make_storage()
    # Patch the aioboto3 session so startup() doesn't open a real connection
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=MagicMock())
    mock_client.__aexit__ = AsyncMock(return_value=None)
    st._session = MagicMock()
    st._session.client = MagicMock(return_value=mock_client)

    await st.startup()
    assert st._s3 is not None
    await st.shutdown()


async def test_shutdown_clears_s3():
    st = _make_storage()
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=MagicMock())
    mock_client.__aexit__ = AsyncMock(return_value=None)
    st._session = MagicMock()
    st._session.client = MagicMock(return_value=mock_client)

    await st.startup()
    await st.shutdown()
    assert st._s3 is None


async def test_context_manager():
    st = _make_storage()
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=MagicMock())
    mock_client.__aexit__ = AsyncMock(return_value=None)
    st._session = MagicMock()
    st._session.client = MagicMock(return_value=mock_client)

    async with st:
        assert st._s3 is not None
    assert st._s3 is None


async def test_not_started_raises():
    st = _make_storage()
    with pytest.raises(RuntimeError, match="not started"):
        await st.upload("key.txt", b"data")


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

async def test_upload_calls_put_object(storage, s3):
    await storage.upload("hello.txt", b"Hello, world!")
    s3.put_object.assert_called_once_with(
        Bucket=BUCKET, Key="hello.txt", Body=b"Hello, world!"
    )


async def test_upload_with_content_type(storage, s3):
    await storage.upload("image.jpg", b"\xff\xd8", content_type="image/jpeg")
    call_kwargs = s3.put_object.call_args.kwargs
    assert call_kwargs["ContentType"] == "image/jpeg"


async def test_upload_with_metadata(storage, s3):
    await storage.upload("doc.txt", b"hi", metadata={"owner": "alice"})
    call_kwargs = s3.put_object.call_args.kwargs
    assert call_kwargs["Metadata"] == {"owner": "alice"}


async def test_upload_s3_error_raises_storage_error(storage, s3):
    s3.put_object.side_effect = _client_error("InternalError")
    with pytest.raises(StorageError):
        await storage.upload("bad.txt", b"data")


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

async def test_download_returns_bytes(storage, s3):
    body = MagicMock()
    body.read = AsyncMock(return_value=b"file contents")
    s3.get_object.return_value = {"Body": body}

    result = await storage.download("hello.txt")
    assert result == b"file contents"
    s3.get_object.assert_called_once_with(Bucket=BUCKET, Key="hello.txt")


async def test_download_missing_raises_file_not_found(storage, s3):
    s3.get_object.side_effect = _client_error("NoSuchKey")
    with pytest.raises(FileNotFoundError) as exc_info:
        await storage.download("gone.txt")
    assert exc_info.value.key == "gone.txt"


async def test_download_other_error_raises_storage_error(storage, s3):
    s3.get_object.side_effect = _client_error("InternalError")
    with pytest.raises(StorageError):
        await storage.download("broken.txt")


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

async def test_delete_calls_s3(storage, s3):
    await storage.delete("file.txt")
    s3.delete_object.assert_called_once_with(Bucket=BUCKET, Key="file.txt")


async def test_delete_s3_error_raises(storage, s3):
    s3.delete_object.side_effect = _client_error("AccessDenied")
    with pytest.raises(StorageError):
        await storage.delete("restricted.txt")


# ---------------------------------------------------------------------------
# Exists
# ---------------------------------------------------------------------------

async def test_exists_true(storage, s3):
    s3.head_object.return_value = {}
    assert await storage.exists("present.txt") is True


async def test_exists_false_on_404(storage, s3):
    s3.head_object.side_effect = _client_error("404")
    assert await storage.exists("absent.txt") is False


async def test_exists_false_on_no_such_key(storage, s3):
    s3.head_object.side_effect = _client_error("NoSuchKey")
    assert await storage.exists("absent.txt") is False


async def test_exists_other_error_raises(storage, s3):
    s3.head_object.side_effect = _client_error("InternalError")
    with pytest.raises(StorageError):
        await storage.exists("broken.txt")


# ---------------------------------------------------------------------------
# List keys
# ---------------------------------------------------------------------------

async def test_list_keys_returns_matching(storage, s3):
    s3.list_objects_v2.return_value = {
        "Contents": [{"Key": "images/a.jpg"}, {"Key": "images/b.jpg"}]
    }
    keys = await storage.list_keys(prefix="images/")
    assert set(keys) == {"images/a.jpg", "images/b.jpg"}
    s3.list_objects_v2.assert_called_once_with(
        Bucket=BUCKET, Prefix="images/", MaxKeys=1000
    )


async def test_list_keys_empty_result(storage, s3):
    s3.list_objects_v2.return_value = {}
    keys = await storage.list_keys()
    assert keys == []


async def test_list_keys_no_prefix(storage, s3):
    s3.list_objects_v2.return_value = {"Contents": [{"Key": "a.txt"}, {"Key": "b.txt"}]}
    keys = await storage.list_keys()
    assert "a.txt" in keys


async def test_list_keys_max_keys(storage, s3):
    s3.list_objects_v2.return_value = {"Contents": []}
    await storage.list_keys(max_keys=50)
    call_kwargs = s3.list_objects_v2.call_args.kwargs
    assert call_kwargs["MaxKeys"] == 50


# ---------------------------------------------------------------------------
# Presigned URLs
# ---------------------------------------------------------------------------

async def test_presigned_download_url(storage, s3):
    s3.generate_presigned_url.return_value = "https://s3.amazonaws.com/bucket/file.txt?sig=abc"
    url = await storage.presigned_download_url("file.txt")
    assert url.startswith("https://")
    s3.generate_presigned_url.assert_called_once_with(
        "get_object",
        Params={"Bucket": BUCKET, "Key": "file.txt"},
        ExpiresIn=3600,
    )


async def test_presigned_download_url_custom_expiry(storage, s3):
    s3.generate_presigned_url.return_value = "https://s3.example.com/key"
    await storage.presigned_download_url("file.txt", expires_in=300)
    assert s3.generate_presigned_url.call_args.kwargs["ExpiresIn"] == 300


async def test_presigned_upload_url(storage, s3):
    s3.generate_presigned_url.return_value = "https://s3.amazonaws.com/bucket/upload.jpg?sig=xyz"
    url = await storage.presigned_upload_url("upload.jpg", content_type="image/jpeg")
    assert url.startswith("https://")
    params = s3.generate_presigned_url.call_args.kwargs["Params"]
    assert params["ContentType"] == "image/jpeg"
    assert params["Key"] == "upload.jpg"


async def test_presigned_upload_url_no_content_type(storage, s3):
    s3.generate_presigned_url.return_value = "https://s3.example.com/key"
    await storage.presigned_upload_url("file.bin")
    params = s3.generate_presigned_url.call_args.kwargs["Params"]
    assert "ContentType" not in params


# ---------------------------------------------------------------------------
# Bucket override
# ---------------------------------------------------------------------------

async def test_upload_bucket_override(storage, s3):
    await storage.upload("key.txt", b"data", bucket="other-bucket")
    assert s3.put_object.call_args.kwargs["Bucket"] == "other-bucket"


async def test_download_bucket_override(storage, s3):
    body = MagicMock()
    body.read = AsyncMock(return_value=b"x")
    s3.get_object.return_value = {"Body": body}
    await storage.download("key.txt", bucket="other-bucket")
    assert s3.get_object.call_args.kwargs["Bucket"] == "other-bucket"


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

def test_bucket_property():
    s = _make_storage()
    assert s.bucket == BUCKET


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

def test_storage_error_has_key():
    err = StorageError("something went wrong", key="my/file.txt")
    assert err.key == "my/file.txt"
    assert "something went wrong" in str(err)


def test_file_not_found_error_inherits_storage_error():
    err = FileNotFoundError("not found", key="x.txt")
    assert isinstance(err, StorageError)
