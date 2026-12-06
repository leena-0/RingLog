"""테스트 데이터 도우미. 목표는 KPI 연결이 있어야 저장되므로 KPI를 쉽게 만든다."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GoalKpi, Kpi, KpiDirection, KpiRole, Quarter


def make_kpi(
    session: Session,
    quarter: Quarter,
    name: str = "DAU",
    *,
    direction: KpiDirection = KpiDirection.INCREASE,
    baseline: float = 100,
    target: float = 200,
    unit: str = "명",
) -> Kpi:
    kpi = Kpi(
        quarter_id=quarter.id,
        name=name,
        unit=unit,
        direction=direction,
        baseline=baseline,
        target=target,
    )
    session.add(kpi)
    session.flush()
    return kpi


def kpi_links(session: Session, quarter: Quarter) -> list[GoalKpi]:
    """그 분기의 KPI 하나에 기여 대상으로 연결. 분기마다 KPI를 한 번만 만든다."""
    kpi = session.scalar(select(Kpi).where(Kpi.quarter_id == quarter.id, Kpi.name == "DAU"))
    kpi = kpi or make_kpi(session, quarter)
    return [GoalKpi(kpi_id=kpi.id, role=KpiRole.CONTRIBUTION)]
