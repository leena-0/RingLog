from datetime import date

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import Base, make_engine
from app.models import (
    Goal,
    GoalLink,
    ItemType,
    Journal,
    JournalItem,
    LinkSource,
    LinkStatus,
    Quarter,
    User,
)
from app.seed import seed
from tests.conftest import alembic_config
from tests.factories import kpi_links


def test_migration_matches_models(engine) -> None:
    """모델을 바꾸고 마이그레이션을 안 만들었으면 실패한다."""
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_migration_keeps_existing_data(db_url: str) -> None:
    """데이터가 있는 DB도 마이그레이션된다. (users를 다시 만들 때 외래 키에 막히지 않는다)"""
    cfg = alembic_config(db_url)
    command.upgrade(cfg, "d9a598564680")  # 부서·KPI 추가 전
    eng = make_engine(db_url)
    with eng.begin() as conn:
        conn.exec_driver_sql("INSERT INTO users (id, name) VALUES (1, '나')")
        conn.exec_driver_sql(
            "INSERT INTO journals (user_id, raw_text, work_date) VALUES (1, 'x', '2026-12-01')"
        )
    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        assert conn.exec_driver_sql("SELECT count(*) FROM journals").scalar() == 1
        assert conn.exec_driver_sql("SELECT department_id FROM users").scalar() is None
    command.downgrade(cfg, "d9a598564680")
    eng.dispose()


def _journal_with_item(session: Session) -> tuple[Goal, JournalItem]:
    user = User(name="테스트")
    quarter = Quarter(
        year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31)
    )
    session.add_all([user, quarter])
    session.flush()
    goal = Goal(
        quarter_id=quarter.id,
        title="목표",
        created_by_id=user.id,
        kpi_links=kpi_links(session, quarter),
    )
    journal = Journal(user_id=user.id, raw_text="- 작업", work_date=date(2026, 12, 1))
    item = JournalItem(seq=0, text="작업", start_offset=2, end_offset=4, item_type=ItemType.DONE)
    journal.items.append(item)
    session.add_all([goal, journal])
    session.flush()
    return goal, item


def test_same_item_cannot_link_same_goal_twice(session: Session) -> None:
    goal, item = _journal_with_item(session)
    for _ in range(2):
        session.add(
            GoalLink(
                journal_item_id=item.id,
                goal_id=goal.id,
                status=LinkStatus.CONFIRMED,
                source=LinkSource.AI,
            )
        )
    with pytest.raises(IntegrityError):
        session.flush()


def test_foreign_keys_are_enforced(session: Session) -> None:
    session.add(Journal(user_id=999, raw_text="x", work_date=date(2026, 12, 1)))
    with pytest.raises(IntegrityError):
        session.flush()


def test_enum_stored_as_value(session: Session) -> None:
    _journal_with_item(session)
    raw = session.connection().exec_driver_sql("SELECT item_type FROM journal_items").scalar()
    assert raw == "done"


class TestSeed:
    @pytest.fixture(autouse=True)
    def _seed(self, session: Session) -> None:
        seed(session)
        self.s = session

    def test_item_spans_point_to_raw_text(self) -> None:
        rows = self.s.execute(select(JournalItem, Journal).join(Journal)).all()
        assert rows
        for item, journal in rows:
            assert journal.raw_text[item.start_offset : item.end_offset] == item.text

    def test_has_past_and_current_quarters(self) -> None:
        assert self.s.scalar(select(func.count(Quarter.id))) == 4
        completed = self.s.scalars(select(Goal).where(Goal.completed_at.is_not(None))).all()
        assert len(completed) == 3  # 지난 분기마다 나이테 한 겹

    def test_demo_cases_exist(self) -> None:
        shared = self.s.scalar(select(Goal).where(Goal.is_shared))
        assert shared is not None and len(shared.members) == 2
        assert self.s.scalar(
            select(func.count(GoalLink.id)).where(GoalLink.status == LinkStatus.PENDING)
        )
        assert self.s.scalar(
            select(func.count(JournalItem.id)).where(JournalItem.item_type == ItemType.PLAN)
        )
        # 한 항목이 개인·공동 목표 둘 다에 확정 연결된 경우
        multi = (
            select(GoalLink.journal_item_id)
            .where(GoalLink.status == LinkStatus.CONFIRMED)
            .group_by(GoalLink.journal_item_id)
            .having(func.count() > 1)
        )
        assert self.s.scalar(select(func.count()).select_from(multi.subquery())) >= 1
