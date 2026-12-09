"""막힌 일 도우미 (AI 에이전트).

카드(막힌 업무 이름) → 대화로 상황 정리 → 동료 해결 경험(익명) 최대 3개 → 하나 고르기
→ 그 경험 주인 정원에 꽃 → 고른 경험을 바탕으로 해결 가이드 리포트.

에이전트가 하는 일
1. 대화 (`reply`): 리포트에 필요한 항목(TARGETS)을 정해 두고 규칙대로 묶어 묻는다.
   사용자 답은 LLM이 먼저 판단한다(`judge`).
   - valid: 방금 물어본 항목 중 답한 것만 저장한다. "시도해 본 건 없어요"처럼 해당 없음은 '없음'.
   - invalid: 잡담·"모르겠어요"·"네."는 저장하지 않고 같은 항목을 다시 묻는다.
   부분 답이면 빠진 필수 항목만 다시 묻는다. 같은 항목은 두 번까지만 묻고, 필수 항목이 다
   차거나 질문 예산(MAX_TURNS)을 다 쓰면 '찾아볼 준비 완료'다.
   (folioo-ai 인터뷰의 고정 질문·충분성 판정·최대 2회 질문 방식을 참고했다.
   모델·판단 방식은 experiments/help_agent_models 실험으로 골랐다)
2. 해결 경험 찾기 (`find_solutions`): 정리한 상황으로 동료 해결 경험을 검색한다.
   없으면 LLM이 다른 표현으로 검색어를 바꿔 한 번 더 찾는다. 찾은 경험은 LLM이 이름 없이
   요약하고 왜 비슷한지 쓴다. 서버가 검증한다(없는 경험 id는 버리고, 사람 이름은 가린다).
3. 고르기와 가이드 (`choose`): 고른 경험 주인 정원에 꽃을 피우고, 그 경험과 사용자 상황을
   합쳐 해결 가이드를 만든다. 아무것도 안 맞으면 사용자 상황만으로 만든다.
에이전트가 거친 단계는 card.steps에 남겨 화면에 그대로 보여 준다.

LLM이 실패해도 멈추지 않는다. 대화는 아무것도 저장하지 않고 같은 질문을 다시 하고,
요약·가이드는 원문과 기본 문구로 대신한다.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tracing import langfuse
from app.models import (
    Flower,
    Goal,
    HelpCard,
    HelpCardStatus,
    HelpMessage,
    HelpSolution,
    Resolution,
    ResolutionEmbedding,
    User,
)
from app.services.embeddings import Embedder, dot, normalize, unpack
from app.services.llm import LLM, LLMError

MAX_TURNS = 8  # 질문 예산 (첫 질문 포함). 묶음 5번 + 다시 묻기 3번
MAX_ASK = 2  # 같은 항목을 묻는 최대 횟수
PER_QUESTION = 3  # 한 번에 묻는 항목 수
MAX_SOLUTIONS = 3
MAX_PER_AUTHOR = 2

# 카드·리포트에 저장하는 글의 최대 글자 수. DB에 쌓이는 양을 묶어 두고, 화면에서도 읽기 좋게 짧게.
MESSAGE_MAX = 500  # 사용자가 보내는 답 한 번 (routers/help_cards.py와 화면 입력칸이 같은 값)
ANSWER_MAX = 300  # 정리한 항목 하나
SOLUTION_TITLE_MAX = 40
SOLUTION_SUMMARY_MAX = 300
SOLUTION_WHY_MAX = 150
GUIDE_HEADLINE_MAX = 120
GUIDE_STEP_MAX = 200
GUIDE_STEPS = 5
GUIDE_CHECK_MAX = 200


def clip(text: str, limit: int) -> str:
    """공백을 정리하고 limit 글자 안으로 줄인다. 자르면 끝에 …를 붙인다."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space >= limit * 0.6:  # 낱말 중간에서 자르지 않는다
        cut = cut[:space]
    return cut.rstrip(" ,.·") + "…"


# ---------- 항목 ----------


@dataclass(frozen=True)
class Target:
    key: str
    group: str  # blocker | detail | task  (리포트 섹션)
    label: str
    question: str
    required: bool = False


