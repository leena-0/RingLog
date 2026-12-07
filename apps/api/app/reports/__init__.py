"""개인 주간 리포트와 평가 근거 패키지.

- facts.py: 숫자와 근거를 DB에서 계산한다. (LLM이 만든 숫자는 쓰지 않는다)
- narrative.py: Ollama가 문장만 쓴다. 고른 항목 ID는 서버가 검증한다.
- render.py: HTML 템플릿 → WeasyPrint PDF
- scheduler.py: 정기 생성 → 우체통(DB) 저장 → Slack DM
"""
