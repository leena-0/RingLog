"""비밀번호 재설정 메일 발송.

SMTP_HOST가 없으면(로컬) 메일을 보내지 않고 로그에 남긴다. 링크를 로그에서 복사해 쓰면 된다.
"""

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import settings

logger = logging.getLogger("ringlog.mail")


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class SmtpMailer:
    def send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                if settings.smtp_starttls:
                    smtp.starttls()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
                smtp.send_message(msg)
        except (OSError, smtplib.SMTPException):
            # 응답은 이미 나갔다(백그라운드 발송). 사용자는 메일 다시 받기를 누르면 된다.
            logger.exception("메일 발송 실패 to=%s subject=%s", to, subject)


class LogMailer:
    def send(self, to: str, subject: str, body: str) -> None:
        logger.warning(
            "SMTP_HOST가 없어 메일을 보내지 않음 to=%s subject=%s\n%s", to, subject, body
        )


def get_mailer() -> Mailer:
    return SmtpMailer() if settings.smtp_host else LogMailer()
