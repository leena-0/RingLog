"""리포트 문장 (로컬 LLM). LLM은 문장만 쓰고, 숫자와 인용 원문은 만들지 않는다.

- 입력에는 숫자를 넣지 않는다. KPI는 이름·가설·방향(개선/악화/변화 없음)만 준다.
- LLM은 근거로 쓸 항목 ID(또는 후보 키, 목표 ID)를 고른다. 서버가 이 리포트에서 고를 수 있는
  ID인지 확인하고, 인용문은 facts.py가 raw_text[start:end]로 자른 것을 붙인다.
- 문장 검증: 숫자는 목표·KPI·완료 기준 이름이나 그 문장이 근거로 고른 원문에 있는 것만 허용한다.
  따옴표 인용(이름 제외), 항목 ID 표기가 있는 문장은 버린다.
- 효과 검증: "높아졌다, 향상시켰다, 기여했다"처럼 결과를 단정한 문장은 근거 원문에 같은 표현이
  있거나, 기간 중 개선된 KPI를 문장에서 이름으로 가리킬 때만 남긴다. "기대, 가설, 위해"처럼
  기대·목적으로 쓴 문장은 남긴다.
- 출력 구조: 성과·임팩트는 "무엇을 했다" 한 문장과 근거 ID만 받는다. KPI↔목표 관계는 LLM이
  목표마다 단계(준비/실행/적용/활동 없음)와 그 단계의 작업 한 문장만 고르고, 인과는 사용자가
  등록한 가설만 보여준다. 리뷰 초안은 강점·기여·보완 문단으로 받는다.
- 고쳐 쓰기: 리뷰 강점·기여 문단에서 효과 단정으로 빠진 문장은 LLM에 효과만 빼고 한 일과 일한
  방식으로 다시 쓰게 한다. 고쳐 쓴 문장도 같은 규칙과 2차 검증을 거친다.
- 2차 검증: 규칙 검증을 통과한 성과·임팩트·관계 작업·리뷰 문장을 LLM에 한 번 더 보내, 함께 준
  근거만으로 뒷받침되는지 판정받는다. 뒷받침되지 않는다고 답한 문장만 뺀다. 2차 검증 호출이
  실패하면 규칙 검증만 거친 문장을 쓰고, 리포트에 그 사실을 적는다.
- LLM 호출이 실패하거나 결과가 모두 검증에서 빠져도 리포트는 숫자와 근거만으로 만든다.
"""

import logging
import re
from dataclasses import dataclass, field, replace
from typing import Any

from app.core.config import settings
from app.core.tracing import langfuse
from app.reports.facts import Evidence, PriorityCandidate, ReportFacts
from app.reports.periods import PeriodKind
from app.services.kpis import Trend
from app.services.llm import LLM, default_llm

logger = logging.getLogger("ringlog.reports")

MAX_TEXT = 400  # 한 항목 문장 최대 길이
MAX_CLAIMS = 6  # 섹션마다 최대 항목 수
MAX_IDS = 5  # 한 문장이 고르는 근거 최대 수
MAX_ACTION = 150  # "무엇을 했다" 한 문장 최대 길이
MAX_IMPACT_ACTIONS = 3  # 평가 패키지에서 목표 하나의 주요 수행 문장 수

STAGES = ("준비", "실행", "적용", "활동 없음")
REVIEW_ASPECTS = ("강점", "기여", "보완")
_PERIOD_WORD = {
    PeriodKind.WEEK: "이번 주",
    PeriodKind.QUARTER: "이번 분기",
    PeriodKind.HALF: "이번 반기",
}


@dataclass(frozen=True)
class Claim:
    text: str
    evidence: list[Evidence] = field(default_factory=list)
    goal_titles: list[str] = field(default_factory=list)
    label: str = ""  # 리뷰 초안 문단 종류 (강점·기여·보완)


@dataclass(frozen=True)
class PriorityLine:
    text: str
    candidates: list[PriorityCandidate]


@dataclass(frozen=True)
class ReviewRepair:
    aspect: str
    kept: str  # 규칙을 통과해 남은 부분
    removed: list[str]  # 효과 단정으로 빠진 문장 (고쳐 쓸 것)
    evidence: list[Evidence]


@dataclass
class Narrative:
    llm_ok: bool = False
    error: str | None = None
    highlights: list[Claim] = field(default_factory=list)  # 주간 핵심 성과 요약
    # goal_id → 이 기간 작업이 KPI 가설의 어느 단계인지. 가설 자체는 등록된 것을 그대로 보여준다.
    relations: dict[int, str] = field(default_factory=dict)
    impacts: dict[int, list[Claim]] = field(default_factory=dict)  # goal_id → 주요 수행 (평가)
    priorities: list[PriorityLine] = field(default_factory=list)
    agenda: list[Claim] = field(default_factory=list)
    review: list[Claim] = field(default_factory=list)  # 성과 리뷰 초안 (평가)
    dropped: list[dict[str, Any]] = field(default_factory=list)  # 검증에서 버린 것
    # 2차 검증: None = 검증할 문장 없음, True = 검증함, False = 검증 호출 실패
    verified: bool | None = None
    # 효과 단정으로 문장이 빠진 리뷰 강점·기여 문단. 고쳐 쓰기 대상
    repairs: list["ReviewRepair"] = field(default_factory=list, repr=False)
    # 관계 문장에서 LLM이 쓴 작업 부분. goal_id → (작업을 뺀 문장, 작업 문장)
    relation_work: dict[int, tuple[str, str]] = field(default_factory=dict, repr=False)


