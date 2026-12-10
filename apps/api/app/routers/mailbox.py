"""우체통: 확인이 필요한 연결과 소식(도착한 리포트·받은 꽃). API_CONTRACT의 '우체통' 부분.

linker가 어느 목표인지 애매하다고 본 항목(goal_links.status = pending)을 본인이 고른다.
한 항목에 후보 목표가 여럿이면 한 줄로 묶어 보여 주고, 고르면 나머지 후보는 거절한다.
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.db import get_db
from app.models import (
    Flower,
    Goal,
    GoalLink,
    GoalMember,
    Journal,
    JournalItem,
    LinkSource,
    LinkStatus,
    MailboxItem,
)
from app.reports.facts import slack_url
from app.services.linker import remember_alias
from app.services.notifications import news_for
from app.slack import workspaces

router = APIRouter(prefix="/api", tags=["mailbox"])

DB = Annotated[Session, Depends(get_db)]


class CandidateOut(BaseModel):
    goal_id: int
    title: str
    confidence: float


class PendingLinkOut(BaseModel):
    link_id: int  # 이 항목의 대표 연결 (확신도가 가장 높은 후보)
    item_id: int
    date: date
    text: str
    parent_text: str | None
    slack_permalink: str | None  # Slack 원문. 워크스페이스 주소를 모르면 None
    candidates: list[CandidateOut]  # 확신도 높은 순


class ResolveIn(BaseModel):
    goal_id: int | None  # None = 목표 밖 업무


@router.get("/mailbox/pending-links", response_model=list[PendingLinkOut])
def pending_links(db: DB, me: CurrentUser) -> list[PendingLinkOut]:
    rows = db.execute(
        select(GoalLink, JournalItem, Journal, Goal.title)
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .join(Goal, Goal.id == GoalLink.goal_id)
        .where(Journal.user_id == me.id, GoalLink.status == LinkStatus.PENDING)
        .order_by(Journal.work_date.desc(), JournalItem.id, GoalLink.confidence.desc())
    ).all()
    base = workspaces.base_url_for_user(db, me.id)
    by_item: dict[int, PendingLinkOut] = {}
    for link, item, journal, title in rows:
        out = by_item.get(item.id)
        if out is None:
            out = by_item[item.id] = PendingLinkOut(
                link_id=link.id,
                item_id=item.id,
                date=journal.work_date,
                text=item.text,
                parent_text=item.parent_text,
                slack_permalink=slack_url(base, journal.slack_channel_id, journal.slack_ts),
                candidates=[],
            )
        out.candidates.append(
            CandidateOut(goal_id=link.goal_id, title=title, confidence=link.confidence or 0.0)
        )
    return list(by_item.values())


def _resolve(item: JournalItem, goal_id: int | None, now: datetime) -> None:
    """고른 목표로 확정하고 나머지 대기 후보는 거절한다. goal_id가 없으면 모두 거절(목표 밖)."""
    chosen = None
    for other in item.links:
        if other.goal_id == goal_id:
            chosen = other
        elif other.status == LinkStatus.PENDING:
            other.status, other.source, other.decided_at = LinkStatus.REJECTED, LinkSource.USER, now
    if goal_id is not None:
        if chosen is None:
            chosen = GoalLink(goal_id=goal_id, confidence=1.0)
            item.links.append(chosen)
        chosen.status, chosen.source, chosen.decided_at = LinkStatus.CONFIRMED, LinkSource.USER, now


@router.post("/goal-links/{link_id}/resolve", status_code=204)
def resolve_link(link_id: int, body: ResolveIn, db: DB, me: CurrentUser) -> Response:
    """고른 목표로 확정하고 나머지 후보는 거절한다. goal_id가 없으면 목표 밖 업무(모두 거절).

    후보에 없던 내 목표를 골라도 된다. 업무에 상위 프로젝트 이름이 있으면 같은 일지의 같은 상위
    업무도 같이 정하고, 그 이름을 이 목표의 별칭으로 기억해 다음 일지부터 바로 확정한다.
    """
    link = db.get(GoalLink, link_id)
    item = db.get(JournalItem, link.journal_item_id) if link else None
    if link is None or item is None or item.journal.user_id != me.id:
        raise HTTPException(status_code=404, detail="연결을 찾을 수 없어요")
    if body.goal_id is not None and db.get(GoalMember, (body.goal_id, me.id)) is None:
        raise HTTPException(status_code=400, detail="내 목표가 아니에요")
    now = datetime.now()
    _resolve(item, body.goal_id, now)
    if item.parent_text:
        # 같은 일지에서 같은 상위 프로젝트 아래 업무는 같은 답으로 정한다.
        for sibling in item.journal.items:
            if (
                sibling.id != item.id
                and sibling.parent_text == item.parent_text
                and any(other.status == LinkStatus.PENDING for other in sibling.links)
            ):
                _resolve(sibling, body.goal_id, now)
        if body.goal_id is not None:
            # 다음 일지부터 이 상위 이름은 이 목표로 바로 확정한다.
            remember_alias(db, me.id, item.parent_text, body.goal_id)
    db.commit()
    return Response(status_code=204)


# ---------- 소식: 도착한 리포트와 받은 꽃 ----------


class NewsOut(BaseModel):
    key: str  # report:<id> / flower:<id>
    kind: str  # weekly / quarter / half / flower
    title: str
    body: str
    created_at: datetime
    read: bool
    report_id: int | None
    flower_id: int | None
    period_start: date | None
    period_end: date | None


@router.get("/mailbox/news", response_model=list[NewsOut])
def mailbox_news(db: DB, me: CurrentUser) -> list[NewsOut]:
    """우체통 '소식'. 최근 것부터. 리포트는 PDF를 처음 열면 읽은 것이 된다."""
    return [NewsOut(**n.__dict__) for n in news_for(db, me.id)]


@router.post("/mailbox/flowers/{flower_id}/read", status_code=204)
def read_flower(flower_id: int, db: DB, me: CurrentUser) -> Response:
    flower = db.get(Flower, flower_id)
    if flower is None or flower.owner_user_id != me.id:  # 남의 꽃은 없는 것처럼 404
        raise HTTPException(status_code=404, detail="꽃 알림을 찾을 수 없어요")
    if flower.read_at is None:
        flower.read_at = datetime.now()
        db.commit()
    return Response(status_code=204)


@router.post("/mailbox/news/read-all", status_code=204)
def read_all_news(db: DB, me: CurrentUser) -> Response:
    """소식을 모두 읽음으로. (확인 필요 항목은 답해야 사라지므로 그대로 둔다)"""
    now = datetime.now()
    for r in db.scalars(
        select(MailboxItem).where(MailboxItem.user_id == me.id, MailboxItem.read_at.is_(None))
    ):
        r.read_at = now
    for f in db.scalars(
        select(Flower).where(Flower.owner_user_id == me.id, Flower.read_at.is_(None))
    ):
        f.read_at = now
    db.commit()
    return Response(status_code=204)
