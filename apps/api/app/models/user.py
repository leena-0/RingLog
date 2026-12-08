from datetime import datetime

from sqlalchemy import ForeignKey, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import UserRole, db_enum


class User(Base):
    """사원 한 명.

    Slack 일지 봇이 메시지를 처음 받을 때 먼저 만들어지기도 한다. (app/slack/ingest.py)
    그래서 회원가입은 새 행을 만들기보다 이미 있는 행에 로그인 수단을 붙이는 일에 가깝다.
    (app/services/accounts.py)
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    slack_user_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    # 회사 = Slack 워크스페이스. Slack 로그인 때 정해진다. (일지 봇이 먼저 만든 사용자는 비어 있다)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    # Slack에서 처음 들어온 사용자는 부서 없이 만들어진다. 가입을 마치면 반드시 있다.
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    job_title: Mapped[str | None] = mapped_column(String(100))  # 직무 (선택)
    role: Mapped[UserRole] = mapped_column(
        db_enum(UserRole), default=UserRole.MEMBER, server_default=UserRole.MEMBER.value
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    avatar_url: Mapped[str | None] = mapped_column(String(500))  # Slack 프로필 사진

    email_verified_at: Mapped[datetime | None]  # Slack이 인증한 이메일이면 로그인 때 채운다

    # 가입 정보(부서·동의)를 입력한 시각. 비어 있으면 로그인 후 가입 화면부터, API도 403.
    signed_up_at: Mapped[datetime | None]
    consented_at: Mapped[datetime | None]  # 업무일지 AI 분석 동의
    last_login_at: Mapped[datetime | None]
    # 세션 쿠키에 들어가는 버전. 올리면 그 전 세션이 모두 끊긴다.
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")

    # 내 캐릭터와 나이테 땅 (프론트 lib/customize.ts의 id). 비어 있으면 온보딩부터.
    # 사람(얼굴·머리 모양)과 모자(character_id)는 따로 고른다. 비어 있으면 기본 사람(girl1)
    person_id: Mapped[str | None] = mapped_column(String(30))
    character_id: Mapped[str | None] = mapped_column(String(30))
    outfit_id: Mapped[str | None] = mapped_column(String(30))
    land_id: Mapped[str | None] = mapped_column(String(30))
    village_name: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN
