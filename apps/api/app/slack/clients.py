"""회사(워크스페이스)마다 봇 WebClient.

리포트 DM·앱 홈 갱신처럼 봇 이벤트 밖에서 Slack을 부를 때 쓴다.
"""

import logging
from collections.abc import Callable

from slack_sdk import WebClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import Company, User
from app.slack import workspaces

logger = logging.getLogger("ringlog.slack")


class WorkspaceClients:
    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
        make_client: Callable[[str], WebClient] = lambda token: WebClient(token=token),
    ) -> None:
        self.session_factory = session_factory
        self.make_client = make_client
        self._clients: dict[str, WebClient] = {}
        self._urls: dict[int | None, str | None] = {}

    def _client(self, token: str | None) -> WebClient | None:
        if not token:
            return None
        if token not in self._clients:
            self._clients[token] = self.make_client(token)
        return self._clients[token]

    def for_company(self, company_id: int | None) -> WebClient | None:
        """그 회사 봇. 회사가 정해지지 않은 사용자는 .env의 기본 봇."""
        if company_id is None:
            return self._client(settings.slack_bot_token.get_secret_value())
        with self.session_factory() as session:
            return self._client(workspaces.bot_token(session.get(Company, company_id)))

    def for_user(self, slack_user_id: str) -> tuple[WebClient, int | None] | None:
        with self.session_factory() as session:
            company_id = session.scalar(
                select(User.company_id).where(User.slack_user_id == slack_user_id)
            )
        client = self.for_company(company_id)
        return (client, company_id) if client is not None else None

    def base_url(self, company_id: int | None) -> str | None:
        """리포트의 Slack 원문 링크용 워크스페이스 주소. 모르면 봇 토큰으로 조회한다."""
        if company_id in self._urls:
            return self._urls[company_id]
        with self.session_factory() as session:
            company = session.get(Company, company_id) if company_id else None
            url = workspaces.base_url(company)
        if url is None and company_id is None:
            url = settings.slack_workspace_url or None
        if url is None and (client := self.for_company(company_id)) is not None:
            try:
                url = client.auth_test()["url"]
            except Exception as e:
                logger.warning("워크스페이스 주소 조회 실패 company=%s: %s", company_id, e)
        self._urls[company_id] = url
        return url


class WorkspaceDeliverer:
    """리포트 DM을 받는 사람 회사의 봇으로 보낸다."""

    def __init__(self, clients: WorkspaceClients) -> None:
        self.clients = clients

    def send(self, slack_user_id: str, text: str, pdf: bytes, filename: str, title: str) -> None:
        from app.reports.delivery import SlackDeliverer

        found = self.clients.for_user(slack_user_id)
        if found is None:
            raise RuntimeError("no_bot_token: 이 사람 워크스페이스에 설치된 봇이 없어요")
        SlackDeliverer(found[0]).send(slack_user_id, text, pdf, filename, title)

    def refresh_home(self, slack_user_id: str) -> None:
        from app.slack.bot import profile_fetcher
        from app.slack.home import publish_home

        found = self.clients.for_user(slack_user_id)
        if found is None:
            return
        client, company_id = found
        publish_home(slack_user_id, client, profile_fetcher(client), company_id=company_id)
