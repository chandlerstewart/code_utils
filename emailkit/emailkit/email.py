from __future__ import annotations

import re
import string
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Email:
    """A single email message ready to send."""
    to: str | list[str]
    subject: str
    html: str
    text: str | None = None       # plain-text fallback (auto-stripped from html if omitted)
    from_address: str | None = None   # overrides the client default
    reply_to: str | None = None
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)


class EmailTemplate:
    """
    A simple string template for email bodies.

    Usage:
        welcome = EmailTemplate(
            subject="Welcome, {name}!",
            html="<h1>Hi {name}</h1><p>Thanks for joining {app_name}.</p>",
        )

        email = welcome.render(to="user@example.com", name="Alice", app_name="MyApp")
    """

    def __init__(
        self,
        subject: str,
        html: str,
        text: str | None = None,
    ) -> None:
        self._subject = subject
        self._html = html
        self._text = text

    def render(self, to: str | list[str], **variables: Any) -> Email:
        """
        Render the template with the given variables and return an Email.

        All {placeholders} in subject, html, and text are replaced with
        the corresponding keyword arguments.
        """
        return Email(
            to=to,
            subject=self._subject.format(**variables),
            html=self._html.format(**variables),
            text=self._text.format(**variables) if self._text else None,
        )


class EmailKit:
    """
    Transactional email client. Supports Resend and SendGrid.

    Usage:
        # With Resend (recommended)
        mailer = EmailKit(
            provider="resend",
            api_key=config.resend_api_key.get_secret_value(),
            from_address="noreply@myapp.com",
        )

        # With SendGrid
        mailer = EmailKit(
            provider="sendgrid",
            api_key=config.sendgrid_api_key.get_secret_value(),
            from_address="noreply@myapp.com",
        )

        # Send a plain email
        await mailer.send(Email(
            to="user@example.com",
            subject="Hello",
            html="<p>Hello!</p>",
        ))

        # Send with a template
        welcome = EmailTemplate(
            subject="Welcome, {name}!",
            html="<h1>Hi {name}</h1><p>Welcome to {app_name}.</p>",
        )
        await mailer.send(welcome.render(to="user@example.com", name="Alice", app_name="MyApp"))
    """

    def __init__(
        self,
        api_key: str,
        from_address: str,
        provider: str = "resend",
    ) -> None:
        provider = provider.lower()
        if provider not in ("resend", "sendgrid"):
            raise ValueError(f"Unknown provider {provider!r}. Use 'resend' or 'sendgrid'.")
        self._api_key = api_key
        self._from_address = from_address
        self._provider = provider

    async def send(self, email: Email) -> None:
        """Send an email. Raises EmailSendError on failure."""
        import httpx

        from_address = email.from_address or self._from_address
        recipients = [email.to] if isinstance(email.to, str) else email.to

        if self._provider == "resend":
            await self._send_resend(email, from_address, recipients)
        else:
            await self._send_sendgrid(email, from_address, recipients)

    async def _send_resend(
        self, email: Email, from_address: str, recipients: list[str]
    ) -> None:
        import httpx

        payload: dict = {
            "from": from_address,
            "to": recipients,
            "subject": email.subject,
            "html": email.html,
        }
        if email.text:
            payload["text"] = email.text
        if email.reply_to:
            payload["reply_to"] = email.reply_to
        if email.cc:
            payload["cc"] = email.cc
        if email.bcc:
            payload["bcc"] = email.bcc

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )

        if resp.is_error:
            try:
                detail = resp.json().get("message", resp.text)
            except Exception:
                detail = resp.text
            raise EmailSendError(resp.status_code, detail)

    async def _send_sendgrid(
        self, email: Email, from_address: str, recipients: list[str]
    ) -> None:
        import httpx

        payload: dict = {
            "personalizations": [
                {
                    "to": [{"email": r} for r in recipients],
                    **({"cc": [{"email": a} for a in email.cc]} if email.cc else {}),
                    **({"bcc": [{"email": a} for a in email.bcc]} if email.bcc else {}),
                }
            ],
            "from": {"email": from_address},
            "subject": email.subject,
            "content": [{"type": "text/html", "value": email.html}],
        }
        if email.text:
            payload["content"].insert(0, {"type": "text/plain", "value": email.text})
        if email.reply_to:
            payload["reply_to"] = {"email": email.reply_to}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://api.sendgrid.com/v3/mail/send",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )

        if resp.is_error:
            try:
                errors = resp.json().get("errors", [])
                detail = errors[0]["message"] if errors else resp.text
            except Exception:
                detail = resp.text
            raise EmailSendError(resp.status_code, detail)


class EmailSendError(Exception):
    """Raised when the email provider returns an error."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Email send failed [{status_code}]: {detail}")
