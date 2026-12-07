"""리포트 문장 (로컬 LLM). LLM은 문장만 쓰고, 숫자와 인용 원문은 만들지 않는다.

- 입력에는 숫자를 넣지 않는다. KPI는 이름·가설·방향(개선/악화/변화 없음)만 준다.
- LLM은 근거로 쓸 항목 ID(또는 후보 키, 목표 ID)를 고른다. 서버가 이 리포트에서 고를 수 있는
  ID인지 확인하고, 인용문은 facts.py가 raw_text[start:end]로 자른 것을 붙인다.
- 문장 검증: 숫자는 목표·KPI·완료 기준 이름이나 그 문장이 근거로 고른 원문에 있는 것만 허용한다.
  따옴표 인용(이름 제외), 항목 ID 표기가 있는 문장은 버린다.
- 효과 검증: "높아졌다, 향상시켰다, 기여했다"처럼 결과를 단정한 문장은 근거 원문에 같은 표현이
  있거나, 기간 중 개선된 KPI를 문장에서 이름으로 가리킬 때만 남긴다. "기대, 가설, 위해"처럼
  기대·목적으로 쓴 문장은 남긴다.
- LLM 호출이 실패하거나 결과가 모두 검증에서 빠져도 리포트는 숫자와 근거만으로 만든다.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from app.core.config import settings
from app.core.tracing import langfuse
from app.reports.facts import Evidence, PriorityCandidate, ReportFacts
from app.reports.periods import PeriodKind
from app.services.kpis import Trend
from app.services.llm import LLM, OllamaLLM

logger = logging.getLogger("ringlog.reports")

MAX_TEXT = 400  # 한 항목 문장 최대 길이
MAX_CLAIMS = 6  # 섹션마다 최대 항목 수
MAX_IDS = 5  # 한 문장이 고르는 근거 최대 수
MAX_RELATIONS = 3  # 목표 하나에 쓰는 KPI↔목표 관계 문장 최대 수


@dataclass(frozen=True)
class Claim:
    text: str
    evidence: list[Evidence] = field(default_factory=list)
    goal_titles: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PriorityLine:
    text: str
    candidates: list[PriorityCandidate]


@dataclass
class Narrative:
    llm_ok: bool = False
    error: str | None = None
    highlights: list[Claim] = field(default_factory=list)  # 주간 핵심 성과 요약
    relations: dict[int, list[str]] = field(default_factory=dict)  # goal_id → KPI↔목표 관계 문장
    impacts: dict[int, Claim] = field(default_factory=dict)  # goal_id → 임팩트 요약 (평가)
    priorities: list[PriorityLine] = field(default_factory=list)
    agenda: list[Claim] = field(default_factory=list)
    review: list[Claim] = field(default_factory=list)  # 성과 리뷰 초안 (평가)
    dropped: list[dict[str, Any]] = field(default_factory=list)  # 검증에서 버린 것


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


# 결과를 단정하는 표현. 작업 서술("로직을 개선했습니다")과 헷갈리는 능동형 개선·강화는 뺀다.
_EFFECT = re.compile(
    r"(향상|증가|상승|감소|하락|단축|절감|해소|극대화|최소화)\s*(되었|됐|되어|시켰|하였|했)"
    r"|(개선|강화)\s*(되었|됐|되어|시켰)"
    r"|(높아|낮아|좋아|빨라|늘어|줄어|쉬워|편해|원활해)\s*(졌|짐)"
    r"|(높였|낮췄|줄였|늘렸|끌어올렸)"
    r"|(줄어들었|늘어났|줄어든|늘어난|높아진|낮아진|향상된|감소한|증가한|단축된)"
    r"|기여\s*(했|하였|해\s*왔)"
    r"|효과\s*(를|가)?\s*(거두|거뒀|냈|보였|있었)"
    r"|도움\s*(이|을)\s*(됐|되었|주었|줬)"
    r"|성공적"
)
# 기대·가설·목적으로 쓴 문장은 결과 단정이 아니다.
_HEDGE = re.compile(r"기대|가설|예상|목표로|위해|위한|위하여|것으로 보|예정|계획|전망|가능성|할 것")


def drop_effects(text: str, sources: list[str], improved_kpis: list[str]) -> tuple[str, list[str]]:
    """확인되지 않은 효과를 단정한 문장을 뺀다. (남은 글, 버린 문장들)

    남기는 경우: 기대·목적 표현이 있음, 근거 원문에 같은 효과 표현이 있음,
    기간 중 개선된 KPI를 이름으로 가리킴.
    """
    source_text = "\n".join(sources)
    kept, dropped = [], []
    for sentence in (s.strip() for s in _SENTENCE.split(text.strip())):
        if not sentence:
            continue
        m = _EFFECT.search(sentence)
        supported = (
            m is None
            or _HEDGE.search(sentence) is not None
            or m.group(0)[:2] in source_text
            or any(k and k in sentence for k in improved_kpis)
        )
        (kept if supported else dropped).append(sentence)
    return " ".join(kept), dropped


# ---------- 입력 ----------

_TREND_WORD = {Trend.IMPROVED: "개선", Trend.WORSENED: "악화", Trend.FLAT: "변화 없음"}
_TYPE_WORD = {"done": "수행", "plan": "계획", "blocker": "어려움", "other": "기타"}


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
    others = [e for i, e in facts.all_items.items() if i not in facts.recognized]
    if others:
        lines += ["", "[그 밖의 항목] (계획·어려움·확인 대기 등. 성과 근거로는 쓰지 않는다)"]
        for e in others:
            lines.append(f"- item_id={e.item_id} | {_TYPE_WORD[e.item_type.value]} | {e.quote}")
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
- 효과·결과는 KPI 방향(개선/악화/변화 없음)으로 확인된 것만 단정한다.
  확인되지 않은 효과(이해도 향상, 만족도 상승 등)는 '기대한다'로 쓰거나 쓰지 않는다.
- 한국어 존댓말(~습니다)로 짧게 쓴다."""

