"""워크스페이스마다 봇 설치, 설치한 워크스페이스로 로그인, 관리자의 업무일지 채널 설정."""

from collections.abc import Iterator
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core import crypto
from app.core.config import settings
from app.core.db import get_db
from app.main import app
from app.models import Company, User, UserRole
from app.routers.me import get_backlog_runner
from app.slack import workspaces
from app.slack.install import Installation, InstallError, get_slack_installer, installation_from
from app.slack.oidc import SlackIdentity, get_slack_auth
from tests.test_auth import TEAM, WEB, FakeSlack, error_of

NEW = "TNEWCO123"


class FakeInstaller:
    def __init__(self) -> None:
        self.inst = Installation(NEW, "새 회사", "xoxb-new-secret", "B_BOT", "U_BOSS")

    def authorize_url(self, state: str) -> str:
        return f"https://slack.test/oauth/v2/authorize?state={state}"

    def exchange(self, code: str) -> Installation:
        if code == "bad":
            raise InstallError("install_failed")
        return self.inst


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "slack_client_id", "cid")
    monkeypatch.setattr(settings, "slack_client_secret", SecretStr("secret"))
    monkeypatch.setattr(settings, "slack_team_id", TEAM)
    monkeypatch.setattr(settings, "slack_bot_token", SecretStr("xoxb-env"))
    monkeypatch.setattr(settings, "slack_journal_channel_id", "CENVCHANNEL")
    monkeypatch.setattr(settings, "ringlog_web_url", WEB)
    monkeypatch.setattr(settings, "admin_emails", "")


@pytest.fixture
def slack() -> FakeSlack:
    return FakeSlack()


@pytest.fixture
def installer() -> FakeInstaller:
    return FakeInstaller()


@pytest.fixture
def client(engine: Engine, slack: FakeSlack, installer: FakeInstaller) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _db() -> Iterator[Session]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_slack_auth] = lambda: slack
    app.dependency_overrides[get_slack_installer] = lambda: installer
    app.dependency_overrides[get_backlog_runner] = lambda: lambda _id: None
    yield TestClient(app, follow_redirects=False)
    app.dependency_overrides.clear()


def install(client: TestClient, code: str = "ok"):
    start = client.get("/slack/install")
    assert start.status_code == 302
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    return client.get("/slack/oauth/callback", params={"code": code, "state": state})


def login_as(client: TestClient, slack: FakeSlack, user_id: str, team: str, email: str):
    slack.identity = SlackIdentity(user_id, team, user_id, email, True, None, team_name="새 회사")
    start = client.get("/auth/slack/login", params={"team": team})
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    return client.get("/auth/slack/callback", params={"code": "ok", "state": state})


def query(res) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(res.headers["location"]).query).items()}


def companies(session: Session) -> list[Company]:
    session.expire_all()
    return list(session.scalars(select(Company).order_by(Company.id)))


class TestCrypto:
    def test_roundtrip_and_wrong_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        enc = crypto.encrypt("xoxb-1")
        assert enc != "xoxb-1" and crypto.decrypt(enc) == "xoxb-1"
        monkeypatch.setattr(settings, "session_secret", SecretStr("다른 비밀"))
        with pytest.raises(crypto.DecryptError):
            crypto.decrypt(enc)


class TestInstallationResponse:
    def test_parses_bot_install(self) -> None:
        body = {"ok": True, "token_type": "bot", "access_token": "xoxb-1", "bot_user_id": "B1",
                "team": {"id": "T1", "name": "팀"}, "authed_user": {"id": "U1"}}  # fmt: skip
        assert installation_from(body) == Installation("T1", "팀", "xoxb-1", "B1", "U1")

    @pytest.mark.parametrize(
        ("body", "code"),
        [
            ({"ok": False, "error": "invalid_code"}, "install_failed"),
            ({"ok": True, "is_enterprise_install": True}, "enterprise_install"),
            ({"ok": True, "token_type": "user", "access_token": "xoxp", "team": {"id": "T1"}},
             "install_failed"),
        ],
    )  # fmt: skip
    def test_rejects(self, body: dict, code: str) -> None:
        with pytest.raises(InstallError) as e:
            installation_from(body)
        assert e.value.code == code


