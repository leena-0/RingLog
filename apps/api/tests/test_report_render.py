"""리포트 HTML·PDF. PDF 테스트는 Pango가 있어야 한다.

로컬에 Pango가 없으면 PDF 테스트는 건너뛴다. CI는 REQUIRE_PDF=1로 건너뛰지 않고 실패시킨다.
"""

import io
import os
import re
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.models import ItemType, LinkStatus
from app.reports.facts import ReportFacts, collect
from app.reports.narrative import Claim, Narrative, PriorityLine
from app.reports.periods import quarter_period, week_of
from app.reports.render import REPORT_FONT, render_html, render_pdf
from tests.report_helpers import WEEK_START, Part, build_world, done, write


def _pdf_available() -> str | None:
    try:
        import weasyprint  # noqa: F401
    except OSError as e:  # Pango를 찾지 못함
        return str(e).splitlines()[0]
    return None


_PDF_ERROR = _pdf_available()
needs_pdf = pytest.mark.skipif(
    _PDF_ERROR is not None and not os.environ.get("REQUIRE_PDF"),
    reason=f"WeasyPrint를 쓸 수 없음 (brew install pango): {_PDF_ERROR}",
)


@pytest.fixture
def w(session: Session) -> dict:
    w = build_world(session)
    me, guide, payment = w["me"], w["guide"], w["payment"]
    w["mon"] = write(
        session,
        me,
        WEEK_START,
        done("가이드 1장 <script>alert(1)</script> 작성", guide),
        done("재시도 로직 수정", payment),
        channel="C0123ABCD",
        ts="1764496800.123456",
    )
    write(
        session,
        me,
        date(2026, 12, 1),
        done("고객 안내 문서 작성", guide, status=LinkStatus.PENDING),
        done("결제 화면 문서화", payment, status=LinkStatus.REJECTED),
        Part("테스트 서버가 느림", ItemType.BLOCKER, [(payment, LinkStatus.CONFIRMED)]),
        Part("스테이징 배포", ItemType.PLAN, [(payment, LinkStatus.CONFIRMED)]),
    )
    return w


@pytest.fixture
def weekly(session: Session, w: dict) -> ReportFacts:
    return collect(
        session, w["me"].id, week_of(WEEK_START), slack_base_url="https://acme.slack.com"
    )


@pytest.fixture
def evaluation(session: Session, w: dict) -> ReportFacts:
    return collect(session, w["me"].id, quarter_period(w["q4"]))


