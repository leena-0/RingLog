from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.auth import CurrentUser, current_user
from app.core.db import get_db
from app.models import Goal, GoalKpi, Kpi, KpiDirection, KpiRole, Quarter
from app.services.kpis import KpiProgress, progress

router = APIRouter(prefix="/kpis", tags=["kpis"], dependencies=[Depends(current_user)])

DB = Annotated[Session, Depends(get_db)]


class KpiProgressOut(BaseModel):
    baseline: float
    target: float
    current: float
    measured_on: date | None  # None이면 측정값이 없어 시작값을 current로 썼다
    achievement_rate: float  # 달성률(%). 소수 첫째 자리까지

    @classmethod
    def of(cls, p: KpiProgress) -> "KpiProgressOut":
        return cls(
            baseline=p.kpi.baseline,
            target=p.kpi.target,
            current=p.current,
            measured_on=p.measured_on,
            achievement_rate=round(p.achievement * 100, 1),
        )


class KpiOut(BaseModel):
    id: int
    quarter_id: int
    department_id: int | None
    name: str
    unit: str
    direction: KpiDirection
    description: str | None
    progress: KpiProgressOut

    @classmethod
    def of(cls, kpi: Kpi) -> "KpiOut":
        return cls(
            id=kpi.id,
            quarter_id=kpi.quarter_id,
            department_id=kpi.department_id,
            name=kpi.name,
            unit=kpi.unit,
            direction=kpi.direction,
            description=kpi.description,
            progress=KpiProgressOut.of(progress(kpi)),
        )


class MeasurementOut(BaseModel):
    measured_on: date
    value: float


class LinkedGoalOut(BaseModel):
    id: int
    title: str
    role: KpiRole  # 이 목표에서 이 KPI의 역할
    hypothesis: str | None


class KpiDetailOut(KpiOut):
    measurements: list[MeasurementOut]  # 추이
    goals: list[LinkedGoalOut]


def _with_measurements(company_id: int | None):
    """내 회사 분기의 KPI만. 다른 회사 KPI는 없는 것처럼 한다."""
    return (
        select(Kpi)
        .join(Quarter, Quarter.id == Kpi.quarter_id)
        .where(Quarter.company_id == company_id)
        .options(selectinload(Kpi.measurements))
    )


@router.get("", response_model=list[KpiOut])
def list_kpis(
    db: DB,
    me: CurrentUser,
    quarter_id: int | None = Query(None),
    department_id: int | None = Query(None),
) -> list[KpiOut]:
    query = _with_measurements(me.company_id).order_by(Kpi.id)
    if quarter_id is not None:
        query = query.where(Kpi.quarter_id == quarter_id)
    if department_id is not None:
        query = query.where(Kpi.department_id == department_id)
    return [KpiOut.of(k) for k in db.scalars(query)]


@router.get("/{kpi_id}", response_model=KpiDetailOut)
def get_kpi(kpi_id: int, db: DB, me: CurrentUser) -> KpiDetailOut:
    kpi = db.scalar(_with_measurements(me.company_id).where(Kpi.id == kpi_id))
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI를 찾을 수 없습니다.")
    links = db.execute(
        select(Goal, GoalKpi.role, GoalKpi.hypothesis)
        .join(GoalKpi, GoalKpi.goal_id == Goal.id)
        .where(GoalKpi.kpi_id == kpi_id)
        .order_by(Goal.id)
    ).all()
    return KpiDetailOut(
        **KpiOut.of(kpi).model_dump(),
        measurements=[
            MeasurementOut(measured_on=m.measured_on, value=m.value) for m in kpi.measurements
        ],
        goals=[LinkedGoalOut(id=g.id, title=g.title, role=r, hypothesis=h) for g, r, h in links],
    )