# ---------- 문장 검증 ----------

_SENTENCE = re.compile(r"(?<=[.!?。])\s+|\n+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_QUOTED = re.compile(r"[\"“”'‘’「」『』]([^\"“”'‘’「」『』]*)[\"“”'‘’「」『』]")
_QUOTE_CHARS = re.compile(r"[\"“”‘’「」『』]")  # 작은따옴표(')는 문장 안에서 흔해 짝만 본다
_ITEM_REF = re.compile(r"#\s*\d|\b(?:item|id)\s*[=:]?\s*\d", re.IGNORECASE)
_PERCENT = re.compile(r"%|퍼센트|프로\b")


def clean_text(text: str, names: list[str], sources: list[str]) -> tuple[str, list[str]]:
    """허용되지 않는 숫자·인용이 있는 문장을 뺀다. (남은 글, 버린 문장들)"""
    allowed = "\n".join(names + sources)
    kept, dropped = [], []
    for sentence in (s.strip() for s in _SENTENCE.split(text.strip())):
        if not sentence:
            continue
        if _bad_sentence(sentence, names, allowed):
            dropped.append(sentence)
        else:
            kept.append(sentence)
    return " ".join(kept), dropped


def _bad_sentence(sentence: str, names: list[str], allowed: str) -> bool:
    if _ITEM_REF.search(sentence):
        return True
    # 이름(목표·KPI·완료 기준)은 숫자나 따옴표가 있어도 그대로 쓸 수 있다.
    rest = sentence
    for name in sorted(names, key=len, reverse=True):
        if name:
            rest = rest.replace(name, "\x00")
    for inner in _QUOTED.findall(rest):
        if inner.strip() not in ("\x00", ""):
            return True  # 이름이 아닌 것을 따옴표로 인용했다
    rest = _QUOTED.sub("\x00", rest)
    if _QUOTE_CHARS.search(rest):
        return True
    if _PERCENT.search(rest) and not _PERCENT.search(allowed):
        return True
    allowed_numbers = set(_NUMBER.findall(allowed))
    return any(num not in allowed_numbers for num in _NUMBER.findall(rest))


# 결과를 단정하는 표현. 작업 서술("로직을 개선했습니다")과 헷갈리는 능동형 개선·강화는
# 결과 명사(경험, 효율성, 품질 등)에 붙었을 때만 효과로 본다.
_OUTCOME = (
    "경험|만족도|이해도|효율성|효율|생산성|품질|안정성|신뢰성|신뢰도|사용성|재사용성|편의성|"
    "접근성|가독성|실용성|일관성|확장성|유지보수성|성능|협업|소통|커뮤니케이션|참여도|리텐션|"
    "전환율|완성도"
)
# 결과 명사와 동사 사이에 "을 동시에", "과 품질을 크게"처럼 몇 글자가 끼어도 잡는다.
_EFFECT = re.compile(
    rf"({_OUTCOME})[^.!?。,]{{0,10}}?(개선|강화|향상|높|증대|제고|끌어올)"
    r"|(향상|증가|상승|감소|하락|단축|절감|해소|극대화|최소화)\s*(되었|됐|되어|시켰|하였|했)"
    r"|(개선|강화)\s*(되었|됐|되어|시켰)"
    r"|(높아|낮아|좋아|빨라|늘어|줄어|쉬워|편해|원활해)\s*(졌|짐)"
    r"|(높였|낮췄|줄였|늘렸|끌어올렸)"
    r"|(줄어들었|늘어났|줄어든|늘어난|높아진|낮아진|향상된|감소한|증가한|단축된)"
    r"|기여\s*(했|하였|해\s*왔|하며|하고|함)"
    r"|효과\s*(를|가)?\s*(거두|거뒀|냈|보였|있었)"
    r"|도움\s*(이|을)\s*(됐|되었|주었|줬)"
    r"|성공적"
    r"|해결\s*(했|하였|됐|되었|함|해\s*냈|해냈)|(풀었|풀어냈)"
)
# 효과 표현 바로 뒤에 붙은 기대·목적 표현("향상을 위해", "높아질 것으로 기대")은 단정이 아니다.
_HEDGE = re.compile(
    r"기대|가설|예상|목표|위해|위한|위하여|하고자|하려|것으로|예정|계획|전망|가능성|할 것"
)
_HEDGE_WINDOW = 12  # 효과 표현 끝에서 이 글자 수 안에 있어야 그 효과를 꾸미는 것으로 본다


def _effect_supported(
    m: re.Match[str], sentence: str, source_text: str, improved_kpis: list[str]
) -> bool:
    if _HEDGE.search(sentence[m.start() : m.end() + _HEDGE_WINDOW]):
        return True
    if m.group(0)[:2] in source_text:  # 일지 원문에 같은 표현이 있다
        return True
    return any(k and k in sentence for k in improved_kpis)  # 기간 중 개선된 KPI를 가리킨다


def drop_effects(text: str, sources: list[str], improved_kpis: list[str]) -> tuple[str, list[str]]:
    """확인되지 않은 효과를 단정한 문장을 뺀다. (남은 글, 버린 문장들)

    효과 표현이 모두 다음 중 하나여야 남긴다: 바로 뒤에 기대·목적 표현이 붙음, 근거 원문에 같은
    표현이 있음, 문장이 기간 중 개선된 KPI를 이름으로 가리킴.
    """
    source_text = "\n".join(sources)
    kept, dropped = [], []
    for sentence in (s.strip() for s in _SENTENCE.split(text.strip())):
        if not sentence:
            continue
        ok = all(
            _effect_supported(m, sentence, source_text, improved_kpis)
            for m in _EFFECT.finditer(sentence)
        )
        (kept if ok else dropped).append(sentence)
    return " ".join(kept), dropped


# ---------- 입력 ----------

_TREND_WORD = {Trend.IMPROVED: "개선", Trend.WORSENED: "악화", Trend.FLAT: "변화 없음"}
_TYPE_WORD = {
    "done": "수행",
    "plan": "계획",
    "blocker": "어려움",
    "other": "기타",
    "resolution": "해결 기록",
}


def _goal_names(facts: ReportFacts) -> list[str]:
    names = []
    for g in facts.goals:
        names.append(g.title)
        names += [k.name for k in g.kpis]
        names += [c.title for c in g.criteria]
        if g.company_title:
            names.append(g.company_title)
    return names


def _goal_sources(facts: ReportFacts, goal_id: int) -> list[str]:
    """관계 문장에서 쓸 수 있는 사용자 입력 문장: 가설, 완료 기준 요약."""
    g = next(g for g in facts.goals if g.goal_id == goal_id)
    return [k.hypothesis for k in g.kpis if k.hypothesis] + [g.done_criteria or ""]


def _item_goals(facts: ReportFacts) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for g in facts.goals:
        for _, evs in g.done_by_date:
            for e in evs:
                out.setdefault(e.item_id, []).append(g.title)
    return out


def build_input(facts: ReportFacts) -> str:
    """LLM 입력. 숫자(작업일, KPI 값, 날짜)는 넣지 않는다."""
    item_goals = _item_goals(facts)
    lines = [f"[대상] {facts.user_name}", f"[기간] {_kind_word(facts)}", "", "[목표]"]
    for g in facts.goals:
        kind = "정량" if g.kind == "quantitative" else "정성"
        active = "활동 있음" if g.period_days else "활동 없음"
        lines.append(f"- goal_id={g.goal_id} | {g.title} | {kind} 목표 | 이번 기간 {active}")
        if g.done_criteria:
            lines.append(f"  완료 기준: {g.done_criteria}")
        for k in g.kpis:
            role = "측정 대상" if k.role == "measured" else "기여 대상"
            hyp = f" | 가설: {k.hypothesis}" if k.hypothesis else ""
            lines.append(f"  KPI: {k.name} ({role}, 기간 중 {_TREND_WORD[k.trend]}){hyp}")
        for c in g.criteria:
            lines.append(f"  완료 기준 항목: {c.title} (상태: {c.status.value})")
    lines += ["", "[인정된 수행 항목] (확정 연결된 수행 항목. 성과 근거로 쓸 수 있다)"]
    for e in facts.recognized_evidence.values():
        lines.append(
            f"- item_id={e.item_id} | {', '.join(item_goals.get(e.item_id, []))} | {e.quote}"
        )
    if facts.blockers:
        lines += ["", "[막힌 점과 해결 기록] (작업일·성과에 들어가지 않는다)"]
        for b in facts.blockers:
            state = "해결 기록 있음" if b.solution else "해결 기록 없음 = 미해결"
            lines.append(f"- item_id={b.evidence.item_id} | 막힌 점 ({state}) | {b.evidence.quote}")
            if b.solution:
                lines.append(f"  item_id={b.solution.item_id} | 해결 기록 | {b.solution.quote}")
    paired = {b.evidence.item_id for b in facts.blockers} | set(facts.resolution_evidence)
    others = [
        e for i, e in facts.all_items.items() if i not in facts.recognized and i not in paired
    ]
    if others:
        lines += ["", "[그 밖의 항목] (계획·확인 대기 등. 성과 근거로는 쓰지 않는다)"]
        for e in others:
            lines.append(f"- item_id={e.item_id} | {_TYPE_WORD[e.item_type.value]} | {e.quote}")
    if facts.period.kind == PeriodKind.WEEK and facts.stalled_plans:
        lines += ["", "[미뤄진 계획] (계획에 적었지만 수행 기록이 없다. 리포트가 따로 적는다)"]
        lines += [f"- {sp.text}" for sp in facts.stalled_plans]
    if facts.period.kind == PeriodKind.WEEK:
        lines += ["", "[다음 주 우선순위 후보]"]
        source_word = {"plan": "계획", "idle": "활동 없는 목표", "pending": "확인 대기 연결"}
        for c in facts.priority_candidates():
            lines.append(f"- key={c.key} | {source_word[c.source]} | {c.text}")
    return "\n".join(lines)


def _kind_word(facts: ReportFacts) -> str:
    return {PeriodKind.WEEK: "한 주", PeriodKind.QUARTER: "분기", PeriodKind.HALF: "반기"}[
        facts.period.kind
    ]


_RULES = """\
[규칙]
- 숫자를 쓰지 않는다. 작업일, 횟수, 비율, KPI 값, 날짜, 개수를 문장에 넣지 않는다.
  숫자는 리포트에 따로 들어간다.
- 일지 원문을 따옴표로 인용하지 않는다. 근거는 item_id로만 고른다. 원문은 서버가 붙인다.
- 문장에 item_id, goal_id, key 같은 식별자를 쓰지 않는다.
- 입력에 없는 사실을 지어내지 않는다. 확인할 수 없으면 쓰지 않는다.
- 막힌 점은 해결 기록이 있을 때만 해결했다고 쓴다. 해결 기록이 없는 막힌 점은 미해결이다.
  해결 기록은 작업일·성과(수행 항목)가 아니다.
- 효과·결과는 KPI 방향(개선/악화/변화 없음)으로 확인된 것만 단정한다.
  확인되지 않은 효과(이해도 향상, 만족도 상승 등)는 '기대한다'로 쓰거나 쓰지 않는다.
- 한국어 존댓말(~습니다)로 짧게 쓴다."""

_RELATION_GUIDE = """\
- goal_relations: KPI가 있는 목표마다 한 줄. stage는 이 기간 작업이 그 목표의 KPI 가설에서
  어느 단계인지 고른다.
  준비(실험·작업 준비), 실행(작업 진행 중), 적용(결과를 배포·적용함), 활동 없음.
  work는 그 단계에 해당하는 이 기간의 작업을 한 문장(~했습니다)으로 쓴다. 없으면 빈 문자열.
  가설과 인과관계는 서버가 등록된 가설로 붙이므로 쓰지 않는다. 효과도 쓰지 않는다."""

WEEKLY_SYSTEM = f"""\
너는 직원의 한 주 업무일지를 읽고 개인 주간 리포트의 문장을 쓴다.

[쓸 것]
- highlights: 이번 주 핵심 성과. did는 무엇을 했는지 한 문장(~했습니다)이다.
  효과·평가·의미는 쓰지 않고 한 일만 쓴다. 근거 item_ids는 [인정된 수행 항목]에서만 고른다.
{_RELATION_GUIDE}
- priorities: [다음 주 우선순위 후보]를 묶고 순서를 정해 정리한다. 새 후보를 만들지 않는다.
  candidate_keys에는 후보의 key를 넣는다. 후보에 없는 일을 덧붙이지 않는다.
  KPI 현재값과 달성률은 리포트에 숫자로 이미 들어간다.
  "수치를 확인·점검한다" 같은 문장을 쓰지 않는다.
- agenda: 1on1에서 이야기할 주제. 어려움, 확인 대기, 활동 없는 목표, 성과를 근거로 제안한다.
  근거 item_ids 또는 goal_ids를 하나 이상 넣는다.
  [미뤄진 계획]은 리포트가 횟수와 날짜를 따로 적으므로 agenda에 다시 쓰지 않는다.
  "확인하면 좋겠습니다"처럼 흐린 말 대신 무엇이 걸려 있는지 사실을 먼저 쓴다.

{_RULES}"""

EVALUATION_SYSTEM = f"""\
너는 직원의 분기 또는 반기 업무일지를 읽고 평가 근거 패키지의 문장을 쓴다.

[쓸 것]
- goal_impacts: 목표마다 actions에 이 기간의 주요 수행을 한 문장(~했습니다)씩 쓴다.
  효과·평가·의미는 쓰지 않고 한 일만 쓴다. item_ids는 그 목표의 [인정된 수행 항목]에서만 고른다.
{_RELATION_GUIDE}
- review: 성과 리뷰 초안 문단. aspect는 강점, 기여, 보완 중 하나다.
  강점·기여 문단은 기간 전체를 종합해 쓰고 근거 item_ids를 [인정된 수행 항목]에서 고른다.
  막힌 문제를 해결한 일을 쓰려면 [막힌 점과 해결 기록]의 '해결 기록' item_id를 근거로 고른다.
  강점은 일한 방식(꾸준히, 여러 목표를 병행하며, 피드백을 바로 반영해, 원인을 분석한 뒤 등),
  기여는 어떤 목표에서 무엇을 맡아 했는지를 쓴다. 그 일이 낳은 효과는 쓰지 않는다.
  좋은 예: "리뷰 피드백을 받은 장을 바로 고치며 가이드 초안을 이어서 썼습니다."
  나쁜 예: "가이드의 실용성을 높였습니다." (확인되지 않은 효과)
  보완 문단은 활동 없는 목표, 남은 완료 기준처럼 다음 기간에 할 일을 쓴다.
  goal_impacts 문장을 반복하지 않는다.

{_RULES}"""


def _array(items: dict[str, Any], max_items: int) -> dict[str, Any]:
    """maxItems가 없으면 모델이 같은 ID를 끝없이 반복하다 토큰 한도에서 잘리는 일이 있다."""
    return {"type": "array", "items": items, "maxItems": max_items}


def _object(**props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props)}


