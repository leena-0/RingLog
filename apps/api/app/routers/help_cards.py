"""막힌 일 도우미. API_CONTRACT의 '도움' 부분.

도움 탭 → 카드 목록 → 카드를 누르면 status로 분기한다.
- reported: 리포트 바로 보기
- 그 밖: AI와 대화 (이어 하기). choosing이면 해결 경험 3개 고르기
"""

import logging
from datetime import date, datetime
from functools import cache
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.config import settings
from app.core.db import get_db
from app.models import Flower, Goal, GoalMember, HelpCard, HelpCardStatus, User
from app.reports.periods import local_date_from_db
from app.services import help_agent
from app.services.embeddings import Embedder, EmbedError, OllamaEmbedder
from app.services.llm import LLM, OllamaLLM

logger = logging.getLogger("ringlog.help")

router = APIRouter(prefix="/api", tags=["help"])

DB = Annotated[Session, Depends(get_db)]


@cache
def get_llm() -> LLM:
    """해결 경험 요약·검색어 바꾸기·가이드 작성."""
    return OllamaLLM()


@cache
def get_chat_llm() -> LLM:
    """대화(답 판단·항목 정리·다시 묻기). 빠른 전용 모델."""
    return OllamaLLM(
        model=settings.help_model or settings.llm_model, max_tokens=settings.help_max_tokens
    )


@cache
def get_embedder() -> Embedder:
    return OllamaEmbedder()


Agent = Annotated[LLM, Depends(get_llm)]
ChatAgent = Annotated[LLM, Depends(get_chat_llm)]
Search = Annotated[Embedder, Depends(get_embedder)]


# ---------- 응답 ----------

STAGE_PROGRESS = {
    HelpCardStatus.DRAFT: 0,
    HelpCardStatus.CHATTING: 20,
    HelpCardStatus.CHOOSING: 80,
    HelpCardStatus.REPORTED: 100,
}


class GoalRef(BaseModel):
    id: int
    title: str


class HelpCardOut(BaseModel):
    id: int
    title: str
    goal: GoalRef | None
    status: HelpCardStatus
    progress: int  # 카드 막대 (0~100). 대화 중에는 필수 항목을 채운 만큼
    chosen_title: str | None  # 고른 해결 경험
    created_at: date
    updated_at: date


class MessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    text: str


class SolutionOut(BaseModel):
    id: int
    title: str
    summary: str
    why: str
    similarity: float
    chosen: bool


class StepOut(BaseModel):
    name: str
    detail: str


class TargetOut(BaseModel):
    key: str
    label: str
    group: str
    required: bool
    done: bool


class HelpCardDetail(HelpCardOut):
    messages: list[MessageOut]
    targets: list[TargetOut]  # 대화 옆에 보여 줄 '정리된 항목'
    ready: bool  # 해결 경험을 찾아볼 수 있는지
    solutions: list[SolutionOut]
    steps: list[StepOut]
    report: dict[str, Any] | None


def _progress(card: HelpCard) -> int:
    if card.status != HelpCardStatus.CHATTING:
        return STAGE_PROGRESS[card.status]
    required = [t for t in help_agent.TARGETS if t.required]
    done = sum(1 for t in required if card.answers.get(t.key))
    return 20 + round(50 * done / len(required))


def _summary(db: Session, card: HelpCard) -> dict[str, Any]:
    goal = db.get(Goal, card.goal_id) if card.goal_id else None
    chosen = next((s.title for s in card.solutions if s.chosen), None)
    return {
        "id": card.id,
        "title": card.title,
        "goal": GoalRef(id=goal.id, title=goal.title) if goal else None,
        "status": card.status,
        "progress": _progress(card),
        "chosen_title": chosen,
        "created_at": local_date_from_db(card.created_at),
        "updated_at": local_date_from_db(card.updated_at or card.created_at),
    }


