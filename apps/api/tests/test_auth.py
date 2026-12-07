"""회원가입·로그인 (#44): Slack, 이메일, 가입 정보, 역할, 기존 일지 작성자 연결."""

import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core import auth
from app.core.config import settings
from app.core.db import get_db
from app.core.passwords import hash_password, verify_password
from app.main import app
from app.models import Company, Department, Journal, User, UserRole
from app.reports.periods import local_now, week_of
from app.reports.scheduler import users_for
from app.routers.me import get_backlog_runner
from app.services.linker import process_journal, process_pending
from app.services.llm import LLMError
from app.services.mailer import get_mailer
from app.slack import ingest
from app.slack.oidc import (
    SlackIdentity,
    SlackLoginError,
    SlackMember,
    get_slack_auth,
    identity_from_claims,
)
from tests.factories import member as make_member

TEAM = "T_HEROES"
WEB = "http://web.test"


class FakeSlack:
    def __init__(self) -> None:
        self.identity = SlackIdentity(
            user_id="U_NA", team_id=TEAM, name="이나영", email="na@heroes.com",
            email_verified=True, picture="https://img/na.png", team_name="10M_Heroes",
        )  # fmt: skip
        self.member_info: SlackMember | None = SlackMember(deleted=False, guest=False, title="HR")
        self.nonces: list[str] = []
        self.teams: list[str | None] = []
        self.tokens: list[str | None] = []

    def authorize_url(self, state: str, nonce: str, team: str | None = None) -> str:
        self.teams.append(team)
        return f"https://slack.test/authorize?state={state}"

    def identify(self, code: str, nonce: str) -> SlackIdentity:
        if code == "bad":
            raise SlackLoginError("slack_failed")
        self.nonces.append(nonce)
        return self.identity

    def member(self, slack_user_id: str, bot_token: str | None) -> SlackMember | None:
        self.tokens.append(bot_token)
        return self.member_info


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))

    def token(self) -> str:
        return re.search(r"token=([\w-]+)", self.sent[-1][2]).group(1)


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "slack_client_id", "cid")
    monkeypatch.setattr(settings, "slack_client_secret", SecretStr("secret"))
    monkeypatch.setattr(settings, "slack_team_id", TEAM)
    monkeypatch.setattr(settings, "ringlog_web_url", WEB)
    monkeypatch.setattr(settings, "admin_emails", "")


@pytest.fixture
def slack() -> FakeSlack:
    return FakeSlack()


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def backlog() -> list[int]:
    """동의 직후 밀린 일지 분석을 요청받은 사용자 id"""
    return []


@pytest.fixture
def client(
    engine: Engine, slack: FakeSlack, mailer: FakeMailer, backlog: list[int]
) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _db() -> Iterator[Session]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_slack_auth] = lambda: slack
    app.dependency_overrides[get_mailer] = lambda: mailer
    app.dependency_overrides[get_backlog_runner] = lambda: backlog.append
    yield TestClient(app, follow_redirects=False)
    app.dependency_overrides.clear()


@pytest.fixture
def company(session: Session) -> Company:
    """시드·마이그레이션이 만든, 워크스페이스가 아직 정해지지 않은 회사"""
    c = Company(name="우리 회사")
    session.add(c)
    session.commit()
    return c


@pytest.fixture
def dept(session: Session, company: Company) -> Department:
    d = Department(name="경영관리", code="mgmt", company_id=company.id)
    session.add(d)
    session.commit()
    return d


def slack_login(client: TestClient, code: str = "ok"):
    start = client.get("/auth/slack/login")
    assert start.status_code == 302
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    return client.get("/auth/slack/callback", params={"code": code, "state": state})


def error_of(res) -> str | None:
    assert res.status_code == 302
    return parse_qs(urlparse(res.headers["location"]).query).get("error", [None])[0]


def users(session: Session) -> list[User]:
    session.expire_all()
    return list(session.scalars(select(User).order_by(User.id)))


def journal(session: Session, user: User) -> None:
    session.add(Journal(user_id=user.id, raw_text="오늘 한 일", work_date=date(2026, 12, 1)))
    session.commit()


# ---------- Slack ----------


