# RingLog API 계약 (프론트 ↔ FastAPI)

프론트는 `src/lib/api/client.ts`의 `liveApi`로 아래 주소를 부릅니다.
응답 필드는 snake_case로 주면 됩니다 (프론트가 camelCase로 변환). 타입 정의는 `src/lib/api/types.ts`.
모든 요청은 `credentials: "include"`로 세션 쿠키를 보냅니다. 로그인 안 된 요청은 `401`.

## 인증

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/auth/slack/login` | Sign in with Slack 시작 → 콜백에서 `users.slack_user_id`로 사용자 찾고 세션 쿠키 발급 → 프론트 `/`로 리다이렉트 |
| POST | `/auth/logout` | 세션 삭제 |
| GET | `/api/me` | `User` (`profile`이 null이면 프론트가 온보딩으로 보냄) |
| PUT | `/api/me/profile` | `User` | body: `character_id, outfit_id, land_id, village_name`. 값 목록은 `src/lib/customize.ts` |

`users` 테이블에 `character_id`, `outfit_id`, `land_id`, `village_name` 컬럼(또는 `profiles` 테이블)을 추가해 주세요.
`GoalMember`에도 `character_id`, `outfit_id`를 같이 내려주면 공동 목표 건물 옆 인부가 각자 고른 캐릭터로 보입니다.

## 마을·목표

| 메서드 | 경로 | 응답 | 비고 |
| --- | --- | --- | --- |
| GET | `/api/village` | `Village` | 현재 분기, 내 목표(건물), 지난 분기 나이테, 내 정원 꽃, 우체통 숫자 |
| GET | `/api/goals/{id}` | `GoalDetail` | **`my_links`는 로그인한 본인 일지만**. 본인이 참여자가 아니면 404 |
| POST | `/api/goals` | `Goal` | body: `company_goal_id, title, done_criteria, member_ids` (본인은 자동 포함) |
| POST | `/api/goals/{id}/complete` | `Goal` | 완료 신고 → `completed_at` 기록 |
| GET | `/api/company-goals?quarter=current` | `CompanyGoal[]` | 레몬베이스에서 동기화한 회사 목표. `source: "lemonbase" \| "manual"` |
| GET | `/api/users` | `User[]` | 공동 목표 참여자 고르기용 (본인 제외) |
| GET | `/api/quarters/{id}/album` | `Album` | 지난 분기 내 목표와 꽃 |

### Goal 계산 규칙 (백엔드가 계산해서 내려줌)

- `members[].work_days` = 그 사람의 **확정(confirmed)된 수행(done) 항목이 있는 서로 다른 날짜 수**
- `work_days` = 참여자 work_days 합 (공동 목표)
- `floors` = `work_days // 5`, `next_floor_in` = `5 - work_days % 5`
- `crane_active` = 완공 전이고 `today - last_work_date < 7일`
- `stage`: 완공이면 `completed`, work_days 0이면 `lot`, floors 0이면 `frame`, 그 외 `building`

## 우체통

| 메서드 | 경로 | 응답 | 비고 |
| --- | --- | --- | --- |
| GET | `/api/mailbox/pending-links` | `PendingLink[]` | 본인의 `goal_links.status = pending`. 후보 목표와 확률 포함 |
| POST | `/api/goal-links/{id}/resolve` | 204 | body: `goal_id` (null = 목표 밖 업무). confirmed로 바꾸고 이후 분류 예시로 저장 |
| GET | `/api/help-requests` | `HelpRequest[]` | 받은 것·보낸 것. 원문 대신 `topic`만 |
| POST | `/api/help-requests` | 204 | body: `to_user_id, topic` |
| POST | `/api/help-requests/{id}/respond` | 204 | body: `accept` |
| POST | `/api/help-requests/{id}/resolve` | 204 | 요청자가 "도움받아 해결했어요" → 요청자(도움받은 사람) 정원에 꽃 (이름 = 도와준 사람 이름, `topic` = 도움 요청 주제) |
| GET | `/api/help-candidates?topic=` | `HelpCandidate[]` | 비슷한 문제를 해결한 일지가 있는 동료 최대 3명 (지금 같은 문제로 막힌 사람 제외) |
| GET | `/api/reports/weekly?week=last` | `WeeklyReport` | 지난주 월~일 |
| GET | `/api/reports/evidence.pdf?quarter_id=` | PDF | 목표별 평가 근거 |

## 회사 목표 현황

| 메서드 | 경로 | 응답 |
| --- | --- | --- |
| GET | `/api/company-goals/summary?quarter=current` | `CompanyGoalSummary[]` (목표 수, 완공 수, 작업일 합계만. 개인 일지 없음) |

## 아직 정할 것

- 레몬베이스 연동 방식: 레몬베이스가 외부 API를 열어주는지 확인 필요. 안 되면 회사 목표를 CSV로 가져오거나 관리자가 직접 입력(`source: "manual"`)
- 세션 쿠키 이름·만료, 휴대폰에서 다른 포트로 접속할 때 `SameSite=Lax` 동작 확인
