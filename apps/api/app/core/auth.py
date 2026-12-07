"""로그인한 사용자.

세션은 서명한 쿠키(`user_id.만료시각.서명`)다. Slack 로그인, 이메일 로그인, 시연용 로그인이 모두
같은 쿠키를 만든다. (app/services/accounts.sign_in) 라우터는 current_user만 쓴다.
ALLOW_USER_ID_HEADER=true일 때(테스트, 로컬 Swagger)만 X-User-Id 헤더로도 받는다.
"""

import hashlib
import hmac
import secrets
import time
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import User


def _sign(payload: str) -> str:
    return hmac.new(settings.session_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_session(user_id: int, now: float | None = None) -> str:
    expires = int((now or time.time()) + settings.session_days * 86400)
    payload = f"{user_id}.{expires}"
    return f"{payload}.{_sign(payload)}"


def read_session(value: str | None, now: float | None = None) -> int | None:
    """쿠키 → user_id. 모양이 틀리거나, 서명이 다르거나, 만료됐으면 None."""
    try:
        user_id, expires, sig = (value or "").split(".")
        payload = f"{user_id}.{expires}"
        if not hmac.compare_digest(sig, _sign(payload)) or int(expires) < (now or time.time()):
            return None
        return int(user_id)
    except ValueError:
        return None


def login(response: Response, user: User) -> None:
    response.set_cookie(
        settings.session_cookie,
        make_session(user.id),
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.environment != "local",
    )


def logout(response: Response) -> None:
    response.delete_cookie(settings.session_cookie)


# ---------- Slack 로그인 state·nonce ----------
# 로그인 시작 때 쿠키에 넣고, 콜백에서 Slack이 돌려준 state와 비교한다. (CSRF 방지)

OAUTH_COOKIE = "ringlog_oauth"
OAUTH_TTL = 10 * 60


def new_oauth_state(now: float | None = None) -> tuple[str, str, str]:
    """(state, nonce, 쿠키 값)"""
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    payload = f"{state}.{nonce}.{int((now or time.time()) + OAUTH_TTL)}"
    return state, nonce, f"{payload}.{_sign(payload)}"


def read_oauth_state(value: str | None, state: str, now: float | None = None) -> str | None:
    """쿠키가 state와 맞으면 nonce, 아니면 None."""
    try:
        saved, nonce, expires, sig = (value or "").split(".")
        payload = f"{saved}.{nonce}.{expires}"
        if not hmac.compare_digest(sig, _sign(payload)) or int(expires) < (now or time.time()):
            return None
        return nonce if hmac.compare_digest(saved, state) else None
    except ValueError:
        return None


def current_user(
    db: Annotated[Session, Depends(get_db)],
    ringlog_session: Annotated[str | None, Cookie(alias=settings.session_cookie)] = None,
    x_user_id: Annotated[int | None, Header()] = None,
) -> User:
    user_id = read_session(ringlog_session)
    if user_id is None and settings.allow_user_id_header:
        user_id = x_user_id
    user = db.get(User, user_id) if user_id is not None else None
    # 비활성화된 계정은 남아 있는 세션도 끊는다.
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="로그인이 필요해요")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_admin(me: CurrentUser) -> User:
    """회사 설정(부서·분기·회사 목표·KPI) 관리용. 다른 사람 데이터를 보는 권한은 아니다."""
    if not me.is_admin:
        raise HTTPException(status_code=403, detail="관리자만 할 수 있어요")
    return me


AdminUser = Annotated[User, Depends(require_admin)]
