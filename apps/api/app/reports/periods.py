"""리포트 기간. 주는 월~일, 평가 기간은 분기 또는 반기(1·2분기 = 상반기, 3·4분기 = 하반기)."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Quarter


def local_now() -> datetime:
    """회사 시간대(settings.timezone)의 현재 시각 (naive). DB의 다른 시각 컬럼과 같은 기준이다."""
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)


def utc_from_db(value: datetime) -> datetime:
    """server_default=func.now() 컬럼은 시간대 없는 UTC다. (SQLite CURRENT_TIMESTAMP)

    UTC를 붙여 응답에 `+00:00`이 들어가게 한다. 브라우저가 현지 시각으로 잘못 읽지 않는다.
    """
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def local_date_from_db(value: datetime) -> date:
    """func.now()로 저장한 UTC 시각의 회사 시간대 날짜.

    한국 시간 오전 9시 전에 만든 것이 전날로 보이지 않게 한다.
    """
    return utc_from_db(value).astimezone(ZoneInfo(settings.timezone)).date()


class PeriodKind(StrEnum):
    WEEK = "week"
    QUARTER = "quarter"
    HALF = "half"


@dataclass(frozen=True)
class Period:
    kind: PeriodKind
    start: date
    end: date  # 포함
    label: str

    def contains(self, day: date) -> bool:
        return self.start <= day <= self.end


def week_of(day: date) -> Period:
    """day가 들어 있는 월~일 주."""
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    return Period(PeriodKind.WEEK, start, end, f"{start:%Y.%m.%d} ~ {end:%m.%d}")


def quarter_period(q: Quarter) -> Period:
    return Period(PeriodKind.QUARTER, q.start_date, q.end_date, f"{q.year}년 {q.quarter}분기")


def half_of(quarter: int) -> int:
    return 1 if quarter <= 2 else 2


def half_period(session: Session, company_id: int | None, year: int, half: int) -> Period | None:
    """그 회사 반기에 속한 분기들의 첫날~마지막 날. 분기가 하나도 없으면 None."""
    quarters = session.scalars(
        select(Quarter).where(
            Quarter.company_id == company_id,
            Quarter.year == year,
            Quarter.quarter.in_([2 * half - 1, 2 * half]),
        )
    ).all()
    if not quarters:
        return None
    return Period(
        PeriodKind.HALF,
        min(q.start_date for q in quarters),
        max(q.end_date for q in quarters),
        f"{year}년 {'상' if half == 1 else '하'}반기",
    )


_EVAL = re.compile(r"^(\d{4})-([QH])([1-4])$")


def parse_evaluation(session: Session, company_id: int | None, value: str) -> Period | None:
    """그 회사의 '2026-Q4' 또는 '2026-H2'. 없는 분기면 None."""
    m = _EVAL.match(value.strip().upper())
    if not m:
        return None
    year, kind, n = int(m[1]), m[2], int(m[3])
    if kind == "H":
        return half_period(session, company_id, year, n) if n <= 2 else None
    q = session.scalar(
        select(Quarter).where(
            Quarter.company_id == company_id, Quarter.year == year, Quarter.quarter == n
        )
    )
    return quarter_period(q) if q else None
