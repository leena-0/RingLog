"""MVP 화면 API: 로그인·내 정보, 마을, 목표, 회사 목표, 우체통."""

from collections.abc import Iterator
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core import auth
from app.core.config import settings
from app.core.db import get_db
from app.main import app
from app.models import (
    Company,
    CompanyGoal,
    Flower,
    Goal,
    GoalAlias,
    GoalLink,
    GoalStatus,
    HelpCard,
    HelpCardStatus,
    ItemType,
    Journal,
    JournalItem,
    LinkSource,
    LinkStatus,
    MailboxItem,
    Quarter,
    ReportKind,
    User,
)
from app.routers import village as village_router
from app.services import village as village_service
from tests.factories import make_goal, member

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(village_service, "today", lambda: TODAY)
    monkeypatch.setattr(village_router, "today", lambda: TODAY)


def item(
    session: Session,
    user: User,
    day: date,
    text: str,
    links: list[tuple[Goal, LinkStatus, float]],
    kind: ItemType = ItemType.DONE,
) -> JournalItem:
    j = Journal(user_id=user.id, raw_text=text, work_date=day)
    it = JournalItem(seq=0, text=text, start_offset=0, end_offset=len(text), item_type=kind)
    for goal, status, conf in links:
        it.links.append(
            GoalLink(goal_id=goal.id, status=status, source=LinkSource.AI, confidence=conf)
        )
    j.items.append(it)
    session.add(j)
    session.flush()
    return it