class TestInstall:
    def test_install_stores_encrypted_token(self, client: TestClient, session: Session) -> None:
        res = install(client)
        assert query(res) == {"installed": "1", "team": NEW}
        assert res.headers["location"].startswith(f"{WEB}/login")
        [c] = companies(session)
        assert (c.name, c.slack_team_id, c.slack_bot_user_id) == ("새 회사", NEW, "B_BOT")
        assert c.installed_by_slack_user_id == "U_BOSS" and c.installed_at is not None
        assert "xoxb-new-secret" not in (c.slack_bot_token_enc or "")
        assert workspaces.bot_token(c) == "xoxb-new-secret"

    def test_errors(self, client: TestClient) -> None:
        assert error_of(client.get("/slack/oauth/callback", params={"error": "access_denied"})) == (
            "install_cancelled"
        )
        client.get("/slack/install")
        res = client.get("/slack/oauth/callback", params={"code": "ok", "state": "forged"})
        assert error_of(res) == "state_mismatch"
        assert error_of(install(client, code="bad")) == "install_failed"

    def test_not_configured(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "slack_client_id", "")
        assert error_of(client.get("/slack/install")) == "slack_not_configured"

    def test_other_workspace_does_not_take_existing_company(
        self, client: TestClient, session: Session
    ) -> None:
        seeded = Company(name="우리 회사")  # 워크스페이스가 정해지지 않은 기존 회사
        session.add(seeded)
        session.commit()
        install(client)
        rows = companies(session)
        assert [(c.name, c.slack_team_id) for c in rows] == [("우리 회사", None), ("새 회사", NEW)]

    def test_env_workspace_adopts_existing_company(
        self, client: TestClient, session: Session, installer: FakeInstaller
    ) -> None:
        seeded = Company(name="우리 회사")
        session.add(seeded)
        session.commit()
        installer.inst = Installation(TEAM, "10M_Heroes", "xoxb-heroes", "B2", "U_NA")
        install(client)
        [c] = companies(session)
        assert (c.id, c.slack_team_id, c.name) == (seeded.id, TEAM, "10M_Heroes")

    def test_reinstall_keeps_first_admin(
        self, client: TestClient, session: Session, installer: FakeInstaller
    ) -> None:
        install(client)
        installer.inst = Installation(NEW, "새 회사", "xoxb-rotated", "B_BOT", "U_SOMEONE")
        install(client)
        [c] = companies(session)
        assert c.installed_by_slack_user_id == "U_BOSS"
        assert workspaces.bot_token(c) == "xoxb-rotated"


class TestLoginToInstalledWorkspace:
    def test_not_installed_workspace_is_rejected(
        self, client: TestClient, slack: FakeSlack
    ) -> None:
        res = login_as(client, slack, "U_BOSS", NEW, "boss@new.co")
        assert error_of(res) == "other_workspace"

    def test_installer_is_admin_of_own_company(
        self, client: TestClient, session: Session, slack: FakeSlack
    ) -> None:
        install(client)
        assert error_of(login_as(client, slack, "U_BOSS", NEW, "boss@new.co")) is None
        assert slack.tokens[-1] == "xoxb-new-secret"  # 그 워크스페이스 봇으로 게스트 확인
        assert slack.teams[-1] == NEW  # 그 워크스페이스 로그인으로 안내
        me = client.get("/api/me").json()
        assert (me["role"], me["company"]["name"]) == ("admin", "새 회사")

        client.cookies.clear()
        login_as(client, slack, "U_MEMBER", NEW, "member@new.co")
        assert client.get("/api/me").json()["role"] == "member"

    def test_env_workspace_uses_env_token(self, client: TestClient, slack: FakeSlack) -> None:
        login_as(client, slack, "U_NA", TEAM, "na@heroes.com")
        assert slack.tokens[-1] == "xoxb-env"

    def test_default_team_is_env_workspace(self, client: TestClient, slack: FakeSlack) -> None:
        client.get("/auth/slack/login")
        client.get("/auth/slack/login", params={"team": "엉망"})
        assert slack.teams == [TEAM, TEAM]


class TestCompanySettings:
    @pytest.fixture
    def boss(self, client: TestClient, slack: FakeSlack) -> None:
        install(client)
        login_as(client, slack, "U_BOSS", NEW, "boss@new.co")
        assert client.get("/api/me").json()["role"] == "admin"

    def _join(self, client: TestClient, session: Session) -> None:
        """가입 정보까지 마쳐야 관리자 API를 쓸 수 있다."""
        from app.models import Department

        me = client.get("/api/me").json()
        d = Department(name="운영", code="ops", company_id=me["company"]["id"])
        session.add(d)
        session.commit()
        body = {"department_id": d.id, "consent": True}
        assert client.put("/api/me/signup", json=body).status_code == 200

    def test_admin_sets_journal_channel(
        self, client: TestClient, session: Session, boss: None
    ) -> None:
        self._join(client, session)
        got = client.get("/api/admin/company").json()
        assert (got["bot_installed"], got["journal_channel_id"]) == (True, None)
        assert got["install_url"].endswith("/slack/install")
        bad = client.put("/api/admin/company", json={"journal_channel_id": "general"})
        assert bad.status_code == 422
        res = client.put("/api/admin/company", json={"journal_channel_id": " c0123abcd "})
        assert res.json()["journal_channel_id"] == "C0123ABCD"
        [c] = companies(session)
        assert workspaces.journal_channel(c) == "C0123ABCD"

    def test_member_cannot(
        self, client: TestClient, session: Session, slack: FakeSlack, boss: None
    ) -> None:
        client.cookies.clear()
        login_as(client, slack, "U_MEMBER", NEW, "member@new.co")
        self._join(client, session)
        assert client.get("/api/admin/company").status_code == 403
        user = session.scalar(select(User).where(User.slack_user_id == "U_MEMBER"))
        assert user.role == UserRole.MEMBER

    def test_env_workspace_falls_back_to_env_channel(self, session: Session) -> None:
        c = Company(name="10M_Heroes", slack_team_id=TEAM)
        other = Company(name="남", slack_team_id="T_OTHER")
        session.add_all([c, other])
        session.flush()
        assert (workspaces.bot_token(c), workspaces.journal_channel(c)) == (
            "xoxb-env",
            "CENVCHANNEL",
        )
        assert (workspaces.bot_token(other), workspaces.journal_channel(other)) == (None, None)
