from datetime import datetime

from sqlalchemy import String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Company(Base):
    """회사 = Slack 워크스페이스 하나.

    Slack으로 가입하면 워크스페이스(team_id)로 회사가 정해지고, 이름도 워크스페이스 이름을 쓴다.
    부서와 사용자가 회사에 속한다. 동료 목록·부서 목록은 같은 회사 안에서만 보인다.
    MVP는 워크스페이스 하나(SLACK_TEAM_ID)만 받는다. 회사를 늘리려면 워크스페이스마다
    봇 설치(토큰·일지 채널)를 받는 흐름을 더한다.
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
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
