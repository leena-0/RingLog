from datetime import datetime

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Department(Base):
    """부서 (사업부, R&D, 경영관리 등). parent_id로 본부 > 팀 같은 계층을 만들 수 있다.

    사용자와 KPI가 부서를 가리킨다. 부서별 KPI 관리, 부서 단위 리포트, 조회 권한의 기준이 된다.
    """

    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)  # 영문 식별자 (biz, rnd, mgmt)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
