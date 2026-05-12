import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from emailkit import Email, EmailKit, EmailSendError, EmailTemplate


# --- Email dataclass ---

def test_email_single_recipient():
    e = Email(to="a@example.com", subject="Hi", html="<p>Hi</p>")
    assert e.to == "a@example.com"

def test_email_multiple_recipients():
    e = Email(to=["a@example.com", "b@example.com"], subject="Hi", html="<p>Hi</p>")
    assert len(e.to) == 2

def test_email_optional_fields_default():
    e = Email(to="a@example.com", subject="Hi", html="<p>Hi</p>")
    assert e.text is None
    assert e.reply_to is None
    assert e.cc == []
    assert e.bcc == []


# --- EmailTemplate ---

def test_template_renders_subject():
    t = EmailTemplate(subject="Hello {name}", html="<p>Hi</p>")
    email = t.render(to="a@example.com", name="Alice")
    assert email.subject == "Hello Alice"

def test_template_renders_html():
    t = EmailTemplate(subject="Hi", html="<p>Welcome {name} to {app}</p>")
    email = t.render(to="a@example.com", name="Bob", app="MyApp")
    assert email.html == "<p>Welcome Bob to MyApp</p>"

def test_template_renders_text():
    t = EmailTemplate(subject="Hi", html="<p>Hi</p>", text="Hi {name}")
    email = t.render(to="a@example.com", name="Carol")
    assert email.text == "Hi Carol"

def test_template_no_text_gives_none():
    t = EmailTemplate(subject="Hi", html="<p>Hi</p>")
    email = t.render(to="a@example.com")
    assert email.text is None

def test_template_sets_recipient():
    t = EmailTemplate(subject="Hi", html="<p>Hi</p>")
    email = t.render(to="user@example.com")
    assert email.to == "user@example.com"

def test_template_multiple_variables():
    t = EmailTemplate(subject="{a} {b} {c}", html="{a}{b}{c}")
    email = t.render(to="x@example.com", a="1", b="2", c="3")
    assert email.subject == "1 2 3"
    assert email.html == "123"


# --- EmailKit ---

def test_emailkit_unknown_provider_raises():
    with pytest.raises(ValueError, match="Unknown provider"):
        EmailKit(api_key="key", from_address="f@example.com", provider="mailchimp")

def test_emailkit_resend_default_provider():
    mailer = EmailKit(api_key="key", from_address="f@example.com")
    assert mailer._provider == "resend"

def test_emailkit_sendgrid_accepted():
    mailer = EmailKit(api_key="key", from_address="f@example.com", provider="sendgrid")
    assert mailer._provider == "sendgrid"


# --- send() with Resend ---

