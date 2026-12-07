"""Slack Socket Mode 봇. 업무일지 채널 메시지를 받아 journals에 저장한다.

uv run python -m app.slack            # 실시간 수집
uv run python -m app.slack backfill   # 채널 과거 메시지 가져오기 (분류는 app.services.linker로)
"""

import logging
from collections.abc import Callable
from typing import Any

from slack_bolt import App
from slack_sdk import WebClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import Journal
from app.services.embeddings import Embedder, EmbedError, OllamaEmbedder, index_missing
from app.services.linker import process_journal
from app.services.llm import LLM, LLMError, OllamaLLM
from app.slack.home import publish_home
from app.slack.ingest import (
    SlackProfile,
    delete_message,
    is_journal_message,
    save_message,
    update_message,
)

logger = logging.getLogger("ringlog.slack")

# 저장한 일지를 받아 항목 분류·목표 연결을 한다.
Linker = Callable[[Session, Journal], None]


def make_linker(llm: LLM, embedder: Embedder | None = None) -> Linker:
    def link(session: Session, journal: Journal) -> None:
        try:
            if not process_journal(session, journal, llm):
                return
            logger.info("일지 분류 id=%s 항목 %s개", journal.id, len(journal.items))
        except LLMError as e:
            # 미처리로 남겨 두고 `python -m app.services.linker`로 다시 처리한다.
            session.rollback()
            logger.warning("일지 분류 실패 id=%s: %s", journal.id, e)
            return
        if embedder is None:
            return
        try:  # 새 해결 경험을 막힌 일 도우미가 찾을 수 있게 임베딩한다.
            index_missing(session, embedder)
        except EmbedError as e:
            # 분류 결과는 그대로 두고 `python -m app.services.embeddings`로 다시 만든다.
            session.rollback()
            logger.warning("해결 경험 임베딩 실패 id=%s: %s", journal.id, e)

    return link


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
    link: Linker | None = None,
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
            journal = update_message(session, channel_id, msg["ts"], msg.get("text", ""))
            if journal:
                logger.info("일지 수정 ts=%s", msg["ts"])
                if link:
                    link(session, journal)
                return
            event = msg  # 저장된 적 없는 메시지가 수정되면 새 일지로 본다.
        if is_journal_message(event, channel_id):
            journal = save_message(session, event, profile_fetcher(client))
            if journal:
                logger.info("일지 저장 id=%s user=%s", journal.id, journal.user_id)
                if link:
                    link(session, journal)


def create_app() -> App:
    app = App(token=settings.slack_bot_token.get_secret_value())
    link = make_linker(OllamaLLM(), OllamaEmbedder())

    # Bolt는 이벤트를 먼저 ack하고 리스너를 실행하므로 LLM 호출이 길어도 재전송되지 않는다.
    @app.event("message")
    def on_message(event: dict[str, Any], client: WebClient) -> None:
        handle_event(event, client, link=link)

    @app.event("app_home_opened")
    def on_home_opened(event: dict[str, Any], client: WebClient) -> None:
        if event.get("tab") == "home" and event.get("user"):
            publish_home(event["user"], client, profile_fetcher(client))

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
