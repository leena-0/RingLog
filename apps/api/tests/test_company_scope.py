"""회사(워크스페이스)마다 분기·회사 목표·KPI·목표·해결 경험이 나뉘는지."""

from collections.abc import Iterator
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import get_db
from app.main import app
from app.models import Company, CompanyGoal, Journal, Quarter, User
from app.reports import scheduler
from app.reports.periods import PeriodKind, parse_evaluation
from app.routers import village as village_router
from app.services import village as village_service
from app.services.embeddings import index_missing
from app.services.help_agent import search
from tests.factories import make_goal, make_kpi, member, write_solved
from tests.fakes import FakeEmbedder

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(village_service, "today", lambda: TODAY)
    monkeypatch.setattr(village_router, "today", lambda: TODAY)


def company_world(session: Session, name: str) -> dict:
    """회사 하나: 3·4분기, 이번 분기 회사 목표·KPI, 사람 둘, 지난 분기 목표 하나."""
    c = Company(name=name, slack_team_id=f"T_{name}")
    session.add(c)
    session.flush()
    q3 = Quarter(company_id=c.id, year=2026, quarter=3,
                 start_date=date(2026, 7, 1), end_date=date(2026, 9, 30))  # fmt: skip
    q4 = Quarter(company_id=c.id, year=2026, quarter=4,
                 start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))  # fmt: skip
    a, b = member(f"{name}-가", company_id=c.id), member(f"{name}-나", company_id=c.id)
    session.add_all([q3, q4, a, b])
    session.flush()
    co = CompanyGoal(quarter_id=q4.id, title=f"{name} 목표")
    session.add(co)
    kpi = make_kpi(session, q4, f"{name} KPI")
    goal = make_goal(session, q4, f"{name} 건물", [a])
    old = make_goal(session, q3, f"{name} 지난 건물", [a])
    session.add(Journal(user_id=b.id, raw_text="일지", work_date=date(2026, 12, 1)))
    write_solved(session, b, f"{name} 결제 승인 타임아웃", "타임아웃 10초")
    session.flush()
    return {"company": c, "q3": q3, "q4": q4, "a": a, "b": b, "co": co, "kpi": kpi,
            "goal": goal, "old": old}  # fmt: skip


@pytest.fixture
def two(session: Session) -> tuple[dict, dict]:
    mine, theirs = company_world(session, "우리"), company_world(session, "남")
    session.commit()
    index_missing(session, FakeEmbedder())
    return mine, theirs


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


def test_same_year_quarter_per_company(two: tuple[dict, dict]) -> None:
    mine, theirs = two
    assert (mine["q4"].year, mine["q4"].quarter) == (theirs["q4"].year, theirs["q4"].quarter)
    assert mine["q4"].id != theirs["q4"].id


def test_village_and_company_goals(client: TestClient, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    v = client.get("/api/village", headers=h(mine["a"])).json()
    assert v["quarter"]["id"] == mine["q4"].id
    assert [r["quarter_id"] for r in v["rings"]] == [mine["q3"].id]  # 남의 3분기는 나이테가 아님
    assert [g["title"] for g in v["goals"]] == ["우리 건물"]

    cos = client.get("/api/company-goals", headers=h(mine["a"])).json()
    assert [c["title"] for c in cos] == ["우리 목표"]
    summary = client.get("/api/company-goals/summary", headers=h(theirs["a"])).json()
    assert [s["company_goal"]["title"] for s in summary] == ["남 목표"]


def test_all_goal_items_are_company_scoped_and_hide_journals(
    client: TestClient, two: tuple[dict, dict]
) -> None:
    mine, theirs = two
    rows = client.get("/api/company-goals/items", headers=h(mine["b"])).json()
    assert [r["title"] for r in rows] == ["우리 건물"]
    assert rows[0]["owner_names"] == [mine["a"].name]
    assert rows[0]["is_mine"] is False
    assert "done_criteria" not in rows[0] and "my_links" not in rows[0]
    other = client.get("/api/company-goals/items", headers=h(theirs["a"])).json()
    assert [r["title"] for r in other] == ["남 건물"]


def test_album_of_other_company_is_hidden(client: TestClient, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    url = f"/api/quarters/{theirs['q3'].id}/album"
    assert client.get(url, headers=h(mine["a"])).status_code == 404
    assert client.get(url, headers=h(theirs["a"])).status_code == 200


def test_cannot_pick_other_company_goal(client: TestClient, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    body = {"company_goal_id": theirs["co"].id, "title": "몰래", "done_criteria": "기준 통과",
            "member_ids": []}  # fmt: skip
    assert client.post("/api/goals", json=body, headers=h(mine["a"])).status_code == 400
    body["company_goal_id"] = mine["co"].id
    res = client.post("/api/goals", json=body, headers=h(mine["a"]))
    assert res.status_code == 201


def test_kpis_and_legacy_goals(client: TestClient, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    names = [k["name"] for k in client.get("/kpis", headers=h(mine["a"])).json()]
    assert names == ["우리 KPI", "DAU", "DAU"]  # make_goal이 3·4분기마다 DAU를 만든다
    assert client.get(f"/kpis/{theirs['kpi'].id}", headers=h(mine["a"])).status_code == 404
    assert client.get(f"/kpis/{mine['kpi'].id}", headers=h(mine["a"])).status_code == 200

    titles = {g["title"] for g in client.get("/goals", headers=h(mine["a"])).json()}
    assert titles == {"우리 건물", "우리 지난 건물"}
    assert client.get(f"/goals/{theirs['goal'].id}", headers=h(mine["a"])).status_code == 404


def test_evidence_period_is_my_company(session: Session, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    p = parse_evaluation(session, mine["company"].id, "2026-Q4")
    assert p is not None and p.start == mine["q4"].start_date
    assert parse_evaluation(session, None, "2026-Q4") is None  # 회사 없는 분기는 없다


def test_evidence_pdf_of_other_company_quarter(client: TestClient, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    res = client.get(
        "/api/reports/evidence.pdf", params={"quarter_id": theirs["q4"].id}, headers=h(mine["a"])
    )
    assert res.status_code == 404


def test_scheduler_per_company(session: Session, two: tuple[dict, dict]) -> None:
    mine, theirs = two
    now = datetime(2027, 1, 1, 10)  # 4분기가 끝난 다음 날
    periods = scheduler.due_periods(session, now, mine["company"].id)
    assert {p.kind for p in periods} == {PeriodKind.WEEK, PeriodKind.QUARTER, PeriodKind.HALF}
    q4 = next(p for p in periods if p.kind == PeriodKind.QUARTER)
    assert scheduler.users_for(session, q4, mine["company"].id) == [mine["a"].id, mine["b"].id]
    assert scheduler.users_for(session, q4, theirs["company"].id) == [
        theirs["a"].id,
        theirs["b"].id,
    ]
    assert mine["company"].id in scheduler.company_ids(session)


def test_help_search_stays_in_company(session: Session, two: tuple[dict, dict]) -> None:
    mine, _ = two
    found = search(session, FakeEmbedder(), mine["a"].id, ["결제 승인 타임아웃"])
    assert [f.resolution.problem for f in found] == ["우리 결제 승인 타임아웃"]