TARGETS: tuple[Target, ...] = (
    # 막힌 점: 해결 경험을 찾는 데 가장 중요해서 먼저 묻는다
    Target(
        "blocker",
        "blocker",
        "막힌 점",
        "지금 정확히 어디에서 막혔나요? 어떤 증상이나 상황인지 알려 주세요.",
        True,
    ),
    Target("tried", "blocker", "시도해 본 것", "해결하려고 이미 시도해 본 것이 있나요?"),
    # 상세 정보
    Target(
        "motivation",
        "detail",
        "계기·목표",
        "어떤 계기로 이 활동을 시작했고, 최종적으로 달성하려는 목표는 무엇인가요?",
        True,
    ),
    Target("period", "detail", "진행 기간", "전체 진행 기간은 언제부터 언제까지인가요?"),
    Target(
        "role",
        "detail",
        "역할·구성",
        "본인의 역할은 무엇이고, 전체 인원과 역할 분담은 어떻게 구성되어 있나요?",
    ),
    Target("audience", "detail", "대상·고객", "주요 타깃, 사용자, 혹은 고객은 누구인가요?"),
    Target(
        "stack",
        "detail",
        "기술·방법론·툴",
        "진행 과정에서 직접 활용하고 있는 기술, 방법론, 혹은 툴은 무엇인가요?",
        True,
    ),
    # 담당 업무
    Target("task", "task", "담당 업무", "담당한 주요 업무 또는 역할을 적어 주세요.", True),
    Target(
        "purpose",
        "task",
        "업무 목적",
        "이 업무를 진행하는 목적은 무엇이며, 구체적으로 어떤 목표를 달성하려고 하나요?",
    ),
    Target(
        "research",
        "task",
        "조사·학습",
        "원활한 업무 수행을 위해 조사한 정보나 추가로 학습한 내용은 무엇인가요?",
    ),
    Target(
        "process",
        "task",
        "진행 과정",
        "실제 작업은 어떤 방식으로, 어떤 과정을 거쳐서 진행하고 있나요?",
        True,
    ),
    Target(
        "result",
        "task",
        "결과·배운 점",
        "지금까지 나온 결과는 무엇이며, 이 과정을 통해 배운 점은 무엇인가요?",
    ),
)
BY_KEY = {t.key: t for t in TARGETS}
GROUP_TITLE = {"blocker": "막힌 점", "detail": "상세 정보", "task": "담당 업무"}
GROUP_OBJECT = {"blocker": "막힌 점을", "detail": "상세 정보를", "task": "담당 업무를"}
NONE_TEXT = "없음"  # "시도해 본 건 없어요"처럼 해당하는 것이 없다고 답한 항목


def missing(card: HelpCard) -> list[Target]:
    """아직 비어 있고 더 물어볼 수 있는 항목. 필수 먼저, 그다음 TARGETS 순서.

    필수 항목은 두 번까지, 선택 항목은 한 번만 묻는다. (선택 항목까지 되물으면 정상 답에도
    다시 묻는 일이 잦았다. 엉뚱한 답에 다시 묻는 것은 reply가 따로 한다)
    """
    left = [
        t
        for t in TARGETS
        if not card.answers.get(t.key) and card.asked.get(t.key, 0) < (MAX_ASK if t.required else 1)
    ]
    return sorted(left, key=lambda t: (not t.required, TARGETS.index(t)))


def is_ready(card: HelpCard) -> bool:
    """필수 항목이 다 찼거나, 질문 예산을 다 썼거나, 더 물을 게 없으면 찾아볼 준비 완료."""
    turns = sum(1 for m in card.messages if m.role == "assistant")
    required_done = all(card.answers.get(t.key) for t in TARGETS if t.required)
    optional_asked = all(card.answers.get(t.key) or card.asked.get(t.key) for t in TARGETS)
    return (required_done and optional_asked) or turns >= MAX_TURNS or not missing(card)


def next_question(card: HelpCard) -> str:
    """빈 항목을 같은 묶음(막힌 점/상세 정보/담당 업무)에서 최대 3개 골라 묻는다.

    물어본 횟수와 '방금 물어본 항목'(LLM이 실패하면 답을 넣을 곳)을 기록한다.
    """
    left = missing(card)
    if not left:
        card.last_asked = []
        return ""
    group = left[0].group
    pick = [t for t in left if t.group == group][:PER_QUESTION]
    again = any(card.asked.get(t.key) for t in pick)
    card.asked = {**card.asked, **{t.key: card.asked.get(t.key, 0) + 1 for t in pick}}
    card.last_asked = [t.key for t in pick]
    head = "조금만 더 알려 주세요." if again else f"이번에는 {GROUP_OBJECT[group]} 여쭤볼게요."
    return "\n".join([head, *(f"• {t.question}" for t in pick)])


# ---------- 1. 대화 ----------

