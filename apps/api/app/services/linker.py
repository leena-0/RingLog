"""일지 항목 분류·목표 연결.

목표에는 '오늘 한 일'의 수행 항목만 연결한다. 계획·어려움·소감은 항목으로만 남긴다.

0. '어려웠던 점 · 해결'의 [문제]·[해결] 쌍은 규칙으로 먼저 읽어 어려움·해결 항목과
   해결 경험(Resolution)으로 남긴다. (app/services/resolutions.py) 이후 단계에서는 그 구간을 가린다.
1. 정해진 형식(app/services/journal_structure.py): '오늘 한 일' 섹션이 있으면 규칙으로 읽는다.
   번호 붙은 묶음 제목(1., 2.)이 목표 이름이고 그 아래 줄이 작업이다. 묶음 제목이 목표 이름과
   같으면 LLM 없이 연결하고, 못 정한 묶음과 묶음 없는 작업만 LLM에 한 번 묻는다.
   (app/services/goal_mapping.py, 프롬프트 app/prompts/link_goals/<버전>.md)
2. 형식 없는 일지: LLM이 원문을 인용해 항목·유형·목표를 함께 뽑는다.
   (프롬프트 app/prompts/link_journal/<버전>.md) 서버가 인용문이 원문에 있는지 검증한다.
3. 후보 목표(존재 + 사용자가 참여자 + 그날 진행 중)만 받고, 확신도로 확정 / 우체통(PENDING) /
   버림을 정한다.

LLM 호출과 일지마다의 결과는 Langfuse에 모델·프롬프트 버전 태그와 함께 남는다.
모델·프롬프트 비교: uv run python -m app.evals.link_goals --models qwen3:8b qwen3:4b --prompts v1 v2

    uv run python -m app.services.linker          # 처리 안 된 일지를 모두 처리
    uv run python -m app.services.linker --all    # 모든 일지를 다시 처리
"""

import argparse
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from langfuse import propagate_attributes
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tracing import langfuse
from app.models import (
    CompanyGoal,
    Goal,
    GoalLink,
    GoalMember,
    ItemType,
    Journal,
    JournalItem,
    LinkSource,
    LinkStatus,
    Quarter,
    Resolution,
    User,
)
from app.services.goal_mapping import GoalInfo, Mapping, goals_block, map_goals
from app.services.journal_structure import Section, Structure, parse_structure
from app.services.llm import LLM, LLMError, make_llm
from app.services.prompts import Prompt, load_prompt
from app.services.resolutions import mask, parse_pairs

logger = logging.getLogger("ringlog.linker")


# ---------- 목표 후보 ----------


@dataclass(frozen=True)
class Candidate:
    goal: Goal
    company_title: str | None


def candidate_goals(session: Session, journal: Journal) -> list[Candidate]:
    """이 일지에 연결할 수 있는 목표: 작성자가 참여자이고, 일지 날짜에 진행 중인 목표."""
    rows = session.execute(
        select(Goal, CompanyGoal.title)
        .join(GoalMember, GoalMember.goal_id == Goal.id)
        .join(Quarter, Quarter.id == Goal.quarter_id)
        .outerjoin(CompanyGoal, CompanyGoal.id == Goal.company_goal_id)
        .where(
            GoalMember.user_id == journal.user_id,
            Quarter.start_date <= journal.work_date,
            Quarter.end_date >= journal.work_date,
            or_(Goal.completed_at.is_(None), Goal.completed_at >= journal.work_date),
        )
        .order_by(Goal.id)
    ).all()
    return [Candidate(goal, company) for goal, company in rows]


# ---------- 프롬프트 ----------


def journal_prompt() -> Prompt:
    """형식 없는 일지용 프롬프트. 버전은 LINK_JOURNAL_PROMPT."""
    return load_prompt("link_journal", settings.link_journal_prompt)


