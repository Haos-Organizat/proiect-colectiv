"""Account email verification email builder and sender (KAN-75 / #57)."""

import html
from collections.abc import Callable

from backend.infrastructure.email_service import send_email


def build_verification_email(*, first_name: str, verify_url: str) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body) for account email confirmation."""
    clean_name = (first_name or "").strip()
    clean_url = (verify_url or "").strip()

    subject = "Confirm your email - UniConnect"

    greeting_html = f"Hi {html.escape(clean_name)}," if clean_name else "Hello,"
    greeting_text = f"Hi {clean_name}," if clean_name else "Hello,"
    esc_url = html.escape(clean_url, quote=True)

    html_body = f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{html.escape(subject)}</title>
  </head>
  <body style="margin: 0; padding: 24px 16px; background-color: #F4EEE3; color: #17130F; font-family: 'Schibsted Grotesk', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width: 560px; margin: 0 auto;">
      <tr>
        <td style="padding-bottom: 20px;">
          <span style="font-size: 22px; font-weight: 900; letter-spacing: -0.035em; color: #A8330B;">Uni</span><span style="font-size: 22px; font-weight: 900; letter-spacing: -0.035em; color: #17130F;">Connect</span><span style="display: inline-block; width: 5px; height: 5px; background-color: #FF5B22; margin-left: 2px; vertical-align: baseline;"></span>
        </td>
      </tr>
      <tr>
        <td style="background-color: #FBF7F0; border: 1px solid #D9CFBF; border-radius: 16px; padding: 28px 24px;">
          <p style="margin: 0 0 8px 0; font-size: 12px; font-weight: 500; text-transform: uppercase; letter-spacing: 0.08em; color: #A8330B; font-family: 'IBM Plex Mono', Consolas, monospace;">Email confirmation</p>
          <h1 style="margin: 0 0 12px 0; font-size: 26px; line-height: 1.1; font-weight: 800; color: #17130F;">Confirm your account</h1>
          <p style="margin: 0 0 20px 0; font-size: 15px; line-height: 1.5; color: #5E554B;">{greeting_html} Thanks for signing up for UniConnect. Click the button below to confirm your email address and activate your account.</p>
          <table role="presentation" cellspacing="0" cellpadding="0" style="margin: 0 0 20px 0;">
            <tr>
              <td style="border-radius: 9999px; background-color: #FF5B22;">
                <a href="{esc_url}" style="display: inline-block; padding: 12px 24px; font-size: 15px; font-weight: 700; color: #17130F; text-decoration: none;">Confirm email</a>
              </td>
            </tr>
          </table>
          <p style="margin: 0 0 8px 0; font-size: 13px; line-height: 1.5; color: #5E554B;">This confirmation link expires in 24 hours and can only be used once.</p>
          <p style="margin: 0; font-size: 13px; line-height: 1.5; color: #5E554B;">If the button does not work, copy and paste this link into your browser:<br /><a href="{esc_url}" style="color: #A8330B; word-break: break-all;">{esc_url}</a></p>
        </td>
      </tr>
      <tr>
        <td style="padding-top: 16px; font-size: 13px; color: #5E554B;">
          UniConnect Student Events
        </td>
      </tr>
    </table>
  </body>
</html>
"""

    text_body = (
        f"Confirm your email - UniConnect\n\n"
        f"{greeting_text}\n"
        "Thanks for signing up for UniConnect. Open the link below to confirm your email address:\n\n"
        f"{clean_url}\n\n"
        "This confirmation link expires in 24 hours and can only be used once.\n"
        "If you did not create this account, you can safely ignore this email."
    )

    return subject, html_body, text_body


def send_verification_email(
    *,
    to_email: str,
    first_name: str,
    verify_url: str,
    email_sender: Callable[..., None] = send_email,
) -> None:
    """Send account confirmation email; lets EmailError propagate so caller can handle retry."""
    subject, html_body, text_body = build_verification_email(
        first_name=first_name,
        verify_url=verify_url,
    )
    email_sender(to=to_email, subject=subject, html=html_body, text=text_body)
