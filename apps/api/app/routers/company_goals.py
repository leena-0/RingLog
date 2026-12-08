"""관리자의 상위 목표(회사 목표) 관리. API_CONTRACT의 '상위 목표 관리 (관리자)' 부분.

관리자가 이번 분기 상위 목표를 정하면, 사원은 그중 하나를 골라 자기 목표(하위 목표)를 직접
만든다. (POST /api/goals) 관리자는 상위 목표마다 몇 개의 하위 목표가 걸려 있는지 숫자만 보고,
누가 어떤 목표를 만들었는지나 일지는 보지 않는다.

- GET    /api/admin/company-goals        이번 분기 상위 목표 + 걸린 하위 목표 수
- POST   /api/admin/company-goals        상위 목표 추가 (이번 분기)
- PATCH  /api/admin/company-goals/{id}   이름·KPI 설명 고치기
- DELETE /api/admin/company-goals/{id}   지우기. 하위 목표가 걸려 있으면 409
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import AdminUser
from app.core.db import get_db
from app.models import CompanyGoal, Goal, Quarter, User
from app.routers.village import CompanyGoalOut, _quarter

router = APIRouter(prefix="/api/admin/company-goals", tags=["admin"])

DB = Annotated[Session, Depends(get_db)]

DUPLICATE = "이번 분기에 같은 이름의 상위 목표가 있어요"
SHORT = "상위 목표 이름을 두 글자 이상 적어 주세요"
IN_USE = "이 상위 목표를 고른 목표가 있어 지울 수 없어요. 이름을 고쳐 주세요"


class AdminCompanyGoalOut(CompanyGoalOut):
    goal_count: int  # 이 상위 목표를 고른 하위 목표 수 (누구 것인지는 없음)


class CompanyGoalIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    kpi: str | None = Field(default=None, max_length=500)  # KPI·측정 기준 설명. 없으면 정성 목표


class CompanyGoalPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    kpi: str | None = Field(default=None, max_length=500)


def _clean(text: str | None) -> str | None:
    return " ".join((text or "").split()) or None


def _goal_count(db: Session, company_goal_id: int) -> int:
    query = select(func.count(Goal.id)).where(Goal.company_goal_id == company_goal_id)
    return db.scalar(query) or 0


def _out(db: Session, c: CompanyGoal) -> AdminCompanyGoalOut:
    return AdminCompanyGoalOut(
        **CompanyGoalOut.of(c).model_dump(), goal_count=_goal_count(db, c.id)
    )


def _mine(db: Session, me: User, company_goal_id: int) -> CompanyGoal:
    """내 회사 상위 목표. 다른 회사 것은 없는 것처럼 404."""
    c = db.get(CompanyGoal, company_goal_id)
    q = db.get(Quarter, c.quarter_id) if c else None
    if c is None or q is None or q.company_id != me.company_id:
        raise HTTPException(status_code=404, detail="상위 목표를 찾을 수 없어요")
    return c


@router.get("", response_model=list[AdminCompanyGoalOut])
def list_company_goals(db: DB, admin: AdminUser) -> list[AdminCompanyGoalOut]:
    q = _quarter(db, admin)
    rows = db.scalars(
        select(CompanyGoal).where(CompanyGoal.quarter_id == q.id).order_by(CompanyGoal.id)
    )
    return [_out(db, c) for c in rows]


@router.post("", response_model=AdminCompanyGoalOut, status_code=201)
def create_company_goal(body: CompanyGoalIn, db: DB, admin: AdminUser) -> AdminCompanyGoalOut:
    """이번 분기 상위 목표를 추가한다. 분기가 없는 새 회사면 달력 분기를 먼저 만든다."""
    q = _quarter(db, admin)
    title = _clean(body.title)
    if title is None or len(title) < 2:
        raise HTTPException(status_code=422, detail=SHORT)
    same = select(CompanyGoal.id).where(
        CompanyGoal.quarter_id == q.id, func.lower(CompanyGoal.title) == title.lower()
    )
    if db.scalar(same) is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE)
    c = CompanyGoal(quarter_id=q.id, title=title, description=_clean(body.kpi))
    db.add(c)
    db.commit()
    return _out(db, c)


@router.patch("/{company_goal_id}", response_model=AdminCompanyGoalOut)
def update_company_goal(
    company_goal_id: int, body: CompanyGoalPatch, db: DB, admin: AdminUser
) -> AdminCompanyGoalOut:
    """이름이나 KPI 설명을 고친다. 이미 걸린 하위 목표는 그대로 이 상위 목표를 따른다."""
    c = _mine(db, admin, company_goal_id)
    if body.title is not None:
        title = _clean(body.title)
        if title is None or len(title) < 2:
            raise HTTPException(status_code=422, detail=SHORT)
        same = select(CompanyGoal.id).where(
            CompanyGoal.quarter_id == c.quarter_id,
            CompanyGoal.id != c.id,
            func.lower(CompanyGoal.title) == title.lower(),
        )
        if db.scalar(same) is not None:
            raise HTTPException(status_code=409, detail=DUPLICATE)
        c.title = title
    if "kpi" in body.model_fields_set:
        c.description = _clean(body.kpi)
    db.commit()
    return _out(db, c)


@router.delete("/{company_goal_id}", status_code=204)
def delete_company_goal(company_goal_id: int, db: DB, admin: AdminUser) -> Response:
    """하위 목표가 하나도 없을 때만 지운다. 사원이 만든 목표가 상위 목표를 잃지 않게 한다."""
    c = _mine(db, admin, company_goal_id)
    if _goal_count(db, c.id):
        raise HTTPException(status_code=409, detail=IN_USE)
    db.delete(c)
    db.commit()
    return Response(status_code=204)
