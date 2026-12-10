from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Column,
    ForeignKey,
    String,
    Table,
    Text,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship
from sqlalchemy.orm.attributes import get_history

from app.core.db import Base
from app.models.enums import CriterionStatus, GoalKind, GoalStatus, KpiRole, db_enum
from app.models.kpi import Kpi

if TYPE_CHECKING:
    from app.models.journal import JournalItem


class CompanyGoal(Base):
    """회사 목표(상위 목표). 관리자가 분기마다 정한다.

    사원은 이 중 하나를 골라 자기 목표(하위 목표)를 만든다.
    """

    __tablename__ = "company_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    quarter_id: Mapped[int] = mapped_column(ForeignKey("quarters.id"), index=True)
    title: Mapped[str] = mapped_column(Text)  # 글자수 제한 없음
    description: Mapped[str | None] = mapped_column(Text)


class Goal(Base):
    """개인 또는 공동 목표. 목표 하나가 건물 하나이고, 건물 이름 = 목표 이름.

    관리자가 정한 회사 목표(상위 목표) 하나를 골라 사원이 직접 만든다. (하위 목표)
    KPI 연결은 선택이다. 연결하면 같은 분기 KPI여야 한다. (check_goal_kpis)
    측정 대상 KPI가 있으면 정량 목표(KPI 측정값으로 진척), KPI가 없거나 모두 기여 대상이면
    정성 목표(업무일지·산출물·완료 기준으로 진척)다.
    """

    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    quarter_id: Mapped[int] = mapped_column(ForeignKey("quarters.id"), index=True)
    company_goal_id: Mapped[int | None] = mapped_column(ForeignKey("company_goals.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    done_criteria: Mapped[str | None] = mapped_column(Text)  # 완료 기준 요약
    is_shared: Mapped[bool] = mapped_column(default=False)  # 공동 목표 여부
    status: Mapped[GoalStatus] = mapped_column(db_enum(GoalStatus), default=GoalStatus.IN_PROGRESS)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]

    members: Mapped[list["GoalMember"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan"
    )
    kpi_links: Mapped[list["GoalKpi"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalKpi.kpi_id"
    )
    criteria: Mapped[list["GoalCriterion"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalCriterion.seq"
    )

    @property
    def kind(self) -> GoalKind:
        """KPI 연결의 역할로 정한다. 따로 저장하지 않아서 연결과 어긋날 일이 없다."""
        if any(link.role == KpiRole.MEASURED for link in self.kpi_links):
            return GoalKind.QUANTITATIVE
        return GoalKind.QUALITATIVE


class GoalMember(Base):
    """목표 참여자. 개인 목표는 1명, 공동 목표는 여러 명. 인부 캐릭터 수 = 참여자 수."""

    __tablename__ = "goal_members"

    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)

    goal: Mapped[Goal] = relationship(back_populates="members")


class GoalKpi(Base):
    """목표와 상위 KPI의 연결. KPI마다 측정 대상인지 기여 대상인지 정한다.

    예) 결제 모듈 안정화 → 결제 실패율(측정 대상), 월매출(기여 대상)
    """

    __tablename__ = "goal_kpis"

    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), primary_key=True
    )
    kpi_id: Mapped[int] = mapped_column(ForeignKey("kpis.id"), primary_key=True, index=True)
    role: Mapped[KpiRole] = mapped_column(db_enum(KpiRole))
    # 목표가 KPI를 어떻게 움직인다고 보는지. 예: "온보딩 개선 → 첫 30일 이탈률 감소"
    hypothesis: Mapped[str | None] = mapped_column(Text)

    goal: Mapped[Goal] = relationship(back_populates="kpi_links")
    kpi: Mapped[Kpi] = relationship()


# 완료 기준과 그 근거가 된 일지 항목
goal_criterion_evidence = Table(
    "goal_criterion_evidence",
    Base.metadata,
    Column(
        "criterion_id",
        ForeignKey("goal_criteria.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "journal_item_id",
        ForeignKey("journal_items.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)


class GoalCriterion(Base):
    """사전에 정의한 완료 기준 한 줄. 정성 목표의 진척은 기준별 상태·산출물·근거 일지로 본다.

    상태는 본인이 보고한 값이다. 점수나 퍼센트로 바꾸지 않는다.
    """

    __tablename__ = "goal_criteria"
    __table_args__ = (UniqueConstraint("goal_id", "seq"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    seq: Mapped[int]  # 목표 안에서의 순서
    title: Mapped[str] = mapped_column(Text)
    status: Mapped[CriterionStatus] = mapped_column(
        db_enum(CriterionStatus), default=CriterionStatus.TODO
    )
    done_at: Mapped[datetime | None]
    deliverable_url: Mapped[str | None] = mapped_column(String(500))  # 산출물 링크
    reported_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # 상태를 보고한 사람

    goal: Mapped[Goal] = relationship(back_populates="criteria")
    evidence: Mapped[list["JournalItem"]] = relationship(
        secondary=goal_criterion_evidence, order_by="JournalItem.id"
    )


class GoalValidationError(ValueError):
    pass


def check_goal_kpis(session: Session, goal: Goal) -> None:
    """연결한 KPI가 모두 목표와 같은 분기인지 확인한다. KPI가 하나도 없어도 된다. (정성 목표)"""
    links = [link for link in goal.kpi_links if link not in session.deleted]
    for link in links:
        kpi = link.kpi or session.get(Kpi, link.kpi_id)
        if kpi is None:
            raise GoalValidationError(f"KPI {link.kpi_id}를 찾을 수 없습니다.")
        if kpi.quarter_id != goal.quarter_id:
            raise GoalValidationError(f"목표 '{goal.title}'와 KPI '{kpi.name}'의 분기가 다릅니다.")


@event.listens_for(Session, "before_flush")
def _require_goal_kpis(session: Session, _flush_context, _instances) -> None:
    """다른 분기의 KPI를 연결하면 flush가 실패한다.

    이미 저장된 목표는 KPI 연결이나 분기가 바뀔 때만 검사한다.
    """
    goals = {obj for obj in session.new if isinstance(obj, Goal)}
    for obj in session.dirty:
        if isinstance(obj, Goal) and (
            get_history(obj, "kpi_links").has_changes()
            or get_history(obj, "quarter_id").has_changes()
        ):
            goals.add(obj)
    for obj in session.deleted:
        if isinstance(obj, GoalKpi):
            goal = obj.goal or session.get(Goal, obj.goal_id)
            if goal is not None:
                goals.add(goal)
    for goal in goals - set(session.deleted):
        check_goal_kpis(session, goal)