WEEKLY_SYSTEM = f"""\
너는 직원의 한 주 업무일지를 읽고 개인 주간 리포트의 문장을 쓴다.

[쓸 것]
- highlights: 이번 주 핵심 성과 요약. 항목마다 한두 문장.
  근거 item_ids는 [인정된 수행 항목]에서만 고른다.
- goal_relations: 목표마다 KPI와 목표의 관계를 한 문장으로 쓴다.
  KPI가 여럿이면 KPI마다 한 문장까지 쓴다.
  예: "온보딩 개선 → DAU·리텐션 개선 가설, 이번 주는 실험 준비 단계" 처럼
  가설과 이번 주 작업이 어떤 단계인지 연결한다. 활동이 없는 목표는 그 사실만 쓴다.
- priorities: [다음 주 우선순위 후보]를 묶고 순서를 정해 정리한다. 새 후보를 만들지 않는다.
  candidate_keys에는 후보의 key를 넣는다.
- agenda: 1on1에서 이야기할 주제. 어려움, 확인 대기, 활동 없는 목표, 성과를 근거로 제안한다.
  근거 item_ids 또는 goal_ids를 하나 이상 넣는다.

{_RULES}"""

EVALUATION_SYSTEM = f"""\
너는 직원의 분기 또는 반기 업무일지를 읽고 평가 근거 패키지의 문장을 쓴다.

[쓸 것]
- goal_impacts: 목표마다 impact(정성적 성과와 임팩트 요약 두세 문장)와
  relation(KPI와 목표의 인과관계 한 문장, 예: "온보딩 개선 → DAU·리텐션 개선 가설,
  실험 준비/적용 결과")을 쓴다. item_ids는 그 목표의 [인정된 수행 항목]에서만 고른다.
- review: 성과 리뷰 초안. 두세 문단. goal_impacts 문장을 반복하지 말고 기간 전체를 종합해
  강점, 기여, 다음 기간에 보완할 점(활동 없는 목표, 남은 완료 기준)을 쓴다.
  각 문단의 근거 item_ids를 [인정된 수행 항목]에서 고른다.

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

WEEKLY_SCHEMA = _object(
    highlights=_array(_object(text=_TEXT, item_ids=_IDS), MAX_CLAIMS),
    goal_relations=_array(_object(goal_id=_GOAL_ID, text=_TEXT), _MAX_GOAL_ROWS),
    priorities=_array(
        _object(text=_TEXT, candidate_keys=_array({"type": "string"}, MAX_IDS)), MAX_CLAIMS
    ),
    agenda=_array(_object(text=_TEXT, item_ids=_IDS, goal_ids=_array(_GOAL_ID, 3)), MAX_CLAIMS),
)

EVALUATION_SCHEMA = _object(
    goal_impacts=_array(
        _object(goal_id=_GOAL_ID, impact=_TEXT, relation=_TEXT, item_ids=_IDS), _MAX_GOAL_ROWS
    ),
    review=_array(_object(text=_TEXT, item_ids=_IDS), 4),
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
        return kept

    def claims(
        self, section: str, rows: list[dict[str, Any]], allowed: dict[int, Evidence],
        *, need_evidence: bool,
    ) -> list[Claim]:  # fmt: skip
        out = []
        for row in rows[:MAX_CLAIMS]:
            evs = self.pick_items(section, _ints(row.get("item_ids")), allowed)
            if need_evidence and not evs:
                self.drop(section, "근거 항목 없음", row.get("text"))
                continue
            text = self.text(section, row.get("text"), [e.quote for e in evs])
            if text:
                out.append(Claim(text, evs))
        return out

    def relation(self, section: str, gid: Any, raw: Any) -> None:
        """목표마다 MAX_RELATIONS문장까지. 같은 문장은 한 번만."""
        if gid not in self.goals:
            self.drop(section, "고를 수 없는 목표", gid)
            return
        texts = self.n.relations.setdefault(gid, [])
        text = self.text(section, raw, _goal_sources(self.facts, gid))
        if text and text not in texts and len(texts) < MAX_RELATIONS:
            texts.append(text)
        if not texts:
            del self.n.relations[gid]


def validate_weekly(facts: ReportFacts, out: dict[str, Any]) -> Narrative:
    n = Narrative(llm_ok=True)
    v = _Validator(facts, n)
    recognized = facts.recognized_evidence
    n.highlights = v.claims("highlights", _rows(out, "highlights"), recognized, need_evidence=True)
    for row in _rows(out, "goal_relations"):
        v.relation("goal_relations", row.get("goal_id"), row.get("text"))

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
        evs = v.pick_items("goal_impacts", _ints(row.get("item_ids")), own)
        impact = v.text("goal_impacts", row.get("impact"), [e.quote for e in evs])
        if impact:
            n.impacts[gid] = Claim(impact, evs)
        v.relation("goal_impacts", gid, row.get("relation"))
    review = v.claims(
        "review", _rows(out, "review"), facts.recognized_evidence, need_evidence=False
    )
    impacts = {_norm(c.text) for c in n.impacts.values()}
    for c in review:
        if _norm(c.text) in impacts:
            v.drop("review", "임팩트 요약과 같은 문단", c.text[:80])
        else:
            n.review.append(c)
    return n


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


# ---------- 호출 ----------


def report_llm() -> OllamaLLM:
    """리포트용 LLM. 입력이 길어 일지 분류보다 시간과 토큰을 넉넉히 준다."""
    return OllamaLLM(timeout=settings.report_llm_timeout, max_tokens=3072)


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
        span.update(metadata={"dropped": narrative.dropped})
        if narrative.dropped:
            span.update(level="WARNING", status_message=f"검증에서 {len(narrative.dropped)}건 버림")
        return narrative
