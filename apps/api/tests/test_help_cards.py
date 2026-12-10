from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import get_db
from app.main import app
from app.models import Quarter, User
from app.routers.help_cards import get_chat_llm, get_embedder, get_llm
from app.services.embeddings import index_missing
from app.services.help_agent import EXTRACT_SYSTEM, GUIDE_SYSTEM
from app.services.llm import LLMError
from tests.factories import make_goal, member, write_solved
from tests.fakes import FakeEmbedder, ScriptedLLM


@pytest.fixture
def users(session: Session) -> dict[str, User]:
    u = {n: member(n) for n in ["나", "이예린", "구경꾼"]}
    session.add_all(u.values())
    session.flush()
    write_solved(session, u["이예린"], "PG 결제 승인 타임아웃", "타임아웃 10초, 재시도 2회")
    session.commit()
    index_missing(session, FakeEmbedder())
    return u


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def client(engine: Engine, embedder: FakeEmbedder) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _db() -> Iterator[Session]:
        with factory() as s:
            yield s

    def respond(system: str, _user: str, _schema: dict):
        if system == EXTRACT_SYSTEM:
            return {
                "verdict": "valid",
                "answers": {"blocker": "PG 결제 승인이 타임아웃 남", "stack": "스프링"},
                "none": [],
                "follow_up": "",
            }
        if system == GUIDE_SYSTEM:
            return {"headline": "타임아웃부터", "steps": ["타임아웃 늘리기"], "check": "재현"}
        return LLMError("요약 없음 → 원문")

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_llm] = lambda: ScriptedLLM(respond)
    app.dependency_overrides[get_chat_llm] = lambda: ScriptedLLM(respond)
    app.dependency_overrides[get_embedder] = lambda: embedder
    yield TestClient(app)
    app.dependency_overrides.clear()


def h(user: User) -> dict[str, str]:
    return {"X-User-Id": str(user.id)}


def test_full_flow(client: TestClient, users: dict) -> None:
    me = h(users["나"])
    res = client.post("/api/help-cards", json={"title": "PG 결제 타임아웃"}, headers=me)
    assert res.status_code == 201
    card = res.json()
    cid = card["id"]
    assert card["status"] == "chatting" and card["ready"] is False
    assert [m["role"] for m in card["messages"]] == ["assistant"]

    # 상황을 한 번은 말해야 찾을 수 있다
    assert client.post(f"/api/help-cards/{cid}/solutions", headers=me).status_code == 409

    card = client.post(
        f"/api/help-cards/{cid}/messages", json={"text": "승인이 타임아웃 나요"}, headers=me
    ).json()
    assert card["ready"] is True  # 언제든 '바로 찾아보기' 가능
    done = {t["key"] for t in card["targets"] if t["done"]}
    assert done == {"blocker"}  # 묻지 않은 항목(stack)은 저장하지 않는다
    assert 20 < card["progress"] < 80

    card = client.post(f"/api/help-cards/{cid}/solutions", headers=me).json()
    assert card["status"] == "choosing" and card["progress"] == 80
    [sol] = card["solutions"]
    assert sol["summary"] == "타임아웃 10초, 재시도 2회" and "이예린" not in str(card)
    assert [s["name"] for s in card["steps"]][-1] == "해결 경험 정리"

    # 목록: 카드 형태
    [listed] = client.get("/api/help-cards", headers=me).json()
    assert listed["id"] == cid and listed["status"] == "choosing"

    card = client.post(
        f"/api/help-cards/{cid}/choose", json={"solution_id": sol["id"]}, headers=me
    ).json()
    assert card["status"] == "reported" and card["progress"] == 100
    assert card["chosen_title"] == sol["title"]
    assert card["report"]["guide"]["headline"] == "타임아웃부터"
    assert card["report"]["solution"]["summary"] == sol["summary"]

    # 다 끝난 카드: 대화·검색·고르기 불가 → 카드를 누르면 리포트
    assert (
        client.post(f"/api/help-cards/{cid}/messages", json={"text": "x"}, headers=me).status_code
        == 409
    )
    assert client.post(f"/api/help-cards/{cid}/solutions", headers=me).status_code == 409
    assert (
        client.post(f"/api/help-cards/{cid}/choose", json={"solution_id": None}, headers=me)
        .status_code
        == 409
    )  # fmt: skip

    # 리포트는 직접 고칠 수 있다 (보낸 섹션만, 동료의 '참고한 해결'은 그대로)
    url = f"/api/help-cards/{cid}/report"
    edit = {
        "blocker": [{"label": "막힌 점", "text": "  승인 API가 30초 넘게 걸림 "}],
        "guide": {
            "headline": "타임아웃을 10초로",
            "steps": ["설정 변경", " ", "재시도 추가"],
            "check": "c",
        },
    }
    edited = client.patch(url, json=edit, headers=me).json()["report"]
    assert edited["blocker"] == [{"label": "막힌 점", "text": "승인 API가 30초 넘게 걸림"}]
    assert edited["guide"] == {
        "headline": "타임아웃을 10초로",
        "steps": ["설정 변경", "재시도 추가"],
        "check": "c",
    }
    assert edited["solution"]["summary"] == sol["summary"]
    wrong = {"detail": [{"label": "막힌 점", "text": "x"}]}  # 다른 섹션 항목
    assert client.patch(url, json=wrong, headers=me).status_code == 400
    too_long = {"blocker": [{"label": "막힌 점", "text": "가" * 301}]}
    assert client.patch(url, json=too_long, headers=me).status_code == 422
    no_steps = {"guide": {"headline": "h", "steps": [], "check": ""}}
    assert client.patch(url, json=no_steps, headers=me).status_code == 400
    assert client.patch(url, json=edit, headers=h(users["이예린"])).status_code == 404

    # 해결 경험 주인 정원에 꽃. 누가 골랐는지는 없다.
    [flower] = client.get("/api/flowers", headers=h(users["이예린"])).json()
    assert flower["topic"] == "PG 결제 타임아웃"
    assert flower["solution"] == "타임아웃 10초, 재시도 2회"
    assert "나" not in flower.values()
    assert client.get("/api/flowers", headers=me).json() == []


