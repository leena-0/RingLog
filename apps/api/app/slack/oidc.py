"""Sign in with Slack (OpenID Connect).

https://api.slack.com/authentication/sign-in-with-slack
코드 교환 응답의 id_token은 Slack에서 TLS로 직접 받은 값이라 서명 대신 aud·iss·nonce·만료를
확인한다. (OIDC Core 3.1.3.7) 그래서 JWT 라이브러리가 필요 없다.
"""

import base64
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from app.core.config import settings

logger = logging.getLogger("ringlog.slack.oidc")

AUTHORIZE_URL = "https://slack.com/openid/connect/authorize"
TOKEN_URL = "https://slack.com/api/openid.connect.token"
ISSUER = "https://slack.com"


class SlackLoginError(Exception):
    """로그인 실패. code는 웹 /login?error=<code>로 넘어간다."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code


@dataclass(frozen=True)
class SlackIdentity:
    user_id: str
    team_id: str
    name: str
    email: str | None
    email_verified: bool
    picture: str | None
    team_name: str | None = None  # 워크스페이스 이름 = 회사 이름
    team_domain: str | None = None


@dataclass(frozen=True)
class SlackMember:
    """봇 토큰 users.info로 본 워크스페이스 멤버 상태."""

    deleted: bool
    guest: bool  # 게스트(is_restricted, is_ultra_restricted)
    title: str | None  # 프로필 직함


class SlackAuth(Protocol):
    def authorize_url(self, state: str, nonce: str) -> str: ...
    def identify(self, code: str, nonce: str) -> SlackIdentity: ...
    def member(self, slack_user_id: str) -> SlackMember | None: ...


def redirect_uri() -> str:
    return f"{settings.api_base_url.rstrip('/')}/auth/slack/callback"


def _jwt_claims(token: str) -> dict[str, Any]:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError) as e:
        raise SlackLoginError("slack_failed", "id_token 형식이 올바르지 않음") from e


def identity_from_claims(
    claims: dict[str, Any], nonce: str, now: float | None = None
) -> SlackIdentity:
    aud = claims.get("aud")
    if claims.get("iss") != ISSUER or settings.slack_client_id not in (
        aud if isinstance(aud, list) else [aud]
    ):
        raise SlackLoginError("slack_failed", "id_token 발급자·대상이 다름")
    if claims.get("nonce") != nonce:
        raise SlackLoginError("slack_failed", "nonce가 다름")
    if int(claims.get("exp", 0)) < (now or time.time()):
        raise SlackLoginError("slack_failed", "id_token 만료")
    user_id = claims.get("https://slack.com/user_id") or claims.get("sub")
    team_id = claims.get("https://slack.com/team_id")
    if not user_id or not team_id:
        raise SlackLoginError("slack_failed", "사용자·워크스페이스 정보 없음")
    email = claims.get("email")
    return SlackIdentity(
        user_id=user_id,
        team_id=team_id,
        name=claims.get("name") or claims.get("given_name") or user_id,
        email=email.strip().lower() if email else None,
        email_verified=bool(claims.get("email_verified")),
        picture=claims.get("picture"),
        team_name=claims.get("https://slack.com/team_name"),
        team_domain=claims.get("https://slack.com/team_domain"),
    )


class SlackOidc:
    def authorize_url(self, state: str, nonce: str) -> str:
        params = {
            "response_type": "code",
            "scope": "openid email profile",
            "client_id": settings.slack_client_id,
            "redirect_uri": redirect_uri(),
            "state": state,
            "nonce": nonce,
        }
        if settings.slack_team_id:
            params["team"] = settings.slack_team_id  # 10M_Heroes로 바로 안내
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    def identify(self, code: str, nonce: str) -> SlackIdentity:
        try:
            res = httpx.post(
                TOKEN_URL,
                data={
                    "client_id": settings.slack_client_id,
                    "client_secret": settings.slack_client_secret.get_secret_value(),
                    "code": code,
                    "redirect_uri": redirect_uri(),
                },
                timeout=15,
            )
            body = res.json()
        except (httpx.HTTPError, ValueError) as e:
            raise SlackLoginError("slack_failed", f"토큰 교환 실패: {e}") from e
        if not body.get("ok") or not body.get("id_token"):
            raise SlackLoginError("slack_failed", f"토큰 교환 실패: {body.get('error')}")
        return identity_from_claims(_jwt_claims(body["id_token"]), nonce)

    def member(self, slack_user_id: str) -> SlackMember | None:
        """비활성·게스트 확인. 봇 토큰이 없거나 조회에 실패하면 None(확인 생략)."""
        if not settings.slack_bot_token.get_secret_value():
            return None
        try:
            user = WebClient(token=settings.slack_bot_token.get_secret_value()).users_info(
                user=slack_user_id
            )["user"]
        except SlackApiError as e:
            logger.warning("users.info 실패 user=%s: %s", slack_user_id, e.response.get("error"))
            return None
        return SlackMember(
            deleted=bool(user.get("deleted")),
            guest=bool(user.get("is_restricted") or user.get("is_ultra_restricted")),
            title=(user.get("profile") or {}).get("title") or None,
        )


def get_slack_auth() -> SlackAuth:
    return SlackOidc()
