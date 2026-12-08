"""[문제]·[해결] 한 쌍(Resolution)을 리포트에 반영한다. 작업일·성과 기준은 그대로다."""

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.models import ItemType, LinkStatus
from app.reports.facts import collect
from app.reports.narrative import Narrative, build_input, validate_evaluation, validate_weekly
from app.reports.periods import quarter_period, week_of
from app.reports.render import fallback_agenda, render_html
from tests.report_helpers import WEEK_START, Part, build_world, done, solve, write


def blocker(text: str, *goals) -> Part:
    return Part(text, ItemType.BLOCKER, [(g, LinkStatus.CONFIRMED) for g in goals])


def solution(text: str) -> Part:
    return Part(text, ItemType.RESOLUTION)


@pytest.fixture
def w(session: Session) -> dict:
    w = build_world(session)
    me, mate, payment = w["me"], w["mate"], w["payment"]
    w["mon"] = write(
        session,
        me,
        WEEK_START,
        done("재시도 로직 수정", payment),
        blocker("업로드가 30초 넘으면 타임아웃", payment),
        solution("5MB 청크로 나눠 올리고 타임아웃을 60초로 늘림"),
        blocker("GA 이벤트가 앱과 웹에서 중복 집계"),
    )
    solve(session, w["mon"], 1, 2)
    # 동료의 해결 경험은 내 리포트에 들어가지 않는다
    w["mate_j"] = write(
        session, mate, WEEK_START, blocker("동료의 막힌 점"), solution("동료의 해결 방법")
    )
    solve(session, w["mate_j"], 0, 1)
    return w


@pytest.fixture
def weekly(session: Session, w: dict):
    return collect(session, w["me"].id, week_of(WEEK_START))


@pytest.fixture
def quarter(session: Session, w: dict):
    return collect(session, w["me"].id, quarter_period(w["q4"]))


def text_of(html: str) -> str:
    import re

    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


class TestFacts:
    def test_pairs_and_status(self, weekly) -> None:
        got = [
            (b.evidence.quote, b.solution.quote if b.solution else None) for b in weekly.blockers
        ]
        assert got == [
            ("업로드가 30초 넘으면 타임아웃", "5MB 청크로 나눠 올리고 타임아웃을 60초로 늘림"),
            ("GA 이벤트가 앱과 웹에서 중복 집계", None),
        ]
        assert [b.resolved for b in weekly.blockers] == [True, False]
        assert weekly.blockers[0].goal_titles == ["결제 안정화"]

    def test_not_counted_as_work(self, weekly, w: dict) -> None:
        """막힌 점·해결 기록은 작업일·성과에 들어가지 않는다."""
        assert weekly.total_done_items == 1
        assert weekly.total_period_days == 1
        assert set(weekly.recognized) == {w["mon"].items[0].id}

    def test_only_my_pairs(self, session: Session, w: dict) -> None:
        mate = collect(session, w["mate"].id, week_of(WEEK_START))
        assert [b.evidence.quote for b in mate.blockers] == ["동료의 막힌 점"]
        mine = collect(session, w["me"].id, week_of(WEEK_START))
        assert "동료" not in " ".join(b.evidence.quote for b in mine.blockers)
        assert "동료" not in build_input(mine)

    def test_outside_period(self, session: Session, w: dict) -> None:
        later = collect(session, w["me"].id, week_of(date(2026, 12, 7)))
        assert later.blockers == []


