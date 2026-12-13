"""Registration confirmation email builder and sender (KAN-54 / #38).

Builds an HTML + plain-text confirmation email containing the event title,
formatted date/time, location, participant name, ticket code, and an inline
PNG QR code image (Content-ID) so major email clients render the QR reliably.
"""

import html
import io
import logging
from collections.abc import Callable
from datetime import datetime, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import segno
from backend.infrastructure.email_service import EmailError, InlineImage, send_email

logger = logging.getLogger(__name__)

TICKET_QR_CID = "uniconnect-ticket-qr"

_WEEKDAYS_EN = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_MONTHS_EN = (
    "JAN",
    "FEB",
    "MAR",
    "APR",
    "MAY",
    "JUN",
    "JUL",
    "AUG",
    "SEP",
    "OCT",
    "NOV",
    "DEC",
)


def _bucharest_tz() -> tzinfo | None:
    try:
        return ZoneInfo("Europe/Bucharest")
    except ZoneInfoNotFoundError:
        return datetime.now().astimezone().tzinfo


def format_event_datetime(data_ora: str) -> str:
    """Format an ISO timestamp as 'FRI 14 NOV 2026, 21:00' in Europe/Bucharest."""
    raw = (data_ora or "").strip()
    if not raw:
        return ""
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return raw

    ref_tz = _bucharest_tz()
    if dt.tzinfo is not None and ref_tz is not None:
        dt = dt.astimezone(ref_tz)

    weekday = _WEEKDAYS_EN[dt.weekday()]
    month = _MONTHS_EN[dt.month - 1]
    return f"{weekday} {dt.day} {month} {dt.year}, {dt:%H:%M}"


def create_ticket_qr(ticket_code: str) -> segno.QRCode:
    """Create a standard (non-Micro) QR code so browser scanners like jsQR decode it reliably."""
    return segno.make(ticket_code, error="m", micro=False)


def generate_ticket_qr_png(ticket_code: str) -> bytes:
    """Generate a high-contrast black-on-white standard QR code PNG for door scanning."""
    qr = create_ticket_qr(ticket_code)
    buffer = io.BytesIO()
    qr.save(buffer, kind="png", scale=8, border=4, dark="#0B0A09", light="#FFFFFF")
    return buffer.getvalue()


def _sanitize_subject_fragment(value: str) -> str:
    return " ".join(value.replace("\r", " ").replace("\n", " ").split())


def build_registration_confirmation_email(
    *,
    event_title: str,
    event_date: str,
    event_location: str,
    ticket_code: str,
    holder_name: str = "",
) -> tuple[str, str, str, list[InlineImage]]:
    """Return (subject, html_body, text_body, inline_images) for a ticket confirmation."""
    clean_title = _sanitize_subject_fragment(event_title) or "UniConnect Event"
    formatted_date = format_event_datetime(event_date)
    clean_location = (event_location or "").strip()
    clean_holder = (holder_name or "").strip()
    clean_code = (ticket_code or "").strip()

    subject = f"Your ticket for {clean_title} - UniConnect"

    qr_png = generate_ticket_qr_png(clean_code)
    inline_images = [
        InlineImage(
            cid=TICKET_QR_CID,
            content=qr_png,
            maintype="image",
            subtype="png",
            filename=f"{clean_code}.png",
        )
    ]

    esc_title = html.escape(clean_title)
    esc_date = html.escape(formatted_date)
    esc_location = html.escape(clean_location)
    esc_holder = html.escape(clean_holder)
    esc_code = html.escape(clean_code)

    holder_row_html = (
        f"""
                <tr>
                  <td style="padding: 6px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Holder</td>
                  <td style="padding: 6px 0; font-size: 15px; font-weight: 600; color: #17130F; text-align: right;">{esc_holder}</td>
                </tr>"""
        if clean_holder
        else ""
    )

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
          <p style="margin: 0 0 8px 0; font-size: 12px; font-weight: 500; text-transform: uppercase; letter-spacing: 0.08em; color: #A8330B; font-family: 'IBM Plex Mono', Consolas, monospace;">Registration confirmed</p>
          <h1 style="margin: 0 0 16px 0; font-size: 26px; line-height: 1.1; font-weight: 800; color: #17130F;">{esc_title}</h1>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-top: 1px solid #D9CFBF; border-bottom: 1px solid #D9CFBF; padding: 12px 0; margin-bottom: 24px;">
            <tr>
              <td style="padding: 6px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Date</td>
              <td style="padding: 6px 0; font-size: 14px; font-weight: 600; color: #A8330B; text-align: right; font-family: 'IBM Plex Mono', Consolas, monospace;">{esc_date}</td>
            </tr>
            <tr>
              <td style="padding: 6px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Location</td>
              <td style="padding: 6px 0; font-size: 15px; font-weight: 600; color: #17130F; text-align: right;">{esc_location}</td>
            </tr>{holder_row_html}
          </table>
          <div style="text-align: center; padding: 8px 0 4px 0;">
            <div style="display: inline-block; background-color: #FFFFFF; padding: 12px; border-radius: 10px; border: 1px solid #D9CFBF;">
              <img src="cid:{TICKET_QR_CID}" width="220" height="220" alt="QR code for ticket {esc_code}" style="display: block; width: 220px; height: 220px;" />
            </div>
            <p style="margin: 14px 0 6px 0; font-size: 17px; font-weight: 600; letter-spacing: 0.1em; color: #17130F; font-family: 'IBM Plex Mono', Consolas, monospace;">{esc_code}</p>
            <p style="margin: 0; font-size: 14px; line-height: 1.5; color: #5E554B;">Show this QR code at the entrance. You can also access your ticket anytime in My tickets.</p>
          </div>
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

    text_lines = [
        "Registration confirmed - UniConnect",
        "",
        f"Event: {clean_title}",
        f"Date: {formatted_date}",
        f"Location: {clean_location}",
    ]
    if clean_holder:
        text_lines.append(f"Holder: {clean_holder}")
    text_lines.extend(
        [
            f"Ticket code: {clean_code}",
            "",
            "Show the attached QR code (or your ticket code) at the entrance.",
            "You can also view your ticket anytime in My tickets on UniConnect.",
        ]
    )
    text_body = "\n".join(text_lines)

    return subject, html_body, text_body, inline_images


def send_registration_confirmation_email(
    *,
    to_email: str,
    event_title: str,
    event_date: str,
    event_location: str,
    ticket_code: str,
    holder_name: str = "",
    email_sender: Callable[..., None] = send_email,
) -> bool:
    """Send registration confirmation email with inline QR code; never raises EmailError."""
    if not to_email or not to_email.strip():
        logger.warning("Skipping registration confirmation email: missing recipient email.")
        return False

    subject, html_body, text_body, inline_images = build_registration_confirmation_email(
        event_title=event_title,
        event_date=event_date,
        event_location=event_location,
        ticket_code=ticket_code,
        holder_name=holder_name,
    )

    try:
        email_sender(
            to=to_email.strip(),
            subject=subject,
            html=html_body,
            text=text_body,
            inline_images=inline_images,
        )
    except EmailError as exc:
        logger.warning(
            "Failed to send registration confirmation email for ticket=%s to=%s: %s",
            ticket_code,
            to_email,
            exc,
        )
        return False
    return True
