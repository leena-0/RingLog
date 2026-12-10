# Ringtopia 운영 배포

서버 한 대에 docker compose로 띄운다. 웹과 API는 같은 도메인(`https://<DOMAIN>`)으로 나가고, Caddy가 HTTPS 인증서를 자동으로 받는다.

```
인터넷 ──443──▶ caddy ─┬─ /api/* /auth/* /slack/* /departments* /health ─▶ api:8000 (FastAPI)
                        └─ 그 밖 ───────────────────────────────────────────▶ web:3000 (Next.js)
api ─┐
     ├─ ringlog-data 볼륨 (/data/ringlog.db, SQLite)
scheduler ─┘  (리포트 정기 작업: 주간·분기·반기 → 우체통 + Slack DM)
ollama (선택, COMPOSE_PROFILES=llm): 일지 분류, 막힌 일 도우미, 리포트 문장
```

웹과 API가 같은 도메인이라 로그인 쿠키(SameSite=Lax, Secure)가 그대로 동작하고 CORS 설정도 필요 없다.

## 1. 준비

- **서버**: Docker Engine과 Compose v2. 80·443 포트가 열려 있어야 한다.
  - Ollama를 같은 서버에서 돌리면 메모리 8GB 이상이 좋다(`gemma3:4b` + `bge-m3`). CPU로도 돌지만, 평가 근거 PDF 한 건에 몇 분이 걸릴 수 있다.
- **도메인**: `DOMAIN`의 A 레코드를 서버 IP로 지정한다.
- **이미지**: `main`에 머지하면 CD가 `ghcr.io/leena-0/ringtopia-web`, `ringtopia-api`로 올린다. 태그는 `latest`와 `sha-<커밋 7자리>` 두 가지다.
  - 패키지가 비공개라면 서버에서 한 번 로그인한다: `echo <read:packages 토큰> | docker login ghcr.io -u <GitHub 아이디> --password-stdin`

## 2. Slack 앱 설정 (api.slack.com/apps)

[`apps/api/slack-manifest.yml`](../apps/api/slack-manifest.yml)의 `api.example.com`을 `DOMAIN`으로 바꿔서 앱에 적용한다.

| 항목 | 값 |
|---|---|
| OAuth Redirect URLs | `https://<DOMAIN>/auth/slack/callback`, `https://<DOMAIN>/slack/oauth/callback` |
| Event Subscriptions Request URL | `https://<DOMAIN>/slack/events` |
| Basic Information | Client ID, Client Secret, Signing Secret → `.env` |
| Bot User OAuth Token | `xoxb-...` → `SLACK_BOT_TOKEN` |

## 3. 처음 띄우기

```bash
git clone https://github.com/leena-0/Ringtopia.git ~/Ringtopia
cd ~/Ringtopia/deploy
cp .env.example .env
vi .env            # DOMAIN, SESSION_SECRET, TOKEN_ENCRYPTION_KEY, ADMIN_EMAILS, Slack 값
docker compose up -d
docker compose logs -f api   # "Running upgrade ..." 다음 "Uvicorn running"이 나오면 준비 끝
```

- `ENVIRONMENT=production`일 때 아래 경우에는 API가 시작하지 않고, 고칠 항목을 로그에 남긴다.
  - `SESSION_SECRET`이 기본값이거나 짧음
  - `TOKEN_ENCRYPTION_KEY`가 비어 있음
  - `DEV_LOGIN`이나 `ALLOW_USER_ID_HEADER`가 켜져 있음
  - 주소가 로컬이거나 https가 아님
- DB 마이그레이션은 api 컨테이너가 시작할 때마다 자동으로 실행된다 (`alembic upgrade head`).
- Ollama를 처음 띄우면 `ollama-pull`이 모델(약 6GB)을 받는다. 다 받기 전까지 AI 분석은 실패하고, 일지는 저장만 해 둔다.
  - 진행 상황: `docker compose logs -f ollama-pull`

## 4. 회사 첫 설정 (관리자)

1. `ADMIN_EMAILS`에 넣은 Slack 계정으로 `https://<DOMAIN>`에서 **Slack으로 시작하기**를 누른다.
   - 다른 워크스페이스라면 로그인 화면의 **우리 회사 Slack에 Ringtopia 설치하기**로 먼저 봇을 설치한다. 처음 설치한 사람이 그 회사의 관리자가 된다.
2. 가입 화면에서 **부서부터 추가**하고, 내 부서를 골라 가입을 마친다. 새 회사는 부서가 없어서 관리자가 만들어야 동료들이 가입할 수 있다.
3. **회사 목표 → 상위 목표 관리**에서 이번 분기 상위 목표를 정한다. 분기는 달력 기준으로 자동 생성된다.
4. **내 계정 → 회사 설정**에서 업무일지 채널 ID를 넣고, Slack에서 `/invite @Ringtopia`로 봇을 그 채널에 초대한다.
5. 지난 일지를 가져오려면 아래를 실행한다.

   ```bash
   docker compose exec api python -m app.slack backfill
   ```

