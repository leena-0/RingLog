"""추출한 업무의 상위 프로젝트(parent_text)를 목표에 연결한다. (LLM 없음)

- 상위 프로젝트 이름이 목표 이름과 같으면(공백·기호·대소문자 무시) 확신도 1.0 → 확정
- 한쪽이 다른 쪽을 포함하고(세 글자 이상) 그런 목표가 하나뿐이면 0.9 → 확정
- 그 밖(줄임말, 다른 이름, 여러 목표에 걸침, 상위 프로젝트 없음)은 연결하지 않는다.

DB에 의존하지 않아(GoalInfo) 평가 스크립트(app/evals/link_goals.py)에서도 그대로 쓴다.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class GoalInfo:
    id: int
    title: str
    shared: bool = False
    done_criteria: str | None = None
    company: str | None = None


@dataclass(frozen=True)
class Match:
    goal_id: int | None  # None = 맞는 목표 없음
    confidence: float
    method: str  # exact / contains / no-parent / no-match


def normalize(text: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def rule_match(title: str, goals: list[GoalInfo]) -> Match | None:
    """이름이 목표 이름과 같거나 한 목표의 이름을 분명히 가리키면 그 목표."""
    key = normalize(title)
    if len(key) < 2:
        return None
    exact = [g for g in goals if normalize(g.title) == key]
    if len(exact) == 1:
        return Match(exact[0].id, 1.0, "exact")
    # 두 글자 이하 줄임말(예: GA)은 다른 목표에도 들어 있기 쉬워 포함 관계로 정하지 않는다.
    contains = [
        g
        for g in goals
        if min(len(key), len(name := normalize(g.title))) >= 3 and (key in name or name in key)
    ]
    if len(contains) == 1:
        return Match(contains[0].id, 0.9, "contains")
    return None


def match_parent(parent: str | None, goals: list[GoalInfo]) -> Match:
    if not parent:
        return Match(None, 0.0, "no-parent")
    return rule_match(parent, goals) or Match(None, 0.0, "no-match")
