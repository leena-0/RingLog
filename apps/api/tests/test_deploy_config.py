"""운영(ENVIRONMENT가 local이 아님)에서 위험한 설정이면 API가 뜨지 않는다."""

from pydantic import SecretStr

from app.core.config import Settings, production_problems

SAFE = {
    "environment": "production",
    "session_secret": SecretStr("x" * 64),
    "token_encryption_key": SecretStr("k" * 44),
    "api_base_url": "https://ringlog.example.com",
    "ringlog_web_url": "https://ringlog.example.com",
    "cors_origins": ["https://ringlog.example.com"],
    "dev_login": False,
    "allow_user_id_header": False,
}


def settings(**kw) -> Settings:
    return Settings(_env_file=None, **{**SAFE, **kw})


def test_safe_production_settings() -> None:
    assert production_problems(settings()) == []


def test_local_is_never_checked() -> None:
    assert production_problems(settings(environment="local", dev_login=True)) == []


def test_unsafe_production_settings() -> None:
    problems = production_problems(
        settings(
            session_secret=SecretStr("dev-only-change-me"),
            token_encryption_key=SecretStr(""),
            dev_login=True,
            allow_user_id_header=True,
            api_base_url="http://localhost:8000",
            cors_origins=["http://ringlog.example.com"],
        )
    )
    text = "\n".join(problems)
    for name in (
        "SESSION_SECRET",
        "TOKEN_ENCRYPTION_KEY",
        "DEV_LOGIN",
        "ALLOW_USER_ID_HEADER",
        "API_BASE_URL",
    ):
        assert name in text
    assert "CORS_ORIGINS는 https" in text
