"""일지 항목 분류·목표 연결.

일지 형식은 정해져 있지 않다. 목록이든 문장이든 섹션 제목이 있든 같은 방식으로 처리한다.
0. '어려웠던 점 · 해결'의 [문제]·[해결] 쌍은 규칙으로 먼저 읽어 어려움·해결 항목과
   해결 경험(Resolution)으로 남긴다. (app/services/resolutions.py) LLM에는 그 구간을 가린다.
1. LLM이 원문을 그대로 인용해 항목을 뽑고 유형(수행/계획/어려움/기타)을 정한다.
2. 같은 호출에서 항목마다 관련 목표와 확신도를 추천한다.
3. 서버가 검증한다. 후보 목표(존재 + 사용자가 참여자 + 그날 진행 중)만 받고,
   인용문은 원문에 그대로 있어야 한다. 확신도로 확정 / 우체통(PENDING) / 버림을 정한다.

    uv run python -m app.services.linker          # 처리 안 된 일지를 모두 처리
    uv run python -m app.services.linker --all    # 모든 일지를 다시 처리
"""

import argparse
import logging
import re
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
from app.services.llm import LLM, LLMError, OllamaLLM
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

SYSTEM = """\
너는 업무일지를 읽고 작업 항목을 뽑아, 항목마다 유형과 기여한 목표를 판단한다.
일지 형식은 사람마다 다르다. 목록, 문장, 섹션 제목이 섞여 있을 수 있다.

[항목 뽑기]
- 항목마다 quote에 일지 원문을 글자 그대로 복사한다. 고치거나 요약하지 않는다.
- '오늘은', '했습니다', '할 예정입니다', '내일은' 같은 앞뒤 말과 목록 기호(-, 1., •)는 빼고
  작업 내용만 인용한다. 쉼표나 '그리고'로 이어진 작업은 각각 다른 항목이다.
- '오늘 한 일', '내일 계획' 같은 섹션 제목과 날짜·인사는 항목이 아니다.
  아래에 하위 항목을 거느린 묶음 제목(보통 목표 이름)도 항목이 아니고, 하위 항목만 뽑는다.

[유형 type]
- done: 오늘 실제로 한 일
- plan: 앞으로 할 일 (내일, 다음 주, 예정)
- blocker: 어려웠던 점, 문제, 개선할 점
- other: 소감, 잘된 점, 그 밖의 내용
- 섹션 제목이 있으면 그 아래 항목의 유형을 정하는 데 참고한다.

[목표 goals]
- goal_id는 [목표 후보]에 있는 것만 쓴다. 관련 목표가 없으면 빈 배열이다.
- 묶음 제목이 목표 이름이면 그 아래 항목은 그 목표의 일이다.
- 한 항목이 여러 목표(예: 개인 목표와 공동 목표)에 모두 직접 기여하면 모두 넣는다.
- confidence는 그 목표의 일이라는 확신(0~1)이다. 유형과 상관없이 내용만 보고 정한다.
  계획·어려움 항목도 그 목표의 일임이 분명하면 똑같이 높게 준다.
  0.9 이상: 그 목표의 일임이 분명하다.
  0.5~0.7: 관련은 있어 보이지만 어느 목표의 일인지 애매하다.
  단어 몇 개가 겹칠 뿐이면 넣지 않는다.
- 팀 회의 참석, 장비 세팅, 행사 준비처럼 목표와 무관한 일반 업무는 빈 배열이다.

예) 목표 후보: goal_id=1 로그인 개선
일지:
오늘 한 일
- 로그인 개선
  - 비밀번호 재설정 버그 수정
- 주간 회의
내일은 로그인 화면 문구 수정 할 예정.
→ {"items": [
  {"quote": "비밀번호 재설정 버그 수정", "type": "done",
   "goals": [{"goal_id": 1, "confidence": 0.95}]},
  {"quote": "주간 회의", "type": "done", "goals": []},
  {"quote": "로그인 화면 문구 수정", "type": "plan",
   "goals": [{"goal_id": 1, "confidence": 0.9}]}]}"""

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


def _goals_block(candidates: list[Candidate]) -> str:
    if not candidates:
        return "[목표 후보]\n(없음)"
    lines = ["[목표 후보]"]
    for c in candidates:
        g = c.goal
        parts = [f"goal_id={g.id}", g.title, "공동 목표" if g.is_shared else "개인 목표"]
        if g.done_criteria:
            parts.append(f"완료 기준: {g.done_criteria}")
        if c.company_title:
            parts.append(f"회사 목표: {c.company_title}")
        lines.append("- " + " | ".join(parts))
    return "\n".join(lines)


def build_prompt(raw: str, candidates: list[Candidate]) -> str:
    return f"{_goals_block(candidates)}\n\n[일지]\n{raw}"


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


def classify(
    journal: Journal, candidates: list[Candidate], llm: LLM, rejected: Rejected | None = None
) -> list[Draft]:
    pairs, rest = pair_drafts(journal.raw_text)
    drafts: list[Draft] = []
    if any(ch.isalnum() for ch in rest):  # 쌍 말고도 쓴 내용이 있으면
        out = llm.complete_json(SYSTEM, build_prompt(rest, candidates), SCHEMA)
        drafts = validate(rest, out, candidates, rejected)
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
        if d.item_type not in (ItemType.OTHER, ItemType.RESOLUTION):  # 소감·해결은 연결 안 함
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
    with (
        langfuse().start_as_current_observation(
            name="link-journal",
            as_type="chain",
            input={"journal_id": journal.id, "work_date": str(journal.work_date),
                   "raw_text": journal.raw_text},
        ) as span,
        propagate_attributes(
            user_id=str(journal.user_id), trace_name="link-journal", tags=["linker"]
        ),
    ):  # fmt: skip
        candidates = candidate_goals(session, journal)
        rejected: Rejected = []
        try:
            drafts = classify(journal, candidates, llm, rejected)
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
            metadata={"candidates": list(titles.values()), "rejected": rejected},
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
        ok, failed = process_pending(session, OllamaLLM(), user_id=user_id)
    logger.info("동의 후 밀린 일지 처리 user=%s 성공 %s 실패 %s", user_id, ok, failed)
    langfuse().flush()


def main() -> None:
    from app.core.db import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="일지 항목 분류·목표 연결")
    parser.add_argument("--all", action="store_true", help="처리한 일지도 다시 처리한다")
    args = parser.parse_args()
    with SessionLocal() as session:
        ok, failed = process_pending(session, OllamaLLM(), force=args.all)
    langfuse().flush()  # 끝나기 전에 남은 추적을 보낸다.
    print(f"처리 {ok}건, 실패 {failed}건")


if __name__ == "__main__":
    main()
