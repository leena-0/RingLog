"""우체통 '소식': 도착한 리포트(주간·분기·반기)와 내 정원에 핀 꽃.

우체통에는 두 가지가 들어온다.
- 확인 필요: AI가 어느 목표인지 헷갈린 일지 항목 (routers/mailbox.py pending-links)
- 소식: 여기서 만드는 알림. 리포트는 PDF를 처음 열면, 꽃은 알림을 누르면 읽은 것이 된다.
마을 우체통 숫자 = 확인 필요 항목 수 + 읽지 않은 소식 수.
"""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Flower, MailboxItem
from app.models.enums import ReportKind

REPORT_WORD = {
    ReportKind.WEEKLY: "주간 리포트",
    ReportKind.QUARTER: "분기 평가 근거 패키지",
    ReportKind.HALF: "반기 평가 근거 패키지",
}


@dataclass(frozen=True)
class News:
    key: str  # report:<id> / flower:<id>
    kind: str  # weekly / quarter / half / flower
    title: str
    body: str
    created_at: datetime
    read: bool
    report_id: int | None = None
    flower_id: int | None = None
    period_start: date | None = None
    period_end: date | None = None


def news_for(db: Session, user_id: int) -> list[News]:
    """최근 것부터."""
    out = [
        News(
            key=f"report:{r.id}",
            kind=r.kind.value,
            title=f"{REPORT_WORD[r.kind]}가 도착했어요",
            body=r.title,
            created_at=r.created_at,
            read=r.read_at is not None,
            report_id=r.id,
            period_start=r.period_start,
            period_end=r.period_end,
        )
        for r in db.scalars(select(MailboxItem).where(MailboxItem.user_id == user_id))
    ]
    out += [
        News(
            key=f"flower:{f.id}",
            kind="flower",
            title="정원에 꽃이 피었어요",
            body=f"내 해결 경험이 동료의 막힌 일 '{f.topic}'에 도움이 됐어요",
            created_at=f.created_at,
            read=f.read_at is not None,
            flower_id=f.id,
        )
        for f in db.scalars(select(Flower).where(Flower.owner_user_id == user_id))
    ]
    return sorted(out, key=lambda n: n.created_at, reverse=True)


def unread_news_count(db: Session, user_id: int) -> int:
    reports = db.scalar(
        select(func.count(MailboxItem.id)).where(
            MailboxItem.user_id == user_id, MailboxItem.read_at.is_(None)
        )
    )
    flowers = db.scalar(
        select(func.count(Flower.id)).where(
            Flower.owner_user_id == user_id, Flower.read_at.is_(None)
        )
    )
    return (reports or 0) + (flowers or 0)
