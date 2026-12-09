"""일지 항목 분류·목표 연결.

목표에는 '오늘 한 일'의 수행 업무만 연결한다. 계획·어려움·소감은 항목으로만 남긴다.

0. '어려웠던 점 · 해결'의 [문제]·[해결] 쌍은 규칙으로 먼저 읽어 어려움·해결 항목과
   해결 경험(Resolution)으로 남긴다. (app/services/resolutions.py) 이후 단계에서는 그 구간을 가린다.
1. 섹션(오늘 한 일/잘된 점/어려웠던 점/내일 계획)은 규칙으로 나눈다. (journal_structure.py)
2. LLM이 '오늘 한 일'의 수행 업무와 상위 프로젝트(parent_text)를 뽑는다.
   (done_extraction.py, 프롬프트 app/prompts/link_goals.md) 서버가 업무 문장이 원문의
   '오늘 한 일' 안에 그대로 있는지 검증한다.
3. 목표 연결 (goal_mapping.py). 후보 목표는 존재 + 사용자가 참여자 + 그날 진행 중인 목표다.
   - 별칭: 사용자가 우체통에서 고른 '상위 이름 → 목표'와 같으면 확정
   - 이름: 상위 이름이 목표 이름과 같거나 분명히 가리키면 확정
   - 추천: 그 밖(줄임말, 다른 이름, 상위 없음)은 비슷한 목표를 우체통 후보로 올린다.
     사용자가 우체통에서 고르면 별칭으로 저장되어 다음 일지부터 자동으로 확정된다.

'오늘 한 일' 섹션이 없는 일지는 목표에 연결하지 않는다. ([문제]·[해결] 쌍만 저장)
LLM 호출과 일지마다의 결과는 Langfuse에 모델·프롬프트 지문 태그와 함께 남는다.
모델 비교: uv run python -m app.evals.link_goals --models gemma3:4b qwen3:8b

    uv run python -m app.services.linker          # 처리 안 된 일지를 모두 처리
    uv run python -m app.services.linker --all    # 모든 일지를 다시 처리
"""

import argparse
import logging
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
    GoalAlias,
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
from app.services.done_extraction import Extracted, extract_done
from app.services.embeddings import Embedder, OllamaEmbedder
from app.services.embeddings import normalize as unit
from app.services.goal_mapping import Embed, GoalInfo, map_items, normalize
from app.services.journal_structure import Section, Structure, parse_structure
from app.services.llm import LLM, LLMError, default_llm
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


def goals_prompt() -> Prompt:
    """'오늘 한 일' 수행 업무 추출 프롬프트 (app/prompts/link_goals.md)."""
    return load_prompt("link_goals")


def link_llm() -> LLM:
    """일지 연결 전용 모델. LINK_MODEL이 비어 있으면 LLM_MODEL을 쓴다. (Ollama일 때)"""
    return default_llm(settings.link_model or None)


def goal_infos(candidates: list[Candidate]) -> list[GoalInfo]:
    return [
        GoalInfo(c.goal.id, c.goal.title, c.goal.is_shared, c.goal.done_criteria, c.company_title)
        for c in candidates
    ]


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
    parent: str | None = None  # 수행 업무의 상위 프로젝트 이름


# 서버 검증에서 버린 것. Langfuse trace에 남겨 LLM이 무엇을 틀렸는지 본다.
Rejected = list[dict[str, Any]]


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
    """Langfuse에 남길 처리 방식과 업무별 매핑 결과."""

    mode: str = "empty"  # structured / no-done-section(오늘 한 일 섹션 없음)
    prompt: str | None = None  # LLM을 불렀으면 쓴 프롬프트 (예: link_goals@1a2b3c4d)
    mapping: list[dict[str, Any]] = field(default_factory=list)


def structured_drafts(
    structure: Structure,
    done: list[Extracted],
    goals: list[GoalInfo],
    aliases: dict[str, int] | None = None,
    embed: Embed | None = None,
) -> tuple[list[Draft], list[dict[str, Any]]]:
    """수행 업무(목표 연결)와 다른 섹션의 줄(연결 없음) → 항목. Langfuse용 매핑 기록도 돌려준다."""
    titles = {g.id: g.title for g in goals}
    drafts: list[Draft] = []
    notes: list[dict[str, Any]] = []
    matches = map_items(
        [(e.text, e.parent) for e in done], goals, aliases, embed,
        settings.link_suggest_min_similarity,
    )  # fmt: skip
    for e, found in zip(done, matches, strict=True):
        goals_of = {m.goal_id: m.confidence for m in found if m.goal_id is not None}
        drafts.append(Draft(e.text, e.start, e.end, ItemType.DONE, goals_of, parent=e.parent))
        notes.append(
            {"task": e.text, "parent": e.parent,
             "goals": [f"{titles.get(m.goal_id)} {m.confidence} {m.method}" for m in found]}
        )  # fmt: skip
    for section, item_type in _SECTION_TYPE.items():
        for line in structure.lines(section):
            drafts.append(Draft(line.text, line.start, line.end, item_type))
    return drafts, notes


