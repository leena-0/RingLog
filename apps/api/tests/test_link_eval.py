import pytest

from app.evals import link_goals as ev
from app.services.done_extraction import done_section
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
    if case.get("llm_only"):  # 한 일과 계획이 섞인 문장: 파서로는 못 나누고 LLM만 맞힌다
        assert all(text in case["journal"] for text in case["expected"])
        return
    _, rest = pair_drafts(case["journal"])
    s = parse_structure(rest)
    assert s is not None
    tasks = [t.text for g in s.groups for t in g.tasks] + [t.text for t in s.loose]
    assert sorted(tasks) == sorted(case["expected"])


def test_case_ids_are_unique() -> None:
    assert len({c["id"] for c in CASES}) == len(CASES)


def perfect_extraction(case: dict) -> dict:
    """정답대로 뽑는 가짜 LLM 응답: 묶음의 작업은 묶음 제목을 parent_text로."""
    _, rest = pair_drafts(case["journal"])
    s = parse_structure(rest)
    items = [
        {"parent_text": g.title.text, "text": t.text, "type": "done"}
        for g in s.groups
        for t in g.tasks
    ]
    items += [{"parent_text": None, "text": t.text, "type": "done"} for t in s.loose]
    return {"items": items}


def fake_llm(cases: list[dict]) -> ScriptedLLM:
    """사용자 프롬프트(가린 원문)를 보고 그 일지의 정답 추출을 돌려준다."""
    prompt = load_prompt("link_goals")

    def sent(case: dict) -> str:
        rest = pair_drafts(case["journal"])[1]
        start, end = done_section(rest, parse_structure(rest).done_span())
        return prompt.render(journal=rest[start:end])

    by_text = {sent(c): c for c in cases}
    return ScriptedLLM(lambda system, user, schema: perfect_extraction(by_text[user]))


# 상위 프로젝트 이름이 목표 이름과 같거나 포함되는 일지. 나머지는 우체통 추천에 달렸다.
BY_NAME = {
    "user-example", "slack-bullets", "flat-no-indent", "no-matching-goal",
    "test1-basic", "test2-general-work", "test4-solved-in-hard", "test5-english-terms",
}  # fmt: skip


@pytest.mark.parametrize("case", [c for c in CASES if not c.get("llm_only")], ids=lambda c: c["id"])
def test_perfect_extraction(case: dict) -> None:
    out = ev.predict(case, fake_llm(CASES), load_prompt("link_goals"))
    s = ev.score(out, case["expected"])
    assert s.found == 1.0, s.wrong
    if case["id"] in BY_NAME:
        assert (s.accuracy, s.confirmed, s.exact) == (1.0, 1.0, True), s.wrong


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


def test_cli_runs_locally(capsys, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(ev, "load_cases", lambda path=None: CASES[:2])

    def make_llm(model: str):
        return fake_llm(CASES)

    args = ["--models", "fake-a", "fake-b", "--no-langfuse", "--no-embed"]
    ev.main(make_llm, [*args, "--reports", str(tmp_path)])
    out = capsys.readouterr().out
    assert "fake-a" in out and "fake-b" in out and "link_goals@" in out

    # 모델별 리포트 2개 + 비교 리포트
    reports = sorted(p.name for p in tmp_path.iterdir())
    assert len(reports) == 3 and reports[-1].endswith("_비교.md")
    one = next(p for p in tmp_path.iterdir() if p.name.endswith("_fake-a.md"))
    text = one.read_text(encoding="utf-8")
    assert "**모델**: fake-a" in text and "## 작업별 연결" in text
    row = (
        "| 면접 파이프라인 분석 | AI 면접 프로젝트 | AI 면접 프로젝트 | exact "
        "| AI 면접 프로젝트 | ✅ |"
    )
    assert row in text
    compare = (tmp_path / reports[-1]).read_text(encoding="utf-8")
    assert compare.count("| fake-") == 2


def test_unavailable_model_is_skipped(capsys, monkeypatch, tmp_path) -> None:
    from app.services.llm import LLMError

    monkeypatch.setattr(ev, "load_cases", lambda path=None: CASES[:1])

    def make_llm(model: str):
        raise LLMError("키 없음")

    ev.main(make_llm, ["--models", "없는모델", "--no-langfuse", "--no-report", "--no-embed"])
    assert "건너뜀: 없는모델 (키 없음)" in capsys.readouterr().out


def test_suggestion_in_mailbox_counts_as_linked_but_not_confirmed() -> None:
    expected = {"a": "목표1", "b": "목표2"}
    out = {
        "tasks": {
            "a": {"goal": "목표2", "candidates": ["목표2", "목표1"], "confidence": 0.6},
            "b": {"goal": "목표2", "candidates": ["목표2"], "confidence": 0.9},
        }
    }
    s = ev.score(out, expected)
    assert (s.accuracy, s.confirmed) == (1.0, 0.5)
