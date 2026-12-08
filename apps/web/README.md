# Ringtopia Web (프론트엔드)

Slack에 쓴 업무일지가 내 목표 건물로 자라는 마을. 휴대폰 화면 기준(최대 폭 448px)으로 만든 Next.js 앱입니다.

## 바로 실행

```bash
npm install
cp .env.example .env.local   # 기본값: mock 모드 (백엔드 없이 동작)
npm run dev -- -H 0.0.0.0    # 같은 와이파이의 휴대폰에서도 접속 가능
```

- 노트북: http://localhost:3000
- 휴대폰: 노트북과 같은 와이파이에 연결한 뒤 `http://<노트북 사설 IP>:3000`
  (macOS: `ipconfig getifaddr en0`, Windows: `ipconfig`)
- 휴대폰 브라우저의 "홈 화면에 추가"를 누르면 앱처럼 전체 화면으로 열립니다 (`public/manifest.webmanifest`).

처음 화면에서 시연용 사용자(이나영·이예린·박서연)를 고르면 그 사람의 마을이 열립니다.
이나영은 아직 꾸미기를 안 한 상태라 **온보딩(캐릭터 → 나이테 땅 → 마을 이름)** 부터 시작합니다. 나중에 바꾸려면 마을 화면의 캐릭터(PC는 왼쪽 아래)를 누르세요.

PC에서도 같은 주소로 열면 됩니다. 폭 1024px 이상이면 왼쪽 사이드바 + 2단 화면, 그보다 좁으면 휴대폰 화면(하단 탭바)으로 바뀝니다.
`/demo`(시연 도구)에서 시나리오 4개의 일지를 "Slack에 올리기"로 처리해 보고, 건물이 어떻게 바뀌는지 확인할 수 있습니다.
시드로 되돌리려면 시연 도구의 "시드로 되돌리기"를 누르세요 (mock 데이터는 브라우저 localStorage에 저장됨).

## 백엔드(FastAPI)에 연결

`.env.local`을 이렇게 바꿉니다.

```bash
NEXT_PUBLIC_API_MODE=live
NEXT_PUBLIC_API_BASE_URL=http://<노트북 사설 IP>:8000   # 휴대폰에서 보려면 localhost 말고 IP
```

백엔드 쪽에 필요한 것:

1. `docs/API_CONTRACT.md`의 엔드포인트 (응답은 snake_case로 줘도 됨, 프론트가 camelCase로 바꿔 받음)
2. CORS: `allow_origins=["http://<IP>:3000", "http://localhost:3000"]`, `allow_credentials=True`
3. 로그인: `GET /auth/slack/login` → Slack OAuth(Sign in with Slack) → 세션 쿠키 → 프론트 `/`로 리다이렉트 (아직 없음)
   - Slack 로그인 전까지는 백엔드 `.env`에 `DEV_LOGIN=true`를 넣으면, 로그인 화면에 시연용 사용자 목록이 나와 골라서 들어갈 수 있어요

## 폴더 구조

```
ringlog-web/
├─ public/
│  ├─ ringtopia-icon-cream.svg  앱 아이콘 (나이테 + 새싹)
│  └─ manifest.webmanifest      홈 화면 추가(PWA) 설정
├─ docs/
│  └─ API_CONTRACT.md           백엔드와 맞출 API 목록
├─ src/
│  ├─ app/                      Next.js App Router (폴더 = 주소)
│  │  ├─ layout.tsx             폰트, 뷰포트(노치 대응), PWA 메타
│  │  ├─ globals.css            디자인 토큰(파스텔 색·둥근 모서리), 캔디 버튼, 애니메이션
│  │  ├─ providers.tsx          TanStack Query
│  │  ├─ login/page.tsx         로그인 (live: Slack + 시연용 로그인이 켜져 있으면 사용자 고르기, mock: 사용자 고르기)
│  │  ├─ onboarding/page.tsx    처음 로그인: 캐릭터 → 나이테 땅 → 마을 이름
│  │  ├─ demo/page.tsx          시연 도구: 시나리오 일지 올리기 → AI 처리 결과
│  │  └─ (main)/                로그인 후 영역. 아래 탭바가 붙음
│  │     ├─ layout.tsx          로그인 확인 + 탭바
│  │     ├─ page.tsx            ① 내 마을
│  │     ├─ goals/page.tsx      내 목표 목록
│  │     ├─ goals/[id]/page.tsx ② 목표 상세 (본인 일지만, 완료 신고)
│  │     ├─ goals/new/page.tsx  ③ 목표 등록 (레몬베이스 회사 목표 선택)
│  │     ├─ mailbox/page.tsx    ④ 우체통 (확인 필요 / 소식)
│  │     ├─ help/page.tsx       도움: 막힌 일 카드 목록 (+ 새 카드)
│  │     ├─ help/[id]/page.tsx  카드 선택 → 리포트 있으면 리포트, 없으면 AI와 대화
│  │     ├─ company/page.tsx    ⑤ 회사 목표 현황
│  │     ├─ customize/page.tsx  마을 꾸미기 (언제든 다시 고르기)
│  │     └─ album/[quarterId]/  나이테를 누르면 여는 지난 분기 앨범
│  ├─ components/
│  │  ├─ character/Character.tsx 캐릭터 6종(모자) × 옷 색 6가지, 인부용 안전모
│  │  ├─ customize/ProfileEditor.tsx 온보딩·꾸미기 공용 (실시간 미리보기)
│  │  ├─ village/               마을 그림 (SVG)
│  │  │  ├─ VillageScene.tsx    그루터기·나이테·땅·정원·우체통 배치
│  │  │  ├─ Building.tsx        부지 → 골조 → 층 → 완공
│  │  │  ├─ Crane.tsx           가동(흔들림) / 멈춤(zz)
│  │  │  ├─ Tree.tsx            땅 테마별 나무 (둥근·소나무·벚꽃·야자·눈·단풍)
│  │  │  ├─ Sprout.tsx          로딩 화면 마스코트
│  │  │  └─ palette.ts          건물 색
│  │  ├─ goal/GoalCard.tsx
│  │  ├─ mailbox/               PendingLinks, WeeklyReportCard
│  │  ├─ help/                  막힌 일 도우미: HelpCardItem, NewHelpCard, HelpChat, SolutionPicker, HelpReport, AgentSteps
│  │  └─ ui/                    Card, Pill, TopBar, TabBar(모바일), Sidebar(PC), nav, Avatar, FloorProgress, States
│  └─ lib/
│     ├─ api/
│     │  ├─ types.ts            백엔드 테이블과 맞춘 타입
│     │  ├─ client.ts           RingtopiaApi 인터페이스 + live(fetch) 구현
│     │  └─ index.ts            NEXT_PUBLIC_API_MODE로 live/mock 선택
│     ├─ mock/                  백엔드 없이 도는 가짜 API
│     │  ├─ seed.ts             사용자 3·분기 4·회사 목표 5·목표 7 (백엔드 시드와 같은 구성)
│     │  ├─ scenarios.ts        시나리오 ①~④ 원문과 기대 결과
│     │  ├─ helpAgent.ts        막힌 일 도우미 흉내 (질문 순서·해결 경험 검색·가이드)
│     │  └─ api.ts              작업일·층·크레인 계산, 우체통, 도움 카드·꽃
│     ├─ hooks/queries.ts       화면이 쓰는 데이터 훅 (조회·변경 후 자동 새로고침)
│     ├─ customize.ts           캐릭터·옷 색·나이테 땅 테마 카탈로그
│     ├─ rules.ts               5작업일 = 1층, 7일 크레인 규칙
│     └─ format.ts              날짜 표시
```

