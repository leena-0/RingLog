# Ringtopia API 계약 (프론트 ↔ FastAPI)

프론트는 `src/lib/api/client.ts`의 `liveApi`로 아래 주소를 부릅니다.
응답 필드는 snake_case로 주면 됩니다 (프론트가 camelCase로 변환). 타입 정의는 `src/lib/api/types.ts`.
모든 요청은 `credentials: "include"`로 세션 쿠키를 보냅니다. 로그인 안 된 요청은 `401`.

## 인증

가입은 Slack으로만 합니다. 회사는 Slack 워크스페이스로 정해지고, 회사 이름도 워크스페이스 이름을 씁니다.
부서·동료 목록·공동 목표 참여자, 분기·회사 목표·KPI·목표, 동료 해결 경험 검색은 모두 같은 회사 안에서만 보입니다.
(분기가 회사마다 있고, 회사 목표·KPI·목표는 분기를 따라 회사가 정해집니다. 다른 회사의 id로 부르면 `404`)
로그인도 Slack으로만 합니다. (이메일·비밀번호 로그인은 없습니다)

워크스페이스마다 Ringtopia 봇을 설치합니다. 봇을 설치한 워크스페이스(또는 `.env`의 `SLACK_TEAM_ID`)의 사람만 가입할 수 있습니다.
처음 설치한 사람이 그 회사의 `admin`이 되어 업무일지 채널을 정합니다. 봇 하나가 설치된 모든 워크스페이스의 일지를 받고,
리포트 DM도 받는 사람 회사의 봇으로 보냅니다.
Slack 이벤트는 HTTP로 받습니다 (`POST /slack/events`, Slack 앱의 Event Subscriptions Request URL). API 서버가 곧 봇이라 따로 띄울 프로세스는 없습니다.