def test_cards_are_private(client: TestClient, users: dict) -> None:
    cid = client.post("/api/help-cards", json={"title": "막힌 일"}, headers=h(users["나"])).json()[
        "id"
    ]
    other = h(users["구경꾼"])
    assert client.get("/api/help-cards", headers=other).json() == []
    assert client.get(f"/api/help-cards/{cid}", headers=other).status_code == 404
    assert client.delete(f"/api/help-cards/{cid}", headers=other).status_code == 404
    assert client.get("/api/help-cards").status_code == 401
    assert client.delete(f"/api/help-cards/{cid}", headers=h(users["나"])).status_code == 204


def test_goal_must_be_mine(client: TestClient, session: Session, users: dict) -> None:
    q4 = Quarter(year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    session.add(q4)
    session.flush()
    mine = make_goal(session, q4, "결제 모듈 안정화", [users["나"]])
    theirs = make_goal(session, q4, "남의 목표", [users["구경꾼"]])
    session.commit()
    me = h(users["나"])
    res = client.post("/api/help-cards", json={"title": "막힌 일", "goal_id": mine.id}, headers=me)
    assert res.json()["goal"] == {"id": mine.id, "title": "결제 모듈 안정화"}
    assert "결제 모듈 안정화" in res.json()["messages"][0]["text"]
    res = client.post(
        "/api/help-cards", json={"title": "막힌 일", "goal_id": theirs.id}, headers=me
    )
    assert res.status_code == 400


def test_search_down_still_reaches_guide(
    client: TestClient, users: dict, embedder: FakeEmbedder
) -> None:
    """검색 서버가 꺼져도 카드가 막히지 않는다: 해결 경험 없이 고르기 → '맞는 게 없음' → 가이드."""
    me = h(users["나"])
    cid = client.post("/api/help-cards", json={"title": "막힌 일"}, headers=me).json()["id"]
    client.post(f"/api/help-cards/{cid}/messages", json={"text": "타임아웃"}, headers=me)
    embedder.fail = True
    res = client.post(f"/api/help-cards/{cid}/solutions", headers=me)
    assert res.status_code == 200
    assert (res.json()["status"], res.json()["solutions"]) == ("choosing", [])
    assert "검색을 쓸 수 없어" in res.json()["steps"][-1]["detail"]
    res = client.post(f"/api/help-cards/{cid}/choose", json={"solution_id": None}, headers=me)
    assert res.status_code == 200 and res.json()["status"] == "reported"


def test_blank_message_is_rejected(client: TestClient, users: dict) -> None:
    """공백만 보낸 메시지는 대화로 치지 않는다 (질문 예산을 쓰지 않음)."""
    me = h(users["나"])
    cid = client.post("/api/help-cards", json={"title": "  막힌 일  "}, headers=me).json()["id"]
    assert (
        client.post(f"/api/help-cards/{cid}/messages", json={"text": "   "}, headers=me).status_code
        == 422
    )
    card = client.get(f"/api/help-cards/{cid}", headers=me).json()
    assert card["title"] == "막힌 일" and len(card["messages"]) == 1
    # 노트 제목: 공백만은 안 되고, 한 글자는 되며, 50자를 넘으면 안 된다
    assert client.post("/api/help-cards", json={"title": "   "}, headers=me).status_code == 422
    assert client.post("/api/help-cards", json={"title": " a "}, headers=me).status_code == 201
    assert client.post("/api/help-cards", json={"title": "가" * 51}, headers=me).status_code == 422
    too_long = {"text": "가" * 501}  # 답 한 번은 500자까지
    assert (
        client.post(f"/api/help-cards/{cid}/messages", json=too_long, headers=me).status_code == 422
    )
