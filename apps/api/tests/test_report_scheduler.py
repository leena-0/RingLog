from collections.abc import Iterator
from datetime import date, datetime
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import get_db
from app.main import app
from app.models import LinkStatus, MailboxItem, Quarter, ReportKind, User
from app.reports import scheduler
from app.reports.periods import PeriodKind
from app.reports.service import build_report
from app.routers import reports as reports_router
from app.services.llm import LLMError
from tests.report_helpers import WEEK_START, build_world, done, write

FAKE_PDF = b"%PDF-fake"


def fake_render(facts, narrative) -> bytes:
    return FAKE_PDF


class FailingLLM:
    def complete_json(self, system, user, schema):
        raise LLMError("Ollama 꺼짐")


class FakeSlack:
    def __init__(self, fail: int = 0) -> None:
        self.fail = fail  # 앞에서부터 이만큼 실패
        self.sent: list[tuple[str, str, bytes, str]] = []

    def send(self, slack_user_id, text, pdf, filename, title) -> None:
        if self.fail:
            self.fail -= 1
            raise RuntimeError("missing_scope")
        self.sent.append((slack_user_id, text, pdf, filename))


MONDAY_9 = datetime(2026, 12, 7, 9, 0)


@pytest.fixture
def w(session: Session) -> dict:
    w = build_world(session)
    w["me"].slack_user_id = "U_ME"
    outsider = User(name="외부인")  # 목표도 일지도 없음 → 리포트 없음
    session.add(outsider)
    session.commit()
    write(
        session,
        w["me"],
        WEEK_START,
        done("가이드 1장 작성", w["guide"]),
        done("고객 안내 문서 작성", w["guide"], status=LinkStatus.PENDING),
    )
    return w


def run(session: Session, now: datetime = MONDAY_9, **kw) -> scheduler.RunResult:
    kw.setdefault("llm", None)
    kw.setdefault("deliverer", None)
    return scheduler.run_once(session, now, render=fake_render, **kw)


def mailbox(session: Session) -> list[MailboxItem]:
    return list(session.scalars(select(MailboxItem).order_by(MailboxItem.id)))


class TestDuePeriods:
    @pytest.mark.parametrize(
        ("now", "week_start"),
        [
            (datetime(2026, 12, 7, 8, 59), date(2026, 11, 23)),  # 월요일 9시 전 → 지지난주
            (datetime(2026, 12, 7, 9, 0), date(2026, 11, 30)),  # 월요일 9시 → 지난주
            (datetime(2026, 12, 9, 15, 0), date(2026, 11, 30)),  # 수요일에 늦게 돌아도 지난주
            (datetime(2026, 12, 13, 23, 0), date(2026, 11, 30)),  # 일요일
        ],
    )
    def test_weekly(self, session: Session, w: dict, now: datetime, week_start: date) -> None:
        weeks = [p for p in scheduler.due_periods(session, now) if p.kind == PeriodKind.WEEK]
        assert [(p.start, (p.end - p.start).days) for p in weeks] == [(week_start, 6)]

    def evaluation(self, session: Session, now: datetime) -> list[tuple[str, date, date]]:
        return [
            (p.kind.value, p.start, p.end)
            for p in scheduler.due_periods(session, now)
            if p.kind != PeriodKind.WEEK
        ]

    def test_quarter_end_next_day(self, session: Session, w: dict) -> None:
        assert self.evaluation(session, datetime(2026, 10, 1, 8, 59)) == []
        assert self.evaluation(session, datetime(2026, 10, 1, 9, 0)) == [
            ("quarter", date(2026, 7, 1), date(2026, 9, 30))
        ]

    def test_half_year_with_last_quarter(self, session: Session, w: dict) -> None:
        assert self.evaluation(session, datetime(2027, 1, 1, 9, 0)) == [
            ("quarter", date(2026, 10, 1), date(2026, 12, 31)),
            ("half", date(2026, 7, 1), date(2026, 12, 31)),
        ]

    def test_first_half(self, session: Session, w: dict) -> None:
        session.add_all(
            [
                Quarter(year=2026, quarter=1, start_date=date(2026, 1, 1),
                        end_date=date(2026, 3, 31)),
                Quarter(year=2026, quarter=2, start_date=date(2026, 4, 1),
                        end_date=date(2026, 6, 30)),
            ]
        )  # fmt: skip
        session.commit()
        assert self.evaluation(session, datetime(2026, 7, 1, 9, 0)) == [
            ("quarter", date(2026, 4, 1), date(2026, 6, 30)),
            ("half", date(2026, 1, 1), date(2026, 6, 30)),
        ]

    def test_old_quarters_are_not_caught_up(self, session: Session, w: dict) -> None:
        assert self.evaluation(session, datetime(2026, 10, 7, 23, 0)) != []  # 6일 뒤
        assert self.evaluation(session, datetime(2026, 10, 8, 9, 0)) == []  # 7일 뒤
        assert self.evaluation(session, MONDAY_9) == []  # 3분기 끝난 지 두 달 → 만들지 않음