def _mock_response(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.is_error = status_code >= 400
    resp.json.return_value = json_data or {"id": "email_123"}
    resp.text = str(json_data)
    return resp


async def test_resend_send_calls_api():
    mailer = EmailKit(api_key="test-key", from_address="from@example.com", provider="resend")
    email = Email(to="to@example.com", subject="Test", html="<p>Test</p>")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    mock_post.assert_called_once()
    call_kwargs = mock_post.call_args
    assert "https://api.resend.com/emails" in call_kwargs.args
    payload = call_kwargs.kwargs["json"]
    assert payload["to"] == ["to@example.com"]
    assert payload["subject"] == "Test"
    assert payload["html"] == "<p>Test</p>"
    assert payload["from"] == "from@example.com"


async def test_resend_uses_bearer_auth():
    mailer = EmailKit(api_key="my-api-key", from_address="f@example.com", provider="resend")
    email = Email(to="t@example.com", subject="Hi", html="<p>Hi</p>")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    headers = mock_post.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer my-api-key"


async def test_resend_error_raises_email_send_error():
    mailer = EmailKit(api_key="key", from_address="f@example.com", provider="resend")
    email = Email(to="t@example.com", subject="Hi", html="<p>Hi</p>")

    mock_post = AsyncMock(return_value=_mock_response(422, {"message": "Invalid email"}))
    with patch("httpx.AsyncClient.post", mock_post):
        with pytest.raises(EmailSendError) as exc_info:
            await mailer.send(email)

    assert exc_info.value.status_code == 422
    assert "Invalid email" in exc_info.value.detail


async def test_resend_sends_text_when_provided():
    mailer = EmailKit(api_key="key", from_address="f@example.com", provider="resend")
    email = Email(to="t@example.com", subject="Hi", html="<p>Hi</p>", text="Hi")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    payload = mock_post.call_args.kwargs["json"]
    assert payload["text"] == "Hi"


async def test_resend_from_override():
    mailer = EmailKit(api_key="key", from_address="default@example.com", provider="resend")
    email = Email(to="t@example.com", subject="Hi", html="<p>Hi</p>", from_address="custom@example.com")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    assert mock_post.call_args.kwargs["json"]["from"] == "custom@example.com"


async def test_resend_multiple_recipients():
    mailer = EmailKit(api_key="key", from_address="f@example.com", provider="resend")
    email = Email(to=["a@example.com", "b@example.com"], subject="Hi", html="<p>Hi</p>")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    assert mock_post.call_args.kwargs["json"]["to"] == ["a@example.com", "b@example.com"]


# --- send() with SendGrid ---

async def test_sendgrid_send_calls_api():
    mailer = EmailKit(api_key="sg-key", from_address="f@example.com", provider="sendgrid")
    email = Email(to="t@example.com", subject="Hi", html="<p>Hi</p>")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    assert "sendgrid.com" in mock_post.call_args.args[0]


async def test_sendgrid_payload_structure():
    mailer = EmailKit(api_key="key", from_address="f@example.com", provider="sendgrid")
    email = Email(to="t@example.com", subject="Test", html="<p>Test</p>")

    mock_post = AsyncMock(return_value=_mock_response())
    with patch("httpx.AsyncClient.post", mock_post):
        await mailer.send(email)

    payload = mock_post.call_args.kwargs["json"]
    assert payload["subject"] == "Test"
    assert payload["from"]["email"] == "f@example.com"
    assert payload["personalizations"][0]["to"][0]["email"] == "t@example.com"
    assert any(c["type"] == "text/html" for c in payload["content"])


async def test_sendgrid_error_raises():
    mailer = EmailKit(api_key="key", from_address="f@example.com", provider="sendgrid")
    email = Email(to="t@example.com", subject="Hi", html="<p>Hi</p>")

    mock_post = AsyncMock(return_value=_mock_response(400, {"errors": [{"message": "Bad request"}]}))
    with patch("httpx.AsyncClient.post", mock_post):
        with pytest.raises(EmailSendError) as exc_info:
            await mailer.send(email)

    assert exc_info.value.status_code == 400


# --- built-in templates ---

def test_welcome_template():
    from emailkit.templates import welcome_email
    email = welcome_email.render(to="u@example.com", name="Alice", app_name="MyApp")
    assert "MyApp" in email.subject
    assert "Alice" in email.html
    assert "MyApp" in email.html
    assert email.to == "u@example.com"

def test_password_reset_template():
    from emailkit.templates import password_reset_email
    email = password_reset_email.render(
        to="u@example.com",
        name="Bob",
        app_name="MyApp",
        reset_url="https://myapp.com/reset?token=abc",
        expires_in="15 minutes",
    )
    assert "https://myapp.com/reset?token=abc" in email.html
    assert "15 minutes" in email.html
    assert "Bob" in email.html

def test_magic_link_template():
    from emailkit.templates import magic_link_email
    email = magic_link_email.render(
        to="u@example.com",
        app_name="MyApp",
        magic_url="https://myapp.com/auth?token=xyz",
        expires_in="10 minutes",
    )
    assert "https://myapp.com/auth?token=xyz" in email.html

def test_email_verification_template():
    from emailkit.templates import email_verification_email
    email = email_verification_email.render(
        to="u@example.com",
        name="Carol",
        app_name="MyApp",
        verify_url="https://myapp.com/verify?token=123",
    )
    assert "https://myapp.com/verify?token=123" in email.html
    assert "Carol" in email.html

def test_templates_have_text_fallback():
    from emailkit.templates import welcome_email, password_reset_email
    w = welcome_email.render(to="u@example.com", name="Alice", app_name="MyApp")
    assert w.text is not None and "Alice" in w.text

    p = password_reset_email.render(
        to="u@example.com", name="Bob", app_name="MyApp",
        reset_url="https://x.com", expires_in="15 minutes"
    )
    assert p.text is not None and "https://x.com" in p.text
