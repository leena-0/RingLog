# 평가 리포트

`uv run python -m app.evals.link_goals`를 실행할 때마다 여기에 리포트가 쌓인다.

- `YYYYMMDD_HHMMSS_<모델>_<프롬프트>.md`: 조합 하나의 일지별·작업별 결과
- `YYYYMMDD_HHMMSS_비교.md`: 여러 조합을 돌렸을 때 한 표로 비교

모델이나 프롬프트를 바꾸는 PR에는 비교 리포트를 같이 올려 근거로 남긴다.