## 구현 방식 요약

| 주제 | 방식 |
| --- | --- |
| 화면 구성 | App Router. `(main)` 그룹은 로그인 확인과 하단 탭바를 공통으로 씀 |
| 데이터 | 화면은 `lib/hooks/queries.ts`의 훅만 씀. 훅은 `api` 객체를 부르고, `api`는 live/mock 중 하나 |
| 상태 갱신 | 목표 등록·완료, 우체통 확인, 도움 카드 대화·고르기 뒤 관련 데이터를 모두 다시 받음 (TanStack Query invalidate) |
| 마을 그림 | 이미지 파일 없이 SVG 코드로 그림. 건물 상태는 API의 `stage`, `floors`, `nextFloorIn`, `craneActive`로 결정 |
| 계산 위치 | 작업일·층·크레인은 **백엔드가 계산해서 줌**. `rules.ts`는 mock과 안내 문구용 |
| 개인정보 | 목표 상세의 `myLinks`는 본인 일지만. 공동 목표도 층수(합계)만 공유 |
| 모바일 | 최대 폭 448px, 노치·홈 인디케이터 여백(safe-area), 터치 영역 44px 이상, 홈 화면 추가 |
| PC | Tailwind `lg:`(1024px~)에서 하단 탭바 → 왼쪽 사이드바, 마을·목표 상세는 2단, 목록은 2열 |
| 꾸미기 | 프로필(캐릭터·옷 색·땅·마을 이름)은 id만 백엔드에 저장, 그림은 `customize.ts` 카탈로그로 프론트가 그림. 새 캐릭터·땅은 카탈로그와 그림 함수에 한 항목씩 추가 |
| 접근성 | 진짜 `button`/`a`/`input`, 탭에 `role="tab"`, 마을 그림에 `aria-label`, 움직임 줄이기 설정 존중 |

## 디자인 방향

- 파스텔 하늘 → 크림 배경, 둥근 카드(28px), 누르면 쏙 들어가는 '캔디' 버튼
- 제목 폰트 Jua, 본문 Gowun Dodum (Google Fonts)
- 캐릭터(새싹·도토리·버섯·구름·꽃잎·딸기 모자)와 하늘에 뜬 그루터기 마을은 Ringtopia용으로 새로 그린 것 (다른 게임 캐릭터·에셋은 쓰지 않음)
- 나이테 땅 5종: 숲속 그루터기, 벚꽃 언덕, 바닷가 섬, 눈꽃 숲, 단풍 마을 (하늘색·잔디·나이테 나무색·가장자리 나무가 바뀜)
- 색 바꾸기: `src/app/globals.css`의 `@theme`, 건물 색은 `components/village/palette.ts`

## 시연 시나리오 (/demo)

| # | 사용자 | 확인할 장면 |
| --- | --- | --- |
| ① | 이나영 | 온보딩·결제 건물에 작업일 +1(같은 날 항목 2개여도 1일), 팀 회의는 목표 밖, 잘된 점·어려움·계획은 작업일 아님 |
| ② | 이나영 | 애매한 항목은 우체통 '확인 필요'로, 빈 `1.` 항목은 제외 |
| ③ | 이나영 | 10/13 이후 멈춘 '사내 디자인 시스템 정리' 크레인이 다시 움직이고 1층 완성 |
| ④ | 이예린 | 형식 없는 일지에서 수행 2·계획 1, 공동 목표 층수는 두 사람 합, 이나영 화면엔 이예린 일지 안 보임 |

mock 모드의 시나리오 결과는 '백엔드가 이렇게 처리해야 한다'는 기대값입니다. live 모드에서는 같은 원문을 Slack 채널에 올려 실제 결과와 비교하세요.