class TestGenerate:
    def test_users(self, session: Session, w: dict) -> None:
        week = scheduler.due_periods(session, MONDAY_9)[0]
        assert scheduler.users_for(session, week) == [w["me"].id, w["mate"].id]

    def test_creates_once(self, session: Session, w: dict) -> None:
        first = run(session)
        assert len(first.created) == 2 and first.failed == []
        again = run(session)
        assert (again.created, again.skipped) == ([], 2)
        items = mailbox(session)
        assert [(i.user_id, i.kind, i.period_start) for i in items] == [
            (w["me"].id, ReportKind.WEEKLY, WEEK_START),
            (w["mate"].id, ReportKind.WEEKLY, WEEK_START),
        ]
        me = items[0]
        assert me.pdf == FAKE_PDF
        assert me.pending_link_count == 1
        assert me.title == "주간 리포트 2026.11.30 ~ 12.06"
        assert me.filename == f"ringlog-weekly-{w['me'].id}-20261130-20261206.pdf"

    def test_llm_failure_still_creates(self, session: Session, w: dict) -> None:
        result = run(session, llm=FailingLLM())
        assert len(result.created) == 2
        assert all(not i.llm_used for i in mailbox(session))

    def test_one_failure_does_not_stop_others(self, session: Session, w: dict) -> None:
        def flaky(facts, narrative) -> bytes:
            if facts.user_id == w["me"].id:
                raise OSError("Pango 없음")
            return FAKE_PDF

        result = scheduler.run_once(session, MONDAY_9, llm=None, deliverer=None, render=flaky)
        assert len(result.created) == 1 and len(result.failed) == 1
        # 다음 실행 때 실패한 사람 것을 다시 만든다
        result = run(session)
        assert len(result.created) == 1
        assert session.scalar(select(func.count(MailboxItem.id))) == 2


