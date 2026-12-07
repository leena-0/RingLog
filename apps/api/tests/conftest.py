import os

# 테스트는 .env의 실제 비밀 값을 쓰지 않는다. (환경 변수가 .env보다 우선)
# 실제 Slack·Langfuse로 요청이 나가지 않고, 실패 메시지에 토큰이 찍히지도 않는다.
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["SLACK_BOT_TOKEN"] = ""
os.environ["SLACK_SIGNING_SECRET"] = ""
os.environ["SLACK_CLIENT_ID"] = ""
os.environ["SLACK_CLIENT_SECRET"] = ""
os.environ["SLACK_TEAM_ID"] = ""
os.environ["SLACK_JOURNAL_CHANNEL_ID"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["SMTP_PASSWORD"] = ""
os.environ["ADMIN_EMAILS"] = ""
os.environ["SESSION_SECRET"] = "test-session-secret"
# API 테스트는 세션 쿠키 대신 X-User-Id 헤더로 로그인한 사용자를 정한다.
os.environ["ALLOW_USER_ID_HEADER"] = "true"

from collections.abc import Iterator
from pathlib import Path

import pytest  # noqa: E402
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import make_engine

API_DIR = Path(__file__).resolve().parent.parent


def alembic_config(url: str) -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture(autouse=True)
def _clear_throttles() -> Iterator[None]:
    """로그인·메일 시도 제한은 프로세스 메모리에 있어서 테스트끼리 섞이지 않게 비운다."""
    from app.core import throttle

    for t in (throttle.login_by_email, throttle.login_by_ip, throttle.mail_by_email):
        t.clear()
    yield


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def engine(db_url: str) -> Iterator[Engine]:
    """마이그레이션으로 만든 빈 DB. 모델이 아니라 실제 마이그레이션을 검증한다."""
    command.upgrade(alembic_config(db_url), "head")
    eng = make_engine(db_url)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s
