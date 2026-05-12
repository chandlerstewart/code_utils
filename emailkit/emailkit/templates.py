"""
Built-in templates for common SaaS transactional emails.

Usage:
    from emailkit.templates import welcome_email, password_reset_email, magic_link_email

    await mailer.send(welcome_email.render(
        to="user@example.com",
        name="Alice",
        app_name="MyApp",
    ))
"""

from .email import EmailTemplate


welcome_email = EmailTemplate(
    subject="Welcome to {app_name}!",
    html="""
<div style="font-family: sans-serif; max-width: 600px; margin: 0 auto;">
  <h1>Welcome, {name}!</h1>
  <p>Thanks for signing up for {app_name}. We're glad to have you.</p>
  <p>If you have any questions, just reply to this email.</p>
</div>
""".strip(),
    text="Welcome, {name}!\n\nThanks for signing up for {app_name}. We're glad to have you.",
)


password_reset_email = EmailTemplate(
    subject="Reset your {app_name} password",
    html="""
<div style="font-family: sans-serif; max-width: 600px; margin: 0 auto;">
  <h1>Reset your password</h1>
  <p>Hi {name},</p>
  <p>We received a request to reset your password. Click the link below — it expires in {expires_in}.</p>
  <p><a href="{reset_url}" style="background:#000;color:#fff;padding:12px 24px;text-decoration:none;border-radius:4px;display:inline-block;">Reset password</a></p>
  <p>If you didn't request this, you can ignore this email.</p>
</div>
""".strip(),
    text=(
        "Reset your password\n\n"
        "Hi {name},\n\n"
        "Click the link below to reset your password (expires in {expires_in}):\n"
        "{reset_url}\n\n"
        "If you didn't request this, ignore this email."
    ),
)


magic_link_email = EmailTemplate(
    subject="Your {app_name} sign-in link",
    html="""
<div style="font-family: sans-serif; max-width: 600px; margin: 0 auto;">
  <h1>Sign in to {app_name}</h1>
  <p>Click the link below to sign in. It expires in {expires_in}.</p>
  <p><a href="{magic_url}" style="background:#000;color:#fff;padding:12px 24px;text-decoration:none;border-radius:4px;display:inline-block;">Sign in</a></p>
  <p>If you didn't request this, you can ignore this email.</p>
</div>
""".strip(),
    text=(
        "Sign in to {app_name}\n\n"
        "Click the link below to sign in (expires in {expires_in}):\n"
        "{magic_url}\n\n"
        "If you didn't request this, ignore this email."
    ),
)


email_verification_email = EmailTemplate(
    subject="Verify your {app_name} email",
    html="""
<div style="font-family: sans-serif; max-width: 600px; margin: 0 auto;">
  <h1>Verify your email</h1>
  <p>Hi {name},</p>
  <p>Click below to verify your email address.</p>
  <p><a href="{verify_url}" style="background:#000;color:#fff;padding:12px 24px;text-decoration:none;border-radius:4px;display:inline-block;">Verify email</a></p>
</div>
""".strip(),
    text="Verify your email\n\nHi {name},\n\nClick the link to verify your email:\n{verify_url}",
)
