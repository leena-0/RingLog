import json
from datetime import date, datetime
from typing import Any

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models import (
    Goal,
    GoalLink,
    GoalMember,
    GoalStatus,
    ItemType,
    Journal,
    LinkStatus,
    Quarter,
    Resolution,
    User,
)
from app.services import goal_mapping
from app.services.linker import (
    SCHEMA,
    candidate_goals,
    locate,
    process_journal,
    process_pending,
)
from app.services.llm import LLMError
from app.services.prompts import load_prompt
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


class ScriptedLLMFromSystem:
    """시스템 프롬프트를 기록하고 아무 목표도 고르지 않는다."""

    def __init__(self) -> None:
        self.systems: list[str] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        self.systems.append(system)
        return {"matches": []}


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


# 섹션 제목이 없는 일지 → LLM이 항목을 뽑는다.
FREE = (
    "오늘은 결제 오류 고객 안내 문구를 가이드에 추가, 팀 주간 회의 참석, "
    "결제 화면 사용법 문서화 했습니다. 리뷰가 빨리 와서 바로 반영함. "
    "내일은 재시도 로직 스테이징 배포 할 예정."
)

# 정해진 형식 → 규칙으로 읽고, 묶음 제목이 목표 이름이 아닌 것만 LLM에 묻는다.
RAW = """\
- 오늘 한 일
  1. 온보딩 가이드 리뉴얼
     - 3장 초안 작성
     - 결제 오류 고객 안내 문구를 가이드에 추가
  2. 결제
     - 재시도 횟수 설정값으로 분리
  3. 팀 주간 회의 참석
- 잘된 점
  1. 리뷰가 빨리 와서 바로 반영함
- 어려웠던 점 · 해결
  1. [문제] PG 테스트 서버 타임아웃
     [해결] 타임아웃을 10초로 늘림
- 내일 계획
  1. 재시도 로직 스테이징 배포"""


def matches(*rows: tuple[str, int, float]) -> dict:
    return {"matches": [{"id": i, "goal_id": g, "confidence": c} for i, g, c in rows]}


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


def test_free_form_links_and_validation(session: Session, world: dict) -> None:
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
                # 수행 항목이 아니면 추천이 와도 연결하지 않는다. (목표에는 한 일만)
                item("리뷰가 빨리 와서 바로 반영함", "other", (guide, 0.9)),
                item("재시도 로직 스테이징 배포", "plan", (payment, 0.95)),
                item("결제 모듈 리팩터링", "done", (payment, 0.9)),  # 원문에 없음
                item("x", "unknown"),  # 원문에 없음
            ]
        }
    )  # fmt: skip
    j = journal(session, world["me"], FREE)
    assert process_journal(session, j, llm)

    user_prompt, schema = llm.calls[0]
    assert schema is SCHEMA
    assert "고객 문의 자동 분류" not in user_prompt  # 후보만 LLM에 보낸다.
    assert FREE in user_prompt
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
    ]
    for i in j.items:
        assert j.raw_text[i.start_offset : i.end_offset] == i.text
    assert j.processed_at is not None
    assert not process_journal(session, j, llm)  # 이미 처리함
    assert len(llm.calls) == 1


def test_structured_journal(session: Session, world: dict) -> None:
    guide, payment = world["guide"].id, world["payment"].id
    llm = FakeLLM(matches(("g2", payment, 0.85), ("t1", 0, 0.9)))
    j = journal(session, world["me"], RAW)
    assert process_journal(session, j, llm)

    # 묶음 제목이 목표 이름과 같은 1번은 묻지 않고, '결제'와 묶음 없는 작업만 묻는다.
    ((user_prompt, schema),) = llm.calls
    assert schema is goal_mapping.SCHEMA
    assert "id=g2 | 묶음 제목: 결제 | 하위 작업: 재시도 횟수 설정값으로 분리" in user_prompt
    assert "id=t1 | 작업: 팀 주간 회의 참석" in user_prompt
    assert "id=g1" not in user_prompt and "고객 문의 자동 분류" not in user_prompt
    assert [(i.text, i.item_type) for i in j.items] == [
        ("3장 초안 작성", ItemType.DONE),
        ("결제 오류 고객 안내 문구를 가이드에 추가", ItemType.DONE),
        ("재시도 횟수 설정값으로 분리", ItemType.DONE),
        ("팀 주간 회의 참석", ItemType.DONE),
        ("리뷰가 빨리 와서 바로 반영함", ItemType.OTHER),
        ("PG 테스트 서버 타임아웃", ItemType.BLOCKER),
        ("타임아웃을 10초로 늘림", ItemType.RESOLUTION),
        ("재시도 로직 스테이징 배포", ItemType.PLAN),
    ]  # 묶음 제목(온보딩 가이드 리뉴얼, 결제)은 항목이 아니다.
    assert links(j) == [
        ("3장 초안 작성", guide, LinkStatus.CONFIRMED),
        ("결제 오류 고객 안내 문구를 가이드에 추가", guide, LinkStatus.CONFIRMED),
        ("재시도 횟수 설정값으로 분리", payment, LinkStatus.CONFIRMED),
    ]  # 계획·어려움·소감은 연결하지 않는다.
    for i in j.items:
        assert j.raw_text[i.start_offset : i.end_offset] == i.text
    assert session.scalar(select(Resolution.id)) is not None


def test_structured_journal_uses_prompt_file(session: Session, world: dict, monkeypatch) -> None:
    monkeypatch.setattr(settings, "link_goals_prompt", "v1")
    llm = ScriptedLLMFromSystem()
    process_journal(session, journal(session, world["me"], RAW), llm)
    assert llm.systems == [load_prompt("link_goals", "v1").system]


def test_exact_titles_skip_llm(session: Session, world: dict) -> None:
    raw = (
        "- 오늘 한 일\n  1. 결제 모듈 안정화\n     - 환불 API 멱등성 키 추가\n- 내일 계획\n  - 배포"
    )
    j = journal(session, world["me"], raw)
    assert process_journal(session, j, FakeLLM(LLMError("부르면 안 됨")))
    assert links(j) == [("환불 API 멱등성 키 추가", world["payment"].id, LinkStatus.CONFIRMED)]


def test_ambiguous_group_goes_to_mailbox(session: Session, world: dict) -> None:
    raw = "- 오늘 한 일\n  1. 문서 작업\n     - FAQ 초안\n     - 목차 정리"
    llm = FakeLLM(matches(("g1", world["guide"].id, 0.6)))
    j = journal(session, world["me"], raw)
    process_journal(session, j, llm)
    assert links(j) == [
        ("FAQ 초안", world["guide"].id, LinkStatus.PENDING),
        ("목차 정리", world["guide"].id, LinkStatus.PENDING),
    ]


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
    llm = FakeLLM(matches(("g2", payment, 0.6), ("t1", 0, 0.9)))  # '결제' 묶음은 우체통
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
