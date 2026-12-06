from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Department

router = APIRouter(prefix="/departments", tags=["departments"])

DB = Annotated[Session, Depends(get_db)]


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    parent_id: int | None


@router.get("", response_model=list[DepartmentOut])
def list_departments(db: DB) -> list[Department]:
    return list(db.scalars(select(Department).order_by(Department.id)))