EXTRACT_SYSTEM = """\
너는 동료의 막힌 업무를 정리해 주는 사내 AI 도우미다.
방금 한 [질문]에 대한 [사용자 답]을 읽고, 먼저 내용을 정리한 뒤 판단한다.

1. answers: [방금 물어본 항목] 중 [사용자 답]에서 실제로 말한 내용만 항목별로 1~2문장으로 정리한다.
   - 질문에 대한 답이 아니면(잡담 등) 넣지 않는다.
   - 답에 없는 내용은 지어내지 않는다. 막힌 업무 이름이나 [이미 알고 있는 내용]을 옮겨 쓰지 않는다.
   - 물어본 항목마다 키를 쓰고, 답에 그 내용이 없으면 ""로 둔다.
   - 한 문장에 두 항목의 내용이 섞여 있으면(예: 막힌 점과 해 본 것) 나눠서 각 항목에 넣는다.
     같은 문장을 그대로 두 번 쓰지 않는다.
   - "미기록", "정보 없음" 같은 자리 값을 쓰지 않는다.
   - 존댓말 요약체(~함, ~임). 숫자와 도구 이름은 사용자 표현 그대로 쓴다.
2. none: [방금 물어본 항목] 중 사용자가 해당하는 것이 없다고 분명히 말한 항목.
   (예: "시도해 본 건 없어요" → tried, "따로 조사한 건 없어요" → research)
   "모르겠어요"는 none이 아니다.
3. verdict
   - "valid": answers나 none에 하나라도 들어갔다.
   - "invalid": 질문과 상관없는 말(잡담 등)이거나 "모르겠어요", "네", "글쎄요"처럼 알맹이가 없다.
4. follow_up: verdict가 invalid이면, 방금 물어본 항목을 다시 묻는 한국어 질문 1~2문장.
   사용자의 말을 그대로 옮기지 말고, 친근한 존댓말('~요?')로 쓴다. valid면 "".

예1) [방금 물어본 항목] tried(시도해 본 것), research(조사·학습)
답: 주말에 등산 다녀왔어요.
→ {"answers": {"tried": "", "research": ""}, "none": [], "verdict": "invalid",
   "follow_up": "좋은 주말 보내셨네요! 이 문제를 풀려고 해 본 방법이나 찾아본 자료가 있을까요?"}
예2) [방금 물어본 항목] motivation(계기·목표), period(진행 기간)
답: 고객 문의가 늘어서 시작했어요.
→ {"answers": {"motivation": "고객 문의가 늘어 시작함", "period": ""}, "none": [],
   "verdict": "valid", "follow_up": ""}
예3) [방금 물어본 항목] tried(시도해 본 것), research(조사·학습)
답: 아직 따로 해 본 건 없고, 사내 위키를 찾아봤어요.
→ {"answers": {"tried": "", "research": "사내 위키를 찾아봄"}, "none": ["tried"],
   "verdict": "valid", "follow_up": ""}"""

# LLM이 '빈칸' 대신 쓰는 자리 값. 이런 값은 답으로 저장하지 않는다.
PLACEHOLDERS = {
    "없음", "미기록", "정보없음", "해당없음", "내용없음", "모름", "알수없음", "미정",
    "na", "n/a", "-", "잘모름", "모르겠음", "잘모르겠음", "모르겠어요", "잘모르겠어요",
}  # fmt: skip


def extract_schema(asked: list[Target]) -> dict[str, Any]:
    """방금 물어본 항목만 받는다.

    묻지 않은 항목을 엉뚱한 내용으로 채워 그 질문을 건너뛰는 것을 막는다.
    """
    keys = [t.key for t in asked] or [t.key for t in TARGETS]
    return {
        "type": "object",
        "properties": {
            # 내용을 먼저 정리하고 판단한다. (판단을 먼저 쓰게 하면 내용을 다 뽑아 놓고도
            # invalid라고 하는 경우가 있었다)
            # 물어본 항목마다 키를 꼭 쓰게 한다(답에 없으면 ""). 키를 고르게 하면 '시도해 본 것'처럼
            # 다른 항목에 묻어 나온 내용을 빠뜨리는 경우가 많았다. 빈 값은 저장하지 않는다.
            "answers": {
                "type": "object",
                "properties": {k: {"type": "string"} for k in keys},
                "required": keys,
            },
            "none": {"type": "array", "items": {"type": "string", "enum": keys}},
            "verdict": {"type": "string", "enum": ["valid", "invalid"]},
            "follow_up": {"type": "string"},
        },
        "required": ["answers", "none", "verdict", "follow_up"],
    }


