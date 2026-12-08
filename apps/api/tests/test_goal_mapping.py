from app.services.goal_mapping import (
    GoalInfo,
    Match,
    map_items,
    match_parent,
    rule_match,
    text_similarity,
)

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


def fake_embed(table: dict[str, list[float]]):
    """문장에 들어 있는 낱말의 벡터를 더하고 정규화한다."""

    def embed(texts):
        out = []
        for text in texts:
            v = [0.0, 0.0, 0.0, 0.01]
            for word, vec in table.items():
                if word in text:
                    v = [a + b for a, b in zip(v, vec, strict=True)]
            n = sum(x * x for x in v) ** 0.5
            out.append([x / n for x in v])
        return out

    return embed


EMBED = fake_embed({"면접": [1, 0, 0, 0], "영상": [1, 0, 0, 0], "GA": [0, 1, 0, 0],
                    "이벤트": [0, 1, 0, 0], "결제": [0, 0, 1, 0]})  # fmt: skip


def test_map_items_order_alias_name_suggest() -> None:
    items = [
        ("가이드 3장", "GA 작업"),  # 별칭
        ("파이프라인 분석", "AI 면접 프로젝트"),  # 이름
        ("영상 분석 병목 측정", "면접 서비스"),  # 추천 (임베딩)
        ("팀 주간 회의 참석", None),  # 비슷한 목표 없음
    ]
    out = map_items(items, GOALS, aliases={"ga작업": 2}, embed=EMBED, min_similarity=0.55)
    assert out[0] == [Match(2, 1.0, "alias")]
    assert out[1] == [Match(1, 1.0, "exact")]
    [suggested] = out[2]
    assert suggested.goal_id == 1 and suggested.method == "suggest-embed"
    assert 0.5 <= suggested.confidence < 0.8  # 우체통으로 간다
    assert out[3] == []


def test_alias_for_goal_not_in_candidates_is_ignored() -> None:
    out = map_items([("x", "GA 작업")], GOALS, aliases={"ga작업": 99}, embed=None)
    assert all(m.method != "alias" for m in out[0])


def test_close_scores_suggest_two_goals() -> None:
    out = map_items([("결제 실패 재시도", None)], GOALS, embed=EMBED, min_similarity=0.55)
    assert sorted(m.goal_id for m in out[0]) == [3, 4]  # 두 결제 목표가 똑같이 비슷하다


def test_falls_back_to_text_similarity_without_embeddings() -> None:
    def broken(texts):
        raise RuntimeError("임베딩 서버 없음")

    out = map_items([("이벤트 대시보드 필터", "GA Insight 정리")], GOALS, embed=broken)
    [m] = out[0]
    assert m.goal_id == 2 and m.method == "suggest-text"
    assert map_items([("노트북 교체", None)], GOALS, embed=None) == [[]]


def test_text_similarity() -> None:
    assert text_similarity("GA Insight", "GA Insight 고도화") > 0.6
    assert text_similarity("노트북 교체", "결제 모듈 안정화") == 0.0
