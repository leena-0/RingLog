"""Slack Socket Mode 봇. 업무일지 채널 메시지를 받아 journals에 저장한다.

uv run python -m app.slack            # 실시간 수집
uv run python -m app.slack backfill   # 채널 과거 메시지 가져오기
"""

import logging
from collections.abc import Callable
from typing import Any

from slack_bolt import App
from slack_sdk import WebClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.slack.ingest import (
    SlackProfile,
    delete_message,
    is_journal_message,
    save_message,
    update_message,
)

logger = logging.getLogger("ringlog.slack")


def profile_fetcher(client: WebClient):
    def fetch(slack_user_id: str) -> SlackProfile:
        user = client.users_info(user=slack_user_id)["user"]
        profile = user.get("profile", {})
        name = profile.get("display_name") or user.get("real_name") or user.get("name")
        return SlackProfile(name=name or slack_user_id, email=profile.get("email"))

    return fetch


def handle_event(
    event: dict[str, Any],
    client: WebClient,
    session_factory: Callable[[], Session] = SessionLocal,
) -> None:
    channel_id = settings.slack_journal_channel_id
    if event.get("channel") != channel_id:
        return
    subtype = event.get("subtype")
    with session_factory() as session:
        if subtype == "message_deleted":
            if delete_message(session, channel_id, event["deleted_ts"]):
                logger.info("일지 삭제 ts=%s", event["deleted_ts"])
            return
        if subtype == "message_changed":
            msg = {**event["message"], "channel": channel_id}
            if update_message(session, channel_id, msg["ts"], msg.get("text", "")):
                logger.info("일지 수정 ts=%s", msg["ts"])
                return
            event = msg  # 저장된 적 없는 메시지가 수정되면 새 일지로 본다.
        if is_journal_message(event, channel_id):
            journal = save_message(session, event, profile_fetcher(client))
            if journal:
                logger.info("일지 저장 id=%s user=%s", journal.id, journal.user_id)


def create_app() -> App:
    app = App(token=settings.slack_bot_token)

    @app.event("message")
    def on_message(event: dict[str, Any], client: WebClient) -> None:
        handle_event(event, client)

    return app


def backfill(client: WebClient, oldest: str | None = None) -> int:
    """채널 기록을 처음부터 읽어 저장한다. 이미 저장된 메시지는 건너뛴다."""
    channel_id = settings.slack_journal_channel_id
    fetch = profile_fetcher(client)
    saved, cursor = 0, None
    with SessionLocal() as session:
        while True:
            res = client.conversations_history(
                channel=channel_id, cursor=cursor, limit=200, oldest=oldest or "0"
            )
            for msg in res["messages"]:
                event = {**msg, "channel": channel_id}
                if is_journal_message(event, channel_id) and save_message(session, event, fetch):
                    saved += 1
            cursor = (res.get("response_metadata") or {}).get("next_cursor")
            if not cursor:
                return saved
