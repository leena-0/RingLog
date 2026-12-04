from enum import StrEnum

from sqlalchemy import Enum


class GoalStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class ItemType(StrEnum):
    """일지 항목 유형. 작업일로 세는 것은 DONE뿐이다."""

    DONE = "done"  # 수행한 일
    PLAN = "plan"  # 계획
    BLOCKER = "blocker"  # 어려움
    OTHER = "other"  # 기타


class LinkStatus(StrEnum):
    CONFIRMED = "confirmed"  # 연결 확정 (작업일에 반영)
    PENDING = "pending"  # 애매함 → 우체통 확인 대상
    REJECTED = "rejected"  # 사용자가 거절


class LinkSource(StrEnum):
    AI = "ai"
    USER = "user"


def db_enum(enum_cls: type[StrEnum]) -> Enum:
    """DB에는 이름(CONFIRMED)이 아니라 값(confirmed)을 문자열로 저장한다."""
    return Enum(
        enum_cls,
        native_enum=False,
        length=20,
        values_callable=lambda cls: [m.value for m in cls],
    )
