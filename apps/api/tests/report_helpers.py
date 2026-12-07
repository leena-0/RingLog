"""리포트 테스트용 데이터. 일지 원문을 만들면서 항목 위치(start/end)를 정확히 기록한다."""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from app.models import (
    CriterionStatus,
    Goal,
    GoalCriterion,
    GoalKpi,
    GoalLink,
    GoalMember,
    ItemType,
    Journal,
    JournalItem,
    KpiDirection,
    KpiMeasurement,
    KpiRole,
    LinkSource,
    LinkStatus,
    Quarter,
    Resolution,
    User,
)
from tests.factories import make_kpi, member

WEEK_START = date(2026, 11, 30)  # 월요일
WEEK_END = date(2026, 12, 6)


@dataclass
class Part:
    text: str
    item_type: ItemType = ItemType.DONE
    goals: list[tuple[Goal, LinkStatus]] = field(default_factory=list)


def write(
    session: Session,
    user: User,
    day: date,
    *parts: Part,
    channel: str | None = None,
    ts: str | None = None,
) -> Journal:
    raw, items = "오늘 한 일", []
    for seq, p in enumerate(parts):
        raw += "\n- "
        start = len(raw)
        raw += p.text
        item = JournalItem(
            seq=seq, text=p.text, start_offset=start, end_offset=len(raw), item_type=p.item_type
        )
        item.links = [
            GoalLink(goal_id=g.id, status=s, source=LinkSource.AI, confidence=0.9)
            for g, s in p.goals
        ]
        items.append(item)
    journal = Journal(
        user_id=user.id, raw_text=raw, work_date=day, slack_channel_id=channel, slack_ts=ts
    )
    journal.items.extend(items)
    session.add(journal)
    session.commit()
    return journal


def done(text: str, *goals: Goal, status: LinkStatus = LinkStatus.CONFIRMED) -> Part:
    return Part(text, ItemType.DONE, [(g, status) for g in goals])


def build_world(session: Session) -> dict:
    me, mate = member("나"), member("동료")
    q3 = Quarter(year=2026, quarter=3, start_date=date(2026, 7, 1), end_date=date(2026, 9, 30))
    q4 = Quarter(year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    session.add_all([me, mate, q3, q4])
    session.flush()

    fail = make_kpi(
        session, q4, "결제 실패율", direction=KpiDirection.DECREASE, baseline=1.2, target=0.5,
        unit="%",
    )  # fmt: skip
    dau = make_kpi(session, q4, "DAU", baseline=100, target=200, unit="명")
    wiki = make_kpi(session, q3, "위키 조회수", baseline=1000, target=2000, unit="회")
    fail.measurements.extend(
        [
            KpiMeasurement(measured_on=date(2026, 11, 23), value=1.0),
            KpiMeasurement(measured_on=date(2026, 11, 30), value=0.85),
            KpiMeasurement(measured_on=date(2026, 12, 7), value=0.6),  # 다음 주: 반영 안 됨
        ]
    )
    dau.measurements.append(KpiMeasurement(measured_on=date(2026, 12, 1), value=150))
    wiki.measurements.append(KpiMeasurement(measured_on=date(2026, 9, 28), value=1800))

    def goal(title: str, q: Quarter, members: list[User], links, **kw) -> Goal:
        g = Goal(
            quarter_id=q.id,
            title=title,
            created_by_id=members[0].id,
            is_shared=len(members) > 1,
            members=[GoalMember(user_id=u.id) for u in members],
            kpi_links=[GoalKpi(kpi_id=k.id, role=r, hypothesis=h) for k, r, h in links],
            **kw,
        )
        session.add(g)
        session.flush()
        return g

    MEASURED, CONTRIB = KpiRole.MEASURED, KpiRole.CONTRIBUTION
    w = {
        "me": me,
        "mate": mate,
        "q3": q3,
        "q4": q4,
        "fail": fail,
        "dau": dau,
        "guide": goal(
            "온보딩 가이드", q4, [me], [(dau, CONTRIB, "가이드 개선 → 이탈 감소 → DAU 증가")]
        ),
        "payment": goal(
            "결제 안정화",
            q4,
            [me, mate],
            [(fail, MEASURED, "재시도 개선 → 실패율 감소"), (dau, CONTRIB, None)],
        ),
        "design": goal("디자인 시스템", q4, [me], [(dau, CONTRIB, None)]),
        "wiki": goal("위키 개편", q3, [me], [(wiki, CONTRIB, None)]),
    }
    session.commit()
    return w


def add_criterion(
    session: Session, goal: Goal, title: str, status: CriterionStatus, evidence: list[JournalItem]
) -> None:
    goal.criteria.append(
        GoalCriterion(
            seq=len(goal.criteria),
            title=title,
            status=status,
            deliverable_url="https://wiki.example.com/x",
            reported_by_id=goal.created_by_id,
            evidence=evidence,
        )
    )
    session.commit()


def solve(session: Session, journal: Journal, problem: int, solution: int, *, shared=True):
    """같은 일지의 [문제]·[해결] 두 항목(순서 번호)을 해결 경험 한 쌍으로 묶는다."""
    items = sorted(journal.items, key=lambda i: i.seq)
    r = Resolution(
        user_id=journal.user_id,
        problem_item=items[problem],
        solution_item=items[solution],
        shared=shared,
    )
    session.add(r)
    session.commit()
    return r
