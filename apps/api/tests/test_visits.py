# ruff: noqa: F811
# Imported pytest fixtures are injected by parameter name.
from datetime import date

from app.models import Company, Quarter
from tests.test_mvp_api import client, fixed_today, h, world  # noqa: F401


def test_visit_only_shared_exteriors(client, world):
    na, ye, other = [world["users"][n] for n in ["이나영", "이예린", "박서연"]]
    data = client.get(f"/api/visits/{na.id}", headers=h(ye)).json()
    assert [g["id"] for g in data["village"]["goals"]] == [world["payment"].id]
    assert data["village"]["flowers"] == []
    assert data["village"]["mailbox_count"] == 0
    # 나이테 개수만 같게, 친구의 분기별 목표 수는 감춘다
    assert data["village"]["rings"] == [{"quarter_id": world["q3"].id, "label": "2026 Q3",
                                         "goal_count": 0, "completed_count": 0}]  # fmt: skip
    goal = data["village"]["goals"][0]
    assert goal["title"] == world["payment"].title  # 공동 목표라 이름은 보인다
    assert goal["done_criteria"] == "" and goal["members"] == []
    assert "my_links" not in goal
    data = client.get(f"/api/visits/{na.id}", headers=h(other)).json()
    assert data["village"]["goals"] == []


def test_guestbook_persistence_validation_and_scope(client, world, session):
    na, ye = [world["users"][n] for n in ["이나영", "이예린"]]
    url = f"/api/visits/{na.id}/guestbook"
    assert client.post(url, headers=h(ye), json={"text": " 반가워요 "}).status_code == 204
    entries = client.get(url, headers=h(na)).json()
    assert entries[0]["text"] == "반가워요"
    assert entries[0]["author_name"] == ye.name
    assert client.post(url, headers=h(ye), json={"text": "  "}).status_code == 422
    assert client.post(url, headers=h(ye), json={"text": "a" * 501}).status_code == 422
    assert client.get(url).status_code == 401
    company = Company(name="다른 회사")
    session.add(company)
    session.flush()
    ye.company_id = company.id
    session.commit()
    assert client.get(url, headers=h(ye)).status_code == 404
    assert client.post(url, headers=h(ye), json={"text": "hello"}).status_code == 404
    assert client.get(f"/api/visits/{na.id}", headers=h(ye)).status_code == 404


def test_guestbook_time_is_utc_and_own_book_is_closed(client, world):
    na, ye = [world["users"][n] for n in ["이나영", "이예린"]]
    url = f"/api/visits/{na.id}/guestbook"
    client.post(url, headers=h(ye), json={"text": "안녕"})
    [entry] = client.get(url, headers=h(na)).json()
    # 시간대가 붙어 있어야 브라우저가 한국 시각으로 바르게 바꾼다
    assert entry["created_at"].endswith(("Z", "+00:00"))
    assert client.post(url, headers=h(na), json={"text": "셀프 인사"}).status_code == 400


def test_guestbook_notifications_are_owner_only_and_readable(client, world):
    na, ye, other = [world["users"][n] for n in ["이나영", "이예린", "박서연"]]
    url = "/api/visits/guestbook-notifications"
    book_url = f"/api/visits/{na.id}/guestbook"
    assert client.get(url, headers=h(na)).json() == {
        "unread_count": 0,
        "latest_author_name": None,
    }
    assert client.post(book_url, headers=h(ye), json={"text": "안녕"}).status_code == 204
    assert client.post(book_url, headers=h(other), json={"text": "반가워"}).status_code == 204
    assert client.get(url, headers=h(na)).json() == {
        "unread_count": 2,
        "latest_author_name": other.name,
    }
    assert client.get(url, headers=h(ye)).json()["unread_count"] == 0
    assert client.get(book_url, headers=h(na)).status_code == 200
    assert client.get(url, headers=h(na)).json()["unread_count"] == 2
    assert client.post(f"{url}/read", headers=h(ye)).status_code == 204
    assert client.get(url, headers=h(na)).json()["unread_count"] == 2
    assert client.post(f"{url}/read", headers=h(na)).status_code == 204
    assert client.get(url, headers=h(na)).json()["unread_count"] == 0
    assert client.post(book_url, headers=h(ye), json={"text": "또 왔어요"}).status_code == 204
    assert client.get(url, headers=h(na)).json()["unread_count"] == 1


def test_neighbors_are_signed_up_colleagues_only(client, world, session):
    """Slack 일지로만 만들어진(가입 전) 동료는 이웃 목록에 없고 마을도 열리지 않는다."""
    from app.models import User

    na, ye = [world["users"][n] for n in ["이나영", "이예린"]]
    names = [u["name"] for u in client.get("/api/visits", headers=h(na)).json()]
    assert names == ["이예린", "박서연"]
    assert all(u["slack_user_id"] is None for u in client.get("/api/visits", headers=h(na)).json())

    ghost = User(name="일지만 쓴 사람", company_id=na.company_id)  # 가입 전
    session.add(ghost)
    ye.signed_up_at = None
    session.commit()
    names = [u["name"] for u in client.get("/api/visits", headers=h(na)).json()]
    assert names == ["박서연"]
    assert client.get(f"/api/visits/{ye.id}", headers=h(na)).status_code == 404
    assert client.get(f"/api/visits/{ghost.id}", headers=h(na)).status_code == 404
    book = f"/api/visits/{ye.id}/guestbook"
    assert client.post(book, headers=h(na), json={"text": "안녕"}).status_code == 404


def test_rings_only_this_year(client, world, session):
    """지난해 분기는 나이테에서 빠진다 (기록은 남는다). 올해 지난 분기만 최대 3개."""
    old = Quarter(company_id=world["q3"].company_id, year=2025, quarter=4,
                  start_date=date(2025, 10, 1), end_date=date(2025, 12, 31))  # fmt: skip
    session.add(old)
    session.flush()
    na = world["users"]["이나영"]
    rings = client.get("/api/village", headers=h(na)).json()["rings"]
    assert [r["label"] for r in rings] == ["2026 Q3"]
    assert session.get(Quarter, old.id) is not None
