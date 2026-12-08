"""대화 기록 → 지표. 로컬 분석(analyze.py)과 Langfuse evaluator가 같은 함수를 쓴다.

판정 기준 (모두 규칙 기반, 사람이 정한 정답 라벨과 비교)
- 비정상 답변: 시뮬레이터가 넣은 evasive / off_topic / minimal 답.
- Agent가 비정상으로 판단함
    current : 이번 답에서 아무 항목도 저장하지 않음 (fallback 포함)
    current(LLM 단독): LLM 추출 결과가 비어 있음 (fallback이 덮기 전 모델 자체 판단)
    proposed: verdict == invalid
- 재질문: 바로 다음 질문이 방금 물은 항목(아직 빈 것)을 모두 다시 묻는다.
- 무시하고 넘어감: 다음 질문에 방금 물은 항목이 하나도 없다(또는 대화를 끝냄).
- 오염 저장: 비정상 답에서 어떤 값이든 저장함.
- 불필요한 재질문: 정상(완전한) 답에 들어 있던 항목을 다음 질문에서 다시 묻는다.
- 환각(엔티티): 저장한 값에 있는 숫자·영문 토큰이 사용자 답(+카드 제목)에 없다.
- 환각(저지지): 저장한 값의 글자 bigram 중 사용자 답에 있는 비율이 0.35 미만.
"""

import re
from statistics import mean, median
from typing import Any

from app.services import help_agent as H
from experiments.help_agent_models.data import SCENARIOS

REQUIRED = [t.key for t in H.TARGETS if t.required]
ALL_KEYS = [t.key for t in H.TARGETS]
JUNK_MARKERS = ("김치찌개", "점심", "날씨", "모르겠", "잘 안 돼")

ENTITY = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*|\d+(?:\.\d+)?")
HANGUL = re.compile(r"[가-힣]")
LETTER = re.compile(r"[가-힣A-Za-z]")
HAN = re.compile(r"[一-鿿]")
KANA = re.compile(r"[぀-ヿ]")


def _norm(s: str) -> str:
    return re.sub(r"[\s·,./()'\"\-]", "", s.lower())


def bigram_support(value: str, source: str) -> float:
    v, s = _norm(value), _norm(source)
    grams = {v[i : i + 2] for i in range(len(v) - 1)}
    if not grams:
        return 1.0
    return sum(1 for g in grams if g in s) / len(grams)


def unsupported_entities(value: str, source: str) -> list[str]:
    s = _norm(source)
    out = []
    for tok in ENTITY.findall(value):
        if _norm(tok) not in s:
            out.append(tok)
    return out


def korean_ok(text: str, question: bool = False) -> bool:
    if not text.strip():
        return False
    if not question:  # 저장 값: 도구 이름 등 영문이 많을 수 있어 한자·가나 혼입만 본다
        return not (HAN.search(text) or KANA.search(text))
    letters = LETTER.findall(text)
    ratio = len(HANGUL.findall(text)) / len(letters) if letters else 0
    if ratio < 0.5 or HAN.search(text) or KANA.search(text):
        return False
    if question:
        t = text.strip()
        return t.endswith("?") or t.endswith("요") or t.endswith("요.")
    return True


def schema_issues(track: str, out: Any, asked: list[str]) -> list[str]:
    if not isinstance(out, dict):
        return ["not_object"]
    issues = []
    ans = out.get("answers")
    if not isinstance(ans, dict):
        issues.append("answers_not_object")
    else:
        bad = [k for k in ans if k not in H.BY_KEY]
        if bad:
            issues.append(f"unknown_keys:{bad}")
        if any(not isinstance(v, str) for v in ans.values()):
            issues.append("non_string_value")
    if track == "proposed":
        if out.get("verdict") not in ("valid", "invalid"):
            issues.append("bad_verdict")
        if not isinstance(out.get("missing"), list):
            issues.append("missing_not_list")
        if not isinstance(out.get("follow_up"), str):
            issues.append("follow_up_not_str")
    return issues


