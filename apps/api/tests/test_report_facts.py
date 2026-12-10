from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import CriterionStatus, GoalStatus, ItemType, JournalItem, LinkStatus
from app.reports.facts import (
    Evidence,
    collect,
    excerpt_bounds,
    fmt_delta,
    fmt_num,
    merge_quotes,
    slack_url,
    span_ok,
)
from app.reports.periods import (
    Period,
    PeriodKind,
    half_period,
    parse_evaluation,
    quarter_period,
    week_of,
)
from app.services.kpis import Trend
from tests.report_helpers import (
    WEEK_END,
    WEEK_START,
    Part,
    add_criterion,
    build_world,
    done,
    write,
)

P, R = LinkStatus.PENDING, LinkStatus.REJECTED
WEEK = week_of(WEEK_START)


@pytest.fixture
def w(session: Session) -> dict:
    w = build_world(session)
    me, mate, guide, payment = w["me"], w["mate"], w["guide"], w["payment"]
    w["before"] = write(session, me, date(2026, 11, 20), done("가이드 목차 정리", guide))
    w["mon"] = write(
        session,
        me,
        WEEK_START,
        done("가이드 1장 작성", guide),
        done("가이드 2장 작성", guide),  # 같은 날 같은 목표 → 작업일 1일
        done("결제 안내 문구 추가", guide, payment),  # 두 목표 모두 1일씩
        channel="C0123ABCD",
        ts="1764496800.123456",
    )
    w["tue"] = write(
        session,
        me,
        date(2026, 12, 1),
        done("재시도 로직 수정", payment),
        Part("스테이징 배포", ItemType.PLAN, [(payment, LinkStatus.CONFIRMED)]),
        Part("테스트 서버가 느림", ItemType.BLOCKER, [(payment, LinkStatus.CONFIRMED)]),
    )
    w["wed"] = write(
        session,
        me,
        date(2026, 12, 2),
        done("고객 안내 문서 작성", guide, status=P),
        done("결제 화면 문서화", payment, status=R),
        done("팀 회의 참석"),  # 목표 밖 업무
    )
    write(session, mate, date(2026, 12, 1), done("타임아웃 로그 분석", payment))
    write(session, mate, date(2026, 12, 3), done("에러 코드 정리", payment))
    write(session, me, date(2026, 12, 8), done("가이드 3장 작성", guide))  # 기간 뒤
    return w


@pytest.fixture
def facts(session: Session, w: dict):
    return collect(session, w["me"].id, WEEK)


def by_title(facts, title: str):
    return next(g for g in facts.goals if g.title == title)


