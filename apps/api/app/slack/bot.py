"""Slack 봇. 업무일지 채널 메시지를 받아 journals에 저장한다.

이벤트는 HTTP로 받는다: Slack → POST <API_BASE_URL>/slack/events (app/routers/slack_events.py)
API 서버가 곧 봇이라 따로 띄울 프로세스가 없다.

uv run python -m app.slack backfill   # 채널 과거 메시지 가져오기 (분류는 app.services.linker로)

봇 하나가 설치된 모든 워크스페이스의 이벤트를 받는다. 이벤트의 team_id로 그 워크스페이스
봇 토큰(authorize)과 회사·업무일지 채널을 찾는다. (app/slack/workspaces.py)
"""

import logging
import re
from collections.abc import Callable
from typing import Any

from slack_bolt import App
from slack_bolt.authorization import AuthorizeResult
from slack_sdk import WebClient
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import Journal
from app.services.embeddings import Embedder, EmbedError, OllamaEmbedder, index_missing
from app.services.linker import link_llm, process_journal
from app.services.llm import LLM, LLMError
from app.slack import workspaces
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
            if not process_journal(session, journal, llm, embedder=embedder):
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
    team_id: str | None = None,
) -> str | None:
    """team_id: 이벤트가 온 워크스페이스. 그 회사의 업무일지 채널 메시지만 받는다.

    일지를 저장(또는 수정)해 분류까지 돌렸으면 그 일지를 쓴 Slack 사용자 id를 돌려준다.
    부르는 쪽이 그 사람의 앱 홈 마을 그림을 미리 바꿔 둘 수 있게.
    """
    subtype = event.get("subtype")
    with session_factory() as session:
        company_id, channel_id = workspaces.journal_target(session, team_id)
        session.commit()  # 기본 워크스페이스 회사를 처음 만들었으면 저장
        if not channel_id or event.get("channel") != channel_id:
            return None
        if subtype == "message_deleted":
            if delete_message(session, channel_id, event["deleted_ts"]):
                logger.info("일지 삭제 ts=%s", event["deleted_ts"])
            return None
        if subtype == "message_changed":
            msg = {**event["message"], "channel": channel_id}
            journal = update_message(session, channel_id, msg["ts"], msg.get("text", ""))
            if journal:
                logger.info("일지 수정 ts=%s", msg["ts"])
                if link:
                    link(session, journal)
                return msg.get("user")
            event = msg  # 저장된 적 없는 메시지가 수정되면 새 일지로 본다.
        if is_journal_message(event, channel_id):
            journal = save_message(session, event, profile_fetcher(client), company_id)
            if journal:
                logger.info("일지 저장 id=%s user=%s", journal.id, journal.user_id)
                if link:
                    link(session, journal)
                return event.get("user")
    return None


def refresh_home_after_journal(
    slack_user_id: str,
    client: WebClient,
    session_factory: Callable[[], Session],
    team_id: str | None,
) -> None:
    """일지를 반영한 뒤 그 사람의 앱 홈을 다시 게시한다. 실패해도 일지 처리는 그대로 둔다."""
    try:
        with session_factory() as session:
            company_id, _ = workspaces.journal_target(session, team_id)
        publish_home(slack_user_id, client, profile_fetcher(client), session_factory, company_id)
    except Exception:
        logger.warning("일지 반영 후 앱 홈 다시 게시 실패 user=%s", slack_user_id, exc_info=True)


def authorize_from_db(
    session_factory: Callable[[], Session] = SessionLocal,
    auth_test: Callable[[str], Any] = lambda token: WebClient(token=token).auth_test(),
) -> Callable[..., AuthorizeResult | None]:
    """Bolt authorize: 이벤트의 워크스페이스(team_id) 봇 토큰. 설치 안 된 워크스페이스면 None."""
    cache: dict[str, AuthorizeResult] = {}

    def authorize(enterprise_id: str | None, team_id: str | None) -> AuthorizeResult | None:
        if not team_id:
            return None
        with session_factory() as session:
            token = workspaces.token_for_team(session, team_id)
        if not token:
            logger.info("봇 토큰이 없는 워크스페이스의 이벤트 team=%s", team_id)
            return None
        if token not in cache:  # 토큰이 바뀌면(다시 설치) 새로 확인한다
            cache[token] = AuthorizeResult.from_auth_test_response(
                bot_token=token, auth_test_response=auth_test(token)
            )
        return cache[token]

    return authorize


def _team(context: dict[str, Any], body: dict[str, Any]) -> str | None:
    return context.get("team_id") or body.get("team_id")


def create_app(
    signing_secret: str,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    authorize: Callable[..., AuthorizeResult | None] | None = None,
    link: Linker | None = None,
    process_before_response: bool = False,
) -> App:
    """HTTP 이벤트용 Bolt 앱. 요청 서명은 signing_secret으로 확인한다.

    process_before_response=False: Slack에 먼저 200(ack)을 주고 리스너는 Bolt의 스레드에서
    돌린다. LLM 분류가 3초를 넘어도 Slack이 재전송하지 않는다. (테스트에서만 True)
    """
    app = App(
        signing_secret=signing_secret,
        authorize=authorize or authorize_from_db(session_factory),
        process_before_response=process_before_response,
    )
    link = link if link is not None else make_linker(link_llm(), OllamaEmbedder())

    @app.event("message")
    def on_message(event: dict[str, Any], client: WebClient, context, body) -> None:
        team_id = _team(context, body)
        writer = handle_event(event, client, session_factory, link=link, team_id=team_id)
        if writer:
            # 일지가 건물에 반영되면 앱 홈도 바로 다시 게시한다. Slack이 이때 마을 그림을 가져가서
            # 그림이 미리 그려지므로, 사람이 앱 홈을 열 때 기다리지 않는다.
            refresh_home_after_journal(writer, client, session_factory, team_id)

    @app.event("app_home_opened")
    def on_home_opened(event: dict[str, Any], client: WebClient, context, body) -> None:
        if event.get("tab") != "home" or not event.get("user"):
            return
        with session_factory() as session:
            company_id, _ = workspaces.journal_target(session, _team(context, body))
            session.commit()
        publish_home(
            event["user"], client, profile_fetcher(client), session_factory, company_id=company_id
        )

    @app.action(re.compile(".*"))
    def on_link_button(ack) -> None:
        """앱 홈의 'Ringtopia로 가기'·목표 버튼은 링크라 할 일은 없지만, Slack은 누를 때마다
        이 주소로 알려 주고 답(ack)을 기다린다. 답이 없으면 버튼 옆에 경고 아이콘이 뜬다."""
        ack()

    return app


def backfill(
    client: WebClient, channel_id: str, company_id: int | None, oldest: str | None = None
) -> int:
    """한 워크스페이스 일지 채널 기록을 처음부터 읽어 저장한다. 이미 저장된 메시지는 건너뛴다."""
    fetch = profile_fetcher(client)
    saved, cursor = 0, None
    with SessionLocal() as session:
        while True:
            res = client.conversations_history(
                channel=channel_id, cursor=cursor, limit=200, oldest=oldest or "0"
            )
            for msg in res["messages"]:
                event = {**msg, "channel": channel_id}
                if is_journal_message(event, channel_id) and save_message(
                    session, event, fetch, company_id
                ):
                    saved += 1
            cursor = (res.get("response_metadata") or {}).get("next_cursor")
            if not cursor:
                return saved
