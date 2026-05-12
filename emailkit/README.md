# emailkit

Transactional email for Python backends — send templated emails via Resend or SendGrid with minimal setup and built-in templates for common SaaS flows.

## Installation

```bash
pip install -e .
```

## Quick Start

```python
from emailkit import EmailKit, Email

mailer = EmailKit(
    api_key=config.resend_api_key.get_secret_value(),
    from_address="noreply@myapp.com",
    provider="resend",   # or "sendgrid"
)

await mailer.send(Email(
    to="user@example.com",
    subject="Hello!",
    html="<p>Welcome aboard.</p>",
))
```

---

## Providers

### Resend (recommended)

```python
mailer = EmailKit(
    api_key="re_...",
    from_address="noreply@myapp.com",
    provider="resend",  # default
)
```

Get an API key at [resend.com](https://resend.com). Free tier includes 3,000 emails/month.

### SendGrid

```python
mailer = EmailKit(
    api_key="SG...",
    from_address="noreply@myapp.com",
    provider="sendgrid",
)
```

---

## Sending emails

### `Email` fields

| Field | Type | Required | Description |
|---|---|---|---|
| `to` | `str \| list[str]` | Yes | Recipient(s) |
| `subject` | `str` | Yes | Email subject |
| `html` | `str` | Yes | HTML body |
| `text` | `str \| None` | No | Plain-text fallback |
| `from_address` | `str \| None` | No | Overrides the client default |
| `reply_to` | `str \| None` | No | Reply-to address |
| `cc` | `list[str]` | No | CC recipients |
| `bcc` | `list[str]` | No | BCC recipients |

```python
await mailer.send(Email(
    to=["alice@example.com", "bob@example.com"],
    subject="Team update",
    html="<p>Here's what's new...</p>",
    text="Here's what's new...",
    reply_to="team@myapp.com",
    bcc=["archive@myapp.com"],
))
```

### Error handling

```python
from emailkit import EmailSendError

try:
    await mailer.send(email)
except EmailSendError as e:
    print(e.status_code)  # e.g. 422
    print(e.detail)       # provider error message
```

---

## Templates

`EmailTemplate` lets you define reusable emails with `{placeholder}` variables.

```python
from emailkit import EmailTemplate

invoice_email = EmailTemplate(
    subject="Your {app_name} invoice for {month}",
    html="""
        <h1>Invoice</h1>
        <p>Hi {name}, your invoice for {month} is ready.</p>
        <p>Amount due: <strong>{amount}</strong></p>
        <p><a href="{invoice_url}">View invoice</a></p>
    """,
    text="Hi {name}, your invoice for {month} is ready. Amount due: {amount}. View: {invoice_url}",
)

email = invoice_email.render(
    to="user@example.com",
    name="Alice",
    app_name="MyApp",
    month="January 2025",
    amount="$49.00",
    invoice_url="https://myapp.com/invoices/123",
)

await mailer.send(email)
```

---

## Built-in templates

Import ready-made templates for common SaaS flows:

```python
from emailkit.templates import (
    welcome_email,
    password_reset_email,
    magic_link_email,
    email_verification_email,
)
```

### `welcome_email`

```python
await mailer.send(welcome_email.render(
    to="user@example.com",
    name="Alice",
    app_name="MyApp",
))
```

### `password_reset_email`

```python
await mailer.send(password_reset_email.render(
    to="user@example.com",
    name="Alice",
    app_name="MyApp",
    reset_url="https://myapp.com/reset?token=abc123",
    expires_in="15 minutes",
))
```

### `magic_link_email`

```python
await mailer.send(magic_link_email.render(
    to="user@example.com",
    app_name="MyApp",
    magic_url="https://myapp.com/auth?token=xyz",
    expires_in="10 minutes",
))
```

### `email_verification_email`

```python
await mailer.send(email_verification_email.render(
    to="user@example.com",
    name="Alice",
    app_name="MyApp",
    verify_url="https://myapp.com/verify?token=123",
))
```

---

## Integration with backendkit + taskkit

Email sending should be done in a background task, not inline in the request handler:

```python
from myapp.tasks import tasks
from emailkit.templates import welcome_email

@tasks.task
async def send_welcome(ctx, *, to: str, name: str):
    await mailer.send(welcome_email.render(to=to, name=name, app_name="MyApp"))

# In your endpoint
@kit.endpoint("/users")
class CreateUserEndpoint(Endpoint[CreateUserRequest, CreateUserResponse]):
    async def handle(self, request: CreateUserRequest) -> CreateUserResponse:
        user = await db.create_user(request)
        await tasks.enqueue(send_welcome, to=user.email, name=user.name)
        return CreateUserResponse(id=user.id)
```

---

## Testing

Mock the HTTP layer to test without hitting real APIs:

```python
from unittest.mock import AsyncMock, MagicMock, patch
from emailkit import EmailKit, Email

async def test_sends_welcome():
    mailer = EmailKit(api_key="test", from_address="f@example.com")

    mock_resp = MagicMock()
    mock_resp.is_error = False

    with patch("httpx.AsyncClient.post", AsyncMock(return_value=mock_resp)):
        await mailer.send(Email(to="u@example.com", subject="Hi", html="<p>Hi</p>"))
```
