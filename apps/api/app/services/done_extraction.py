"""LLM으로 업무일지 '오늘 한 일'의 수행 업무를 뽑는다. (프롬프트 app/prompts/link_goals.md)

LLM은 업무마다 {parent_text, text, type}을 돌려준다. 서버가 검증한다.
- text는 '오늘 한 일' 원문에 그대로 있어야 한다. 없거나(지어냄·바꿔 씀) 겹치면 버린다.
- type이 done이 아니면 버린다.
- parent_text는 원문에 있는 상위 프로젝트 이름이어야 한다. 원문에 없으면 null로 본다.

LLM에는 '오늘 한 일' 섹션만 보낸다. 섹션은 journal_structure.py가 규칙으로 나눈다.
"""

import re
from dataclasses import dataclass
from typing import Any

from app.services.llm import LLM
from app.services.prompts import Prompt

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "parent_text": {"type": ["string", "null"]},
                    "text": {"type": "string"},
                    "type": {"type": "string", "enum": ["done"]},
                },
                "required": ["parent_text", "text", "type"],
            },
        }
    },
    "required": ["items"],
}

_TRIM = " \t\r\n.,;·"
_LIST_MARKER = re.compile(r"^(?:[-*•◦▪]|\d+[.)])\s+")


@dataclass(frozen=True)
class Extracted:
    text: str
    start: int
    end: int
    parent: str | None  # 상위 프로젝트 이름 (없으면 None)


def _clean(text: str) -> str:
    return _LIST_MARKER.sub("", text.strip(_TRIM)).strip(_TRIM)


def locate(raw: str, quote: str, taken: list[tuple[int, int]]) -> tuple[int, int] | None:
    """인용문이 원문 어디에 있는지 찾는다. 없거나 이미 쓴 자리와 겹치면 None."""
    q = _clean(quote)
    if not q:
        return None
    start = raw.find(q)
    while start >= 0:
        end = start + len(q)
        if all(end <= s or start >= e for s, e in taken):
            return start, end
        start = raw.find(q, start + 1)
    return None


def validate(
    raw: str,
    out: dict[str, Any],
    rejected: list[dict[str, Any]],
    within: tuple[int, int] | None = None,
) -> list[Extracted]:
    """within이 있으면 그 구간('오늘 한 일' 섹션) 안의 업무만 받는다."""
    found: list[Extracted] = []
    taken: list[tuple[int, int]] = []
    rows = out.get("items")
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            continue
        if row.get("type") != "done":
            rejected.append(
                {"text": row["text"], "reason": f"수행 업무가 아님 ({row.get('type')})"}
            )
            continue
        span = locate(raw, row["text"], taken)
        if span is None:
            rejected.append({"text": row["text"], "reason": "원문에 없거나 중복된 업무"})
            continue
        if within is not None and not (within[0] <= span[0] and span[1] <= within[1]):
            rejected.append({"text": row["text"], "reason": "'오늘 한 일' 밖의 내용"})
            continue
        taken.append(span)
        parent = row.get("parent_text")
        parent = _clean(parent) if isinstance(parent, str) else None
        if parent and parent not in raw:
            rejected.append({"text": row["text"], "parent": parent, "reason": "원문에 없는 상위"})
            parent = None
        found.append(Extracted(raw[span[0] : span[1]], *span, parent or None))
    return sorted(found, key=lambda e: e.start)


def done_section(raw: str, span: tuple[int, int]) -> tuple[int, int]:
    """'오늘 한 일' 내용 구간을 줄 단위로 넓힌다. (첫 줄의 번호·들여쓰기까지 LLM에 보이게)"""
    return raw.rfind("\n", 0, span[0]) + 1, span[1]


def extract_done(
    raw: str,
    llm: LLM,
    prompt: Prompt,
    rejected: list[dict[str, Any]] | None = None,
    within: tuple[int, int] | None = None,
) -> list[Extracted]:
    """raw는 [문제]·[해결]을 가린 원문, within은 '오늘 한 일' 내용 구간. 오프셋은 원문 그대로다.

    LLM에는 '오늘 한 일' 섹션만 보낸다. 입력이 짧아 빠르고, 잘된 점·어려웠던 점·내일 계획을
    업무로 착각하거나 섞어 지어낼 여지가 없다.
    """
    rejected = [] if rejected is None else rejected
    start, end = done_section(raw, within) if within is not None else (0, len(raw))
    chunk = raw[start:end]
    out = llm.complete_json(prompt.system, prompt.render(journal=chunk), SCHEMA)
    return [
        Extracted(e.text, e.start + start, e.end + start, e.parent)
        for e in validate(chunk, out, rejected)
    ]
