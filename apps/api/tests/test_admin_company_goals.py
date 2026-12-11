"""관리자가 상위 목표를 정하고, 사원이 그중 하나를 골라 하위 목표를 직접 만든다."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import get_db
from app.main import app
from app.models import Company, CompanyGoal, Goal, GoalKind, Quarter, User, UserRole
from app.routers import village as village_router
from app.services import village as village_service
from app.services.village import calendar_quarter
from tests.factories import member

TODAY = date(2026, 12, 7)
URL = "/api/admin/company-goals"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(village_service, "today", lambda: TODAY)
    monkeypatch.setattr(village_router, "today", lambda: TODAY)


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _db() -> Iterator[Session]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    yield TestClient(app)
    app.dependency_overrides.clear()


def h(user: User) -> dict[str, str]:
    return {"X-User-Id": str(user.id)}


def new_company(session: Session, name: str) -> dict:
    """분기·상위 목표·KPI가 하나도 없는 새 회사. (봇을 막 설치한 워크스페이스)"""
    c = Company(name=name, slack_team_id=f"T_{name}")
    session.add(c)
    session.flush()
    admin = member(f"{name}-관리자", company_id=c.id, role=UserRole.ADMIN)
    a, b = member(f"{name}-가", company_id=c.id), member(f"{name}-나", company_id=c.id)
    session.add_all([admin, a, b])
    session.commit()
    return {"company": c, "admin": admin, "a": a, "b": b}


@pytest.fixture
def w(session: Session) -> dict:
    return new_company(session, "우리")


def test_calendar_quarter() -> None:
    assert calendar_quarter(date(2026, 12, 7)) == (2026, 4, date(2026, 10, 1), date(2026, 12, 31))
    assert calendar_quarter(date(2027, 1, 1)) == (2027, 1, date(2027, 1, 1), date(2027, 3, 31))
    assert calendar_quarter(date(2026, 5, 31)) == (2026, 2, date(2026, 4, 1), date(2026, 6, 30))


def test_admin_sets_goal_then_member_creates_sub_goal(
    client: TestClient, session: Session, w: dict
) -> None:
    """새 회사: 관리자가 상위 목표를 정하면 사원이 KPI 없이도 하위 목표를 만든다."""
    r = client.post(URL, json={"title": "  고객  경험 개선 ", "kpi": None}, headers=h(w["admin"]))
    assert r.status_code == 201, r.text
    top = r.json()
    assert (top["title"], top["kpi"], top["goal_count"]) == ("고객 경험 개선", None, 0)

    q = session.scalar(select(Quarter).where(Quarter.company_id == w["company"].id))
    assert (q.year, q.quarter, q.start_date, q.end_date) == (
        2026, 4, date(2026, 10, 1), date(2026, 12, 31)
    )  # fmt: skip

    # 사원은 이번 분기 상위 목표 목록에서 고른다
    [listed] = client.get("/api/company-goals?quarter=current", headers=h(w["a"])).json()
    assert listed["id"] == top["id"]

    r = client.post(
        "/api/goals",
        json={"company_goal_id": top["id"], "title": "FAQ 자동 답변 도입",
              "done_criteria": "자주 묻는 질문 30개 자동 답변", "member_ids": [w["b"].id]},
        headers=h(w["a"]),
    )  # fmt: skip
    assert r.status_code == 201, r.text
    goal = session.get(Goal, r.json()["id"])
    session.refresh(goal)
    assert goal.company_goal_id == top["id"] and goal.is_shared
    assert goal.kpi_links == [] and goal.kind == GoalKind.QUALITATIVE

    [after] = client.get(URL, headers=h(w["admin"])).json()
    assert after["goal_count"] == 1


def test_village_of_new_company_has_quarter(client: TestClient, w: dict) -> None:
    """분기가 없던 새 회사도 마을이 404가 아니다."""
    r = client.get("/api/village", headers=h(w["a"]))
    assert r.status_code == 200, r.text
    assert r.json()["quarter"]["label"] == "2026 Q4"
    assert r.json()["goals"] == []


def test_member_cannot_manage(client: TestClient, w: dict) -> None:
    assert client.get(URL, headers=h(w["a"])).status_code == 403
    assert client.post(URL, json={"title": "몰래 목표"}, headers=h(w["a"])).status_code == 403


def test_update_and_delete(client: TestClient, session: Session, w: dict) -> None:
    hd = h(w["admin"])
    top = client.post(URL, json={"title": "매출 성장", "kpi": "월매출 10% 증가"}, headers=hd).json()
    other = client.post(URL, json={"title": "비용 절감"}, headers=hd).json()

    r = client.patch(f"{URL}/{top['id']}", json={"title": "매출 성장 2"}, headers=hd)
    assert (r.json()["title"], r.json()["kpi"]) == ("매출 성장 2", "월매출 10% 증가")
    r = client.patch(f"{URL}/{top['id']}", json={"kpi": None}, headers=hd)
    assert r.json()["kpi"] is None  # 명시적으로 비우면 정성 목표
    r = client.patch(f"{URL}/{top['id']}", json={"title": "비용 절감"}, headers=hd)
    assert r.status_code == 409

    # 하위 목표가 걸린 상위 목표는 지울 수 없다
    client.post(
        "/api/goals",
        json={"company_goal_id": top["id"], "title": "가격 실험", "done_criteria": "실험 3회"},
        headers=h(w["a"]),
    )
    assert client.delete(f"{URL}/{top['id']}", headers=hd).status_code == 409
    assert client.delete(f"{URL}/{other['id']}", headers=hd).status_code == 204
    assert session.get(CompanyGoal, other["id"]) is None


def test_validation(client: TestClient, w: dict) -> None:
    hd = h(w["admin"])
    # 글자수 제한은 없다. 한 글자도 되고, 빈칸만 있으면 안 된다
    assert client.post(URL, json={"title": "   "}, headers=hd).status_code == 422
    assert client.post(URL, json={"title": "  가  "}, headers=hd).json()["title"] == "가"
    client.post(URL, json={"title": "고객 경험"}, headers=hd)
    assert client.post(URL, json={"title": "고객 경험"}, headers=hd).status_code == 409


def test_other_company_goal_is_invisible(client: TestClient, session: Session, w: dict) -> None:
    theirs = new_company(session, "남")
    top = client.post(URL, json={"title": "남의 목표"}, headers=h(theirs["admin"])).json()

    assert client.get(URL, headers=h(w["admin"])).json() == []
    assert client.patch(f"{URL}/{top['id']}", json={"title": "가로채기"},
                        headers=h(w["admin"])).status_code == 404  # fmt: skip
    assert client.delete(f"{URL}/{top['id']}", headers=h(w["admin"])).status_code == 404
    # 사원도 다른 회사 상위 목표로는 하위 목표를 만들 수 없다
    r = client.post(
        "/api/goals",
        json={"company_goal_id": top["id"], "title": "가로채기", "done_criteria": "안 됨"},
        headers=h(w["a"]),
    )
    assert r.status_code == 400