class TestRecognition:
    def test_goals_in_scope(self, facts) -> None:
        # 3분기 목표(위키 개편)는 기간과 겹치지 않는다
        assert [g.title for g in facts.goals] == ["온보딩 가이드", "결제 안정화", "디자인 시스템"]

    def test_same_person_goal_date_is_one_day(self, facts) -> None:
        guide = by_title(facts, "온보딩 가이드")
        assert guide.period_days == 1
        assert guide.done_items == 3
        assert [d for d, _ in guide.done_by_date] == [WEEK_START]

    def test_pending_rejected_plan_blocker_not_counted(self, facts) -> None:
        payment = by_title(facts, "결제 안정화")
        assert payment.period_days == 2  # 월(공동 항목), 화(재시도)
        assert payment.done_items == 2

    def test_totals(self, facts) -> None:
        assert facts.total_period_days == 3  # 목표별 합: 가이드 1 + 결제 2
        assert facts.active_dates == 2
        assert facts.total_done_items == 4  # 두 목표에 연결된 항목은 1개
        assert facts.item_counts == {
            "done": 7,
            "plan": 1,
            "blocker": 1,
            "other": 0,
            "resolution": 0,
        }

    def test_excluded_links_go_to_appendix(self, facts) -> None:
        notes = {(n.item_text, n.status) for n in facts.excluded}
        assert notes == {("고객 안내 문서 작성", P), ("결제 화면 문서화", R)}
        assert all(n.item_id not in facts.recognized for n in facts.excluded)
        assert facts.pending_total == 1

    def test_cumulative_and_floors_as_of_period_end(self, session: Session, w: dict) -> None:
        for d in range(6):  # 기간 전 6일 → 기간 시작 전 1층
            write(session, w["me"], date(2026, 11, 2) + timedelta(d), done("가이드", w["guide"]))
        guide = by_title(collect(session, w["me"].id, WEEK), "온보딩 가이드")
        # 11/20 + 6일 = 7일 전, 이번 주 1일 → 8일. 12/8 작업은 기간 뒤라 빠진다.
        assert (guide.my_total_days, guide.goal_total_days) == (8, 8)
        assert (guide.floors_before, guide.floors, guide.floors_gained) == (1, 1, 0)

    def test_shared_goal_counts_mates_only_as_numbers(self, facts, w: dict) -> None:
        payment = by_title(facts, "결제 안정화")
        assert (payment.my_total_days, payment.goal_total_days) == (2, 4)
        quotes = {e.quote for e in facts.all_items.values()}
        assert "타임아웃 로그 분석" not in quotes  # 동료 일지는 인용하지 않는다

    def test_other_user_sees_only_own_items(self, session: Session, w: dict) -> None:
        mate = collect(session, w["mate"].id, WEEK)
        assert [g.title for g in mate.goals] == ["결제 안정화"]
        assert {e.quote for e in mate.all_items.values()} == {
            "타임아웃 로그 분석",
            "에러 코드 정리",
        }
        assert mate.pending_total == 0

    def test_goal_completed_before_period_is_skipped(self, session: Session, w: dict) -> None:
        w["design"].status = GoalStatus.COMPLETED
        w["design"].completed_at = datetime(2026, 11, 1)
        session.commit()
        titles = [g.title for g in collect(session, w["me"].id, WEEK).goals]
        assert "디자인 시스템" not in titles


class TestNextWeek:
    def test_idle_goals(self, facts) -> None:
        assert [g.title for g in facts.idle_goals] == ["디자인 시스템"]

    def test_blockers_and_plans(self, facts) -> None:
        assert [(b.evidence.quote, b.goal_titles) for b in facts.blockers] == [
            ("테스트 서버가 느림", ["결제 안정화"])
        ]
        assert [p.evidence.quote for p in facts.plans] == ["스테이징 배포"]

    def test_priority_candidates(self, facts) -> None:
        cands = facts.priority_candidates()
        assert [(c.source, c.text) for c in cands] == [
            ("plan", "스테이징 배포"),
            ("idle", "디자인 시스템"),
            ("pending", "고객 안내 문서 작성"),
        ]
        assert len({c.key for c in cands}) == 3

    def test_duplicate_candidates_are_grouped(self, session: Session, w: dict) -> None:
        """같은 계획을 여러 날 적거나, 한 항목이 두 목표에 확인 대기면 후보 하나다."""
        payment, guide = w["payment"], w["guide"]
        write(
            session,
            w["me"],
            date(2026, 12, 3),
            Part("스테이징 배포", ItemType.PLAN, [(payment, LinkStatus.CONFIRMED)]),
            done("결제 오류 안내", guide, payment, status=P),
        )
        cands = collect(session, w["me"].id, WEEK).priority_candidates()
        plan = next(c for c in cands if c.source == "plan")
        assert len(plan.item_ids) == 2
        pending = [c for c in cands if c.text == "결제 오류 안내"]
        assert [(c.key, c.goal_title) for c in pending] == [
            (f"pending:{pending[0].item_ids[0]}", "온보딩 가이드, 결제 안정화")
        ]


