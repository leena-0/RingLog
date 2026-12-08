from app.services.journal_structure import Section, header_of, parse_structure
from app.services.linker import pair_drafts

EXAMPLE = """\
- 오늘 한 일
  1. AI 면접 프로젝트
     - 면접 파이프라인 분석
     - 서버 인프라 종희실장님 문의
  2. GA Insight
     - AI 질문 탭 카테고리별 강화

- 잘된 점
  1. 카테고리별 질문 정확도가 눈에 띄게 좋아짐

- 어려웠던 점 · 해결
  1. [문제] 면접 영상 업로드가 30초 넘으면 타임아웃
     [해결] 업로드를 5MB 청크로 나누고, 서버 타임아웃을 60초로 늘림 → 실패 0건
  2. [문제] GA 이벤트가 앱/웹에서 중복 집계
     [해결] 아직 (도움 필요)

- 내일 계획
  1. GA Insight 카테고리별 usecase 튜닝
  2. AI 면접 프로젝트 배포 설계"""


def texts(lines) -> list[str]:
    return [line.text for line in lines]


def test_groups_are_goals_and_children_are_tasks() -> None:
    _, rest = pair_drafts(EXAMPLE)  # [문제]·[해결]은 가린 뒤 읽는다
    s = parse_structure(rest)
    assert s is not None
    assert [(g.title.text, texts(g.tasks)) for g in s.groups] == [
        ("AI 면접 프로젝트", ["면접 파이프라인 분석", "서버 인프라 종희실장님 문의"]),
        ("GA Insight", ["AI 질문 탭 카테고리별 강화"]),
    ]
    assert s.loose == []
    assert texts(s.lines(Section.GOOD)) == ["카테고리별 질문 정확도가 눈에 띄게 좋아짐"]
    assert texts(s.lines(Section.HARD)) == []  # 쌍은 가려져 남는 줄이 없다
    assert texts(s.lines(Section.PLAN)) == [
        "GA Insight 카테고리별 usecase 튜닝",
        "AI 면접 프로젝트 배포 설계",
    ]
    for line in [t for g in s.groups for t in [g.title, *g.tasks]]:
        assert EXAMPLE[line.start : line.end] == line.text  # 원문 위치 그대로


def test_childless_numbered_line_is_a_task() -> None:
    raw = "- 오늘 한 일\n  1. 결제\n     - 재시도 수정\n  2. 팀 주간 회의 참석\n  3. 문서 정리"
    s = parse_structure(raw)
    assert [(g.title.text, texts(g.tasks)) for g in s.groups] == [("결제", ["재시도 수정"])]
    assert texts(s.loose) == ["팀 주간 회의 참석", "문서 정리"]


def test_slack_bullets_and_deeper_indent() -> None:
    raw = (
        "• 오늘 한 일\n    1. 온보딩 가이드\n        ◦ 3장 초안 작성\n"
        "            ▪ 인터뷰 반영\n    2. 디자인 시스템\n        ◦ 버튼 문서화\n"
        "• 내일 계획\n    1. 4장 작성"
    )
    s = parse_structure(raw)
    assert [(g.title.text, texts(g.tasks)) for g in s.groups] == [
        ("온보딩 가이드", ["3장 초안 작성", "인터뷰 반영"]),  # 더 깊은 줄도 그 묶음의 작업
        ("디자인 시스템", ["버튼 문서화"]),
    ]
    assert texts(s.lines(Section.PLAN)) == ["4장 작성"]


def test_flat_lines_use_markers() -> None:
    raw = (
        "오늘 한 일\n1. 고객 문의 자동 분류\n- 라벨링 기준표 작성\n- 교차 라벨링 30건\n"
        "2. 팀 회식 장소 예약\n잘된 점\n- 기준표 덕분에 빨라짐"
    )
    s = parse_structure(raw)
    assert [(g.title.text, texts(g.tasks)) for g in s.groups] == [
        ("고객 문의 자동 분류", ["라벨링 기준표 작성", "교차 라벨링 30건"])
    ]
    assert texts(s.loose) == ["팀 회식 장소 예약"]
    assert texts(s.lines(Section.GOOD)) == ["기준표 덕분에 빨라짐"]


def test_bullets_only_are_loose_tasks() -> None:
    s = parse_structure("- 오늘 한 일\n  - 재시도 간격 조정\n  - 노트북 교체")
    assert s.groups == [] and texts(s.loose) == ["재시도 간격 조정", "노트북 교체"]


def test_preamble_is_kept_apart() -> None:
    s = parse_structure("12/8 업무일지\n오늘 한 일:\n- 가이드 수정")
    assert texts(s.loose) == ["가이드 수정"]
    assert texts(s.lines(Section.PREAMBLE)) == ["12/8 업무일지"]


def test_no_done_section_returns_none() -> None:
    assert parse_structure("오늘은 가이드 2장 수정했습니다.") is None
    assert parse_structure("- 내일 계획\n  1. 배포") is None


def test_headers() -> None:
    for text, section in [
        ("오늘 한 일", Section.DONE),
        ("[오늘 한 일]", Section.DONE),
        ("오늘 한 일:", Section.DONE),
        ("잘된 점", Section.GOOD),
        ("어려웠던 점 · 해결", Section.HARD),
        ("내일 계획", Section.PLAN),
        ("내일 할 일", Section.PLAN),
    ]:
        assert header_of(text) == section, text
    for text in ["면접 파이프라인 분석", "AI 면접 프로젝트", "오늘 한 일을 정리하고 공유함"]:
        assert header_of(text) is None, text


def test_empty_numbered_items_are_skipped() -> None:
    s = parse_structure("- 오늘 한 일\n  1. 관리자 페이지 오류 수정\n  2.\n  3. \n- 잘된 점\n  1.")
    assert texts(s.loose) == ["관리자 페이지 오류 수정"]
    assert s.lines(Section.GOOD) == []
