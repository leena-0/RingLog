"""회원가입·로그인 API. 규칙은 app/services/accounts.py에 있다.

- Slack: GET /auth/slack/login → Slack → GET /auth/slack/callback → 웹 / 로 리다이렉트
  실패하면 웹 /login?error=<code> 로 보낸다.
- 이메일: POST /auth/signup → 인증 메일 → POST /auth/verify-email → 로그인
  POST /auth/login, POST /auth/password/forgot → 메일 → POST /auth/password/reset
- 가입 정보(부서·직무·동의)는 로그인한 뒤 PUT /api/me/signup (app/routers/me.py)

메일을 보내는 요청은 이메일이 있든 없든 같은 응답(202)을 준다. 가입 여부를 알아내지 못하게 하려고.
"""

import logging
import re
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import AfterValidator, BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core import auth
from app.core.config import settings
from app.core.db import get_db
from app.core.passwords import MAX_LENGTH, MIN_LENGTH
from app.routers.me import MeOut
from app.services import accounts
from app.services.accounts import AccountError, Mail
from app.services.mailer import Mailer, get_mailer
from app.slack.oidc import SlackAuth, SlackLoginError, get_slack_auth

logger = logging.getLogger("ringlog.auth")

router = APIRouter(prefix="/auth", tags=["auth"])

DB = Annotated[Session, Depends(get_db)]
Slack = Annotated[SlackAuth, Depends(get_slack_auth)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(value: str) -> str:
    value = accounts.normalize_email(value)
    if len(value) > 255 or not _EMAIL.match(value):
        raise ValueError("이메일 형식이 올바르지 않아요")
    return value


Email = Annotated[str, AfterValidator(_email)]
Password = Annotated[str, Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)]


class SignupIn(BaseModel):
    email: Email
    name: str = Field(min_length=1, max_length=50)
    password: Password

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("이름을 입력해 주세요")
        return v


class EmailIn(BaseModel):
    email: Email


class LoginIn(BaseModel):
    email: Email
    password: str = Field(max_length=MAX_LENGTH)


class TokenIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class ResetIn(TokenIn):
    password: Password


class AcceptedOut(BaseModel):
    ok: bool = True


def _error(e: AccountError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content={"detail": e.message, "code": e.code})


def _send_later(background: BackgroundTasks, mailer: Mailer, mail: Mail | None) -> None:
    if mail is not None:
        background.add_task(mailer.send, mail.to, mail.subject, mail.body)


def _web(path: str, **query: str) -> str:
    return f"{settings.web_base_url}{path}" + (f"?{urlencode(query)}" if query else "")


# ---------- Slack ----------


@router.get("/slack/login")
def slack_login(slack: Slack) -> RedirectResponse:
    if not (settings.slack_client_id and settings.slack_client_secret and settings.slack_team_id):
        return RedirectResponse(_web("/login", error="slack_not_configured"), status_code=302)
    state, nonce, cookie = auth.new_oauth_state()
    response = RedirectResponse(slack.authorize_url(state, nonce), status_code=302)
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
        user = accounts.slack_user(db, identity, slack.member(identity.user_id))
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


# ---------- 이메일 ----------


@router.post("/signup", status_code=202, response_model=AcceptedOut)
def signup(body: SignupIn, db: DB, background: BackgroundTasks, mailer: MailerDep):
    """인증 메일을 보낸다. 메일 링크를 열어야(POST /auth/verify-email) 가입이 끝난다."""
    try:
        mail = accounts.start_signup(db, body.email, body.name, body.password)
    except AccountError as e:
        return _error(e)
    _send_later(background, mailer, mail)
    return AcceptedOut()


@router.post("/verify-email", response_model=MeOut)
def verify_email(body: TokenIn, db: DB, response: Response):
    try:
        user = accounts.verify_email(db, body.token)
        accounts.sign_in(db, response, user)
    except AccountError as e:
        return _error(e)
    return MeOut.of(db, user)


@router.post("/login", response_model=MeOut)
def password_login(body: LoginIn, db: DB, request: Request, response: Response):
    ip = request.client.host if request.client else "unknown"
    try:
        user = accounts.password_login(db, body.email, body.password, ip)
        accounts.sign_in(db, response, user)
    except AccountError as e:
        return _error(e)
    return MeOut.of(db, user)


@router.post("/password/forgot", status_code=202, response_model=AcceptedOut)
def forgot_password(body: EmailIn, db: DB, background: BackgroundTasks, mailer: MailerDep):
    _send_later(background, mailer, accounts.start_reset(db, body.email))
    return AcceptedOut()


@router.post("/password/reset", response_model=MeOut)
def reset_password(body: ResetIn, db: DB, response: Response):
    try:
        user = accounts.reset_password(db, body.token, body.password)
        accounts.sign_in(db, response, user)
    except AccountError as e:
        return _error(e)
    return MeOut.of(db, user)
