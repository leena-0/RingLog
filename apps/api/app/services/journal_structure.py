"""정해진 업무일지 형식을 규칙으로 읽는다. (LLM 없음)

    - 오늘 한 일
      1. AI 면접 프로젝트          ← 묶음 제목 = 목표 이름. 항목으로 저장하지 않는다.
         - 면접 파이프라인 분석     ← 그 목표의 작업 (수행 항목)
         - 서버 인프라 문의
      2. GA Insight
         - AI 질문 탭 카테고리별 강화
      3. 팀 주간 회의 참석          ← 하위 줄이 없으면 묶음 없는 작업
    - 잘된 점 / 어려웠던 점 · 해결 / 내일 계획

- 섹션은 제목 줄('오늘 한 일', '잘된 점', '어려웠던 점', '내일 계획' 등)로 나눈다.
- '오늘 한 일'에서 들여쓰기가 가장 얕은 줄이 묶음 제목이고, 그보다 깊은 줄이 그 묶음의 작업이다.
  Slack이 들여쓰기를 없앤 경우에는 번호 줄(1.)을 묶음 제목, 그 뒤의 기호 줄(-, •)을 작업으로 본다.
- '오늘 한 일' 섹션이 없으면 None을 돌려준다. 그런 일지는 linker가 LLM으로 항목을 뽑는다.

[문제]·[해결] 쌍은 resolutions.py가 따로 읽고, 이 파서에는 그 구간을 공백으로 가린 원문이 온다.
오프셋은 원문 그대로라 항목 위치를 원문에서 바로 찾을 수 있다.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum


class Section(StrEnum):
    DONE = "done"  # 오늘 한 일
    GOOD = "good"  # 잘된 점
    HARD = "hard"  # 어려웠던 점
    PLAN = "plan"  # 내일 계획
    PREAMBLE = "preamble"  # 첫 섹션 제목 앞 (날짜, 인사 등)


# 목록 기호: 글머리표, 또는 번호(1. 1) a. 가.) 뒤에 공백
_LINE = re.compile(
    r"^(?P<indent>[ \t　]*)"
    r"(?:(?P<bullet>[-*•◦▪▫‣●○■□➢➤])(?:\s+|$)"
    r"|(?P<num>(?:\d{1,2}|[a-zA-Z]|[가나다라마바사아자차카타파하])[.)])(?:\s+|$))?"
    r"(?P<text>.*)$"
)
_TRIM = " \t　.,;·"
_HEADER_NOISE = re.compile(r"[\s·:：\-_/()\[\]<>【】*#]")
_HEADERS: list[tuple[Section, re.Pattern[str]]] = [
    (
        Section.DONE,
        re.compile(r"(오늘|금일)?(한일|했던일|완료한일|진행한일|업무|작업|한것)(내용|목록)?"),
    ),
    (Section.GOOD, re.compile(r"(잘된점|잘한점|좋았던점|성과)")),
    (Section.HARD, re.compile(r"(어려웠던점|어려운점|막힌점|이슈|문제점?)(및)?(해결)?")),
    (
        Section.PLAN,
        re.compile(r"(내일|다음|향후)?(계획|할일|예정)(업무|작업)?|내일(업무|작업|할것)?"),
    ),
]


@dataclass(frozen=True)
class Line:
    text: str
    start: int
    end: int
    indent: int
    numbered: bool  # 1. a. 가. 같은 번호 기호
    bulleted: bool  # - • 같은 글머리표


@dataclass
class Group:
    """'오늘 한 일'의 묶음: 제목(목표 이름)과 그 아래 작업들."""

    title: Line
    tasks: list[Line] = field(default_factory=list)


@dataclass
class Structure:
    groups: list[Group] = field(default_factory=list)
    loose: list[Line] = field(default_factory=list)  # 묶음 없는 '오늘 한 일' 작업
    other: dict[Section, list[Line]] = field(default_factory=dict)  # 나머지 섹션의 줄

    def lines(self, section: Section) -> list[Line]:
        return self.other.get(section, [])

    def done_span(self) -> tuple[int, int] | None:
        """'오늘 한 일' 섹션 내용의 원문 구간. 내용이 없으면 None."""
        lines = [g.title for g in self.groups] + [t for g in self.groups for t in g.tasks]
        lines += self.loose
        if not lines:
            return None
        return min(line.start for line in lines), max(line.end for line in lines)


def header_of(text: str) -> Section | None:
    """섹션 제목 줄이면 그 섹션. 내용이 있는 작업 줄은 제목으로 보지 않는다."""
    key = _HEADER_NOISE.sub("", text).lower()
    if not key or len(key) > 12:
        return None
    for section, pattern in _HEADERS:
        if pattern.fullmatch(key):
            return section
    return None


def _indent(s: str) -> int:
    return sum(4 if ch == "\t" else 1 for ch in s)


def _lines(raw: str) -> list[tuple[Line, Section | None]]:
    """내용이 있는 줄과, 그 줄이 섹션 제목이면 그 섹션."""
    out: list[tuple[Line, Section | None]] = []
    pos = 0
    for row in raw.split("\n"):
        line_start, pos = pos, pos + len(row) + 1
        m = _LINE.match(row.rstrip("\r"))
        if m is None:
            continue
        start, end = line_start + m.start("text"), line_start + m.end("text")
        while start < end and raw[start] in _TRIM:
            start += 1
        while end > start and raw[end - 1] in _TRIM:
            end -= 1
        if end <= start:
            continue  # 빈 줄, 기호만 있는 줄, [문제]·[해결]이 가려진 줄
        text = raw[start:end]
        line = Line(
            text, start, end, _indent(m.group("indent")),
            numbered=m.group("num") is not None, bulleted=m.group("bullet") is not None,
        )  # fmt: skip
        out.append((line, header_of(text)))
    return out


def _group_by_indent(lines: list[Line]) -> tuple[list[Group], list[Line]]:
    base = min(line.indent for line in lines)
    groups: list[Group] = []
    loose: list[Line] = []
    current: Group | None = None
    for line in lines:
        if line.indent == base:
            current = Group(line)
            groups.append(current)
        elif current is not None:
            current.tasks.append(line)
        else:
            loose.append(line)  # 섹션이 들여쓴 줄로 시작하면 묶음 없이 작업으로 본다
    return _split_childless(groups, loose)


def _group_by_marker(lines: list[Line]) -> tuple[list[Group], list[Line]]:
    """들여쓰기가 모두 같을 때: 번호 줄이 묶음 제목, 그 뒤의 글머리표 줄이 작업."""
    groups: list[Group] = []
    loose: list[Line] = []
    current: Group | None = None
    for line in lines:
        if line.numbered or not line.bulleted:
            current = Group(line)
            groups.append(current)
        elif current is not None:
            current.tasks.append(line)
        else:
            loose.append(line)
    return _split_childless(groups, loose)


def _split_childless(groups: list[Group], loose: list[Line]) -> tuple[list[Group], list[Line]]:
    """하위 작업이 없는 묶음 제목은 그 자체가 작업이다. 원문 순서를 지킨다."""
    real = [g for g in groups if g.tasks]
    single = [g.title for g in groups if not g.tasks]
    return real, sorted(loose + single, key=lambda line: line.start)


def parse_structure(raw: str) -> Structure | None:
    """'오늘 한 일' 섹션이 있으면 구조를, 없으면 None을 돌려준다."""
    by_section: dict[Section, list[Line]] = {}
    current = Section.PREAMBLE
    seen_done = False
    for line, header in _lines(raw):
        if header is not None:
            current = header
            seen_done = seen_done or header == Section.DONE
            continue
        by_section.setdefault(current, []).append(line)
    if not seen_done:
        return None
    done = by_section.pop(Section.DONE, [])
    groups: list[Group] = []
    loose: list[Line] = []
    if done:
        if len({line.indent for line in done}) > 1:
            groups, loose = _group_by_indent(done)
        else:
            groups, loose = _group_by_marker(done)
    return Structure(groups, loose, by_section)