def detail(db: Session, card: HelpCard) -> HelpCardDetail:
    return HelpCardDetail(
        **_summary(db, card),
        messages=[MessageOut(id=m.id, role=m.role, text=m.text) for m in card.messages],
        targets=[
            TargetOut(
                key=t.key,
                label=t.label,
                group=t.group,
                required=t.required,
                done=bool(card.answers.get(t.key)),
            )
            for t in help_agent.TARGETS
        ],
        ready=card.status == HelpCardStatus.CHATTING
        and any(m.role == "user" for m in card.messages),
        solutions=[
            SolutionOut(
                id=s.id,
                title=s.title,
                summary=s.summary,
                why=s.why,
                similarity=s.similarity,
                chosen=s.chosen,
            )
            for s in card.solutions
        ],
        steps=[StepOut(name=s["name"], detail=s["detail"]) for s in card.steps],
        report=card.report,
    )


def _card(db: Session, card_id: int, me: User) -> HelpCard:
    card = db.get(HelpCard, card_id)
    if card is None or card.user_id != me.id:  # 카드는 본인만 본다
        raise HTTPException(status_code=404, detail="카드를 찾을 수 없어요")
    return card


# ---------- 카드 ----------


class CardIn(BaseModel):
    # 막힌 업무 이름. 앞뒤 공백을 지운 뒤 길이를 본다
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    goal_id: int | None = None


class MessageIn(BaseModel):
    # 공백만 보낸 메시지는 받지 않는다 (지운 뒤 길이를 본다)
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=help_agent.MESSAGE_MAX),
    ]


class ReportRowIn(BaseModel):
    label: str
    text: Annotated[str, StringConstraints(max_length=help_agent.ANSWER_MAX)]


class GuideIn(BaseModel):
    headline: Annotated[str, StringConstraints(max_length=help_agent.GUIDE_HEADLINE_MAX)]
    steps: Annotated[
        list[Annotated[str, StringConstraints(max_length=help_agent.GUIDE_STEP_MAX)]],
        Field(max_length=help_agent.GUIDE_STEPS),
    ]
    check: Annotated[str, StringConstraints(max_length=help_agent.GUIDE_CHECK_MAX)] = ""


class ReportEditIn(BaseModel):
    """리포트 직접 수정. 보낸 섹션만 바뀐다."""

    detail: list[ReportRowIn] | None = None
    task: list[ReportRowIn] | None = None
    blocker: list[ReportRowIn] | None = None
    guide: GuideIn | None = None


class ChooseIn(BaseModel):
    solution_id: int | None  # None: 맞는 게 없음 → 내 상황만으로 가이드


@router.get("/help-cards", response_model=list[HelpCardOut])
def list_cards(db: DB, me: CurrentUser) -> list[HelpCardOut]:
    cards = db.scalars(
        select(HelpCard)
        .where(HelpCard.user_id == me.id)
        .order_by(HelpCard.updated_at.desc(), HelpCard.id.desc())
    ).all()
    return [HelpCardOut(**_summary(db, c)) for c in cards]


@router.post("/help-cards", response_model=HelpCardDetail, status_code=201)
def create_card(body: CardIn, db: DB, me: CurrentUser) -> HelpCardDetail:
    """막힌 업무 이름으로 카드를 만든다. 인사와 첫 질문이 같이 생긴다."""
    if body.goal_id is not None:
        member = db.scalar(
            select(GoalMember.goal_id).where(
                GoalMember.goal_id == body.goal_id, GoalMember.user_id == me.id
            )
        )
        if member is None:
            raise HTTPException(status_code=400, detail="내 목표가 아니에요")
    card = HelpCard(
        user_id=me.id,
        title=" ".join(body.title.split()),
        goal_id=body.goal_id,
        status=HelpCardStatus.DRAFT,
        answers={},
        asked={},
        last_asked=[],
        steps=[],
    )
    db.add(card)
    db.flush()
    help_agent.start(db, card)
    db.commit()
    return detail(db, card)


@router.get("/help-cards/{card_id}", response_model=HelpCardDetail)
def get_card(card_id: int, db: DB, me: CurrentUser) -> HelpCardDetail:
    return detail(db, _card(db, card_id, me))


