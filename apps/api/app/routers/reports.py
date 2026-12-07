"""리포트와 우체통 리포트. API_CONTRACT의 '우체통' 부분.

모두 로그인한 사용자(CurrentUser) 본인 것만 다룬다. 리포트에는 본인이 참여한 목표와 본인
일지만 들어간다. (동료 기록은 건물 층수 숫자로만)

- GET /api/reports/weekly?week=last         주간 카드 JSON (숫자만, LLM 없음)
- GET /api/reports/weekly.pdf?week=last     개인 주간 리포트 PDF
- GET /api/reports/evidence.pdf?quarter_id= 평가 근거 패키지 PDF (또는 period=2026-Q4 / 2026-H2)
- GET /api/mailbox/reports                  우체통에 저장된 리포트 목록
- GET /api/mailbox/reports/{id}/pdf         저장된 리포트 PDF. 처음 열면 읽음으로 기록
"""

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, undefer

from app.core.auth import CurrentUser
from app.core.config import settings
from app.core.db import get_db
from app.models import (
    Company,
    Flower,
    GoalLink,
    HelpCard,
    HelpCardStatus,
    ItemType,
    Journal,
    JournalItem,
    LinkStatus,
    MailboxItem,
    Quarter,
    ReportKind,
    User,
)
from app.reports.facts import ReportFacts, collect
from app.reports.narrative import report_llm
from app.reports.periods import Period, local_now, parse_evaluation, quarter_period, week_of
from app.reports.service import build_report
from app.services.llm import LLM
from app.slack import workspaces

router = APIRouter(prefix="/api", tags=["reports"])

DB = Annotated[Session, Depends(get_db)]


def get_report_llm() -> LLM | None:
    """테스트에서 바꿔 끼운다."""
    return report_llm()


ReportLLM = Annotated[LLM | None, Depends(get_report_llm)]
Week = Annotated[str, Query(description="last(지난주) 또는 그 주의 아무 날짜 YYYY-MM-DD. 월~일 주")]


def _week(value: str) -> Period:
    if value == "last":
        return week_of(local_now().date() - timedelta(days=7))
    try:
        return week_of(date.fromisoformat(value))
    except ValueError as e:
        raise HTTPException(status_code=422, detail="week는 last 또는 YYYY-MM-DD예요") from e


def _slack_base(db: Session, user_id: int) -> str | None:
    """Slack 원문 링크용 주소: 그 사람 회사(워크스페이스) 주소."""
    user = db.get(User, user_id)
    company = db.get(Company, user.company_id) if user and user.company_id else None
    return workspaces.base_url(company) or settings.slack_workspace_url or None


def _pdf(content: bytes, filename: str) -> Response:
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _report_pdf(db: Session, user_id: int, period: Period, llm: LLM | None) -> Response:
    try:
        report = build_report(
            db, user_id, period, llm=llm, slack_base_url=_slack_base(db, user_id), now=local_now()
        )
    except OSError as e:  # WeasyPrint가 Pango를 찾지 못함
        raise HTTPException(status_code=503, detail=f"PDF를 만들 수 없어요: {e}") from e
    return _pdf(report.pdf, report.filename)


# ---------- 주간 카드 (JSON) ----------


class WeeklyRowOut(BaseModel):
    goal_id: int
    title: str
    week_days: int  # 이번 주 내 작업일
    total_days: int  # 목표 전체 작업일 (참여자 합, 층수 기준)
    floors: int


class WeeklyLinkOut(BaseModel):
    """프론트 MyLink와 같은 모양."""

    link_id: int
    item_id: int
    date: date
    text: str
    parent_text: str | None
    confidence: float
    status: LinkStatus
    slack_permalink: str | None


class OutOfGoalOut(BaseModel):
    date: date
    text: str


class BlockerOut(BaseModel):
    date: date
    problem: str
    solution: str | None  # 없으면 미해결
    status: str  # resolved | unresolved


class WeeklyReportOut(BaseModel):
    week_start: date
    week_end: date
    rows: list[WeeklyRowOut]
    highlights: list[WeeklyLinkOut]  # 확정된 수행 연결 최근 3개
    idle_goals: list[str]
    out_of_goal: list[OutOfGoalOut]  # 어느 목표에도 확정·확인 대기 연결이 없는 수행 항목
    blockers: list[BlockerOut]  # 막힌 점 → 해결 조치 → 현재 상태
    pending_count: int
    help_given: int  # 이번 주 내 해결 경험이 고른 받은 꽃
    help_received: int  # 이번 주 해결 가이드 리포트까지 받은 내 막힌 일 카드
    flowers_received: int


def _highlights(db: Session, facts: ReportFacts) -> list[WeeklyLinkOut]:
    if not facts.recognized:
        return []
    rows = db.execute(
        select(GoalLink, JournalItem.text, Journal.work_date)
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(
            GoalLink.journal_item_id.in_(facts.recognized),
            GoalLink.goal_id.in_([g.goal_id for g in facts.goals]),
            GoalLink.status == LinkStatus.CONFIRMED,
        )
        .order_by(Journal.work_date, JournalItem.seq, GoalLink.id)
    ).all()
    out = [
        WeeklyLinkOut(
            link_id=link.id,
            item_id=link.journal_item_id,
            date=work_date,
            text=text,
            parent_text=None,
            confidence=link.confidence if link.confidence is not None else 1.0,
            status=link.status,
            slack_permalink=(
                ev.slack_url if (ev := facts.all_items.get(link.journal_item_id)) else None
            ),
        )  # fmt: skip
        for link, text, work_date in rows
    ]
    return out[-3:]