_TEXT = {"type": "string"}
_GOAL_ID = {"type": "integer"}
_IDS = _array({"type": "integer"}, MAX_IDS)
_MAX_GOAL_ROWS = 12
_ACTION = _object(did=_TEXT, item_ids=_IDS)
_RELATION = _object(
    goal_id=_GOAL_ID,
    stage={"type": "string", "enum": list(STAGES)},
    work=_TEXT,
)

WEEKLY_SCHEMA = _object(
    highlights=_array(_ACTION, MAX_CLAIMS),
    goal_relations=_array(_RELATION, _MAX_GOAL_ROWS),
    priorities=_array(
        _object(text=_TEXT, candidate_keys=_array({"type": "string"}, MAX_IDS)), MAX_CLAIMS
    ),
    agenda=_array(_object(text=_TEXT, item_ids=_IDS, goal_ids=_array(_GOAL_ID, 3)), MAX_CLAIMS),
)

EVALUATION_SCHEMA = _object(
    goal_impacts=_array(
        _object(goal_id=_GOAL_ID, actions=_array(_ACTION, MAX_IMPACT_ACTIONS)), _MAX_GOAL_ROWS
    ),
    goal_relations=_array(_RELATION, _MAX_GOAL_ROWS),
    review=_array(
        _object(aspect={"type": "string", "enum": list(REVIEW_ASPECTS)}, text=_TEXT, item_ids=_IDS),
        4,
    ),
)