@dataclass
class Judgement:
    verdict: str  # valid | invalid | error(LLM 실패)
    answers: dict[str, str]  # 저장할 값 ('없음' 포함). invalid·error면 비어 있다
    follow_up: str  # LLM이 쓴 다시 묻는 문장 (검증 전)


def _squash(s: str) -> str:
    return re.sub(r"[\s.·,!?~]", "", s).lower()


def grounded(value: str, text: str) -> float:
    """value의 글자 두 개 묶음 중 사용자 답(text)에 있는 비율. 답에 없는 내용을 걸러낸다."""
    v, t = _squash(value), _squash(text)
    grams = {v[i : i + 2] for i in range(len(v) - 1)}
    return sum(g in t for g in grams) / len(grams) if grams else 0.0


MIN_GROUNDED = 0.5  # 이보다 적게 겹치면 사용자가 하지 않은 말로 본다


def judge(llm: LLM, card: HelpCard, text: str, asked: list[Target]) -> Judgement:
    """사용자 답 → 판단과 저장할 값. LLM이 실패하면 아무것도 저장하지 않는다(error)."""
    keys = [t.key for t in asked] or [t.key for t in TARGETS]
    targets = "\n".join(f"- {t.key}: {t.label} ({t.question})" for t in TARGETS if t.key in keys)
    known = "\n".join(f"- {BY_KEY[k].label}: {v}" for k, v in card.answers.items() if v) or "(없음)"
    question = next((m.text for m in reversed(card.messages) if m.role == "assistant"), "")
    asked_s = ", ".join(f"{k}({BY_KEY[k].label})" for k in keys)
    user = (
        f"[막힌 업무] {card.title}\n[항목]\n{targets}\n[이미 알고 있는 내용]\n{known}\n\n"
        f"[질문]\n{question}\n[방금 물어본 항목] {asked_s}\n[사용자 답]\n{text}"
    )
    try:
        out = llm.complete_json(EXTRACT_SYSTEM, user, extract_schema(asked))
    except LLMError:
        return Judgement("error", {}, "")
    raw = out.get("answers") if isinstance(out.get("answers"), dict) else {}
    title = _squash(card.title)
    answers: dict[str, str] = {}
    for k in keys:  # 물어본 순서대로
        v = raw.get(k)
        if not isinstance(v, str) or not _squash(v) or _squash(v) in PLACEHOLDERS:
            continue
        if _squash(v) == title or grounded(v, text) < MIN_GROUNDED:
            continue  # 막힌 업무 이름이나 이전 답을 옮겨 쓴 것, 지어낸 것
        if any(
            grounded(v, prev) >= 0.85 and grounded(prev, v) >= 0.85 for prev in answers.values()
        ):
            continue  # 같은 문장을 두 항목에 나눠 넣은 것 → 앞 항목만
        answers[k] = clip(v, ANSWER_MAX)
    for k in out.get("none") or []:
        if k in keys and k not in answers:
            answers[k] = NONE_TEXT
    verdict = out.get("verdict")
    if verdict not in ("valid", "invalid"):
        verdict = "valid" if answers else "invalid"
    if verdict == "valid" and not answers:
        verdict = "invalid"  # 판단은 valid인데 남은 게 없으면 다시 묻는다
    follow = out.get("follow_up") if isinstance(out.get("follow_up"), str) else ""
    return Judgement(verdict, answers if verdict == "valid" else {}, follow)


def reask_question(card: HelpCard, targets: list[Target], follow_up: str, text: str) -> str:
    """같은 항목을 다시 묻는다. LLM 문장은 자연스러우면 앞에 두고, 질문 목록은 항상 붙인다.

    (LLM 문장만 쓰면 다시 물을 항목을 빠뜨리는 경우가 있어서 목록으로 보장한다)
    """
    card.asked = {**card.asked, **{t.key: card.asked.get(t.key, 0) + 1 for t in targets}}
    card.last_asked = [t.key for t in targets]
    lead = " ".join(follow_up.split())[:300]
    echo = len(_squash(text)) >= 8 and _squash(text)[:15] in _squash(lead)
    if not lead or echo or re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", lead):
        lead = "조금만 더 알려 주세요."
    return "\n".join([lead, *(f"• {t.question}" for t in targets)])


def greet(card: HelpCard, goal: Goal | None) -> str:
    about = f" '{goal.title}' 목표를 하다가 생긴 일이군요." if goal else ""
    return (
        f"'{card.title}'에서 막히셨군요.{about} 상황을 조금 여쭤보고, 비슷한 문제를 먼저 풀어 본 "
        "동료들의 해결 경험을 이름 없이 찾아 드릴게요."
    )


