"""'오늘 한 일'의 묶음과 작업을 목표에 연결한다.

1. 규칙: 묶음 제목이 목표 이름과 같으면(공백·기호 무시) 확신도 1.0, 한쪽이 다른 쪽을 포함하고
   (세 글자 이상) 그런 목표가 하나뿐이면 0.9로 바로 정한다. LLM을 부르지 않는다.
2. LLM: 규칙으로 못 정한 묶음과 묶음 없는 작업만 한 번에 묻는다. (프롬프트 app/prompts/link_goals)
   묶음의 작업은 묶음의 답을 그대로 따른다. 작업마다 따로 묻지 않아 빠르다.
3. 서버 검증: 입력에 없는 id, 후보가 아닌 목표, 잘못된 확신도는 버리고 rejected에 남긴다.

DB에 의존하지 않아(GoalInfo) 평가 스크립트(app/evals/link_goals.py)에서도 그대로 쓴다.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.journal_structure import Structure
from app.services.llm import LLM
from app.services.prompts import Prompt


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
    method: str  # exact / contains / llm / none


NO_MATCH = Match(None, 0.0, "none")


@dataclass
class Mapping:
    groups: list[Match] = field(default_factory=list)  # Structure.groups와 같은 순서
    loose: list[Match] = field(default_factory=list)  # Structure.loose와 같은 순서
    asked: int = 0  # LLM에 물은 개수 (0이면 LLM을 부르지 않음)


SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "goal_id": {"type": "integer"},
                    "confidence": {"type": "number"},
                },
                "required": ["id", "goal_id", "confidence"],
            },
        }
    },
    "required": ["matches"],
}


def normalize(text: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def rule_match(title: str, goals: list[GoalInfo]) -> Match | None:
    """묶음 제목이 목표 이름과 같거나 한 목표의 이름을 분명히 가리키면 그 목표."""
    key = normalize(title)
    if len(key) < 2:
        return None
    exact = [g for g in goals if normalize(g.title) == key]
    if len(exact) == 1:
        return Match(exact[0].id, 1.0, "exact")
    # 두 글자 이하 줄임말(예: GA)은 다른 목표에도 들어 있기 쉬워 LLM이 하위 작업까지 보고 정한다.
    contains = [
        g
        for g in goals
        if min(len(key), len(name := normalize(g.title))) >= 3 and (key in name or name in key)
    ]
    if len(contains) == 1:
        return Match(contains[0].id, 0.9, "contains")
    return None


def goals_block(goals: list[GoalInfo]) -> str:
    if not goals:
        return "[목표 후보]\n(없음)"
    lines = ["[목표 후보]"]
    for g in goals:
        parts = [f"goal_id={g.id}", g.title, "공동 목표" if g.shared else "개인 목표"]
        if g.done_criteria:
            parts.append(f"완료 기준: {g.done_criteria}")
        if g.company:
            parts.append(f"회사 목표: {g.company}")
        lines.append("- " + " | ".join(parts))
    return "\n".join(lines)


def items_block(structure: Structure, group_ids: list[int], loose_ids: list[int]) -> str:
    lines = ["[묶음]"]
    for i in group_ids:
        g = structure.groups[i]
        tasks = "; ".join(t.text for t in g.tasks)
        lines.append(f"- id=g{i + 1} | 묶음 제목: {g.title.text} | 하위 작업: {tasks}")
    if not group_ids:
        lines.append("(없음)")
    lines.append("[묶음 없는 작업]")
    for i in loose_ids:
        lines.append(f"- id=t{i + 1} | 작업: {structure.loose[i].text}")
    if not loose_ids:
        lines.append("(없음)")
    return "\n".join(lines)


def _read(
    out: dict[str, Any], asked: set[str], allowed: set[int], rejected: list[dict[str, Any]]
) -> dict[str, Match]:
    found: dict[str, Match] = {}
    rows = out.get("matches")
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        key, gid, conf = row.get("id"), row.get("goal_id"), row.get("confidence")
        if key not in asked or key in found:
            rejected.append({"id": key, "reason": "묻지 않은 id"})
            continue
        if not isinstance(conf, int | float) or isinstance(conf, bool):
            rejected.append({"id": key, "goal_id": gid, "reason": f"잘못된 확신도 {conf!r}"})
            continue
        if gid == 0:
            found[key] = Match(None, 0.0, "llm")
        elif isinstance(gid, int) and not isinstance(gid, bool) and gid in allowed:
            found[key] = Match(gid, min(max(float(conf), 0.0), 1.0), "llm")
        else:
            rejected.append({"id": key, "goal_id": gid, "reason": "후보가 아닌 목표"})
    for key in sorted(asked - found.keys()):
        rejected.append({"id": key, "reason": "답이 없음"})
    return found


def map_goals(
    structure: Structure,
    goals: list[GoalInfo],
    llm: LLM,
    prompt: Prompt,
    rejected: list[dict[str, Any]] | None = None,
) -> Mapping:
    rejected = [] if rejected is None else rejected
    if not goals:
        return Mapping([NO_MATCH] * len(structure.groups), [NO_MATCH] * len(structure.loose))
    by_rule = [rule_match(g.title.text, goals) for g in structure.groups]
    group_ids = [i for i, m in enumerate(by_rule) if m is None]
    loose_ids = list(range(len(structure.loose)))
    found: dict[str, Match] = {}
    if group_ids or loose_ids:
        user = prompt.render(
            goals=goals_block(goals), items=items_block(structure, group_ids, loose_ids)
        )
        out = llm.complete_json(prompt.system, user, SCHEMA)
        asked = {f"g{i + 1}" for i in group_ids} | {f"t{i + 1}" for i in loose_ids}
        found = _read(out, asked, {g.id for g in goals}, rejected)
    return Mapping(
        groups=[m or found.get(f"g{i + 1}", NO_MATCH) for i, m in enumerate(by_rule)],
        loose=[found.get(f"t{i + 1}", NO_MATCH) for i in loose_ids],
        asked=len(group_ids) + len(loose_ids),
    )
