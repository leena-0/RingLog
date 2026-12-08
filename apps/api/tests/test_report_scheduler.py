from datetime import date, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.models import LinkStatus, MailboxItem, Quarter, ReportKind, User
from app.reports import scheduler
from app.reports.periods import PeriodKind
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
        weeks = [p for p in scheduler.due_periods(session, now, None) if p.kind == PeriodKind.WEEK]
        assert [(p.start, (p.end - p.start).days) for p in weeks] == [(week_start, 6)]

    def evaluation(self, session: Session, now: datetime) -> list[tuple[str, date, date]]:
        return [
            (p.kind.value, p.start, p.end)
            for p in scheduler.due_periods(session, now, None)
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
        week = scheduler.due_periods(session, MONDAY_9, None)[0]
        assert scheduler.users_for(session, week, None) == [w["me"].id, w["mate"].id]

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
        assert me.filename == f"ringtopia-weekly-{w['me'].id}-20261130-20261206.pdf"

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

    def test_only_user(self, session: Session, w: dict) -> None:
        """--user: 그 사람 리포트만 만들고 보낸다. 동료는 Slack이 연결돼 있어도 받지 않는다."""
        w["mate"].slack_user_id = "U_MATE"
        session.commit()
        slack = FakeSlack()
        result = run(session, deliverer=slack, only_user=w["me"].id)
        assert [m.user_id for m in mailbox(session)] == [w["me"].id]
        assert [s[0] for s in slack.sent] == ["U_ME"] and len(result.sent) == 1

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


def test_dm_text_says_evaluation_is_reference() -> None:
    """평가 근거 DM은 셀프리뷰를 대신하지 않는 참고 자료라고 알린다. 주간 DM은 그대로."""
    from app.reports.delivery import dm_text

    q = MailboxItem(kind=ReportKind.QUARTER, title="2026년 4분기 평가 근거", pending_link_count=0)
    assert "셀프리뷰를 대신하는 문서가 아니라" in dm_text(q, "나영")
    w = MailboxItem(kind=ReportKind.WEEKLY, title="주간 리포트 12/1~12/7", pending_link_count=2)
    text = dm_text(w, "나영")
    assert "셀프리뷰" not in text and "확인할 연결이 2건" in text
