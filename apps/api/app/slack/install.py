"""워크스페이스에 봇 설치 (Slack OAuth v2). 설치 버튼 → Slack 승인 → 콜백에서 봇 토큰을 받는다.

https://api.slack.com/authentication/oauth-v2
워크스페이스 여러 곳에 설치하려면 Slack 앱 설정 > Manage Distribution에서 배포를 켠다.
"""

import logging
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlencode

import httpx

from app.core.config import settings

logger = logging.getLogger("ringlog.slack")

AUTHORIZE_URL = "https://slack.com/oauth/v2/authorize"
ACCESS_URL = "https://slack.com/api/oauth.v2.access"

# slack-manifest.yml의 bot scopes와 같게 둔다.
BOT_SCOPES = [
    "channels:history",
    "groups:history",
    "users:read",
    "users:read.email",
    "im:write",
    "chat:write",
    "files:write",
]


class InstallError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code


@dataclass(frozen=True)
class Installation:
    team_id: str
    team_name: str | None
    bot_token: str
    bot_user_id: str | None
    installer_user_id: str | None  # 설치한 사람의 Slack 사용자 ID


class SlackInstaller(Protocol):
    def authorize_url(self, state: str) -> str: ...
    def exchange(self, code: str) -> Installation: ...


def install_redirect_uri() -> str:
    return f"{settings.api_base_url.rstrip('/')}/slack/oauth/callback"


def installation_from(body: dict) -> Installation:
    """oauth.v2.access 응답 → Installation. 조직(Enterprise Grid) 단위 설치는 받지 않는다."""
    if not body.get("ok"):
        raise InstallError("install_failed", f"oauth.v2.access: {body.get('error')}")
    if body.get("is_enterprise_install"):
        raise InstallError("enterprise_install", "조직 단위 설치는 지원하지 않음")
    team = body.get("team") or {}
    token = body.get("access_token")
    if not team.get("id") or not token or body.get("token_type") != "bot":
        raise InstallError("install_failed", "봇 토큰이 없음")
    return Installation(
        team_id=team["id"],
        team_name=team.get("name"),
        bot_token=token,
        bot_user_id=body.get("bot_user_id"),
        installer_user_id=(body.get("authed_user") or {}).get("id"),
    )


class SlackOAuthV2:
    def authorize_url(self, state: str) -> str:
        params = {
            "client_id": settings.slack_client_id,
            "scope": ",".join(BOT_SCOPES),
            "redirect_uri": install_redirect_uri(),
            "state": state,
        }
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    def exchange(self, code: str) -> Installation:
        try:
            res = httpx.post(
                ACCESS_URL,
                data={
                    "client_id": settings.slack_client_id,
                    "client_secret": settings.slack_client_secret.get_secret_value(),
                    "code": code,
                    "redirect_uri": install_redirect_uri(),
                },
                timeout=15,
            )
            body = res.json()
        except (httpx.HTTPError, ValueError) as e:
            raise InstallError("install_failed", f"oauth.v2.access 실패: {e}") from e
        return installation_from(body)


def get_slack_installer() -> SlackInstaller:
    return SlackOAuthV2()
