from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import current_user
from app.core.db import get_db
from app.main import app
from app.models import (
    Goal,
    GoalLink,
    GoalMember,
    ItemType,
    Journal,
    JournalItem,
    LinkSource,
    LinkStatus,
    Quarter,
    User,
)
from app.seed import seed
from app.services.workdays import buildings, floor_completions
from tests.factories import kpi_links

DAY = date(2026, 12, 1)


@pytest.fixture
def world(session: Session) -> dict:
    me, mate, outsider = User(name="나"), User(name="동료"), User(name="외부")
    q4 = Quarter(year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    q3 = Quarter(year=2026, quarter=3, start_date=date(2026, 7, 1), end_date=date(2026, 9, 30))
    session.add_all([me, mate, outsider, q4, q3])
    session.flush()

    def goal(title: str, quarter: Quarter, members: list[User]) -> Goal:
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

    w = {
        "me": me,
        "mate": mate,
        "outsider": outsider,
        "q4": q4,
        "solo": goal("개인 목표", q4, [me]),
        "shared": goal("공동 목표", q4, [me, mate]),
        "past": goal("지난 분기 목표", q3, [me]),
    }
    session.commit()
    return w


def log(
    session: Session,
    user: User,
    day: date,
    *goals: Goal,
    item_type: ItemType = ItemType.DONE,
    status: LinkStatus = LinkStatus.CONFIRMED,
) -> None:
    """user가 day에 쓴 일지 항목 하나를 goals에 연결한다."""
    journal = Journal(user_id=user.id, raw_text="작업", work_date=day)
    item = JournalItem(seq=0, text="작업", start_offset=0, end_offset=2, item_type=item_type)
    item.links = [GoalLink(goal_id=g.id, status=status, source=LinkSource.AI) for g in goals]
    journal.items.append(item)
    session.add(journal)
    session.commit()


def building(session: Session, goal: Goal):
    return buildings(session, [goal])[0]


def test_same_person_goal_day_counts_once(session: Session, world: dict) -> None:
    for _ in range(3):  # 같은 날 일지 여러 건
        log(session, world["me"], DAY, world["solo"])
    b = building(session, world["solo"])
    assert b.work_days == 1


def test_only_confirmed_done_items_count(session: Session, world: dict) -> None:
    me, solo = world["me"], world["solo"]
    log(session, me, DAY, solo, item_type=ItemType.PLAN)
    log(session, me, DAY + timedelta(1), solo, status=LinkStatus.PENDING)
    log(session, me, DAY + timedelta(2), solo, status=LinkStatus.REJECTED)
    assert building(session, solo).work_days == 0


def test_shared_goal_sums_participants(session: Session, world: dict) -> None:
    shared = world["shared"]
    log(session, world["me"], DAY, shared)
    log(session, world["mate"], DAY, shared)  # 같은 날이어도 사람이 다르면 따로 센다
    log(session, world["mate"], DAY + timedelta(1), shared)
    log(session, world["outsider"], DAY, shared)  # 참여자가 아니면 세지 않는다
    b = building(session, shared)
    assert b.work_days == 3
    assert [(m.name, m.work_days) for m in b.members] == [("나", 1), ("동료", 2)]


def test_one_item_counts_for_each_linked_goal(session: Session, world: dict) -> None:
    log(session, world["me"], DAY, world["solo"], world["shared"])
    solo, shared = buildings(session, [world["solo"], world["shared"]])
    assert (solo.work_days, shared.work_days) == (1, 1)


@pytest.mark.parametrize(
    ("days", "floors", "progress"), [(0, 0, 0), (4, 0, 4), (5, 1, 0), (12, 2, 2)]
)
def test_floor_every_five_work_days(
    session: Session, world: dict, days: int, floors: int, progress: int
) -> None:
    for d in range(days):
        log(session, world["me"], DAY - timedelta(d), world["solo"])
    b = building(session, world["solo"])
    assert (b.work_days, b.floors, b.floor_progress) == (days, floors, progress)


def test_floor_completed_on_solo(session: Session, world: dict) -> None:
    for d in range(11):
        log(session, world["me"], DAY + timedelta(d), world["solo"])
    assert floor_completions(session, world["solo"]) == [
        (1, DAY + timedelta(4)),
        (2, DAY + timedelta(9)),
    ]


def test_floor_completed_on_shared_stacks_everyone(session: Session, world: dict) -> None:
    shared = world["shared"]
    for d in range(2):  # 이틀 동안 둘이 같이 일하면 4일
        log(session, world["me"], DAY + timedelta(d), shared)
        log(session, world["mate"], DAY + timedelta(d), shared)
    log(session, world["outsider"], DAY + timedelta(2), shared)  # 참여자가 아니면 안 쌓인다
    assert floor_completions(session, shared) == []
    log(session, world["mate"], DAY + timedelta(3), shared)  # 5번째 작업일 = 동료의 날
    assert floor_completions(session, shared) == [(1, DAY + timedelta(3))]


class TestApi:
    @pytest.fixture
    def client(self, engine: Engine) -> Iterator[TestClient]:
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        def _db() -> Iterator[Session]:
            with factory() as s:
                yield s

        app.dependency_overrides[get_db] = _db
        # 이 API들은 로그인만 확인한다. 누구로 로그인했는지는 결과에 영향이 없다.
        app.dependency_overrides[current_user] = lambda: User(id=0, name="로그인 사용자")
        yield TestClient(app)
        app.dependency_overrides.clear()

    def test_list_and_detail(self, client: TestClient, session: Session, world: dict) -> None:
        for d in range(6):
            log(session, world["me"], DAY - timedelta(d), world["shared"])
        log(session, world["mate"], DAY, world["shared"])

        res = client.get("/goals", params={"quarter_id": world["q4"].id})
        assert res.status_code == 200
        assert [g["title"] for g in res.json()] == ["개인 목표", "공동 목표"]

        res = client.get(f"/goals/{world['shared'].id}")
        assert res.status_code == 200
        body = res.json()
        assert body["is_shared"] is True
        assert (body["work_days"], body["floors"], body["floor_progress"]) == (7, 1, 2)
        assert body["members"] == [
            {"user_id": world["me"].id, "name": "나", "work_days": 6},
            {"user_id": world["mate"].id, "name": "동료", "work_days": 1},
        ]

    def test_filter_by_member(self, client: TestClient, world: dict) -> None:
        res = client.get("/goals", params={"user_id": world["mate"].id})
        assert [g["id"] for g in res.json()] == [world["shared"].id]

    def test_missing_goal_is_404(self, client: TestClient, world: dict) -> None:
        assert client.get("/goals/9999").status_code == 404


def test_seed_buildings(session: Session) -> None:
    """시드 데이터의 모든 목표가 오류 없이 건물로 계산되고, 층이 있는 건물이 있다."""
    seed(session)
    result = buildings(session, session.scalars(select(Goal)))
    assert result and any(b.floors > 0 for b in result)
    for b in result:
        assert b.work_days == sum(m.work_days for m in b.members)
