"""Slack 이벤트 HTTP 엔드포인트: 서명 확인, Request URL 확인, 메시지 → 일지 저장."""

import json
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from slack_sdk.signature import SignatureVerifier
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core import crypto
from app.core.config import settings
from app.main import app
from app.models import Company, Journal, User
from app.routers.slack_events import get_bolt_app
from app.slack.bot import authorize_from_db, create_app

SECRET = "test-signing-secret"


def auth_test(_token: str) -> dict:
    return {"ok": True, "team_id": "TACME", "user_id": "UBOT", "bot_id": "B1", "url": "u"}


@pytest.fixture
def factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def client(factory: sessionmaker[Session]) -> Iterator[TestClient]:
    bolt = create_app(
        SECRET,
        session_factory=factory,
        authorize=authorize_from_db(factory, auth_test),
        link=lambda _s, _j: None,
        process_before_response=True,  # 리스너가 끝난 뒤 응답 (테스트에서 결과를 바로 보려고)
    )
    app.dependency_overrides[get_bolt_app] = lambda: bolt
    yield TestClient(app)
    app.dependency_overrides.clear()


def post(client: TestClient, payload: dict, secret: str = SECRET, ts: int | None = None):
    body = json.dumps(payload)
    ts = ts or int(time.time())
    sig = SignatureVerifier(secret).generate_signature(timestamp=str(ts), body=body)
    headers = {
        "Content-Type": "application/json",
        "X-Slack-Request-Timestamp": str(ts),
        "X-Slack-Signature": sig,
    }
    return client.post("/slack/events", content=body, headers=headers)


def test_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "slack_signing_secret", SecretStr(""))
    res = TestClient(app).post("/slack/events", json={"type": "url_verification"})
    assert res.status_code == 503


def test_url_verification(client: TestClient) -> None:
    res = post(client, {"type": "url_verification", "challenge": "abc", "token": "t"})
    assert res.status_code == 200 and res.json()["challenge"] == "abc"


@pytest.mark.parametrize("kw", [{"secret": "wrong"}, {"ts": int(time.time()) - 60 * 10}])
def test_rejects_bad_signature_or_old_request(client: TestClient, kw: dict) -> None:
    res = post(client, {"type": "url_verification", "challenge": "abc"}, **kw)
    assert res.status_code == 401


def test_message_becomes_journal(
    client: TestClient, session: Session, factory: sessionmaker[Session]
) -> None:
    acme = Company(
        name="ACME", slack_team_id="TACME",
        slack_bot_token_enc=crypto.encrypt("xoxb-acme"), journal_channel_id="CACME",
    )  # fmt: skip
    session.add(acme)
    session.flush()
    session.add(User(name="에이", slack_user_id="U1", company_id=acme.id))
    session.commit()
    event = {"type": "message", "channel": "CACME", "user": "U1", "text": "- 일",
             "ts": "1796374800.000100"}  # fmt: skip
    bot = {"team_id": "TACME", "user_id": "UBOT", "is_bot": True}
    payload = {"type": "event_callback", "team_id": "TACME", "api_app_id": "A1",
               "event_id": "Ev1", "event_time": 1, "event": event,
               "authorizations": [bot]}  # fmt: skip
    assert post(client, payload).status_code == 200
    with factory() as s:
        assert [(j.slack_channel_id, j.raw_text) for j in s.scalars(select(Journal))] == [
            ("CACME", "- 일")
        ]