class TestSlackLogin:
    def test_new_user(self, client: TestClient, session: Session) -> None:
        res = slack_login(client)
        assert res.headers["location"] == f"{WEB}/"
        me = client.get("/api/me").json()  # 세션 쿠키로 로그인됨
        assert me["slack_user_id"] == "U_NA" and me["email"] == "na@heroes.com"
        assert me["job_title"] == "HR" and me["avatar_url"] == "https://img/na.png"
        assert me["signed_up"] is False and me["role"] == "member"
        assert users(session)[0].email_verified_at is not None

    def test_links_journal_author(self, client: TestClient, session: Session) -> None:
        """Slack 봇이 먼저 만든 사용자에 그대로 로그인한다. 지난 일지가 이어진다."""
        author = User(name="나영(표시 이름)", slack_user_id="U_NA")
        session.add(author)
        session.commit()
        journal(session, author)
        slack_login(client)
        me = client.get("/api/me").json()
        assert me["id"] == author.id and me["journal_count"] == 1
        assert me["name"] == "이나영"  # Slack 이름으로 갱신
        assert len(users(session)) == 1

    def test_links_preregistered_by_verified_email(
        self, client: TestClient, session: Session
    ) -> None:
        pre = User(name="이나영", email="NA@heroes.com")
        session.add(pre)
        session.commit()
        slack_login(client)
        assert client.get("/api/me").json()["id"] == pre.id
        assert users(session)[0].slack_user_id == "U_NA"

    def test_unverified_email_is_not_linked(
        self, client: TestClient, session: Session, slack: FakeSlack
    ) -> None:
        pre = User(name="이나영", email="na@heroes.com")
        session.add(pre)
        session.commit()
        slack.identity = SlackIdentity("U_NA", TEAM, "이나영", "na@heroes.com", False, None)
        slack_login(client)
        rows = users(session)
        assert len(rows) == 2 and rows[1].email is None and rows[0].slack_user_id is None

    def test_same_name_is_not_linked(self, client: TestClient, session: Session) -> None:
        session.add(User(name="이나영"))
        session.commit()
        slack_login(client)
        assert len(users(session)) == 2

    @pytest.mark.parametrize(
        ("change", "code"),
        [
            ({"team_id": "T_OTHER"}, "other_workspace"),
            ({"member": SlackMember(deleted=False, guest=True, title=None)}, "not_allowed"),
            ({"member": SlackMember(deleted=True, guest=False, title=None)}, "not_allowed"),
        ],
    )
    def test_rejected(
        self, client: TestClient, session: Session, slack: FakeSlack, change: dict, code: str
    ) -> None:
        if "team_id" in change:
            i = slack.identity
            slack.identity = SlackIdentity(
                i.user_id, change["team_id"], i.name, i.email, True, None
            )
        else:
            slack.member_info = change["member"]
        assert error_of(slack_login(client)) == code
        assert users(session) == [] and client.get("/api/me").status_code == 401

    def test_inactive(self, client: TestClient, session: Session) -> None:
        session.add(User(name="이나영", slack_user_id="U_NA", is_active=False))
        session.commit()
        assert error_of(slack_login(client)) == "inactive"

    def test_state_mismatch_and_cancel(self, client: TestClient) -> None:
        client.get("/auth/slack/login")
        res = client.get("/auth/slack/callback", params={"code": "ok", "state": "forged"})
        assert error_of(res) == "state_mismatch"
        res = client.get("/auth/slack/callback", params={"error": "access_denied"})
        assert error_of(res) == "slack_cancelled"
        assert error_of(slack_login(client, code="bad")) == "slack_failed"

    def test_not_configured(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "slack_client_id", "")
        assert error_of(client.get("/auth/slack/login")) == "slack_not_configured"

    def test_nonce_is_passed(self, client: TestClient, slack: FakeSlack) -> None:
        slack_login(client)
        assert len(slack.nonces) == 1 and slack.nonces[0]


