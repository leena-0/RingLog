"""회원가입·로그인 API. 규칙은 app/services/accounts.py에 있다.

- 가입·로그인: GET /auth/slack/login → Slack → GET /auth/slack/callback → 웹 / 로 리다이렉트
  실패하면 웹 /login?error=<code> 로 보낸다. 가입은 Slack으로만 한다.
- 가입 정보(부서·직무·동의)는 로그인한 뒤 PUT /api/me/signup (app/routers/me.py)
"""

import logging
import re
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core import auth
from app.core.config import settings
from app.core.db import get_db
from app.services import accounts
from app.services.accounts import AccountError
from app.slack import workspaces
from app.slack.oidc import SlackAuth, SlackLoginError, get_slack_auth

logger = logging.getLogger("ringlog.auth")

router = APIRouter(prefix="/auth", tags=["auth"])

DB = Annotated[Session, Depends(get_db)]
Slack = Annotated[SlackAuth, Depends(get_slack_auth)]


def _web(path: str, **query: str) -> str:
    return f"{settings.web_base_url}{path}" + (f"?{urlencode(query)}" if query else "")


# ---------- Slack ----------


_TEAM = re.compile(r"^[TE][A-Z0-9]{2,30}$")


@router.get("/slack/login")
def slack_login(
    slack: Slack,
    team: Annotated[str | None, Query(description="이 워크스페이스로 바로 안내 (T...)")] = None,
) -> RedirectResponse:
    """team이 없으면 .env의 기본 워크스페이스(SLACK_TEAM_ID)로 안내한다."""
    if not (settings.slack_client_id and settings.slack_client_secret.get_secret_value()):
        return RedirectResponse(_web("/login", error="slack_not_configured"), status_code=302)
    team = team if team and _TEAM.match(team) else (settings.slack_team_id or None)
    state, nonce, cookie = auth.new_oauth_state()
    response = RedirectResponse(slack.authorize_url(state, nonce, team), status_code=302)
    response.set_cookie(
        auth.OAUTH_COOKIE,
        cookie,
        max_age=auth.OAUTH_TTL,
        path="/auth/slack",
        httponly=True,
        samesite="lax",
        secure=settings.environment != "local",
    )
    return response


@router.get("/slack/callback")
def slack_callback(
    db: DB,
    slack: Slack,
    code: str | None = Query(None),
    state: str = Query(""),
    error: str | None = Query(None),
    oauth_cookie: Annotated[str | None, Cookie(alias=auth.OAUTH_COOKIE)] = None,
) -> RedirectResponse:
    def fail(code_: str) -> RedirectResponse:
        r = RedirectResponse(_web("/login", error=code_), status_code=302)
        r.delete_cookie(auth.OAUTH_COOKIE, path="/auth/slack")
        return r

    if error or not code:
        return fail("slack_cancelled")
    nonce = auth.read_oauth_state(oauth_cookie, state)
    if nonce is None:
        return fail("state_mismatch")
    try:
        identity = slack.identify(code, nonce)
        token = workspaces.token_for_team(db, identity.team_id)
        user = accounts.slack_user(db, identity, slack.member(identity.user_id, token))
        response = RedirectResponse(_web("/"), status_code=302)
        accounts.sign_in(db, response, user)
    except SlackLoginError as e:
        logger.warning("Slack 로그인 실패: %s", e)
        db.rollback()
        return fail(e.code)
    except AccountError as e:
        db.rollback()
        return fail(e.code)
    response.delete_cookie(auth.OAUTH_COOKIE, path="/auth/slack")
    return response