class TestKpi:
    def test_measured_kpi_week(self, facts) -> None:
        fail = by_title(facts, "결제 안정화").kpis[0]
        assert fail.name == "결제 실패율"
        # 기간 직전 1.0 → 기간 끝 0.85 (12/7 측정값은 다음 주라 빠진다)
        assert (fail.window_start_value, fail.current) == (1.0, 0.85)
        assert fail.delta == pytest.approx(-0.15)
        assert fail.trend == Trend.IMPROVED
        assert fail.achievement_pct == 50.0  # (0.85-1.2)/(0.5-1.2)

    def test_contribution_kpi_has_no_achievement(self, facts) -> None:
        dau = by_title(facts, "결제 안정화").kpis[1]
        assert (dau.name, dau.achievement_pct, dau.delta) == ("DAU", None, 50)

    def test_half_year_uses_each_quarter_end(self, session: Session, w: dict) -> None:
        half = half_period(session, None, 2026, 2)
        facts = collect(session, w["me"].id, half)
        wiki = by_title(facts, "위키 개편")
        assert (wiki.kpis[0].current, wiki.kpis[0].baseline) == (1800, 1000)
        assert wiki.kpis[0].achievement_pct is None  # 기여 대상
        fail = by_title(facts, "결제 안정화").kpis[0]
        assert fail.current == 0.6  # 4분기 KPI는 기간 끝(12/31)까지의 마지막 값
        assert fail.achievement_pct == pytest.approx(85.7)


class TestEvidence:
    def test_quote_is_cut_from_raw(self, facts, w: dict) -> None:
        raw = w["mon"].raw_text
        for item in w["mon"].items:
            ev = facts.all_items[item.id]
            assert ev.quote == raw[item.start_offset : item.end_offset]
            assert ev.before + ev.quote + ev.after in raw
        first = facts.all_items[w["mon"].items[0].id]
        assert first.before == "- "  # 같은 들여쓰기의 윗줄(오늘 한 일)은 묶음 제목이 아니다
        assert first.slack_url is None  # 워크스페이스 주소가 없으면 링크 없음

    def test_slack_link(self, session: Session, w: dict) -> None:
        facts = collect(session, w["me"].id, WEEK, slack_base_url="https://acme.slack.com/")
        ev = facts.all_items[w["mon"].items[0].id]
        assert ev.slack_url == "https://acme.slack.com/archives/C0123ABCD/p1764496800123456"

    def test_broken_span_is_counted_but_not_quoted(self, session: Session, w: dict) -> None:
        item: JournalItem = w["tue"].items[0]
        item.text = "원문과 다른 문장"
        session.commit()
        facts = collect(session, w["me"].id, WEEK)
        assert item.id in facts.recognized and item.id not in facts.all_items
        payment = by_title(facts, "결제 안정화")
        assert (payment.done_items, payment.unquotable_items, payment.period_days) == (2, 1, 2)

    def test_criteria_evidence_only_mine_in_period(self, session: Session, w: dict) -> None:
        mine_in = w["mon"].items[0]
        mine_out = w["before"].items[0]
        add_criterion(session, w["guide"], "1장 완성", CriterionStatus.DONE, [mine_in, mine_out])
        crit = by_title(collect(session, w["me"].id, WEEK), "온보딩 가이드").criteria[0]
        assert [e.item_id for e in crit.evidence] == [mine_in.id]
        assert (crit.status, crit.reported_by) == (CriterionStatus.DONE, "나")


def _excerpt(raw: str, quote: str) -> tuple[str, str]:
    start = raw.index(quote)
    lo, hi = excerpt_bounds(raw, start, start + len(quote))
    return raw[lo:start], raw[start + len(quote) : hi]


class TestExcerpt:
    def test_nested_list_shows_group_title(self) -> None:
        raw = "- 오늘 한 일\n  1. 로그인 개선\n     - 비밀번호 버그 수정\n- 잘된 점\n  1."
        assert _excerpt(raw, "비밀번호 버그 수정") == ("  1. 로그인 개선\n     - ", "")

    def test_sibling_line_is_not_context(self) -> None:
        raw = "  1. 로그인 개선\n     - 비밀번호 버그 수정\n  2. 버튼 정리"
        assert _excerpt(raw, "버튼 정리") == ("  2. ", "")

    def test_sentence_keeps_its_line(self) -> None:
        raw = "인사\n오늘은 A 작업, B 작업 했습니다.\n내일은 C"
        assert _excerpt(raw, "B 작업") == ("오늘은 A 작업, ", " 했습니다.")

    def test_long_line_is_cut(self) -> None:
        raw = "가" * 200 + "목표" + "나" * 200
        before, after = _excerpt(raw, "목표")
        assert (len(before), len(after)) == (80, 80)