로그인한 뒤 화면 순서: `signed_up`이 false면 `/signup`(부서·직무·동의) → `profile`이 null이면 `/onboarding` → 마을.
가입을 마치기 전에는 `/api/me`, `PUT /api/me/signup`, `GET /departments`만 쓸 수 있고 나머지 API는 `403`입니다.
업무일지 AI 분석에 동의하기 전의 Slack 일지는 저장만 하고 분석·리포트는 하지 않습니다. 동의하면 쌓인 일지를 그때 분석합니다.
기존 업무일지 작성자와 잇는 규칙은 `apps/api/app/services/accounts.py` 맨 위 설명을 봐 주세요.

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/auth/slack/login?team=T...` | Sign in with Slack 시작 → Slack → `/auth/slack/callback` → 세션 쿠키 발급 후 웹 `/`로 리다이렉트. `team`이 없으면 `SLACK_TEAM_ID` 워크스페이스로 안내. 실패하면 웹 `/login?error=<code>` (`slack_cancelled`, `state_mismatch`, `slack_failed`, `slack_not_configured`, `other_workspace`(봇이 설치되지 않은 워크스페이스), `not_allowed`, `inactive`) |
| POST | `/slack/events` | Slack 이벤트 수신 (Slack만 부름). `SLACK_SIGNING_SECRET`으로 서명 확인, 틀리면 401, 키가 없으면 503. 먼저 200을 주고 일지 저장·분류는 뒤에서 |
| GET | `/slack/install` | 워크스페이스에 봇 설치 시작 → Slack → `/slack/oauth/callback` → 웹 `/login?installed=1&team=T...`. 실패하면 웹 `/login?error=<code>` (`install_cancelled`, `state_mismatch`, `install_failed`, `enterprise_install`, `slack_not_configured`) |
| GET | `/auth/dev-users` | 시연용 로그인 사용자 목록. 백엔드 `DEV_LOGIN=true`일 때만 (아니면 404 → 프론트는 목록을 숨김) |
| POST | `/auth/dev-login` | body: `user_id`. 시연용 로그인 → 세션 쿠키. `DEV_LOGIN=true`일 때만 |
| POST | `/auth/logout` | 세션 삭제 |
| GET | `/api/me` | `Me` (`User` + `company{id,name}, email, role, department_id, job_title, avatar_url, signed_up, journal_count`) |
| PUT | `/api/me/signup` | `Me` | body: `department_id`(필수), `job_title`(선택), `consent`(true여야 함) |
| PUT | `/api/me/profile` | `Me` | body: `person_id`(사람, 기본 `girl1`), `character_id`(모자), `outfit_id, land_id, village_name`. 값 목록은 `src/lib/customize.ts` |
| GET | `/departments` | `Department[]` 가입 화면의 부서 목록 (내 회사 부서만) |
| POST / PATCH | `/departments`, `/departments/{id}` | 부서 추가·이름 변경. body: `name`(필수), `code`(선택, 비우면 서버가 만듦). admin만 (아니면 403). 가입 전 관리자도 된다 (새 회사의 첫 부서) |
| GET | `/api/admin/company` | `CompanySettings` (`id, name, slack_team_id, slack_team_domain, bot_installed, journal_channel_id, install_url`). admin만 |
| PUT | `/api/admin/company` | body: `journal_channel_id`(C로 시작, 비우면 null). `CompanySettings`. admin만. 봇을 그 채널에 초대해야 일지를 받습니다 |
| GET | `/api/admin/company-goals` | `AdminCompanyGoal[]` (`CompanyGoal` + `goal_count`). 이번 분기 상위 목표와 그것을 고른 하위 목표 수(누구 것인지는 없음). admin만. 분기가 하나도 없는 새 회사면 달력 분기를 만든다 |
| POST | `/api/admin/company-goals` | body: `title`(2~200자), `kpi`(선택, 비우면 정성 목표). `AdminCompanyGoal` (201). 이번 분기에 같은 이름이 있으면 409. admin만 |
| PATCH | `/api/admin/company-goals/{id}` | body: `title`, `kpi`(보낸 값만 바꿈, `kpi: null`이면 비움). 다른 회사 것은 404. admin만 |
| DELETE | `/api/admin/company-goals/{id}` | 204. 이 상위 목표를 고른 하위 목표가 있으면 409. admin만 |

- 오류 본문은 `{detail, code}`. `detail`은 그대로 보여 줘도 되는 문장입니다 (`ApiError.message`, `ApiError.code`)
- 세션 쿠키 `ringlog_session` = `user_id.세션버전.만료시각.서명`(HMAC, `SESSION_SECRET`), HttpOnly, SameSite=Lax, 14일. Slack 로그인과 시연용 로그인이 같은 쿠키를 만듭니다 (`app/core/auth.py`)
- 테스트·로컬 Swagger에서는 백엔드 `ALLOW_USER_ID_HEADER=true`일 때만 `X-User-Id` 헤더로 로그인한 사용자를 정할 수 있습니다
- 역할: `.env`의 `ADMIN_EMAILS`에 있는 이메일이거나 그 워크스페이스에 봇을 처음 설치한 사람이 로그인하면 `admin`. admin은 자기 회사 설정만 관리하고, 다른 사람의 일지·우체통·리포트는 볼 수 없습니다
- 봇 토큰은 DB에 암호화해 둡니다 (`TOKEN_ENCRYPTION_KEY`, 비우면 `SESSION_SECRET`에서 만듦). 키를 바꾸면 봇을 다시 설치해야 합니다
- 프로필은 `users`의 `person_id`, `character_id`, `outfit_id`, `land_id`, `village_name` 컬럼. 사람과 모자는 따로 고른다. `GoalMember`에도 `person_id`, `character_id`, `outfit_id`를 내려줘 인부가 각자 고른 캐릭터로 보입니다

## 마을·목표

| 메서드 | 경로 | 응답 | 비고 |
| --- | --- | --- | --- |
| GET | `/api/village` | `Village` | 현재 분기, 내 목표(건물), 지난 분기 나이테, 내 정원 꽃(내 해결 경험이 도움이 된 일), 우체통 숫자(확인 필요 연결) |
| GET | `/api/goals/{id}` | `GoalDetail` | **`my_links`는 로그인한 본인 일지만**. `floor_completed_on: [{floor, date}]`는 층마다 완성된 날(누가 일했는지는 없음). `editable`: 이번 분기 목표라 고치거나 지울 수 있는지. 본인이 참여자가 아니면 404 |
| POST | `/api/goals` | `Goal` (201) | 사원이 만드는 하위 목표. body: `company_goal_id`(관리자가 정한 이번 분기 상위 목표), `title, done_criteria, member_ids` (본인은 자동 포함). 이번 분기 내 부서·전사 KPI가 있으면 '기여 대상'으로 자동 연결하고, 없으면 KPI 없이 정성 목표로 만든다 |
| POST | `/api/goals/{id}/complete` | `Goal` | 완료 신고 → `completed_at` 기록. 참여자만 (아니면 404) |
| PATCH | `/api/goals/{id}` | `Goal` | 목표 수정. body는 보낸 항목만 바뀜: `company_goal_id, title, done_criteria, member_ids`(본인 외 참여자 전체). 참여자 누구나. 이번 분기 목표만(지난 분기 409). 일지가 연결된 동료를 빼면 409 |
| DELETE | `/api/goals/{id}` | 204 | 목표 삭제. **만든 사람만**(아니면 403). 이번 분기 목표만(409). 일지는 남고 이 목표와의 연결·별칭만 지움. 막힌 일 카드는 목표 없이 남음 |
| GET | `/api/company-goals?quarter=current` | `CompanyGoal[]` | 관리자가 정한 이번 분기 상위 목표(`source: "manual"`). 레몬베이스 동기화는 나중에 |
| GET | `/api/users` | `User[]` | 공동 목표 참여자 고르기용 (본인 제외) |
| GET | `/api/quarters/{id}/album` | `Album` | 지난 분기 내 목표와 꽃 |

### Goal 계산 규칙 (백엔드가 계산해서 내려줌)

- `members[].work_days` = 그 사람의 **확정(confirmed)된 수행(done) 항목이 있는 서로 다른 날짜 수**
- `work_days` = 참여자 work_days 합 (공동 목표)
- `floors` = `work_days // 5`, `next_floor_in` = `5 - work_days % 5`
- `floor_completed_on` = 참여자 작업일 (사람, 날짜)를 날짜순으로 쌓았을 때 5·10·15…번째가 놓인 날. 같은 날 두 사람이 일하면 그날 2일이 쌓임
- `crane_active` = 완공 전이고 `today - last_work_date < 7일`
- `stage`: 완공이면 `completed`, work_days 0이면 `lot`, floors 0이면 `frame`, 그 외 `building`

