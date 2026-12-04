# RingLog

Slack 업무 일지를 개인 목표에 연결하고, 작업일이 쌓일수록 나무 가운데 건물이 올라가는 성장 기록 서비스.

## 폴더 구조

```
RingLog/
├── .github/
│   ├── ISSUE_TEMPLATE/        # Feat / Fix / Chore 이슈 템플릿
│   ├── workflows/
│   │   ├── ci.yml             # PR·push 시 lint / typecheck / test / build
│   │   └── cd.yml             # main push 시 Docker 이미지 → GHCR
│   └── pull_request_template.md
├── apps/
│   ├── web/                   # Next.js (TypeScript, Tailwind) — 내 마을, 목표, 우체통 화면
│   │   └── src/app/
│   └── api/                   # FastAPI (Python, uv) — Slack 수집, 일지-목표 연결, 리포트, PDF
│       ├── app/
│       │   ├── core/          # 설정
│       │   ├── routers/       # API 엔드포인트
│       │   ├── services/      # 도메인 로직 (일지 처리, AI 연결, 작업일 계산)
│       │   └── models/        # 스키마 / DB 모델
│       └── tests/
├── docs/                      # 기획·설계 문서
└── docker-compose.yml
```

## 로컬 실행

```bash
# web (http://localhost:3000)
cd apps/web && npm install && npm run dev

# api (http://localhost:8000/docs)
cd apps/api && uv sync && uv run uvicorn app.main:app --reload

# 둘 다 Docker로
docker compose up --build
```

환경 변수는 각 앱의 `.env.example`을 복사해 `.env`로 사용합니다.

## 협업 규칙

**브랜치**: `feat|fix|chore/#이슈번호-설명` → `develop` (PR) → `main` (배포 시 PR)

**커밋**: `feat: ...`, `fix: ...`, `chore: ...`, `refactor: ...`, `docs: ...`, `test: ...` (본문에 `#이슈번호`)

**PR**: 작업 브랜치는 `develop`으로 PR, CI 통과 후 머지. 배포할 때 `develop` → `main` PR.

## CI/CD

| 워크플로 | 트리거 | 내용 |
| --- | --- | --- |
| CI | PR, `main`/`develop` push | 변경된 앱만: web `lint · typecheck · build`, api `ruff · pytest` |
| CD | `main` push, 수동 실행 | `ghcr.io/<owner>/ringlog-web`, `ringlog-api` 이미지 빌드·푸시 (`latest`, `sha-xxxxxxx`) |
