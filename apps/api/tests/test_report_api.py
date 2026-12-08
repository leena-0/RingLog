"""리포트·우체통 리포트 API. 로그인한 본인 것만 (X-User-Id 헤더 = 세션 사용자)."""

from collections.abc import Iterator
from datetime import datetime
from functools import partial

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import get_db
from app.main import app
from app.models import Flower, HelpCard, HelpCardStatus, ItemType, LinkStatus, User
from app.reports import scheduler
from app.reports.service import build_report
from app.routers import reports as reports_router
from tests.report_helpers import WEEK_START, Part, build_world, done, solve, write

FAKE_PDF = b"%PDF-fake"
MONDAY_9 = datetime(2026, 12, 7, 9, 0)


def fake_render(facts, narrative) -> bytes:
    return FAKE_PDF


def h(user: User) -> dict[str, str]:
    return {"X-User-Id": str(user.id)}


@pytest.fixture
def w(session: Session) -> dict:
    w = build_world(session)
    me, mate = w["me"], w["mate"]
    w["mon"] = write(
        session,
        me,
        WEEK_START,
        done("가이드 1장 작성", w["guide"]),
        done("고객 안내 문서 작성", w["guide"], status=LinkStatus.PENDING),
        done("팀 회식 장소 예약"),  # 목표 밖 업무
        Part("업로드 타임아웃", ItemType.BLOCKER),
        Part("청크로 나눠 올림", ItemType.RESOLUTION),
        Part("GA 중복 집계", ItemType.BLOCKER),
    )
    solve(session, w["mon"], 3, 4)
    write(session, mate, WEEK_START, done("타임아웃 로그 분석", w["payment"]))
    # 도움: 이번 주 내 해결 경험이 고른 꽃 1, 해결 가이드까지 받은 내 카드 1
    card = HelpCard(user_id=mate.id, title="업로드", status=HelpCardStatus.REPORTED)
    mine = HelpCard(
        user_id=me.id, title="GA", status=HelpCardStatus.REPORTED,
        updated_at=datetime(2026, 12, 2, 10),
    )  # fmt: skip
    session.add_all([card, mine])
    session.flush()
    session.add(
        Flower(
            owner_user_id=me.id, help_card_id=card.id, topic="업로드", problem_text="p",
            solution_text="s", created_at=datetime(2026, 12, 3, 10),
        )
    )  # fmt: skip
    session.commit()
    return w