@pytest.fixture
def world(session: Session) -> dict:
    q3 = Quarter(year=2026, quarter=3, start_date=date(2026, 7, 1), end_date=date(2026, 9, 30))
    q4 = Quarter(year=2026, quarter=4, start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    users = {n: member(n) for n in ["이나영", "이예린", "박서연"]}
    session.add_all([q3, q4, *users.values()])
    session.flush()
    co = CompanyGoal(
        quarter_id=q4.id, title="결제 안정성 강화", description="결제 실패율 0.5% 이하"
    )
    old_co = CompanyGoal(quarter_id=q3.id, title="지난 분기 목표")
    session.add_all([co, old_co])
    session.flush()
    na, ye = users["이나영"], users["이예린"]
    payment = make_goal(session, q4, "결제 모듈 안정화", [na, ye])
    payment.company_goal_id = co.id
    guide = make_goal(session, q4, "온보딩 가이드", [na])
    wiki = make_goal(session, q3, "위키 개편", [na])
    wiki.status, wiki.completed_at = GoalStatus.COMPLETED, datetime(2026, 9, 20)
    # 결제: 나영 4일 + 예린 2일 = 6일(1층), 같은 날 두 항목은 하루
    for d in [1, 2, 3, 4]:
        item(
            session,
            na,
            TODAY - timedelta(days=10 + d),
            f"결제 작업 {d}",
            [(payment, LinkStatus.CONFIRMED, 0.9)],
        )
    item(
        session,
        na,
        TODAY - timedelta(days=11),
        "결제 작업 같은 날",
        [(payment, LinkStatus.CONFIRMED, 0.9)],
    )
    for d in [2, 3]:
        item(
            session,
            ye,
            TODAY - timedelta(days=d),
            f"예린 결제 {d}",
            [(payment, LinkStatus.CONFIRMED, 0.95)],
        )
    # 계획 항목·확인 대기는 작업일이 아니다
    item(
        session, na, TODAY, "내일 결제 배포", [(payment, LinkStatus.CONFIRMED, 0.9)], ItemType.PLAN
    )
    pending = item(
        session,
        na,
        TODAY - timedelta(days=1),
        "결제 안내 문서 작성",
        [(payment, LinkStatus.PENDING, 0.6), (guide, LinkStatus.PENDING, 0.55)],
    )
    item(session, ye, TODAY, "예린 확인 대기", [(payment, LinkStatus.PENDING, 0.6)])
    card = HelpCard(
        user_id=ye.id, title="막힌 일", status=HelpCardStatus.REPORTED, answers={}, asked={},
        last_asked=[], steps=[],
    )  # fmt: skip
    session.add(card)
    session.flush()
    session.add(
        Flower(owner_user_id=na.id, help_card_id=card.id, topic="막힌 일", problem_text="p",
               solution_text="s", created_at=datetime(2026, 11, 30, 10))
    )  # fmt: skip
    session.commit()
    return {"q3": q3, "q4": q4, "users": users, "co": co, "old_co": old_co,
            "payment": payment, "guide": guide, "wiki": wiki, "pending": pending}  # fmt: skip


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


class TestLogin:
    def test_session_cookie_roundtrip(self) -> None:
        value = auth.make_session(7, 2, now=1000)
        assert auth.read_session(value, now=1001) == (7, 2)
        assert auth.read_session(value.replace("7.", "8.", 1), now=1001) is None  # 위조
        assert auth.read_session(value.replace(".2.", ".3.", 1), now=1001) is None  # 버전 위조
        assert auth.read_session(value, now=1000 + settings.session_days * 86400 + 1) is None
        assert auth.read_session("엉망") is None and auth.read_session(None) is None

    def test_dev_login_flow(
        self, client: TestClient, world: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert client.get("/auth/dev-users").status_code == 404  # 꺼져 있으면 없음
        monkeypatch.setattr(settings, "dev_login", True)
        names = [u["name"] for u in client.get("/auth/dev-users").json()]
        assert names == ["이나영", "이예린", "박서연"]
        assert client.get("/api/me").status_code == 401
        na = world["users"]["이나영"]
        res = client.post("/auth/dev-login", json={"user_id": na.id})
        assert res.status_code == 200 and settings.session_cookie in res.cookies
        me = client.get("/api/me").json()  # 쿠키로 로그인
        assert me == {
            "id": na.id, "name": "이나영", "slack_user_id": None, "profile": None,
            "company": None,
            "email": None, "role": "member", "department_id": None, "job_title": None,
            "avatar_url": None, "signed_up": True,
            "journal_count": 4 + 1 + 1 + 1,  # world의 이나영 일지(결제 4, 같은 날, 계획, 확인 대기)
        }  # fmt: skip
        assert client.post("/auth/logout").status_code == 204
        client.cookies.clear()
        assert client.get("/api/me").status_code == 401
        assert client.post("/auth/dev-login", json={"user_id": 999}).status_code == 404

    def test_changes_refresh_slack_home(
        self, client: TestClient, world: dict, session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """마을을 바꾸는 요청이 성공하면 그 사람의 Slack 앱 홈을 다시 게시하도록 예약한다."""
        from app.slack import home_refresh

        scheduled: list[str | None] = []
        monkeypatch.setattr(home_refresh, "schedule", scheduled.append)
        na = world["users"]["이나영"]
        na.slack_user_id = "U_NA"
        session.commit()
        body = {
            "character_id": "mushroom",
            "outfit_id": "sky",
            "land_id": "beach",
            "village_name": "숲",
        }
        client.get("/api/me", headers=h(na))
        assert scheduled == []  # 읽기만 하면 예약하지 않는다
        client.put("/api/me/profile", json=body, headers=h(na))
        assert scheduled == ["U_NA"]

    def test_profile_and_colleagues(self, client: TestClient, world: dict) -> None:
        na = world["users"]["이나영"]
        body = {
            "character_id": "mushroom",
            "outfit_id": "sky",
            "land_id": "beach",
            "village_name": " ",
        }
        me = client.put("/api/me/profile", json=body, headers=h(na)).json()
        assert me["profile"] == {"person_id": "girl1", "character_id": "mushroom",
                                 "outfit_id": "sky", "land_id": "beach",
                                 "village_name": "이나영의 마을"}  # fmt: skip
        # 사람은 모자와 따로 고른다
        me = client.put("/api/me/profile", json={**body, "person_id": "boy2"}, headers=h(na)).json()
        assert (me["profile"]["person_id"], me["profile"]["character_id"]) == ("boy2", "mushroom")
        assert client.get("/api/me", headers=h(na)).json()["profile"]["land_id"] == "beach"
        assert [u["name"] for u in client.get("/api/users", headers=h(na)).json()] == [
            "이예린",
            "박서연",
        ]


class TestVillage:
    def test_village(self, client: TestClient, world: dict) -> None:
        v = client.get("/api/village", headers=h(world["users"]["이나영"])).json()
        assert v["quarter"]["label"] == "2026 Q4" and v["quarter"]["is_current"]
        assert v["today"] == "2026-12-07"
        goals = {g["title"]: g for g in v["goals"]}
        assert set(goals) == {"결제 모듈 안정화", "온보딩 가이드"}
        p = goals["결제 모듈 안정화"]
        assert (p["work_days"], p["floors"], p["next_floor_in"], p["stage"]) == (
            6,
            1,
            4,
            "building",
        )
        assert {m["name"]: m["work_days"] for m in p["members"]} == {"이나영": 4, "이예린": 2}
        assert p["is_shared"] and p["company_goal_title"] == "결제 안정성 강화"
        assert p["last_work_date"] == "2026-12-05" and p["crane_active"]
        g = goals["온보딩 가이드"]
        assert (g["work_days"], g["stage"], g["crane_active"], g["last_work_date"]) == (
            0,
            "lot",
            False,
            None,
        )
        assert v["rings"] == [{"quarter_id": world["q3"].id, "label": "2026 Q3",
                               "goal_count": 1, "completed_count": 1}]  # fmt: skip
        assert [f["topic"] for f in v["flowers"]] == ["막힌 일"]
        # 확인 필요 1건(후보가 둘이어도 항목 하나) + 읽지 않은 꽃 알림 1건
        assert v["mailbox_count"] == 2

    def test_slack_village_snapshot(self, client: TestClient, world: dict) -> None:
        """Slack 홈 탭 그림용. 로그인 대신 서명한 token, 그림에 안 쓰는 꽃 내용은 비운다."""
        from app.slack.village_image import make_token

        na = world["users"]["이나영"]
        res = client.get("/api/slack/village-snapshot", params={"token": make_token(na.id)})
        assert res.status_code == 200
        body = res.json()
        assert {g["title"] for g in body["village"]["goals"]} == {
            "결제 모듈 안정화",
            "온보딩 가이드",
        }
        assert [(f["topic"], f["problem"], f["solution"]) for f in body["village"]["flowers"]] == [
            ("", "", "")
        ]
        assert body["profile"]["user_id"] == na.id
        assert body["profile"]["village_name"] == "이나영의 마을"
        forged = make_token(na.id).replace(f"{na.id}.", f"{na.id + 1}.", 1)
        for token in (forged, "엉망", f"{na.id}."):
            res = client.get("/api/slack/village-snapshot", params={"token": token})
            assert res.status_code == 404

    def test_album(self, client: TestClient, world: dict) -> None:
        a = client.get(
            f"/api/quarters/{world['q3'].id}/album", headers=h(world["users"]["이나영"])
        ).json()
        assert not a["quarter"]["is_current"]
        [goal] = a["goals"]
        assert (goal["title"], goal["stage"], goal["completed_at"]) == (
            "위키 개편",
            "completed",
            "2026-09-20",
        )
        assert a["flowers"] == []

    def test_goal_detail_shows_only_my_logs(self, client: TestClient, world: dict) -> None:
        pid = world["payment"].id
        d = client.get(f"/api/goals/{pid}", headers=h(world["users"]["이나영"])).json()
        texts = [link["text"] for link in d["my_links"]]
        assert texts[0] == "결제 작업 1" and len(texts) == 5  # 확정된 '수행'만, 최근 것 먼저
        assert not any("예린" in t for t in texts) and "내일 결제 배포" not in texts
        # 층 완성일에는 누가 일했는지가 없다
        assert all(set(f) == {"floor", "date"} for f in d["floor_completed_on"])
        assert (
            client.get(f"/api/goals/{pid}", headers=h(world["users"]["박서연"])).status_code == 404
        )

    def test_create_and_complete_goal(
        self, client: TestClient, session: Session, world: dict
    ) -> None:
        na, ye = world["users"]["이나영"], world["users"]["이예린"]
        body = {
            "company_goal_id": world["co"].id,
            "title": " 결제  대시보드 ",
            "done_criteria": "실패율 차트 공개",
            "member_ids": [ye.id, ye.id, na.id],
        }
        other = Company(name="남의 회사")
        session.add(other)
        session.flush()
        stranger = member("다른 회사 사람", company_id=other.id)
        session.add(stranger)
        session.commit()
        outside = body | {"member_ids": [stranger.id]}
        assert client.post("/api/goals", json=outside, headers=h(na)).status_code == 400
        res = client.post("/api/goals", json=body, headers=h(na))
        assert res.status_code == 201
        g = res.json()
        assert (g["title"], g["is_shared"], g["stage"]) == ("결제 대시보드", True, "lot")
        assert [m["name"] for m in g["members"]] == ["이나영", "이예린"]
        goal = session.get(Goal, g["id"])
        assert goal.kpi_links  # 이번 분기 KPI에 기여 대상으로 연결된다

        bad = {**body, "company_goal_id": world["old_co"].id}  # 지난 분기 회사 목표
        assert client.post("/api/goals", json=bad, headers=h(na)).status_code == 400
        assert (
            client.post("/api/goals", json={**body, "member_ids": [999]}, headers=h(na)).status_code
            == 400
        )

        done = client.post(f"/api/goals/{g['id']}/complete", headers=h(ye)).json()
        assert done["stage"] == "completed" and done["completed_at"] == date.today().isoformat()
        assert (
            client.post(
                f"/api/goals/{g['id']}/complete", headers=h(world["users"]["박서연"])
            ).status_code
            == 404
        )

    def test_update_goal(self, client: TestClient, world: dict) -> None:
        na, ye, se = (world["users"][n] for n in ("이나영", "이예린", "박서연"))
        url = f"/api/goals/{world['payment'].id}"
        # 참여자가 아니면 고칠 수 없다
        assert client.patch(url, json={"title": "남의 목표"}, headers=h(se)).status_code == 404
        res = client.patch(
            url,
            json={"title": " 결제  안정화 2차 ", "done_criteria": "환불 중복 0건"},
            headers=h(ye),
        )
        assert res.status_code == 200
        g = res.json()
        assert (g["title"], g["done_criteria"]) == ("결제 안정화 2차", "환불 중복 0건")
        old_co = {"company_goal_id": world["old_co"].id}  # 지난 분기 회사 목표
        assert client.patch(url, json=old_co, headers=h(na)).status_code == 400
        # 동료 추가는 되고, 일지 연결이 없는 동료는 다시 뺄 수 있다
        added = client.patch(url, json={"member_ids": [ye.id, se.id]}, headers=h(na)).json()
        assert [m["name"] for m in added["members"]] == ["이나영", "이예린", "박서연"]
        back = client.patch(url, json={"member_ids": [ye.id]}, headers=h(na)).json()
        assert [m["name"] for m in back["members"]] == ["이나영", "이예린"]
        # 일지가 연결된 동료(예린)는 뺄 수 없다
        assert client.patch(url, json={"member_ids": []}, headers=h(na)).status_code == 409
        # 지난 분기 목표(나이테)는 고칠 수 없다
        wiki = f"/api/goals/{world['wiki'].id}"
        assert client.patch(wiki, json={"title": "위키"}, headers=h(na)).status_code == 409

    def test_delete_goal(self, client: TestClient, session: Session, world: dict) -> None:
        na, ye = world["users"]["이나영"], world["users"]["이예린"]
        pid = world["payment"].id
        card = session.scalars(select(HelpCard)).one()
        card.goal_id = pid
        session.add(GoalAlias(user_id=na.id, goal_id=pid, key="결제", text="결제"))
        session.commit()
        items = len(session.scalars(select(JournalItem)).all())
        # 만든 사람(나영)만 지울 수 있다
        assert client.delete(f"/api/goals/{pid}", headers=h(ye)).status_code == 403
        assert client.delete(f"/api/goals/{pid}", headers=h(na)).status_code == 204
        assert client.get(f"/api/goals/{pid}", headers=h(na)).status_code == 404
        session.expire_all()
        assert session.get(Goal, pid) is None
        assert not session.scalars(select(GoalLink).where(GoalLink.goal_id == pid)).all()
        assert not session.scalars(select(GoalAlias).where(GoalAlias.goal_id == pid)).all()
        assert len(session.scalars(select(JournalItem)).all()) == items  # 일지는 남는다
        assert session.get(HelpCard, card.id).goal_id is None
        wiki = f"/api/goals/{world['wiki'].id}"
        assert client.delete(wiki, headers=h(na)).status_code == 409

    def test_company_goals(self, client: TestClient, world: dict) -> None:
        me = h(world["users"]["박서연"])
        [c] = client.get("/api/company-goals?quarter=current", headers=me).json()
        assert c == {
            "id": world["co"].id,
            "quarter_id": world["q4"].id,
            "title": "결제 안정성 강화",
            "kpi": "결제 실패율 0.5% 이하",
            "source": "manual",
        }
        [s] = client.get("/api/company-goals/summary?quarter=current", headers=me).json()
        assert (s["goal_count"], s["completed_count"], s["work_days_total"]) == (1, 0, 6)


class TestMailbox:
    def test_pending_links_grouped_by_item(self, client: TestClient, world: dict) -> None:
        [p] = client.get("/api/mailbox/pending-links", headers=h(world["users"]["이나영"])).json()
        assert p["item_id"] == world["pending"].id and p["text"] == "결제 안내 문서 작성"
        assert [c["title"] for c in p["candidates"]] == ["결제 모듈 안정화", "온보딩 가이드"]

    def test_slack_permalink(
        self,
        client: TestClient,
        session: Session,
        world: dict,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """워크스페이스 주소와 실제 채널·ts가 있으면 Slack 원문 링크를 준다."""
        monkeypatch.setattr(settings, "slack_workspace_url", "https://team.slack.com")
        journal = world["pending"].journal
        journal.slack_channel_id, journal.slack_ts = "C0123ABCD", "1733900000.123456"
        session.commit()
        [p] = client.get("/api/mailbox/pending-links", headers=h(world["users"]["이나영"])).json()
        assert p["slack_permalink"] == "https://team.slack.com/archives/C0123ABCD/p1733900000123456"

    def test_resolve_to_goal(self, client: TestClient, session: Session, world: dict) -> None:
        na = world["users"]["이나영"]
        [p] = client.get("/api/mailbox/pending-links", headers=h(na)).json()
        res = client.post(f"/api/goal-links/{p['link_id']}/resolve",
                          json={"goal_id": world["guide"].id}, headers=h(na))  # fmt: skip
        assert res.status_code == 204
        links = {link.goal_id: link for link in session.scalars(
            select(GoalLink).where(GoalLink.journal_item_id == world["pending"].id))}  # fmt: skip
        for link in links.values():
            session.refresh(link)
        assert links[world["guide"].id].status == LinkStatus.CONFIRMED
        assert links[world["guide"].id].source == LinkSource.USER
        assert links[world["payment"].id].status == LinkStatus.REJECTED
        assert client.get("/api/mailbox/pending-links", headers=h(na)).json() == []
        # 확정되면 작업일에 들어간다
        v = client.get("/api/village", headers=h(na)).json()
        assert {g["title"]: g["work_days"] for g in v["goals"]}["온보딩 가이드"] == 1

    def test_resolve_learns_parent_alias_and_siblings(
        self, client: TestClient, session: Session, world: dict
    ) -> None:
        """상위 이름이 있는 업무를 고르면 같은 일지의 같은 상위 업무도 정하고 별칭을 배운다."""
        na, pending = world["users"]["이나영"], world["pending"]
        pending.parent_text = "가이드"
        sibling = JournalItem(
            seq=1, text="결제 안내 문서 작성", start_offset=0, end_offset=3,
            item_type=ItemType.DONE, parent_text="가이드",
        )  # fmt: skip
        sibling.links.append(
            GoalLink(goal_id=world["payment"].id, status=LinkStatus.PENDING,
                     source=LinkSource.AI, confidence=0.6)
        )  # fmt: skip
        pending.journal.items.append(sibling)
        session.commit()

        rows = client.get("/api/mailbox/pending-links", headers=h(na)).json()
        assert [r["parent_text"] for r in rows] == ["가이드", "가이드"]
        res = client.post(f"/api/goal-links/{rows[0]['link_id']}/resolve",
                          json={"goal_id": world["guide"].id}, headers=h(na))  # fmt: skip
        assert res.status_code == 204
        assert client.get("/api/mailbox/pending-links", headers=h(na)).json() == []
        session.expire_all()
        confirmed = [k.goal_id for k in sibling.links if k.status == LinkStatus.CONFIRMED]
        assert confirmed == [world["guide"].id]
        alias = session.scalar(select(GoalAlias).where(GoalAlias.user_id == na.id))
        assert (alias.key, alias.text, alias.goal_id) == ("가이드", "가이드", world["guide"].id)

    def test_resolve_out_of_goal_and_other_goal(
        self, client: TestClient, session: Session, world: dict
    ) -> None:
        na, ye = world["users"]["이나영"], world["users"]["이예린"]
        [p] = client.get("/api/mailbox/pending-links", headers=h(na)).json()
        # 남의 연결은 못 고친다, 내 목표가 아닌 곳으로는 못 보낸다
        assert (
            client.post(
                f"/api/goal-links/{p['link_id']}/resolve", json={"goal_id": None}, headers=h(ye)
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/goal-links/{p['link_id']}/resolve",
                json={"goal_id": world["wiki"].id + 99},
                headers=h(na),
            ).status_code
            == 400
        )
        assert (
            client.post(
                f"/api/goal-links/{p['link_id']}/resolve", json={"goal_id": None}, headers=h(na)
            ).status_code
            == 204
        )
        statuses = set(
            session.scalars(
                select(GoalLink.status).where(GoalLink.journal_item_id == world["pending"].id)
            )
        )
        assert statuses == {LinkStatus.REJECTED}  # 목표 밖 업무


class TestMailboxNews:
    def test_news_lists_reports_and_flowers(
        self, client: TestClient, session: Session, world: dict
    ) -> None:
        na, ye = world["users"]["이나영"], world["users"]["이예린"]
        session.add_all(
            [
                MailboxItem(user_id=na.id, kind=ReportKind.WEEKLY, period_start=date(2026, 11, 30),
                            period_end=date(2026, 12, 6), title="11/30–12/6 주간 리포트",
                            filename="w.pdf", pdf=b"%PDF", created_at=datetime(2026, 12, 7, 9)),
                MailboxItem(user_id=na.id, kind=ReportKind.QUARTER, period_start=date(2026, 7, 1),
                            period_end=date(2026, 9, 30), title="2026 Q3 평가 근거",
                            filename="q.pdf", pdf=b"%PDF", created_at=datetime(2026, 10, 1, 9),
                            read_at=datetime(2026, 10, 2)),
                MailboxItem(user_id=ye.id, kind=ReportKind.WEEKLY, period_start=date(2026, 11, 30),
                            period_end=date(2026, 12, 6), title="예린 주간", filename="y.pdf",
                            pdf=b"%PDF", created_at=datetime(2026, 12, 7, 9)),
            ]
        )  # fmt: skip
        session.commit()
        news = client.get("/api/mailbox/news", headers=h(na)).json()
        assert [(n["kind"], n["title"], n["read"]) for n in news] == [
            ("weekly", "주간 리포트가 도착했어요", False),
            ("flower", "정원에 꽃이 피었어요", False),
            ("quarter", "분기 평가 근거 패키지가 도착했어요", True),
        ]  # 최근 것부터, 남의 리포트는 없다
        assert "막힌 일" in news[1]["body"] and news[1]["flower_id"]
        assert news[0]["report_id"] and news[0]["period_end"] == "2026-12-06"
        # 우체통 숫자 = 확인 필요 1 + 안 읽은 소식 2
        assert client.get("/api/village", headers=h(na)).json()["mailbox_count"] == 3

    def test_read_flower_and_read_all(
        self, client: TestClient, session: Session, world: dict
    ) -> None:
        na, ye = world["users"]["이나영"], world["users"]["이예린"]
        [flower] = client.get("/api/mailbox/news", headers=h(na)).json()
        url = f"/api/mailbox/flowers/{flower['flower_id']}/read"
        assert client.post(url, headers=h(ye)).status_code == 404  # 남의 꽃
        assert client.post(url, headers=h(na)).status_code == 204
        assert client.get("/api/mailbox/news", headers=h(na)).json()[0]["read"]
        assert client.get("/api/village", headers=h(na)).json()["mailbox_count"] == 1
        session.add(
            MailboxItem(user_id=na.id, kind=ReportKind.HALF, period_start=date(2026, 7, 1),
                        period_end=date(2026, 12, 31), title="반기", filename="h.pdf",
                        pdf=b"%PDF")
        )  # fmt: skip
        session.commit()
        assert client.get("/api/village", headers=h(na)).json()["mailbox_count"] == 2
        assert client.post("/api/mailbox/news/read-all", headers=h(na)).status_code == 204
        news = client.get("/api/mailbox/news", headers=h(na)).json()
        assert all(n["read"] for n in news) and len(news) == 2
        # 확인 필요 항목은 답해야 사라진다
        assert client.get("/api/village", headers=h(na)).json()["mailbox_count"] == 1
