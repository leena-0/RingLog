# 프롬프트

LLM에 보내는 프롬프트를 코드와 따로 둔다. `app/services/prompts.py`가 읽는다.

```
app/prompts/
  link_goals/      '오늘 한 일'의 묶음 제목·묶음 없는 작업 → 목표 (정해진 형식의 일지)
    v1.md          기준선 (예시 없음)
    v2.md          예시 2개 추가 (기본값)
  link_journal/    형식 없는 일지에서 항목·유형·목표를 함께 뽑기
    v1.md
```

## 파일 형식

```
---
description: 한 줄 설명 (Langfuse 실험 설명에 들어간다)
---
## system
시스템 프롬프트
## user
{{goals}}

{{items}}
```

- `{{이름}}`은 코드가 값을 넣는 자리다. 자리 이름을 바꾸거나 빼면 오류가 난다.
  (link_goals: `goals`, `items` / link_journal: `goals`, `journal`)
- JSON 예시의 한 겹 중괄호 `{ }`는 그대로 써도 된다.

## 새 버전 만들기

1. 기존 파일을 복사해 `v3.md`처럼 새 버전으로 만든다. (이미 쓰인 버전 파일은 고치지 않는다.
   Langfuse 기록과 비교할 수 있게 남겨 둔다. 고치면 `prompt_sha`가 달라져 구분은 된다.)
2. 정답 예시로 비교한다.

   ```powershell
   cd apps/api
   uv run python -m app.evals.link_goals --models qwen3:4b --prompts v2 v3
   ```

3. 나아졌으면 `.env`의 `LINK_GOALS_PROMPT=v3`로 바꾼다. 운영 trace에도
   `link_goals:v3` 태그가 붙어 Langfuse에서 버전별로 걸러 볼 수 있다.

정답 예시는 `app/evals/data/link_goals.jsonl`에 한 줄에 하나씩 있다. 연결이 틀린 실제 일지를
발견하면 여기에 추가해 두면 다음 비교부터 같이 검사된다.