@pytest.fixture
def client(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _db() -> Iterator[Session]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[reports_router.get_report_llm] = lambda: None
    monkeypatch.setattr(reports_router, "build_report", partial(build_report, render=fake_render))
    monkeypatch.setattr(reports_router, "local_now", lambda: MONDAY_9)
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_mailbox(session: Session) -> None:
    scheduler.run_once(session, MONDAY_9, llm=None, deliverer=None, render=fake_render)


class TestAuth:
    @pytest.mark.parametrize(
        "path",
        [
            "/api/reports/weekly",
            "/api/reports/weekly.pdf",
            "/api/reports/evidence.pdf?quarter_id=1",
            "/api/mailbox/reports",
            "/api/mailbox/reports/1/pdf",
        ],
    )
    def test_login_required(self, client: TestClient, w: dict, path: str) -> None:
        assert client.get(path).status_code == 401


class TestWeeklyJson:
    def test_last_week(self, client: TestClient, w: dict) -> None:
        r = client.get("/api/reports/weekly?week=last", headers=h(w["me"])).json()
        assert (r["week_start"], r["week_end"]) == ("2026-11-30", "2026-12-06")
        rows = {x["title"]: x for x in r["rows"]}
        assert rows["온보딩 가이드"] == {
            "goal_id": w["guide"].id, "title": "온보딩 가이드", "week_days": 1,
            "total_days": 1, "floors": 0,
        }  # fmt: skip
        # 공동 목표: 내 작업일 0, 동료 작업일은 목표 합계에만
        assert (rows["결제 안정화"]["week_days"], rows["결제 안정화"]["total_days"]) == (0, 1)
        assert [x["text"] for x in r["highlights"]] == ["가이드 1장 작성"]
        assert r["highlights"][0]["status"] == "confirmed"
        assert "결제 안정화" in r["idle_goals"]
        assert [x["text"] for x in r["out_of_goal"]] == ["팀 회식 장소 예약"]
        assert r["blockers"] == [
            {"date": "2026-11-30", "problem": "업로드 타임아웃", "solution": "청크로 나눠 올림",
             "status": "resolved"},
            {"date": "2026-11-30", "problem": "GA 중복 집계", "solution": None,
             "status": "unresolved"},
        ]  # fmt: skip
        assert r["pending_count"] == 1
        assert (r["help_given"], r["help_received"], r["flowers_received"]) == (1, 1, 1)

    def test_only_my_logs(self, client: TestClient, w: dict) -> None:
        r = client.get("/api/reports/weekly", headers=h(w["mate"])).json()
        assert [x["text"] for x in r["highlights"]] == ["타임아웃 로그 분석"]
        assert r["blockers"] == [] and r["out_of_goal"] == []

    def test_week_by_date_and_bad_value(self, client: TestClient, w: dict) -> None:
        r = client.get("/api/reports/weekly?week=2026-12-09", headers=h(w["me"])).json()
        assert r["week_start"] == "2026-12-07"
        res = client.get("/api/reports/weekly?week=다음주", headers=h(w["me"]))
        assert res.status_code == 422


class TestPdf:
    def test_weekly_pdf(self, client: TestClient, w: dict) -> None:
        res = client.get("/api/reports/weekly.pdf?week=2026-12-02", headers=h(w["me"]))
        assert res.status_code == 200
        assert res.headers["content-type"] == "application/pdf"
        name = f"ringtopia-weekly-{w['me'].id}-20261130-20261206.pdf"
        assert name in res.headers["content-disposition"]
        assert res.content == FAKE_PDF

    def test_evidence_by_quarter_id_or_period(self, client: TestClient, w: dict) -> None:
        q = w["q4"].id
        res = client.get(f"/api/reports/evidence.pdf?quarter_id={q}", headers=h(w["me"]))
        assert "ringtopia-quarter-1-20261001-20261231.pdf" in res.headers["content-disposition"]
        res = client.get("/api/reports/evidence.pdf?period=2026-H2", headers=h(w["me"]))
        assert "ringtopia-half-1-20260701-20261231.pdf" in res.headers["content-disposition"]

    @pytest.mark.parametrize(
        ("query", "status"),
        [
            ("quarter_id=999", 404),
            ("period=2025-Q1", 404),
            ("period=아무거나", 404),
            ("", 422),
            ("quarter_id=1&period=2026-Q4", 422),
        ],
    )
    def test_bad_period(self, client: TestClient, w: dict, query: str, status: int) -> None:
        res = client.get(f"/api/reports/evidence.pdf?{query}", headers=h(w["me"]))
        assert res.status_code == status

    def test_pdf_unavailable_is_503(
        self, client: TestClient, w: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def no_pango(facts, narrative) -> bytes:
            raise OSError("cannot load library 'libpango'")

        monkeypatch.setattr(reports_router, "build_report", partial(build_report, render=no_pango))
        assert client.get("/api/reports/weekly.pdf", headers=h(w["me"])).status_code == 503


class TestMailboxReports:
    def test_only_own(self, client: TestClient, session: Session, w: dict) -> None:
        make_mailbox(session)
        mine = client.get("/api/mailbox/reports", headers=h(w["me"])).json()
        assert [m["title"] for m in mine] == ["주간 리포트 2026.11.30 ~ 12.06"]
        assert mine[0]["pending_link_count"] == 1
        assert "pdf" not in mine[0]  # 목록에는 PDF 본문이 없다
        assert mine[0]["read_at"] is None
        assert mine[0]["pdf_url"] == f"/api/mailbox/reports/{mine[0]['id']}/pdf"
        # 다른 사람의 우체통 PDF는 404이고 읽음으로 기록되지 않는다
        assert client.get(mine[0]["pdf_url"], headers=h(w["mate"])).status_code == 404
        assert client.get("/api/mailbox/reports", headers=h(w["me"])).json()[0]["read_at"] is None

    def test_opening_pdf_marks_read_once(
        self, client: TestClient, session: Session, w: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        make_mailbox(session)
        url = client.get("/api/mailbox/reports", headers=h(w["me"])).json()[0]["pdf_url"]
        monkeypatch.setattr(reports_router, "local_now", lambda: datetime(2026, 12, 7, 10, 0))
        assert client.get(url, headers=h(w["me"])).content == FAKE_PDF
        monkeypatch.setattr(reports_router, "local_now", lambda: datetime(2026, 12, 8, 10, 0))
        client.get(url, headers=h(w["me"]))  # 다시 열어도 처음 읽은 시각을 유지한다
        read_at = client.get("/api/mailbox/reports", headers=h(w["me"])).json()[0]["read_at"]
        assert read_at == "2026-12-07T10:00:00"

    def test_does_not_shadow_pending_links(self, client: TestClient, w: dict) -> None:
        """develop의 우체통 확인 대기 API와 경로가 겹치지 않는다."""
        res = client.get("/api/mailbox/pending-links", headers=h(w["me"]))
        assert res.status_code == 200
        assert [x["text"] for x in res.json()] == ["고객 안내 문서 작성"]
