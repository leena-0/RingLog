"""해결 노트 AI Agent 모델 비교 실험 실행기.

  cd apps/api
  .venv/bin/python -m experiments.help_agent_models.run_eval \
      --models qwen3:8b qwen3:4b qwen2.5:7b qwen2.5:3b qwen3:4b-instruct-2507-q4_K_M gemma3:4b \
      --tracks current proposed

모델마다: 다른 모델을 내리고 → 콜드 로드 시간 측정(warmup) → 트랙마다 15개 대화
(Test1~5 × 시나리오 3개)를 순서대로 1개씩 실행한다(동시 실행 없음, 속도 측정이 섞이지 않게).

Langfuse
- Dataset `ringlog-help-agent-scenarios` (15 item)에 대해 run_experiment를 돌린다.
  Run 이름: `{track}:{model}:{run_id}`. Datasets > 이 데이터셋 > Runs 에서 나란히 비교한다.
- 대화 1개 = trace 1개, LLM 호출 = generation(TTFT=completion_start_time, 토큰 수).
- trace 태그: model:<모델>, track:<트랙>, scenario:<시나리오>, case:<TestN>, run:<run_id>
- item 점수: success, reask_rate, junk_stored, slot_f1, hallucinations, conv_llm_s …
- run 점수: abnormal_f1, success_rate, latency_p95_s …

로컬 결과: results/<run_id>/<track>__<model>__<case>__<scenario>.json, warmup.json
"""

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

from langfuse import Evaluation, Langfuse, propagate_attributes

from app.core.config import settings
from experiments.help_agent_models import agents
from experiments.help_agent_models.client import EvalLLM
from experiments.help_agent_models.data import CASES, SCENARIOS
from experiments.help_agent_models.metrics import conversation_metrics, summarize_runs

DATASET = "ringlog-help-agent-scenarios"
EXPERIMENT = "help-agent-model-eval"
HERE = Path(__file__).parent
ALL_MODELS = [
    "qwen3:8b",
    "qwen3:4b",
    "qwen2.5:7b",
    "qwen2.5:3b",
    "qwen3:4b-instruct-2507-q4_K_M",
    "gemma3:4b",
]


def make_langfuse() -> Langfuse:
    enabled = bool(settings.langfuse_public_key and settings.langfuse_secret_key.get_secret_value())
    if not enabled:
        print("! Langfuse 키가 없어 추적 없이 실행합니다 (.env의 LANGFUSE_* 확인)")
    return Langfuse(
        public_key=settings.langfuse_public_key or "disabled",
        secret_key=settings.langfuse_secret_key.get_secret_value() or "disabled",
        base_url=settings.langfuse_base_url,
        environment="model-eval",
        tracing_enabled=enabled,
    )


def ensure_dataset(lf: Langfuse):
    try:
        lf.create_dataset(
            name=DATASET,
            description="해결 노트 AI Agent 대화 시나리오 (더미데이터 Test1~5 × 정상/비정상/혼합)",
        )
    except Exception:
        pass  # 이미 있음
    for case in CASES:
        for sc, spec in SCENARIOS.items():
            lf.create_dataset_item(
                dataset_name=DATASET,
                id=f"{case['id']}-{sc}",
                input={
                    "case": case["id"],
                    "scenario": sc,
                    "title": case["title"],
                    "goal": case["goal"],
                },
                expected_output={"scenario": spec["desc"], "inject": spec["inject"]},
                metadata={"case": case["id"], "scenario": sc},
            )
    return lf.get_dataset(DATASET)


def item_evaluator(*, input, output, expected_output=None, metadata=None, **_):
    if not isinstance(output, dict) or "turns" not in output:
        return [Evaluation(name="success", value=0, comment="task error")]
    cm = conversation_metrics(output)
    tms = cm["turns"]
    ab = [m for m in tms if m["abnormal"]]
    tp, fp, fn = (sum(m.get(k, 0) for m in tms if not m["abnormal"]) for k in ("tp", "fp", "fn"))
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    evals = [
        Evaluation(
            name="success", value=int(cm["success"]), comment="; ".join(cm["fail_reasons"]) or "ok"
        ),
        Evaluation(name="filled_items", value=cm["filled"]),
        Evaluation(name="flow_ok", value=int(cm["flow_ok"])),
        Evaluation(name="hallucinations", value=cm["hallucinations"]),
        Evaluation(name="slot_f1", value=round(2 * p * r / (p + r), 4) if p + r else 0),
        Evaluation(name="conv_llm_s", value=output["llm_s"]),
        Evaluation(name="user_turns", value=output["user_turns"]),
        Evaluation(name="schema_ok", value=int(all(m["schema_ok"] for m in tms))),
    ]
    if ab:
        evals += [
            Evaluation(name="abnormal_reask_rate", value=sum(m["reasked"] for m in ab) / len(ab)),
            Evaluation(
                name="abnormal_junk_rate", value=sum(m["junk_stored"] for m in ab) / len(ab)
            ),
        ]
    return evals


