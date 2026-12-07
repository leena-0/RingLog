"""봇 하나가 여러 워크스페이스에서: 회사마다 토큰·일지 채널로 받고, 회사 봇으로 DM을 보낸다."""

import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core import crypto
from app.core.config import settings
from app.models import Company, Journal, User
from app.slack import workspaces
from app.slack.bot import authorize_from_db, handle_event
from app.slack.clients import WorkspaceClients, WorkspaceDeliverer
from app.slack.ingest import SlackProfile, get_or_create_user

TS = "1796374800.000100"


class FakeClient:
    def __init__(self, token: str = "") -> None:
        self.token = token

    def users_info(self, user: str) -> dict:
        return {"user": {"real_name": user, "profile": {"email": f"{user.lower()}@x.dev"}}}

    def auth_test(self) -> dict:
        return {"url": f"https://{self.token}.slack.com/"}


def msg(channel: str, user: str = "U1") -> dict:
    return {"type": "message", "channel": channel, "user": user, "text": "- 일", "ts": TS}


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "slack_team_id", "TENV")
    monkeypatch.setattr(settings, "slack_bot_token", SecretStr("xoxb-env"))
    monkeypatch.setattr(settings, "slack_journal_channel_id", "CENV")
    monkeypatch.setattr(settings, "slack_workspace_url", "")


@pytest.fixture
def factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def acme(session: Session) -> Company:
    """봇을 설치하고 일지 채널을 정한 다른 회사"""
    c = Company(
        name="ACME", slack_team_id="TACME", slack_team_domain="acme",
        slack_bot_token_enc=crypto.encrypt("xoxb-acme"), journal_channel_id="CACME",
    )  # fmt: skip
    session.add(c)
    session.commit()
    return c


def journals(factory: sessionmaker[Session]) -> list[tuple[str, int | None]]:
    with factory() as s:
        rows = s.execute(select(Journal.slack_channel_id, User.company_id).join(User)).all()
        return [tuple(r) for r in rows]


class TestHandleEvent:
    def test_installed_workspace_uses_its_channel(
        self, factory: sessionmaker[Session], acme: Company
    ) -> None:
        handle_event(msg("CENV"), FakeClient(), factory, team_id="TACME")  # 남의 채널 ID
        assert journals(factory) == []
        handle_event(msg("CACME"), FakeClient(), factory, team_id="TACME")
        assert journals(factory) == [("CACME", acme.id)]  # 새 사용자는 그 회사 사람

    def test_env_workspace_creates_company(self, factory: sessionmaker[Session]) -> None:
        handle_event(msg("CENV"), FakeClient(), factory, team_id="TENV")
        with factory() as s:
            company = s.scalar(select(Company))
            assert company.slack_team_id == "TENV"
        assert journals(factory) == [("CENV", company.id)]

    def test_unknown_workspace_ignored(self, factory: sessionmaker[Session]) -> None:
        handle_event(msg("CENV"), FakeClient(), factory, team_id="TSTRANGER")
        assert journals(factory) == []
        with factory() as s:
            assert s.scalar(select(Company)) is None

    def test_installed_without_channel_ignored(
        self, factory: sessionmaker[Session], session: Session, acme: Company
    ) -> None:
        acme.journal_channel_id = None
        session.commit()
        handle_event(msg("CACME"), FakeClient(), factory, team_id="TACME")
        assert journals(factory) == []


class TestLinkWithinCompany:
    def test_email_match_only_in_same_company(self, session: Session, acme: Company) -> None:
        other = Company(name="남", slack_team_id="TOTHER")
        session.add(other)
        session.flush()
        theirs = User(name="김", email="kim@x.dev", company_id=other.id)
        session.add(theirs)
        session.flush()
        fetch = lambda _uid: SlackProfile(name="김", email="kim@x.dev")  # noqa: E731
        user = get_or_create_user(session, "U_KIM", fetch, acme.id)
        assert user.id != theirs.id and user.company_id == acme.id and user.email is None

    def test_fills_missing_company(self, session: Session, acme: Company) -> None:
        u = User(name="나", slack_user_id="U_ME")
        session.add(u)
        session.flush()
        assert get_or_create_user(session, "U_ME", lambda _: None, acme.id).company_id == acme.id


