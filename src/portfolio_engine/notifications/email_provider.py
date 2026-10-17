"""Email transport providers for Portfolio Engine notifications.

Supports:
- ResendEmailProvider: Production transactional email delivery via Resend API using httpx.
- ConsoleMockEmailProvider: Zero-dependency local mock that records sent emails in-memory and logs them.
"""

from __future__ import annotations

import logging
import os
import uuid
from typing import Any, Protocol

import httpx

logger = logging.getLogger(__name__)


class EmailProvider(Protocol):
    """Protocol for transactional email dispatch."""

    def send_email(
        self,
        to: list[str],
        subject: str,
        html_content: str,
        text_content: str | None = None,
    ) -> dict[str, Any]:
        """Send an email to one or more recipients.

        Returns:
            dict containing:
                success: bool
                provider: str ("resend" | "mock")
                provider_message_id: str | None
                error: str | None
        """
        ...


class ResendEmailProvider:
    """Delivers transactional emails via the Resend API using httpx."""

    BASE_URL = "https://api.resend.com/emails"

    def __init__(
        self,
        api_key: str | None = None,
        from_email: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        if api_key is not None:
            self.api_key = api_key.strip()
        else:
            self.api_key = os.environ.get("RESEND_API_KEY", "").strip()

        if from_email is not None:
            self.from_email = from_email.strip()
        else:
            self.from_email = os.environ.get(
                "NOTIFICATION_EMAIL_FROM",
                "Portfolio Engine <onboarding@resend.dev>",
            ).strip()
        self.timeout = timeout

    def send_email(
        self,
        to: list[str],
        subject: str,
        html_content: str,
        text_content: str | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            err = "RESEND_API_KEY is not configured. Email dispatch aborted."
            logger.error(err)
            return {
                "success": False,
                "provider": "resend",
                "provider_message_id": None,
                "error": err,
            }

        if not to:
            return {
                "success": False,
                "provider": "resend",
                "provider_message_id": None,
                "error": "No recipients specified.",
            }

        payload: dict[str, Any] = {
            "from": self.from_email,
            "to": to,
            "subject": subject,
            "html": html_content,
        }
        if text_content:
            payload["text"] = text_content

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Portfolio-Engine/1.0",
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(self.BASE_URL, json=payload, headers=headers)

            if resp.status_code in (200, 201):
                data = resp.json()
                msg_id = data.get("id")
                logger.info("Email successfully sent via Resend: id=%s to=%s", msg_id, to)
                return {
                    "success": True,
                    "provider": "resend",
                    "provider_message_id": str(msg_id) if msg_id else None,
                    "error": None,
                }
            else:
                err_msg = f"Resend API error HTTP {resp.status_code}: {resp.text}"
                logger.error(err_msg)
                return {
                    "success": False,
                    "provider": "resend",
                    "provider_message_id": None,
                    "error": err_msg,
                }
        except httpx.RequestError as exc:
            err_msg = f"Network error contacting Resend API: {exc}"
            logger.error(err_msg)
            return {
                "success": False,
                "provider": "resend",
                "provider_message_id": None,
                "error": err_msg,
            }


class ConsoleMockEmailProvider:
    """Mock provider for testing and local development.

    Appends all outgoing messages to `sent_emails` and logs summary to stdout/logger.
    """

    def __init__(self) -> None:
        self.sent_emails: list[dict[str, Any]] = []

    def send_email(
        self,
        to: list[str],
        subject: str,
        html_content: str,
        text_content: str | None = None,
    ) -> dict[str, Any]:
        msg_id = f"mock_{uuid.uuid4().hex[:12]}"
        record = {
            "id": msg_id,
            "to": to,
            "subject": subject,
            "html": html_content,
            "text": text_content,
        }
        self.sent_emails.append(record)
        logger.info(
            "[MOCK EMAIL SENT] to=%s subject='%s' length=%d id=%s",
            to,
            subject,
            len(html_content),
            msg_id,
        )
        return {
            "success": True,
            "provider": "mock",
            "provider_message_id": msg_id,
            "error": None,
        }


def _ensure_env_loaded() -> None:
    """Attempt to parse .env once if present and RESEND_API_KEY is not already in os.environ."""
    if "RESEND_API_KEY" not in os.environ:
        from pathlib import Path
        for cand in (Path(".env"), Path("../.env"), Path(__file__).resolve().parents[3] / ".env"):
            if cand.is_file():
                try:
                    for line in cand.read_text(encoding="utf-8").splitlines():
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
                except Exception:
                    pass
                break


# Load .env once on import so environment is ready
_ensure_env_loaded()


def get_default_email_provider() -> EmailProvider:
    """Return ResendEmailProvider if RESEND_API_KEY is present, else ConsoleMockEmailProvider."""
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    if api_key:
        return ResendEmailProvider(api_key=api_key)
    return ConsoleMockEmailProvider()

