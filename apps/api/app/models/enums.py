from enum import StrEnum

from sqlalchemy import Enum


class GoalStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class GoalKind(StrEnum):
    """목표 종류. 진척을 무엇으로 판단하는지가 다르다."""

    QUANTITATIVE = "quantitative"  # 정량: 연결 KPI의 실제 측정값
    QUALITATIVE = "qualitative"  # 정성: 업무일지·산출물·완료 기준. 수치화하지 않는다.


class KpiDirection(StrEnum):
    INCREASE = "increase"  # 높을수록 좋음 (DAU, 매출)
    DECREASE = "decrease"  # 낮을수록 좋음 (이탈률, 실패율)


class CriterionStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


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