## 우체통

| 메서드 | 경로 | 응답 | 비고 |
| --- | --- | --- | --- |
| GET | `/api/mailbox/pending-links` | `PendingLink[]` | 본인의 `goal_links.status = pending`. `slack_permalink`은 Slack 원문 링크(워크스페이스 주소를 모르면 null). 일지 항목 하나에 한 줄, 후보 목표는 확률 높은 순. 우체통 숫자도 항목 수 |
| POST | `/api/goal-links/{id}/resolve` | 204 | body: `goal_id` (null = 목표 밖 업무). 고른 목표는 confirmed(`source: user`), 같은 항목의 나머지 후보는 rejected. 후보에 없던 내 목표도 고를 수 있음 |
| GET | `/api/reports/weekly?week=last` | `WeeklyReport` | 지난주 월~일. `week`는 `last` 또는 그 주의 아무 날짜(`YYYY-MM-DD`). 숫자만 계산하고 LLM은 쓰지 않음 |
| GET | `/api/reports/weekly.pdf?week=last` | PDF | 개인 주간 리포트. AI 문장 생성으로 수십 초 걸릴 수 있음 (Ollama가 꺼져 있어도 숫자·근거만으로 생성) |
| GET | `/api/reports/evidence.pdf?quarter_id=` | PDF | 평가 근거 패키지. `quarter_id` 대신 `period=2026-Q4`(분기)·`2026-H2`(반기)도 됨. 둘 다 없거나 둘 다 주면 422, 없는 기간은 404 |
| GET | `/api/mailbox/reports` | `MailboxReport[]` | 정기 작업이 우체통에 저장한 내 리포트 (주간: 월요일 09:00, 분기·반기: 종료 다음 날 09:00). 최근 것 먼저 |
| GET | `/api/mailbox/reports/{id}/pdf` | PDF | 저장된 리포트. 주인이 처음 열면 `read_at` 기록. 남의 것은 404 |