# ---------- 검증 ----------


def _rows(out: dict[str, Any], key: str) -> list[dict[str, Any]]:
    rows = out.get(key)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _ints(value: Any) -> list[int]:
    """정수만, 중복 없이, 앞에서부터 MAX_IDS개."""
    if not isinstance(value, list):
        return []
    ints = [v for v in value if isinstance(v, int) and not isinstance(v, bool)]
    return list(dict.fromkeys(ints))[:MAX_IDS]


def _str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


class _Validator:
    def __init__(self, facts: ReportFacts, n: Narrative) -> None:
        self.facts, self.n = facts, n
        self.names = _goal_names(facts)
        self.goals = {g.goal_id: g for g in facts.goals}
        self.improved = [k.name for g in facts.goals for k in g.kpis if k.trend == Trend.IMPROVED]
        self.effect_dropped: list[str] = []

    def drop(self, section: str, reason: str, value: Any) -> None:
        self.n.dropped.append({"section": section, "reason": reason, "value": value})

    def pick_items(
        self, section: str, ids: list[int], allowed: dict[int, Evidence]
    ) -> list[Evidence]:
        picked = []
        for i in ids:
            if i in allowed:
                picked.append(allowed[i])
            else:
                self.drop(section, "고를 수 없는 항목 ID", i)
        return picked

    def text(self, section: str, raw: Any, sources: list[str]) -> str:
        text = _str(raw)
        if len(text) > MAX_TEXT:
            self.drop(section, "너무 긴 문장", text[:80])
            return ""
        kept, dropped = clean_text(text, self.names, sources)
        for s in dropped:
            self.drop(section, "숫자·인용·식별자가 들어간 문장", s)
        kept, dropped = drop_effects(kept, sources, self.improved)
        for s in dropped:
            self.drop(section, "확인되지 않은 효과 단정", s)
        self.effect_dropped = dropped  # 리뷰 문단 고쳐 쓰기에 쓴다
        return kept

    def sentence(self, section: str, raw: Any, sources: list[str]) -> str:
        """한 문장만. 검증을 통과한 첫 문장을 쓰고 나머지는 버린다."""
        text = _str(raw)
        if len(text) > MAX_ACTION:
            self.drop(section, "너무 긴 문장", text[:80])
            return ""
        kept = [s for s in _SENTENCE.split(self.text(section, text, sources)) if s.strip()]
        for extra in kept[1:]:
            self.drop(section, "한 문장 초과", extra)
        return kept[0].strip() if kept else ""

    def actions(
        self, section: str, rows: list[dict[str, Any]], allowed: dict[int, Evidence], limit: int
    ) -> list[Claim]:
        """ "무엇을 했다" 한 문장 + 근거. 근거가 없으면 버린다."""
        out: list[Claim] = []
        for row in rows[:limit]:
            evs = self.pick_items(section, _ints(row.get("item_ids")), allowed)
            if not evs:
                self.drop(section, "근거 항목 없음", row.get("did"))
                continue
            text = self.sentence(section, row.get("did"), [e.quote for e in evs])
            if text and text not in {c.text for c in out}:
                out.append(Claim(text, evs))
        return out

    def relation(self, section: str, row: dict[str, Any]) -> None:
        """LLM은 단계와 작업 한 문장만 고른다. 인과(가설)는 등록된 가설을 렌더링에서 붙인다."""
        gid, stage = row.get("goal_id"), row.get("stage")
        g = self.goals.get(gid)
        if g is None:
            self.drop(section, "고를 수 없는 목표", gid)
            return
        if not g.kpis:
            self.drop(section, "KPI가 없는 목표", gid)
            return
        if stage not in STAGES:
            self.drop(section, "알 수 없는 단계", stage)
            return
        if g.period_days and stage == "활동 없음":
            self.drop(section, "활동이 있는데 활동 없음으로 씀", gid)
            return
        if gid in self.n.relations:
            return  # 목표마다 한 줄
        when = _PERIOD_WORD[self.facts.period.kind]
        if not g.period_days:  # 활동이 없으면 LLM이 고른 단계와 상관없이 그 사실만 쓴다
            self.n.relations[gid] = f"{when}는 관련 활동이 없습니다."
            return
        own = [e.quote for _, evs in g.done_by_date for e in evs]
        work = self.sentence(section, row.get("work"), own + _goal_sources(self.facts, gid))
        line = f"{when}는 {stage} 단계입니다."
        if work:
            self.n.relation_work[gid] = (line, work)
        self.n.relations[gid] = f"{line} {work}" if work else line