## 5. 자동 배포 (CD)

`main` push → 이미지 빌드 → (설정했다면) 서버에서 `docker compose pull && up -d`

배포 단계는 저장소 **Settings → Secrets and variables → Actions**에 아래 값을 넣었을 때만 동작한다. 같은 메뉴의 Environments에 `production`을 만들면 승인 규칙도 걸 수 있다.

| 종류 | 이름 | 값 |
|---|---|---|
| Variable | `DEPLOY_HOST` | 서버 주소 |
| Variable | `DEPLOY_USER` | SSH 사용자 (docker 그룹) |
| Variable | `DEPLOY_PATH` | 서버의 체크아웃 경로 (기본 `~/Ringtopia`) |
| Secret | `DEPLOY_SSH_KEY` | 그 사용자의 SSH 개인 키 |
| Variable | `IMAGE_PLATFORMS` | (선택) 이미지 아키텍처. 비우면 `linux/amd64`. ARM 서버면 `linux/arm64` |

배포는 그 커밋의 이미지 태그(`sha-xxxxxxx`)를 그대로 쓰고, 그 태그를 서버 `.env`의 `TAG`에 적어 둔다.
그래서 서버에서 손으로 `docker compose up -d`를 해도 마지막으로 배포한 버전이 뜬다.
Caddyfile이 바뀐 배포에서는 Caddy 컨테이너도 다시 만든다.

## 6. 운영

```bash
docker compose ps                         # 상태 (api는 healthy여야 함)
docker compose logs -f api scheduler      # 로그
docker compose pull && docker compose up -d   # .env의 TAG 버전으로 다시 띄우기
# 수동으로 최신 main 이미지를 올리려면 .env의 TAG를 latest로 바꾸고 위 줄을 실행한다
```

**되돌리기**: `.env`의 `TAG`를 이전 커밋 태그(`sha-xxxxxxx`)로 바꾸고 `docker compose up -d`를 실행한다. 마이그레이션은 되돌리지 않으므로, 스키마가 바뀐 배포를 되돌릴 때는 아래 백업을 먼저 복구한다.

**백업**: DB는 `ringlog-data` 볼륨 하나다. WAL 모드라 반드시 SQLite의 `.backup` 명령으로 복사한다.

```bash
docker compose exec api python -c "import sqlite3; s=sqlite3.connect('/data/ringlog.db'); d=sqlite3.connect('/data/backup.db'); s.backup(d); d.close()"
docker compose cp api:/data/backup.db ./ringlog-$(date +%F).db
```

**리포트 정기 작업**: `scheduler` 서비스가 1분마다 확인한다. 시각 판단은 `TIMEZONE` 기준이라 서버 시간대와 상관없다. 따로 cron을 둘 필요가 없다.

## 7. AI 모델 바꾸기 (Ollama ↔ Claude Code)

일지 분류, 해결 노트 대화, 리포트 문장은 `LLM_PROVIDER`가 정한 곳에서 돌린다.

| 값 | 장점 | 주의 |
|---|---|---|
| `ollama` (기본) | 데이터가 서버 밖으로 나가지 않는다 | GPU 없는 서버에서는 느리다. vCPU 2개에서 gemma3:4b는 초당 2~3토큰이라 기본 제한 시간(120초)에 자주 걸린다 |
| `claude_code` | GPU 없이도 몇 초 안에 끝난다 | 일지와 대화 내용이 Anthropic으로 전송된다. Claude 구독 계정의 사용량을 쓴다 |

해결 경험 검색 임베딩(`EMBED_MODEL`)은 어느 쪽이든 Ollama를 쓰므로 `COMPOSE_PROFILES=llm`은 그대로 둔다.

**Claude Code로 바꾸기**

1. Claude Code에 로그인된 컴퓨터에서 장기 토큰을 만든다.

   ```bash
   claude setup-token
   ```

2. 서버 `.env`에 넣고 다시 띄운다.

   ```bash
   LLM_PROVIDER=claude_code
   CLAUDE_CODE_OAUTH_TOKEN=<1에서 받은 토큰>
   CLAUDE_MODEL=haiku
   ```

   ```bash
   docker compose up -d api scheduler
   docker compose exec api claude --version        # 이미지에 CLI가 있는지
   docker compose exec api python -m app.services.linker   # 분석 못 한 일지 다시 처리
   ```

3. Langfuse에서는 `claude-code` 이름으로 호출 시간·토큰·비용이 남는다.

되돌리려면 `LLM_PROVIDER=ollama`로 바꾸고 다시 띄운다.

Claude는 도구를 모두 끈 상태(`--tools ""`)로, MCP 서버와 설정 파일 없이 빈 임시 폴더에서 실행한다. 일지에 지시문이 섞여 있어도 명령이나 파일을 건드릴 수 없다.
