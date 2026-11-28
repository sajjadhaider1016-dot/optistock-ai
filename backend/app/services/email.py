"""Minimal SMTP sender for transactional e-mail (password reset)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from ..core.config import get_settings

log = logging.getLogger("optistock.email")


def email_configured() -> bool:
    s = get_settings()
    return bool(s.smtp_host and s.smtp_from)


def send_email(to: str, subject: str, body: str) -> bool:
    s = get_settings()
    if not email_configured():
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException):
        log.exception("failed to send e-mail")
        return False