def validate_weekly(facts: ReportFacts, out: dict[str, Any]) -> Narrative:
    n = Narrative(llm_ok=True)
    v = _Validator(facts, n)
    recognized = facts.recognized_evidence
    n.highlights = v.actions("highlights", _rows(out, "highlights"), recognized, MAX_CLAIMS)
    _relations(v, out)

    cands = {c.key: c for c in facts.priority_candidates()}
    for row in _rows(out, "priorities")[:MAX_CLAIMS]:
        keys = row.get("candidate_keys") if isinstance(row.get("candidate_keys"), list) else []
        picked = [cands[k] for k in dict.fromkeys(keys) if isinstance(k, str) and k in cands]
        if not picked:
            v.drop("priorities", "후보가 아닌 우선순위", row.get("text"))
            continue
        text = v.text("priorities", row.get("text"), [c.text for c in picked])
        n.priorities.append(PriorityLine(text, picked))

    for row in _rows(out, "agenda")[:MAX_CLAIMS]:
        evs = v.pick_items("agenda", _ints(row.get("item_ids")), facts.all_items)
        gids = [g for g in dict.fromkeys(_ints(row.get("goal_ids"))) if g in v.goals]
        if not evs and not gids:
            v.drop("agenda", "근거 항목·목표 없음", row.get("text"))
            continue
        text = v.text("agenda", row.get("text"), [e.quote for e in evs])
        if text:
            n.agenda.append(Claim(text, evs, [v.goals[g].title for g in gids]))
    return n


