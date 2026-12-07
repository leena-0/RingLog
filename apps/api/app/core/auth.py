"""로그인한 사용자.

Slack 로그인 세션(API_CONTRACT의 /auth/slack/login)이 생기기 전까지는 X-User-Id 헤더로 받는다.
세션이 생기면 이 함수만 세션 쿠키를 읽도록 바꾸면 된다. 라우터는 current_user만 쓴다.
"""

from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import User


def current_user(
    db: Annotated[Session, Depends(get_db)],
    x_user_id: Annotated[int | None, Header()] = None,
) -> User:
    user = db.get(User, x_user_id) if x_user_id is not None else None
    if user is None:
        raise HTTPException(status_code=401, detail="로그인이 필요해요")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