def goals_prompt() -> Prompt:
    """'오늘 한 일' 묶음·작업 → 목표 프롬프트. 버전은 LINK_GOALS_PROMPT."""
    return load_prompt("link_goals", settings.link_goals_prompt)


def link_llm() -> LLM:
    """일지 연결 전용 모델. LINK_MODEL이 비어 있으면 LLM_MODEL을 쓴다. ('제공자:모델'도 된다)"""
    return make_llm(settings.link_model or settings.llm_model)


_GOALS_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "goal_id": {"type": "integer"},
            "confidence": {"type": "number"},
        },
        "required": ["goal_id", "confidence"],
    },
}
SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "quote": {"type": "string"},
                    "type": {"type": "string", "enum": [t.value for t in ItemType]},
                    "goals": _GOALS_SCHEMA,
                },
                "required": ["quote", "type", "goals"],
            },
        }
    },
    "required": ["items"],
}


def goal_infos(candidates: list[Candidate]) -> list[GoalInfo]:
    return [
        GoalInfo(c.goal.id, c.goal.title, c.goal.is_shared, c.goal.done_criteria, c.company_title)
        for c in candidates
    ]


def build_prompt(raw: str, candidates: list[Candidate], prompt: Prompt | None = None) -> str:
    prompt = prompt or journal_prompt()
    return prompt.render(goals=goals_block(goal_infos(candidates)), journal=raw)


# ---------- 서버 검증 ----------


@dataclass
class Draft:
    """검증을 통과한 항목. goals는 goal_id → 확신도."""

    text: str
    start: int
    end: int
    item_type: ItemType
    goals: dict[int, float] = field(default_factory=dict)
    pair: int | None = None  # 같은 [문제]·[해결] 쌍이면 같은 번호
    shared: bool = True  # 해결 경험을 막힌 일 도우미에 써도 되는지 (비공개면 False)


# 서버 검증에서 버린 것. Langfuse trace에 남겨 LLM이 무엇을 틀렸는지 본다.
Rejected = list[dict[str, Any]]


def _valid_goals(
    raw_goals: Any, allowed: set[int], quote: str, rejected: Rejected
) -> dict[int, float]:
    """후보에 없는 목표(존재하지 않거나 권한 없음)와 잘못된 확신도는 버린다."""
    goals: dict[int, float] = {}
    for g in raw_goals if isinstance(raw_goals, list) else []:
        if not isinstance(g, dict):
            continue
        gid, conf = g.get("goal_id"), g.get("confidence")
        if not isinstance(gid, int) or isinstance(gid, bool) or gid not in allowed:
            rejected.append({"quote": quote, "goal_id": gid, "reason": "후보가 아닌 목표"})
            continue
        if not isinstance(conf, int | float) or isinstance(conf, bool):
            rejected.append({"quote": quote, "goal_id": gid, "reason": f"잘못된 확신도 {conf!r}"})
            continue
        goals[gid] = max(goals.get(gid, 0.0), min(max(float(conf), 0.0), 1.0))
    return goals


_TRIM = " \t\r\n.,;·"
_LIST_MARKER = re.compile(r"^(?:[-*•◦▪]|\d+[.)])\s+")


def locate(raw: str, quote: str, taken: list[tuple[int, int]]) -> tuple[int, int] | None:
    """인용문이 원문 어디에 있는지 찾는다. 없거나 이미 쓴 자리와 겹치면 None."""
    q = _LIST_MARKER.sub("", quote.strip(_TRIM)).strip(_TRIM)
    if not q:
        return None
    start = raw.find(q)
    while start >= 0:
        end = start + len(q)
        if all(end <= s or start >= e for s, e in taken):
            return start, end
        start = raw.find(q, start + 1)
    return None


