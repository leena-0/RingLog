import json
from datetime import date, datetime
from typing import Any

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Goal,
    GoalLink,
    GoalMember,
    GoalStatus,
    ItemType,
    Journal,
    LinkStatus,
    Quarter,
    User,
)
from app.services.linker import (
    SCHEMA,
    candidate_goals,
    locate,
    process_journal,
    process_pending,
)
from app.services.llm import LLMError
from app.services.workdays import work_days_query
from app.slack.bot import handle_event, make_linker
from tests.factories import kpi_links, member

DAY = date(2026, 12, 4)


class FakeLLM:
    def __init__(self, response: dict[str, Any] | Exception) -> None:
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        self.calls.append((user, schema))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.fixture
def world(session: Session) -> dict:
    me, other = member("나"), member("남")
    q4 = Quarter(year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    q3 = Quarter(year=2026, quarter=3, start_date=date(2026, 7, 1), end_date=date(2026, 9, 30))
    session.add_all([me, other, q4, q3])
    session.flush()

    def goal(title: str, quarter: Quarter, members: list[User], **kw) -> Goal:
        g = Goal(
            quarter_id=quarter.id,
            title=title,
            created_by_id=members[0].id,
            is_shared=len(members) > 1,
            members=[GoalMember(user_id=u.id) for u in members],
            kpi_links=kpi_links(session, quarter),
            **kw,
        )
        session.add(g)
        session.flush()
        return g

    w = {
        "me": me,
        "guide": goal("온보딩 가이드 리뉴얼", q4, [me]),
        "payment": goal("결제 모듈 안정화", q4, [me, other]),
        "others": goal("고객 문의 자동 분류", q4, [other]),  # 내가 참여하지 않은 목표
        "past": goal("사내 위키 개편", q3, [me]),  # 지난 분기
        "done_early": goal(
            "조기 완료 목표",
            q4,
            [me],
            status=GoalStatus.COMPLETED,
            completed_at=datetime(2026, 11, 1),
        ),
    }
    session.commit()
    return w


def journal(session: Session, user: User, raw: str) -> Journal:
    j = Journal(user_id=user.id, raw_text=raw, work_date=DAY)
    session.add(j)
    session.commit()
    return j


def links(j: Journal) -> list[tuple[str, int, LinkStatus]]:
    return [(i.text, link.goal_id, link.status) for i in j.items for link in i.links]


RAW = """\
- 오늘 한 일
  1. 결제 오류 고객 안내 문구를 가이드에 추가
  2. 팀 주간 회의 참석
  3. 결제 화면 사용법 문서화
- 잘된 점
  1. 리뷰가 빨리 와서 바로 반영함
- 내일 계획
  1. 재시도 로직 스테이징 배포"""


def item(quote: str, type_: str, *goals: tuple[int, Any]) -> dict:
    return {
        "quote": quote,
        "type": type_,
        "goals": [{"goal_id": g, "confidence": c} for g, c in goals],
    }


def test_candidates_are_my_current_goals(session: Session, world: dict) -> None:
    j = journal(session, world["me"], "x")
    ids = {c.goal.id for c in candidate_goals(session, j)}
    assert ids == {world["guide"].id, world["payment"].id}


def test_links_and_validation(session: Session, world: dict) -> None:
    guide, payment, others = world["guide"].id, world["payment"].id, world["others"].id
    llm = FakeLLM(
        {
            "items": [
                # 개인·공동 목표 둘 다 해당 → 둘 다 확정. 목록 기호가 붙어 와도 찾는다.
                item("1. 결제 오류 고객 안내 문구를 가이드에 추가", "done",
                     (guide, 0.9), (payment, 0.85)),
                # 권한 없는 목표, 없는 목표, 낮은 확신도 → 연결 없음
                item("팀 주간 회의 참석", "done", (others, 0.99), (999, 0.99), (guide, 0.3)),
                # 애매함 → 우체통
                item("결제 화면 사용법 문서화", "done", (guide, 0.6), (payment, 0.55)),
                # 기타 항목은 추천이 와도 연결하지 않는다.
                item("리뷰가 빨리 와서 바로 반영함", "other", (guide, 0.9)),
                item("재시도 로직 스테이징 배포", "plan", (payment, 0.95)),
                item("결제 모듈 리팩터링", "done", (payment, 0.9)),  # 원문에 없음
                item("x", "unknown"),  # 원문에 없음
            ]
        }
    )  # fmt: skip
    j = journal(session, world["me"], RAW)
    assert process_journal(session, j, llm)

    user_prompt, schema = llm.calls[0]
    assert schema is SCHEMA
    assert "고객 문의 자동 분류" not in user_prompt  # 후보만 LLM에 보낸다.
    assert [(i.text, i.item_type) for i in j.items] == [
        ("결제 오류 고객 안내 문구를 가이드에 추가", ItemType.DONE),
        ("팀 주간 회의 참석", ItemType.DONE),
        ("결제 화면 사용법 문서화", ItemType.DONE),
        ("리뷰가 빨리 와서 바로 반영함", ItemType.OTHER),
        ("재시도 로직 스테이징 배포", ItemType.PLAN),
    ]
    assert links(j) == [
        ("결제 오류 고객 안내 문구를 가이드에 추가", guide, LinkStatus.CONFIRMED),
        ("결제 오류 고객 안내 문구를 가이드에 추가", payment, LinkStatus.CONFIRMED),
        ("결제 화면 사용법 문서화", guide, LinkStatus.PENDING),
        ("결제 화면 사용법 문서화", payment, LinkStatus.PENDING),
        ("재시도 로직 스테이징 배포", payment, LinkStatus.CONFIRMED),
    ]
    for i in j.items:
        assert j.raw_text[i.start_offset : i.end_offset] == i.text
    assert j.processed_at is not None
    assert not process_journal(session, j, llm)  # 이미 처리함
    assert len(llm.calls) == 1


def test_quotes_must_match_raw_text(session: Session, world: dict) -> None:
    guide = world["guide"].id
    raw = "오늘은 가이드 2장 수정, 가이드 2장 수정 했습니다. 내일은 3장 리뷰 요청 할 예정입니다."
    llm = FakeLLM(
        {
            "items": [
                item("가이드 2장 수정", "done", (guide, 0.9)),
                item("가이드 2장 수정", "done"),  # 같은 문장 두 번째
                item("가이드 2장을 수정함", "done", (guide, 0.9)),  # 원문과 다름
                item("3장 리뷰 요청.", "plan", (guide, "high")),  # 잘못된 확신도
                item("", "done"),
            ]
        }
    )
    j = journal(session, world["me"], raw)
    process_journal(session, j, llm)

    assert [(i.text, i.start_offset, i.item_type) for i in j.items] == [
        ("가이드 2장 수정", 4, ItemType.DONE),
        ("가이드 2장 수정", 15, ItemType.DONE),
        ("3장 리뷰 요청", raw.index("3장"), ItemType.PLAN),
    ]
    assert links(j) == [("가이드 2장 수정", guide, LinkStatus.CONFIRMED)]


def test_locate() -> None:
    assert locate("a, a", " a. ", []) == (0, 1)
    assert locate("a, a", "a", [(0, 1)]) == (3, 4)
    assert locate("a, a", "a", [(0, 1), (3, 4)]) is None
    assert locate("abc", "x", []) is None
    assert locate("- 2장 수정", "- 2장 수정", []) == (2, 7)
    assert locate("1. 2장 수정", "1. 2장 수정", []) == (3, 8)


def test_llm_failure_leaves_journal_pending(session: Session, world: dict) -> None:
    j = journal(session, world["me"], "오늘은 가이드 수정 했습니다.")
    assert process_pending(session, FakeLLM(LLMError("down"))) == (0, 1)
    assert j.processed_at is None and j.items == []

    llm = FakeLLM({"items": [item("가이드 수정", "done")]})
    assert process_pending(session, llm) == (1, 0)
    assert process_pending(session, llm) == (0, 0)


def test_reprocess_replaces_items(session: Session, world: dict) -> None:
    j = journal(session, world["me"], "오늘은 가이드 수정 했습니다.")
    llm = FakeLLM({"items": [item("가이드 수정", "done")]})
    process_journal(session, j, llm)
    process_journal(session, j, llm, force=True)
    assert [i.seq for i in j.items] == [0]


def test_work_days_exclude_plan_and_pending(session: Session, world: dict) -> None:
    guide, payment = world["guide"].id, world["payment"].id
    llm = FakeLLM(
        {
            "items": [
                item("결제 오류 고객 안내 문구를 가이드에 추가", "done", (guide, 0.9)),
                item("결제 화면 사용법 문서화", "done", (payment, 0.6)),  # PENDING
                item("재시도 로직 스테이징 배포", "plan", (payment, 0.9)),  # 계획
            ]
        }
    )
    process_journal(session, journal(session, world["me"], RAW), llm)
    rows = session.execute(work_days_query()).all()
    assert rows == [(guide, world["me"].id, DAY)]


class TestSlackHook:
    def test_saved_message_is_linked(self, engine, world, monkeypatch) -> None:
        monkeypatch.setattr("app.core.config.settings.slack_journal_channel_id", "C1")
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with factory() as s:
            s.get(User, world["me"].id).slack_user_id = "U1"
            s.commit()
        llm = FakeLLM({"items": [item("가이드 수정", "done")]})
        event = {"channel": "C1", "user": "U1", "text": "가이드 수정", "ts": "1796374800.0001"}
        handle_event(event, client=None, session_factory=factory, link=make_linker(llm))
        with factory() as s:
            j = s.scalar(select(Journal))
            assert j.processed_at is not None and [i.text for i in j.items] == ["가이드 수정"]

    def test_llm_failure_does_not_lose_journal(self, engine, world, monkeypatch) -> None:
        monkeypatch.setattr("app.core.config.settings.slack_journal_channel_id", "C1")
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with factory() as s:
            s.get(User, world["me"].id).slack_user_id = "U1"
            s.commit()
        event = {"channel": "C1", "user": "U1", "text": "가이드 수정", "ts": "1796374800.0001"}
        handle_event(event, None, factory, link=make_linker(FakeLLM(LLMError("down"))))
        with factory() as s:
            j = s.scalar(select(Journal))
            assert j is not None and j.processed_at is None
            assert s.scalar(select(GoalLink.id)) is None


def test_trace_records_items_and_rejections(session: Session, world: dict, monkeypatch) -> None:
    exporter = InMemorySpanExporter()
    lf = Langfuse(
        public_key="pk-test", secret_key="sk-test", base_url="http://127.0.0.1:9",
        span_exporter=exporter,
    )  # fmt: skip
    monkeypatch.setattr("app.services.linker.langfuse", lambda: lf)
    guide = world["guide"].id
    llm = FakeLLM(
        {"items": [item("가이드 수정", "done", (guide, 0.9), (999, 0.9)), item("없는 말", "done")]}
    )
    process_journal(session, journal(session, world["me"], "오늘은 가이드 수정 했습니다."), llm)
    lf.flush()

    (span,) = [s for s in exporter.get_finished_spans() if s.name == "link-journal"]
    attrs = span.attributes
    assert attrs["langfuse.observation.level"] == "WARNING"
    output = json.loads(attrs["langfuse.observation.output"])
    assert output == [
        {"text": "가이드 수정", "type": "done", "links": ["온보딩 가이드 리뉴얼 0.9 confirmed"]}
    ]
    rejected = json.loads(attrs["langfuse.observation.metadata.rejected"])
    assert [r["reason"] for r in rejected] == ["후보가 아닌 목표", "원문에 없거나 중복된 인용문"]
