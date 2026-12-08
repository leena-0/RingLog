import pytest

from app.evals import link_goals as ev
from app.services.journal_structure import parse_structure
from app.services.linker import pair_drafts
from app.services.prompts import load_prompt
from tests.fakes import ScriptedLLM

CASES = ev.load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_cases_match_the_parser(case: dict) -> None:
    """정답의 작업 문장이 파서가 뽑는 작업과 정확히 같아야 점수가 의미 있다."""
    titles = {g["title"] for g in case["goals"]}
    assert all(want is None or want in titles for want in case["expected"].values())
    _, rest = pair_drafts(case["journal"])
    s = parse_structure(rest)
    assert s is not None
    tasks = [t.text for g in s.groups for t in g.tasks] + [t.text for t in s.loose]
    assert sorted(tasks) == sorted(case["expected"])


def test_case_ids_are_unique() -> None:
    assert len({c["id"] for c in CASES}) == len(CASES)


def answer_from_expected(case: dict):
    """정답대로 답하는 가짜 LLM: 사용자 프롬프트의 id를 보고 정답 목표를 고른다."""
    ids = {g["title"]: g["id"] for g in case["goals"]}
    _, rest = pair_drafts(case["journal"])
    s = parse_structure(rest)
    answers = {}
    for i, g in enumerate(s.groups):
        answers[f"g{i + 1}"] = case["expected"][g.tasks[0].text]
    for i, t in enumerate(s.loose):
        answers[f"t{i + 1}"] = case["expected"][t.text]

    def respond(system: str, user: str, schema: dict) -> dict:
        rows = []
        for key, want in answers.items():
            if f"id={key} " in user:
                rows.append({"id": key, "goal_id": ids.get(want, 0), "confidence": 0.9})
        return {"matches": rows}

    return respond


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_perfect_answers_score_full(case: dict) -> None:
    out = ev.predict(case, ScriptedLLM(answer_from_expected(case)), load_prompt("link_goals", "v2"))
    s = ev.score(out, case["expected"])
    assert (s.accuracy, s.exact) == (1.0, True), s.wrong


def test_score_counts_wrong_low_confidence_and_extra() -> None:
    expected = {"a": "목표1", "b": None, "c": "목표2", "d": "목표1"}
    out = {
        "tasks": {
            "a": {"goal": "목표1", "confidence": 0.9, "method": "llm"},  # 맞음, 바로 확정
            "b": {
                "goal": "목표1",
                "confidence": 0.3,
                "method": "llm",
            },  # 0.5 미만 = 연결 안 됨
            "c": {"goal": "목표2", "confidence": 0.6, "method": "llm"},  # 맞음, 우체통
            "d": {"goal": "목표2", "confidence": 0.9, "method": "llm"},  # 틀림
            "e": {"goal": None, "confidence": 0.0, "method": "llm"},  # 정답에 없는 작업
        },
        "latency_ms": 10,
    }
    s = ev.score(out, expected)
    assert s.accuracy == 0.75
    assert s.confirmed == 0.5  # a, b
    assert not s.exact
    assert len(s.wrong) == 2


def test_cli_runs_locally(capsys, monkeypatch) -> None:
    monkeypatch.setattr(ev, "load_cases", lambda path=None: CASES[:2])
    by_id = {c["id"]: c for c in CASES[:2]}

    def make_llm(model: str):
        def respond(system: str, user: str, schema: dict) -> dict:
            case = next(c for c in by_id.values() if all(g["title"] in user for g in c["goals"]))
            return answer_from_expected(case)(system, user, schema)

        return ScriptedLLM(respond)

    ev.main(make_llm, ["--models", "fake-a", "fake-b", "--prompts", "v1", "v2", "--no-langfuse"])
    out = capsys.readouterr().out
    assert out.count("100%") >= 4
    assert "fake-a" in out and "link_goals/v1" in out and "link_goals/v2" in out