@pytest.mark.parametrize(
    ("raw", "start", "end", "text", "ok"),
    [
        ("abc", 0, 2, "ab", True),
        ("abc", 1, 4, "bc", False),  # 범위 밖
        ("abc", 0, 2, "xx", False),  # 원문과 다름
        ("abc", -1, 2, "ab", False),
    ],
)
def test_span_ok(raw: str, start: int, end: int, text: str, ok: bool) -> None:
    assert span_ok(raw, start, end, text) is ok


@pytest.mark.parametrize(
    ("channel", "ts", "expected"),
    [
        ("C1234ABCD", "1.5", "https://x.slack.com/archives/C1234ABCD/p15"),
        ("SEED0001", "1.5", None),  # 시드 데이터
        (None, "1.5", None),
        ("C1234ABCD", "abc", None),
    ],
)
def test_slack_url(channel, ts, expected) -> None:
    assert slack_url("https://x.slack.com", channel, ts) == expected


class TestPeriods:
    def test_week_is_monday_to_sunday(self) -> None:
        p = week_of(date(2026, 12, 3))
        assert (p.start, p.end, p.kind) == (WEEK_START, WEEK_END, PeriodKind.WEEK)

    def test_parse(self, session: Session, w: dict) -> None:
        q = parse_evaluation(session, None, "2026-q4")
        assert q == quarter_period(w["q4"])
        h = parse_evaluation(session, None, "2026-H2")
        assert (h.start, h.end, h.kind) == (date(2026, 7, 1), date(2026, 12, 31), PeriodKind.HALF)
        assert parse_evaluation(session, None, "2026-H1") is None  # 1·2분기가 없다
        assert parse_evaluation(session, None, "2026-Q5") is None
        assert parse_evaluation(session, None, "nope") is None

    def test_contains(self) -> None:
        p = Period(PeriodKind.WEEK, WEEK_START, WEEK_END, "")
        assert p.contains(WEEK_END) and not p.contains(WEEK_END + timedelta(1))


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (1200, "명", "1,200명"),
        (0.85, "%", "0.85%"),
        (1.0 - 0.9, "%", "0.1%"),
        (3_000_000.0, "원", "3,000,000원"),
    ],
)
def test_fmt_num(value: float, unit: str, expected: str) -> None:
    assert fmt_num(value, unit) == expected


def test_fmt_delta() -> None:
    # 퍼센트 값의 차이는 퍼센트포인트(%p)
    assert (fmt_delta(10, "명"), fmt_delta(-0.15, "%"), fmt_delta(1e-9)) == (
        "+10명",
        "–0.15%p",
        "0",
    )
    assert fmt_delta(0, "%") == "0%p"


class TestCountsMatchMailbox:
    def test_item_linked_to_two_goals_is_counted_once(self, facts) -> None:
        # '결제 안내 문구 추가'는 두 목표의 근거에 모두 나오지만 합계에서는 1개
        assert sum(g.done_items for g in facts.goals) == facts.total_done_items + 1
        assert facts.multi_goal_items == 1

    def test_pending_counts_items_like_mailbox(self, session: Session, w: dict) -> None:
        # 후보 목표가 둘인 확인 대기 항목은 우체통에서 1건이다
        write(
            session,
            w["me"],
            date(2026, 12, 3),
            Part("결제 오류 안내 문서", ItemType.DONE, [(w["guide"], P), (w["payment"], P)]),
        )
        facts = collect(session, w["me"].id, WEEK)
        assert facts.pending_total == 2  # 수요일 1건 + 이 항목 1건 (연결은 3개)
        note = next(n for n in facts.pending_now if n.item_text == "결제 오류 안내 문서")
        assert note.goal_titles == ["온보딩 가이드", "결제 안정화"]

    def test_pending_outside_period_is_listed(self, session: Session, w: dict) -> None:
        write(session, w["me"], date(2026, 12, 9), done("다음 주 일", w["guide"], status=P))
        facts = collect(session, w["me"].id, WEEK)
        assert "다음 주 일" in {n.item_text for n in facts.pending_now}
        assert "다음 주 일" not in {n.item_text for n in facts.excluded}


