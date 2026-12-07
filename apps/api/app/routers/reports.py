"""리포트 PDF 내려받기와 우체통.

아직 로그인이 없어서 다른 API처럼 user_id로 사용자를 받는다. 로그인이 생기면 user_id 대신
세션 사용자를 쓰면 된다. 리포트에는 그 사용자가 참여한 목표와 그 사용자의 일지만 들어간다.
"""

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.core.config import settings
from app.core.db import get_db
from app.models import MailboxItem, ReportKind, User
from app.reports.narrative import report_llm
from app.reports.periods import Period, local_now, parse_evaluation, week_of
from app.reports.service import build_report
from app.services.llm import LLM

router = APIRouter(tags=["reports"])

DB = Annotated[Session, Depends(get_db)]


def get_report_llm() -> LLM | None:
    """테스트에서 바꿔 끼운다."""
    return report_llm()


ReportLLM = Annotated[LLM | None, Depends(get_report_llm)]


def _pdf(content: bytes, filename: str) -> Response:
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _report_pdf(db: Session, user_id: int, period: Period, llm: LLM | None) -> Response:
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")
    try:
        report = build_report(
            db, user_id, period, llm=llm, slack_base_url=settings.slack_workspace_url or None,
            now=local_now(),
        )  # fmt: skip
    except OSError as e:  # WeasyPrint가 Pango를 찾지 못함
        raise HTTPException(status_code=503, detail=f"PDF를 만들 수 없습니다: {e}") from e
    return _pdf(report.pdf, report.filename)


@router.get("/reports/weekly.pdf", response_class=Response)
def weekly_pdf(
    db: DB,
    llm: ReportLLM,
    user_id: int = Query(...),
    week_start: Annotated[
        date | None, Query(description="그 날짜가 든 월~일 주. 없으면 지난주")
    ] = None,
) -> Response:
    day = week_start or (local_now().date() - timedelta(days=7))
    return _report_pdf(db, user_id, week_of(day), llm)


@router.get("/reports/evaluation.pdf", response_class=Response)
def evaluation_pdf(
    db: DB,
    llm: ReportLLM,
    period: Annotated[str, Query(description="분기 2026-Q4 또는 반기 2026-H2")],
    user_id: int = Query(...),
) -> Response:
    p = parse_evaluation(db, period)
    if p is None:
        raise HTTPException(status_code=404, detail="기간을 찾을 수 없습니다.")
    return _report_pdf(db, user_id, p, llm)


class MailboxItemOut(BaseModel):
    id: int
    kind: ReportKind
    title: str
    period_start: date
    period_end: date
    pending_link_count: int
    llm_used: bool
    created_at: datetime
    read_at: datetime | None
    slack_sent_at: datetime | None
    pdf_url: str


@router.get("/mailbox", response_model=list[MailboxItemOut])
def list_mailbox(db: DB, user_id: int = Query(...)) -> list[MailboxItemOut]:
    items = db.scalars(
        select(MailboxItem).where(MailboxItem.user_id == user_id).order_by(MailboxItem.id.desc())
    )
    return [
        MailboxItemOut(
            id=i.id,
            kind=i.kind,
            title=i.title,
            period_start=i.period_start,
            period_end=i.period_end,
            pending_link_count=i.pending_link_count,
            llm_used=i.llm_used,
            created_at=i.created_at,
            read_at=i.read_at,
            slack_sent_at=i.slack_sent_at,
            pdf_url=f"/mailbox/{i.id}/pdf?user_id={user_id}",
        )
        for i in items
    ]


@router.get("/mailbox/{item_id}/pdf", response_class=Response)
def mailbox_pdf(item_id: int, db: DB, user_id: int = Query(...)) -> Response:
    """우체통 PDF. 주인이 처음 열면 읽은 것으로 기록한다."""
    item = db.scalar(
        select(MailboxItem).where(MailboxItem.id == item_id).options(undefer(MailboxItem.pdf))
    )
    if item is None or item.user_id != user_id:  # 남의 우체통은 없는 것처럼 404
        raise HTTPException(status_code=404, detail="우체통 항목을 찾을 수 없습니다.")
    if item.read_at is None:
        item.read_at = local_now()
        db.commit()
    return _pdf(item.pdf, item.filename)
