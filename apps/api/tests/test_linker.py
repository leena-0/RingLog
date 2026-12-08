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
    GoalAlias,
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
from app.services import done_extraction
from app.services.linker import (
    candidate_goals,
    process_journal,
    process_pending,
    remember_alias,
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


class WordEmbedder:
    """'결제'·'가이드'·'회의'가 들어 있으면 그 축이 1인 벡터. 뜻이 다르면 직교한다."""

    model = "word"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(w in t) for w in ("결제", "가이드", "회의")] + [0.01] for t in texts]


class ScriptedLLMFromSystem:
    """시스템 프롬프트를 기록하고 아무 목표도 고르지 않는다."""

    def __init__(self) -> None:
        self.systems: list[str] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        self.systems.append(system)
        return {"items": []}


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


# '오늘 한 일' 섹션이 없는 일지 → 목표에 연결하지 않는다.
FREE = (
    "오늘은 결제 오류 고객 안내 문구를 가이드에 추가, 팀 주간 회의 참석, "
    "결제 화면 사용법 문서화 했습니다. 리뷰가 빨리 와서 바로 반영함. "
    "내일은 재시도 로직 스테이징 배포 할 예정."
)

# 정해진 형식 → LLM이 '오늘 한 일'의 업무와 상위 프로젝트를 뽑고, 상위 이름으로 목표를 정한다.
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


def done(*rows: tuple[str | None, str]) -> dict:
    """LLM 추출 응답: (parent_text, text)"""
    return {"items": [{"parent_text": p, "text": t, "type": "done"} for p, t in rows]}


RAW_DONE = done(
    ("온보딩 가이드 리뉴얼", "3장 초안 작성"),
    ("온보딩 가이드 리뉴얼", "결제 오류 고객 안내 문구를 가이드에 추가"),
    ("결제", "재시도 횟수 설정값으로 분리"),
    (None, "팀 주간 회의 참석"),
)
GROUPED = "- 오늘 한 일\n  1. 온보딩 가이드 리뉴얼\n     - 가이드 수정"
GROUPED_DONE = done(("온보딩 가이드 리뉴얼", "가이드 수정"))


def test_candidates_are_my_current_goals(session: Session, world: dict) -> None:
    j = journal(session, world["me"], "x")
    ids = {c.goal.id for c in candidate_goals(session, j)}
    assert ids == {world["guide"].id, world["payment"].id}


def test_journal_without_done_section_is_not_linked(session: Session, world: dict) -> None:
    j = journal(session, world["me"], FREE)
    assert process_journal(session, j, FakeLLM(LLMError("부르면 안 됨")))
    assert j.items == [] and j.processed_at is not None


def test_structured_journal(session: Session, world: dict) -> None:
    guide = world["guide"].id
    llm = FakeLLM(RAW_DONE)
    j = journal(session, world["me"], RAW)
    assert process_journal(session, j, llm)

    ((user_prompt, schema),) = llm.calls
    assert schema is done_extraction.SCHEMA
    assert "3장 초안 작성" in user_prompt
    assert "10초" not in user_prompt  # [문제]·[해결]은 가려서 보낸다
    assert [(i.text, i.item_type) for i in j.items] == [
        ("3장 초안 작성", ItemType.DONE),
        ("결제 오류 고객 안내 문구를 가이드에 추가", ItemType.DONE),
        ("재시도 횟수 설정값으로 분리", ItemType.DONE),
        ("팀 주간 회의 참석", ItemType.DONE),
        ("리뷰가 빨리 와서 바로 반영함", ItemType.OTHER),
        ("PG 테스트 서버 타임아웃", ItemType.BLOCKER),
        ("타임아웃을 10초로 늘림", ItemType.RESOLUTION),
        ("재시도 로직 스테이징 배포", ItemType.PLAN),
    ]  # 상위 프로젝트(온보딩 가이드 리뉴얼, 결제)는 항목이 아니다.
    assert links(j) == [
        ("3장 초안 작성", guide, LinkStatus.CONFIRMED),
        ("결제 오류 고객 안내 문구를 가이드에 추가", guide, LinkStatus.CONFIRMED),
    ]  # '결제'는 목표 이름으로 정할 수 없고, 상위 없는 작업과 계획·어려움·소감은 연결 안 함
    for i in j.items:
        assert j.raw_text[i.start_offset : i.end_offset] == i.text
    assert session.scalar(select(Resolution.id)) is not None


def test_unmatched_parent_is_suggested_to_mailbox(session: Session, world: dict) -> None:
    """'결제'처럼 목표 이름으로 못 정한 업무는 비슷한 목표를 우체통 후보로 올린다."""
    j = journal(session, world["me"], RAW)
    process_journal(session, j, FakeLLM(RAW_DONE), embedder=WordEmbedder())
    by_text = {i.text: i for i in j.items}
    assert [(k.goal_id, k.status) for k in by_text["재시도 횟수 설정값으로 분리"].links] == [
        (world["payment"].id, LinkStatus.PENDING)
    ]
    assert by_text["팀 주간 회의 참석"].links == []  # 비슷한 목표가 없는 일반 업무
    assert by_text["재시도 횟수 설정값으로 분리"].parent_text == "결제"
    assert by_text["3장 초안 작성"].parent_text == "온보딩 가이드 리뉴얼"
    assert by_text["팀 주간 회의 참석"].parent_text is None


