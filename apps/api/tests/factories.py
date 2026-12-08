"""테스트 데이터 도우미. 목표는 KPI 연결이 있어야 저장되므로 KPI를 쉽게 만든다."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Goal,
    GoalKpi,
    GoalMember,
    ItemType,
    Journal,
    JournalItem,
    Kpi,
    KpiDirection,
    KpiRole,
    Quarter,
    Resolution,
    User,
)


def make_kpi(
    session: Session,
    quarter: Quarter,
    name: str = "DAU",
    *,
    direction: KpiDirection = KpiDirection.INCREASE,
    baseline: float = 100,
    target: float = 200,
    unit: str = "명",
) -> Kpi:
    kpi = Kpi(
        quarter_id=quarter.id,
        name=name,
        unit=unit,
        direction=direction,
        baseline=baseline,
        target=target,
    )
    session.add(kpi)
    session.flush()
    return kpi


def kpi_links(session: Session, quarter: Quarter) -> list[GoalKpi]:
    """그 분기의 KPI 하나에 기여 대상으로 연결. 분기마다 KPI를 한 번만 만든다."""
    kpi = session.scalar(select(Kpi).where(Kpi.quarter_id == quarter.id, Kpi.name == "DAU"))
    kpi = kpi or make_kpi(session, quarter)
    return [GoalKpi(kpi_id=kpi.id, role=KpiRole.CONTRIBUTION)]


def write_solved(
    session: Session,
    user: User,
    problem: str,
    solution: str,
    *,
    shared: bool = True,
    day: date = date(2026, 11, 20),
) -> Resolution:
    """[문제]·[해결] 한 쌍이 든 일지 한 건 = 해결 경험 하나."""
    raw = f"- 어려웠던 점 · 해결\n  1. [문제] {problem}\n     [해결] {solution}"
    p_start = raw.index(problem)
    s_start = raw.index(solution)
    journal = Journal(user_id=user.id, raw_text=raw, work_date=day)
    p_item = JournalItem(
        seq=0, text=problem, start_offset=p_start, end_offset=p_start + len(problem),
        item_type=ItemType.BLOCKER,
    )  # fmt: skip
    s_item = JournalItem(
        seq=1, text=solution, start_offset=s_start, end_offset=s_start + len(solution),
        item_type=ItemType.RESOLUTION,
    )  # fmt: skip
    journal.items.extend([p_item, s_item])
    r = Resolution(user_id=user.id, problem_item=p_item, solution_item=s_item, shared=shared)
    session.add_all([journal, r])
    session.flush()
    return r


def make_goal(session: Session, quarter: Quarter, title: str, members: list[User]) -> Goal:
    g = Goal(
        quarter_id=quarter.id,
        title=title,
        created_by_id=members[0].id,
        is_shared=len(members) > 1,
        members=[GoalMember(user_id=u.id) for u in members],
        kpi_links=kpi_links(session, quarter),
    )
    session.add(g)
    session.flush()
    return g


def member(name: str, **kw) -> User:
    """가입(부서·AI 분석 동의)을 마친 사용자.

    가입 전 사용자는 API가 403이고, 일지도 LLM으로 분석하지 않는다.
    """
    joined = datetime(2026, 1, 1, 9)
    return User(name=name, signed_up_at=joined, consented_at=joined, **kw)