def _relations(v: _Validator, out: dict[str, Any]) -> None:
    for row in _rows(out, "goal_relations"):
        v.relation("goal_relations", row)


def validate_evaluation(facts: ReportFacts, out: dict[str, Any]) -> Narrative:
    n = Narrative(llm_ok=True)
    v = _Validator(facts, n)
    for row in _rows(out, "goal_impacts"):
        gid = row.get("goal_id")
        if gid not in v.goals or gid in n.impacts:
            v.drop("goal_impacts", "고를 수 없거나 중복된 목표", gid)
            continue
        g = v.goals[gid]
        own = {e.item_id: e for _, evs in g.done_by_date for e in evs}  # 그 목표의 인정 항목만
        actions = _rows(row, "actions")
        claims = v.actions("goal_impacts", actions, own, MAX_IMPACT_ACTIONS)
        if claims:
            n.impacts[gid] = claims
    _relations(v, out)

    impacts = {_norm(c.text) for claims in n.impacts.values() for c in claims}
    for row in _rows(out, "review")[:4]:
        aspect = row.get("aspect")
        if aspect not in REVIEW_ASPECTS:
            v.drop("review", "알 수 없는 문단 종류", aspect)
            continue
        solved = facts.resolution_evidence
        allowed = {
            **facts.recognized_evidence,
            **{i: b.solution for i, b in solved.items() if b.solution},
        }
        evs = v.pick_items("review", _ints(row.get("item_ids")), allowed)
        if aspect != "보완" and not evs:  # 강점·기여는 근거가 있어야 한다
            v.drop("review", "근거 항목 없음", row.get("text"))
            continue
        text = v.text("review", row.get("text"), _review_sources(facts, evs))
        if text and _norm(text) in impacts:
            v.drop("review", "임팩트 요약과 같은 문단", text[:80])
            continue
        if aspect != "보완" and v.effect_dropped:
            n.repairs.append(ReviewRepair(aspect, text, list(v.effect_dropped), evs))
        elif text:
            n.review.append(Claim(text, evs, label=aspect))
    for r in n.repairs:  # 고쳐 쓰기 전에도 남은 부분은 보여준다
        if r.kept:
            n.review.append(Claim(r.kept, r.evidence, label=r.aspect))
    _sort_review(n)
    return n


def _review_sources(facts: ReportFacts, evs: list[Evidence]) -> list[str]:
    """리뷰 문단의 근거 원문. 해결 기록을 골랐으면 그 막힌 점도 넣어 '해결'을 쓸 수 있게 한다."""
    solved = facts.resolution_evidence
    out = [e.quote for e in evs]
    out += [
        f"해결한 막힌 점: {solved[e.item_id].evidence.quote}" for e in evs if e.item_id in solved
    ]
    return out


def _sort_review(n: Narrative) -> None:
    n.review.sort(key=lambda c: REVIEW_ASPECTS.index(c.label))


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


# ---------- 리뷰 고쳐 쓰기 ----------

REPAIR_SYSTEM = """\
너는 성과 리뷰 초안의 문장을 고쳐 쓴다. 각 문장에서 근거로 확인되지 않은 효과·평가 표현
(높였다, 개선했다, 향상, 기여했다, 성공적, 효율, 품질, 안정성 등)을 빼고, 근거에 있는 한 일과
일한 방식만 남겨 한 문장(~했습니다)으로 다시 쓴다.
- 새 사실, 숫자, 따옴표 인용, 식별자를 더하지 않는다.
- 효과를 '위해', '기대' 같은 말로 바꿔 남기지 않는다. 효과는 빼기만 한다.
- 남길 한 일이 없으면 text를 빈 문자열로 둔다.
모든 id에 하나씩 답한다."""

REPAIR_REASON = "고쳐 쓴 문장도 검증 통과 못 함"