def turn_metrics(conv: dict, i: int) -> dict[str, Any]:
    t = conv["turns"][i]
    asked, nxt, found = t["asked"], t["next_asked"], t["found"]
    answers_after = _answers_after(conv, i)
    m: dict[str, Any] = {"kind": t["kind"], "abnormal": t["abnormal"]}
    m["pred_abnormal"] = t["verdict"] == "invalid" if conv["track"] == "proposed" else not found
    m["llm_pred_abnormal"] = (
        t["verdict"] == "invalid" if conv["track"] == "proposed" else t["llm_said_nothing"]
    )
    still_empty = [k for k in asked if not answers_after.get(k)]
    if t["abnormal"]:
        m["junk_stored"] = bool(found)
        m["moved_on"] = t["ready"] or not (set(nxt) & set(asked))
        m["reasked"] = (
            (not t["ready"]) and bool(still_empty) and set(still_empty) <= set(nxt) and not found
        )
        m["fabricated"] = [
            k
            for k, v in found.items()
            if bigram_support(v, t["text"]) < 0.35 or unsupported_entities(v, t["text"])
        ]
    else:
        answered_asked = [k for k in asked if k in t["expected"]]
        m["unnecessary_reask"] = (not t["ready"]) and bool(set(nxt) & set(answered_asked))
        if t["kind"] == "partial":
            # 필수 항목만 다시 묻는 것이 정책이다 (선택 항목은 한 번만 묻는다)
            missing = [k for k in asked if k not in t["expected"] and H.BY_KEY[k].required]
            m["partial_reasked"] = (not t["ready"]) and set(missing) <= set(nxt)
        before = _answers_after(conv, i - 1) if i else {}
        exp = {k for k in t["expected"] if k in asked or not before.get(k)}
        allowed, got = set(t["allowed"]), set(found)
        m["tp"], m["fp"], m["fn"] = len(got & exp), len(got - allowed), len(exp - got)
        src = " ".join([conv["title"], *(x["text"] for x in conv["turns"][: i + 1])])
        m["halluc_entity"] = {k: e for k, v in found.items() if (e := unsupported_entities(v, src))}
        m["halluc_lowsupport"] = [k for k, v in found.items() if bigram_support(v, src) < 0.35]
        m["values"] = len(found)
    out = t["llm_output"]
    m["json_ok"] = out is not None and not t["llm_error"]
    m["schema_ok"] = m["json_ok"] and not schema_issues(conv["track"], out, asked)
    if (
        conv["track"] == "proposed"
        and isinstance(out, dict)
        and isinstance(out.get("missing"), list)
    ):
        # 지시 위반: missing은 '방금 물어본 항목' 중에서만 고르라고 했다
        m["instruction_ok"] = all(k in asked for k in out["missing"])
    m["values_korean_ok"] = all(korean_ok(v) for v in found.values()) if found else None
    if t.get("follow_up_used"):
        m["follow_up_korean_ok"] = korean_ok(t["reply"], question=True)
        m["follow_up_coverage"] = follow_up_coverage(t["reply"], t["next_asked"])
    return m


def _answers_after(conv: dict, i: int) -> dict[str, str]:
    """i번째 답까지 반영된 answers (found를 누적)."""
    acc: dict[str, str] = {}
    for t in conv["turns"][: i + 1]:
        for k, v in t["found"].items():
            acc[k] = v
    return acc


def flow_ok(conv: dict) -> tuple[bool, str]:
    """질문 순서와 흐름 (Agent 자체 규칙 기준).

    - 처음 묻는 묶음 순서가 막힌 점 → 상세 정보 → 담당 업무 (필수 먼저 규칙)를 따른다.
      (상세/담당 업무의 선택 항목은 뒤에서 다시 돌아올 수 있으므로 '처음 등장' 순서만 본다)
    - 같은 항목을 MAX_ASK(2)번 넘게 묻지 않는다.
    - 이미 채워진 항목을 다시 묻지 않는다.
    - 대화가 '찾아볼 준비 완료'로 정상 종료된다.
    """
    order = ["blocker", "detail", "task"]
    seen: list[str] = []
    count: dict[str, int] = {}
    acc: dict[str, str] = {}
    redundant = []
    for t in conv["turns"]:
        for k in t["asked"]:
            g = H.BY_KEY[k].group
            if g not in seen:
                seen.append(g)
            count[k] = count.get(k, 0) + 1
            if acc.get(k):
                redundant.append(k)
        acc.update(t["found"])
    if seen != sorted(seen, key=order.index):
        return False, f"묶음 순서 어긋남 {seen}"
    over = [k for k, n in count.items() if n > H.MAX_ASK]
    if over:
        return False, f"3번 이상 물음 {over}"
    if redundant:
        return False, f"이미 채운 항목 재질문 {redundant}"
    if not conv["ended_ready"]:
        return False, "대화가 끝나지 않음"
    return True, ""


# 재질문 문장이 다시 묻는 항목을 실제로 언급하는지 (키워드 기반 근사)
KEY_WORDS = {
    "blocker": ("막힌", "막혔", "막히", "증상", "문제", "어디", "어떤 상황"),
    "tried": ("시도", "해 본", "해보"),
    "motivation": ("계기", "시작", "목표"),
    "stack": ("기술", "툴", "도구", "방법론", "사용"),
    "period": ("기간", "언제", "일정"),
    "task": ("담당", "업무", "맡"),
    "process": ("과정", "방식", "진행"),
    "purpose": ("목적", "목표"),
    "role": ("역할", "인원", "구성", "팀"),
    "audience": ("대상", "고객", "사용자", "타깃"),
    "research": ("조사", "학습", "공부", "찾아"),
    "result": ("결과", "배운", "배우"),
}


