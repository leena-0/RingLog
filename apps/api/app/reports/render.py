r"""리포트 HTML → PDF (WeasyPrint).

WeasyPrint는 Pango(시스템 라이브러리)가 필요하다. Docker 이미지에는 Pango를 설치한다.
한글 글꼴은 저장소의 fonts/NanumGothic*.ttf를 쓴다 (아래 FONTS_DIR).
이 TTF는 원본에서 한자·힌팅·VTT 표(TSI*)를 뺀 것이다. HarfBuzz 서브셋은 모르는 표를 그대로
PDF에 넣어서, 원본을 쓰면 PDF가 200KB 넘게 커진다. 다시 만들 때:
  pyftsubset NanumGothic.ttf --no-hinting --drop-tables+=TSI0,TSI1,TSI2,TSI3,TSI5 \
    --unicodes=U+0020-024F,U+02B0-02FF,U+1100-11FF,U+2000-2BFF,U+3000-303F,U+3130-318F,\
U+3200-32FF,U+AC00-D7A3,U+FF00-FFEF \
    --name-IDs='*' --name-legacy --name-languages='*' --notdef-outline
로컬 macOS는 `brew install pango` 후 쓸 수 있다.
Windows는 MSYS2에서 `pacman -S mingw-w64-x86_64-pango`를 설치하고
환경 변수 WEASYPRINT_DLL_DIRECTORIES=C:\msys64\mingw64\bin 을 둔다.
API 서버가 Pango 없이도 뜨도록 weasyprint는 PDF를 만들 때 불러온다.
"""

from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from app.reports.facts import (
    RECOGNITION_RULE,
    GoalFacts,
    ReportFacts,
    fmt_delta,
    fmt_num,
    merge_quotes,
)
from app.reports.narrative import Narrative, PriorityLine
from app.reports.periods import PeriodKind

TEMPLATES = Path(__file__).parent / "templates"

# PDF 글꼴은 저장소에 넣은 NanumGothic(보통·굵게, SIL OFL 1.1, fonts/OFL.txt) 하나로 고정한다.
# 서버에 어떤 글꼴이 깔려 있든 같은 결과가 나오고, PDF에는 쓴 글자만 담겨(서브셋) 작다.
# (Noto Sans CJK가 쓰이면 서브셋해도 한 건이 약 300KB였다.)
FONTS_DIR = Path(__file__).parent / "fonts"
REPORT_FONT = "Ringtopia Report"
_FONT_FILES = {400: "NanumGothic.ttf", 700: "NanumGothicBold.ttf"}

# 기본 글꼴에 없는 글자(이모지, 일본어 등 일지 원문에 섞인 것)만 아래 글꼴에서 가져온다.
# 그 글자만 담기므로 그런 글자가 없는 리포트는 크기가 늘지 않는다.
KOREAN_FONTS = ["NanumGothic", "Noto Sans CJK KR", "Noto Sans KR", "Apple SD Gothic Neo"]
EMOJI_FONTS = ["Noto Color Emoji", "Apple Color Emoji", "Segoe UI Emoji"]


def font_faces() -> Markup:
    """저장소 글꼴을 PDF 기본 글꼴로 쓰는 @font-face. 경로는 file:// 주소라 서버 위치와 상관없다."""
    rules = [
        f'@font-face {{ font-family: "{REPORT_FONT}"; font-weight: {weight}; '
        f'src: url("{(FONTS_DIR / name).as_uri()}"); }}'
        for weight, name in _FONT_FILES.items()
    ]
    return Markup("\n  ".join(rules))


_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),  # 일지 원문은 반드시 이스케이프한다
    trim_blocks=True,
    lstrip_blocks=True,
)


def css_string(value: object) -> Markup:
    """<style> 안에 넣을 CSS 문자열. HTML 이스케이프(&#34;)는 CSS에서 풀리지 않아 따로 처리한다."""
    text = str(value)
    for ch, code in (("\\", "\\5C "), ('"', "\\22 "), ("<", "\\3C "), ("\n", "\\A ")):
        text = text.replace(ch, code)
    return Markup(f'"{text}"')


