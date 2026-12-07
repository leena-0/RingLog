from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Select, and_, func, select
from sqlalchemy.orm import Session

from app.models import Goal, GoalLink, GoalMember, ItemType, Journal, JournalItem, LinkStatus, User

# 누적 작업일 5일마다 건물 1층이 올라간다.
WORK_DAYS_PER_FLOOR = 5


def work_days_query() -> Select[tuple[int, int, object]]:
    """작업일로 세는 (goal_id, user_id, work_date) 목록. 같은 사람·목표·날짜는 한 번만 나온다.

    확정된 연결 중 '수행' 항목만 센다. 계획·어려움 항목과 우체통 확인 대상(PENDING)은 빠진다.
    """
    return (
        select(GoalLink.goal_id, Journal.user_id, Journal.work_date)
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(GoalLink.status == LinkStatus.CONFIRMED, JournalItem.item_type == ItemType.DONE)
        .distinct()
    )


@dataclass(frozen=True)
class MemberWorkDays:
    user_id: int
    name: str
    work_days: int


@dataclass(frozen=True)
class Building:
    """목표 하나 = 건물 하나. 작업일은 참여자 작업일의 합이다."""

    goal: Goal
    members: list[MemberWorkDays]

    @property
    def work_days(self) -> int:
        return sum(m.work_days for m in self.members)

    @property
    def floors(self) -> int:
        return self.work_days // WORK_DAYS_PER_FLOOR

    @property
    def floor_progress(self) -> int:
        """짓고 있는 층에 쌓인 작업일 (0 ~ WORK_DAYS_PER_FLOOR-1)."""
        return self.work_days % WORK_DAYS_PER_FLOOR


def buildings(session: Session, goals: Iterable[Goal]) -> list[Building]:
    """목표마다 참여자별 작업일을 세어 건물로 만든다. 참여자가 아닌 사람의 작업일은 세지 않는다."""
    goals = list(goals)
    if not goals:
        return []
    days = work_days_query().subquery()
    rows = session.execute(
        select(GoalMember.goal_id, User.id, User.name, func.count(days.c.work_date))
        .join(User, User.id == GoalMember.user_id)
        .outerjoin(
            days,
            and_(days.c.goal_id == GoalMember.goal_id, days.c.user_id == GoalMember.user_id),
        )
        .where(GoalMember.goal_id.in_([g.id for g in goals]))
        .group_by(GoalMember.goal_id, User.id, User.name)
        .order_by(GoalMember.goal_id, User.id)
    ).all()
    members: dict[int, list[MemberWorkDays]] = {g.id: [] for g in goals}
    for goal_id, user_id, name, count in rows:
        members[goal_id].append(MemberWorkDays(user_id, name, count))
    return [Building(g, members[g.id]) for g in goals]


def floor_completions(session: Session, goal: Goal) -> list[tuple[int, date]]:
    """층마다 완성된 날짜 [(층, 날짜)]. 참여자 작업일을 날짜순으로 쌓아 5·10·15번째가 놓인 날이다.

    공동 목표에서 같은 날 여러 사람이 일하면 그날 작업일이 여러 개 쌓인다(층수 계산과 같다).
    누가 그날 일했는지는 내려주지 않는다.
    """
    days = work_days_query().subquery()
    dates = session.scalars(
        select(days.c.work_date)
        .join(
            GoalMember,
            and_(GoalMember.goal_id == days.c.goal_id, GoalMember.user_id == days.c.user_id),
        )
        .where(days.c.goal_id == goal.id)
        .order_by(days.c.work_date)
    ).all()
    return [
        (k // WORK_DAYS_PER_FLOOR, dates[k - 1])
        for k in range(WORK_DAYS_PER_FLOOR, len(dates) + 1, WORK_DAYS_PER_FLOOR)
    ]
