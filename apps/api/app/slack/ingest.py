"""Slack 메시지 → journals 저장. Slack SDK에 의존하지 않아 테스트하기 쉽다."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Journal, User

# 일지로 받는 메시지 subtype. None은 일반 메시지, file_share는 파일을 붙인 메시지.
_JOURNAL_SUBTYPES = {None, "file_share", "thread_broadcast"}


@dataclass(frozen=True)
class SlackProfile:
    name: str
    email: str | None = None


ProfileFetcher = Callable[[str], SlackProfile]


def work_date_of(ts: str, tz: str = settings.timezone) -> date:
    """Slack ts(유닉스 초)를 회사 시간대 날짜로 바꾼다."""
    return datetime.fromtimestamp(float(ts), tz=UTC).astimezone(ZoneInfo(tz)).date()


def is_journal_message(event: dict[str, Any], channel_id: str) -> bool:
    """새 일지로 저장할 메시지인지 판단한다."""
    if event.get("channel") != channel_id:
        return False
    if event.get("bot_id") or event.get("subtype") not in _JOURNAL_SUBTYPES:
        return False  # 봇, 채널 참여 알림 등
    # 스레드 답글은 일지 본문이 아니라 대화로 보고 제외한다. (채널에도 보내기는 포함)
    thread_ts = event.get("thread_ts")
    if thread_ts and thread_ts != event.get("ts") and event.get("subtype") != "thread_broadcast":
        return False
    return bool(event.get("user")) and bool((event.get("text") or "").strip())


def _find_unlinked(session: Session, profile: SlackProfile, company_id: int | None) -> User | None:
    """Slack과 아직 연결되지 않은 기존 사용자(이메일 가입, 시드, 미리 등록한 사원)를 찾는다.

    Slack 프로필 이메일과 같은 이메일의 사용자만 잇는다. 이름으로는 잇지 않는다.
    동명이인이면 다른 사람의 일지와 계정이 섞이기 때문이다.
    예외: 로컬 시연(SLACK_LINK_BY_NAME=true)에서는 이메일이 없는 시드 사용자를 이름으로 잇는다.
    워크스페이스(회사)를 알면 그 회사 사용자(또는 회사가 아직 없는 사용자)만 본다.
    """
    unlinked = select(User).where(User.slack_user_id.is_(None))
    if company_id is not None:
        unlinked = unlinked.where(or_(User.company_id == company_id, User.company_id.is_(None)))
    if profile.email:
        return session.scalar(
            unlinked.where(func.lower(User.email) == profile.email.strip().lower())
        )
    if not settings.slack_link_by_name:
        return None
    same_name = session.scalars(
        unlinked.where(
            User.name == profile.name,
            User.email.is_(None),
            User.password_hash.is_(None),
        )
    ).all()
    return same_name[0] if len(same_name) == 1 else None


def get_or_create_user(
    session: Session, slack_user_id: str, fetch: ProfileFetcher, company_id: int | None = None
) -> User:
    """Slack 사용자의 users 행. company_id는 메시지가 온 워크스페이스의 회사."""
    user = session.scalar(select(User).where(User.slack_user_id == slack_user_id))
    if user:
        if user.company_id is None and company_id is not None:
            user.company_id = company_id
            session.flush()
        return user
    profile = fetch(slack_user_id)
    user = _find_unlinked(session, profile, company_id)
    if user:
        user.slack_user_id = slack_user_id
        user.email = user.email or profile.email
        user.company_id = user.company_id or company_id
        session.flush()
        return user
    email = profile.email
    if email and session.scalar(select(User.id).where(User.email == email)):
        email = None  # 이미 다른 Slack 계정에 쓰인 이메일이면 비워 둔다.
    user = User(name=profile.name, email=email, slack_user_id=slack_user_id, company_id=company_id)
    session.add(user)
    session.flush()
    return user


def _find(session: Session, channel_id: str, ts: str) -> Journal | None:
    return session.scalar(
        select(Journal).where(Journal.slack_channel_id == channel_id, Journal.slack_ts == ts)
    )


def save_message(
    session: Session,
    event: dict[str, Any],
    fetch: ProfileFetcher,
    company_id: int | None = None,
) -> Journal | None:
    """새 메시지를 일지로 저장한다. 이미 저장된 메시지면 None."""
    channel_id, ts = event["channel"], event["ts"]
    if _find(session, channel_id, ts):
        return None
    user = get_or_create_user(session, event["user"], fetch, company_id)
    journal = Journal(
        user_id=user.id,
        slack_channel_id=channel_id,
        slack_ts=ts,
        raw_text=event["text"],
        work_date=work_date_of(ts),
    )
    session.add(journal)
    session.commit()
    return journal


def update_message(session: Session, channel_id: str, ts: str, text: str) -> Journal | None:
    """수정된 메시지를 반영한다. 분리·연결 결과는 지워서 다시 처리하게 한다."""
    journal = _find(session, channel_id, ts)
    if journal is None or journal.raw_text == text:
        return None
    journal.raw_text = text
    journal.items.clear()  # cascade로 goal_links까지 삭제
    journal.processed_at = None
    session.commit()
    return journal


def delete_message(session: Session, channel_id: str, ts: str) -> bool:
    journal = _find(session, channel_id, ts)
    if journal is None:
        return False
    session.delete(journal)
    session.commit()
    return True
