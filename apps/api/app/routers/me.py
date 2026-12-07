"""로그인과 내 정보. API_CONTRACT의 '로그인' 부분.

Slack 로그인(/auth/slack/login)은 아직 없다. 그전까지는 DEV_LOGIN=true일 때만 시연용 로그인으로
사용자를 골라 들어온다. 둘 다 같은 세션 쿠키를 쓴다 (app/core/auth.py).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import auth
from app.core.auth import CurrentUser
from app.core.config import settings
from app.core.db import get_db
from app.models import User

router = APIRouter(tags=["me"])

DB = Annotated[Session, Depends(get_db)]


class ProfileIn(BaseModel):
    character_id: str = Field(min_length=1, max_length=30)
    outfit_id: str = Field(min_length=1, max_length=30)
    land_id: str = Field(min_length=1, max_length=30)
    village_name: str = Field(default="", max_length=50)


class ProfileOut(BaseModel):
    character_id: str
    outfit_id: str
    land_id: str
    village_name: str


class UserOut(BaseModel):
    id: int
    name: str
    slack_user_id: str | None
    profile: ProfileOut | None  # null이면 온보딩(캐릭터·땅 고르기)부터

    @classmethod
    def of(cls, u: User) -> "UserOut":
        profile = None
        if u.character_id and u.outfit_id and u.land_id:
            profile = ProfileOut(
                character_id=u.character_id,
                outfit_id=u.outfit_id,
                land_id=u.land_id,
                village_name=u.village_name or f"{u.name}의 마을",
            )
        return cls(id=u.id, name=u.name, slack_user_id=u.slack_user_id, profile=profile)


class DevLoginIn(BaseModel):
    user_id: int


# ---------- 로그인 ----------


def _require_dev_login() -> None:
    if not settings.dev_login:
        raise HTTPException(status_code=404, detail="시연용 로그인이 꺼져 있어요")


@router.get("/auth/dev-users", response_model=list[UserOut])
def dev_users(db: DB) -> list[UserOut]:
    """시연용 로그인에서 고를 사용자. DEV_LOGIN=true일 때만."""
    _require_dev_login()
    return [UserOut.of(u) for u in db.scalars(select(User).order_by(User.id))]


@router.post("/auth/dev-login", response_model=UserOut)
def dev_login(body: DevLoginIn, db: DB, response: Response) -> UserOut:
    """고른 사용자로 로그인한다(세션 쿠키). DEV_LOGIN=true일 때만."""
    _require_dev_login()
    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없어요")
    auth.login(response, user)
    return UserOut.of(user)


@router.post("/auth/logout", status_code=204)
def logout() -> Response:
    response = Response(status_code=204)
    auth.logout(response)
    return response


# ---------- 내 정보 ----------


@router.get("/api/me", response_model=UserOut)
def me(me: CurrentUser) -> UserOut:
    return UserOut.of(me)


@router.put("/api/me/profile", response_model=UserOut)
def save_profile(body: ProfileIn, db: DB, me: CurrentUser) -> UserOut:
    """캐릭터·옷·나이테 땅·마을 이름. 온보딩과 꾸미기에서 쓴다."""
    me.character_id = body.character_id
    me.outfit_id = body.outfit_id
    me.land_id = body.land_id
    me.village_name = " ".join(body.village_name.split()) or f"{me.name}의 마을"
    db.commit()
    return UserOut.of(me)


@router.get("/api/users", response_model=list[UserOut])
def colleagues(db: DB, me: CurrentUser) -> list[UserOut]:
    """나를 뺀 동료. 공동 목표 참여자를 고를 때 쓴다."""
    users = db.scalars(select(User).where(User.id != me.id).order_by(User.id))
    return [UserOut.of(u) for u in users]