def test_alias_from_mailbox_confirms_next_time(session: Session, world: dict) -> None:
    remember_alias(session, world["me"].id, "결제", world["payment"].id)
    session.commit()
    j = journal(session, world["me"], RAW)
    process_journal(session, j, FakeLLM(RAW_DONE))
    assert ("재시도 횟수 설정값으로 분리", world["payment"].id, LinkStatus.CONFIRMED) in links(j)

    # 같은 이름으로 다시 고르면 새 답으로 바뀐다
    remember_alias(session, world["me"].id, " 결제! ", world["guide"].id)
    session.commit()
    assert session.scalar(select(GoalAlias.goal_id)) == world["guide"].id


def test_structured_journal_uses_prompt_file(session: Session, world: dict) -> None:
    llm = ScriptedLLMFromSystem()
    process_journal(session, journal(session, world["me"], RAW), llm)
    assert llm.systems == [load_prompt("link_goals").system]


def test_llm_output_outside_done_section_is_dropped(session: Session, world: dict) -> None:
    llm = FakeLLM(
        done(
            ("결제 모듈 안정화", "환불 API 멱등성 키 추가"),
            ("결제 모듈 안정화", "배포"),  # 내일 계획에 있는 말
            ("결제 모듈 안정화", "환불 API를 고침"),  # 원문에 없음
        )
    )
    raw = (
        "- 오늘 한 일\n  1. 결제 모듈 안정화\n     - 환불 API 멱등성 키 추가\n- 내일 계획\n  - 배포"
    )
    j = journal(session, world["me"], raw)
    process_journal(session, j, llm)
    assert links(j) == [("환불 API 멱등성 키 추가", world["payment"].id, LinkStatus.CONFIRMED)]
    assert [(i.text, i.item_type) for i in j.items][-1] == ("배포", ItemType.PLAN)


def test_empty_done_section_skips_llm(session: Session, world: dict) -> None:
    j = journal(session, world["me"], "- 오늘 한 일\n- 내일 계획\n  - 배포")
    assert process_journal(session, j, FakeLLM(LLMError("부르면 안 됨")))
    assert [(i.text, i.item_type) for i in j.items] == [("배포", ItemType.PLAN)]


def test_llm_failure_leaves_journal_pending(session: Session, world: dict) -> None:
    j = journal(session, world["me"], GROUPED)
    assert process_pending(session, FakeLLM(LLMError("down"))) == (0, 1)
    assert j.processed_at is None and j.items == []

    llm = FakeLLM(GROUPED_DONE)
    assert process_pending(session, llm) == (1, 0)
    assert process_pending(session, llm) == (0, 0)
    assert links(j) == [("가이드 수정", world["guide"].id, LinkStatus.CONFIRMED)]


def test_reprocess_replaces_items(session: Session, world: dict) -> None:
    j = journal(session, world["me"], GROUPED)
    llm = FakeLLM(GROUPED_DONE)
    process_journal(session, j, llm)
    process_journal(session, j, llm, force=True)
    assert [i.seq for i in j.items] == [0]


def test_work_days_exclude_plan(session: Session, world: dict) -> None:
    process_journal(session, journal(session, world["me"], RAW), FakeLLM(RAW_DONE))
    rows = session.execute(work_days_query()).all()
    assert rows == [(world["guide"].id, world["me"].id, DAY)]


class TestSlackHook:
    def test_saved_message_is_linked(self, engine, world, monkeypatch) -> None:
        monkeypatch.setattr("app.core.config.settings.slack_journal_channel_id", "C1")
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with factory() as s:
            s.get(User, world["me"].id).slack_user_id = "U1"
            s.commit()
        llm = FakeLLM(GROUPED_DONE)
        event = {"channel": "C1", "user": "U1", "text": GROUPED, "ts": "1796374800.0001"}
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
        event = {"channel": "C1", "user": "U1", "text": GROUPED, "ts": "1796374800.0001"}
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
    llm = FakeLLM(done(("온보딩 가이드 리뉴얼", "가이드 수정"), (None, "없는 말")))
    process_journal(session, journal(session, world["me"], GROUPED), llm)
    lf.flush()

    (span,) = [s for s in exporter.get_finished_spans() if s.name == "link-journal"]
    attrs = span.attributes
    assert attrs["langfuse.observation.level"] == "WARNING"
    output = json.loads(attrs["langfuse.observation.output"])
    assert output == [
        {"text": "가이드 수정", "type": "done", "links": ["온보딩 가이드 리뉴얼 1.0 confirmed"]}
    ]
    rejected = json.loads(attrs["langfuse.observation.metadata.rejected"])
    assert [r["reason"] for r in rejected] == ["원문에 없거나 중복된 업무"]
    mapping = json.loads(attrs["langfuse.observation.metadata.mapping"])
    assert mapping == [
        {"task": "가이드 수정", "parent": "온보딩 가이드 리뉴얼",
         "goals": ["온보딩 가이드 리뉴얼 1.0 exact"]}
    ]  # fmt: skip