def start(session: Session, card: HelpCard) -> None:
    """카드를 만들면 인사와 첫 질문을 남긴다."""
    goal = session.get(Goal, card.goal_id) if card.goal_id else None
    question = next_question(card)
    card.messages.append(HelpMessage(role="assistant", text=f"{greet(card, goal)}\n\n{question}"))
    card.status = HelpCardStatus.CHATTING
    _step(card, "대화 시작", "막힌 점부터 여쭤봤어요")


def reply(session: Session, llm: LLM, card: HelpCard, text: str) -> bool:
    """사용자 메시지 → 판단 → 저장 → 다시 묻기 또는 다음 질문. 찾아볼 준비가 되면 True."""
    asked_now = [BY_KEY[k] for k in card.last_asked or [] if k in BY_KEY]
    card.messages.append(HelpMessage(role="user", text=text))
    card.status = HelpCardStatus.CHATTING
    j = judge(llm, card, text, asked_now)
    merged = dict(card.answers)
    for k, v in j.answers.items():
        merged[k] = v if not merged.get(k) or v in merged[k] else f"{merged[k]} {v}"
    card.answers = merged

    # 다시 물을 항목: 엉뚱한 답·LLM 실패면 방금 물은 항목 전부(선택 항목 포함),
    # 부분 답이면 빠진 필수 항목만. (선택 항목까지 다시 물으면 정상 답에도 되묻는 일이 잦았다)
    open_ = [
        t for t in asked_now if not card.answers.get(t.key) and card.asked.get(t.key, 0) < MAX_ASK
    ]
    reask = open_ if j.verdict != "valid" else [t for t in open_ if t.required]
    turns = sum(1 for m in card.messages if m.role == "assistant")
    if reask and turns < MAX_TURNS:
        # LLM 문장은 엉뚱한 답에 다시 물을 때만 쓴다. 부분 답에서는 이미 답한 것을 다시
        # 묻는 문장이 많아 규칙 질문만 쓴다.
        follow = j.follow_up if j.verdict == "invalid" else ""
        ack = _ack(j.answers)
        card.messages.append(
            HelpMessage(role="assistant", text=ack + reask_question(card, reask, follow, text))
        )
        return False
    if is_ready(card):
        card.messages.append(
            HelpMessage(
                role="assistant",
                text="정리 고마워요! 이 내용으로 비슷한 문제를 해결한 동료들의 경험을 찾아볼게요.",
            )
        )
        return True
    question = next_question(card)
    card.messages.append(HelpMessage(role="assistant", text=f"{_ack(j.answers)}{question}"))
    return False


def _ack(found: dict[str, str]) -> str:
    return f"{', '.join(BY_KEY[k].label for k in found)} 정리했어요. " if found else ""


# ---------- 2. 해결 경험 찾기 ----------


@dataclass(frozen=True)
class Found:
    resolution: Resolution
    score: float


def situation(card: HelpCard) -> str:
    """검색어: 막힌 업무 이름 + 막힌 점 + 시도한 것 + 기술 + 담당 업무."""
    parts = [card.title] + [card.answers.get(k, "") for k in ("blocker", "tried", "stack", "task")]
    return "\n".join(p for p in parts if p and p != NONE_TEXT)


def search(session: Session, embedder: Embedder, me_id: int, queries: list[str]) -> list[Found]:
    """같은 회사 동료(본인 제외)의 공개 해결 경험 중 비슷한 것.

    같은 문제는 하나만, 한 사람은 2개까지. 다른 회사 사람의 경험은 찾지 않는다.
    """
    qvecs = [normalize(v) for v in embedder.embed(queries)]
    me = session.get(User, me_id)
    rows = session.execute(
        select(Resolution, ResolutionEmbedding.vector)
        .join(ResolutionEmbedding, ResolutionEmbedding.resolution_id == Resolution.id)
        .join(User, User.id == Resolution.user_id)
        .where(
            User.company_id == (me.company_id if me else None),
            Resolution.user_id != me_id,
            Resolution.shared.is_(True),
            ResolutionEmbedding.model == embedder.model,
        )
    ).all()
    scored = sorted(
        (Found(r, round(max(dot(q, unpack(v)) for q in qvecs), 4)) for r, v in rows),
        key=lambda f: -f.score,
    )
    picked: list[Found] = []
    seen: set[str] = set()
    per_author: dict[int, int] = {}
    for f in scored:
        if f.score < settings.solution_min_similarity:
            break
        r = f.resolution
        if r.problem in seen or per_author.get(r.user_id, 0) >= MAX_PER_AUTHOR:
            continue
        seen.add(r.problem)
        per_author[r.user_id] = per_author.get(r.user_id, 0) + 1
        picked.append(f)
        if len(picked) == MAX_SOLUTIONS:
            break
    return picked