class TestWeekly:
    def test_blocker_section(self, weekly) -> None:
        text = text_of(render_html(weekly, Narrative(error="down")))
        assert "막힌 점 → 해결 조치 → 현재 상태" in text
        i = text.index("업로드가 30초 넘으면 타임아웃")
        assert "5MB 청크로 나눠 올리고" in text[i:]
        assert "현재 상태 해결" in text
        j = text.index("GA 이벤트가 앱과 웹에서 중복 집계")
        assert "아직 해결 기록이 없습니다." in text[j:]
        assert "현재 상태 미해결" in text[j:]

    def test_agenda_fallback_only_unresolved(self, weekly) -> None:
        topics = [(t.label, t.text) for t in fallback_agenda(weekly)]
        assert ("미해결 막힌 점", "GA 이벤트가 앱과 웹에서 중복 집계") in topics
        assert all("업로드가 30초" not in t for _, t in topics)

    def test_llm_input_marks_status(self, weekly) -> None:
        prompt = build_input(weekly)
        assert "막힌 점 (해결 기록 있음) | 업로드가 30초 넘으면 타임아웃" in prompt
        assert "막힌 점 (해결 기록 없음 = 미해결) | GA 이벤트" in prompt
        assert "해결 기록 | 5MB 청크로" in prompt

    def test_highlight_cannot_claim_solving(self, weekly, w: dict) -> None:
        done_item = w["mon"].items[0].id
        n = validate_weekly(
            weekly,
            {"highlights": [
                {"did": "GA 중복 집계 문제를 해결했습니다.", "item_ids": [done_item]},
                {"did": "재시도 로직을 고쳤습니다.", "item_ids": [done_item]},
            ]},
        )  # fmt: skip
        assert [c.text for c in n.highlights] == ["재시도 로직을 고쳤습니다."]

    def test_resolution_items_are_not_highlight_evidence(self, weekly, w: dict) -> None:
        sol = w["mon"].items[2].id
        n = validate_weekly(
            weekly, {"highlights": [{"did": "청크로 나눴습니다.", "item_ids": [sol]}]}
        )
        assert n.highlights == []


class TestEvaluation:
    def test_section(self, quarter) -> None:
        text = text_of(render_html(quarter, Narrative(error="down")))
        assert "1건 해결한 문제 (성과 집계 밖)" in text
        s = text[text.index("기간 중 해결한 문제") :]
        assert "업로드가 30초 넘으면 타임아웃" in s and "5MB 청크로 나눠 올리고" in s
        assert "미해결로 남은 막힌 점 · 성과로 세지 않음" in s
        assert "GA 이벤트가 앱과 웹에서 중복 집계" in s[s.index("미해결로 남은") :]

    def test_private_resolution_is_marked(self, session: Session, w: dict) -> None:
        j = write(session, w["me"], date(2026, 12, 1), Part("막힘", ItemType.BLOCKER),
                  solution("이렇게 풀었음"))  # fmt: skip
        solve(session, j, 0, 1, shared=False)
        facts = collect(session, w["me"].id, quarter_period(w["q4"]))
        text = text_of(render_html(facts, Narrative(error="down")))
        assert "비공개 (막힌 일 도우미에 공유하지 않음)" in text

    def test_review_may_cite_resolution_to_say_solved(self, quarter, w: dict) -> None:
        sol = w["mon"].items[2].id
        unsolved = w["mon"].items[3].id
        n = validate_evaluation(
            quarter,
            {"review": [
                {"aspect": "강점", "text": "업로드 타임아웃 문제를 청크 업로드로 해결했습니다.",
                 "item_ids": [sol]},
                {"aspect": "강점", "text": "GA 중복 집계 문제를 해결했습니다.",
                 "item_ids": [unsolved]},  # 미해결 막힌 점은 근거로 고를 수 없다
                {"aspect": "기여", "text": "결제 실패 원인을 해결했습니다.",
                 "item_ids": [w["mon"].items[0].id]},  # 수행 항목에 '해결'이 없다
            ]},
        )  # fmt: skip
        assert [(c.label, c.text) for c in n.review] == [
            ("강점", "업로드 타임아웃 문제를 청크 업로드로 해결했습니다.")
        ]
        reasons = {d["reason"] for d in n.dropped}
        assert {"고를 수 없는 항목 ID", "근거 항목 없음"} <= reasons
        assert [r.removed for r in n.repairs] == [["결제 실패 원인을 해결했습니다."]]
