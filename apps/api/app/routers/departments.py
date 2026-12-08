"""부서 목록(가입 화면에서 고른다)과 관리자용 부서 추가·이름 변경.

모두 내 회사 부서만 다룬다. 목록은 가입 전에도 필요해서 로그인만 확인한다.
추가·변경은 admin만 한다. 새 회사의 첫 관리자는 부서가 없어 가입을 못 마치므로
가입 전에도 부서를 만들 수 있다. (AdminAccount)
"""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AdminAccount, CurrentAccount
from app.core.db import get_db
from app.models import Department, User

router = APIRouter(prefix="/departments", tags=["departments"])

DB = Annotated[Session, Depends(get_db)]


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    parent_id: int | None


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    # 영문 코드. 화면에서 이름만 넣으면 비워 보내고, 그때는 임의 코드를 만든다
    code: str | None = Field(
        default=None, min_length=1, max_length=30, pattern=r"^[a-z0-9][a-z0-9_-]*$"
    )
    parent_id: int | None = None


class DepartmentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    parent_id: int | None = None


@router.get("", response_model=list[DepartmentOut])
def list_departments(db: DB, me: CurrentAccount) -> list[Department]:
    query = select(Department).where(Department.company_id == me.company_id)
    return list(db.scalars(query.order_by(Department.id)))


def _mine(db: Session, me: User, department_id: int) -> Department | None:
    dept = db.get(Department, department_id)
    return dept if dept is not None and dept.company_id == me.company_id else None


def _check_parent(db: Session, me: User, parent_id: int | None, self_id: int | None = None) -> None:
    if parent_id is None:
        return
    if parent_id == self_id or _mine(db, me, parent_id) is None:
        raise HTTPException(status_code=400, detail="상위 부서를 찾을 수 없어요")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="같은 이름이나 코드의 부서가 이미 있어요"
        ) from e


@router.post("", response_model=DepartmentOut, status_code=201)
def create_department(body: DepartmentIn, db: DB, admin: AdminAccount) -> Department:
    if admin.company_id is None:
        raise HTTPException(status_code=400, detail="회사가 정해지지 않은 계정이에요")
    _check_parent(db, admin, body.parent_id)
    dept = Department(
        company_id=admin.company_id,
        name=body.name.strip(),
        code=body.code or f"dept-{secrets.token_hex(3)}",
        parent_id=body.parent_id,
    )
    db.add(dept)
    _commit(db)
    return dept


@router.patch("/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: int, body: DepartmentPatch, db: DB, admin: AdminAccount
) -> Department:
    dept = _mine(db, admin, department_id)
    if dept is None:
        raise HTTPException(status_code=404, detail="부서를 찾을 수 없어요")
    if body.name is not None:
        dept.name = body.name.strip()
    if "parent_id" in body.model_fields_set:
        _check_parent(db, admin, body.parent_id, self_id=dept.id)
        dept.parent_id = body.parent_id
    _commit(db)
    return dept
