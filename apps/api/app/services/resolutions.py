"""업무일지 '어려웠던 점 · 해결'에서 [문제]·[해결] 쌍을 읽는다.

    - 어려웠던 점 · 해결
      1. [문제] 면접 영상 업로드가 30초 넘으면 타임아웃
         [해결] 업로드를 5MB 청크로 나누고, 서버 타임아웃을 60초로 늘림 → 실패 0건
      2. [문제] GA 이벤트가 앱/웹에서 중복 집계
         [해결] 아직 (도움 필요)

표시가 있어서 LLM 없이 규칙으로 읽는다. 한 줄에 이어 써도 된다: `[문제] … [해결] …`
- [해결]이 없거나 '아직'으로 시작하면 해결 경험 없이 문제(어려움)만 남는다.
- 해결 끝에 `(비공개)`를 붙이면 막힌 일 도우미가 쓰지 않는다.
- 표시가 없는 일지(예전 형식)는 지금처럼 linker의 LLM이 어려움 항목을 뽑는다.
"""

import re
from dataclasses import dataclass

PROBLEM = re.compile(r"\[\s*문제\s*\]")
SOLUTION = re.compile(r"\[\s*해결\s*\]")
PRIVATE = re.compile(r"\(\s*비공개\s*\)")
UNSOLVED = re.compile(r"^(아직|미해결|해결\s*못|진행\s*중|-)")
_TRIM = " \t.,;·"


@dataclass(frozen=True)
class Span:
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Pair:
    problem: Span
    solution: Span | None  # None이면 아직 못 푼 문제
    shared: bool = True
    marked: tuple[int, int] = (0, 0)  # 표시부터 해결 끝까지. LLM에는 이 구간을 가린다.


def _span(raw: str, start: int, end: int) -> Span | None:
    """raw[start:end]에서 앞뒤 공백·문장부호를 뺀 구간."""
    while start < end and raw[start] in _TRIM + "\n":
        start += 1
    while end > start and raw[end - 1] in _TRIM + "\n":
        end -= 1
    return Span(raw[start:end], start, end) if end > start else None


def _line_end(raw: str, pos: int, stop: int) -> int:
    nl = raw.find("\n", pos, stop)
    return stop if nl < 0 else nl


def parse_pairs(raw: str) -> list[Pair]:
    pairs: list[Pair] = []
    marks = list(PROBLEM.finditer(raw))
    for i, m in enumerate(marks):
        limit = marks[i + 1].start() if i + 1 < len(marks) else len(raw)
        sol = SOLUTION.search(raw, m.end(), limit)
        problem_end = sol.start() if sol else _line_end(raw, m.end(), limit)
        problem_end = min(problem_end, _line_end(raw, m.end(), limit))
        problem = _span(raw, m.end(), problem_end)
        if problem is None:
            continue
        if sol is None:
            pairs.append(Pair(problem, None, marked=(m.start(), problem.end)))
            continue
        sol_end = _line_end(raw, sol.end(), limit)
        body = _span(raw, sol.end(), sol_end)
        marked = (m.start(), sol_end)
        if body is None or UNSOLVED.match(body.text):
            pairs.append(Pair(problem, None, marked=marked))
            continue
        private = PRIVATE.search(body.text)
        if private:
            body = _span(raw, body.start, body.start + private.start()) or body
        pairs.append(Pair(problem, body, shared=private is None, marked=marked))
    return pairs


def mask(raw: str, pairs: list[Pair]) -> str:
    """쌍이 있는 구간을 같은 길이의 공백으로 바꾼다. 원문 위치(offset)는 그대로다."""
    chars = list(raw)
    for p in pairs:
        s, e = p.marked
        for i in range(s, e):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)
