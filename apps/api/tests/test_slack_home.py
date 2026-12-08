from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import MailboxItem, ReportKind, User
from app.slack import home
from app.slack.ingest import SlackProfile
from tests.report_helpers import WEEK_END, WEEK_START, build_world, done, write


class FakeClient:
    def __init__(self) -> None:
        self.published: list[dict] = []

    def views_publish(self, **kwargs) -> None:
        self.published.append(kwargs)


def texts(view: dict) -> list[str]:
    return [b["text"]["text"] for b in view["blocks"] if b["type"] in {"header", "section"}]


def test_home_shows_only_owners_city_and_mailbox(session: Session, monkeypatch) -> None:
    world = build_world(session)
    me, mate = world["me"], world["mate"]
    write(session, me, WEEK_START, done("가이드 작성", world["guide"]))
    session.add(
        MailboxItem(
            user_id=me.id,
            kind=ReportKind.WEEKLY,
            period_start=WEEK_START,
            period_end=WEEK_END,
            title="주간 리포트",
            filename="report.pdf",
            pdf=b"%PDF",
            pending_link_count=0,
            llm_used=False,
            created_at=datetime(2026, 12, 7, 9),
            slack_attempts=0,
        )
    )
    session.commit()
    monkeypatch.setattr(home, "local_now", lambda: datetime(2026, 12, 7, 12))
    monkeypatch.setattr(home.settings, "ringlog_web_url", "")

    mine = home.home_view(session, me.id, me.name)
    colleague = home.home_view(session, mate.id, mate.name)
    assert any("온보딩 가이드 · 0층 · 작업일 1일" in t for t in texts(mine))
    assert any("저장된 리포트 1건 (안 읽음 1건)" in t for t in texts(mine))
    assert not any("온보딩 가이드" in t for t in texts(colleague))
    assert not any("저장된 리포트 1건" in t for t in texts(colleague))
    assert not any(b["type"] == "actions" for b in mine["blocks"])
    # 내 목표 이름을 묶음 제목으로 넣은 업무일지 양식
    template = next(t for t in texts(mine) if t.startswith("```"))
    assert "- 오늘 한 일\n  1. 온보딩 가이드\n     - " in template
    assert "[문제]" in template and "- 내일 계획" in template


def test_opening_home_links_existing_user_and_adds_web_links(engine, monkeypatch) -> None:
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        session.add(User(name="이나영", email="nayoung@example.com"))  # 이메일로 잇는다
        session.commit()
    monkeypatch.setattr(home, "local_now", lambda: datetime(2026, 12, 7, 12))
    monkeypatch.setattr(home.settings, "ringlog_web_url", "https://ringlog.example/")
    client = FakeClient()
    home.publish_home(
        "U_NAYOUNG",
        client,
        lambda _: SlackProfile(name="이나영", email="nayoung@example.com"),
        factory,
    )

    with factory() as session:
        users = list(session.scalars(select(User)))
    assert len(users) == 1 and users[0].slack_user_id == "U_NAYOUNG"
    assert client.published[0]["user_id"] == "U_NAYOUNG"
    buttons = client.published[0]["view"]["blocks"][-1]["elements"]
    assert [b["url"] for b in buttons] == [
        "https://ringlog.example/",
        "https://ringlog.example/mailbox",
    ]


def test_journal_template_lists_goals_in_order() -> None:
    from types import SimpleNamespace

    goals = [SimpleNamespace(title="AI 면접 프로젝트"), SimpleNamespace(title="GA Insight")]
    text = home.journal_template(goals)  # type: ignore[arg-type]
    assert text.startswith("- 오늘 한 일\n  1. AI 면접 프로젝트\n     - \n  2. GA Insight\n")
