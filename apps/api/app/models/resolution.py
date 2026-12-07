from datetime import datetime

from sqlalchemy import ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.journal import JournalItem


class Resolution(Base):
    """업무일지 '어려웠던 점 · 해결'의 [문제]·[해결] 한 쌍 = 해결 경험 하나.

    막힌 일 도우미가 비슷한 문제를 겪는 동료에게 이름 없이 보여 준다.
    `[해결] 아직`이면 만들지 않는다(문제만 남는다). 끝에 `(비공개)`를 붙이면 shared=False라
    도우미가 쓰지 않는다. 일지를 다시 분류해 항목이 지워지면 같이 지워진다.
    """

    __tablename__ = "resolutions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    problem_item_id: Mapped[int] = mapped_column(ForeignKey("journal_items.id", ondelete="CASCADE"))
    solution_item_id: Mapped[int] = mapped_column(
        ForeignKey("journal_items.id", ondelete="CASCADE"), unique=True
    )
    shared: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    problem_item: Mapped[JournalItem] = relationship(foreign_keys=[problem_item_id])
    solution_item: Mapped[JournalItem] = relationship(foreign_keys=[solution_item_id])

    @property
    def problem(self) -> str:
        return self.problem_item.text

    @property
    def solution(self) -> str:
        return self.solution_item.text


class ResolutionEmbedding(Base):
    """해결 경험 임베딩. '문제: … / 해결: …'을 한 문장으로 만든다.

    막힌 일은 보통 문제 쪽과 비슷하게 쓰이므로 문제와 해결을 같이 넣는다.
    vector는 길이 1로 정규화한 float32 배열이라 내적이 곧 코사인 유사도다.
    """

    __tablename__ = "resolution_embeddings"

    resolution_id: Mapped[int] = mapped_column(
        ForeignKey("resolutions.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(String(100))  # 모델이 바뀌면 다시 만든다
    vector: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