class TestDeliver:
    def test_sends_dm_with_pdf(self, session: Session, w: dict) -> None:
        slack = FakeSlack()
        result = run(session, deliverer=slack)
        assert len(result.sent) == 1  # 동료는 Slack 계정이 연결되지 않음
        user, text, pdf, filename = slack.sent[0]
        assert (user, pdf) == ("U_ME", FAKE_PDF)
        assert "지난주(2026.11.30 ~ 12.06) 주간 리포트" in text
        assert "확인할 연결이 1건" in text
        assert filename.endswith(".pdf")
        me = mailbox(session)[0]
        assert (me.slack_sent_at, me.slack_attempts, me.slack_error) == (MONDAY_9, 1, None)

    def test_refreshes_home_once_per_user_after_sending(self, session: Session, w: dict) -> None:
        refreshed: list[str] = []
        run(session, deliverer=FakeSlack(), refresh_home=refreshed.append)
        assert refreshed == ["U_ME"]
        run(session, deliverer=FakeSlack(), refresh_home=refreshed.append)
        assert refreshed == ["U_ME"]  # 새로 보낸 것이 없으면 갱신하지 않는다

    def test_home_refresh_failure_keeps_delivery(self, session: Session, w: dict) -> None:
        def broken(slack_user_id: str) -> None:
            raise RuntimeError("views_publish 실패")

        result = run(session, deliverer=FakeSlack(), refresh_home=broken)
        assert len(result.sent) == 1 and mailbox(session)[0].slack_sent_at == MONDAY_9

    def test_failed_dm_does_not_refresh_home(self, session: Session, w: dict) -> None:
        refreshed: list[str] = []
        run(session, deliverer=FakeSlack(fail=1), refresh_home=refreshed.append)
        assert refreshed == []

    def test_not_sent_twice(self, session: Session, w: dict) -> None:
        slack = FakeSlack()
        run(session, deliverer=slack)
        run(session, deliverer=slack)
        assert len(slack.sent) == 1

    def test_retry_after_failure(self, session: Session, w: dict) -> None:
        slack = FakeSlack(fail=1)
        first = run(session, deliverer=slack)
        me = mailbox(session)[0]
        assert first.send_failed == [me.id]
        assert (me.slack_sent_at, me.slack_attempts, me.slack_error) == (None, 1, "missing_scope")
        second = run(session, deliverer=slack)
        assert second.sent == [me.id] and len(slack.sent) == 1

    def test_slack_error_code_is_recorded(self, session: Session, w: dict) -> None:
        from slack_sdk.errors import SlackApiError
        from slack_sdk.web import SlackResponse

        class NoScope(FakeSlack):
            def send(self, *args) -> None:
                resp = SlackResponse(
                    client=None, http_verb="POST", api_url="conversations.open", req_args={},
                    data={"ok": False, "error": "missing_scope"}, headers={}, status_code=200,
                )  # fmt: skip
                raise SlackApiError("The request to the Slack API failed.", resp)

        run(session, deliverer=NoScope())
        assert mailbox(session)[0].slack_error.startswith("missing_scope: ")

    def test_gives_up_after_max_attempts(self, session: Session, w: dict) -> None:
        slack = FakeSlack(fail=99)
        for _ in range(5):
            run(session, deliverer=slack)
        me = mailbox(session)[0]
        assert me.slack_attempts == 3 and me.slack_sent_at is None

    def test_stale_claim_is_skipped(self, session: Session, engine: Engine, w: dict) -> None:
        """다른 프로세스가 먼저 시도 횟수를 올렸으면 보내지 않는다."""
        run(session)
        me = mailbox(session)[0]

        slack = FakeSlack()
        other = sessionmaker(bind=engine)()
        original = scheduler.update

        def racing_update(*args, **kwargs):
            # 조건부 UPDATE 직전에 다른 프로세스가 먼저 가져갔다
            other.execute(
                original(MailboxItem).where(MailboxItem.id == me.id).values(slack_attempts=1)
            )
            other.commit()
            return original(*args, **kwargs)

        scheduler.update = racing_update
        try:
            result = scheduler.deliver_pending(session, slack, MONDAY_9)
        finally:
            scheduler.update = original
            other.close()
        assert result.sent == [] and slack.sent == []


class TestSingleRun:
    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("sqlite:///./ringlog.db", "ringlog.db.report-lock"),
            ("sqlite:////srv/data/ringlog.db", "/srv/data/ringlog.db.report-lock"),
        ],
    )
    def test_lock_next_to_sqlite_file(self, url: str, expected: str) -> None:
        assert scheduler.lock_path(url) == Path(expected)

    def test_second_run_is_skipped_while_first_holds_lock(self, tmp_path: Path) -> None:
        path = tmp_path / "ringlog.db.report-lock"
        with scheduler.single_run(path) as first:
            with scheduler.single_run(path) as second:
                assert (first, second) == (True, False)
        with scheduler.single_run(path) as again:  # 끝나면 다음 실행이 잡을 수 있다
            assert again


