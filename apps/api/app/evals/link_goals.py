"""일지 → 목표 연결을 모델 × 프롬프트 버전 조합으로 비교한다.

정답이 있는 예시 일지(app/evals/data/link_goals.jsonl)를 실제 연결 코드(구조 파서 + 규칙 + LLM)로
돌려 작업마다 맞는 목표를 골랐는지 센다.

    uv run python -m app.evals.link_goals                                   # .env의 모델·버전
    uv run python -m app.evals.link_goals --models qwen3:8b qwen3:4b --prompts v1 v2
    uv run python -m app.evals.link_goals --models qwen3:4b --no-langfuse   # 화면 표만

점수 (작업 단위):
- accuracy: 정답 목표에 연결(확정 또는 우체통)되거나, 정답이 '목표 없음'일 때 연결되지 않은 비율
- confirmed: 정답 목표에 바로 확정된(확신도 ≥ LINK_CONFIRM_THRESHOLD) 비율. 우체통 없이 맞힌 비율
- exact: 일지의 모든 작업을 맞힌 일지 비율
- latency_ms: 일지 하나를 처리한 시간 (규칙만으로 끝나면 LLM 시간 0)

.env에 Langfuse 키가 있으면 예시 일지를 Langfuse 데이터셋(link-goals)으로 올리고, 조합마다
데이터셋 실험(run)을 하나씩 만든다. Langfuse > Datasets > link-goals에서 run끼리 점수와 각 일지의
LLM 입력·출력을 나란히 비교할 수 있다.
"""

import argparse
import json
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.tracing import langfuse
from app.services.goal_mapping import GoalInfo, map_goals
from app.services.journal_structure import parse_structure
from app.services.linker import pair_drafts
from app.services.llm import LLM, LLMError, OllamaLLM
from app.services.prompts import Prompt, load_prompt

DATA = Path(__file__).resolve().parent / "data" / "link_goals.jsonl"
DATASET = "link-goals"


def load_cases(path: Path = DATA) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def predict(case: dict[str, Any], llm: LLM, prompt: Prompt) -> dict[str, Any]:
    """일지 하나를 연결해 작업 → {goal, confidence, method}를 돌려준다."""
    goals = [
        GoalInfo(g["id"], g["title"], g.get("shared", False), g.get("done_criteria"),
                 g.get("company"))
        for g in case["goals"]
    ]  # fmt: skip
    titles = {g.id: g.title for g in goals}
    _, rest = pair_drafts(case["journal"])
    structure = parse_structure(rest)
    started = time.perf_counter()
    tasks: dict[str, Any] = {}
    error = None
    if structure is not None:
        try:
            mapping = map_goals(structure, goals, llm, prompt)
        except LLMError as e:
            error, mapping = str(e), None
        if mapping is not None:
            pairs = [
                (t, m)
                for g, m in zip(structure.groups, mapping.groups, strict=True)
                for t in g.tasks
            ]
            pairs += list(zip(structure.loose, mapping.loose, strict=True))
            for task, m in pairs:
                tasks[task.text] = {
                    "goal": titles.get(m.goal_id),
                    "confidence": round(m.confidence, 2),
                    "method": m.method,
                }
    return {
        "tasks": tasks,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "error": error,
    }


@dataclass(frozen=True)
class Score:
    accuracy: float
    confirmed: float
    exact: bool
    wrong: list[str]


def score(output: dict[str, Any], expected: dict[str, str | None]) -> Score:
    tasks = output.get("tasks", {})
    linked_at = settings.link_pending_threshold
    confirmed_at = settings.link_confirm_threshold
    right = confirmed = 0
    wrong: list[str] = []
    for text, want in expected.items():
        got = tasks.get(text)
        goal = got["goal"] if got and got["confidence"] >= linked_at else None
        if got is not None and goal == want:
            right += 1
            if want is None or got["confidence"] >= confirmed_at:
                confirmed += 1
        else:
            wrong.append(f"{text} → {goal if got else '(작업을 못 찾음)'} (정답 {want})")
    extra = [t for t in tasks if t not in expected]
    wrong += [f"{t} (정답에 없는 작업)" for t in extra]
    n = len(expected) or 1
    return Score(right / n, confirmed / n, not wrong, wrong)


def _evaluations(output: dict[str, Any], expected: dict[str, str | None]) -> list[Any]:
    from langfuse import Evaluation

    s = score(output, expected)
    comment = "\n".join(s.wrong) or "모두 맞음"
    return [
        Evaluation(name="accuracy", value=s.accuracy, comment=comment),
        Evaluation(name="confirmed", value=s.confirmed),
        Evaluation(name="exact", value=1.0 if s.exact else 0.0),
        Evaluation(name="latency_ms", value=float(output.get("latency_ms", 0))),
    ]


@dataclass
class RunSummary:
    model: str
    prompt: str
    accuracy: float
    confirmed: float
    exact: float
    latency_ms: float
    errors: int
    wrong: list[str]
    url: str | None = None