REWRITE_SYSTEM = """\
너는 사내 지식 검색 도우미다. 막힌 업무 상황을 읽고, 동료들이 업무일지에 '[문제] … [해결] …'로
남겼을 법한 문제 문장을 2개 만든다. 같은 문제를 더 일반적인 말로 바꿔 쓴다.
예) PG 테스트 서버 결제 승인 타임아웃 → "외부 API 응답 지연으로 요청 실패", "결제 연동 오류"
→ {"queries": ["외부 API 응답 지연으로 요청 실패", "결제 연동 오류"]}"""

REWRITE_SCHEMA = {
    "type": "object",
    "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["queries"],
}

SUMMARY_SYSTEM = """\
너는 사내 AI 도우미다. [동료 해결 경험]은 다른 동료들이 업무일지에 남긴 문제와 해결이다.
사용자의 [막힌 상황]과 비교해, 경험마다 사용자에게 보여 줄 카드를 쓴다.

- title: 어떤 해결인지 15자 안팎의 명사구
- summary: 그 동료가 어떻게 해결했는지 1~2문장. '~했어요' 체. 경험에 없는 내용은 쓰지 않는다.
- why: 사용자 상황과 어떤 점이 비슷한지 1문장
- 누가 했는지 알 수 있는 이름·직함은 쓰지 않는다. (익명)
- id는 [동료 해결 경험]에 있는 것만 쓴다.

예) → {"solutions": [{"id": 3, "title": "타임아웃 늘리고 재시도",
   "summary": "응답이 느린 외부 서버의 타임아웃을 3초에서 10초로 늘리고, 실패하면 간격을 두고 두 번
   다시 요청했어요. 그 뒤로 승인 실패가 없어졌어요.",
   "why": "외부 서버 응답이 느려 요청이 끊기는 점이 같아요."}]}"""

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "solutions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                    "why": {"type": "string"},
                },
                "required": ["id", "title", "summary", "why"],
            },
        }
    },
    "required": ["solutions"],
}


def anonymize(text: str, names: list[str]) -> str:
    for name in sorted(names, key=len, reverse=True):
        if len(name) >= 2:
            text = text.replace(name, "동료")
    return re.sub(r"\s+", " ", text).strip()


def summarize(
    llm: LLM, card: HelpCard, found: list[Found], names: list[str]
) -> list[dict[str, Any]]:
    """찾은 경험 → 익명 카드. LLM이 실패하거나 빠뜨린 경험은 원문으로 채운다."""
    base = {
        f.resolution.id: {
            "title": f.resolution.problem[:30],
            "summary": f.resolution.solution,
            "why": f"'{card.title}'와(과) 비슷한 문제를 해결한 경험이에요.",
        }
        for f in found
    }
    exp = "\n".join(
        f"- id={f.resolution.id} | 문제: {f.resolution.problem} | 해결: {f.resolution.solution}"
        for f in found
    )
    try:
        out = llm.complete_json(
            SUMMARY_SYSTEM,
            f"[막힌 상황]\n{situation(card)}\n\n[동료 해결 경험]\n{exp}",
            SUMMARY_SCHEMA,
        )
    except LLMError:
        out = {}
    for row in out.get("solutions") or []:
        if not isinstance(row, dict) or row.get("id") not in base:
            continue
        for key in ("title", "summary", "why"):
            v = row.get(key)
            if isinstance(v, str) and v.strip():
                base[row["id"]][key] = v.strip()
    limits = {"title": SOLUTION_TITLE_MAX, "summary": SOLUTION_SUMMARY_MAX, "why": SOLUTION_WHY_MAX}
    return [
        {k: clip(anonymize(v, names), limits[k]) for k, v in base[f.resolution.id].items()}
        | {"found": f}
        for f in found
    ]