def repair_review(facts: ReportFacts, n: Narrative, llm: LLM) -> None:
    """효과 단정으로 빠진 리뷰 강점·기여 문장을 효과 없이 고쳐 써서 문단에 다시 넣는다.

    실패하면 규칙을 통과한 부분만 남은 그대로 둔다.
    """
    jobs = [(r, s) for r in n.repairs for s in r.removed]
    if not jobs:
        return
    lines = ["[고쳐 쓸 문장]"]
    for i, (r, sentence) in enumerate(jobs, 1):
        lines.append(f"- id={i} | {r.aspect} | 문장: {sentence}")
        lines.append("  근거:")
        lines += [f"  · {e.quote}" for e in r.evidence] or ["  · (없음)"]
    schema = _object(rewrites=_array(_object(id={"type": "integer"}, text=_TEXT), len(jobs)))
    with langfuse().start_as_current_observation(
        name="report-review-repair", as_type="chain", input={"sentences": len(jobs)}
    ) as span:
        try:
            out = llm.complete_json(REPAIR_SYSTEM, "\n".join(lines), schema)
        except Exception as e:  # 고쳐 쓰기가 실패해도 남은 부분으로 리포트를 만든다.
            logger.warning("리뷰 고쳐 쓰기 실패 user=%s: %s", facts.user_id, e)
            span.update(level="ERROR", status_message=str(e))
            return
    rewrites: dict[int, str] = {}
    for row in _rows(out if isinstance(out, dict) else {}, "rewrites"):
        i = row.get("id")
        if isinstance(i, int) and 1 <= i <= len(jobs) and i - 1 not in rewrites:
            rewrites[i - 1] = _str(row.get("text"))

    v = _Validator(facts, n)
    fixed: dict[int, list[str]] = {}  # repairs 순서 → 고쳐 쓴 문장들
    for i, (r, _) in enumerate(jobs):
        raw = rewrites.get(i, "")
        if not raw:
            continue
        before = len(n.dropped)
        text = v.text("review", raw, _review_sources(facts, r.evidence))
        for d in n.dropped[before:]:
            d["reason"] = f"{REPAIR_REASON}: {d['reason']}"
        if text:
            fixed.setdefault(n.repairs.index(r), []).append(text)
    if not fixed:
        return
    impacts = {_norm(c.text) for claims in n.impacts.values() for c in claims}
    for idx, texts in fixed.items():
        r = n.repairs[idx]
        text = " ".join(t for t in [r.kept, *texts] if t)
        if _norm(text) in impacts:
            continue
        old = next((c for c in n.review if c.label == r.aspect and c.text == r.kept), None)
        if old is not None:
            n.review.remove(old)
        n.review.append(Claim(text, r.evidence, label=r.aspect))
    _sort_review(n)


# ---------- 2차 검증 ----------

VERIFY_SYSTEM = """\
너는 리포트 문장 검수자다. 각 문장이 그 문장과 함께 주어진 [근거]만으로 뒷받침되는지 판정한다.
- 근거의 작업을 요약하거나 바꿔 말하거나 여러 작업을 묶은 문장은 supported=true.
- 기대, 가설, 계획, 다음에 할 일, 목적("~을 위해")으로 쓴 문장은 true.
- 근거에 없는 작업, 효과(향상, 만족, 감소, 해결 등), 평가(훌륭함, 성공적 등)를 단정하면 false.
- 판단이 어려우면 false.
문장 id마다 reason에 판단 이유를 한 문장으로 먼저 쓰고 supported를 정한다. 모든 id에 답한다."""


VERIFY_REASON = "2차 검증: 근거로 확인되지 않음"


@dataclass(frozen=True)
class _Unit:
    section: str
    sentence: str
    sources: tuple[str, ...]
    shared: bool = False  # [기간 전체 근거]를 근거로 쓴다


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text) if s.strip()]


def _overview(facts: ReportFacts) -> list[str]:
    """리뷰 보완 문단이 기댈 수 있는 사실: 목표 활동 여부, 완료 기준 상태, KPI 방향."""
    lines = []
    for g in facts.goals:
        lines.append(f"목표 {g.title}: 이번 기간 {'활동 있음' if g.period_days else '활동 없음'}")
        lines += [f"완료 기준 {c.title}: {c.status.value}" for c in g.criteria]
        lines += [f"KPI {k.name}: 기간 중 {_TREND_WORD[k.trend]}" for k in g.kpis]
    for b in facts.blockers:
        if b.solution:
            lines.append(f"해결한 막힌 점: {b.evidence.quote} → 해결: {b.solution.quote}")
        else:
            lines.append(f"미해결 막힌 점: {b.evidence.quote}")
    return lines


class _Checker:
    def __init__(self, shared: list[str]) -> None:
        self.units: list[_Unit] = []
        self.shared = shared  # 리뷰처럼 기간 전체를 보는 문장의 근거. 프롬프트에 한 번만 넣는다

    def add(
        self, section: str, sentences: list[str], sources: list[str], *, shared: bool = False
    ) -> list[int]:
        start = len(self.units)
        self.units += [_Unit(section, s, tuple(sources), shared) for s in sentences]
        return list(range(start, len(self.units)))

    def claims(self, section: str, claims: list[Claim]) -> list[list[int]]:
        return [
            self.add(section, _sentences(c.text), [e.quote for e in c.evidence]) for c in claims
        ]

    def prompt(self) -> str:
        lines = []
        if any(u.shared for u in self.units):
            lines += ["[기간 전체 근거]", *[f"· {src}" for src in self.shared if src], ""]
        lines.append("[판정할 문장]")
        for i, u in enumerate(self.units, 1):
            lines.append(f"- id={i} | 문장: {u.sentence}")
            if u.shared:
                lines.append("  근거: [기간 전체 근거]")
                continue
            lines.append("  근거:")
            lines += [f"  · {src}" for src in u.sources if src] or ["  · (없음)"]
        return "\n".join(lines)

    def schema(self) -> dict[str, Any]:
        # 이유를 먼저 쓰게 하면 8B 모델의 판정이 더 정확하다.
        verdict = _object(id={"type": "integer"}, reason=_TEXT, supported={"type": "boolean"})
        return _object(verdicts=_array(verdict, len(self.units)))

    def rejected(self, out: Any) -> dict[int, str]:
        """명시적으로 supported=false라고 답한 문장 번호(0부터) → 이유. 답이 없는 문장은 남긴다."""
        bad: dict[int, str] = {}
        for row in _rows(out if isinstance(out, dict) else {}, "verdicts"):
            i = row.get("id")
            if row.get("supported") is False and isinstance(i, int) and 1 <= i <= len(self.units):
                bad[i - 1] = _str(row.get("reason"))[:200]
        return bad


