import type { ISODate, ItemType } from "../api/types";

/**
 * 시연 시나리오 4개. 원문은 사내 업무일지 형식(오늘 한 일 / 잘된 점 / 어려웠던 점 · 해결 / 내일 계획).
 * '어려웠던 점 · 해결'은 [문제]·[해결] 쌍으로 쓴다. [해결]은 막힌 일 도우미가 참고하는 해결 경험이 된다.
 * mock 모드에서는 '백엔드가 이렇게 처리해야 한다'는 기대 결과를 그대로 적용한다.
 * live 모드에서는 같은 원문을 Slack 채널에 올려 실제 결과와 비교하면 된다.
 */
export interface ScenarioItem {
  text: string;
  parentText: string | null;
  type: ItemType;
  /** done 항목만: 연결 결과 */
  outcome?: "confirmed" | "pending" | "out_of_goal";
  goalId?: number;
  confidence?: number;
  candidates?: { goalId: number; confidence: number }[];
  /** resolution 항목만: 짝이 되는 [문제] */
  problemText?: string;
}

export interface Scenario {
  id: string;
  title: string;
  userId: number;
  date: ISODate;
  rawText: string;
  items: ScenarioItem[];
  skippedEmpty: number;
  checks: string[];
}

export const SCENARIOS: Scenario[] = [
  {
    id: "s1",
    title: "기본: 개인·공동·목표 밖 업무가 섞인 하루",
    userId: 1,
    date: "2026-12-07",
    rawText: `- 오늘 한 일
  1. 온보딩 가이드 리뉴얼
     - 3장 '첫 주 업무 세팅' 초안 작성
     - 신규 입사자 2명 인터뷰 내용 목차에 반영
  2. 결제 모듈 안정화
     - 결제 실패 재시도 로직 타임아웃 조건 수정
  3. 팀 주간 회의 참석
- 잘된 점
  1. 인터뷰에서 나온 질문을 가이드 FAQ로 바로 옮길 수 있었음
- 어려웠던 점 · 해결
  1. [문제] PG사 테스트 서버 응답이 느려 재시도 테스트가 오래 걸림
     [해결] 재시도 테스트는 목 서버로 돌리고, 실제 PG 연동 테스트는 하루 한 번만 실행
  2. [문제] 3장 스크린샷이 계속 바뀌어 다시 찍어야 함
     [해결] 아직
- 내일 계획
  1. 온보딩 가이드 3장 리뷰 요청
  2. 재시도 로직 통합 테스트 추가`,
    items: [
      { text: "3장 '첫 주 업무 세팅' 초안 작성", parentText: "온보딩 가이드 리뉴얼", type: "done", outcome: "confirmed", goalId: 4, confidence: 0.93 },
      { text: "신규 입사자 2명 인터뷰 내용 목차에 반영", parentText: "온보딩 가이드 리뉴얼", type: "done", outcome: "confirmed", goalId: 4, confidence: 0.9 },
      { text: "결제 실패 재시도 로직 타임아웃 조건 수정", parentText: "결제 모듈 안정화", type: "done", outcome: "confirmed", goalId: 5, confidence: 0.94 },
      { text: "팀 주간 회의 참석", parentText: null, type: "done", outcome: "out_of_goal", confidence: 0.11 },
      { text: "인터뷰에서 나온 질문을 가이드 FAQ로 바로 옮길 수 있었음", parentText: null, type: "other" },
      { text: "PG사 테스트 서버 응답이 느려 재시도 테스트가 오래 걸림", parentText: null, type: "blocker" },
      { text: "재시도 테스트는 목 서버로 돌리고, 실제 PG 연동 테스트는 하루 한 번만 실행", parentText: null, type: "resolution", problemText: "PG사 테스트 서버 응답이 느려 재시도 테스트가 오래 걸림" },
      { text: "3장 스크린샷이 계속 바뀌어 다시 찍어야 함", parentText: null, type: "blocker" },
      { text: "온보딩 가이드 3장 리뷰 요청", parentText: null, type: "plan" },
      { text: "재시도 로직 통합 테스트 추가", parentText: null, type: "plan" },
    ],
    skippedEmpty: 0,
    checks: [
      "온보딩 가이드 리뉴얼·결제 모듈 안정화 건물에 작업일이 1일씩 더해져요 (온보딩은 항목이 2개여도 같은 날이라 1일).",
      "팀 주간 회의 참석은 목표 밖 업무로 분류돼요.",
      "잘된 점은 기타, [문제]는 어려움, 내일 계획은 계획으로 분류되고 작업일에는 들어가지 않아요.",
      "[문제]·[해결] 쌍은 해결 경험으로 저장돼요. 다른 동료가 막힌 일 도우미에서 비슷한 문제를 겪으면 이름 없이 참고해요. '[해결] 아직'은 문제만 남아요.",
    ],
  },
  {
    id: "s2",
    title: "애매한 연결 → 우체통",
    userId: 1,
    date: "2026-12-08",
    rawText: `- 오늘 한 일
  1. 결제 오류 발생 시 고객 안내 문서 작성
  2. 온보딩 가이드 스크린샷 최신 화면으로 교체
- 잘된 점
  1.
- 어려웠던 점 · 해결
  1.
- 내일 계획
  1. 안내 문서 CS팀 공유`,
    items: [
      { text: "결제 오류 발생 시 고객 안내 문서 작성", parentText: null, type: "done", outcome: "pending", goalId: 5, confidence: 0.48, candidates: [{ goalId: 5, confidence: 0.48 }, { goalId: 4, confidence: 0.41 }] },
      { text: "온보딩 가이드 스크린샷 최신 화면으로 교체", parentText: null, type: "done", outcome: "confirmed", goalId: 4, confidence: 0.92 },
      { text: "안내 문서 CS팀 공유", parentText: null, type: "plan" },
    ],
    skippedEmpty: 2,
    checks: [
      "1번은 온보딩 가이드와 결제 모듈 사이에서 확률이 낮아, 우체통의 '확인이 필요한 연결'로 들어가요. 답하기 전에는 작업일에 넣지 않아요.",
      "잘된 점·어려웠던 점의 빈 '1.'은 항목으로 뽑지 않아요.",
    ],
  },
  {
    id: "s3",
    title: "멈춘 건물 다시 움직이기",
    userId: 1,
    date: "2026-12-09",
    rawText: `- 오늘 한 일
  1. 사내 디자인 시스템 정리
     - 버튼, 입력창 컴포넌트 variant 정리
     - 색상 토큰 이름 규칙 팀 공유
- 잘된 점
  1. 디자이너분과 토큰 규칙 바로 합의함
- 어려웠던 점 · 해결
  1.
- 내일 계획
  1. 공통 컴포넌트 문서화 5개`,
    items: [
      { text: "버튼, 입력창 컴포넌트 variant 정리", parentText: "사내 디자인 시스템 정리", type: "done", outcome: "confirmed", goalId: 7, confidence: 0.95 },
      { text: "색상 토큰 이름 규칙 팀 공유", parentText: "사내 디자인 시스템 정리", type: "done", outcome: "confirmed", goalId: 7, confidence: 0.9 },
      { text: "디자이너분과 토큰 규칙 바로 합의함", parentText: null, type: "other" },
      { text: "공통 컴포넌트 문서화 5개", parentText: null, type: "plan" },
    ],
    skippedEmpty: 1,
    checks: ["10월 13일 이후 크레인이 멈춰 있던 '사내 디자인 시스템 정리' 건물이 다시 움직여요. 작업일 5일이 되어 1층이 올라가요."],
  },
  {
    id: "s4",
    title: "이예린: 형식 없는 일지",
    userId: 2,
    date: "2026-12-07",
    rawText:
      "오늘은 PG사랑 결제 승인 API 에러 코드 매핑 다시 맞췄고 환불 중복 호출 건 원인 찾아서 수정했어요. 내일은 수정한 거 스테이징에 올려서 확인해볼 예정입니다.",
    items: [
      { text: "PG사와 결제 승인 API 에러 코드 매핑 재정리", parentText: null, type: "done", outcome: "confirmed", goalId: 5, confidence: 0.91 },
      { text: "환불 중복 호출 원인 찾아 수정", parentText: null, type: "done", outcome: "confirmed", goalId: 5, confidence: 0.89 },
      { text: "수정 사항 스테이징 배포 후 확인", parentText: null, type: "plan" },
    ],
    skippedEmpty: 0,
    checks: [
      "형식이 없어도 문맥으로 수행 2개, 계획 1개가 나와요.",
      "공동 목표 '결제 모듈 안정화'에 이예린의 작업일이 더해지고, 층수는 두 사람의 작업일 합으로 계산돼요.",
      "이나영으로 로그인해 건물을 눌러도 이예린의 일지는 보이지 않아요.",
    ],
  },
];
