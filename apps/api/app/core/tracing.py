"""Langfuse 추적. .env에 LANGFUSE 키가 없으면 아무것도 보내지 않는다."""

from functools import cache

from langfuse import Langfuse

from app.core.config import settings


@cache
def langfuse() -> Langfuse:
    enabled = bool(settings.langfuse_public_key and settings.langfuse_secret_key.get_secret_value())
    return Langfuse(
        # 키가 없을 때 SDK가 인증 경고를 찍지 않도록 자리 값만 넣는다. (전송은 하지 않음)
        public_key=settings.langfuse_public_key or "disabled",
        secret_key=settings.langfuse_secret_key.get_secret_value() or "disabled",
        base_url=settings.langfuse_base_url,
        environment=settings.environment,
        tracing_enabled=enabled,
    )
