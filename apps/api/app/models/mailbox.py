from datetime import date, datetime

from sqlalchemy import ForeignKey, LargeBinary, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.core.db import Base
from app.models.enums import ReportKind, db_enum


class MailboxItem(Base):
    """우체통에 들어간 리포트 한 건. 웹 우체통 화면은 이 테이블을 그대로 보여주면 된다.

    같은 사람·종류·기간은 한 건만 만든다. (정기 작업이 두 번 돌아도 중복 생성되지 않는다)
    Slack DM은 따로 기록해서, 실패하면 다음 실행 때 다시 보낸다.
    """

    __tablename__ = "mailbox_items"
    __table_args__ = (UniqueConstraint("user_id", "kind", "period_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[ReportKind] = mapped_column(db_enum(ReportKind))
    period_start: Mapped[date]
    period_end: Mapped[date]
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(200))
    # 목록을 조회할 때는 PDF 본문을 읽지 않는다.
    pdf: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    pending_link_count: Mapped[int] = mapped_column(default=0)  # 생성 시점 확인할 연결 수
    llm_used: Mapped[bool] = mapped_column(default=False)  # AI 문장이 들어갔는지
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    read_at: Mapped[datetime | None]

    # Slack DM 전달
    slack_sent_at: Mapped[datetime | None]
    slack_attempts: Mapped[int] = mapped_column(default=0)
    slack_error: Mapped[str | None] = mapped_column(Text)
