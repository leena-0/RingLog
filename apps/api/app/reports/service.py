"""리포트 한 건 만들기: 숫자·근거 계산 → LLM 문장(실패해도 계속) → PDF → 우체통 저장."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import MailboxItem, ReportKind
from app.reports.facts import ReportFacts, collect
from app.reports.narrative import Narrative, write_narrative
from app.reports.periods import Period, PeriodKind
from app.reports.render import render_pdf
from app.services.llm import LLM

Renderer = Callable[[ReportFacts, Narrative], bytes]

KIND_OF = {
    PeriodKind.WEEK: ReportKind.WEEKLY,
    PeriodKind.QUARTER: ReportKind.QUARTER,
    PeriodKind.HALF: ReportKind.HALF,
}


@dataclass(frozen=True)
class Report:
    facts: ReportFacts
    narrative: Narrative
    pdf: bytes

    @property
    def kind(self) -> ReportKind:
        return KIND_OF[self.facts.period.kind]

    @property
    def title(self) -> str:
        p = self.facts.period
        if p.kind == PeriodKind.WEEK:
            return f"주간 리포트 {p.label}"
        return f"평가 근거 패키지 {p.label}"

    @property
    def filename(self) -> str:
        """HTTP 헤더에 그대로 넣을 수 있게 영문·숫자만 쓴다."""
        p = self.facts.period
        prefix = f"ringtopia-{self.kind.value}-{self.facts.user_id}"
        return f"{prefix}-{p.start:%Y%m%d}-{p.end:%Y%m%d}.pdf"


def build_report(
    session: Session,
    user_id: int,
    period: Period,
    *,
    llm: LLM | None,
    slack_base_url: str | None = None,
    now: datetime | None = None,
    render: Renderer = render_pdf,
) -> Report:
    facts = collect(session, user_id, period, slack_base_url=slack_base_url, now=now)
    narrative = write_narrative(facts, llm)
    return Report(facts, narrative, render(facts, narrative))


def to_mailbox(report: Report, now: datetime) -> MailboxItem:
    p = report.facts.period
    return MailboxItem(
        user_id=report.facts.user_id,
        kind=report.kind,
        period_start=p.start,
        period_end=p.end,
        title=report.title,
        filename=report.filename,
        pdf=report.pdf,
        pending_link_count=report.facts.pending_total,
        llm_used=report.narrative.llm_ok,
        created_at=now,
    )
