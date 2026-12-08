from app.services.goal_mapping import SCHEMA, GoalInfo, Match, map_goals, rule_match
from app.services.journal_structure import parse_structure
from app.services.prompts import load_prompt
from tests.fakes import ScriptedLLM

GOALS = [
    GoalInfo(1, "AI 면접 프로젝트", done_criteria="면접 영상 분석 파이프라인 배포"),
    GoalInfo(2, "GA Insight 고도화", shared=True, company="데이터 기반 의사결정"),
    GoalInfo(3, "결제 모듈 안정화"),
    GoalInfo(4, "결제 웹훅 안정화"),
]
PROMPT = load_prompt("link_goals", "v2")


def test_rule_match() -> None:
    assert rule_match("AI 면접 프로젝트", GOALS) == Match(1, 1.0, "exact")
    assert rule_match("ai면접프로젝트!", GOALS) == Match(1, 1.0, "exact")  # 공백·기호·대소문자 무시
    assert rule_match("GA Insight", GOALS) == Match(2, 0.9, "contains")
    assert rule_match("결제", GOALS) is None  # 두 글자 줄임말은 LLM이 정한다
    assert rule_match("안정화", GOALS) is None  # 여러 목표에 들어 있다
    assert rule_match("면접 서비스", GOALS) is None


def structure(raw: str):
    s = parse_structure(raw)
    assert s is not None
    return s


def test_only_unresolved_are_asked() -> None:
    raw = (
        "- 오늘 한 일\n  1. AI 면접 프로젝트\n     - 파이프라인 분석\n"
        "  2. 결제\n     - 웹훅 이벤트 ID 저장\n  3. 팀 회의"
    )
    llm = ScriptedLLM(
        lambda system, user, schema: {
            "matches": [
                {"id": "g2", "goal_id": 4, "confidence": 0.85},
                {"id": "t1", "goal_id": 0, "confidence": 0.9},
            ]
        }
    )
    m = map_goals(structure(raw), GOALS, llm, PROMPT)
    assert m.groups == [Match(1, 1.0, "exact"), Match(4, 0.85, "llm")]
    assert m.loose == [Match(None, 0.0, "llm")]
    assert m.asked == 2
    ((system, user),) = llm.calls
    assert system == PROMPT.system
    assert "goal_id=2 | GA Insight 고도화 | 공동 목표 | 회사 목표: 데이터 기반 의사결정" in user
    assert "id=g2 | 묶음 제목: 결제 | 하위 작업: 웹훅 이벤트 ID 저장" in user
    assert "id=g1" not in user


def test_no_llm_when_rules_decide_everything() -> None:
    def fail(*_):
        raise AssertionError("LLM을 부르면 안 됨")

    raw = "- 오늘 한 일\n  1. AI 면접 프로젝트\n     - 파이프라인 분석"
    m = map_goals(structure(raw), GOALS, ScriptedLLM(fail), PROMPT)
    assert m.groups == [Match(1, 1.0, "exact")] and m.asked == 0


def test_no_candidates_no_llm() -> None:
    raw = "- 오늘 한 일\n  - 노트북 교체"
    m = map_goals(structure(raw), [], ScriptedLLM(lambda *_: {}), PROMPT)
    assert m.loose == [Match(None, 0.0, "none")]


def test_validation_rejects_bad_answers() -> None:
    raw = "- 오늘 한 일\n  - 가\n  - 나\n  - 다\n  - 라"
    llm = ScriptedLLM(
        lambda *_: {
            "matches": [
                {"id": "t1", "goal_id": 99, "confidence": 0.9},  # 후보가 아님
                {"id": "t2", "goal_id": 3, "confidence": "high"},  # 잘못된 확신도
                {"id": "t3", "goal_id": 3, "confidence": 1.7},  # 1로 자른다
                {"id": "t3", "goal_id": 4, "confidence": 0.9},  # 같은 id 두 번
                {"id": "x9", "goal_id": 3, "confidence": 0.9},  # 묻지 않은 id
            ]
        }
    )
    rejected: list[dict] = []
    m = map_goals(structure(raw), GOALS, llm, PROMPT, rejected)
    assert m.loose == [
        Match(None, 0.0, "none"),
        Match(None, 0.0, "none"),
        Match(3, 1.0, "llm"),
        Match(None, 0.0, "none"),  # t4는 답이 없음
    ]
    assert [r["reason"] for r in rejected] == [
        "후보가 아닌 목표",
        "잘못된 확신도 'high'",
        "묻지 않은 id",
        "묻지 않은 id",
        "답이 없음",
        "답이 없음",
        "답이 없음",
    ]


def test_schema_is_small() -> None:
    item = SCHEMA["properties"]["matches"]["items"]
    assert item["required"] == ["id", "goal_id", "confidence"]
