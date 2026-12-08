from app.services.done_extraction import SCHEMA, Extracted, extract_done, locate, validate
from app.services.journal_structure import parse_structure
from app.services.linker import pair_drafts
from app.services.prompts import load_prompt
from tests.fakes import ScriptedLLM

RAW = """\
- 오늘 한 일
1. AI 면접 프로젝트
- 면접 파이프라인 분석
- 서버 인프라 문의
2. 주간 회의 참석
- 어려웠던 점 · 해결
1. [문제] 영상 업로드 오류
[해결] 파일 청크 분할 적용
- 내일 계획
1. 배포 설계"""


def item(text: str, parent: str | None = None, type_: str = "done") -> dict:
    return {"parent_text": parent, "text": text, "type": type_}


def test_extracts_and_validates() -> None:
    _, rest = pair_drafts(RAW)
    span = parse_structure(rest).done_span()
    llm = ScriptedLLM(
        lambda *_: {
            "items": [
                item("면접 파이프라인 분석", "AI 면접 프로젝트"),
                item("- 서버 인프라 문의", "1. AI 면접 프로젝트"),  # 목록 기호는 떼고 찾는다
                item("주간 회의 참석"),
                item("면접 파이프라인을 분석함", "AI 면접 프로젝트"),  # 원문과 다름
                item("면접 파이프라인 분석", "AI 면접 프로젝트"),  # 같은 업무 두 번
                item("배포 설계"),  # '오늘 한 일' 밖
                item("주간 회의 참석", type_="plan"),  # done이 아님
            ]
        }
    )
    rejected: list[dict] = []
    prompt = load_prompt("link_goals")
    got = extract_done(rest, llm, prompt, rejected, within=span)

    ((system, user),) = llm.calls
    assert system == prompt.system
    # '오늘 한 일' 섹션만 보낸다 (첫 줄의 번호부터, 다른 섹션은 없이)
    lines = ["- 오늘 한 일", "1. AI 면접 프로젝트", "- 면접 파이프라인 분석", "- 서버 인프라 문의"]
    assert user == "\n".join([*lines, "2. 주간 회의 참석"])
    assert "청크" not in user and "배포 설계" not in user
    assert [(e.text, e.parent) for e in got] == [
        ("면접 파이프라인 분석", "AI 면접 프로젝트"),
        ("서버 인프라 문의", "AI 면접 프로젝트"),
        ("주간 회의 참석", None),
    ]
    for e in got:
        assert RAW[e.start : e.end] == e.text  # 원문 위치 그대로
    assert [r["reason"] for r in rejected] == [
        "원문에 없거나 중복된 업무",
        "원문에 없거나 중복된 업무",
        "원문에 없거나 중복된 업무",  # '오늘 한 일' 밖의 '배포 설계'는 보내지도 않았다
        "수행 업무가 아님 (plan)",
    ]


def test_unknown_parent_becomes_null() -> None:
    rejected: list[dict] = []
    got = validate("- 가이드 수정", {"items": [item("가이드 수정", "없는 프로젝트")]}, rejected)
    assert got == [Extracted("가이드 수정", 2, 8, None)]
    assert [r["reason"] for r in rejected] == ["원문에 없는 상위"]


def test_bad_output_is_ignored() -> None:
    assert validate("가", {"items": "x"}, []) == []
    assert validate("가", {"items": [1, {"text": 3}]}, []) == []
    assert validate("가 나", {"items": [item("가")]}, []) == [Extracted("가", 0, 1, None)]


def test_locate() -> None:
    assert locate("a, a", " a. ", []) == (0, 1)
    assert locate("a, a", "a", [(0, 1)]) == (3, 4)
    assert locate("a, a", "a", [(0, 1), (3, 4)]) is None
    assert locate("abc", "x", []) is None
    assert locate("1. 2장 수정", "1. 2장 수정", []) == (3, 8)


def test_schema_allows_null_parent() -> None:
    props = SCHEMA["properties"]["items"]["items"]["properties"]
    assert props["parent_text"]["type"] == ["string", "null"]
    assert props["type"]["enum"] == ["done"]
