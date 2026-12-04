from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Goal, GoalMember, GoalStatus
from app.services.workdays import Building, buildings

router = APIRouter(prefix="/goals", tags=["goals"])

DB = Annotated[Session, Depends(get_db)]


class MemberOut(BaseModel):
    user_id: int
    name: str
    work_days: int


class BuildingOut(BaseModel):
    id: int
    title: str
    quarter_id: int
    is_shared: bool
    status: GoalStatus
    completed_at: datetime | None
    work_days: int  # 참여자 작업일 합
    floors: int  # 완성된 층 수
    floor_progress: int  # 짓고 있는 층에 쌓인 작업일
    members: list[MemberOut]

    @classmethod
    def of(cls, b: Building) -> "BuildingOut":
        g = b.goal
        return cls(
            id=g.id,
            title=g.title,
            quarter_id=g.quarter_id,
            is_shared=g.is_shared,
            status=g.status,
            completed_at=g.completed_at,
            work_days=b.work_days,
            floors=b.floors,
            floor_progress=b.floor_progress,
            members=[MemberOut(**vars(m)) for m in b.members],
        )


@router.get("", response_model=list[BuildingOut])
def list_goals(
    db: DB, quarter_id: int | None = Query(None), user_id: int | None = Query(None)
) -> list[BuildingOut]:
    """목표별 작업일·층수. quarter_id, user_id(참여자)로 거를 수 있다."""
    query = select(Goal).order_by(Goal.id)
    if quarter_id is not None:
        query = query.where(Goal.quarter_id == quarter_id)
    if user_id is not None:
        query = query.join(GoalMember).where(GoalMember.user_id == user_id)
    return [BuildingOut.of(b) for b in buildings(db, db.scalars(query))]


@router.get("/{goal_id}", response_model=BuildingOut)
def get_goal(goal_id: int, db: DB) -> BuildingOut:
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="목표를 찾을 수 없습니다.")
    return BuildingOut.of(buildings(db, [goal])[0])
