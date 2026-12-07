from datetime import datetime

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import AuthTokenKind, db_enum


class AuthToken(Base):
    """메일로 보내는 일회용 링크(이메일 인증, 비밀번호 재설정).

    토큰 원문은 메일에만 있고 DB에는 해시만 둔다. 한 번 쓰면 used_at이 남는다.
    이메일 가입은 인증을 마치기 전까지 users 행을 만들지 않고, 가입 정보를 여기 둔다.
    남의 이메일로 먼저 가입해 그 사람의 일지 계정을 가져가지 못하게 하기 위해서다.
    """

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[AuthTokenKind] = mapped_column(db_enum(AuthTokenKind))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex
    email: Mapped[str] = mapped_column(String(255), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # 이메일 가입 인증용: 인증이 끝나면 이 값으로 계정을 만든다.
    name: Mapped[str | None] = mapped_column(String(50))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