def validate(
    raw: str, out: dict[str, Any], candidates: list[Candidate], rejected: Rejected | None = None
) -> list[Draft]:
    rejected = [] if rejected is None else rejected
    allowed = {c.goal.id for c in candidates}
    drafts: list[Draft] = []
    taken: list[tuple[int, int]] = []
    for row in out.get("items") or []:
        if not isinstance(row, dict) or not isinstance(row.get("quote"), str):
            continue
        span = locate(raw, row["quote"], taken)
        if span is None:
            rejected.append({"quote": row["quote"], "reason": "원문에 없거나 중복된 인용문"})
            continue
        try:
            item_type = ItemType(row.get("type"))
        except ValueError:
            item_type = ItemType.OTHER
        taken.append(span)
        goals = _valid_goals(row.get("goals"), allowed, row["quote"], rejected)
        drafts.append(Draft(raw[span[0] : span[1]], *span, item_type, goals))
    return sorted(drafts, key=lambda d: d.start)


def link_status(confidence: float) -> LinkStatus | None:
    if confidence >= settings.link_confirm_threshold:
        return LinkStatus.CONFIRMED
    if confidence >= settings.link_pending_threshold:
        return LinkStatus.PENDING  # 애매함 → 우체통에서 사용자가 확인
    return None


# ---------- 처리 ----------


def pair_drafts(raw: str) -> tuple[list[Draft], str]:
    """[문제]·[해결] 쌍 → 어려움·해결 항목. 쌍을 공백으로 가린 원문도 돌려준다."""
    pairs = parse_pairs(raw)
    drafts: list[Draft] = []
    for n, p in enumerate(pairs):
        drafts.append(
            Draft(p.problem.text, p.problem.start, p.problem.end, ItemType.BLOCKER, pair=n)
        )
        if p.solution is not None:
            s = p.solution
            drafts.append(
                Draft(s.text, s.start, s.end, ItemType.RESOLUTION, pair=n, shared=p.shared)
            )
    return drafts, mask(raw, pairs)


# '오늘 한 일' 말고 다른 섹션의 줄은 이 유형의 항목이 된다. 목표에는 연결하지 않는다.
_SECTION_TYPE = {
    Section.GOOD: ItemType.OTHER,
    Section.HARD: ItemType.BLOCKER,
    Section.PLAN: ItemType.PLAN,
}


@dataclass
class Outcome:
    """Langfuse에 남길 처리 방식과 묶음별 매핑 결과."""

    mode: str = "empty"  # structured(정해진 형식) / free(형식 없음, LLM 추출) / empty
    prompt: str | None = None  # LLM을 불렀으면 쓴 프롬프트 (예: link_goals/v2)
    mapping: list[dict[str, Any]] = field(default_factory=list)


def structured_drafts(structure: Structure, mapping: Mapping) -> list[Draft]:
    drafts: list[Draft] = []

    def done(text: str, start: int, end: int, goal_id: int | None, confidence: float) -> None:
        goals = {goal_id: confidence} if goal_id is not None else {}
        drafts.append(Draft(text, start, end, ItemType.DONE, goals))

    for group, match in zip(structure.groups, mapping.groups, strict=True):
        for t in group.tasks:  # 묶음 제목은 목표 이름이라 항목으로 저장하지 않는다
            done(t.text, t.start, t.end, match.goal_id, match.confidence)
    for t, match in zip(structure.loose, mapping.loose, strict=True):
        done(t.text, t.start, t.end, match.goal_id, match.confidence)
    for section, item_type in _SECTION_TYPE.items():
        for line in structure.lines(section):
            drafts.append(Draft(line.text, line.start, line.end, item_type))
    return drafts


def _mapping_note(structure: Structure, mapping: Mapping, goals: list[GoalInfo]) -> list[dict]:
    titles = {g.id: g.title for g in goals}

    def note(kind: str, text: str, match: Any, tasks: int) -> dict[str, Any]:
        return {
            kind: text,
            "goal": titles.get(match.goal_id),
            "confidence": round(match.confidence, 2),
            "method": match.method,
            "tasks": tasks,
        }

    return [
        note("group", g.title.text, m, len(g.tasks))
        for g, m in zip(structure.groups, mapping.groups, strict=True)
    ] + [note("task", t.text, m, 1) for t, m in zip(structure.loose, mapping.loose, strict=True)]


