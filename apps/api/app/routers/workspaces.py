"""워크스페이스(회사)마다 봇 설치, 관리자의 회사 설정.

- 설치: GET /slack/install → Slack 승인 → GET /slack/oauth/callback
  → 웹 /login?installed=1&team=T... (설치한 사람이 Slack으로 로그인하면 이 회사 관리자)
  실패하면 웹 /login?error=<code>
- 회사 설정(관리자): GET·PUT /api/admin/company  — 업무일지 채널 정하기
"""

import logging
import re
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import AfterValidator, BaseModel
from sqlalchemy.orm import Session

from app.core import auth
from app.core.auth import AdminUser
from app.core.config import settings
from app.core.db import get_db
from app.models import Company, User
from app.slack import workspaces
from app.slack.install import InstallError, SlackInstaller, get_slack_installer

logger = logging.getLogger("ringlog.slack")

router = APIRouter(tags=["workspaces"])

DB = Annotated[Session, Depends(get_db)]
Installer = Annotated[SlackInstaller, Depends(get_slack_installer)]

COOKIE_PATH = "/slack"


def _web(path: str, **query: str) -> str:
    return f"{settings.web_base_url}{path}" + (f"?{urlencode(query)}" if query else "")


def install_url() -> str:
    return f"{settings.api_base_url.rstrip('/')}/slack/install"


# ---------- 봇 설치 ----------


@router.get("/slack/install")
def install(installer: Installer) -> RedirectResponse:
    """워크스페이스에 Ringtopia 봇을 설치한다. Slack 앱의 Client ID·Secret이 있어야 한다."""
    if not (settings.slack_client_id and settings.slack_client_secret.get_secret_value()):
        return RedirectResponse(_web("/login", error="slack_not_configured"), status_code=302)
    state, _nonce, cookie = auth.new_oauth_state()
    response = RedirectResponse(installer.authorize_url(state), status_code=302)
    response.set_cookie(
        auth.OAUTH_COOKIE,
        cookie,
        max_age=auth.OAUTH_TTL,
        path=COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=settings.environment != "local",
    )
    return response


@router.get("/slack/oauth/callback")
def install_callback(
    db: DB,
    installer: Installer,
    code: str | None = Query(None),
    state: str = Query(""),
    error: str | None = Query(None),
    oauth_cookie: Annotated[str | None, Cookie(alias=auth.OAUTH_COOKIE)] = None,
) -> RedirectResponse:
    def done(url: str) -> RedirectResponse:
        r = RedirectResponse(url, status_code=302)
        r.delete_cookie(auth.OAUTH_COOKIE, path=COOKIE_PATH)
        return r

    if error or not code:
        return done(_web("/login", error="install_cancelled"))
    if auth.read_oauth_state(oauth_cookie, state) is None:
        return done(_web("/login", error="state_mismatch"))
    try:
        inst = installer.exchange(code)
        company = workspaces.save_installation(db, inst)
        db.commit()
    except InstallError as e:
        db.rollback()
        logger.warning("봇 설치 실패: %s", e)
        return done(_web("/login", error=e.code))
    logger.info("봇 설치 company=%s team=%s", company.id, inst.team_id)
    return done(_web("/login", installed="1", team=inst.team_id))


# ---------- 회사 설정 (관리자) ----------

_CHANNEL = re.compile(r"^[CG][A-Z0-9]{8,20}$")


def _channel(value: str | None) -> str | None:
    value = (value or "").strip().upper()
    if value and not _CHANNEL.match(value):
        raise ValueError("채널 ID는 C로 시작해요. 채널 정보 맨 아래에서 복사해 주세요")
    return value or None


class CompanySettingsOut(BaseModel):
    id: int
    name: str
    slack_team_id: str | None
    slack_team_domain: str | None
    bot_installed: bool  # 이 워크스페이스에서 봇이 일지를 받을 수 있는지 (토큰 있음)
    journal_channel_id: str | None  # 실제로 쓰는 채널 (.env 기본 워크스페이스면 .env 값일 수도)
    install_url: str  # 봇 설치·다시 설치

    @classmethod
    def of(cls, c: Company) -> "CompanySettingsOut":
        return cls(
            id=c.id,
            name=c.name,
            slack_team_id=c.slack_team_id,
            slack_team_domain=c.slack_team_domain,
            bot_installed=workspaces.bot_token(c) is not None,
            journal_channel_id=workspaces.journal_channel(c),
            install_url=install_url(),
        )


class CompanySettingsIn(BaseModel):
    journal_channel_id: Annotated[str | None, AfterValidator(_channel)]


def _my_company(db: Session, me: User) -> Company:
    company = db.get(Company, me.company_id) if me.company_id else None
    if company is None:
        raise HTTPException(status_code=404, detail="회사가 정해지지 않았어요")
    return company


@router.get("/api/admin/company", response_model=CompanySettingsOut)
def company_settings(db: DB, me: AdminUser) -> CompanySettingsOut:
    return CompanySettingsOut.of(_my_company(db, me))


@router.put("/api/admin/company", response_model=CompanySettingsOut)
def save_company_settings(body: CompanySettingsIn, db: DB, me: AdminUser) -> CompanySettingsOut:
    """업무일지 채널. 봇을 그 채널에 초대해야 메시지를 받는다. (/invite @Ringtopia)"""
    company = _my_company(db, me)
    company.journal_channel_id = body.journal_channel_id
    db.commit()
    return CompanySettingsOut.of(company)
