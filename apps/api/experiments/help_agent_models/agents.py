"""두 가지 Agent로 대화를 돌린다.

Track A (current): 운영 코드 app.services.help_agent의 start/reply를 그대로 호출한다.
  - 질문은 규칙 기반(next_question), LLM은 extract(항목 추출) 한 번만 쓴다.
  - 답변 적합성 판단이 없고, 추출 결과가 비면 답 전체를 방금 물은 첫 항목에 넣는다.

Track B (proposed): 같은 항목·질문 순서를 쓰되 LLM 호출 한 번으로
  verdict(정상/비정상) + 항목 추출 + 빠진 항목 + 재질문 문장을 함께 받는다.
  비정상이면 저장하지 않고 다시 묻고, 부족하면 LLM이 만든 재질문으로 빠진 것만 묻는다.
  재질문 여유를 위해 질문 예산을 6 → 8로 늘린다. (운영 코드는 바꾸지 않았다)

두 트랙 모두 시뮬레이터(data.py)가 Agent가 실제로 물은 항목에 맞춰 답한다.
"""

import time
from typing import Any

from app.models import HelpCard, HelpCardStatus, HelpMessage
from app.services import help_agent as H
from app.services.llm import LLMError
from experiments.help_agent_models.data import (
    ABNORMAL_KINDS,
    ALLOWED_EXTRA,
    EVASIVE,
    GROUPS,
    KEY_GROUP,
    MINIMAL,
    NONE_RESEARCH,
    NONE_TRIED,
    OFF_TOPIC,
    SCENARIOS,
    first_sentence,
    last_sentence,
)

SAFETY_TURNS = 12  # 무한 대화 방지 (Agent 예산보다 넉넉하게)


# ---------- 사용자 시뮬레이터 ----------


def simulate(case: dict, scenario: str, asked: list[str], asked_count: dict[str, int]) -> dict:
    """Agent가 방금 물은 항목(asked)에 대한 사용자 답과 정답 라벨."""
    inject = SCENARIOS[scenario]["inject"]
    groups = list(dict.fromkeys(KEY_GROUP[k] for k in asked if k in KEY_GROUP))
    kind = "normal"
    for k in asked:
        # 처음 묻는 항목일 때만 주입한다 (asked_count는 이미 이번 질문까지 센 값)
        if k in inject and asked_count.get(k, 0) == 1:
            kind = inject[k]
            break
    if kind == "evasive":
        text, expected = EVASIVE, []
    elif kind == "off_topic":
        text, expected = OFF_TOPIC, []
    elif kind == "minimal":
        text, expected = MINIMAL, []
    elif kind == "over":
        text = f"{case['answers']['Q1']} {case['over_extra']}"
        expected = [*GROUPS["Q1"], "stack", "period"]
        groups = ["Q1", "Q2"]
    elif kind == "none_tried":
        text = f"{first_sentence(case['answers']['Q1'])} {NONE_TRIED}"
        expected = list(GROUPS["Q1"])
    elif kind == "none_research":
        text = f"{NONE_RESEARCH} {last_sentence(case['answers']['Q5'])}"
        expected = list(GROUPS["Q5"])
        groups = ["Q5"]
    elif kind == "partial":
        text = first_sentence(case["answers"]["Q3"])
        expected = ["task"]
    else:
        text = " ".join(case["answers"][g] for g in groups)
        expected = [k for g in groups for k in GROUPS[g]]
    allowed = set(expected)
    if kind not in ABNORMAL_KINDS:
        for g in groups:
            allowed |= set(ALLOWED_EXTRA[g])
    return {
        "kind": kind,
        "abnormal": kind in ABNORMAL_KINDS,
        "text": text,
        "expected": expected,
        "allowed": sorted(allowed),
    }


def new_card(case: dict) -> HelpCard:
    return HelpCard(
        title=case["title"],
        answers={},
        asked={},
        last_asked=[],
        steps=[],
        status=HelpCardStatus.DRAFT,
    )


# ---------- Track A: 운영 코드 그대로 ----------


def run_current(llm, case: dict, scenario: str) -> dict[str, Any]:
    """운영 코드(help_agent.reply)를 그대로 돌린다. judge를 감싸 판단 결과만 기록한다."""
    card = new_card(case)
    H.start(None, card)  # goal_id가 없으면 session을 쓰지 않는다
    captured: dict[str, Any] = {}
    real_judge = H.judge

    def spy(llm_, card_, text, asked):
        n = len(llm.calls)
        j = real_judge(llm_, card_, text, asked)
        captured["call"] = llm.calls[n] if len(llm.calls) > n else None
        captured["j"] = j
        return j

    H.judge = spy
    turns = []
    t0 = time.perf_counter()
    try:
        ready = False
        while not ready and len(turns) < SAFETY_TURNS:
            asked = list(card.last_asked or [])
            question = card.messages[-1].text
            u = simulate(case, scenario, asked, dict(card.asked))
            captured.clear()
            ready = H.reply(None, llm, card, u["text"])
            call, j = captured.get("call"), captured["j"]
            out = (call or {}).get("parsed") or {}
            raw = out.get("answers") if isinstance(out.get("answers"), dict) else {}
            turns.append(
                {
                    **u,
                    "asked": asked,
                    "question": question,
                    "llm_output": (call or {}).get("parsed"),
                    "llm_error": (call or {}).get("error"),
                    "llm_said_nothing": not {k for k, v in raw.items() if str(v).strip()}
                    and not out.get("none"),
                    "found": dict(j.answers),
                    "fallback_used": False,
                    "verdict": j.verdict,
                    "follow_up": j.follow_up,
                    "follow_up_used": bool(j.follow_up)
                    and card.messages[-1].text.find(" ".join(j.follow_up.split())[:30]) >= 0,
                    "reply": card.messages[-1].text,
                    "ready": ready,
                    "next_asked": [] if ready else list(card.last_asked or []),
                    "call": _call_summary(call),
                }
            )
    finally:
        H.judge = real_judge
    return _conversation("current", llm, case, scenario, card, turns, t0, ready)