class TestAuthorize:
    def test_token_per_team(self, factory: sessionmaker[Session], acme: Company) -> None:
        calls: list[str] = []

        def auth_test(token: str) -> dict:
            calls.append(token)
            return {"ok": True, "team_id": "T", "user_id": "UB", "bot_id": "B", "url": "u"}

        authorize = authorize_from_db(factory, auth_test)
        assert authorize(enterprise_id=None, team_id="TACME").bot_token == "xoxb-acme"
        assert authorize(enterprise_id=None, team_id="TACME").bot_token == "xoxb-acme"
        assert authorize(enterprise_id=None, team_id="TENV").bot_token == "xoxb-env"
        assert authorize(enterprise_id=None, team_id="TSTRANGER") is None
        assert calls == ["xoxb-acme", "xoxb-env"]  # 토큰마다 한 번만 확인


class TestClients:
    @pytest.fixture
    def people(self, session: Session, acme: Company) -> None:
        session.add_all([
            User(name="에이", slack_user_id="U_ACME", company_id=acme.id),
            User(name="기본", slack_user_id="U_ENV"),
            User(name="미설치", slack_user_id="U_NONE",
                 company_id=self._company(session, "TNONE").id),
        ])  # fmt: skip
        session.commit()

    def _company(self, session: Session, team: str) -> Company:
        c = Company(name=team, slack_team_id=team)
        session.add(c)
        session.flush()
        return c

    def test_routes_to_company_bot(
        self, factory: sessionmaker[Session], acme: Company, people: None
    ) -> None:
        clients = WorkspaceClients(factory, FakeClient)
        assert clients.for_user("U_ACME")[0].token == "xoxb-acme"
        assert clients.for_user("U_ENV")[0].token == "xoxb-env"  # 회사 없는 사용자는 기본 봇
        assert clients.for_user("U_NONE") is None
        assert clients.for_user("U_ACME")[0] is clients.for_user("U_ACME")[0]  # 재사용

    def test_deliverer_fails_without_bot(
        self, factory: sessionmaker[Session], acme: Company, people: None
    ) -> None:
        sent: list[str] = []

        class Recorder(FakeClient):
            def conversations_open(self, users: str) -> dict:
                sent.append(f"{self.token}:{users}")
                return {"channel": {"id": "D1"}}

            def files_upload_v2(self, **_kw) -> None:
                pass

        d = WorkspaceDeliverer(WorkspaceClients(factory, Recorder))
        d.send("U_ACME", "글", b"%PDF", "a.pdf", "제목")
        assert sent == ["xoxb-acme:U_ACME"]
        with pytest.raises(RuntimeError, match="no_bot_token"):
            d.send("U_NONE", "글", b"%PDF", "a.pdf", "제목")

    def test_base_url(self, factory: sessionmaker[Session], acme: Company) -> None:
        clients = WorkspaceClients(factory, FakeClient)
        assert clients.base_url(acme.id) == "https://acme.slack.com"
        assert clients.base_url(None) == "https://xoxb-env.slack.com/"  # auth.test로 조회


def test_journal_workspaces(session: Session, acme: Company) -> None:
    assert workspaces.journal_workspaces(session) == [
        (acme.id, "xoxb-acme", "CACME"),
        (None, "xoxb-env", "CENV"),  # 기본 워크스페이스 회사가 아직 없다
    ]
    env_company = Company(name="기본", slack_team_id="TENV")
    session.add(env_company)
    session.flush()
    assert workspaces.journal_workspaces(session)[-1] == (env_company.id, "xoxb-env", "CENV")