def classify(
    journal: Journal,
    candidates: list[Candidate],
    llm: LLM,
    rejected: Rejected | None = None,
    outcome: Outcome | None = None,
) -> list[Draft]:
    rejected = [] if rejected is None else rejected
    outcome = Outcome() if outcome is None else outcome
    pairs, rest = pair_drafts(journal.raw_text)
    drafts: list[Draft] = []
    structure = parse_structure(rest)
    if structure is not None:
        prompt, goals = goals_prompt(), goal_infos(candidates)
        mapping = map_goals(structure, goals, llm, prompt, rejected)
        drafts = structured_drafts(structure, mapping)
        outcome.mode, outcome.mapping = "structured", _mapping_note(structure, mapping, goals)
        outcome.prompt = prompt.label if mapping.asked else None
    elif any(ch.isalnum() for ch in rest):  # 쌍 말고도 쓴 내용이 있으면
        prompt = journal_prompt()
        out = llm.complete_json(prompt.system, build_prompt(rest, candidates, prompt), SCHEMA)
        drafts = validate(rest, out, candidates, rejected)
        outcome.mode, outcome.prompt = "free", prompt.label
    return sorted(drafts + pairs, key=lambda d: d.start)


def save(session: Session, journal: Journal, drafts: list[Draft]) -> None:
    item_ids = [i.id for i in journal.items]
    for old in session.scalars(select(Resolution).where(Resolution.solution_item_id.in_(item_ids))):
        session.delete(old)  # 항목과 함께 DB에서 지워지지만, 세션에서도 먼저 지운다
    journal.items.clear()
    session.flush()  # 같은 seq로 다시 넣기 전에 기존 항목을 먼저 지운다.
    pairs: dict[int, dict[ItemType, tuple[JournalItem, Draft]]] = {}
    for seq, d in enumerate(drafts):
        item = JournalItem(
            seq=seq, text=d.text, start_offset=d.start, end_offset=d.end, item_type=d.item_type
        )
        if d.item_type == ItemType.DONE:  # 목표에는 수행 항목만 연결한다
            for goal_id, conf in d.goals.items():
                status = link_status(conf)
                if status is not None:
                    item.links.append(
                        GoalLink(
                            goal_id=goal_id,
                            status=status,
                            source=LinkSource.AI,
                            confidence=round(conf, 2),
                        )
                    )
        journal.items.append(item)
        if d.pair is not None:
            pairs.setdefault(d.pair, {})[d.item_type] = (item, d)
    for pair in pairs.values():
        if ItemType.RESOLUTION in pair:
            solution, draft = pair[ItemType.RESOLUTION]
            session.add(
                Resolution(
                    user_id=journal.user_id,
                    problem_item=pair[ItemType.BLOCKER][0],
                    solution_item=solution,
                    shared=draft.shared,
                )
            )
    journal.processed_at = datetime.now()
    session.commit()


def consented(session: Session, user_id: int) -> bool:
    """업무일지 AI 분석에 동의했는지. 동의 전 일지는 저장만 하고 LLM에 보내지 않는다."""
    user = session.get(User, user_id)
    return user is not None and user.consented_at is not None


