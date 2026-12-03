"""Manual CLI script to verify live SMTP delivery locally.

Usage (from repo root):
    just test-email recipient@example.com
    # or:
    uv run --project backend python backend/scripts/test_email.py recipient@example.com
    # or with a custom env file:
    uv run --project backend python backend/scripts/test_email.py recipient@example.com --env-file .env.cloud
"""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.email_service import EmailError, send_email


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Send a safe UniConnect test email using SMTP settings from .env."
    )
    parser.add_argument("recipient", help="Email address to send the test message to.")
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Path to the .env file to load (default: .env in repo root).",
    )
    args = parser.parse_args(argv)

    env_path = Path(args.env_file)
    if not env_path.is_absolute():
        env_path = PROJECT_ROOT / env_path
    if env_path.exists():
        load_dotenv(env_path, override=True)

    try:
        send_email(
            to=args.recipient,
            subject="UniConnect SMTP Test Email",
            html=(
                "<h2>UniConnect SMTP is working!</h2>"
                "<p>This is a test message sent from the UniConnect backend email service.</p>"
            ),
            text=(
                "UniConnect SMTP is working!\n\n"
                "This is a test message sent from the UniConnect backend email service."
            ),
        )
    except EmailError as exc:
        print(f"Email test failed: {exc}", file=sys.stderr)
        return 1

    print(f"Test email sent successfully to {args.recipient}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