리포트 공통 (`apps/api/app/reports/`)
- 본인이 참여한 목표와 **본인 일지만** 인용. 공동 목표의 동료 기록은 층수(작업일 합계) 숫자로만
- 작업일·성과: 확정(confirmed) 연결의 수행(done) 항목만. 같은 사람·목표·날짜는 1일. pending·rejected는 부록
- 막힌 점([문제])과 해결 기록([해결])은 작업일·성과에 넣지 않음. 같은 일지의 쌍(Resolution)이 있으면 `resolved`, 없으면 `unresolved`
- `WeeklyReport.blockers`: `{date, problem, solution | null, status: "resolved" | "unresolved"}` — 주간 리포트의 '막힌 점 → 해결 조치 → 현재 상태'
- `MailboxReport`: `{id, kind: "weekly" | "quarter" | "half", title, period_start, period_end, pending_link_count, llm_used, created_at, read_at, slack_sent_at, pdf_url}`

## 도움: 막힌 일 도우미 (AI 에이전트)

동료에게 직접 요청하던 방식(우체통 > 도움)을 바꿨습니다. 도움은 사이드바의 별도 탭입니다.

도움 탭 → 새 카드(막힌 업무 이름) → 카드 선택 → AI와 대화 → 동료 해결 경험(익명) 최대 3개 → 하나 고르기 → 그 경험 주인 정원에 꽃 → 해결 가이드 리포트

| 메서드 | 경로 | 응답 | 비고 |
| --- | --- | --- | --- |
| GET | `/api/help-cards` | `HelpCard[]` | 내 카드만. 최근 것 먼저 |
| POST | `/api/help-cards` | `HelpCardDetail` (201) | body: `title, goal_id?`. 인사와 첫 질문이 같이 생김. 목표는 내가 참여한 것만 (400) |
| GET | `/api/help-cards/{id}` | `HelpCardDetail` | **분기**: `status = reported`면 리포트 화면, 아니면 대화 화면 |
| POST | `/api/help-cards/{id}/messages` | `HelpCardDetail` | body: `text` (공백 빼고 1~500자, 넘으면 422). AI가 항목을 정리하고 다음 질문. 대화가 끝난 카드는 409. 저장하는 글은 길이를 묶어 둔다: 정리 항목 300자, 해결 경험 제목 40·요약 300·이유 150자, 가이드 한 줄 요약 120·단계 5개×200·확인 방법 200자 |
| POST | `/api/help-cards/{id}/solutions` | `HelpCardDetail` | 동료 해결 경험(익명) 최대 3개. `ready`면 언제든. 검색 서버가 꺼져 있으면 해결 경험 없이 `choosing`으로 넘긴다 ('맞는 게 없음' → 내 상황만으로 가이드) |
| POST | `/api/help-cards/{id}/choose` | `HelpCardDetail` | body: `solution_id` (null = 맞는 게 없음). 꽃 + 리포트. 두 번 고르면 409 |
| PATCH | `/api/help-cards/{id}/report` | `HelpCardDetail` | 리포트 직접 수정. body는 보낸 섹션만 바뀜: `detail, task, blocker`(`[{label, text}]`, 그 섹션 항목 라벨만, 빈 칸은 빠짐), `guide`(`{headline, steps(1~5개), check}`). 동료의 `solution`은 못 고침. 글자 수 한도는 AI가 쓸 때와 같음(넘으면 422). 리포트가 없으면 409, 다른 섹션 라벨·빈 가이드는 400 |
| DELETE | `/api/help-cards/{id}` | 204 | 그 카드로 핀 꽃도 같이 사라짐 |
| GET | `/api/flowers` | `Flower[]` | 내 정원의 꽃 (내 해결 경험이 도움이 된 일, 내 [문제]·[해결]). 누가 골랐는지는 없음 |

