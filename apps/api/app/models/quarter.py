from datetime import date

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Quarter(Base):
    """분기. 나무 가운데 건물은 현재 분기, 지난 분기는 나이테 한 겹."""

    __tablename__ = "quarters"
    __table_args__ = (
        UniqueConstraint("year", "quarter"),
        CheckConstraint("quarter BETWEEN 1 AND 4", name="quarter_range"),
        CheckConstraint("start_date <= end_date", name="quarter_dates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    quarter: Mapped[int]
    start_date: Mapped[date]
    end_date: Mapped[date]

    @property
    def label(self) -> str:
        return f"{self.year} Q{self.quarter}"