def user_aliases(session: Session, user_id: int) -> dict[str, int]:
    """이 사용자가 우체통에서 고른 '상위 이름 → 목표'."""
    rows = session.execute(
        select(GoalAlias.key, GoalAlias.goal_id).where(GoalAlias.user_id == user_id)
    )
    return {key: goal_id for key, goal_id in rows}


def remember_alias(session: Session, user_id: int, parent: str, goal_id: int) -> None:
    """우체통에서 고른 목표를 그 상위 이름의 별칭으로 저장한다. 같은 이름이면 새 답으로 바꾼다."""
    key = normalize(parent)
    if not key:
        return
    alias = session.scalar(
        select(GoalAlias).where(GoalAlias.user_id == user_id, GoalAlias.key == key)
    )
    if alias is None:
        session.add(GoalAlias(user_id=user_id, goal_id=goal_id, key=key, text=parent[:200]))
    else:
        alias.goal_id, alias.text = goal_id, parent[:200]


def embed_with(embedder: Embedder | None) -> Embed | None:
    if embedder is None:
        return None
    return lambda texts: [unit(v) for v in embedder.embed(texts)]


def classify(
    journal: Journal,
    candidates: list[Candidate],
    llm: LLM,
    rejected: Rejected | None = None,
    outcome: Outcome | None = None,
    aliases: dict[str, int] | None = None,
    embedder: Embedder | None = None,
) -> list[Draft]:
    rejected = [] if rejected is None else rejected
    outcome = Outcome() if outcome is None else outcome
    pairs, rest = pair_drafts(journal.raw_text)
    drafts: list[Draft] = []
    structure = parse_structure(rest)
    if structure is None:
        outcome.mode = "no-done-section"  # '오늘 한 일'이 없으면 목표에 연결하지 않는다
    else:
        done: list[Extracted] = []
        span = structure.done_span()
        if span is not None:  # '오늘 한 일'에 내용이 있을 때만 LLM을 부른다
            prompt = goals_prompt()
            done = extract_done(rest, llm, prompt, rejected, within=span)
            outcome.prompt = prompt.label
        drafts, outcome.mapping = structured_drafts(
            structure, done, goal_infos(candidates), aliases, embed_with(embedder)
        )
        outcome.mode = "structured"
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
            seq=seq, text=d.text, start_offset=d.start, end_offset=d.end, item_type=d.item_type,
            parent_text=d.parent[:200] if d.parent else None,
        )  # fmt: skip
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


def process_journal(
    session: Session,
    journal: Journal,
    llm: LLM,
    *,
    force: bool = False,
    embedder: Embedder | None = None,
) -> bool:
    """일지 하나를 분류·연결한다. 이미 처리했거나 작성자가 동의 전이면 False. LLM 실패 시 LLMError.

    동의 전 일지는 processed_at을 비워 두어, 동의한 뒤 run_user_backlog로 처리된다.
    """
    if journal.processed_at is not None and not force:
        return False
    if not consented(session, journal.user_id):
        return False
    # 일지 하나 = Langfuse trace 하나. 아래에 LLM 호출(generation)이 붙는다.
    # 모델·프롬프트 지문을 태그로 달아 Langfuse에서 걸러 비교할 수 있게 한다.
    # (프롬프트 파일을 고치면 지문이 바뀐다)
    model = getattr(llm, "model", type(llm).__name__)
    tags = ["linker", f"model:{model}", f"prompt:{goals_prompt().label}"]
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
            aliases = user_aliases(session, journal.user_id)
            drafts = classify(journal, candidates, llm, rejected, outcome, aliases, embedder)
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
    session: Session,
    llm: LLM,
    *,
    force: bool = False,
    user_id: int | None = None,
    embedder: Embedder | None = None,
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
            process_journal(session, journal, llm, force=force, embedder=embedder)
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
        ok, failed = process_pending(
            session, link_llm(), user_id=user_id, embedder=OllamaEmbedder()
        )
    logger.info("동의 후 밀린 일지 처리 user=%s 성공 %s 실패 %s", user_id, ok, failed)
    langfuse().flush()


def main() -> None:
    from app.core.db import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="일지 항목 분류·목표 연결")
    parser.add_argument("--all", action="store_true", help="처리한 일지도 다시 처리한다")
    args = parser.parse_args()
    with SessionLocal() as session:
        ok, failed = process_pending(session, link_llm(), force=args.all, embedder=OllamaEmbedder())
    langfuse().flush()  # 끝나기 전에 남은 추적을 보낸다.
    print(f"처리 {ok}건, 실패 {failed}건")


if __name__ == "__main__":
    main()