class TestApi:
    @pytest.fixture
    def client(self, engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        def _db() -> Iterator[Session]:
            with factory() as s:
                yield s

        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[reports_router.get_report_llm] = lambda: None
        monkeypatch.setattr(
            reports_router, "build_report", partial(build_report, render=fake_render)
        )
        yield TestClient(app)
        app.dependency_overrides.clear()

    def test_weekly_pdf(self, client: TestClient, w: dict) -> None:
        res = client.get(
            "/reports/weekly.pdf", params={"user_id": w["me"].id, "week_start": "2026-12-02"}
        )
        assert res.status_code == 200
        assert res.headers["content-type"] == "application/pdf"
        assert "ringlog-weekly-1-20261130-20261206.pdf" in res.headers["content-disposition"]
        assert res.content == FAKE_PDF

    def test_evaluation_pdf(self, client: TestClient, w: dict) -> None:
        res = client.get(
            "/reports/evaluation.pdf", params={"user_id": w["me"].id, "period": "2026-H2"}
        )
        assert res.status_code == 200
        assert "ringlog-half-1-20260701-20261231.pdf" in res.headers["content-disposition"]

    @pytest.mark.parametrize(
        ("path", "params"),
        [
            ("/reports/weekly.pdf", {"user_id": 999}),
            ("/reports/evaluation.pdf", {"user_id": 1, "period": "2025-Q1"}),
            ("/reports/evaluation.pdf", {"user_id": 1, "period": "아무거나"}),
        ],
    )
    def test_not_found(self, client: TestClient, w: dict, path: str, params: dict) -> None:
        assert client.get(path, params=params).status_code == 404

    def test_mailbox_only_own(self, client: TestClient, session: Session, w: dict) -> None:
        run(session)
        me, mate = w["me"].id, w["mate"].id
        mine = client.get("/mailbox", params={"user_id": me}).json()
        assert [m["title"] for m in mine] == ["주간 리포트 2026.11.30 ~ 12.06"]
        assert mine[0]["pending_link_count"] == 1
        assert "pdf" not in mine[0]  # 목록에는 PDF 본문이 없다
        assert mine[0]["read_at"] is None
        assert mine[0]["pdf_url"] == f"/mailbox/{mine[0]['id']}/pdf?user_id={me}"
        # 다른 사람의 우체통 PDF는 404이고 읽음으로 기록되지 않는다
        res = client.get(f"/mailbox/{mine[0]['id']}/pdf", params={"user_id": mate})
        assert res.status_code == 404
        assert client.get("/mailbox", params={"user_id": me}).json()[0]["read_at"] is None

    def test_opening_pdf_marks_read_once(
        self, client: TestClient, session: Session, w: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        run(session)
        me = w["me"].id
        url = client.get("/mailbox", params={"user_id": me}).json()[0]["pdf_url"]
        monkeypatch.setattr(reports_router, "local_now", lambda: datetime(2026, 12, 7, 10, 0))
        assert client.get(url).content == FAKE_PDF
        monkeypatch.setattr(reports_router, "local_now", lambda: datetime(2026, 12, 8, 10, 0))
        client.get(url)  # 다시 열어도 처음 읽은 시각을 유지한다
        read_at = client.get("/mailbox", params={"user_id": me}).json()[0]["read_at"]
        assert read_at == "2026-12-07T10:00:00"

    def test_pdf_unavailable_is_503(
        self, client: TestClient, w: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def no_pango(facts, narrative) -> bytes:
            raise OSError("cannot load library 'libpango'")

        monkeypatch.setattr(reports_router, "build_report", partial(build_report, render=no_pango))
        res = client.get("/reports/weekly.pdf", params={"user_id": w["me"].id})
        assert res.status_code == 503