def find_solutions(session: Session, llm: LLM, embedder: Embedder, card: HelpCard) -> None:
    """정리한 상황으로 동료 해결 경험을 찾아 최대 3개를 카드에 남긴다. 임베딩 실패는 EmbedError."""
    with langfuse().start_as_current_observation(
        name="help-find-solutions", as_type="agent", input={"card_id": card.id, "title": card.title}
    ) as span:
        query = situation(card)
        _step(card, "상황 정리", ", ".join(BY_KEY[k].label for k in card.answers if k in BY_KEY))
        found = search(session, embedder, card.user_id, [query])
        _step(card, "동료 해결 경험 검색", f"{len(found)}건 찾았어요")
        if not found:
            try:
                out = llm.complete_json(REWRITE_SYSTEM, f"[막힌 상황]\n{query}", REWRITE_SCHEMA)
                more = [q.strip() for q in out.get("queries") or [] if isinstance(q, str)][:2]
            except LLMError:
                more = []
            if more:
                found = search(session, embedder, card.user_id, more)
                _step(card, "다른 표현으로 다시 검색", f"'{more[0]}' 등 · {len(found)}건 찾았어요")
        # 이름 가리기는 서버 안에서만 한다. 회사와 상관없이 모든 이름을 가려 더 안전하게.
        names = list(session.scalars(select(User.name)))
        card.solutions.clear()
        session.flush()
        for rank, s in enumerate(summarize(llm, card, found, names), start=1):
            f: Found = s.pop("found")
            card.solutions.append(
                HelpSolution(resolution_id=f.resolution.id, rank=rank, similarity=f.score, **s)
            )
        _step(
            card,
            "해결 경험 정리",
            f"{len(found)}개를 이름 없이 정리했어요" if found else "비슷한 경험이 없어요",
        )
        card.status = HelpCardStatus.CHOOSING
        span.update(output=[{"id": f.resolution.id, "score": f.score} for f in found])


def skip_search(card: HelpCard) -> None:
    """검색 서버(임베딩)를 쓸 수 없을 때. 해결 경험 없이 고르기 단계로 넘겨,
    '맞는 게 없음'을 골라 내 상황만으로 가이드를 받을 수 있게 한다. (카드가 막히지 않게)"""
    card.solutions.clear()
    _step(card, "동료 해결 경험 검색", "지금은 검색을 쓸 수 없어 내 상황만으로 가이드를 만들어요")
    card.status = HelpCardStatus.CHOOSING


# ---------- 3. 고르기와 가이드 ----------

GUIDE_SYSTEM = """\
너는 사내 AI 도우미다. 사용자의 [막힌 상황]과, 사용자가 고른 [참고할 해결 경험]을 바탕으로
사용자가 지금 무엇을 하면 되는지 해결 가이드를 쓴다.

- headline: 한 문장 요약 ("~부터 해 보세요")
- steps: 지금 해 볼 순서 3~5개. 사용자 상황(기술, 담당 업무, 이미 해 본 것)에 맞춰 구체적으로.
  이미 해 본 것은 다시 권하지 않는다.
- check: 해결됐는지 확인하는 방법 1문장
- [참고할 해결 경험]이 없으면 사용자 상황만으로 일반적인 순서를 쓴다.
- 존댓말 '~해 보세요' 체. 누가 했는지는 쓰지 않는다."""

GUIDE_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "steps": {"type": "array", "items": {"type": "string"}},
        "check": {"type": "string"},
    },
    "required": ["headline", "steps", "check"],
}


class ChooseError(Exception):
    pass


def guide(llm: LLM, card: HelpCard, chosen: HelpSolution | None) -> dict[str, Any]:
    ref = f"{chosen.title}: {chosen.summary}" if chosen else "(없음)"
    fallback = {
        "headline": f"'{chosen.title}' 방법을 내 상황에 맞게 적용해 보세요."
        if chosen
        else "막힌 지점을 작게 나눠 원인부터 확인해 보세요.",
        "steps": [chosen.summary] if chosen else [],
        "check": "같은 상황을 다시 만들어 문제가 사라졌는지 확인해 보세요.",
    }
    if not chosen:
        fallback["steps"] = [
            "문제가 생기는 조건(입력, 환경, 시점)을 한 줄씩 적어 보세요.",
            "가장 의심되는 조건 하나만 바꿔서 다시 시도해 보세요.",
            "같은 목표를 하는 동료에게 정리한 내용을 공유하고 물어보세요.",
        ]
    try:
        out = llm.complete_json(
            GUIDE_SYSTEM,
            f"[막힌 상황]\n{situation(card)}\n\n[참고할 해결 경험]\n{ref}",
            GUIDE_SCHEMA,
        )
    except LLMError:
        out = {}
    steps = [s for s in out.get("steps") or [] if isinstance(s, str) and s.strip()]
    headline = out.get("headline") if isinstance(out.get("headline"), str) else ""
    check = out.get("check") if isinstance(out.get("check"), str) else ""
    return {
        "headline": clip(headline.strip() or fallback["headline"], GUIDE_HEADLINE_MAX),
        "steps": [clip(s, GUIDE_STEP_MAX) for s in (steps or fallback["steps"])[:GUIDE_STEPS]],
        "check": clip(check.strip() or fallback["check"], GUIDE_CHECK_MAX),
    }


