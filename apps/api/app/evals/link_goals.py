"""일지 → 목표 연결을 모델 × 프롬프트 버전 조합으로 비교한다.

정답이 있는 예시 일지(app/evals/data/link_goals.jsonl)를 실제 연결 코드(구조 파서 + 규칙 + LLM)로
돌려 작업마다 맞는 목표를 골랐는지 센다.

    uv run python -m app.evals.link_goals                                   # .env의 모델·버전
    uv run python -m app.evals.link_goals --models qwen3:8b qwen3:4b --prompts v1 v2
    uv run python -m app.evals.link_goals --models qwen3:4b --no-langfuse   # Langfuse 없이
    uv run python -m app.evals.link_goals --models qwen3:4b openrouter:openai/gpt-4o-mini

모델은 '제공자:모델'로 쓴다. 제공자를 안 쓰면 로컬 Ollama, openrouter:는 OpenRouter
(.env의 OPENROUTER_API_KEY 필요). 실행할 때마다 app/evals/reports/에 조합별 리포트와
비교 리포트(마크다운)를 남긴다.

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
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.tracing import langfuse
from app.services.goal_mapping import GoalInfo, map_goals
from app.services.journal_structure import parse_structure
from app.services.linker import pair_drafts
from app.services.llm import LLM, LLMError, make_llm
from app.services.prompts import Prompt, load_prompt

DATA = Path(__file__).resolve().parent / "data" / "link_goals.jsonl"
DATASET = "link-goals"
REPORTS = Path(__file__).resolve().parent / "reports"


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
    asked = 0
    if structure is not None:
        try:
            mapping = map_goals(structure, goals, llm, prompt)
        except LLMError as e:
            error, mapping = str(e), None
        if mapping is not None:
            asked = mapping.asked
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
        "asked": asked,  # LLM에 물은 묶음·작업 수 (0 = 규칙만으로 끝남)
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
    sha: str = ""
    rows: list[tuple[dict, dict]] | None = None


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
        sha=prompt.sha,
        rows=rows,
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


def _safe(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-._" else "_" for ch in text)


def _mark(got: dict[str, Any], want: str | None) -> str:
    linked = got["goal"] if got["confidence"] >= settings.link_pending_threshold else None
    return "✅" if linked == want else "❌"


def run_report(r: RunSummary, when: datetime) -> str:
    lines = [
        "# 일지 → 목표 연결 평가 리포트",
        "",
        f"**생성 일시**: {when:%Y년 %m월 %d일 %H:%M:%S}  ",
        f"**모델**: {r.model}  ",
        f"**프롬프트**: {r.prompt} ({r.sha})  ",
        f"**정확도**: {r.accuracy:.0%} · **바로 확정**: {r.confirmed:.0%} · "
        f"**전부 맞은 일지**: {r.exact:.0%} · **평균**: {r.latency_ms:,.0f}ms · "
        f"**오류**: {r.errors}",
    ]
    if r.url:
        lines.append(f"**Langfuse**: {r.url}")
    lines += [
        "",
        "---",
        "",
        "## 일지별 결과",
        "",
        "| 일지 | 정확도 | 바로 확정 | LLM 질문 수 | ms | 비고 |",
        "|---|---|---|---|---|---|",
    ]
    for case, out in r.rows or []:
        s = score(out, case["expected"])
        note = out.get("error") or ("모두 맞음" if s.exact else f"{len(s.wrong)}건 틀림")
        lines.append(
            f"| {case['id']} | {s.accuracy:.0%} | {s.confirmed:.0%} | {out.get('asked', 0)} "
            f"| {out['latency_ms']:,} | {note} |"
        )
    lines += ["", "## 틀린 작업", ""]
    lines += [f"- {w}" for w in r.wrong] or ["- 없음"]
    lines += ["", "## 작업별 연결", ""]
    for case, out in r.rows or []:
        lines += [
            f"### {case['id']}",
            "",
            f"> {case.get('note', '')}",
            "",
            "| 작업 | 연결 | 확신도 | 방법 | 정답 | |",
            "|---|---|---|---|---|---|",
        ]
        tasks = out.get("tasks", {})
        for text, want in case["expected"].items():
            got = tasks.get(text) or {"goal": None, "confidence": 0.0, "method": "못 찾음"}
            lines.append(
                f"| {text} | {got['goal'] or '목표 없음'} | {got['confidence']} "
                f"| {got['method']} | {want or '목표 없음'} | {_mark(got, want)} |"
            )
        lines.append("")
    return "\n".join(lines)


def comparison_report(runs: list[RunSummary], when: datetime) -> str:
    cases = len(runs[0].rows or []) if runs else 0
    lines = [
        "# 일지 → 목표 연결 모델 비교",
        "",
        f"**생성 일시**: {when:%Y년 %m월 %d일 %H:%M:%S}  ",
        f"**정답 예시**: {cases}개 일지",
        "",
        "| 모델 | 프롬프트 | 정확도 | 바로 확정 | 전부 맞음 | 평균 ms | 오류 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in sorted(runs, key=lambda r: (-r.accuracy, r.latency_ms)):
        lines.append(
            f"| {r.model} | {r.prompt} ({r.sha}) | {r.accuracy:.0%} | {r.confirmed:.0%} "
            f"| {r.exact:.0%} | {r.latency_ms:,.0f} | {r.errors} |"
        )
    lines += [
        "",
        "- 정확도: 정답 목표에 연결(확정 또는 우체통)되거나, 정답이 '목표 없음'이면 안 붙은 비율",
        "- 바로 확정: 우체통 없이 정답으로 확정된 비율",
        "- 평균 ms: 규칙만으로 끝난 일지는 LLM 시간이 0이라 짧다",
    ]
    return "\n".join(lines) + "\n"


def write_reports(
    runs: list[RunSummary], out_dir: Path, when: datetime | None = None
) -> list[Path]:
    """조합별 리포트와 (조합이 둘 이상이면) 비교 리포트를 마크다운으로 저장한다."""
    when = when or datetime.now()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = f"{when:%Y%m%d_%H%M%S}"
    paths = []
    for r in runs:
        path = out_dir / f"{stamp}_{_safe(r.model)}_{_safe(r.prompt)}.md"
        path.write_text(run_report(r, when), encoding="utf-8")
        paths.append(path)
    if len(runs) > 1:
        path = out_dir / f"{stamp}_비교.md"
        path.write_text(comparison_report(runs, when), encoding="utf-8")
        paths.append(path)
    return paths


def main(make_llm_for: Callable[[str], LLM] | None = None, argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="일지 → 목표 연결 모델·프롬프트 비교")
    parser.add_argument("--models", nargs="+", default=[settings.link_model or settings.llm_model])
    parser.add_argument("--prompts", nargs="+", default=[settings.link_goals_prompt])
    parser.add_argument("--cases", type=Path, default=DATA, help="정답 예시 jsonl")
    parser.add_argument("--no-langfuse", action="store_true", help="Langfuse에 올리지 않는다")
    parser.add_argument("--reports", type=Path, default=REPORTS, help="리포트 저장 폴더")
    parser.add_argument("--no-report", action="store_true", help="리포트 파일을 남기지 않는다")
    args = parser.parse_args(argv)

    factory = make_llm_for or make_llm
    cases = load_cases(args.cases)
    use_langfuse = not args.no_langfuse and bool(
        settings.langfuse_public_key and settings.langfuse_secret_key.get_secret_value()
    )
    if use_langfuse:
        sync_dataset(cases)
    runs: list[RunSummary] = []
    for model in args.models:
        try:
            llm = factory(model)
        except LLMError as e:
            print(f"건너뜀: {model} ({e})")
            continue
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
    if runs and not args.no_report:
        print()
        for path in write_reports(runs, args.reports):
            print(f"리포트: {path}")


if __name__ == "__main__":
    main()