def run_evaluator(*, item_results, **_):
    convs = [r.output for r in item_results if isinstance(r.output, dict) and "turns" in r.output]
    if not convs:
        return []
    s = summarize_runs(convs)
    out = [
        Evaluation(name="success_rate", value=round(s["success_rate"], 4)),
        Evaluation(name="latency_mean_s", value=round(s["lat_mean"] or 0, 3)),
        Evaluation(name="latency_p95_s", value=round(s["lat_p95"] or 0, 3)),
        Evaluation(name="ttft_mean_s", value=round(s["ttft_mean"] or 0, 3)),
        Evaluation(name="conv5_mean_s", value=round(s["conv5_mean_s"] or 0, 3)),
        Evaluation(name="abnormal_agent_f1", value=round(s["abnormal_agent"]["f1"] or 0, 4)),
        Evaluation(name="abnormal_llm_f1", value=round(s["abnormal_llm"]["f1"] or 0, 4)),
        Evaluation(name="slot_f1", value=round(s["slot_f1"] or 0, 4)),
        Evaluation(name="schema_ok_rate", value=round(s["schema_ok_rate"] or 0, 4)),
    ]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=ALL_MODELS)
    ap.add_argument("--tracks", nargs="+", default=["current", "proposed"])
    ap.add_argument("--cases", nargs="+", default=[c["id"] for c in CASES])
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--run-id", default=datetime.now().strftime("%Y%m%d-%H%M"))
    # 운영 대화 설정과 맞추려면 settings.help_max_tokens (512)
    ap.add_argument("--max-tokens", type=int, default=2048)
    args = ap.parse_args()

    out_dir = HERE / "results" / args.run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    lf = make_langfuse()
    dataset = ensure_dataset(lf)
    items = [
        it
        for it in dataset.items
        if it.input["case"] in args.cases and it.input["scenario"] in args.scenarios
    ]
    items.sort(key=lambda it: (it.input["scenario"], it.input["case"]))
    cases = {c["id"]: c for c in CASES}
    warm_path = out_dir / "warmup.json"
    warm = json.loads(warm_path.read_text()) if warm_path.exists() else {}

    loaded: EvalLLM | None = None
    for model in args.models:
        if loaded:
            loaded.unload()
        llm = EvalLLM(model, lf, settings.llm_base_url, max_tokens=args.max_tokens)
        llm.unload()
        time.sleep(1)
        w = llm.warmup()
        warm[model] = w
        warm_path.write_text(json.dumps(warm, ensure_ascii=False, indent=2))
        print(
            f"\n=== {model} cold load {w['load_s']}s (wall {w['wall_s']}s) {w['think_note']}",
            flush=True,
        )
        loaded = llm
        for track in args.tracks:
            runner = agents.run_current if track == "current" else agents.run_proposed

            def task(*, item, track=track, llm=llm, runner=runner, model=model, **_):
                case, sc = cases[item.input["case"]], item.input["scenario"]
                path = out_dir / f"{track}__{model.replace(':', '_')}__{case['id']}__{sc}.json"
                with propagate_attributes(
                    trace_name=f"help-agent:{track}",
                    session_id=f"{args.run_id}:{track}:{model}",
                    tags=[
                        f"model:{model}",
                        f"track:{track}",
                        f"scenario:{sc}",
                        f"case:{case['id']}",
                        f"run:{args.run_id}",
                    ],
                    metadata={"model": model, "track": track, "scenario": sc, "case": case["id"]},
                ):
                    try:
                        conv = runner(llm, case, sc)
                    except Exception as e:  # 기록은 남기고 다음 대화로
                        conv = {
                            "error": repr(e),
                            "model": model,
                            "track": track,
                            "case": case["id"],
                            "scenario": sc,
                        }
                path.write_text(json.dumps(conv, ensure_ascii=False, indent=2, default=str))
                ok = conversation_metrics(conv)["success"] if "turns" in conv else "ERR"
                print(
                    f"  [{track}] {case['id']} {sc}: turns={conv.get('user_turns')} "
                    f"llm={conv.get('llm_s')}s success={ok}",
                    flush=True,
                )
                return conv

            res = lf.run_experiment(
                name=EXPERIMENT,
                run_name=f"{track}:{model}:{args.run_id}",
                description=f"{track} agent × {model}",
                data=items,
                task=task,
                evaluators=[item_evaluator],
                run_evaluators=[run_evaluator],
                max_concurrency=1,
                metadata={"model": model, "track": track, "run_id": args.run_id},
            )
            url = getattr(res, "experiment_url", None) or getattr(res, "dataset_run_url", None)
            print(f"  -> langfuse run: {url}", flush=True)
            (out_dir / "langfuse_runs.txt").open("a").write(f"{track}\t{model}\t{url}\n")
            lf.flush()
    if loaded:
        loaded.unload()
    lf.flush()
    print(f"\n결과: {out_dir}")


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