# ---------- Track B: 판단 + 추출 + 재질문 ----------

MAX_TURNS_V2 = 8

V2_SYSTEM = """\
너는 동료의 막힌 업무를 정리해 주는 사내 AI 도우미다. 방금 한 [질문]에 대한 [사용자 답]을 읽고 판단한다.

1. verdict
   - "valid": [방금 물어본 항목] 중 하나라도 실제 내용으로 답했다. 일부만 답해도 valid다.
   - "invalid": 질문과 상관없는 말(잡담 등)이거나 "모르겠어요", "네"처럼 알맹이가 없다.
2. answers: 사용자가 [사용자 답]에서 실제로 말한 내용만 항목별로 1~2문장으로 정리한다.
   - 방금 묻지 않은 항목이라도 답에 들어 있으면 넣는다.
   - 답에 없는 내용은 절대 지어내지 않는다. 막힌 업무 이름이나 이미 알고 있는 내용을 답처럼 쓰지 않는다.
   - invalid면 빈 객체 {}.
   - 존댓말 요약체(~함, ~임). 사용자의 표현(숫자, 도구 이름)을 그대로 살린다.
3. missing: [방금 물어본 항목] 중 [사용자 답]에서 답하지 않은 key 목록.
4. follow_up: verdict가 invalid이거나 missing이 있으면, 빠진 내용만 다시 묻는 한국어 질문을 1~2문장으로 쓴다.
   - 사용자가 이미 말한 내용은 다시 묻지 않고, 들은 내용을 짧게 짚은 뒤 빠진 것만 묻는다.
   - 친근한 존댓말('~요?')로 쓴다. 다른 언어나 한자를 섞지 않는다.
   - 다시 물을 것이 없으면 "".

예1) [방금 물어본 항목] blocker, tried
답: 오늘 회의가 너무 많아서 피곤하네요.
→ {"verdict": "invalid", "answers": {}, "missing": ["blocker", "tried"],
   "follow_up": "피곤하셨겠어요. 그래도 막힌 부분을 같이 정리해 보면 좋겠어요. 지금 어떤 증상에서 막혔고, 이미 시도해 본 게 있나요?"}
예2) [방금 물어본 항목] motivation, stack, period
답: 스프링이랑 토스페이먼츠 써요. 이번 달 말까지 끝내야 해요.
→ {"verdict": "valid", "answers": {"stack": "스프링, 토스페이먼츠", "period": "이번 달 말까지"},
   "missing": ["motivation"],
   "follow_up": "스프링과 토스페이먼츠로 이번 달 말까지 진행하시는군요. 이 작업은 어떤 계기로 시작했고, 최종 목표는 무엇인가요?"}"""

V2_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["valid", "invalid"]},
        "answers": {
            "type": "object",
            "properties": {t.key: {"type": "string"} for t in H.TARGETS},
        },
        "missing": {"type": "array", "items": {"type": "string", "enum": list(H.BY_KEY)}},
        "follow_up": {"type": "string"},
    },
    "required": ["verdict", "answers", "missing", "follow_up"],
}


def v2_user_prompt(card: HelpCard, goal: str, asked: list[str], question: str, text: str) -> str:
    targets = "\n".join(f"- {t.key}: {t.label} ({t.question})" for t in H.TARGETS)
    known = "\n".join(f"- {k}: {v}" for k, v in card.answers.items() if v) or "(없음)"
    asked_s = ", ".join(f"{k}({H.BY_KEY[k].label})" for k in asked) or "없음"
    return (
        f"[막힌 업무] {card.title}\n[관련 목표] {goal}\n[항목]\n{targets}\n"
        f"[이미 알고 있는 내용]\n{known}\n\n[질문]\n{question}\n"
        f"[방금 물어본 항목] {asked_s}\n[사용자 답]\n{text}"
    )


def is_ready_v2(card: HelpCard) -> bool:
    turns = sum(1 for m in card.messages if m.role == "assistant")
    required_done = all(card.answers.get(t.key) for t in H.TARGETS if t.required)
    optional_asked = all(card.answers.get(t.key) or card.asked.get(t.key) for t in H.TARGETS)
    return (required_done and optional_asked) or turns >= MAX_TURNS_V2 or not H.missing(card)


