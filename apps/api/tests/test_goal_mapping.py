from app.services.goal_mapping import GoalInfo, Match, match_parent, rule_match

GOALS = [
    GoalInfo(1, "AI 면접 프로젝트"),
    GoalInfo(2, "GA Insight 고도화", shared=True),
    GoalInfo(3, "결제 모듈 안정화"),
    GoalInfo(4, "결제 웹훅 안정화"),
]


def test_rule_match() -> None:
    assert rule_match("AI 면접 프로젝트", GOALS) == Match(1, 1.0, "exact")
    assert rule_match("ai면접프로젝트!", GOALS) == Match(1, 1.0, "exact")  # 공백·기호·대소문자 무시
    assert rule_match("GA Insight", GOALS) == Match(2, 0.9, "contains")
    assert rule_match("결제", GOALS) is None  # 두 글자 줄임말은 정하지 않는다
    assert rule_match("안정화", GOALS) is None  # 여러 목표에 들어 있다
    assert rule_match("면접 서비스", GOALS) is None


def test_match_parent() -> None:
    assert match_parent("AI 면접 프로젝트", GOALS) == Match(1, 1.0, "exact")
    assert match_parent(None, GOALS) == Match(None, 0.0, "no-parent")
    assert match_parent("사내 행사", GOALS) == Match(None, 0.0, "no-match")
    assert match_parent("AI 면접 프로젝트", []) == Match(None, 0.0, "no-match")