class TestStalledPlans:
    def _plan(self, text: str, goal) -> Part:
        return Part(text, ItemType.PLAN, [(goal, LinkStatus.CONFIRMED)])

    def test_plan_repeated_without_done_is_stalled(self, session: Session, w: dict) -> None:
        for d in (WEEK_START, date(2026, 12, 2), date(2026, 12, 4)):
            write(session, w["me"], d, self._plan("신규 입사자 추가 인터뷰 할 예정", w["guide"]))
        facts = collect(session, w["me"].id, WEEK, now=datetime(2026, 12, 7, 9))
        sp = next(s for s in facts.stalled_plans if "인터뷰" in s.text)
        assert sp.times == 3
        assert sp.dates == [WEEK_START, date(2026, 12, 2), date(2026, 12, 4)]
        assert sp.goal_titles == ["온보딩 가이드"]
        cand = next(c for c in facts.priority_candidates() if "인터뷰" in c.text)
        assert cand.note == "계획 3번 · 수행 기록 없음"

    def test_plan_done_later_is_not_stalled(self, session: Session, w: dict) -> None:
        write(session, w["me"], WEEK_START, self._plan("가이드 3장 작성 예정", w["guide"]))
        write(session, w["me"], date(2026, 12, 3), done("가이드 3장 작성", w["guide"]))
        facts = collect(session, w["me"].id, WEEK, now=datetime(2026, 12, 7, 9))
        assert not [s for s in facts.stalled_plans if "3장" in s.text]

    def test_single_recent_plan_is_not_stalled_yet(self, session: Session, w: dict) -> None:
        write(session, w["me"], date(2026, 12, 4), self._plan("FAQ 검토", w["guide"]))
        facts = collect(session, w["me"].id, WEEK, now=datetime(2026, 12, 7, 9))
        assert not [s for s in facts.stalled_plans if s.text == "FAQ 검토"]


def _ev(item_id: int, raw: str, quote: str, journal_id: int = 1) -> Evidence:
    """한 줄짜리 원문에서 quote를 강조한 근거 (발췌 = 그 줄 전체)."""
    s = raw.index(quote)
    return Evidence(
        item_id=item_id,
        journal_id=journal_id,
        work_date=WEEK_START,
        item_type=ItemType.DONE,
        quote=quote,
        before=raw[:s],
        after=raw[s + len(quote) :],
        cut_before=False,
        cut_after=False,
        slack_url=None,
        start=s,
    )


class TestMergeQuotes:
    RAW = "오늘은 가이드 1장 초안 작성, 2장 수정 했습니다."

    def test_same_sentence_is_shown_once_with_two_marks(self) -> None:
        blocks = merge_quotes(
            [_ev(1, self.RAW, "가이드 1장 초안 작성"), _ev(2, self.RAW, "2장 수정")]
        )
        assert len(blocks) == 1
        b = blocks[0]
        assert b.item_ids == (1, 2)
        assert "".join(t for t, _ in b.segments) == self.RAW
        assert [t for t, marked in b.segments if marked] == ["가이드 1장 초안 작성", "2장 수정"]

    def test_other_journal_or_line_stays_separate(self) -> None:
        a = _ev(1, self.RAW, "2장 수정")
        other = _ev(2, self.RAW, "2장 수정", journal_id=2)
        assert len(merge_quotes([a, other])) == 2
