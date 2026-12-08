from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import ItemType, LinkSource, LinkStatus, db_enum


class Journal(Base):
    """Slack 일지 메시지 원문 한 건."""

    __tablename__ = "journals"
    __table_args__ = (
        # 같은 Slack 메시지를 두 번 수집하지 않는다.
        UniqueConstraint("slack_channel_id", "slack_ts"),
        Index("ix_journals_user_date", "user_id", "work_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    slack_channel_id: Mapped[str | None] = mapped_column(String(32))
    slack_ts: Mapped[str | None] = mapped_column(String(32))
    raw_text: Mapped[str] = mapped_column(Text)
    work_date: Mapped[date]  # 작업일 계산 기준 날짜
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # 항목 분리·목표 연결을 마친 시각. None이면 아직 처리 전(또는 LLM 실패)이라 다시 처리한다.
    processed_at: Mapped[datetime | None]

    items: Mapped[list["JournalItem"]] = relationship(
        back_populates="journal", cascade="all, delete-orphan", order_by="JournalItem.seq"
    )


class JournalItem(Base):
    """일지에서 분리한 작업 항목. raw_text[start_offset:end_offset]가 원문 근거."""

    __tablename__ = "journal_items"
    __table_args__ = (
        UniqueConstraint("journal_id", "seq"),
        CheckConstraint("start_offset >= 0 AND start_offset < end_offset", name="item_span"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    journal_id: Mapped[int] = mapped_column(ForeignKey("journals.id", ondelete="CASCADE"))
    seq: Mapped[int]  # 일지 안에서의 순서
    text: Mapped[str] = mapped_column(Text)
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    item_type: Mapped[ItemType | None] = mapped_column(db_enum(ItemType))  # 분류 전에는 None
    # '오늘 한 일'에서 이 업무가 속한 상위 프로젝트 이름 (예: 1. AI 면접 프로젝트). 없으면 None.
    parent_text: Mapped[str | None] = mapped_column(String(200))

    journal: Mapped[Journal] = relationship(back_populates="items")
    links: Mapped[list["GoalLink"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )


class GoalLink(Base):
    """일지 항목과 목표의 연결 결과. 한 항목이 개인·공동 목표 둘 다에 연결될 수 있다."""

    __tablename__ = "goal_links"
    __table_args__ = (
        UniqueConstraint("journal_item_id", "goal_id"),
        Index("ix_goal_links_goal_status", "goal_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    journal_item_id: Mapped[int] = mapped_column(ForeignKey("journal_items.id", ondelete="CASCADE"))
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    status: Mapped[LinkStatus] = mapped_column(db_enum(LinkStatus))
    source: Mapped[LinkSource] = mapped_column(db_enum(LinkSource))
    confidence: Mapped[float | None] = mapped_column(Float)  # 모델 확률
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    decided_at: Mapped[datetime | None]  # 사용자가 확인/거절한 시각

    item: Mapped[JournalItem] = relationship(back_populates="links")


class GoalAlias(Base):
    """사용자가 일지에 쓰는 상위 프로젝트 이름 → 목표.

    우체통에서 사람이 고른 연결로 배운다. 다음 일지부터 같은 이름이면 바로 확정한다.
    key는 공백·기호를 뺀 소문자 이름(goal_mapping.normalize)이다.
    """

    __tablename__ = "goal_aliases"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(String(200))  # 사람이 쓴 그대로 (화면 표시용)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
