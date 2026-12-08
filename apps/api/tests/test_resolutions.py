from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ItemType, Journal, Resolution
from app.seed import seed
from app.services.linker import process_journal
from app.services.resolutions import mask, parse_pairs
from tests.factories import member
from tests.fakes import ScriptedLLM

HR_JOURNAL = """\
- 오늘 한 일
  1. AI 면접 프로젝트
     - 면접 파이프라인 분석
- 잘된 점
  1. 카테고리별 질문 정확도가 눈에 띄게 좋아짐
- 어려웠던 점 · 해결
  1. [문제] 면접 영상 업로드가 30초 넘으면 타임아웃
     [해결] 업로드를 5MB 청크로 나누고, 서버 타임아웃을 60초로 늘림 → 실패 0건
  2. [문제] GA 이벤트가 앱/웹에서 중복 집계
     [해결] 아직 (도움 필요)
  3. [문제] 회고 일정이 밀림
     [해결] 팀장님께 고정 안건으로 요청 (비공개)
- 내일 계획
  1. AI 면접 프로젝트 배포 설계"""


class TestParse:
    def test_hr_format(self) -> None:
        pairs = parse_pairs(HR_JOURNAL)
        assert [(p.problem.text, p.solution and p.solution.text, p.shared) for p in pairs] == [
            (
                "면접 영상 업로드가 30초 넘으면 타임아웃",
                "업로드를 5MB 청크로 나누고, 서버 타임아웃을 60초로 늘림 → 실패 0건",
                True,
            ),
            ("GA 이벤트가 앱/웹에서 중복 집계", None, True),
            ("회고 일정이 밀림", "팀장님께 고정 안건으로 요청", False),
        ]
        for p in pairs:  # 위치가 원문과 맞는다
            assert HR_JOURNAL[p.problem.start : p.problem.end] == p.problem.text
            if p.solution:
                assert HR_JOURNAL[p.solution.start : p.solution.end] == p.solution.text

    def test_inline_and_missing_solution(self) -> None:
        raw = "오늘은 배포 했습니다.\n[문제] 빌드가 느림 [해결] 캐시 켬.\n[문제] 테스트 실패"
        pairs = parse_pairs(raw)
        assert [(p.problem.text, p.solution and p.solution.text) for p in pairs] == [
            ("빌드가 느림", "캐시 켬"),
            ("테스트 실패", None),
        ]

    def test_mask_keeps_offsets_and_hides_pairs(self) -> None:
        masked = mask(HR_JOURNAL, parse_pairs(HR_JOURNAL))
        assert len(masked) == len(HR_JOURNAL)
        assert "[문제]" not in masked and "청크" not in masked
        assert masked.count("\n") == HR_JOURNAL.count("\n")
        assert "면접 파이프라인 분석" in masked and "배포 설계" in masked

    def test_old_format_has_no_pairs(self) -> None:
        assert parse_pairs("- 개선할 점(어려웠던 점)\n  1. 서버가 느림") == []


def test_linker_saves_pairs(session: Session) -> None:
    user = member("나")
    session.add(user)
    session.flush()
    journal = Journal(user_id=user.id, raw_text=HR_JOURNAL, work_date=date(2026, 12, 4))
    session.add(journal)
    session.commit()

    def no_llm(*_):
        raise AssertionError("목표 후보가 없으면 LLM을 부르지 않는다")

    llm = ScriptedLLM(no_llm)
    assert process_journal(session, journal, llm)

    kinds = [(i.item_type, i.text) for i in journal.items]
    assert (ItemType.DONE, "면접 파이프라인 분석") in kinds
    assert (ItemType.PLAN, "AI 면접 프로젝트 배포 설계") in kinds
    assert [t for k, t in kinds if k == ItemType.BLOCKER] == [
        "면접 영상 업로드가 30초 넘으면 타임아웃",
        "GA 이벤트가 앱/웹에서 중복 집계",
        "회고 일정이 밀림",
    ]
    rows = session.scalars(select(Resolution).order_by(Resolution.id)).all()
    assert [(r.problem, r.shared) for r in rows] == [
        ("면접 영상 업로드가 30초 넘으면 타임아웃", True),
        ("회고 일정이 밀림", False),
    ]
    assert all(not i.links for i in journal.items if i.item_type == ItemType.RESOLUTION)

    # 다시 분류하면 해결 경험도 새로 만든다 (이전 것은 항목과 함께 지워짐)
    assert process_journal(session, journal, llm, force=True)
    assert len(session.scalars(select(Resolution)).all()) == 2


def test_seed_journals_match_parser(session: Session) -> None:
    """시드가 직접 만든 항목과, 같은 원문을 규칙으로 읽은 결과가 같아야 한다."""
    seed(session)
    rows = session.scalars(select(Resolution)).all()
    assert len(rows) == 8 and sum(not r.shared for r in rows) == 1
    by_solution = {r.solution_item_id: r for r in rows}
    for journal in session.scalars(select(Journal)):
        pairs = parse_pairs(journal.raw_text)
        solved = [p for p in pairs if p.solution]
        items = [i for i in journal.items if i.item_type == ItemType.RESOLUTION]
        assert [(p.solution.start, p.solution.end) for p in solved] == [
            (i.start_offset, i.end_offset) for i in items
        ]
        for p, item in zip(solved, items, strict=True):
            r = by_solution[item.id]
            assert (r.problem_item.start_offset, r.shared) == (p.problem.start, p.shared)


def test_free_form_journal_hides_pairs_from_llm(session: Session) -> None:
    user = member("나")
    session.add(user)
    session.flush()
    raw = (
        "오늘은 면접 파이프라인 분석 했습니다.\n"
        "[문제] 면접 영상 업로드가 30초 넘으면 타임아웃 [해결] 업로드를 5MB 청크로 나눔"
    )
    journal = Journal(user_id=user.id, raw_text=raw, work_date=date(2026, 12, 4))
    session.add(journal)
    session.commit()
    llm = ScriptedLLM(
        lambda *_: {
            "items": [
                {"quote": "면접 파이프라인 분석", "type": "done", "goals": []},
                # LLM이 가려진 구간을 지어내도 원문 위치를 못 찾아 버려진다
                {
                    "quote": "면접 영상 업로드가 30초 넘으면 타임아웃",
                    "type": "blocker",
                    "goals": [],
                },
            ]
        }
    )
    assert process_journal(session, journal, llm)
    assert "청크" not in llm.calls[0][1]  # LLM 프롬프트에 쌍이 없다
    assert [(i.item_type, i.text) for i in journal.items] == [
        (ItemType.DONE, "면접 파이프라인 분석"),
        (ItemType.BLOCKER, "면접 영상 업로드가 30초 넘으면 타임아웃"),
        (ItemType.RESOLUTION, "업로드를 5MB 청크로 나눔"),
    ]
