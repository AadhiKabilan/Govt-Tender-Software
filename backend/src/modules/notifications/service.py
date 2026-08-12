"""
Notification service — provider pattern for desktop, email, telegram.
Adding a new channel: implement NotificationProvider ABC and register it.
"""
from __future__ import annotations

import smtplib
from abc import ABC, abstractmethod
from email.mime.text import MIMEText

from ...core.config import settings
from ...core.logging_config import get_logger

logger = get_logger(__name__)


class NotificationProvider(ABC):
    channel: str = "base"

    @abstractmethod
    def send(self, title: str, message: str) -> bool:
        ...


class DesktopNotificationProvider(NotificationProvider):
    channel = "desktop"

    def send(self, title: str, message: str) -> bool:
        if not settings.notification_desktop_enabled:
            return False
        try:
            from plyer import notification
            notification.notify(
                title=title,
                message=message[:256],
                app_name="GTIS",
                timeout=10,
            )
            logger.info("desktop_notification_sent", title=title)
            return True
        except Exception as exc:
            logger.warning("desktop_notification_failed", error=str(exc))
            return False


class EmailNotificationProvider(NotificationProvider):
    channel = "email"

    def send(self, title: str, message: str) -> bool:
        if not settings.notification_email_enabled:
            return False
        try:
            msg = MIMEText(message)
            msg["Subject"] = f"[GTIS] {title}"
            msg["From"] = settings.notification_email_from
            msg["To"] = settings.notification_email_to
            with smtplib.SMTP(settings.notification_email_smtp_host, settings.notification_email_smtp_port) as smtp:
                smtp.starttls()
                smtp.login(settings.notification_email_username, settings.notification_email_password)
                smtp.send_message(msg)
            logger.info("email_notification_sent", title=title, to=settings.notification_email_to)
            return True
        except Exception as exc:
            logger.error("email_notification_failed", error=str(exc))
            return False


class TelegramNotificationProvider(NotificationProvider):
    channel = "telegram"

    def send(self, title: str, message: str) -> bool:
        if not settings.notification_telegram_enabled:
            return False
        try:
            import httpx
            text = f"*{title}*\n{message}"
            url = f"https://api.telegram.org/bot{settings.notification_telegram_bot_token}/sendMessage"
            resp = httpx.post(url, json={
                "chat_id": settings.notification_telegram_chat_id,
                "text": text,
                "parse_mode": "Markdown",
            }, timeout=10)
            resp.raise_for_status()
            logger.info("telegram_notification_sent", title=title)
            return True
        except Exception as exc:
            logger.error("telegram_notification_failed", error=str(exc))
            return False


# Future: WhatsApp, Slack, etc. — just add a new Provider class here

_PROVIDERS: list[NotificationProvider] = [
    DesktopNotificationProvider(),
    EmailNotificationProvider(),
    TelegramNotificationProvider(),
]


def send_notification(title: str, message: str, channels: list[str] | None = None) -> dict[str, bool]:
    """Send a notification via all enabled channels (or specific ones)."""
    from ...common.models import NotificationLog
    from ...core.database import SessionLocal

    results: dict[str, bool] = {}
    db = SessionLocal()

    for provider in _PROVIDERS:
        if channels and provider.channel not in channels:
            continue
        try:
            success = provider.send(title, message)
            results[provider.channel] = success
            log = NotificationLog(
                channel=provider.channel,
                title=title,
                message=message,
                status="sent" if success else "failed",
            )
            db.add(log)
        except Exception as exc:
            results[provider.channel] = False
            log = NotificationLog(
                channel=provider.channel,
                title=title,
                message=message,
                status="failed",
                error=str(exc),
            )
            db.add(log)

    db.commit()
    db.close()
    return results