def summarize(model: str, prompt: Prompt, rows: list[tuple[dict, dict]]) -> RunSummary:
    scores = [score(out, case["expected"]) for case, out in rows]
    return RunSummary(
        model=model,
        prompt=prompt.label,
        accuracy=statistics.mean(s.accuracy for s in scores),
        confirmed=statistics.mean(s.confirmed for s in scores),
        exact=statistics.mean(1.0 if s.exact else 0.0 for s in scores),
        latency_ms=statistics.mean(out["latency_ms"] for _, out in rows),
        errors=sum(1 for _, out in rows if out.get("error")),
        wrong=[
            f"[{case['id']}] {w}"
            for (case, _), s in zip(rows, scores, strict=True)
            for w in s.wrong
        ],
    )


def run_local(cases: list[dict], llm: LLM, prompt: Prompt) -> list[tuple[dict, dict]]:
    return [(case, predict(case, llm, prompt)) for case in cases]


def sync_dataset(cases: list[dict]) -> None:
    """예시 일지를 Langfuse 데이터셋으로 올린다. 같은 id면 덮어쓴다."""
    lf = langfuse()
    try:
        lf.get_dataset(DATASET)
    except Exception:
        lf.create_dataset(
            name=DATASET, description="업무일지 '오늘 한 일' → 목표 연결 정답 예시 (app/evals)"
        )
    for case in cases:
        lf.create_dataset_item(
            dataset_name=DATASET,
            id=f"{DATASET}-{case['id']}",
            input={"journal": case["journal"], "goals": case["goals"]},
            expected_output=case["expected"],
            metadata={"case": case["id"], "note": case.get("note", "")},
        )


def run_langfuse(
    cases: list[dict], llm: LLM, model: str, prompt: Prompt
) -> tuple[list[tuple[dict, dict]], str | None]:
    """조합 하나를 Langfuse 데이터셋 실험(run)으로 돌린다."""
    rows: list[tuple[dict, dict]] = []

    def task(*, item: Any, **_: Any) -> dict[str, Any]:
        # 데이터셋 항목이 기준이다. (예전에 올린 예시가 남아 있어도 그대로 돈다)
        case = {
            "id": (item.metadata or {}).get("case", item.id),
            "journal": item.input["journal"],
            "goals": item.input["goals"],
            "expected": item.expected_output or {},
        }
        out = predict(case, llm, prompt)
        rows.append((case, out))
        return out

    def evaluator(*, output: Any, expected_output: Any, **_: Any) -> list[Any]:
        return _evaluations(output, expected_output)

    dataset = langfuse().get_dataset(DATASET)
    result = dataset.run_experiment(
        name="link-goals",
        run_name=f"{model} · {prompt.label} · {prompt.sha}",
        description=prompt.description,
        task=task,
        evaluators=[evaluator],
        max_concurrency=1,  # 로컬 Ollama는 한 번에 하나씩 돌려야 지연 시간을 비교할 수 있다
        metadata={"model": model, **prompt.metadata()},
    )
    return rows, getattr(result, "dataset_run_url", None)


def print_table(runs: list[RunSummary]) -> None:
    head = (
        f"{'모델':<16}{'프롬프트':<18}{'정확도':>8}{'바로확정':>9}"
        f"{'전부맞음':>9}{'평균ms':>9}{'오류':>5}"
    )
    print(head)
    print("-" * len(head))
    for r in sorted(runs, key=lambda r: (-r.accuracy, r.latency_ms)):
        print(
            f"{r.model:<16}{r.prompt:<18}{r.accuracy:>8.0%}{r.confirmed:>9.0%}{r.exact:>9.0%}"
            f"{r.latency_ms:>9.0f}{r.errors:>5}"
        )
    for r in runs:
        if r.url:
            print(f"\n{r.model} · {r.prompt}: {r.url}")
        if r.wrong:
            print(f"\n틀린 작업 ({r.model} · {r.prompt})")
            for w in r.wrong:
                print(f"  - {w}")


def main(make_llm: Callable[[str], LLM] | None = None, argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="일지 → 목표 연결 모델·프롬프트 비교")
    parser.add_argument("--models", nargs="+", default=[settings.link_model or settings.llm_model])
    parser.add_argument("--prompts", nargs="+", default=[settings.link_goals_prompt])
    parser.add_argument("--cases", type=Path, default=DATA, help="정답 예시 jsonl")
    parser.add_argument("--no-langfuse", action="store_true", help="Langfuse에 올리지 않는다")
    args = parser.parse_args(argv)

    make_llm = make_llm or (lambda model: OllamaLLM(model=model))
    cases = load_cases(args.cases)
    use_langfuse = not args.no_langfuse and bool(
        settings.langfuse_public_key and settings.langfuse_secret_key.get_secret_value()
    )
    if use_langfuse:
        sync_dataset(cases)
    runs: list[RunSummary] = []
    for model in args.models:
        llm = make_llm(model)
        for version in args.prompts:
            prompt = load_prompt("link_goals", version)
            print(f"실행: {model} · {prompt.label} ({len(cases)}개 일지)", flush=True)
            url = None
            if use_langfuse:
                rows, url = run_langfuse(cases, llm, model, prompt)
            else:
                rows = run_local(cases, llm, prompt)
            summary = summarize(model, prompt, rows)
            summary.url = url
            runs.append(summary)
    if use_langfuse:
        langfuse().flush()
    print()
    print_table(runs)


if __name__ == "__main__":
    main()