class TestIdToken:
    def claims(self, **kw) -> dict:
        return {
            "iss": "https://slack.com", "aud": "cid", "nonce": "n", "exp": 2_000,
            "sub": "U1", "https://slack.com/user_id": "U1", "https://slack.com/team_id": TEAM,
            "email": "A@B.com", "email_verified": True, "name": "에이",
        } | kw  # fmt: skip

    def test_valid(self) -> None:
        i = identity_from_claims(self.claims(), "n", now=1_000)
        assert (i.user_id, i.team_id, i.email, i.email_verified) == ("U1", TEAM, "a@b.com", True)

    @pytest.mark.parametrize(
        "bad", [{"nonce": "x"}, {"aud": "other"}, {"iss": "https://evil"}, {"exp": 999}]
    )
    def test_invalid(self, bad: dict) -> None:
        with pytest.raises(SlackLoginError):
            identity_from_claims(self.claims(**bad), "n", now=1_000)


# ---------- 역할 ----------


class TestAdminRole:
    def test_granted_and_revoked_at_login(
        self, client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(settings, "admin_emails", " Boss@x.com , na@heroes.com")
        slack_login(client)
        assert client.get("/api/me").json()["role"] == "admin"
        monkeypatch.setattr(settings, "admin_emails", "boss@x.com")
        slack_login(client)
        assert client.get("/api/me").json()["role"] == "member"

    def test_department_admin_only(
        self, client: TestClient, session: Session, company: Company
    ) -> None:
        co = {"company_id": company.id}
        member = make_member("사원", email="m@heroes.com", **co)
        admin = make_member("관리자", email="a@heroes.com", role=UserRole.ADMIN, **co)
        session.add_all([member, admin])
        session.commit()
        body = {"name": "R&D", "code": "rnd"}
        h = lambda u: {"X-User-Id": str(u.id)}  # noqa: E731
        assert client.post("/departments", json=body).status_code == 401
        assert client.post("/departments", json=body, headers=h(member)).status_code == 403
        created = client.post("/departments", json=body, headers=h(admin))
        assert created.status_code == 201
        assert client.post("/departments", json=body, headers=h(admin)).status_code == 409
        dept_id = created.json()["id"]
        res = client.patch(f"/departments/{dept_id}", json={"name": "연구개발"}, headers=h(admin))
        assert res.json()["name"] == "연구개발"
        assert [d["name"] for d in client.get("/departments", headers=h(member)).json()] == [
            "연구개발"
        ]


# ---------- 이메일 가입·로그인 ----------


def join(client: TestClient, dept: Department) -> dict:
    """Slack으로 로그인하고 가입 정보까지 마친다."""
    slack_login(client)
    body = {"department_id": dept.id, "consent": True}
    return client.put("/api/me/signup", json=body).json()


class TestEmailLogin:
    """가입은 Slack으로만. 이메일 로그인은 가입한 뒤 비밀번호를 정해야 쓸 수 있다."""

    def test_email_signup_is_gone(self, client: TestClient) -> None:
        body = {"email": "ye@heroes.com", "name": "예린", "password": "correct-horse"}
        assert client.post("/auth/signup", json=body).status_code in (404, 405)
        assert client.post("/auth/verify-email", json={"token": "x"}).status_code in (404, 405)

    def test_add_password_then_login_with_slack_email(
        self, client: TestClient, dept: Department
    ) -> None:
        slack_login(client)
        new = {"new_password": "correct-horse"}
        assert client.put("/api/me/password", json=new).status_code == 403  # 가입 정보부터
        join(client, dept)
        me = client.put("/api/me/password", json=new).json()
        assert me["has_password"] is True and me["email"] == "na@heroes.com"
        assert client.get("/api/me").status_code == 200  # 지금 기기는 새 세션으로 이어짐
        client.cookies.clear()
        login = {"email": "NA@heroes.com", "password": "correct-horse"}
        res = client.post("/auth/login", json=login)
        assert res.status_code == 200 and res.json()["slack_user_id"] == "U_NA"

    def test_change_needs_current_password_and_ends_other_sessions(
        self, client: TestClient, dept: Department
    ) -> None:
        join(client, dept)
        client.put("/api/me/password", json={"new_password": "first-pass"})
        other_device = TestClient(app)
        login = {"email": "na@heroes.com", "password": "first-pass"}
        assert other_device.post("/auth/login", json=login).status_code == 200

        change = {"new_password": "second-pass"}
        res = client.put("/api/me/password", json=change)
        assert res.status_code == 400  # 현재 비밀번호 없음
        res = client.put("/api/me/password", json=change | {"current_password": "wrong-pass"})
        assert res.status_code == 400
        res = client.put("/api/me/password", json=change | {"current_password": "first-pass"})
        assert res.status_code == 200
        assert other_device.get("/api/me").status_code == 401  # 다른 기기 세션은 끊김
        assert client.get("/api/me").status_code == 200

    def test_needs_verified_slack_email(
        self, client: TestClient, session: Session, slack: FakeSlack, dept: Department
    ) -> None:
        slack.identity = replace(slack.identity, email_verified=False)
        join(client, dept)
        res = client.put("/api/me/password", json={"new_password": "correct-horse"})
        assert res.status_code == 400 and "인증된 이메일" in res.json()["detail"]

    def test_login_throttle(self, client: TestClient, session: Session) -> None:
        session.add(
            User(name="예린", email="ye@heroes.com", password_hash=hash_password("right-pass"))
        )
        session.commit()
        body = {"email": "ye@heroes.com", "password": "wrong-pass"}
        for _ in range(5):
            assert client.post("/auth/login", json=body).status_code == 401
        res = client.post("/auth/login", json=body | {"password": "right-pass"})
        assert res.status_code == 429

    def test_unknown_email_login(self, client: TestClient) -> None:
        res = client.post("/auth/login", json={"email": "nobody@x.com", "password": "whatever1"})
        assert res.status_code == 401 and res.json()["code"] == "invalid_credentials"

    def test_slack_only_account_cannot_password_login(
        self, client: TestClient, session: Session
    ) -> None:
        session.add(User(name="나영", email="na@heroes.com", slack_user_id="U_NA"))
        session.commit()
        res = client.post("/auth/login", json={"email": "na@heroes.com", "password": "anything1"})
        assert res.status_code == 401


class TestPasswordReset:
    def test_reset(self, client: TestClient, session: Session, mailer: FakeMailer) -> None:
        user = User(name="예린", email="ye@heroes.com", password_hash=hash_password("old-pass1"))
        session.add(user)
        session.commit()
        assert (
            client.post("/auth/password/forgot", json={"email": "nobody@x.com"}).status_code == 202
        )
        assert mailer.sent == []  # 없는 이메일이어도 응답은 같고 메일은 없다
        client.post("/auth/password/forgot", json={"email": "YE@heroes.com"})
        assert f"{WEB}/reset-password?token=" in mailer.sent[-1][2]
        token = mailer.token()
        assert (
            client.post("/auth/password/reset", json={"token": token, "password": "x"}).status_code
            == 422
        )
        res = client.post("/auth/password/reset", json={"token": token, "password": "new-pass1"})
        assert res.status_code == 200 and res.json()["id"] == user.id
        session.refresh(user)
        assert verify_password("new-pass1", user.password_hash)
        again = client.post("/auth/password/reset", json={"token": token, "password": "new-pass2"})
        assert again.status_code == 400

    def test_no_reset_mail_without_password(
        self, client: TestClient, session: Session, mailer: FakeMailer
    ) -> None:
        """비밀번호를 정한 적 없는 Slack 계정은 재설정할 것이 없다. (앱 설정에서 추가한다)"""
        session.add(User(name="나영", email="na@heroes.com", slack_user_id="U_NA"))
        session.commit()
        res = client.post("/auth/password/forgot", json={"email": "na@heroes.com"})
        assert res.status_code == 202 and mailer.sent == []


# ---------- 가입 정보 ----------


class TestSignupDetails:
    def test_complete(
        self, client: TestClient, session: Session, dept: Department, backlog: list[int]
    ) -> None:
        slack_login(client)
        # 가입 전: 내 정보·부서 목록·가입 정보 입력만 되고, 나머지 API는 403
        assert client.get("/api/me").status_code == 200
        assert client.get("/departments").status_code == 200
        for path in ["/api/village", "/api/users", "/api/mailbox/pending-links"]:
            assert client.get(path).status_code == 403, path
        body = {"department_id": dept.id, "job_title": "  인사  운영 ", "consent": True}
        assert client.put("/api/me/signup", json=body | {"consent": False}).status_code == 400
        assert client.put("/api/me/signup", json=body | {"department_id": 999}).status_code == 400
        assert client.put("/api/me/signup", json={"consent": True}).status_code == 422
        me = client.put("/api/me/signup", json=body).json()
        assert me["signed_up"] and me["department_id"] == dept.id and me["job_title"] == "인사 운영"
        user = users(session)[0]
        assert user.consented_at is not None and user.signed_up_at is not None
        assert backlog == [user.id]  # 동의하자마자 밀린 일지 분석
        assert client.get("/api/users").status_code == 200
        # 부서를 고쳐도 밀린 일지 분석을 다시 요청하지 않는다
        client.put("/api/me/signup", json=body | {"job_title": None})
        assert backlog == [user.id]


# ---------- 회사 = Slack 워크스페이스 ----------


class TestCompany:
    def test_first_login_adopts_existing_company(
        self, client: TestClient, session: Session, company: Company
    ) -> None:
        """시드·마이그레이션의 '우리 회사'를 첫 워크스페이스로 삼고 이름을 워크스페이스 이름으로."""
        slack_login(client)
        me = client.get("/api/me").json()
        assert me["company"] == {"id": company.id, "name": "10M_Heroes"}
        session.refresh(company)
        assert company.slack_team_id == TEAM

    def test_creates_company_and_follows_rename(
        self, client: TestClient, session: Session, slack: FakeSlack
    ) -> None:
        slack_login(client)
        slack.identity = replace(slack.identity, team_name="10M Heroes 팀")
        slack_login(client)
        rows = session.scalars(select(Company)).all()
        assert [(c.name, c.slack_team_id) for c in rows] == [("10M Heroes 팀", TEAM)]

    def test_account_of_other_company_is_rejected(
        self, client: TestClient, session: Session
    ) -> None:
        other = Company(name="남의 회사", slack_team_id="T_OTHER")
        session.add(other)
        session.flush()
        session.add(User(name="이나영", slack_user_id="U_NA", company_id=other.id))
        session.commit()
        assert error_of(slack_login(client)) == "other_workspace"

    def test_everything_stays_inside_my_company(
        self, client: TestClient, session: Session, company: Company, dept: Department
    ) -> None:
        company.slack_team_id = TEAM  # 이미 이 워크스페이스로 정해진 회사
        other = Company(name="남의 회사", slack_team_id="T_OTHER")
        session.add(other)
        session.flush()
        their_dept = Department(name="남의 부서", code="x", company_id=other.id)
        mate = make_member("동료", company_id=company.id)
        stranger = make_member("남", company_id=other.id)
        session.add_all([their_dept, mate, stranger])
        session.commit()

        slack_login(client)
        assert [d["name"] for d in client.get("/departments").json()] == ["경영관리"]
        body = {"department_id": their_dept.id, "consent": True}
        assert client.put("/api/me/signup", json=body).status_code == 400
        client.put("/api/me/signup", json=body | {"department_id": dept.id})
        assert [u["name"] for u in client.get("/api/users").json()] == ["동료"]


# ---------- 세션 ----------


class TestSession:
    def test_user_id_header_only_when_allowed(
        self, client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        u = User(name="나영")
        session.add(u)
        session.commit()
        assert client.get("/api/me", headers={"X-User-Id": str(u.id)}).status_code == 200
        monkeypatch.setattr(settings, "allow_user_id_header", False)
        assert client.get("/api/me", headers={"X-User-Id": str(u.id)}).status_code == 401

    def test_password_reset_ends_other_sessions(
        self, client: TestClient, session: Session, engine: Engine, mailer: FakeMailer
    ) -> None:
        """비밀번호를 바꾸면 그 전에 로그인해 둔(탈취됐을 수도 있는) 세션이 모두 끊긴다."""
        session.add(
            make_member("예린", email="ye@heroes.com", password_hash=hash_password("old-pass1"))
        )
        session.commit()
        stolen = TestClient(app)
        login = {"email": "ye@heroes.com", "password": "old-pass1"}
        assert stolen.post("/auth/login", json=login).status_code == 200
        assert stolen.get("/api/me").status_code == 200

        client.post("/auth/password/forgot", json={"email": "ye@heroes.com"})
        res = client.post(
            "/auth/password/reset", json={"token": mailer.token(), "password": "new-pass1"}
        )
        assert res.status_code == 200
        assert stolen.get("/api/me").status_code == 401  # 예전 세션은 끊김
        assert client.get("/api/me").status_code == 200  # 방금 바꾼 사람은 새 세션

    def test_deactivated_user_loses_session(self, client: TestClient, session: Session) -> None:
        slack_login(client)
        assert client.get("/api/me").status_code == 200
        user = users(session)[0]
        user.is_active = False
        session.commit()
        assert client.get("/api/me").status_code == 401

    def test_oauth_state_cookie(self) -> None:
        state, nonce, cookie = auth.new_oauth_state(now=1_000)
        assert auth.read_oauth_state(cookie, state, now=1_001) == nonce
        assert auth.read_oauth_state(cookie, "other", now=1_001) is None
        assert auth.read_oauth_state(cookie, state, now=1_000 + auth.OAUTH_TTL + 1) is None
        assert (
            auth.read_oauth_state(cookie.replace(state, "x" * len(state)), "x" * len(state)) is None
        )


# ---------- 업무일지 AI 분석 동의 ----------


class NoLLM:
    def __init__(self) -> None:
        self.calls = 0

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        self.calls += 1
        raise LLMError("테스트: LLM을 부르면 안 되는 곳")


class TestConsent:
    def test_journals_of_unconsented_users_are_kept_but_not_analyzed(
        self, session: Session
    ) -> None:
        stranger, agreed = User(name="미가입"), make_member("동의함")
        session.add_all([stranger, agreed])
        session.commit()
        for u in (stranger, agreed):
            journal(session, u)
        llm = NoLLM()
        j = session.scalar(select(Journal).where(Journal.user_id == stranger.id))
        assert process_journal(session, j, llm) is False and j.processed_at is None
        ok, failed = process_pending(session, llm)
        assert (ok, failed, llm.calls) == (0, 1, 1)  # 동의한 사람 일지만 LLM에 보냄
        # 동의하면 남아 있던 일지가 처리 대상이 된다
        stranger.consented_at = local_now()
        session.commit()
        assert process_pending(session, NoLLM(), user_id=stranger.id) == (0, 1)

    def test_reports_only_for_consented(self, session: Session) -> None:
        stranger, agreed = User(name="미가입"), make_member("동의함")
        session.add_all([stranger, agreed])
        session.commit()
        for u in (stranger, agreed):
            journal(session, u)
        assert users_for(session, week_of(date(2026, 12, 1)), None) == [agreed.id]


# ---------- Slack 일지 수집과의 관계 ----------


class TestIngestLinking:
    def fetch(self, name: str, email: str | None = None):
        return lambda _uid: ingest.SlackProfile(name=name, email=email)

    def test_name_match_skips_password_accounts(self, session: Session) -> None:
        """비밀번호를 정한 '김민수'에 Slack의 다른 '김민수' 일지가 붙지 않는다."""
        signed = User(name="김민수", email="ms@heroes.com", password_hash=hash_password("pw-12345"))
        session.add(signed)
        session.commit()
        user = ingest.get_or_create_user(session, "U_MS2", self.fetch("김민수"))
        assert user.id != signed.id

    def test_email_match_links_password_account(self, session: Session) -> None:
        signed = User(name="김민수", email="ms@heroes.com", password_hash=hash_password("pw-12345"))
        session.add(signed)
        session.commit()
        user = ingest.get_or_create_user(session, "U_MS", self.fetch("민수", "MS@heroes.com"))
        assert user.id == signed.id and user.slack_user_id == "U_MS"


def test_password_hash_roundtrip() -> None:
    stored = hash_password("비밀번호123")
    assert stored.startswith("scrypt$") and verify_password("비밀번호123", stored)
    assert not verify_password("틀림", stored) and not verify_password("x", None)
    assert not verify_password("x", "bcrypt$garbage")