def process_journal(session: Session, journal: Journal, llm: LLM, *, force: bool = False) -> bool:
    """일지 하나를 분류·연결한다. 이미 처리했거나 작성자가 동의 전이면 False. LLM 실패 시 LLMError.

    동의 전 일지는 processed_at을 비워 두어, 동의한 뒤 run_user_backlog로 처리된다.
    """
    if journal.processed_at is not None and not force:
        return False
    if not consented(session, journal.user_id):
        return False
    # 일지 하나 = Langfuse trace 하나. 아래에 LLM 호출(generation)이 붙는다.
    # 모델·프롬프트 버전을 태그로 달아 Langfuse에서 버전별로 걸러 비교할 수 있게 한다.
    model = getattr(llm, "model", type(llm).__name__)
    tags = [
        "linker",
        f"model:{model}",
        f"link_goals:{settings.link_goals_prompt}",
        f"link_journal:{settings.link_journal_prompt}",
    ]
    started = time.perf_counter()
    with (
        langfuse().start_as_current_observation(
            name="link-journal",
            as_type="chain",
            input={"journal_id": journal.id, "work_date": str(journal.work_date),
                   "raw_text": journal.raw_text},
        ) as span,
        propagate_attributes(user_id=str(journal.user_id), trace_name="link-journal", tags=tags),
    ):  # fmt: skip
        candidates = candidate_goals(session, journal)
        rejected: Rejected = []
        outcome = Outcome()
        try:
            drafts = classify(journal, candidates, llm, rejected, outcome)
        except LLMError as e:
            span.update(level="ERROR", status_message=str(e))
            raise
        save(session, journal, drafts)
        titles = {c.goal.id: c.goal.title for c in candidates}
        span.update(
            output=[
                {
                    "text": i.text,
                    "type": i.item_type.value,
                    "links": [
                        f"{titles.get(link.goal_id, link.goal_id)} "
                        f"{link.confidence} {link.status.value}"
                        for link in i.links
                    ],
                }
                for i in journal.items
            ],
            metadata={
                "mode": outcome.mode,
                "model": model,
                "prompt": outcome.prompt,
                "elapsed_ms": round((time.perf_counter() - started) * 1000),
                "mapping": outcome.mapping,
                "candidates": list(titles.values()),
                "rejected": rejected,
            },
        )
        if rejected:
            span.update(level="WARNING", status_message=f"검증에서 {len(rejected)}건 버림")
    return True


def process_pending(
    session: Session, llm: LLM, *, force: bool = False, user_id: int | None = None
) -> tuple[int, int]:
    """처리 안 된 일지를 모두 처리한다. (성공, 실패) 수를 돌려준다. 동의한 사람의 일지만."""
    query = (
        select(Journal)
        .join(User, User.id == Journal.user_id)
        .where(User.consented_at.is_not(None))
        .order_by(Journal.work_date, Journal.id)
    )
    if user_id is not None:
        query = query.where(Journal.user_id == user_id)
    if not force:
        query = query.where(Journal.processed_at.is_(None))
    ok = failed = 0
    for journal in session.scalars(query).all():
        try:
            process_journal(session, journal, llm, force=force)
            ok += 1
        except LLMError as e:
            session.rollback()
            failed += 1
            logger.warning("일지 id=%s 처리 실패: %s", journal.id, e)
    return ok, failed


def run_user_backlog(user_id: int) -> None:
    """방금 동의한 사람의 밀린 일지를 처리한다. API 응답 뒤 백그라운드에서 돈다.

    실패한 일지는 processed_at이 비어 있어 `python -m app.services.linker`로 다시 처리된다.
    """
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        ok, failed = process_pending(session, link_llm(), user_id=user_id)
    logger.info("동의 후 밀린 일지 처리 user=%s 성공 %s 실패 %s", user_id, ok, failed)
    langfuse().flush()


def main() -> None:
    from app.core.db import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="일지 항목 분류·목표 연결")
    parser.add_argument("--all", action="store_true", help="처리한 일지도 다시 처리한다")
    args = parser.parse_args()
    with SessionLocal() as session:
        ok, failed = process_pending(session, link_llm(), force=args.all)
    langfuse().flush()  # 끝나기 전에 남은 추적을 보낸다.
    print(f"처리 {ok}건, 실패 {failed}건")


if __name__ == "__main__":
    main()