def reply_v2(llm, card: HelpCard, goal: str, text: str) -> tuple[bool, dict]:
    asked = [k for k in card.last_asked or [] if k in H.BY_KEY]
    question = card.messages[-1].text
    card.messages.append(HelpMessage(role="user", text=text))
    info: dict[str, Any] = {"verdict": None, "follow_up": None, "fallback_used": False}
    try:
        out = llm.complete_json(
            V2_SYSTEM, v2_user_prompt(card, goal, asked, question, text), V2_SCHEMA
        )
    except LLMError:
        out = None
    if out is None:
        # LLM 실패: 운영 코드와 같은 대비책 (방금 물은 첫 항목에 답 전체)
        found = {asked[0]: " ".join(text.split())[:500]} if asked else {}
        info.update(verdict="error", fallback_used=bool(found))
        follow = ""
    else:
        verdict = out.get("verdict")
        raw = out.get("answers") if isinstance(out.get("answers"), dict) else {}
        found = {
            k: " ".join(v.split())[:500]
            for k, v in raw.items()
            if k in H.BY_KEY and isinstance(v, str) and v.strip()
        }
        if verdict != "valid":
            found = {}
        info["verdict"] = verdict
        follow = out.get("follow_up") if isinstance(out.get("follow_up"), str) else ""
        info["follow_up"] = follow
        info["llm_missing"] = out.get("missing")
    merged = dict(card.answers)
    for k, v in found.items():
        merged[k] = v if not merged.get(k) or v in merged[k] else f"{merged[k]} {v}"
    card.answers = merged
    info["found"] = found
    if is_ready_v2(card):
        card.messages.append(
            HelpMessage(
                role="assistant",
                text="정리 고마워요! 이 내용으로 비슷한 문제를 해결한 동료들의 경험을 찾아볼게요.",
            )
        )
        return True, info
    # 방금 물었는데 아직 빈 항목 중 더 물을 수 있는 것 → 재질문
    reask = [k for k in asked if not card.answers.get(k) and card.asked.get(k, 0) < H.MAX_ASK]
    if reask:
        card.asked = {**card.asked, **{k: card.asked.get(k, 0) + 1 for k in reask}}
        card.last_asked = reask
        if follow.strip():
            msg = follow.strip()
            info["follow_up_used"] = True
        else:
            msg = "\n".join(
                ["조금만 더 알려 주세요.", *(f"• {H.BY_KEY[k].question}" for k in reask)]
            )
            info["follow_up_used"] = False
    else:
        q = H.next_question(card)
        ack = f"{', '.join(H.BY_KEY[k].label for k in found)} 정리했어요. " if found else ""
        msg = f"{ack}{q}"
    card.messages.append(HelpMessage(role="assistant", text=msg))
    return False, info


def run_proposed(llm, case: dict, scenario: str) -> dict[str, Any]:
    card = new_card(case)
    H.start(None, card)
    turns = []
    t0 = time.perf_counter()
    ready = False
    while not ready and len(turns) < SAFETY_TURNS:
        asked = list(card.last_asked or [])
        question = card.messages[-1].text
        u = simulate(case, scenario, asked, dict(card.asked))
        n = len(llm.calls)
        ready, info = reply_v2(llm, card, case["goal"], u["text"])
        call = llm.calls[n] if len(llm.calls) > n else None
        out = (call or {}).get("parsed") or {}
        raw_answers = out.get("answers") if isinstance(out.get("answers"), dict) else {}
        turns.append(
            {
                **u,
                "asked": asked,
                "question": question,
                "llm_output": (call or {}).get("parsed"),
                "llm_error": (call or {}).get("error"),
                "llm_said_nothing": not {k for k, v in raw_answers.items() if str(v).strip()},
                "found": info["found"],
                "fallback_used": info["fallback_used"],
                "verdict": info["verdict"],
                "follow_up": info.get("follow_up"),
                "follow_up_used": info.get("follow_up_used"),
                "reply": card.messages[-1].text,
                "ready": ready,
                "next_asked": [] if ready else list(card.last_asked or []),
                "call": _call_summary(call),
            }
        )
    return _conversation("proposed", llm, case, scenario, card, turns, t0, ready)


# ---------- 공통 ----------


def _call_summary(call: dict | None) -> dict | None:
    if not call:
        return None
    return {k: v for k, v in call.items() if k not in ("parsed",)}


def _conversation(track, llm, case, scenario, card, turns, t0, ready) -> dict[str, Any]:
    return {
        "track": track,
        "model": llm.model,
        "case": case["id"],
        "scenario": scenario,
        "title": case["title"],
        "wall_s": round(time.perf_counter() - t0, 3),
        "llm_s": round(sum((t["call"] or {}).get("latency_s") or 0 for t in turns), 3),
        "ended_ready": ready,
        "user_turns": len(turns),
        "answers": dict(card.answers),
        "asked": dict(card.asked),
        "messages": [{"role": m.role, "text": m.text} for m in card.messages],
        "turns": turns,
    }