def _keep(
    claims: list[Claim], ids: list[list[int]], chk: _Checker, bad: dict[int, str]
) -> list[Claim]:
    out = []
    for c, unit_ids in zip(claims, ids, strict=True):
        if not unit_ids:  # 판정하지 않은 문단은 그대로
            out.append(c)
            continue
        kept = [chk.units[i].sentence for i in unit_ids if i not in bad]
        if kept:
            out.append(replace(c, text=" ".join(kept)))
    return out


def verify_narrative(facts: ReportFacts, n: Narrative, llm: LLM) -> None:
    """규칙 검증을 통과한 문장을 LLM에 다시 판정받아, 근거로 뒷받침되지 않는 문장을 뺀다.

    우선순위·1on1 아젠다·리뷰 보완 문단은 다음에 할 일을 제안하는 글이라 판정하지 않는다.
    (8B 모델이 계획 문장을 "근거에 없는 작업"으로 잘못 거부한다. 규칙 검증은 이미 거쳤다)
    """
    # 리뷰는 기간 전체를 종합하므로 기간의 인정 항목 전체와 목표 현황을 근거로 준다.
    period_quotes = [e.quote for e in facts.recognized_evidence.values()]
    chk = _Checker(period_quotes + _overview(facts))
    highlight_ids = chk.claims("highlights", n.highlights)
    impact_ids = {gid: chk.claims("goal_impacts", cs) for gid, cs in n.impacts.items()}
    review_ids = [
        [] if c.label == "보완" else chk.add("review", _sentences(c.text), [], shared=True)
        for c in n.review
    ]
    goals = {g.goal_id: g for g in facts.goals}
    work_ids = {
        gid: chk.add(
            "goal_relations", [work], [e.quote for _, evs in goals[gid].done_by_date for e in evs]
        )[0]
        for gid, (_, work) in n.relation_work.items()
    }
    if not chk.units:
        return
    with langfuse().start_as_current_observation(
        name="report-verify", as_type="chain", input={"sentences": len(chk.units)}
    ) as span:
        try:
            bad = chk.rejected(llm.complete_json(VERIFY_SYSTEM, chk.prompt(), chk.schema()))
        except Exception as e:  # 2차 검증이 실패해도 규칙 검증을 거친 문장은 쓴다.
            logger.warning("리포트 2차 검증 실패 user=%s: %s", facts.user_id, e)
            span.update(level="ERROR", status_message=str(e))
            n.verified = False
            return
        n.verified = True
        for i, why in sorted(bad.items()):
            u = chk.units[i]
            n.dropped.append(
                {"section": u.section, "reason": VERIFY_REASON, "value": u.sentence, "why": why}
            )
        span.update(output={"rejected": [chk.units[i].sentence for i in sorted(bad)]})
    if not bad:
        return
    n.highlights = _keep(n.highlights, highlight_ids, chk, bad)
    n.impacts = {
        gid: kept for gid, cs in n.impacts.items() if (kept := _keep(cs, impact_ids[gid], chk, bad))
    }
    n.review = _keep(n.review, review_ids, chk, bad)
    for gid, unit in work_ids.items():
        if unit in bad:
            n.relations[gid] = n.relation_work[gid][0]


# ---------- 호출 ----------


def report_llm() -> LLM:
    """리포트용 LLM. 입력이 길어 일지 분류보다 시간과 토큰을 넉넉히 준다."""
    return default_llm(
        timeout=settings.report_llm_timeout, max_tokens=3072, num_ctx=settings.report_llm_num_ctx
    )


def write_narrative(facts: ReportFacts, llm: LLM | None) -> Narrative:
    """LLM 문장을 만들고 검증한다. 실패하면 빈 Narrative(llm_ok=False)를 돌려준다."""
    if llm is None:
        return Narrative(error="LLM을 쓰지 않음")
    if not facts.goals and not facts.all_items:
        return Narrative(error="쓸 내용 없음")
    weekly = facts.period.kind == PeriodKind.WEEK
    system, schema = (
        (WEEKLY_SYSTEM, WEEKLY_SCHEMA) if weekly else (EVALUATION_SYSTEM, EVALUATION_SCHEMA)
    )
    validate = validate_weekly if weekly else validate_evaluation
    prompt = build_input(facts)
    with langfuse().start_as_current_observation(
        name="report-narrative",
        as_type="chain",
        input={"user_id": facts.user_id, "period": facts.period.label, "prompt": prompt},
    ) as span:
        try:
            out = llm.complete_json(system, prompt, schema)
            narrative = validate(facts, out if isinstance(out, dict) else {})
        except Exception as e:  # LLM이 어떤 이유로 실패해도 리포트는 만든다.
            logger.warning("리포트 문장 생성 실패 user=%s: %s", facts.user_id, e)
            span.update(level="ERROR", status_message=str(e))
            return Narrative(error=str(e) or type(e).__name__)
        if not weekly:
            repair_review(facts, narrative, llm)
        verify_narrative(facts, narrative, llm)
        span.update(metadata={"dropped": narrative.dropped, "verified": narrative.verified})
        if narrative.dropped:
            span.update(level="WARNING", status_message=f"검증에서 {len(narrative.dropped)}건 버림")
        return narrative