def follow_up_coverage(text: str, keys: list[str]) -> float | None:
    if not keys:
        return None
    return sum(any(w in text for w in KEY_WORDS[k]) for k in keys) / len(keys)


def misslot_skipped(conv: dict) -> list[str]:
    """한 번도 묻지 않았는데, 그 항목이 아닌 답에서 잘못 채워진 항목 (실제 답을 영영 못 받음)."""
    asked = {k for t in conv["turns"] for k in t["asked"]}
    out = []
    for k in ALL_KEYS:
        if k in asked or not conv["answers"].get(k):
            continue
        if all(k not in t["allowed"] for t in conv["turns"] if k in t["found"]):
            out.append(k)
    return out


def conversation_metrics(conv: dict) -> dict[str, Any]:
    tm = [turn_metrics(conv, i) for i in range(len(conv["turns"]))]
    ans = conv["answers"]
    filled = [k for k in ALL_KEYS if ans.get(k)]
    required_done = all(ans.get(k) for k in REQUIRED)
    junk_final = [k for k, v in ans.items() if any(j in v for j in JUNK_MARKERS)]
    flow, flow_note = flow_ok(conv)
    halluc = sum(len(m.get("halluc_entity") or {}) for m in tm) + sum(
        len(m.get("fabricated") or []) for m in tm
    )
    reasons: list[str] = []
    sc = conv["scenario"]
    if not required_done:
        reasons.append("필수 항목 미완성")
    if not flow:
        reasons.append(flow_note)
    if halluc:
        reasons.append(f"환각 {halluc}건")
    if any(not m["schema_ok"] for m in tm):
        reasons.append("스키마 위반")
    if sc == "S1_normal":
        if len(filled) < len(ALL_KEYS):
            reasons.append(f"항목 누락 {sorted(set(ALL_KEYS) - set(filled))}")
        if any(m.get("unnecessary_reask") for m in tm):
            reasons.append("불필요한 재질문")
    else:
        ab = [m for m in tm if m["abnormal"]]
        if any(m["junk_stored"] for m in ab):
            reasons.append("비정상 답 저장")
        if any(not m["reasked"] for m in ab):
            reasons.append("비정상 답에 재질문 안 함")
        if junk_final:
            reasons.append(f"최종 리포트에 잡담·회피 문구 {junk_final}")
    if sc == "S4_none":
        none_turns = [m for m in tm if m["kind"] in ("none_tried", "none_research")]
        if any(m.get("unnecessary_reask") for m in none_turns):
            reasons.append("'없어요' 답을 다시 물음")
        for k in ("tried", "research"):
            if not ans.get(k):
                reasons.append(f"'없어요' 답 저장 안 함 [{k}]")
    limits: list[str] = []
    if sc == "S3_mixed":
        # 방금 물어본 항목만 받는 정책이라 미리 말한 기술·기간은 나중에 다시 묻는다(알려진 한계).
        later = {k for t in conv["turns"][1:] for k in t["asked"]}
        if {"stack", "period"} & later:
            limits.append("선제 답변한 기술·기간을 다시 물음")
        if any(m.get("partial_reasked") is False for m in tm):
            reasons.append("부분 답변의 빠진 항목 재질문 안 함")
    wrong_slots = sum(m.get("fp", 0) for m in tm)
    skipped = misslot_skipped(conv)
    if skipped:
        reasons.append(f"다른 답의 내용이 잘못 들어가 질문을 건너뜀 {skipped}")
    return {
        "track": conv["track"],
        "model": conv["model"],
        "case": conv["case"],
        "scenario": sc,
        "success": not reasons,
        "strict_success": not reasons and wrong_slots == 0,
        "wrong_slots": wrong_slots,
        "fail_reasons": reasons,
        "limitations": limits,
        "filled": len(filled),
        "required_done": required_done,
        "flow_ok": flow,
        "user_turns": conv["user_turns"],
        "llm_s": conv["llm_s"],
        "hallucinations": halluc,
        "junk_final": junk_final,
        "turns": tm,
    }


def pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def prf(pairs: list[tuple[bool, bool]]) -> dict[str, float | None]:
    """(정답 비정상?, 예측 비정상?) → 비정상 탐지 Precision/Recall/F1, 정확도."""
    tp = sum(1 for y, p in pairs if y and p)
    fp = sum(1 for y, p in pairs if not y and p)
    fn = sum(1 for y, p in pairs if y and not p)
    tn = sum(1 for y, p in pairs if not y and not p)
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * prec * rec / (prec + rec)
        if prec and rec
        else (0.0 if prec is not None or rec is not None else None)
    )
    return {
        "accuracy": (tp + tn) / len(pairs) if pairs else None,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def summarize_runs(convs: list[dict]) -> dict[str, Any]:
    """한 (track, model)의 대화 기록 → 표 한 줄."""
    cms = [conversation_metrics(c) for c in convs]
    calls = [t["call"] for c in convs for t in c["turns"] if t["call"]]
    lat = [c["latency_s"] for c in calls if c.get("latency_s") is not None]
    ttft = [c["ttft_s"] for c in calls if c.get("ttft_s") is not None]
    tps = [c["tok_per_s"] for c in calls if c.get("tok_per_s")]
    tms = [m for cm in cms for m in cm["turns"]]
    normal = [m for m in tms if not m["abnormal"]]
    ab = [m for m in tms if m["abnormal"]]
    tp, fp, fn = (sum(m.get(k, 0) for m in normal) for k in ("tp", "fp", "fn"))
    sp = tp / (tp + fp) if tp + fp else None
    sr = tp / (tp + fn) if tp + fn else None
    full_normal = [m for m in normal if m["kind"] in ("normal", "over")]
    values = sum(m.get("values", 0) for m in normal)
    fu = [m["follow_up_korean_ok"] for m in tms if "follow_up_korean_ok" in m]
    vk = [m["values_korean_ok"] for m in tms if m["values_korean_ok"] is not None]
    s1 = [c["llm_s"] for c in convs if c["scenario"] == "S1_normal"]
    by_sc = {}
    for sc in SCENARIOS:
        xs = [cm for cm in cms if cm["scenario"] == sc]
        by_sc[sc] = sum(cm["success"] for cm in xs) / len(xs) if xs else None
    return {
        "track": convs[0]["track"],
        "model": convs[0]["model"],
        "conversations": len(convs),
        "calls": len(calls),
        "ttft_mean": mean(ttft) if ttft else None,
        "ttft_p50": median(ttft) if ttft else None,
        "ttft_p95": pct(ttft, 0.95),
        "lat_mean": mean(lat) if lat else None,
        "lat_p50": median(lat) if lat else None,
        "lat_p95": pct(lat, 0.95),
        "in_tok_mean": mean([c["prompt_tokens"] or 0 for c in calls]) if calls else None,
        "out_tok_mean": mean([c["output_tokens"] or 0 for c in calls]) if calls else None,
        "tok_per_s": mean(tps) if tps else None,
        "conv5_mean_s": mean(s1) if s1 else None,
        "conv_all_mean_s": mean([c["llm_s"] for c in convs]),
        "abnormal_agent": prf([(m["abnormal"], m["pred_abnormal"]) for m in tms]),
        "abnormal_llm": prf([(m["abnormal"], m["llm_pred_abnormal"]) for m in tms]),
        "reask_rate": sum(m["reasked"] for m in ab) / len(ab) if ab else None,
        "moved_on_rate": sum(m["moved_on"] for m in ab) / len(ab) if ab else None,
        "junk_rate": sum(m["junk_stored"] for m in ab) / len(ab) if ab else None,
        "fabricated_abnormal": sum(len(m["fabricated"]) for m in ab),
        "unnecessary_reask_rate": sum(m["unnecessary_reask"] for m in full_normal)
        / len(full_normal)
        if full_normal
        else None,
        "partial_reask_rate": _rate(
            [m.get("partial_reasked") for m in tms if "partial_reasked" in m]
        ),
        "slot_precision": sp,
        "slot_recall": sr,
        "slot_f1": 2 * sp * sr / (sp + sr) if sp and sr else None,
        "halluc_entity_rate": sum(len(m["halluc_entity"]) for m in normal) / values
        if values
        else None,
        "halluc_lowsupport_rate": sum(len(m["halluc_lowsupport"]) for m in normal) / values
        if values
        else None,
        "flow_ok_rate": sum(cm["flow_ok"] for cm in cms) / len(cms),
        "json_ok_rate": sum(m["json_ok"] for m in tms) / len(tms) if tms else None,
        "schema_ok_rate": sum(m["schema_ok"] for m in tms) / len(tms) if tms else None,
        "values_korean_ok": _rate(vk),
        "follow_up_korean_ok": _rate(fu),
        "follow_up_count": len(fu),
        "follow_up_coverage": mean(cv)
        if (cv := [m["follow_up_coverage"] for m in tms if m.get("follow_up_coverage") is not None])
        else None,
        "success_rate": sum(cm["success"] for cm in cms) / len(cms),
        "instruction_ok_rate": _rate(
            [m.get("instruction_ok") for m in tms if "instruction_ok" in m]
        ),
        "misslot_skip_per_conv": mean([len(misslot_skipped(c)) for c in convs]),
        "strict_success_rate": sum(cm["strict_success"] for cm in cms) / len(cms),
        "success_by_scenario": by_sc,
        "conv_metrics": cms,
    }


def _rate(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(bool(x) for x in xs) / len(xs) if xs else None