- 카드 상태: `draft` → `chatting`(대화) → `choosing`(3개 중 고르기) → `reported`(리포트)
- AI가 대화로 모으는 항목: 막힌 점(막힌 점·시도해 본 것), 상세 정보(계기·목표, 진행 기간, 역할·구성, 대상·고객, 기술·방법론·툴), 담당 업무(담당 업무, 업무 목적, 조사·학습, 진행 과정, 결과·배운 점). 같은 항목은 두 번까지만 묻고 질문은 최대 8번
- 해결 경험 = 업무일지 '어려웠던 점 · 해결'의 `[문제]`·`[해결]` 쌍 (본인 것과 `(비공개)`는 제외, 한 사람 최대 2개). 요약에서 사람 이름은 가림
- 카드는 본인만 볼 수 있음 (남의 카드는 404)
- Slack 로그인 세션 전까지는 `X-User-Id` 헤더로 사용자를 받음 (`app/core/auth.py`)

## 업무일지 형식: 어려웠던 점 · 해결

```
- 어려웠던 점 · 해결
  1. [문제] 면접 영상 업로드가 30초 넘으면 타임아웃
     [해결] 업로드를 5MB 청크로 나누고, 서버 타임아웃을 60초로 늘림 → 실패 0건
  2. [문제] GA 이벤트가 앱/웹에서 중복 집계
     [해결] 아직 (도움 필요)
```

- `[문제]`·`[해결]` 표시는 LLM 없이 규칙으로 읽음 (`app/services/resolutions.py`). 한 줄에 이어 써도 됨
- `[해결] 아직`이면 문제(어려움)만 남음. 해결 끝에 `(비공개)`를 붙이면 도우미가 쓰지 않음
- 표시가 없는 예전 형식은 지금처럼 LLM이 어려움 항목을 뽑음
- 항목 유형에 `resolution`(해결) 추가. 작업일에는 들어가지 않음

## 회사 목표 현황

| 메서드 | 경로 | 응답 |
| --- | --- | --- |
| GET | `/api/company-goals/summary?quarter=current` | `CompanyGoalSummary[]` (목표 수, 완공 수, 작업일 합계만. 개인 일지 없음) |

## 아직 정할 것

- 레몬베이스 연동 방식: 레몬베이스가 외부 API를 열어주는지 확인 필요. 안 되면 회사 목표를 CSV로 가져오거나 관리자가 직접 입력(`source: "manual"`)
- 세션 쿠키 이름·만료, 휴대폰에서 다른 포트로 접속할 때 `SameSite=Lax` 동작 확인
- 여러 워크스페이스 배포: Slack 앱 설정 > Manage Distribution을 켜야 다른 워크스페이스에 설치됩니다. Slack Marketplace 공개 등록은 Slack 심사가 따로 필요합니다
- 로컬 개발: Slack이 localhost에 닿지 않아 이벤트를 받으려면 터널(cloudflared, ngrok)로 API를 열고 그 주소를 Request URL에 넣습니다
- 분기·회사 목표·KPI 입력 화면(관리자)은 아직 없습니다. 새 회사는 분기가 없어 마을이 `404 분기 정보가 없어요`입니다

## 마을 방문과 방명록

- `GET /api/visits/{user_id}`: 같은 회사의 마을 방문. 로그인 사용자와 주인이 함께 참여한 현재 분기 건물만 반환한다. 목표 상세·참여자별 작업·정원·우체통·지난 분기 기록은 반환하지 않는다.
- `GET /api/visits/{user_id}/guestbook`: 최신 방명록 100개. `id`, `author_name`, `text`, `created_at`(UTC, `+00:00` 포함).
- `POST /api/visits/{user_id}/guestbook`: `{ "text": "인사" }`, 공백 제거 후 1~500자. 작성자는 인증된 사용자로 정하며 성공 시 204. 내 마을 방명록에는 쓸 수 없다 (400).
- 회사가 다르거나 없는 사용자에게 접근하면 404. 인증하지 않으면 401.
- DB 변경: `apps/api`에서 `.venv/bin/alembic upgrade head`로 방명록 테이블을 만든다.
- mock 모드의 방명록은 같은 브라우저에 저장되며 다른 기기와 동기화되지 않는다.