def build_report(card: HelpCard, chosen: HelpSolution | None, g: dict[str, Any]) -> dict[str, Any]:
    def section(group: str) -> list[dict[str, str]]:
        return [
            {"label": t.label, "text": card.answers[t.key]}
            for t in TARGETS
            if t.group == group and card.answers.get(t.key)
        ]

    return {
        "detail": section("detail"),
        "task": section("task"),
        "blocker": section("blocker"),
        "solution": {"title": chosen.title, "summary": chosen.summary, "why": chosen.why}
        if chosen
        else None,
        "guide": g,
    }


class EditError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def edit_report(card: HelpCard, changes: dict[str, Any]) -> None:
    """사용자가 리포트를 직접 고친다. 보낸 섹션만 바꾼다.

    상세 정보·담당 업무·막힌 점은 그 섹션 항목(라벨)만, 해결 가이드는 한 줄 요약·단계·확인 방법.
    동료가 남긴 '참고한 해결'은 고치지 않는다. 길이는 AI가 쓸 때와 같은 한도로 줄인다.
    """
    if card.status != HelpCardStatus.REPORTED or card.report is None:
        raise EditError("리포트가 아직 없어요", 409)
    report = dict(card.report)
    for group in ("detail", "task", "blocker"):
        if group not in changes:
            continue
        labels = [t.label for t in TARGETS if t.group == group]
        rows = []
        for row in changes[group]:
            if row["label"] not in labels:
                raise EditError(f"'{row['label']}'은(는) {GROUP_TITLE[group]} 항목이 아니에요")
            text = clip(row["text"], ANSWER_MAX)
            if text:
                rows.append({"label": row["label"], "text": text})
        rows.sort(key=lambda r: labels.index(r["label"]))
        report[group] = rows
    if "guide" in changes:
        g = changes["guide"]
        steps = [clip(x, GUIDE_STEP_MAX) for x in g["steps"] if x.strip()][:GUIDE_STEPS]
        headline, check = clip(g["headline"], GUIDE_HEADLINE_MAX), clip(g["check"], GUIDE_CHECK_MAX)
        if not headline or not steps:
            raise EditError("한 줄 요약과 단계는 하나 이상 있어야 해요")
        report["guide"] = {"headline": headline, "steps": steps, "check": check}
    card.report = report
    _step(card, "리포트 수정", "직접 고쳤어요")


def choose(session: Session, llm: LLM, card: HelpCard, solution_id: int | None) -> None:
    """해결 경험 하나를 고른다(없으면 None). 그 경험 주인 정원에 꽃, 그리고 해결 가이드 리포트."""
    if card.status == HelpCardStatus.REPORTED:
        raise ChooseError("이미 리포트가 있어요")
    if card.status != HelpCardStatus.CHOOSING:
        raise ChooseError("해결 경험을 먼저 찾아야 해요")
    chosen = None
    if solution_id is not None:
        chosen = next((s for s in card.solutions if s.id == solution_id), None)
        if chosen is None:
            raise ChooseError("이 카드의 해결 경험이 아니에요")
        chosen.chosen = True
        r = session.get(Resolution, chosen.resolution_id) if chosen.resolution_id else None
        if r is not None and r.user_id != card.user_id:
            session.add(
                Flower(
                    owner_user_id=r.user_id,
                    help_card_id=card.id,
                    resolution_id=r.id,
                    topic=card.title,
                    problem_text=r.problem,
                    solution_text=r.solution,
                )
            )
            _step(card, "꽃 피우기", "해결 경험을 남긴 동료 정원에 꽃을 피웠어요")
    g = guide(llm, card, chosen)
    _step(card, "해결 가이드 작성", g["headline"])
    card.report = build_report(card, chosen, g)
    card.status = HelpCardStatus.REPORTED


def _step(card: HelpCard, name: str, detail: str) -> None:
    card.steps = [
        *card.steps,
        {"name": name, "detail": detail, "at": datetime.now().isoformat(timespec="seconds")},
    ]
