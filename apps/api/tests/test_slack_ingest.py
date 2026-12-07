from datetime import date

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models import ItemType, Journal, JournalItem, User
from app.slack.bot import handle_event
from app.slack.ingest import (
    SlackProfile,
    delete_message,
    is_journal_message,
    save_message,
    update_message,
    work_date_of,
)

CH = "C_JOURNAL"
# 2026-12-04 18:00 KST
TS = "1796374800.000100"


def msg(**kw) -> dict:
    return {
        "type": "message",
        "channel": CH,
        "user": "U1",
        "text": "- 결제 버그 수정",
        "ts": TS,
    } | kw


class FakeClient:
    def __init__(self) -> None:
        self.calls = 0

    def users_info(self, user: str) -> dict:
        self.calls += 1
        return {"user": {"real_name": "이나영", "profile": {"email": "nayoung@test.dev"}}}


def fetch(_: str) -> SlackProfile:
    return SlackProfile(name="이나영", email="nayoung@test.dev")


@pytest.mark.parametrize(
    ("ts", "expected"),
    [
        ("1796374800", date(2026, 12, 4)),  # 12/4 18:00 KST
        ("1796398200", date(2026, 12, 5)),  # 12/5 00:30 KST (UTC로는 12/4)
    ],
)
def test_work_date_uses_company_timezone(ts: str, expected: date) -> None:
    assert work_date_of(ts) == expected


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (msg(), True),
        (msg(subtype="file_share"), True),
        (msg(channel="C_OTHER"), False),
        (msg(bot_id="B1"), False),
        (msg(subtype="channel_join"), False),
        (msg(text="   "), False),
        (msg(thread_ts="1796374000.000000"), False),  # 스레드 답글
        (msg(thread_ts=TS), True),  # 스레드 부모 메시지
        (msg(thread_ts="1796374000.000000", subtype="thread_broadcast"), True),
    ],
)
def test_is_journal_message(event: dict, expected: bool) -> None:
    assert is_journal_message(event, CH) is expected


def test_save_creates_user_once_and_ignores_duplicates(session: Session) -> None:
    first = save_message(session, msg(), fetch)
    assert first is not None and first.work_date == date(2026, 12, 4)
    assert save_message(session, msg(), fetch) is None  # 같은 메시지
    save_message(session, msg(ts="1796461200.000100"), fetch)  # 다음 날
    assert session.scalar(select(func.count(User.id))) == 1
    assert session.scalar(select(func.count(Journal.id))) == 2


def test_update_resets_items(session: Session) -> None:
    journal = save_message(session, msg(), fetch)
    journal.items.append(
        JournalItem(seq=0, text="결제", start_offset=2, end_offset=4, item_type=ItemType.DONE)
    )
    session.commit()

    assert update_message(session, CH, TS, msg()["text"]) is None  # 내용이 같으면 무시
    updated = update_message(session, CH, TS, "- 결제 버그 수정\n- 테스트 추가")
    assert updated is not None and updated.raw_text.endswith("테스트 추가")
    assert session.scalar(select(func.count(JournalItem.id))) == 0  # 다시 분리 대상


def test_delete(session: Session) -> None:
    save_message(session, msg(), fetch)
    assert delete_message(session, CH, TS)
    assert not delete_message(session, CH, TS)


class TestHandleEvent:
    @pytest.fixture(autouse=True)
    def _setup(self, engine, monkeypatch) -> None:
        monkeypatch.setattr("app.core.config.settings.slack_journal_channel_id", CH)
        self.factory = sessionmaker(bind=engine, expire_on_commit=False)
        self.client = FakeClient()

    def journals(self) -> list[Journal]:
        with self.factory() as s:
            return list(s.scalars(select(Journal)))

    def test_new_edit_delete(self) -> None:
        handle_event(msg(), self.client, self.factory)
        handle_event(msg(), self.client, self.factory)  # Slack 재전송
        assert len(self.journals()) == 1
        assert self.client.calls == 1

        edited = msg(text="- 결제 버그 수정 완료")
        handle_event(
            {"type": "message", "subtype": "message_changed", "channel": CH, "message": edited},
            self.client,
            self.factory,
        )
        assert self.journals()[0].raw_text == "- 결제 버그 수정 완료"

        handle_event(
            {"type": "message", "subtype": "message_deleted", "channel": CH, "deleted_ts": TS},
            self.client,
            self.factory,
        )
        assert self.journals() == []

    def test_other_channel_ignored(self) -> None:
        handle_event(msg(channel="C_OTHER"), self.client, self.factory)
        assert self.journals() == []


def test_name_alone_never_links(session: Session) -> None:
    """동명이인의 일지가 섞이지 않게, 이메일이 다르거나 없으면 이름으로 잇지 않는다."""
    seeded = User(name="이나영")
    session.add(seeded)
    session.commit()
    journal = save_message(session, msg(), fetch)  # Slack 이메일 nayoung@test.dev
    assert journal.user_id != seeded.id and seeded.slack_user_id is None
    no_email = lambda _uid: SlackProfile(name="이나영")  # noqa: E731
    journal = save_message(session, msg(ts="2.0", user="U2"), no_email)
    assert journal.user_id != seeded.id
    assert session.scalar(select(func.count(User.id))) == 3


def test_demo_links_seeded_user_by_name(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """로컬 시연(SLACK_LINK_BY_NAME=true)에서만 이름으로 시드 사용자에 잇는다.

    그때도 Slack 이메일이 없을 때만이다.
    """
    monkeypatch.setattr(settings, "slack_link_by_name", True)
    seeded = User(name="이나영")
    session.add(seeded)
    session.commit()
    journal = save_message(session, msg(), lambda _uid: SlackProfile(name="이나영"))
    assert journal.user_id == seeded.id and seeded.slack_user_id == "U1"
    # 이메일이 있으면 시연 모드여도 이메일로만 찾는다
    session.add(User(name="박서연"))
    session.commit()
    with_email = lambda _uid: SlackProfile(name="박서연", email="s@x.dev")  # noqa: E731
    save_message(session, msg(ts="2.0", user="U2"), with_email)
    assert session.scalar(select(func.count(User.id))) == 3  # 시드 박서연에 잇지 않고 새로 만듦


def test_links_by_email_before_name(session: Session) -> None:
    other = User(name="이나영")
    by_email = User(name="Nayoung Lee", email="nayoung@test.dev")
    session.add_all([other, by_email])
    session.commit()
    assert save_message(session, msg(), fetch).user_id == by_email.id


def test_ambiguous_name_creates_new_user(session: Session) -> None:
    session.add_all([User(name="이나영"), User(name="이나영")])
    session.commit()
    save_message(session, msg(), fetch)
    assert session.scalar(select(func.count(User.id))) == 3
