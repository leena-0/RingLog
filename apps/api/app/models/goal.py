from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import GoalStatus, db_enum


class CompanyGoal(Base):
    """회사 목표. 개인/공동 목표는 이 중 하나를 골라 등록한다."""

    __tablename__ = "company_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    quarter_id: Mapped[int] = mapped_column(ForeignKey("quarters.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)


class Goal(Base):
    """개인 또는 공동 목표. 목표 하나가 건물 하나이고, 건물 이름 = 목표 이름."""

    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    quarter_id: Mapped[int] = mapped_column(ForeignKey("quarters.id"), index=True)
    company_goal_id: Mapped[int | None] = mapped_column(ForeignKey("company_goals.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    done_criteria: Mapped[str | None] = mapped_column(Text)  # 완료 기준
    is_shared: Mapped[bool] = mapped_column(default=False)  # 공동 목표 여부
    status: Mapped[GoalStatus] = mapped_column(db_enum(GoalStatus), default=GoalStatus.IN_PROGRESS)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]

    members: Mapped[list["GoalMember"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan"
    )


class GoalMember(Base):
    """목표 참여자. 개인 목표는 1명, 공동 목표는 여러 명. 인부 캐릭터 수 = 참여자 수."""

    __tablename__ = "goal_members"

    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    role: Mapped[str | None] = mapped_column(String(200))  # 평가 근거 PDF의 '내 역할'

    goal: Mapped[Goal] = relationship(back_populates="members")
