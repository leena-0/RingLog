"""마을 화면 계산. 프론트 lib/api/types.ts의 Goal(건물)과 같은 값을 만든다.

- 작업일·층수: services/workdays.py (확정된 '수행' 항목이 있는 날, 참여자 합계)
- 마지막 작업일: 참여자의 작업일 중 가장 최근 날
- 크레인: 완공 전이고 마지막 작업일이 오늘로부터 7일 안
- 단계: 완공 → completed, 작업일 0 → lot, 0층 → frame, 그 밖 → building
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CompanyGoal, Goal, GoalMember, GoalStatus, Quarter, User
from app.services.workdays import WORK_DAYS_PER_FLOOR, buildings, work_days_query

CRANE_WINDOW_DAYS = 7


def today() -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def company_quarters(company_id: int | None) -> Select[tuple[Quarter]]:
    """그 회사의 분기. 분기는 회사마다 따로 있다."""
    return select(Quarter).where(Quarter.company_id == company_id)


def current_quarter(
    session: Session, company_id: int | None, on: date | None = None
) -> Quarter | None:
    """그 회사의 오늘이 들어 있는 분기. 없으면 오늘 이전에 시작한 가장 최근 분기."""
    on = on or today()
    base = company_quarters(company_id)
    q = session.scalar(base.where(Quarter.start_date <= on, Quarter.end_date >= on))
    return q or session.scalar(
        base.where(Quarter.start_date <= on).order_by(Quarter.start_date.desc())
    )


def stage_of(work_days: int, completed: bool) -> str:
    if completed:
        return "completed"
    if work_days == 0:
        return "lot"
    if work_days // WORK_DAYS_PER_FLOOR == 0:
        return "frame"
    return "building"


@dataclass(frozen=True)
class MemberView:
    user_id: int
    name: str
    character_id: str | None
    outfit_id: str | None
    work_days: int


@dataclass(frozen=True)
class GoalView:
    goal: Goal
    company_goal_title: str
    members: list[MemberView]
    last_work_date: date | None
    on: date

    @property
    def work_days(self) -> int:
        return sum(m.work_days for m in self.members)

    @property
    def completed(self) -> bool:
        return self.goal.status == GoalStatus.COMPLETED

    def as_dict(self) -> dict:
        g = self.goal
        wd = self.work_days
        crane = (
            not self.completed
            and self.last_work_date is not None
            and (self.on - self.last_work_date).days < CRANE_WINDOW_DAYS
        )
        return {
            "id": g.id,
            "quarter_id": g.quarter_id,
            "company_goal_id": g.company_goal_id or 0,
            "company_goal_title": self.company_goal_title,
            "title": g.title,
            "done_criteria": g.done_criteria or "",
            "is_shared": len(self.members) > 1,
            "members": [vars(m) for m in self.members],
            "work_days": wd,
            "floors": wd // WORK_DAYS_PER_FLOOR,
            "next_floor_in": WORK_DAYS_PER_FLOOR - wd % WORK_DAYS_PER_FLOOR,
            "last_work_date": self.last_work_date,
            "crane_active": crane,
            "stage": stage_of(wd, self.completed),
            "completed_at": g.completed_at.date() if g.completed_at else None,
        }


def last_work_dates(session: Session, goal_ids: list[int]) -> dict[int, date]:
    """목표별 참여자의 마지막 작업일. 참여자가 아닌 사람의 일지는 세지 않는다."""
    if not goal_ids:
        return {}
    days = work_days_query().subquery()
    rows = session.execute(
        select(days.c.goal_id, func.max(days.c.work_date))
        .join(
            GoalMember,
            and_(GoalMember.goal_id == days.c.goal_id, GoalMember.user_id == days.c.user_id),
        )
        .where(days.c.goal_id.in_(goal_ids))
        .group_by(days.c.goal_id)
    ).all()
    return dict(rows)


def goal_views(session: Session, goals: Iterable[Goal], on: date | None = None) -> list[GoalView]:
    goals = list(goals)
    on = on or today()
    built = buildings(session, goals)
    ids = [g.id for g in goals]
    last = last_work_dates(session, ids)
    users = {
        u.id: u
        for u in session.scalars(
            select(User).join(GoalMember).where(GoalMember.goal_id.in_(ids))
        ).unique()
    } if ids else {}  # fmt: skip
    titles = dict(
        session.execute(
            select(CompanyGoal.id, CompanyGoal.title).where(
                CompanyGoal.id.in_({g.company_goal_id for g in goals if g.company_goal_id})
            )
        ).all()
    )
    views = []
    for b in built:
        members = [
            MemberView(
                user_id=m.user_id,
                name=m.name,
                character_id=users[m.user_id].character_id if m.user_id in users else None,
                outfit_id=users[m.user_id].outfit_id if m.user_id in users else None,
                work_days=m.work_days,
            )
            for m in b.members
        ]
        views.append(
            GoalView(
                goal=b.goal,
                company_goal_title=titles.get(b.goal.company_goal_id, ""),
                members=members,
                last_work_date=last.get(b.goal.id),
                on=on,
            )
        )
    return views


def my_goals(session: Session, user_id: int, quarter_id: int) -> list[Goal]:
    return list(
        session.scalars(
            select(Goal)
            .join(GoalMember)
            .where(GoalMember.user_id == user_id, Goal.quarter_id == quarter_id)
            .order_by(Goal.id)
        )
    )
