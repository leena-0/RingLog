from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.core.auth import CurrentUser, current_user
from app.core.db import get_db
from app.models import (
    CriterionStatus,
    Goal,
    GoalCriterion,
    GoalKind,
    GoalKpi,
    GoalMember,
    GoalStatus,
    JournalItem,
    Kpi,
    KpiDirection,
    KpiRole,
    Quarter,
)
from app.routers.kpis import KpiProgressOut
from app.services.kpis import GoalKpiView, goal_kpis
from app.services.workdays import Building, buildings

router = APIRouter(prefix="/goals", tags=["goals"], dependencies=[Depends(current_user)])

DB = Annotated[Session, Depends(get_db)]


class MemberOut(BaseModel):
    user_id: int
    name: str
    work_days: int


class GoalKpiOut(BaseModel):
    kpi_id: int
    name: str
    unit: str
    direction: KpiDirection
    role: KpiRole  # measured: 이 KPI로 진척을 잰다 / contribution: 기여 대상
    hypothesis: str | None
    progress: KpiProgressOut | None  # 기여 대상이면 null

    @classmethod
    def of(cls, v: GoalKpiView) -> "GoalKpiOut":
        return cls(
            kpi_id=v.kpi.id,
            name=v.kpi.name,
            unit=v.kpi.unit,
            direction=v.kpi.direction,
            role=v.role,
            hypothesis=v.hypothesis,
            progress=KpiProgressOut.of(v.progress) if v.progress else None,
        )


class EvidenceOut(BaseModel):
    journal_item_id: int
    journal_id: int
    work_date: date
    text: str


class CriterionOut(BaseModel):
    id: int
    seq: int
    title: str
    status: CriterionStatus  # 본인 보고
    done_at: datetime | None
    deliverable_url: str | None
    reported_by_id: int | None
    evidence: list[EvidenceOut]

    @classmethod
    def of(cls, c: GoalCriterion) -> "CriterionOut":
        return cls(
            id=c.id,
            seq=c.seq,
            title=c.title,
            status=c.status,
            done_at=c.done_at,
            deliverable_url=c.deliverable_url,
            reported_by_id=c.reported_by_id,
            evidence=[
                EvidenceOut(
                    journal_item_id=i.id,
                    journal_id=i.journal_id,
                    work_date=i.journal.work_date,
                    text=i.text,
                )
                for i in c.evidence
            ],
        )


class BuildingOut(BaseModel):
    id: int
    title: str
    quarter_id: int
    kind: GoalKind  # 측정 대상 KPI가 있으면 quantitative
    is_shared: bool
    status: GoalStatus
    completed_at: datetime | None
    work_days: int  # 참여자 작업일 합
    floors: int  # 완성된 층 수
    floor_progress: int  # 짓고 있는 층에 쌓인 작업일
    members: list[MemberOut]
    kpis: list[GoalKpiOut]
    criteria: list[CriterionOut]

    @classmethod
    def of(cls, b: Building) -> "BuildingOut":
        g = b.goal
        return cls(
            id=g.id,
            title=g.title,
            quarter_id=g.quarter_id,
            kind=g.kind,
            is_shared=g.is_shared,
            status=g.status,
            completed_at=g.completed_at,
            work_days=b.work_days,
            floors=b.floors,
            floor_progress=b.floor_progress,
            members=[MemberOut(**vars(m)) for m in b.members],
            kpis=[GoalKpiOut.of(v) for v in goal_kpis(g)],
            criteria=[CriterionOut.of(c) for c in g.criteria],
        )


def _goals(company_id: int | None) -> Select[tuple[Goal]]:
    """내 회사 분기의 목표. 응답에 필요한 KPI·측정값·완료 기준·근거 일지를 한 번에 불러온다."""
    return (
        select(Goal)
        .join(Quarter, Quarter.id == Goal.quarter_id)
        .where(Quarter.company_id == company_id)
        .options(
            selectinload(Goal.kpi_links).selectinload(GoalKpi.kpi).selectinload(Kpi.measurements),
            selectinload(Goal.criteria)
            .selectinload(GoalCriterion.evidence)
            .selectinload(JournalItem.journal),
        )
    )


@router.get("", response_model=list[BuildingOut])
def list_goals(
    db: DB,
    me: CurrentUser,
    quarter_id: int | None = Query(None),
    user_id: int | None = Query(None),
) -> list[BuildingOut]:
    """목표별 작업일·층수. quarter_id, user_id(참여자)로 거를 수 있다."""
    query = _goals(me.company_id).order_by(Goal.id)
    if quarter_id is not None:
        query = query.where(Goal.quarter_id == quarter_id)
    if user_id is not None:
        query = query.join(GoalMember).where(GoalMember.user_id == user_id)
    return [BuildingOut.of(b) for b in buildings(db, db.scalars(query))]


@router.get("/{goal_id}", response_model=BuildingOut)
def get_goal(goal_id: int, db: DB, me: CurrentUser) -> BuildingOut:
    goal = db.scalar(_goals(me.company_id).where(Goal.id == goal_id))
    if goal is None:
        raise HTTPException(status_code=404, detail="목표를 찾을 수 없습니다.")
    return BuildingOut.of(buildings(db, [goal])[0])
