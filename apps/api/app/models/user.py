from datetime import datetime

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    slack_user_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    # Slack에서 처음 들어온 사용자는 부서 없이 만들어진다.
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    # 내 캐릭터와 나이테 땅 (프론트 lib/customize.ts의 id). 비어 있으면 온보딩부터.
    character_id: Mapped[str | None] = mapped_column(String(30))
    outfit_id: Mapped[str | None] = mapped_column(String(30))
    land_id: Mapped[str | None] = mapped_column(String(30))
    village_name: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