def _out_of_goal(db: Session, user_id: int, period: Period) -> list[OutOfGoalOut]:
    items = db.scalars(
        select(JournalItem)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(
            Journal.user_id == user_id,
            Journal.work_date >= period.start,
            Journal.work_date <= period.end,
            JournalItem.item_type == ItemType.DONE,
        )
        .options(selectinload(JournalItem.links), selectinload(JournalItem.journal))
        .order_by(Journal.work_date, JournalItem.seq)
    )
    live = (LinkStatus.CONFIRMED, LinkStatus.PENDING)
    return [
        OutOfGoalOut(date=it.journal.work_date, text=it.text)
        for it in items
        if not any(ln.status in live for ln in it.links)
    ]


def _in_week(column, period: Period):
    return (func.date(column) >= period.start) & (func.date(column) <= period.end)


@router.get("/reports/weekly", response_model=WeeklyReportOut)
def weekly_report(db: DB, me: CurrentUser, week: Week = "last") -> WeeklyReportOut:
    period = _week(week)
    facts = collect(db, me.id, period, slack_base_url=_slack_base(db, me.id))
    flowers = db.scalar(
        select(func.count(Flower.id)).where(
            Flower.owner_user_id == me.id, _in_week(Flower.created_at, period)
        )
    )
    helped = db.scalar(
        select(func.count(HelpCard.id)).where(
            HelpCard.user_id == me.id,
            HelpCard.status == HelpCardStatus.REPORTED,
            _in_week(HelpCard.updated_at, period),
        )
    )
    return WeeklyReportOut(
        week_start=period.start,
        week_end=period.end,
        rows=[
            WeeklyRowOut(
                goal_id=g.goal_id,
                title=g.title,
                week_days=g.period_days,
                total_days=g.goal_total_days,
                floors=g.floors,
            )
            for g in facts.goals
        ],
        highlights=_highlights(db, facts),
        idle_goals=[g.title for g in facts.idle_goals],
        out_of_goal=_out_of_goal(db, me.id, period),
        blockers=[
            BlockerOut(
                date=b.evidence.work_date,
                problem=b.evidence.quote,
                solution=b.solution.quote if b.solution else None,
                status="resolved" if b.solution else "unresolved",
            )
            for b in facts.blockers
        ],
        pending_count=facts.pending_total,
        help_given=flowers or 0,
        help_received=helped or 0,
        flowers_received=flowers or 0,
    )


# ---------- PDF ----------


@router.get("/reports/weekly.pdf", response_class=Response)
def weekly_pdf(db: DB, me: CurrentUser, llm: ReportLLM, week: Week = "last") -> Response:
    return _report_pdf(db, me.id, _week(week), llm)


@router.get("/reports/evidence.pdf", response_class=Response)
def evidence_pdf(
    db: DB,
    me: CurrentUser,
    llm: ReportLLM,
    quarter_id: Annotated[int | None, Query(description="분기 id")] = None,
    period: Annotated[str | None, Query(description="분기 2026-Q4 또는 반기 2026-H2")] = None,
) -> Response:
    """평가 근거 패키지. quarter_id 또는 period 중 하나."""
    if (quarter_id is None) == (period is None):
        raise HTTPException(status_code=422, detail="quarter_id와 period 중 하나만 주세요")
    if quarter_id is not None:
        q = db.get(Quarter, quarter_id)
        p = quarter_period(q) if q and q.company_id == me.company_id else None
    else:
        p = parse_evaluation(db, me.company_id, period or "")
    if p is None:
        raise HTTPException(status_code=404, detail="기간을 찾을 수 없어요")
    return _report_pdf(db, me.id, p, llm)


# ---------- 우체통에 저장된 리포트 ----------


class MailboxReportOut(BaseModel):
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


@router.get("/mailbox/reports", response_model=list[MailboxReportOut])
def mailbox_reports(db: DB, me: CurrentUser) -> list[MailboxReportOut]:
    items = db.scalars(
        select(MailboxItem).where(MailboxItem.user_id == me.id).order_by(MailboxItem.id.desc())
    )
    return [
        MailboxReportOut(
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
            pdf_url=f"/api/mailbox/reports/{i.id}/pdf",
        )
        for i in items
    ]


@router.get("/mailbox/reports/{item_id}/pdf", response_class=Response)
def mailbox_report_pdf(item_id: int, db: DB, me: CurrentUser) -> Response:
    """우체통 리포트 PDF. 주인이 처음 열면 읽은 것으로 기록한다."""
    item = db.scalar(
        select(MailboxItem).where(MailboxItem.id == item_id).options(undefer(MailboxItem.pdf))
    )
    if item is None or item.user_id != me.id:  # 남의 우체통은 없는 것처럼 404
        raise HTTPException(status_code=404, detail="우체통 리포트를 찾을 수 없어요")
    if item.read_at is None:
        item.read_at = local_now()
        db.commit()
    return _pdf(item.pdf, item.filename)
