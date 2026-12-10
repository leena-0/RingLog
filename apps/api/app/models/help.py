from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import HelpCardStatus, db_enum


class HelpCard(Base):
    """막힌 일 카드. 막힌 업무 이름으로 만들고, AI와 대화한 뒤 해결 가이드 리포트를 받는다.

    answers: 대화에서 모은 정보. 키는 services/help_agent.py의 TARGETS.
    asked: 항목마다 물어본 횟수. 같은 항목은 두 번까지만 묻는다.
    steps: 에이전트가 거친 단계(정리 → 검색 → 다시 검색 …). 화면에 그대로 보여 준다.
    report: 완성된 리포트(상세 정보, 담당 업무, 막힌 점, 참고한 해결 경험, 해결 가이드).
    """

    __tablename__ = "help_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(100))  # 막힌 업무 이름
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"))
    status: Mapped[HelpCardStatus] = mapped_column(db_enum(HelpCardStatus))
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    asked: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    last_asked: Mapped[list[str]] = mapped_column(JSON, default=list)  # 방금 물어본 항목
    steps: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)  # 에이전트가 한 일
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    messages: Mapped[list["HelpMessage"]] = relationship(
        back_populates="card", cascade="all, delete-orphan", order_by="HelpMessage.id"
    )
    solutions: Mapped[list["HelpSolution"]] = relationship(
        back_populates="card", cascade="all, delete-orphan", order_by="HelpSolution.rank"
    )


class HelpMessage(Base):
    __tablename__ = "help_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("help_cards.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    card: Mapped[HelpCard] = relationship(back_populates="messages")


class HelpSolution(Base):
    """카드에 보여 준 동료 해결 경험(익명). 최대 3개, 사용자가 하나를 고른다.

    title·summary·why는 보여 준 그대로 저장한다. 원본 해결 경험이 지워져도 카드는 남는다.
    """

    __tablename__ = "help_solutions"
    __table_args__ = (UniqueConstraint("card_id", "rank"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("help_cards.id", ondelete="CASCADE"))
    resolution_id: Mapped[int | None] = mapped_column(
        ForeignKey("resolutions.id", ondelete="SET NULL")
    )
    rank: Mapped[int]
    title: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(Text)  # 어떻게 해결했는지 (이름 없이)
    why: Mapped[str] = mapped_column(Text)  # 왜 비슷한지
    similarity: Mapped[float]
    chosen: Mapped[bool] = mapped_column(default=False)

    card: Mapped[HelpCard] = relationship(back_populates="solutions")


class Flower(Base):
    """해결 경험 주인 정원의 꽃. 막힌 일 카드에서 그 사람의 해결 경험을 고르면 핀다.

    카드 하나에 한 송이. 누가 골랐는지는 남기지 않는다(익명). topic은 도움이 된 막힌 일 이름,
    solution_text는 도움이 된 해결 방법. 꽃을 누르면 이 둘을 보여 준다.
    """

    __tablename__ = "flowers"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    help_card_id: Mapped[int] = mapped_column(
        ForeignKey("help_cards.id", ondelete="CASCADE"), unique=True
    )
    resolution_id: Mapped[int | None] = mapped_column(
        ForeignKey("resolutions.id", ondelete="SET NULL")
    )
    topic: Mapped[str] = mapped_column(String(100))
    problem_text: Mapped[str] = mapped_column(Text)
    solution_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    read_at: Mapped[datetime | None]  # 정원 주인이 우체통 '소식'에서 이 꽃 알림을 읽은 시각