_env.filters["css"] = css_string
_env.filters["num"] = fmt_num
_env.filters["delta"] = fmt_delta
_env.filters["md"] = lambda d: f"{d.month}/{d.day}"
_env.filters["ymd"] = lambda d: f"{d:%Y.%m.%d}"
_env.filters["merge_quotes"] = merge_quotes

STATUS_WORD = {"todo": "시작 전", "in_progress": "진행 중", "done": "완료"}
TREND_WORD = {"improved": "개선", "worsened": "악화", "flat": "변화 없음"}
LINK_WORD = {"pending": "확인 대기", "rejected": "거절"}
SOURCE_WORD = {"plan": "계획 항목", "idle": "활동 없는 목표", "pending": "확인 대기 연결"}
TYPE_WORD = {
    "done": "수행",
    "plan": "계획",
    "blocker": "어려움",
    "other": "기타",
    "resolution": "해결 기록",
}


@dataclass(frozen=True)
class AgendaTopic:
    """LLM이 실패했을 때 코드가 계산한 1on1 논의 후보."""

    label: str
    text: str
    evidence: list


def fallback_agenda(facts: ReportFacts) -> list[AgendaTopic]:
    # 미뤄진 계획은 리포트에 따로(코드 계산) 적으므로 여기 넣지 않는다.
    # 해결 기록이 있는 막힌 점은 논의 후보가 아니다.
    topics = [
        AgendaTopic("미해결 막힌 점", b.evidence.quote, [b.evidence])
        for b in facts.unresolved_blockers
    ]
    # 두 목표 후보에 걸린 항목도 한 번만: '어느 목표에 연결할지 확인'
    seen: set[int] = set()
    for n in facts.pending_in_period:
        if n.item_id in seen or not n.evidence:
            continue
        seen.add(n.item_id)
        goals = [m.goal_title for m in facts.pending_in_period if m.item_id == n.item_id]
        topics.append(
            AgendaTopic(
                "확인 대기 연결", f"{' 또는 '.join(goals)} 중 어디에 연결할지 확인", [n.evidence]
            )
        )
    topics += [AgendaTopic("활동 없는 목표", g.title, []) for g in facts.idle_goals]
    return topics


def priority_lines(facts: ReportFacts, n: Narrative) -> list[PriorityLine]:
    """LLM이 정리한 줄 + LLM이 빠뜨린 후보. 후보는 하나도 사라지지 않는다."""
    lines = list(n.priorities)
    used = {c.key for line in lines for c in line.candidates}
    lines += [PriorityLine("", [c]) for c in facts.priority_candidates() if c.key not in used]
    return lines


def goal_relation(g: GoalFacts, n: Narrative) -> tuple[list[str], str | None]:
    """(등록된 KPI 가설들, 이 기간 단계 AI 문장). 인과는 사용자가 등록한 가설만 보여준다."""
    hypotheses = [
        f"{k.name}: {k.hypothesis or f'{g.title} → {k.name} (가설 미등록)'}" for k in g.kpis
    ]
    return hypotheses, n.relations.get(g.goal_id)


def render_html(facts: ReportFacts, narrative: Narrative) -> str:
    weekly = facts.period.kind == PeriodKind.WEEK
    template = _env.get_template("weekly.html" if weekly else "evaluation.html")
    return template.render(
        f=facts,
        n=narrative,
        rule=RECOGNITION_RULE,
        font_faces=font_faces(),
        fonts=Markup(
            ", ".join(css_string(name) for name in [REPORT_FONT, *KOREAN_FONTS, *EMOJI_FONTS])
        ),
        status_word=STATUS_WORD,
        trend_word=TREND_WORD,
        link_word=LINK_WORD,
        source_word=SOURCE_WORD,
        type_word=TYPE_WORD,
        relation=lambda g: goal_relation(g, narrative),
        priorities=priority_lines(facts, narrative) if weekly else [],
        fallback_agenda=fallback_agenda(facts) if weekly else [],
        period_word={"week": "주간", "quarter": "분기", "half": "반기"}[facts.period.kind],
    )


def html_to_pdf(html: str) -> bytes:
    from weasyprint import HTML  # Pango가 없으면 여기서 OSError

    return HTML(string=html, base_url=str(TEMPLATES)).write_pdf()


def render_pdf(facts: ReportFacts, narrative: Narrative) -> bytes:
    return html_to_pdf(render_html(facts, narrative))
