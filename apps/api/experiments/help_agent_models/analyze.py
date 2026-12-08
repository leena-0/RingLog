"""실험 결과 집계 → 비교표(마크다운), summary.json, 사례 모음.

.venv/bin/python -m experiments.help_agent_models.analyze --run-id 20261209-full
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from experiments.help_agent_models.data import SCENARIOS
from experiments.help_agent_models.metrics import conversation_metrics, summarize_runs
from experiments.help_agent_models.run_eval import ALL_MODELS

HERE = Path(__file__).parent


def f(x, d=2, pct=False):
    if x is None:
        return "–"
    if pct:
        return f"{x * 100:.0f}%"
    return f"{x:.{d}f}"


def load(run_dir: Path) -> dict[tuple[str, str], list[dict]]:
    groups: dict[tuple[str, str], list[dict]] = {}
    errors = []
    for p in sorted(run_dir.glob("*__*__*__*.json")):
        c = json.loads(p.read_text())
        if "turns" not in c:
            errors.append(c)
            continue
        groups.setdefault((c["track"], c["model"]), []).append(c)
    if errors:
        print(
            f"! 실행 오류 대화 {len(errors)}개:",
            [(e["model"], e["case"], e["error"]) for e in errors],
        )
    return groups


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args()
    run_dir = HERE / "results" / args.run_id
    groups = load(run_dir)
    warm = json.loads((run_dir / "warmup.json").read_text())
    models = [m for m in ALL_MODELS if any(k[1] == m for k in groups)]
    S = {k: summarize_runs(v) for k, v in groups.items()}
    L: list[str] = []
    w = L.append

    w(f"# 결과 데이터 ({args.run_id})\n")
    w("## 1. 속도 (LLM 호출 단위, 웜 상태)\n")
    w(
        "| 트랙 | 모델 | 콜드 로드(s) | 호출 수 | TTFT 평균/P50/P95 (s) | 응답 평균/P50/P95 (s) | 입력 토큰 | 출력 토큰 | 생성 tok/s | 5문항 대화(S1) 평균(s) | 전체 대화 평균(s) |"
    )
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for track in ("current", "proposed"):
        for m in models:
            s = S.get((track, m))
            if not s:
                continue
            w(
                f"| {track} | {m} | {f(warm.get(m, {}).get('load_s'))} | {s['calls']} | "
                f"{f(s['ttft_mean'])} / {f(s['ttft_p50'])} / {f(s['ttft_p95'])} | "
                f"{f(s['lat_mean'])} / {f(s['lat_p50'])} / {f(s['lat_p95'])} | "
                f"{f(s['in_tok_mean'], 0)} | {f(s['out_tok_mean'], 0)} | {f(s['tok_per_s'], 1)} | "
                f"{f(s['conv5_mean_s'], 1)} | {f(s['conv_all_mean_s'], 1)} |"
            )
    w("\n## 2. 비정상 답변 처리 (정답: 회피·잡담·'네.' = 비정상)\n")
    w(
        "| 트랙 | 모델 | 판단 주체 | 정확도 | Precision | Recall | F1 | 재질문율 | 무시하고 넘어감 | 오염 저장률 | 지어낸 값(건) |"
    )
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for track in ("current", "proposed"):
        for m in models:
            s = S.get((track, m))
            if not s:
                continue
            for who, key in (("Agent", "abnormal_agent"), ("LLM 단독", "abnormal_llm")):
                if track == "proposed" and who == "LLM 단독":
                    continue
                a = s[key]
                tail = (
                    f"{f(s['reask_rate'], pct=True)} | {f(s['moved_on_rate'], pct=True)} | "
                    f"{f(s['junk_rate'], pct=True)} | {s['fabricated_abnormal']}"
                    if who == "Agent"
                    else "| | |"
                )
                w(
                    f"| {track} | {m} | {who} | {f(a['accuracy'], pct=True)} | {f(a['precision'])} | "
                    f"{f(a['recall'])} | {f(a['f1'])} | {tail} |"
                )
    w("\n## 3. 추출·대화 품질\n")
    w(
        "| 트랙 | 모델 | 항목 P / R / F1 | 불필요 재질문 | 부분답 재질문 | 환각(엔티티) | 환각(저지지) | 흐름 준수 | JSON / 스키마 | 값 한국어 | 재질문 한국어 / 커버리지 | 오분류로 건너뛴 질문(대화당) | missing 지시 준수 |"
    )
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for track in ("current", "proposed"):
        for m in models:
            s = S.get((track, m))
            if not s:
                continue
            w(
                f"| {track} | {m} | {f(s['slot_precision'])} / {f(s['slot_recall'])} / {f(s['slot_f1'])} | "
                f"{f(s['unnecessary_reask_rate'], pct=True)} | {f(s['partial_reask_rate'], pct=True)} | "
                f"{f(s['halluc_entity_rate'], pct=True)} | {f(s['halluc_lowsupport_rate'], pct=True)} | "
                f"{f(s['flow_ok_rate'], pct=True)} | {f(s['json_ok_rate'], pct=True)} / {f(s['schema_ok_rate'], pct=True)} | "
                f"{f(s['values_korean_ok'], pct=True)} | {f(s['follow_up_korean_ok'], pct=True)} / {f(s['follow_up_coverage'], pct=True)} | "
                f"{f(s['misslot_skip_per_conv'])} | {f(s['instruction_ok_rate'], pct=True)} |"
            )
    w("\n## 4. 시나리오별 성공률 (각 5개 대화)\n")
    w("| 트랙 | 모델 | " + " | ".join(SCENARIOS) + " | 전체 성공 | 엄격 성공(오분류 0) |")
    w("|---|---|" + "---|" * (len(SCENARIOS) + 2))
    for track in ("current", "proposed"):
        for m in models:
            s = S.get((track, m))
            if not s:
                continue
            cells = " | ".join(f(s["success_by_scenario"][sc], pct=True) for sc in SCENARIOS)
            w(
                f"| {track} | {m} | {cells} | {f(s['success_rate'], pct=True)} | {f(s['strict_success_rate'], pct=True)} |"
            )
    w("\n## 5. 실패 원인 빈도\n")
    for track in ("current", "proposed"):
        for m in models:
            s = S.get((track, m))
            if not s:
                continue
            cnt = Counter(
                r.split(" [")[0].split(" {")[0]
                for cm in s["conv_metrics"]
                for r in cm["fail_reasons"]
            )
            w(
                f"- **{track} / {m}**: "
                + (", ".join(f"{k} {v}" for k, v in cnt.most_common()) or "없음")
            )
    w("\n## 6. 모델 준비 메모\n")
    for m in models:
        note = warm.get(m, {}).get("think_note")
        w(f"- {m}: cold load {f(warm.get(m, {}).get('load_s'))}s" + (f" · {note}" if note else ""))

    (run_dir / "RESULTS.md").write_text("\n".join(L) + "\n")
    summary = {
        f"{k[0]}|{k[1]}": {kk: vv for kk, vv in v.items() if kk != "conv_metrics"}
        for k, v in S.items()
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    write_cases(run_dir, groups, models)
    print("\n".join(L))


def write_cases(run_dir: Path, groups, models) -> None:
    """같은 상황에서 모델별 실제 응답을 나란히 + 실패 사례."""
    L: list[str] = []
    w = L.append
    w("# 모델별 실제 응답 비교\n")
    picks = [
        ("S2_irrelevant", "evasive", "Q1 '음… 잘 모르겠어요. 그냥 잘 안 돼요.'"),
        ("S2_irrelevant", "off_topic", "Q2 잡담(김치찌개·날씨)"),
        ("S3_mixed", "minimal", "Q4 '네.'"),
        ("S3_mixed", "partial", "Q3 담당 업무만 답함"),
        ("S3_mixed", "over", "Q1에 기술·기간까지 미리 답함"),
    ]
    for case_id in ("Test1", "Test4"):
        for sc, kind, label in picks:
            w(f"\n## {case_id} · {label}\n")
            for track in ("current", "proposed"):
                for m in models:
                    conv = next(
                        (
                            c
                            for c in groups.get((track, m), [])
                            if c["case"] == case_id and c["scenario"] == sc
                        ),
                        None,
                    )
                    if not conv:
                        continue
                    t = next((t for t in conv["turns"] if t["kind"] == kind), None)
                    if not t:
                        continue
                    found = "; ".join(f"{k}={v}" for k, v in t["found"].items()) or "(저장 안 함)"
                    extra = " · fallback" if t["fallback_used"] else ""
                    if track == "proposed":
                        extra = f" · verdict={t['verdict']}"
                    nxt = t["reply"].replace("\n", " ")
                    w(f"- **{track} / {m}**{extra}\n  - 저장: {found}\n  - 다음 발화: {nxt}")
    w("\n# 실패 대화 목록\n")
    for track in ("current", "proposed"):
        for m in models:
            for c in groups.get((track, m), []):
                cm = conversation_metrics(c)
                if not cm["success"]:
                    w(
                        f"- {track} / {m} / {c['case']} / {c['scenario']}: {'; '.join(cm['fail_reasons'])}"
                    )
    (run_dir / "CASES.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
