from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Quarter(Base):
    """분기. 나무 가운데 건물은 현재 분기, 지난 분기는 나이테 한 겹.

    분기는 회사마다 따로 있다. 회사 목표·KPI·개인 목표가 분기에 매달리므로
    분기의 회사가 곧 그 목표·KPI의 회사다. 조회는 항상 내 회사 분기로 거른다.
    """

    __tablename__ = "quarters"
    __table_args__ = (
        UniqueConstraint("company_id", "year", "quarter"),
        CheckConstraint("quarter BETWEEN 1 AND 4", name="quarter_range"),
        CheckConstraint("start_date <= end_date", name="quarter_dates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    year: Mapped[int]
    quarter: Mapped[int]
    start_date: Mapped[date]
    end_date: Mapped[date]

    @property
    def label(self) -> str:
        return f"{self.year} Q{self.quarter}"
