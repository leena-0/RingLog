"""로그인한 사용자.

세션은 서명한 쿠키(`user_id.만료시각.서명`)다. 시연용 로그인(/auth/dev-login)이 만들고,
Slack 로그인(/auth/slack/login)이 생기면 같은 쿠키를 만들면 된다. 라우터는 current_user만 쓴다.
테스트와 Swagger에서는 X-User-Id 헤더로도 받는다.
"""

import hashlib
import hmac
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


def current_user(
    db: Annotated[Session, Depends(get_db)],
    ringlog_session: Annotated[str | None, Cookie(alias=settings.session_cookie)] = None,
    x_user_id: Annotated[int | None, Header()] = None,
) -> User:
    user_id = read_session(ringlog_session)
    if user_id is None:
        user_id = x_user_id
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status_code=401, detail="로그인이 필요해요")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
