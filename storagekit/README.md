# storagekit

Async S3-compatible file storage for Python backends — upload, download, delete, presigned URLs. Works with AWS S3 and Cloudflare R2.

## Installation

```bash
pip install -e .
```

## Quick Start

```python
from storagekit import Storage

storage = Storage(
    bucket="my-bucket",
    access_key_id="AKIA...",
    secret_access_key="...",
    region="us-east-1",
)

await storage.startup()

# Upload
await storage.upload("avatars/user_123.jpg", image_bytes, content_type="image/jpeg")

# Download
data = await storage.download("avatars/user_123.jpg")

# Presigned URL for direct browser access
url = await storage.presigned_download_url("avatars/user_123.jpg", expires_in=3600)

await storage.shutdown()
```

---

## Providers

### AWS S3

```python
storage = Storage(
    bucket="my-bucket",
    access_key_id="AKIA...",
    secret_access_key="...",
    region="us-east-1",
)
```

### Cloudflare R2

R2 is S3-compatible and has no egress fees — recommended for user-facing files.

```python
storage = Storage(
    bucket="my-bucket",
    access_key_id="...",       # R2 API token ID
    secret_access_key="...",   # R2 API token secret
    endpoint_url="https://<account_id>.r2.cloudflarestorage.com",
)
```

---

## Lifecycle

```python
# Explicit startup/shutdown
await storage.startup()
# ... use storage ...
await storage.shutdown()

# Context manager (tests, scripts)
async with Storage(...) as storage:
    await storage.upload(...)
```

With backendkit:

```python
@asynccontextmanager
async def lifespan(app):
    await storage.startup()
    yield
    await storage.shutdown()

kit = BackendKit(lifespan=lifespan)
```

---

## Upload

```python
# From bytes
await storage.upload("reports/q1.pdf", pdf_bytes, content_type="application/pdf")

# With metadata
await storage.upload(
    "avatars/user_42.jpg",
    image_bytes,
    content_type="image/jpeg",
    metadata={"user_id": "42", "uploaded_by": "admin"},
)

# Different bucket
await storage.upload("key.txt", b"data", bucket="other-bucket")
```

---

## Download

```python
data = await storage.download("reports/q1.pdf")  # returns bytes

# Raises FileNotFoundError if key doesn't exist
try:
    data = await storage.download("missing.pdf")
except FileNotFoundError as e:
    print(e.key)  # "missing.pdf"
```

---

## Delete

```python
await storage.delete("old-file.txt")
# Silently succeeds even if the key doesn't exist (S3 delete is idempotent)
```

---

## Check existence

```python
if await storage.exists("avatars/user_123.jpg"):
    ...
```

---

## List keys

```python
# All keys under a prefix
keys = await storage.list_keys(prefix="uploads/user_42/")

# All keys in bucket (up to 1000)
keys = await storage.list_keys()

# Custom limit
keys = await storage.list_keys(prefix="images/", max_keys=100)
```

---

## Presigned URLs

### Download URL — share a file without making it public

```python
url = await storage.presigned_download_url(
    "invoices/inv_123.pdf",
    expires_in=3600,   # 1 hour (default)
)
# Send url to the user — valid for 1 hour
```

### Upload URL — let the browser upload directly to S3

No file passes through your server:

```python
# 1. Generate URL on your server
url = await storage.presigned_upload_url(
    f"avatars/{user_id}.jpg",
    content_type="image/jpeg",
    expires_in=300,  # 5 minutes
)

# 2. Return URL to the client
return {"upload_url": url}

# 3. Client PUTs directly to S3 (JavaScript):
# fetch(upload_url, { method: "PUT", body: file,
#                     headers: { "Content-Type": "image/jpeg" } })
```

---

## Errors

| Exception | When |
|---|---|
| `FileNotFoundError` | Key doesn't exist (`download`, `exists`) |
| `StorageError` | Any other S3/network error |

Both inherit from `StorageError`. `FileNotFoundError` also sets `.key`.

```python
from storagekit import StorageError, FileNotFoundError
```

---

## Integration with backendkit

```python
from backendkit import Endpoint, BadRequestError
from storagekit import Storage

storage = Storage(bucket="uploads", access_key_id=..., secret_access_key=...)

class UploadRequest(BaseModel):
    filename: str
    content_type: str

class UploadResponse(BaseModel):
    upload_url: str
    key: str

@kit.endpoint("/uploads/presign", method="POST")
class PresignUploadEndpoint(Endpoint[UploadRequest, UploadResponse]):
    async def authenticate(self):
        self.user = auth.verify_request(self.context)

    async def handle(self, request: UploadRequest) -> UploadResponse:
        key = f"uploads/{self.user['sub']}/{request.filename}"
        url = await storage.presigned_upload_url(key, content_type=request.content_type)
        return UploadResponse(upload_url=url, key=key)
```

---

## Testing

Mock `_s3` directly — no real S3 connection needed:

```python
from unittest.mock import AsyncMock, MagicMock
from storagekit import Storage

@pytest.fixture
def storage():
    s = Storage(bucket="test", access_key_id="x", secret_access_key="x")
    mock_s3 = MagicMock()
    mock_s3.put_object = AsyncMock(return_value={})
    mock_s3.get_object = AsyncMock(return_value={
        "Body": MagicMock(read=AsyncMock(return_value=b"content"))
    })
    s._s3 = mock_s3
    return s
```
