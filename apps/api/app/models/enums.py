from enum import StrEnum

from sqlalchemy import Enum


class UserRole(StrEnum):
    """사용자 역할. admin은 회사 설정(부서·분기·회사 목표·KPI)만 관리한다.

    역할과 상관없이 다른 사람의 일지·목표 연결·우체통·리포트는 누구도 볼 수 없다.
    """

    MEMBER = "member"
    ADMIN = "admin"  # .env ADMIN_EMAILS에 있는 이메일로 로그인하면 정해진다


class AuthTokenKind(StrEnum):
    """메일로 보내는 일회용 링크의 종류."""

    VERIFY_EMAIL = "verify_email"  # 이메일 가입 인증
    RESET_PASSWORD = "reset_password"  # 비밀번호 재설정


class GoalStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class KpiRole(StrEnum):
    """목표에 연결한 KPI의 역할. 목표를 등록할 때 KPI마다 고른다."""

    MEASURED = "measured"  # 측정 대상: 이 KPI 값으로 목표 진척을 본다
    CONTRIBUTION = "contribution"  # 기여 대상: 영향을 주지만 진척을 재지는 않는다


class GoalKind(StrEnum):
    """목표 종류. 저장하지 않고 KPI 연결의 역할로 정해진다. (Goal.kind)"""

    QUANTITATIVE = "quantitative"  # 정량: 측정 대상 KPI가 있다. KPI 측정값으로 진척을 본다.
    QUALITATIVE = "qualitative"  # 정성: 모두 기여 대상. 업무일지·산출물·완료 기준으로 본다.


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
    BLOCKER = "blocker"  # 어려움. '어려웠던 점 · 해결'의 [문제]
    OTHER = "other"  # 기타
    RESOLUTION = "resolution"  # [해결] 어떻게 풀었는지. 막힌 일 도우미가 참고하는 동료 경험


class LinkStatus(StrEnum):
    CONFIRMED = "confirmed"  # 연결 확정 (작업일에 반영)
    PENDING = "pending"  # 애매함 → 우체통 확인 대상
    REJECTED = "rejected"  # 사용자가 거절


class HelpCardStatus(StrEnum):
    """막힌 일 카드. 리포트가 있으면(reported) 카드를 누르면 리포트, 아니면 대화로 간다."""

    DRAFT = "draft"  # 카드만 만듦
    CHATTING = "chatting"  # AI와 대화하며 상황을 모으는 중
    CHOOSING = "choosing"  # 동료 해결 경험(익명) 3개 중 고르는 중
    REPORTED = "reported"  # 해결 가이드 리포트 완성


class LinkSource(StrEnum):
    AI = "ai"
    USER = "user"


class ReportKind(StrEnum):
    """우체통 리포트 종류."""

    WEEKLY = "weekly"  # 개인 주간 리포트 (월~일)
    QUARTER = "quarter"  # 분기 평가 근거 패키지
    HALF = "half"  # 반기 평가 근거 패키지


def db_enum(enum_cls: type[StrEnum]) -> Enum:
    """DB에는 이름(CONFIRMED)이 아니라 값(confirmed)을 문자열로 저장한다."""
    return Enum(
        enum_cls,
        native_enum=False,
        length=20,
        values_callable=lambda cls: [m.value for m in cls],
    )
