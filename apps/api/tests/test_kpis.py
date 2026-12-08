from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import current_account, current_user
from app.core.db import get_db
from app.main import app
from app.models import (
    CriterionStatus,
    Department,
    Goal,
    GoalCriterion,
    GoalKind,
    GoalKpi,
    GoalLink,
    GoalMember,
    GoalStatus,
    GoalValidationError,
    ItemType,
    Journal,
    JournalItem,
    Kpi,
    KpiDirection,
    KpiMeasurement,
    KpiRole,
    LinkSource,
    LinkStatus,
    Quarter,
    User,
)
from app.seed import seed
from app.services.kpis import Trend, change, goal_kpis, progress
from tests.factories import make_kpi

INC, DEC = KpiDirection.INCREASE, KpiDirection.DECREASE
MEASURED, CONTRIB = KpiRole.MEASURED, KpiRole.CONTRIBUTION


@pytest.fixture
def world(session: Session) -> dict:
    biz = Department(name="사업부", code="biz")
    me = User(name="나")
    q4 = Quarter(year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    q3 = Quarter(year=2026, quarter=3, start_date=date(2026, 7, 1), end_date=date(2026, 9, 30))
    session.add_all([biz, me, q4, q3])
    session.flush()
    dau = make_kpi(session, q4, "DAU", baseline=100, target=200)
    fail = make_kpi(session, q4, "결제 실패율", direction=DEC, baseline=1.2, target=0.5, unit="%")
    dau.department_id = biz.id
    session.commit()
    return {"me": me, "q4": q4, "q3": q3, "biz": biz, "dau": dau, "fail": fail}


def measure(session: Session, kpi: Kpi, *points: tuple[date, float]) -> None:
    kpi.measurements.extend(KpiMeasurement(measured_on=d, value=v) for d, v in points)
    session.commit()
    session.refresh(kpi)


def make_goal(session: Session, w: dict, *links: tuple[Kpi, KpiRole], quarter=None) -> Goal:
    goal = Goal(
        quarter_id=(quarter or w["q4"]).id,
        title="목표",
        created_by_id=w["me"].id,
        members=[GoalMember(user_id=w["me"].id)],
        kpi_links=[GoalKpi(kpi_id=k.id, role=r, hypothesis="가설") for k, r in links],
    )
    session.add(goal)
    session.commit()
    return goal


# ---------- 계산 ----------


class TestProgress:
    def test_no_measurement_uses_baseline(self, world: dict) -> None:
        p = progress(world["dau"])
        assert (p.current, p.measured_on, p.achievement) == (100, None, 0)

    def test_increase(self, session: Session, world: dict) -> None:
        measure(session, world["dau"], (date(2026, 10, 5), 130), (date(2026, 11, 2), 150))
        p = progress(world["dau"])
        assert (p.current, p.measured_on) == (150, date(2026, 11, 2))
        assert p.achievement == pytest.approx(0.5)

    def test_decrease(self, session: Session, world: dict) -> None:
        # 1.2 → 0.5 가 목표일 때 0.85면 절반
        measure(session, world["fail"], (date(2026, 11, 2), 0.85))
        assert progress(world["fail"]).achievement == pytest.approx(0.5)

    @pytest.mark.parametrize(("value", "expected"), [(80, -0.2), (250, 1.5)])
    def test_not_clamped(self, session: Session, world: dict, value: float, expected) -> None:
        """뒷걸음질(음수)과 초과 달성(1 초과)을 그대로 보여준다."""
        measure(session, world["dau"], (date(2026, 11, 2), value))
        assert progress(world["dau"]).achievement == pytest.approx(expected)

    def test_as_of(self, session: Session, world: dict) -> None:
        measure(session, world["dau"], (date(2026, 10, 5), 130), (date(2026, 11, 2), 150))
        assert progress(world["dau"], date(2026, 10, 31)).current == 130
        assert progress(world["dau"], date(2026, 10, 1)).current == 100


class TestChange:
    @pytest.fixture(autouse=True)
    def _points(self, session: Session, world: dict) -> None:
        measure(session, world["dau"], (date(2026, 11, 23), 140), (date(2026, 11, 30), 150))
        measure(session, world["fail"], (date(2026, 11, 23), 0.9), (date(2026, 11, 30), 1.0))

    def test_week_change(self, world: dict) -> None:
        c = change(world["dau"], date(2026, 11, 30), date(2026, 12, 6))
        assert (c.start_value, c.end_value, c.delta, c.trend) == (140, 150, 10, Trend.IMPROVED)

    def test_rise_is_worse_when_lower_is_better(self, world: dict) -> None:
        c = change(world["fail"], date(2026, 11, 30), date(2026, 12, 6))
        assert c.delta == pytest.approx(0.1)
        assert c.trend == Trend.WORSENED

    def test_no_new_measurement_is_flat(self, world: dict) -> None:
        c = change(world["dau"], date(2026, 12, 7), date(2026, 12, 13))
        assert (c.delta, c.trend) == (0, Trend.FLAT)

    def test_before_first_measurement_starts_from_baseline(self, world: dict) -> None:
        c = change(world["dau"], date(2026, 10, 1), date(2026, 11, 23))
        assert (c.start_value, c.end_value) == (100, 140)

    def test_reversed_range(self, world: dict) -> None:
        with pytest.raises(ValueError):
            change(world["dau"], date(2026, 12, 6), date(2026, 11, 30))


def test_target_must_match_direction(session: Session, world: dict) -> None:
    with pytest.raises(IntegrityError):
        make_kpi(session, world["q4"], "잘못된 KPI", direction=DEC, baseline=10, target=20)


class TestRole:
    def test_kind_follows_roles(self, session: Session, world: dict) -> None:
        quant = make_goal(session, world, (world["fail"], MEASURED))
        qual = make_goal(session, world, (world["dau"], CONTRIB))
        mixed = make_goal(session, world, (world["fail"], MEASURED), (world["dau"], CONTRIB))
        assert quant.kind == GoalKind.QUANTITATIVE
        assert qual.kind == GoalKind.QUALITATIVE
        assert mixed.kind == GoalKind.QUANTITATIVE  # 측정 대상이 하나라도 있으면 정량

    def test_kind_changes_with_role(self, session: Session, world: dict) -> None:
        goal = make_goal(session, world, (world["dau"], CONTRIB))
        goal.kpi_links[0].role = MEASURED
        session.commit()
        assert goal.kind == GoalKind.QUANTITATIVE

    def test_only_measured_kpis_have_progress(self, session: Session, world: dict) -> None:
        measure(session, world["fail"], (date(2026, 11, 2), 0.85))
        measure(session, world["dau"], (date(2026, 11, 2), 150))
        goal = make_goal(session, world, (world["fail"], MEASURED), (world["dau"], CONTRIB))
        views = {v.kpi.name: v for v in goal_kpis(goal)}
        assert views["결제 실패율"].role == MEASURED
        assert views["결제 실패율"].progress.achievement == pytest.approx(0.5)
        assert (views["DAU"].role, views["DAU"].progress) == (CONTRIB, None)
        assert views["DAU"].hypothesis == "가설"


# ---------- KPI 연결은 선택, 연결하면 같은 분기 ----------


class TestGoalKpiRule:
    def test_new_goal_without_kpi_is_qualitative(self, session: Session, world: dict) -> None:
        goal = make_goal(session, world)
        assert goal.kind == GoalKind.QUALITATIVE

    def test_kpi_from_other_quarter(self, session: Session, world: dict) -> None:
        with pytest.raises(GoalValidationError, match="분기가 다릅니다"):
            make_goal(session, world, (world["dau"], CONTRIB), quarter=world["q3"])

    def test_removing_last_kpi(self, session: Session, world: dict) -> None:
        goal = make_goal(session, world, (world["dau"], CONTRIB), (world["fail"], CONTRIB))
        goal.kpi_links.pop()
        session.commit()
        goal.kpi_links.clear()
        session.commit()  # KPI가 없어져도 정성 목표로 남는다
        assert goal.kind == GoalKind.QUALITATIVE

    def test_deleting_last_link_directly(self, session: Session, world: dict) -> None:
        goal = make_goal(session, world, (world["dau"], CONTRIB))
        session.delete(session.get(GoalKpi, (goal.id, world["dau"].id)))
        session.commit()

    def test_adding_kpi_from_other_quarter_later(self, session: Session, world: dict) -> None:
        goal = make_goal(session, world)
        other = make_kpi(session, world["q3"], "지난 분기 KPI")
        goal.kpi_links.append(GoalKpi(kpi_id=other.id, role=CONTRIB))
        with pytest.raises(GoalValidationError, match="분기가 다릅니다"):
            session.commit()

    def test_deleting_goal_is_fine(self, session: Session, world: dict) -> None:
        goal = make_goal(session, world, (world["dau"], CONTRIB))
        session.delete(goal)
        session.commit()

    def test_legacy_goal_can_still_change(self, session: Session, world: dict) -> None:
        """마이그레이션 전부터 있던 KPI 없는 목표도 상태 변경은 된다."""
        session.connection().exec_driver_sql(
            "INSERT INTO goals (quarter_id, title, is_shared, status, created_by_id)"
            f" VALUES ({world['q4'].id}, '예전 목표', 0, 'in_progress', {world['me'].id})"
        )
        goal = session.scalar(select(Goal).where(Goal.title == "예전 목표"))
        goal.status = GoalStatus.COMPLETED
        session.commit()


# ---------- API ----------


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
        app.dependency_overrides[current_account] = lambda: User(id=0, name="로그인 사용자")
        yield TestClient(app)
        app.dependency_overrides.clear()

    def test_departments(self, client: TestClient, world: dict) -> None:
        assert client.get("/departments").json() == [
            {"id": world["biz"].id, "name": "사업부", "code": "biz", "parent_id": None}
        ]

    def test_list_and_filter(self, client: TestClient, session: Session, world: dict) -> None:
        measure(session, world["dau"], (date(2026, 11, 2), 150))
        body = client.get("/kpis", params={"quarter_id": world["q4"].id}).json()
        assert [k["name"] for k in body] == ["DAU", "결제 실패율"]
        assert body[0]["progress"] == {
            "baseline": 100,
            "target": 200,
            "current": 150,
            "measured_on": "2026-11-02",
            "achievement_rate": 50.0,
        }
        res = client.get("/kpis", params={"department_id": world["biz"].id})
        assert [k["name"] for k in res.json()] == ["DAU"]

    def test_detail(self, client: TestClient, session: Session, world: dict) -> None:
        measure(session, world["dau"], (date(2026, 10, 5), 120), (date(2026, 11, 2), 150))
        goal = make_goal(session, world, (world["dau"], CONTRIB))
        body = client.get(f"/kpis/{world['dau'].id}").json()
        assert [m["value"] for m in body["measurements"]] == [120, 150]
        assert body["goals"] == [
            {"id": goal.id, "title": "목표", "role": "contribution", "hypothesis": "가설"}
        ]
        assert client.get("/kpis/9999").status_code == 404

    def test_goal_response(self, client: TestClient, session: Session, world: dict) -> None:
        measure(session, world["fail"], (date(2026, 11, 2), 0.85))
        quant = make_goal(session, world, (world["fail"], MEASURED))
        qual = make_goal(session, world, (world["dau"], CONTRIB))
        journal = Journal(
            user_id=world["me"].id, raw_text="가이드 1장 작성", work_date=date(2026, 11, 3)
        )
        item = JournalItem(
            seq=0, text="가이드 1장 작성", start_offset=0, end_offset=9, item_type=ItemType.DONE
        )
        item.links = [GoalLink(goal_id=qual.id, status=LinkStatus.CONFIRMED, source=LinkSource.AI)]
        journal.items.append(item)
        qual.criteria = [
            GoalCriterion(
                seq=0,
                title="1장 완성",
                status=CriterionStatus.DONE,
                deliverable_url="https://wiki.example.com/1",
                reported_by_id=world["me"].id,
                evidence=[item],
            )
        ]
        session.add(journal)
        session.commit()

        body = client.get(f"/goals/{quant.id}").json()
        assert body["kind"] == "quantitative" and body["criteria"] == []
        [k] = body["kpis"]
        assert (k["role"], k["progress"]["achievement_rate"]) == ("measured", 50.0)

        body = client.get(f"/goals/{qual.id}").json()
        [k] = body["kpis"]
        assert (k["role"], k["progress"], k["hypothesis"]) == ("contribution", None, "가설")
        [c] = body["criteria"]
        assert (c["status"], c["deliverable_url"]) == ("done", "https://wiki.example.com/1")
        assert c["evidence"] == [
            {
                "journal_item_id": item.id,
                "journal_id": journal.id,
                "work_date": "2026-11-03",
                "text": "가이드 1장 작성",
            }
        ]


# ---------- 시드 ----------


class TestSeed:
    @pytest.fixture(autouse=True)
    def _seed(self, session: Session) -> None:
        seed(session)
        self.s = session

    def test_every_goal_has_same_quarter_kpi(self) -> None:
        for goal in self.s.scalars(select(Goal)):
            assert goal.kpi_links
            assert all(link.kpi.quarter_id == goal.quarter_id for link in goal.kpi_links)

    def test_both_goal_kinds_and_departments(self) -> None:
        kinds = {g.kind for g in self.s.scalars(select(Goal))}
        assert kinds == {GoalKind.QUANTITATIVE, GoalKind.QUALITATIVE}
        assert {d.code for d in self.s.scalars(select(Department))} == {"biz", "rnd", "mgmt"}
        assert all(u.department_id for u in self.s.scalars(select(User)))

    def test_quantitative_goals_have_measured_progress(self) -> None:
        goals = self.s.scalars(select(Goal)).all()
        quant = [g for g in goals if g.kind == GoalKind.QUANTITATIVE]
        assert {g.title for g in quant} == {"결제 모듈 안정화", "고객 문의 자동 분류"}
        for goal in quant:
            for v in goal_kpis(goal):
                if v.role == MEASURED:
                    assert v.progress.measured_on is not None
                    assert 0 < v.progress.achievement < 1  # 진행 중
                else:
                    assert v.progress is None

    def test_measured_and_contribution_mixed(self) -> None:
        payment = self.s.scalar(select(Goal).where(Goal.title == "결제 모듈 안정화"))
        roles = {link.kpi.name: link.role for link in payment.kpi_links}
        assert roles == {"결제 실패율": MEASURED, "월매출": CONTRIB}

    def test_criteria_evidence_is_linked_to_goal(self) -> None:
        criteria = self.s.scalars(select(GoalCriterion)).all()
        assert any(c.evidence for c in criteria)
        for c in criteria:
            for item in c.evidence:
                assert any(
                    link.goal_id == c.goal_id and link.status == LinkStatus.CONFIRMED
                    for link in item.links
                )
            if c.status == CriterionStatus.TODO:
                assert c.reported_by_id is None
