from datetime import datetime

from sqlalchemy import String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Company(Base):
    """회사 = Slack 워크스페이스 하나.

    Slack으로 가입하면 워크스페이스(team_id)로 회사가 정해지고, 이름도 워크스페이스 이름을 쓴다.
    부서·사용자·분기(회사 목표·KPI·목표)가 회사에 속하고, 조회는 같은 회사 안에서만 한다.

    워크스페이스마다 봇을 설치한다. (GET /slack/install → Slack → /slack/oauth/callback)
    설치하면 봇 토큰이 암호화되어 여기 저장되고, 그 워크스페이스 사람이 Slack으로 가입할 수 있다.
    처음 설치한 사람이 이 회사의 관리자가 되어 업무일지 채널을 정한다.
    .env의 SLACK_TEAM_ID 워크스페이스는 설치 없이 .env의 봇 토큰·일지 채널을 쓴다.
    (app/slack/workspaces.py)
    """

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # Slack 워크스페이스 ID (T...). 시드나 마이그레이션으로 먼저 만든 회사는 비어 있다가
    # 첫 Slack 로그인 때 채워진다. (app/services/accounts.company_for)
    slack_team_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    slack_team_domain: Mapped[str | None] = mapped_column(
        String(100)
    )  # 10m-heroes.slack.com 의 앞부분
    # 봇 설치 (oauth.v2.access). 토큰은 app/core/crypto.py로 암호화한다.
    slack_bot_token_enc: Mapped[str | None] = mapped_column(Text)
    slack_bot_user_id: Mapped[str | None] = mapped_column(String(32))
    installed_by_slack_user_id: Mapped[str | None] = mapped_column(String(32))  # 이 회사 관리자
    installed_at: Mapped[datetime | None]
    journal_channel_id: Mapped[str | None] = mapped_column(String(32))  # 업무일지 채널 (C...)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