@router.delete("/help-cards/{card_id}", status_code=204)
def delete_card(card_id: int, db: DB, me: CurrentUser) -> Response:
    """카드를 지운다. 이미 피운 꽃도 같이 사라진다."""
    db.delete(_card(db, card_id, me))
    db.commit()
    return Response(status_code=204)


@router.post("/help-cards/{card_id}/messages", response_model=HelpCardDetail)
def send_message(
    card_id: int, body: MessageIn, db: DB, me: CurrentUser, llm: ChatAgent
) -> HelpCardDetail:
    """내 답 → AI가 항목을 정리하고 다음 질문. 다 모이면 ready=true."""
    card = _card(db, card_id, me)
    if card.status not in (HelpCardStatus.DRAFT, HelpCardStatus.CHATTING):
        raise HTTPException(status_code=409, detail="대화가 끝난 카드예요")
    help_agent.reply(db, llm, card, body.text)
    db.commit()
    return detail(db, card)


@router.post("/help-cards/{card_id}/solutions", response_model=HelpCardDetail)
def find_solutions(
    card_id: int, db: DB, me: CurrentUser, llm: Agent, embedder: Search
) -> HelpCardDetail:
    """동료 해결 경험(익명) 최대 3개를 찾는다. 대화 중 언제든 부를 수 있다.

    검색 서버가 꺼져 있으면 해결 경험 없이 고르기 단계로 넘긴다. ('맞는 게 없음' → 가이드)
    """
    card = _card(db, card_id, me)
    if card.status == HelpCardStatus.REPORTED:
        raise HTTPException(status_code=409, detail="이미 리포트가 있어요")
    if not any(m.role == "user" for m in card.messages):
        raise HTTPException(status_code=409, detail="상황을 한 번은 알려 주세요")
    try:
        help_agent.find_solutions(db, llm, embedder, card)
    except EmbedError:
        logger.warning("해결 경험 검색 실패 card=%s", card.id, exc_info=True)
        db.rollback()
        card = _card(db, card_id, me)
        help_agent.skip_search(card)
    db.commit()
    return detail(db, card)


@router.post("/help-cards/{card_id}/choose", response_model=HelpCardDetail)
def choose(card_id: int, body: ChooseIn, db: DB, me: CurrentUser, llm: Agent) -> HelpCardDetail:
    """해결 경험 하나를 고른다. 그 경험 주인 정원에 꽃이 피고, 해결 가이드 리포트가 생긴다."""
    card = _card(db, card_id, me)
    try:
        help_agent.choose(db, llm, card, body.solution_id)
    except help_agent.ChooseError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    db.commit()
    return detail(db, card)


@router.patch("/help-cards/{card_id}/report", response_model=HelpCardDetail)
def edit_report(card_id: int, body: ReportEditIn, db: DB, me: CurrentUser) -> HelpCardDetail:
    """리포트를 직접 고친다. 상세 정보·담당 업무·막힌 점·해결 가이드만.

    리포트가 없으면 409, 잘못된 항목은 400.
    """
    card = _card(db, card_id, me)
    try:
        help_agent.edit_report(card, body.model_dump(exclude_none=True))
    except help_agent.EditError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    db.commit()
    return detail(db, card)


# ---------- 꽃 ----------


class FlowerOut(BaseModel):
    id: int
    topic: str  # 내 경험이 도움이 된 막힌 일 (누가 골랐는지는 익명)
    problem: str  # 내가 남긴 [문제]
    solution: str  # 내가 남긴 [해결]
    date: date


@router.get("/flowers", response_model=list[FlowerOut])
def my_flowers(db: DB, me: CurrentUser) -> list[FlowerOut]:
    """내 정원의 꽃. 꽃을 누르면 다른 사람에게 도움이 된 내 해결 방법을 보여 준다."""
    rows = db.scalars(
        select(Flower).where(Flower.owner_user_id == me.id).order_by(Flower.created_at.desc())
    ).all()
    return [
        FlowerOut(
            id=f.id,
            topic=f.topic,
            problem=f.problem_text,
            solution=f.solution_text,
            date=(f.created_at or datetime.now()).date(),
        )
        for f in rows
    ]
