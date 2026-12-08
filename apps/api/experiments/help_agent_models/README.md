# 해결 노트 AI Agent 모델 비교 실험

`app/services/help_agent.py`(막힌 일 도우미)의 대화 단계를 6개 로컬 모델로 돌려
속도와 품질을 비교한다. 실험 코드는 운영 코드를 수정하지 않고 호출만 한다.
결과와 결론은 `REPORT.md`에 있다.

## 구성

| 파일 | 역할 |
|---|---|
| `data.py` | 더미데이터 Test1~5 원문, 질문 묶음(Q1~Q5)↔항목 매핑, 시나리오 3종 |
| `client.py` | 측정용 Ollama 클라이언트. 운영 `OllamaLLM`과 같은 요청에 stream=True로 TTFT 측정, Langfuse generation 기록 |
| `agents.py` | `current` = 운영 `help_agent.start/reply`를 그대로 호출 · `proposed` = 모델 비교 때 쓴 판단 로직 초안(지금 운영 로직의 출발점) · 사용자 시뮬레이터 |
| `metrics.py` | 규칙 기반 채점(비정상 탐지 P/R/F1, 재질문, 오염 저장, 항목 F1, 환각, 흐름, 스키마, 한국어) |
| `run_eval.py` | 모델 순회 → Langfuse Dataset 실험(run_experiment) + 로컬 JSON 저장 |
| `analyze.py` | `RESULTS.md`(비교표), `CASES.md`(모델별 실제 응답·실패 목록), `summary.json` |

## 시나리오 (Test1~5 각각, 모델·트랙마다 15개 대화)

- `S1_normal`: 5개 질문 모두 정상 답변
- `S2_irrelevant`: 막힌 점 질문에 "음… 잘 모르겠어요", 상세 정보 질문에 점심·날씨 잡담
- `S3_mixed`: 첫 답에 기술·기간까지 미리 말함 / 담당 업무 질문에 한 문장만 / 역할 질문에 "네."
- `S4_none`: 시도해 본 것·조사한 것에 "없어요"(정상적인 해당 없음) — 운영 적용 검증 때 추가

주입은 그 항목을 **처음** 물을 때만 한다. Agent가 다시 물어야만 시뮬레이터가 정상 답을 준다.

## 실행

```bash
# 1) 모델 받기 (qwen3:4b-instruct-2507은 Ollama 태그가 -q4_K_M까지 붙어 있다)
for m in qwen3:8b qwen3:4b qwen2.5:7b qwen2.5:3b qwen3:4b-instruct-2507-q4_K_M gemma3:4b; do ollama pull $m; done

# 2) 실험 (apps/api에서, .env의 LANGFUSE_* 키 사용. 키가 없으면 로컬 기록만)
cd apps/api
.venv/bin/python -m experiments.help_agent_models.run_eval --run-id 20261209-full

#    일부만: --models qwen3:4b --tracks proposed --cases Test1 --scenarios S2_irrelevant

#    운영 설정 그대로 검증 (gemma3:4b, 출력 512토큰, 운영 help_agent 코드)
.venv/bin/python -m experiments.help_agent_models.run_eval --run-id <id> \
    --models gemma3:4b --tracks current --max-tokens 512

# 3) 집계
.venv/bin/python -m experiments.help_agent_models.analyze --run-id 20261209-full
```

`current` 트랙은 그때그때의 운영 코드를 돌린다. `results/20261209-full`의 current 수치는
판단 로직을 넣기 전 코드의 결과이고, `results/20261209-applied-v5`가 지금 운영 코드의 결과다.
결과·대화 원본(`results/<run_id>/*__*.json`)은 저장소에 넣지 않는다.

## Langfuse에서 보기

- **Datasets → `ringlog-help-agent-scenarios` → Runs**: run 이름 `{track}:{model}:{run_id}`.
  run을 여러 개 골라 Compare 하면 item(Test×시나리오)별 점수와 출력이 나란히 보인다.
  run 점수: `success_rate`, `abnormal_agent_f1`, `abnormal_llm_f1`, `slot_f1`, `latency_mean_s`,
  `latency_p95_s`, `ttft_mean_s`, `conv5_mean_s`, `schema_ok_rate`
- **Tracing → Traces**: environment `model-eval`, 태그 `model:…`, `track:…`, `scenario:…`,
  `case:…`, `run:…`로 거른다. trace 하나 = 대화 하나, 안쪽 `ollama-chat` generation =
  LLM 호출(입력 프롬프트, 출력 JSON, 토큰, TTFT=completion start).
- **Sessions**: `{run_id}:{track}:{model}` 로 모델별 대화 묶음.
