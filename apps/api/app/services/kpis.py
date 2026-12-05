"""KPI 수치 계산. 리포트와 API의 숫자는 모두 여기서 나온다. (LLM이 숫자를 만들지 않는다)

- 현재값: 기준일까지의 마지막 측정값. 측정값이 없으면 시작값.
- 달성률: 시작값에서 목표값까지 간 비율. (현재값 - 시작값) / (목표값 - 시작값)
  방향(높을수록/낮을수록 좋음)이 분모 부호에 들어 있어서 두 방향 모두 같은 식이다.
  0 미만(뒷걸음)이나 1 초과(초과 달성)도 그대로 둔다.
- 기간 변화량: 기간 끝 값 - 기간 직전 값. 방향에 맞게 움직였으면 개선.
- 정성 목표에 연결된 KPI는 기여 대상이라 목표 진척으로 계산하지 않는다.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from app.models import Goal, GoalKind, Kpi, KpiDirection


class Trend(StrEnum):
    IMPROVED = "improved"
    WORSENED = "worsened"
    FLAT = "flat"


class KpiRole(StrEnum):
    MEASURED = "measured"  # 정량 목표: 이 KPI 값으로 진척을 본다
    CONTRIBUTION = "contribution"  # 정성 목표: 기여 대상으로만 표시한다


def value_at(kpi: Kpi, day: date | None = None) -> tuple[float, date | None]:
    """day까지의 마지막 측정값과 측정일. 측정값이 없으면 (시작값, None)."""
    last = None
    for m in kpi.measurements:  # measured_on 순으로 정렬되어 있다
        if day is not None and m.measured_on > day:
            break
        last = m
    return (last.value, last.measured_on) if last else (kpi.baseline, None)


def achievement(kpi: Kpi, value: float) -> float:
    """시작값→목표값 중 value까지 간 비율. 목표값 ≠ 시작값은 DB 제약으로 보장된다."""
    return (value - kpi.baseline) / (kpi.target - kpi.baseline)


def trend(kpi: Kpi, delta: float) -> Trend:
    if math.isclose(delta, 0, abs_tol=1e-9):
        return Trend.FLAT
    better = delta > 0 if kpi.direction == KpiDirection.INCREASE else delta < 0
    return Trend.IMPROVED if better else Trend.WORSENED


@dataclass(frozen=True)
class KpiProgress:
    kpi: Kpi
    current: float
    measured_on: date | None  # None이면 아직 측정값이 없어 시작값을 쓴 것

    @property
    def achievement(self) -> float:
        return achievement(self.kpi, self.current)


@dataclass(frozen=True)
class KpiChange:
    kpi: Kpi
    start_value: float  # 기간 직전 값
    end_value: float  # 기간 끝 값

    @property
    def delta(self) -> float:
        return self.end_value - self.start_value

    @property
    def trend(self) -> Trend:
        return trend(self.kpi, self.delta)


def progress(kpi: Kpi, as_of: date | None = None) -> KpiProgress:
    current, measured_on = value_at(kpi, as_of)
    return KpiProgress(kpi, current, measured_on)


def change(kpi: Kpi, start: date, end: date) -> KpiChange:
    """start~end(포함) 동안의 변화. 주간 리포트의 '이번 주 변화량'에 쓴다."""
    if start > end:
        raise ValueError("start가 end보다 늦습니다.")
    before, _ = value_at(kpi, start - timedelta(days=1))
    after, _ = value_at(kpi, end)
    return KpiChange(kpi, before, after)


@dataclass(frozen=True)
class GoalKpiView:
    kpi: Kpi
    role: KpiRole
    hypothesis: str | None
    progress: KpiProgress | None  # 기여 대상이면 None


def goal_kpis(goal: Goal, as_of: date | None = None) -> list[GoalKpiView]:
    """목표에 연결된 KPI. 정량 목표만 KPI 진척을 계산한다."""
    measured = goal.kind == GoalKind.QUANTITATIVE
    return [
        GoalKpiView(
            kpi=link.kpi,
            role=KpiRole.MEASURED if measured else KpiRole.CONTRIBUTION,
            hypothesis=link.hypothesis,
            progress=progress(link.kpi, as_of) if measured else None,
        )
        for link in goal.kpi_links
    ]
