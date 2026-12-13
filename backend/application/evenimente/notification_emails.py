"""Event update and cancellation notification emails (KAN-55 / #39).

Sends HTML + plain-text notification emails to active event participants when:
1. Event date, time, or location changes (showing old and new values).
2. Event is cancelled.

Never sends for description-only edits or to participants who cancelled their ticket.
"""

import html
import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.infrastructure.email_service import (
    EmailConfigError,
    EmailError,
    send_email,
)

logger = logging.getLogger(__name__)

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


def _parse_iso_datetime(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def format_event_datetime(data_ora: str) -> str:
    """Format an ISO timestamp as 'FRI 14 NOV 2026, 21:00' in Europe/Bucharest."""
    raw = (data_ora or "").strip()
    if not raw:
        return ""
    dt = _parse_iso_datetime(raw)
    if dt is None:
        return raw

    ref_tz = _bucharest_tz()
    if dt.tzinfo is not None and ref_tz is not None:
        dt = dt.astimezone(ref_tz)

    weekday = _WEEKDAYS_EN[dt.weekday()]
    month = _MONTHS_EN[dt.month - 1]
    return f"{weekday} {dt.day} {month} {dt.year}, {dt:%H:%M}"


def datetimes_differ(old_data_ora: str, new_data_ora: str) -> bool:
    """Return True only when two ISO timestamps represent different instants."""
    old_dt = _parse_iso_datetime(old_data_ora)
    new_dt = _parse_iso_datetime(new_data_ora)
    if old_dt is None or new_dt is None:
        return (old_data_ora or "").strip() != (new_data_ora or "").strip()

    ref_tz = _bucharest_tz() or UTC
    if old_dt.tzinfo is None:
        old_dt = old_dt.replace(tzinfo=ref_tz)
    if new_dt.tzinfo is None:
        new_dt = new_dt.replace(tzinfo=ref_tz)

    return old_dt.astimezone(UTC).replace(microsecond=0) != new_dt.astimezone(UTC).replace(
        microsecond=0
    )


def locations_differ(old_loc: str, new_loc: str) -> bool:
    """Return True when the trimmed event location changed."""
    return (old_loc or "").strip() != (new_loc or "").strip()


def _sanitize_subject_fragment(value: str) -> str:
    return " ".join(value.replace("\r", " ").replace("\n", " ").split())


def build_event_updated_email(
    *,
    event_title: str,
    old_date: str,
    new_date: str,
    old_location: str,
    new_location: str,
    date_changed: bool,
    location_changed: bool,
    recipient_name: str = "",
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body) detailing old and new event values."""
    clean_title = _sanitize_subject_fragment(event_title) or "UniConnect Event"
    subject = f"Event updated: {clean_title} - UniConnect"

    old_date_fmt = format_event_datetime(old_date)
    new_date_fmt = format_event_datetime(new_date)
    old_loc_clean = (old_location or "").strip()
    new_loc_clean = (new_location or "").strip()
    clean_recipient = (recipient_name or "").strip()

    esc_title = html.escape(clean_title)
    greeting_html = (
        f'<p style="margin: 0 0 16px 0; font-size: 15px; line-height: 1.5; color: #5E554B;">Hi {html.escape(clean_recipient)}, the organizer updated key details for an event you are registered for.</p>'
        if clean_recipient
        else '<p style="margin: 0 0 16px 0; font-size: 15px; line-height: 1.5; color: #5E554B;">The organizer updated key details for an event you are registered for.</p>'
    )

    change_rows_html: list[str] = []
    text_changes: list[str] = []

    if date_changed:
        change_rows_html.append(
            f"""
            <tr>
              <td style="padding: 12px 0; border-bottom: 1px solid #D9CFBF;">
                <p style="margin: 0 0 6px 0; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Date and time</p>
                <p style="margin: 0 0 4px 0; font-size: 14px; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Previous: <span style="text-decoration: line-through;">{html.escape(old_date_fmt)}</span></p>
                <p style="margin: 0; font-size: 15px; font-weight: 700; color: #A8330B; font-family: 'IBM Plex Mono', Consolas, monospace;">New: {html.escape(new_date_fmt)}</p>
              </td>
            </tr>"""
        )
        text_changes.append(f"Date and time: {old_date_fmt} -> {new_date_fmt}")

    if location_changed:
        change_rows_html.append(
            f"""
            <tr>
              <td style="padding: 12px 0; border-bottom: 1px solid #D9CFBF;">
                <p style="margin: 0 0 6px 0; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Location</p>
                <p style="margin: 0 0 4px 0; font-size: 14px; color: #5E554B;">Previous: <span style="text-decoration: line-through;">{html.escape(old_loc_clean)}</span></p>
                <p style="margin: 0; font-size: 15px; font-weight: 700; color: #17130F;">New: {html.escape(new_loc_clean)}</p>
              </td>
            </tr>"""
        )
        text_changes.append(f"Location: {old_loc_clean} -> {new_loc_clean}")

    # Include the unchanged field below so participants have the full schedule in one place.
    unchanged_rows_html: list[str] = []
    text_context: list[str] = []
    if not date_changed and new_date_fmt:
        unchanged_rows_html.append(
            f"""
            <tr>
              <td style="padding: 8px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Date and time (unchanged)</td>
              <td style="padding: 8px 0; font-size: 14px; font-weight: 600; color: #17130F; text-align: right; font-family: 'IBM Plex Mono', Consolas, monospace;">{html.escape(new_date_fmt)}</td>
            </tr>"""
        )
        text_context.append(f"Date and time (unchanged): {new_date_fmt}")
    if not location_changed and new_loc_clean:
        unchanged_rows_html.append(
            f"""
            <tr>
              <td style="padding: 8px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Location (unchanged)</td>
              <td style="padding: 8px 0; font-size: 15px; font-weight: 600; color: #17130F; text-align: right;">{html.escape(new_loc_clean)}</td>
            </tr>"""
        )
        text_context.append(f"Location (unchanged): {new_loc_clean}")

    unchanged_table_html = (
        f"""
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-top: 12px;">
            {"".join(unchanged_rows_html)}
          </table>"""
        if unchanged_rows_html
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
          <p style="margin: 0 0 8px 0; font-size: 12px; font-weight: 500; text-transform: uppercase; letter-spacing: 0.08em; color: #A8330B; font-family: 'IBM Plex Mono', Consolas, monospace;">Event update</p>
          <h1 style="margin: 0 0 12px 0; font-size: 26px; line-height: 1.1; font-weight: 800; color: #17130F;">{esc_title}</h1>
          {greeting_html}
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-top: 1px solid #D9CFBF;">
            {"".join(change_rows_html)}
          </table>
          {unchanged_table_html}
          <p style="margin: 20px 0 0 0; font-size: 14px; line-height: 1.5; color: #5E554B;">Your existing ticket remains valid. If you can no longer attend, you can cancel your registration in My tickets on UniConnect.</p>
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
        f"Event updated: {clean_title} - UniConnect",
        "",
        f"Hi {clean_recipient}," if clean_recipient else "Hello,",
        "The organizer updated key details for an event you are registered for:",
        "",
        *text_changes,
    ]
    if text_context:
        text_lines.extend(["", *text_context])
    text_lines.extend(
        [
            "",
            "Your existing ticket remains valid.",
            "If you can no longer attend, you can cancel your registration in My tickets on UniConnect.",
        ]
    )
    text_body = "\n".join(text_lines)

    return subject, html_body, text_body


def build_event_cancelled_email(
    *,
    event_title: str,
    event_date: str,
    event_location: str,
    recipient_name: str = "",
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body) notifying a participant of cancellation."""
    clean_title = _sanitize_subject_fragment(event_title) or "UniConnect Event"
    subject = f"Event cancelled: {clean_title} - UniConnect"

    formatted_date = format_event_datetime(event_date)
    clean_location = (event_location or "").strip()
    clean_recipient = (recipient_name or "").strip()

    esc_title = html.escape(clean_title)
    esc_date = html.escape(formatted_date)
    esc_location = html.escape(clean_location)

    greeting_html = (
        f'<p style="margin: 0 0 16px 0; font-size: 15px; line-height: 1.5; color: #5E554B;">Hi {html.escape(clean_recipient)}, we are writing to let you know that this event has been cancelled by the organizer.</p>'
        if clean_recipient
        else '<p style="margin: 0 0 16px 0; font-size: 15px; line-height: 1.5; color: #5E554B;">We are writing to let you know that this event has been cancelled by the organizer.</p>'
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
          <p style="margin: 0 0 8px 0; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: #B3261E; font-family: 'IBM Plex Mono', Consolas, monospace;">Event cancelled</p>
          <h1 style="margin: 0 0 12px 0; font-size: 26px; line-height: 1.1; font-weight: 800; color: #17130F;">{esc_title}</h1>
          {greeting_html}
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-top: 1px solid #D9CFBF; border-bottom: 1px solid #D9CFBF; padding: 12px 0; margin-bottom: 20px;">
            <tr>
              <td style="padding: 6px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Scheduled date</td>
              <td style="padding: 6px 0; font-size: 14px; font-weight: 600; color: #17130F; text-align: right; font-family: 'IBM Plex Mono', Consolas, monospace;">{esc_date}</td>
            </tr>
            <tr>
              <td style="padding: 6px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #5E554B; font-family: 'IBM Plex Mono', Consolas, monospace;">Location</td>
              <td style="padding: 6px 0; font-size: 15px; font-weight: 600; color: #17130F; text-align: right;">{esc_location}</td>
            </tr>
          </table>
          <p style="margin: 0; font-size: 14px; line-height: 1.5; color: #5E554B;">You do not need to take any action. Your ticket is no longer active for entrance.</p>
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
        f"Event cancelled: {clean_title} - UniConnect",
        "",
        f"Hi {clean_recipient}," if clean_recipient else "Hello,",
        "This event has been cancelled by the organizer.",
        "",
        f"Event: {clean_title}",
        f"Scheduled date: {formatted_date}",
        f"Location: {clean_location}",
        "",
        "You do not need to take any action. Your ticket is no longer active for entrance.",
    ]
    text_body = "\n".join(text_lines)

    return subject, html_body, text_body


def _dispatch_to_participants(
    participants: Sequence[dict[str, str]],
    build_for_recipient: Callable[[str], tuple[str, str, str]],
    *,
    email_sender: Callable[..., None],
    context_label: str,
) -> int:
    sent = 0
    for participant in participants:
        to_email = (participant.get("email") or "").strip()
        if not to_email:
            continue
        recipient_name = (participant.get("name") or "").strip()
        subject, html_body, text_body = build_for_recipient(recipient_name)
        try:
            email_sender(to=to_email, subject=subject, html=html_body, text=text_body)
            sent += 1
        except EmailConfigError as exc:
            logger.warning(
                "Stopping %s emails: SMTP is not configured (%s).",
                context_label,
                exc,
            )
            break
        except EmailError as exc:
            logger.warning(
                "Failed to send %s email to=%s: %s",
                context_label,
                to_email,
                exc,
            )
    return sent


def send_event_updated_emails(
    *,
    participants: Sequence[dict[str, str]],
    event_title: str,
    old_date: str,
    new_date: str,
    old_location: str,
    new_location: str,
    date_changed: bool,
    location_changed: bool,
    email_sender: Callable[..., None] = send_email,
) -> int:
    """Notify each active participant of date/time/location changes; never raises EmailError."""
    if not participants or (not date_changed and not location_changed):
        return 0
    return _dispatch_to_participants(
        participants,
        lambda recipient_name: build_event_updated_email(
            event_title=event_title,
            old_date=old_date,
            new_date=new_date,
            old_location=old_location,
            new_location=new_location,
            date_changed=date_changed,
            location_changed=location_changed,
            recipient_name=recipient_name,
        ),
        email_sender=email_sender,
        context_label="event update",
    )


def send_event_cancelled_emails(
    *,
    participants: Sequence[dict[str, str]],
    event_title: str,
    event_date: str,
    event_location: str,
    email_sender: Callable[..., None] = send_email,
) -> int:
    """Notify each active participant that an event was cancelled; never raises EmailError."""
    if not participants:
        return 0
    return _dispatch_to_participants(
        participants,
        lambda recipient_name: build_event_cancelled_email(
            event_title=event_title,
            event_date=event_date,
            event_location=event_location,
            recipient_name=recipient_name,
        ),
        email_sender=email_sender,
        context_label="event cancellation",
    )
