"""내 정보와 시연용 로그인. API_CONTRACT의 '로그인' 부분.

Slack·이메일 로그인은 app/routers/auth.py에 있다. DEV_LOGIN=true일 때만 시연용 로그인으로
사용자를 골라 들어올 수 있다. 모두 같은 세션 쿠키를 쓴다 (app/core/auth.py).

로그인한 뒤 화면 순서: signed_up이 false면 가입 정보(PUT /api/me/signup),
profile이 null이면 온보딩(PUT /api/me/profile), 둘 다 있으면 마을.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import auth
from app.core.auth import CurrentAccount, CurrentUser
from app.core.config import settings
from app.core.db import get_db
from app.core.passwords import MAX_LENGTH, MIN_LENGTH
from app.models import Company, Department, Journal, User, UserRole
from app.reports.periods import local_now
from app.services.accounts import AccountError, sign_in
from app.services.accounts import set_password as set_user_password
from app.services.linker import run_user_backlog

router = APIRouter(tags=["me"])

DB = Annotated[Session, Depends(get_db)]


def get_backlog_runner() -> Callable[[int], None]:
    """동의 직후 밀린 일지를 분석하는 함수. 테스트에서 바꿔 끼운다."""
    return run_user_backlog


Backlog = Annotated[Callable[[int], None], Depends(get_backlog_runner)]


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


class CompanyOut(BaseModel):
    id: int
    name: str  # Slack 워크스페이스 이름


class MeOut(UserOut):
    """로그인한 본인에게만 주는 정보. 동료 목록(UserOut)에는 이메일·역할을 넣지 않는다."""

    company: CompanyOut | None  # Slack 워크스페이스로 정해진 회사
    email: str | None
    role: UserRole
    department_id: int | None
    job_title: str | None
    avatar_url: str | None
    has_password: bool  # 이메일 로그인을 쓸 수 있는지
    signed_up: bool  # false면 가입 정보(부서·동의) 입력부터
    journal_count: int  # 이 계정에 이어진 업무일지 수 (가입 화면의 "지난 일지 N건")

    @classmethod
    def of(cls, db: Session, u: User) -> "MeOut":  # type: ignore[override]
        count = db.scalar(select(func.count(Journal.id)).where(Journal.user_id == u.id)) or 0
        company = db.get(Company, u.company_id) if u.company_id else None
        return cls(
            **UserOut.of(u).model_dump(),
            company=CompanyOut(id=company.id, name=company.name) if company else None,
            email=u.email,
            role=u.role,
            department_id=u.department_id,
            job_title=u.job_title,
            avatar_url=u.avatar_url,
            has_password=u.password_hash is not None,
            signed_up=u.signed_up_at is not None,
            journal_count=count,
        )


class SignupDetailsIn(BaseModel):
    department_id: int
    job_title: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=50)
    consent: bool  # 업무일지 AI 분석 동의. true여야 한다


class PasswordIn(BaseModel):
    current_password: str | None = Field(default=None, max_length=MAX_LENGTH)  # 바꿀 때만
    new_password: str = Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)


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


@router.post("/auth/dev-login", response_model=MeOut)
def dev_login(body: DevLoginIn, db: DB, response: Response) -> MeOut:
    """고른 사용자로 로그인한다(세션 쿠키). DEV_LOGIN=true일 때만."""
    _require_dev_login()
    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없어요")
    try:
        sign_in(db, response, user)
    except AccountError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from e
    return MeOut.of(db, user)


@router.post("/auth/logout", status_code=204)
def logout() -> Response:
    response = Response(status_code=204)
    auth.logout(response)
    return response


# ---------- 내 정보 ----------


@router.get("/api/me", response_model=MeOut)
def me(db: DB, me: CurrentAccount) -> MeOut:
    return MeOut.of(db, me)


@router.put("/api/me/signup", response_model=MeOut)
def save_signup(
    body: SignupDetailsIn, db: DB, me: CurrentAccount, background: BackgroundTasks, backlog: Backlog
) -> MeOut:
    """가입 정보: 소속 부서(필수), 직무(선택), 업무일지 AI 분석 동의(필수).

    나중에 다시 불러 부서·직무를 고칠 수도 있다.
    """
    if not body.consent:
        raise HTTPException(
            status_code=400, detail="업무일지 AI 분석에 동의해야 RingLog를 쓸 수 있어요"
        )
    if me.company_id is None:
        raise HTTPException(status_code=400, detail="Slack으로 로그인해 회사를 먼저 정해 주세요")
    dept = db.get(Department, body.department_id)
    if dept is None or dept.company_id != me.company_id:  # 다른 회사 부서는 없는 것처럼
        raise HTTPException(status_code=400, detail="부서를 찾을 수 없어요")
    now = local_now()
    first_consent = me.consented_at is None
    me.department_id = body.department_id
    me.job_title = " ".join((body.job_title or "").split()) or None
    if body.name and body.name.strip():
        me.name = " ".join(body.name.split())
    me.consented_at = me.consented_at or now
    me.signed_up_at = me.signed_up_at or now
    db.commit()
    if first_consent:
        # 동의 전에 저장만 해 둔 일지를 이제 분석한다. (LLM이 오래 걸려 응답 뒤에 돌린다)
        background.add_task(backlog, me.id)
    return MeOut.of(db, me)


@router.put("/api/me/password", response_model=MeOut)
def set_password(body: PasswordIn, db: DB, me: CurrentUser, response: Response) -> MeOut:
    """이메일 로그인용 비밀번호를 정하거나 바꾼다. 이메일은 Slack 계정 이메일이다.

    바꾸면 다른 기기의 세션은 끊기고, 지금 기기에는 새 세션 쿠키를 준다.
    """
    try:
        set_user_password(db, me, body.current_password, body.new_password)
        sign_in(db, response, me)
    except AccountError as e:
        db.rollback()
        raise HTTPException(status_code=e.status, detail=e.message) from e
    return MeOut.of(db, me)


@router.put("/api/me/profile", response_model=MeOut)
def save_profile(body: ProfileIn, db: DB, me: CurrentUser) -> MeOut:
    """캐릭터·옷·나이테 땅·마을 이름. 온보딩과 꾸미기에서 쓴다."""
    me.character_id = body.character_id
    me.outfit_id = body.outfit_id
    me.land_id = body.land_id
    me.village_name = " ".join(body.village_name.split()) or f"{me.name}의 마을"
    db.commit()
    return MeOut.of(db, me)


@router.get("/api/users", response_model=list[UserOut])
def colleagues(db: DB, me: CurrentUser) -> list[UserOut]:
    """나를 뺀 같은 회사 동료. 공동 목표 참여자를 고를 때 쓴다."""
    users = db.scalars(
        select(User)
        .where(User.id != me.id, User.is_active.is_(True), User.company_id == me.company_id)
        .order_by(User.id)
    )
    return [UserOut.of(u) for u in users]
