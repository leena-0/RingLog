from datetime import date, datetime

from sqlalchemy import CheckConstraint, Float, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import KpiDirection, db_enum


class Kpi(Base):
    """분기 KPI (DAU, MAU, 월매출, 영업이익 등). 시작값에서 목표값으로 가는 것이 목표다.

    같은 지표라도 분기마다 시작값·목표값이 달라서 분기별로 한 행을 둔다.
    """

    __tablename__ = "kpis"
    __table_args__ = (
        UniqueConstraint("quarter_id", "name"),
        # 방향과 목표가 맞아야 달성률을 계산할 수 있다.
        CheckConstraint(
            "(direction = 'increase' AND target > baseline)"
            " OR (direction = 'decrease' AND target < baseline)",
            name="target_direction",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quarter_id: Mapped[int] = mapped_column(ForeignKey("quarters.id"), index=True)
    department_id: Mapped[int | None] = mapped_column(  # 관리 부서. 없으면 전사 KPI
        ForeignKey("departments.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(20))  # 명, %, 원, 분 ...
    direction: Mapped[KpiDirection] = mapped_column(db_enum(KpiDirection))
    baseline: Mapped[float] = mapped_column(Float)  # 분기 시작값
    target: Mapped[float] = mapped_column(Float)  # 분기 목표값
    description: Mapped[str | None] = mapped_column(Text)

    measurements: Mapped[list["KpiMeasurement"]] = relationship(
        back_populates="kpi", cascade="all, delete-orphan", order_by="KpiMeasurement.measured_on"
    )


class KpiMeasurement(Base):
    """KPI 측정값. 실데이터를 연동하면 같은 테이블에 쌓는다. (시연은 더미 값)"""

    __tablename__ = "kpi_measurements"
    __table_args__ = (UniqueConstraint("kpi_id", "measured_on"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kpi_id: Mapped[int] = mapped_column(ForeignKey("kpis.id", ondelete="CASCADE"))
    measured_on: Mapped[date]
    value: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    kpi: Mapped[Kpi] = relationship(back_populates="measurements")
