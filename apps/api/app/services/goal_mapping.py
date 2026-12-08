"""추출한 업무를 목표에 연결한다. (LLM 없음, map_items 참고)

1. 별칭: 사용자가 우체통에서 고른 '상위 이름 → 목표'를 기억해 두었다가 바로 확정
2. 이름: 상위 프로젝트 이름이 목표 이름과 같거나(1.0) 한 목표를 분명히 가리키면(0.9) 확정
3. 추천: 줄임말·다른 이름·상위 없는 업무는 비슷한 목표(임베딩 bge-m3, 없으면 글자 유사도)를
   우체통 후보(PENDING)로 올린다. 사용자가 고르면 1번 별칭이 되어 다음부터 자동이다.

DB에 의존하지 않아(GoalInfo) 평가 스크립트(app/evals/link_goals.py)에서도 그대로 쓴다.
"""

import re
from collections.abc import Callable, Sequence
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
    method: str  # alias / exact / contains / suggest-embed / suggest-text / no-parent / no-match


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


# ---------- 이름으로 못 정한 업무 → 비슷한 목표 추천 (우체통) ----------

# 추천은 우체통 확인용이라 확신도를 확정 기준(0.8) 아래로 둔다.
SUGGEST_CONFIDENCE = (0.5, 0.75)
SUGGEST_MAX = 2  # 1등과 거의 비슷하면 2등도 후보로 보여 준다
SUGGEST_TIE = 0.05
TEXT_MIN_SIMILARITY = 0.4  # 임베딩을 못 쓸 때 글자 겹침 기준

# 임베딩 함수: 문장 목록 → 정규화된 벡터 목록. None이면 글자 유사도를 쓴다.
Embed = Callable[[Sequence[str]], list[list[float]]]


def goal_doc(goal: GoalInfo) -> str:
    return " / ".join(p for p in (goal.title, goal.done_criteria, goal.company) if p)


def _bigrams(text: str) -> set[str]:
    key = normalize(text)
    return {key[i : i + 2] for i in range(len(key) - 1)} or ({key} if key else set())


def text_similarity(a: str, b: str) -> float:
    """두 글자 묶음(bigram) 겹침 비율 (Dice). 줄임말·띄어쓰기 차이에 강하고 뜻은 모른다."""
    x, y = _bigrams(a), _bigrams(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def text_overlap(query: str, target: str) -> float:
    """target(목표 이름)의 글자 묶음 중 query에 들어 있는 비율. 업무 문장 vs 짧은 이름 비교용."""
    x, y = _bigrams(query), _bigrams(target)
    return len(x & y) / min(len(x), len(y)) if x and y else 0.0


def similarities(
    queries: list[str], goals: list[GoalInfo], embed: Embed | None, min_similarity: float
) -> tuple[list[list[float]], float, str]:
    """질문마다 목표별 유사도, 쓸 기준값, 방법(suggest-embed / suggest-text)."""
    if embed is not None:
        try:
            vectors = embed([*queries, *(goal_doc(g) for g in goals)])
            qs, gs = vectors[: len(queries)], vectors[len(queries) :]
            sims = [[sum(a * b for a, b in zip(q, g, strict=True)) for g in gs] for q in qs]
            return sims, min_similarity, "suggest-embed"
        except Exception:  # noqa: BLE001 - 임베딩 서버가 없으면 글자 유사도로 대신한다
            pass
    sims = [[text_overlap(q, g.title) for g in goals] for q in queries]
    return sims, TEXT_MIN_SIMILARITY, "suggest-text"


def _suggest(scores: list[float], goals: list[GoalInfo], floor: float, method: str) -> list[Match]:
    ranked = sorted(zip(scores, goals, strict=True), key=lambda x: -x[0])
    if not ranked or ranked[0][0] < floor:
        return []
    low, high = SUGGEST_CONFIDENCE
    best = ranked[0][0]
    out = []
    for score, goal in ranked[:SUGGEST_MAX]:
        if score < floor or best - score > SUGGEST_TIE:
            break
        conf = min(high, low + (score - floor))  # 기준을 넘은 만큼 조금 올린다
        out.append(Match(goal.id, round(conf, 2), method))
    return out


def map_items(
    items: list[tuple[str, str | None]],
    goals: list[GoalInfo],
    aliases: dict[str, int] | None = None,
    embed: Embed | None = None,
    min_similarity: float = 0.55,
) -> list[list[Match]]:
    """(업무, 상위 프로젝트) 목록 → 업무마다 연결할 목표들.

    1. 별칭: 이 사용자가 우체통에서 이 상위 이름을 어떤 목표로 골랐는지 → 1.0 (확정)
    2. 이름: 상위 이름이 목표 이름과 같거나 분명히 가리킴 → 1.0 / 0.9 (확정)
    3. 추천: 둘 다 아니면 업무(와 상위 이름)와 비슷한 목표를 0.5~0.75로 (우체통에서 확인)
       비슷한 목표가 없으면(일반 업무) 연결하지 않는다.
    """
    aliases = aliases or {}
    allowed = {g.id for g in goals}
    out: list[list[Match]] = []
    pending: list[int] = []
    for i, (_text, parent) in enumerate(items):
        gid = aliases.get(normalize(parent)) if parent else None
        if gid in allowed:
            out.append([Match(gid, 1.0, "alias")])
            continue
        found = rule_match(parent, goals) if parent else None
        out.append([found] if found else [])
        if found is None:
            pending.append(i)
    if pending and goals:
        # 같은 상위 프로젝트 아래 업무는 묶어서 한 번에 판단한다: 상위 이름 + 하위 업무 전부.
        # 그래야 같은 묶음이 같은 후보로 우체통에 가고, 하나를 고르면 나머지도 같이 정해진다.
        groups: dict[str, list[int]] = {}
        for i in pending:
            text, parent = items[i]
            groups.setdefault(f"p:{parent}" if parent else f"t:{i}", []).append(i)
        keys = list(groups)
        queries = [
            " ".join(([items[groups[k][0]][1] or ""]) + [items[i][0] for i in groups[k]]).strip()
            for k in keys
        ]
        sims, floor, method = similarities(queries, goals, embed, min_similarity)
        for key, scores in zip(keys, sims, strict=True):
            found = _suggest(scores, goals, floor, method)
            for i in groups[key]:
                out[i] = found
    return out