def text_of(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


class TestWeeklyHtml:
    def test_purpose_notice(self, weekly: ReportFacts) -> None:
        """리포트는 평가·셀프리뷰를 대신하지 않는 참고 자료라고 알린다."""
        text = text_of(render_html(weekly, Narrative(error="down")))
        assert "평가나 셀프리뷰를 대신하지 않으며" in text

    def test_unverified_notice(self, weekly: ReportFacts) -> None:
        text = text_of(render_html(weekly, Narrative(llm_ok=True, verified=False)))
        assert "2차 검증을 하지 못해" in text
        text = text_of(render_html(weekly, Narrative(llm_ok=True, verified=True)))
        assert "2차 검증을 하지 못해" not in text

    def test_disabled_llm_notice(self, weekly: ReportFacts) -> None:
        text = text_of(render_html(weekly, Narrative(error="LLM을 쓰지 않음")))
        assert "AI 요약을 사용하지 않고" in text
        assert "AI 문장을 만들지 못해" not in text

    def test_fallback_without_llm(self, weekly: ReportFacts) -> None:
        html = render_html(weekly, Narrative(error="down"))
        text = text_of(html)
        assert "AI 문장을 만들지 못해" in text
        assert 'class="ai"' not in html  # AI 작성 표시가 하나도 없다
        # 숫자는 코드가 계산한 값
        assert "0.85%" in text and "–0.15%p" in text and "50%" in text
        # 원문 강조, Slack 링크
        assert "<mark>재시도 로직 수정</mark>" in html
        assert "https://acme.slack.com/archives/C0123ABCD/p1764496800123456" in html
        # 이슈·우선순위·아젠다 후보는 코드가 계산해 모두 나온다
        for s in ["테스트 서버가 느림", "스테이징 배포", "디자인 시스템", "고객 안내 문서 작성"]:
            assert s in text
        # 등록 가설을 그대로 보여준다
        assert "등록 가설" in text and "재시도 개선 → 실패율 감소" in text

    def test_appendix_lists_mailbox_pending(self, weekly: ReportFacts) -> None:
        """'확인할 연결 N건'과 인정 기준의 '부록에 따로 적습니다'가 가리키는 부록이 있다."""
        html = render_html(weekly, Narrative(error="down"))
        text = text_of(html)
        assert "부록: 확인을 기다리는 연결과 거절된 연결" in text
        appendix = text[text.index("부록: 확인을") :]
        assert "고객 안내 문서 작성" in appendix and "확인 대기" in appendix
        assert "결제 화면 문서화" in appendix and "거절" in appendix
        assert f"{weekly.pending_total}건 확인할 연결" in text

    def test_no_list_bullets_and_page_break_rules(self, weekly: ReportFacts) -> None:
        """빈 글머리표가 남지 않게 목록(li)을 쓰지 않고, 카드·표 머리를 쪽에서 가르지 않는다."""
        html = render_html(weekly, Narrative(error="down"))
        assert "<li" not in html and "<ul" not in html
        style = html[html.index("<style>") : html.index("</style>")]
        assert "break-after: avoid" in style and ".blocker" in style and ".keep" in style
        assert "<thead>" in html

    def test_tile_labels(self, weekly: ReportFacts) -> None:
        text = text_of(render_html(weekly, Narrative(error="down")))
        assert "목표별 작업일 합계" in text
        # 두 목표에 걸린 항목이 없으면 '중복 제외'를 붙이지 않는다 (있을 때는 facts 테스트에서 센다)
        assert weekly.multi_goal_items == 0
        assert "인정된 수행 항목" in text and "중복 제외" not in text

    def test_raw_text_is_escaped(self, weekly: ReportFacts) -> None:
        html = render_html(weekly, Narrative())
        assert "<script>" not in html
        assert "&lt;script&gt;" in html

    def test_font_css_is_not_html_escaped(self, weekly: ReportFacts) -> None:
        """<style> 안은 HTML 엔티티가 풀리지 않는다. &#34;가 들어가면 한글 폰트가 무시된다."""
        html = render_html(weekly, Narrative())
        style = html[html.index("<style>") : html.index("</style>")]
        assert f'font-family: "{REPORT_FONT}", "NanumGothic", ' in style
        assert "NanumGothic.ttf" in style and "NanumGothicBold.ttf" in style  # 저장소 글꼴
        assert "&#34;" not in style and "&quot;" not in style

    def test_user_name_in_css_is_escaped(self, weekly: ReportFacts) -> None:
        weekly.user_name = '나"; } </style><script>x</script>'
        html = render_html(weekly, Narrative())
        style = html[html.index("<style>") : html.index("</style>")]
        assert "<script>" not in html
        assert "나\\22 ; } \\3C /style>\\3C script>x\\3C /script>" in style

    def test_llm_sections(self, weekly: ReportFacts, w: dict) -> None:
        ev = weekly.all_items[w["mon"].items[1].id]
        cands = weekly.priority_candidates()
        n = Narrative(
            llm_ok=True,
            highlights=[Claim("재시도 로직을 고쳤습니다.", [ev])],
            relations={w["payment"].id: "이번 주는 준비 단계입니다."},
            priorities=[PriorityLine("배포부터 진행합니다.", cands[:1])],
            agenda=[Claim("테스트 서버 문제를 이야기합니다.", [], ["결제 안정화"])],
        )
        text = text_of(render_html(weekly, n))
        assert "AI 요약 재시도 로직을 고쳤습니다." in text
        # 인과는 등록된 가설, 단계만 AI. 가설이 없는 KPI도 표시한다
        assert "등록 가설 결제 실패율: 재시도 개선 → 실패율 감소" in text
        assert "등록 가설 DAU: 결제 안정화 → DAU (가설 미등록)" in text
        assert "AI 정리 이번 주는 준비 단계입니다." in text
        assert "AI 정리 배포부터 진행합니다." in text
        # LLM이 빠뜨린 후보도 그대로 남는다
        for c in cands[1:]:
            assert c.text in text
        assert "AI 문장을 만들지 못해" not in text


class TestEvaluationHtml:
    def test_purpose_notice(self, evaluation: ReportFacts) -> None:
        text = text_of(render_html(evaluation, Narrative(error="down")))
        assert "셀프리뷰를 대신 써 주는 문서가 아니라" in text
        assert "셀프리뷰를 직접 작성해 주세요" in text

    def test_sections(self, evaluation: ReportFacts) -> None:
        text = text_of(render_html(evaluation, Narrative(error="down")))
        assert "평가 근거 패키지" in text and "2026년 4분기" in text
        assert "확정(confirmed)된 목표 연결의 수행(done) 항목만" in text
        assert "시작 1.2% → 현재 0.6% → 목표 0.5% · 달성률 85.7%" in text
        assert "부록: 작업일에서 빠진 항목" in text
        assert "고객 안내 문서 작성" in text and "확인 대기" in text
        assert "결제 화면 문서화" in text and "거절" in text
        assert "2026.11.30" in text  # 날짜별 근거

    def test_llm_sections(self, evaluation: ReportFacts, w: dict) -> None:
        ev = evaluation.all_items[w["mon"].items[1].id]
        n = Narrative(
            llm_ok=True,
            impacts={w["payment"].id: [Claim("재시도 로직을 고쳤습니다.", [ev]),
                                       Claim("타임아웃을 조정했습니다.", [ev])]},
            review=[Claim("꾸준히 작업했습니다.", [ev], label="강점")],
        )  # fmt: skip
        text = text_of(render_html(evaluation, n))
        assert "AI 요약 재시도 로직을 고쳤습니다." in text
        assert "AI 요약 타임아웃을 조정했습니다." in text
        assert "AI 초안 강점 꾸준히 작업했습니다." in text


def pdf_fonts(pdf: bytes) -> set[str]:
    from pypdf import PdfReader

    fonts = set()
    for page in PdfReader(io.BytesIO(pdf)).pages:
        for font in (page["/Resources"].get("/Font") or {}).values():
            fonts.add(str(font.get_object()["/BaseFont"]))
    return fonts


@needs_pdf
class TestPdf:
    def test_weekly_pdf_embeds_korean_font(self, weekly: ReportFacts) -> None:
        from pypdf import PdfReader

        pdf = render_pdf(weekly, Narrative(error="down"))
        assert pdf.startswith(b"%PDF")
        fonts = pdf_fonts(pdf)

        def font_key(value: str) -> str:
            return "".join(ch for ch in value.lower() if ch.isalnum())

        # 저장소 NanumGothic(보통·굵게)만 담긴다. 다른 한글 글꼴이 섞이면 PDF가 몇 배로 커진다.
        assert fonts and all(font_key(REPORT_FONT) in font_key(f) for f in fonts), fonts
        # 서브셋 뒤 약 50KB. 원본 TTF(VTT 표 포함)로 돌아가면 HarfBuzz 환경에서 200KB를 넘는다.
        assert len(pdf) < 100_000, len(pdf)
        text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
        assert "개인 주간 리포트" in text
        assert "재시도 로직 수정" in text

    def test_evaluation_pdf(self, evaluation: ReportFacts) -> None:
        from pypdf import PdfReader

        pdf = render_pdf(evaluation, Narrative(error="down"))
        reader = PdfReader(io.BytesIO(pdf))
        text = "".join(p.extract_text() for p in reader.pages)
        assert "평가 근거 패키지" in text and "부록" in text
