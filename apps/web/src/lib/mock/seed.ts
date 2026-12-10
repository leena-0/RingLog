import type { CompanyGoal, ISODate, ItemType, LinkStatus, Quarter, User } from "../api/types";

/**
 * mock 모드 시드 데이터. 백엔드 시드(사용자 3명, 분기 4개, 회사 목표 5개, 목표 7개)와
 * 같은 구성으로 맞췄다. 회사 목표 제목·일지 문장은 화면 확인용 예시다.
 */

export interface MockGoal {
  id: number;
  quarterId: number;
  companyGoalId: number;
  title: string;
  doneCriteria: string;
  memberIds: number[];
  /** 만든 사람. 없으면 첫 참여자 */
  createdById?: number;
  completedAt: ISODate | null;
  /** 지난 분기 목표는 링크 대신 고정 작업일 */
  staticWorkDays?: Record<number, number>;
  staticLastWorkDate?: ISODate;
}

export interface MockLink {
  id: number;
  itemId: number;
  journalId: number;
  userId: number;
  goalId: number | null; // null = 목표 밖 업무
  date: ISODate;
  text: string;
  parentText: string | null;
  type: ItemType;
  confidence: number;
  status: LinkStatus;
  candidates?: { goalId: number; confidence: number }[];
}

/** 업무일지 '어려웠던 점 · 해결'의 [문제]·[해결] 한 쌍 = 해결 경험 */
export interface MockResolution {
  id: number;
  userId: number;
  date: ISODate;
  problem: string;
  solution: string;
  shared: boolean; // false = (비공개)
}

/** 막힌 일 카드. 백엔드 help_cards와 같은 모양 */
export interface MockHelpCard {
  id: number;
  userId: number;
  title: string;
  goalId: number | null;
  status: import("../api/types").HelpCardStatus;
  answers: Record<string, string>;
  asked: Record<string, number>;
  lastAsked: string[]; // 방금 물어본 항목
  messages: import("../api/types").HelpMessage[];
  solutions: (import("../api/types").HelpSolution & { resolutionId: number })[];
  steps: import("../api/types").HelpStep[];
  report: import("../api/types").HelpReport | null;
  createdAt: ISODate;
  updatedAt: ISODate;
}

export interface MockFlower {
  id: number;
  ownerId: number; // 꽃이 피는 정원 = 해결 경험을 남긴 사람
  cardId: number | null;
  date: ISODate;
  topic: string; // 도움이 된 막힌 일
  problem: string;
  solution: string;
}

export interface MockStore {
  version: 1;
  today: ISODate;
  users: User[];
  quarters: Quarter[];
  companyGoals: CompanyGoal[];
  goals: MockGoal[];
  links: MockLink[];
  resolutions: MockResolution[];
  helpCards: MockHelpCard[];
  flowers: MockFlower[];
  postedScenarios: Record<string, number>; // scenarioId → journalId
  journals: import("../api/types").JournalResult[];
  nextId: number;
  /** 내 계정에서 고친 부서·직무. 없으면 기본값 */
  accounts?: Record<number, { departmentId: number; jobTitle: string | null }>;
  /** 읽은 소식 key (report:<id> / flower:<id>). 이번 분기 전 소식은 처음부터 읽음 */
  newsRead?: string[];
}

/** 해결 경험. 백엔드 시드(app/seed.py SOLVED)와 같은 문장 (+ mock 전용 디자인 토큰 1개) */
export const RESOLUTIONS: MockResolution[] = [
  { id: 801, userId: 1, date: "2026-11-03", problem: "신규 입사자마다 막히는 부분이 달라 목차 정하기 어려움", solution: "입사 3개월 이내 5명을 인터뷰해서 공통으로 막힌 순서대로 목차를 다시 배치", shared: true },
  { id: 802, userId: 1, date: "2026-10-13", problem: "색상 토큰 이름이 디자이너마다 달라 헷갈림", solution: "용도-단계 규칙(primary-500처럼)으로 이름을 통일하고 예시표를 위키에 올림", shared: true },
  { id: 803, userId: 2, date: "2026-11-10", problem: "PG사 테스트 서버 응답이 느려 결제 승인 타임아웃 발생", solution: "커넥션 타임아웃을 3초에서 10초로 늘리고, 실패하면 간격을 두고 2번 재시도 → 승인 실패 0건", shared: true },
  { id: 804, userId: 2, date: "2026-11-18", problem: "환불 API가 두 번 호출돼 중복 환불 발생", solution: "환불 요청마다 멱등성 키를 붙이고, 같은 키로 다시 오면 첫 응답을 그대로 돌려주도록 수정", shared: true },
  { id: 805, userId: 2, date: "2026-11-24", problem: "PG사마다 에러 코드가 달라 실패 원인 파악이 어려움", solution: "PG사별 에러 코드를 공통 코드표로 매핑하고, 로그에 원본 코드도 같이 남김", shared: true },
  { id: 806, userId: 2, date: "2026-12-01", problem: "스테이징과 운영의 결제 설정이 달라 배포 후 오류", solution: "환경별 결제 설정을 체크리스트로 만들고 배포 전에 설정 차이를 비교하는 단계를 추가", shared: true },
  { id: 807, userId: 2, date: "2026-12-02", problem: "결제 장애 회고 일정이 계속 밀림", solution: "팀장님께 회고를 주간 회의 고정 안건으로 요청", shared: false },
  { id: 808, userId: 3, date: "2026-11-05", problem: "문의 카테고리 기준이 사람마다 달라 라벨이 일치하지 않음", solution: "헷갈리는 문의 예시 30개로 기준표를 만들고 2명이 교차 라벨링해 다른 것만 다시 논의 → 일치율 92%", shared: true },
  { id: 809, userId: 3, date: "2026-11-19", problem: "라벨링 데이터가 적어 분류 정확도가 낮음", solution: "최근 3개월 문의를 더 모으고 비슷한 카테고리를 합쳐 12개를 7개로 줄임", shared: true },
];

// 이나영은 프로필이 없어 처음 로그인하면 온보딩(캐릭터·땅 고르기)부터 시작한다
export const USERS: User[] = [
  { id: 1, name: "이나영", slackUserId: "U_NAYOUNG", color: "#FFB5CB", profile: null },
  { id: 2, name: "이예린", slackUserId: null, color: "#B9E6D3", profile: { personId: "girl1", characterId: "mushroom", outfitId: "sky", landId: "blossom", villageName: "예린의 마을" } },
  { id: 3, name: "박서연", slackUserId: null, color: "#CDBFFF", profile: { personId: "girl1", characterId: "blossom", outfitId: "lavender", landId: "blossom", villageName: "서연의 꽃언덕" } },
];

const QUARTERS: Quarter[] = [
  { id: 1, label: "2026 Q1", startDate: "2026-01-01", endDate: "2026-03-31", isCurrent: false },
  { id: 2, label: "2026 Q2", startDate: "2026-04-01", endDate: "2026-06-30", isCurrent: false },
  { id: 3, label: "2026 Q3", startDate: "2026-07-01", endDate: "2026-09-30", isCurrent: false },
  { id: 4, label: "2026 Q4", startDate: "2026-10-01", endDate: "2026-12-31", isCurrent: true },
];

const COMPANY_GOALS: CompanyGoal[] = [
  { id: 1, quarterId: 1, title: "사내 협업 도구 정비", kpi: null, source: "lemonbase" },
  { id: 2, quarterId: 2, title: "고객 문의 대응 개선", kpi: "평균 응답 시간", source: "lemonbase" },
  { id: 3, quarterId: 3, title: "결제 경험 개선", kpi: "결제 완료율", source: "lemonbase" },
  { id: 4, quarterId: 4, title: "신규 입사자 경험 개선", kpi: null, source: "lemonbase" },
  { id: 5, quarterId: 4, title: "결제·고객 대응 안정화", kpi: "결제 실패율, 문의 처리 시간", source: "lemonbase" },
];

const GOALS: MockGoal[] = [
  // 지난 분기 (완공 3)
  { id: 1, quarterId: 1, companyGoalId: 1, title: "팀 위키 구조 개편", doneCriteria: "팀 위키 새 목차 공개", memberIds: [1], completedAt: "2026-03-20", staticWorkDays: { 1: 22 }, staticLastWorkDate: "2026-03-20" },
  { id: 2, quarterId: 2, companyGoalId: 2, title: "FAQ 자동 응답 초안", doneCriteria: "자주 묻는 질문 30개 답변 초안 완성", memberIds: [3], completedAt: "2026-06-18", staticWorkDays: { 3: 18 }, staticLastWorkDate: "2026-06-18" },
  { id: 3, quarterId: 3, companyGoalId: 3, title: "결제 화면 리뉴얼", doneCriteria: "새 결제 화면 전체 배포", memberIds: [1, 2], completedAt: "2026-09-25", staticWorkDays: { 1: 14, 2: 16 }, staticLastWorkDate: "2026-09-25" },
  // 이번 분기 (진행 중 4)
  { id: 4, quarterId: 4, companyGoalId: 4, title: "온보딩 가이드 리뉴얼", doneCriteria: "신규 입사자 온보딩 가이드 5장 전체 공개", memberIds: [1], completedAt: null },
  { id: 5, quarterId: 4, companyGoalId: 5, title: "결제 모듈 안정화", doneCriteria: "결제 실패 재시도·환불 중복 호출 문제 해결 후 운영 배포", memberIds: [1, 2], completedAt: null },
  { id: 6, quarterId: 4, companyGoalId: 5, title: "고객 문의 자동 분류", doneCriteria: "문의 분류 모델을 상담 도구에 적용", memberIds: [3], completedAt: null },
  { id: 7, quarterId: 4, companyGoalId: 4, title: "사내 디자인 시스템 정리", doneCriteria: "공통 컴포넌트 문서 사이트 공개", memberIds: [1], completedAt: null },
];

const TEXTS: Record<number, string[]> = {
  4: ["1장 '회사 소개' 개편안 작성", "신규 입사자 설문 결과 정리", "2장 '도구 설치' 스크린샷 교체", "온보딩 체크리스트 초안 작성", "인사팀과 가이드 목차 리뷰", "3장 '첫 주 업무 세팅' 자료 수집"],
  5: ["결제 실패 로그 패턴 분석", "PG사 오류 코드 정리", "재시도 로직 설계 리뷰", "결제 승인 타임아웃 모니터링 추가", "환불 API 응답 지연 원인 조사", "결제 모듈 단위 테스트 보강"],
  6: ["문의 데이터 라벨링 기준 정리", "분류 모델 베이스라인 학습", "오분류 사례 분석", "상담 도구 연동 방식 조사"],
  7: ["버튼 컴포넌트 현황 조사", "색상 팔레트 정리", "타이포그래피 규칙 초안", "디자인 토큰 도구 비교"],
};
const PARENT: Record<number, string> = { 4: "온보딩 가이드 리뉴얼", 5: "결제 모듈 안정화", 6: "고객 문의 자동 분류", 7: "사내 디자인 시스템 정리" };

function weekdays(from: ISODate, to: ISODate): ISODate[] {
  const out: ISODate[] = [];
  for (let t = Date.parse(from); t <= Date.parse(to); t += 86_400_000) {
    const d = new Date(t);
    if (d.getUTCDay() !== 0 && d.getUTCDay() !== 6) out.push(d.toISOString().slice(0, 10));
  }
  return out;
}

/** (목표, 사람)마다 작업일 N일을 마지막 작업일까지 고르게 흩뿌린다 */
const PLAN: { goalId: number; userId: number; days: number; last: ISODate }[] = [
  { goalId: 4, userId: 1, days: 23, last: "2026-12-04" },
  { goalId: 5, userId: 1, days: 15, last: "2026-12-04" },
  { goalId: 5, userId: 2, days: 12, last: "2026-12-03" },
  { goalId: 6, userId: 3, days: 8, last: "2026-11-18" },
  { goalId: 7, userId: 1, days: 4, last: "2026-10-13" },
];

export function createSeed(): MockStore {
  let id = 1000;
  const links: MockLink[] = [];
  let journalId = 1;
  for (const p of PLAN) {
    const pool = weekdays("2026-10-01", p.last);
    const step = pool.length / p.days;
    const dates = Array.from({ length: p.days }, (_, i) => pool[Math.max(0, Math.round(pool.length - 1 - i * step))]);
    dates.reverse().forEach((date, i) => {
      const texts = TEXTS[p.goalId];
      links.push({
        id: id++, itemId: id++, journalId: journalId++, userId: p.userId, goalId: p.goalId, date,
        text: texts[i % texts.length], parentText: PARENT[p.goalId], type: "done",
        confidence: 0.78 + ((i * 7) % 17) / 100, status: "confirmed",
      });
    });
  }
  // 12/5(금) 오늘: 이나영 일지 (마지막 작업 12/5)
  links.push(
    { id: id++, itemId: id++, journalId: journalId, userId: 1, goalId: 4, date: "2026-12-05", text: "3장 '첫 주 업무 세팅' 목차 확정", parentText: "온보딩 가이드 리뉴얼", type: "done", confidence: 0.91, status: "confirmed" },
    { id: id++, itemId: id++, journalId: journalId++, userId: 1, goalId: 5, date: "2026-12-05", text: "결제 실패 알림 문구 수정", parentText: "결제 모듈 안정화", type: "done", confidence: 0.86, status: "confirmed" },
  );
  // 목표 밖 업무
  for (const date of ["2026-11-23", "2026-11-30"]) {
    links.push({ id: id++, itemId: id++, journalId: journalId++, userId: 1, goalId: null, date, text: "팀 주간 회의 참석", parentText: null, type: "done", confidence: 0.12, status: "confirmed" });
  }
  links.push({ id: id++, itemId: id++, journalId: journalId++, userId: 1, goalId: null, date: "2026-11-26", text: "신규 입사자 노트북 세팅 지원", parentText: null, type: "done", confidence: 0.31, status: "confirmed" });
  // 확인 대기 4건 (우체통)
  const pend = (userId: number, date: ISODate, text: string, candidates: { goalId: number; confidence: number }[]) =>
    links.push({ id: id++, itemId: id++, journalId: journalId++, userId, goalId: candidates[0].goalId, date, text, parentText: null, type: "done", confidence: candidates[0].confidence, status: "pending", candidates });
  pend(1, "2026-12-03", "온보딩 체크리스트에 결제 관리자 권한 신청 항목 추가", [{ goalId: 4, confidence: 0.52 }, { goalId: 5, confidence: 0.47 }]);
  pend(1, "2026-12-02", "디자인 리뷰 회의에서 가이드 표지 시안 확인", [{ goalId: 4, confidence: 0.49 }, { goalId: 7, confidence: 0.44 }]);
  pend(2, "2026-12-02", "결제 오류 고객 응대 매크로 수정", [{ goalId: 5, confidence: 0.55 }]);
  pend(3, "2026-11-17", "상담 도구 태그 정리", [{ goalId: 6, confidence: 0.51 }]);

  return {
    version: 1,
    today: "2026-12-05",
    users: USERS,
    quarters: QUARTERS,
    companyGoals: COMPANY_GOALS,
    goals: GOALS,
    links,
    resolutions: RESOLUTIONS,
    helpCards: [],
    flowers: [
      // 이나영이 남긴 해결 경험이 다른 동료에게 도움이 됐던 꽃
      { id: 901, ownerId: 1, cardId: null, date: "2026-10-22", topic: "신규 입사자 교육 자료 목차", problem: RESOLUTIONS[0].problem, solution: RESOLUTIONS[0].solution },
      { id: 902, ownerId: 1, cardId: null, date: "2026-11-27", topic: "디자인 토큰 이름 정하기", problem: RESOLUTIONS[1].problem, solution: RESOLUTIONS[1].solution },
      { id: 903, ownerId: 2, cardId: null, date: "2026-11-12", topic: "결제 실패 원인 찾기", problem: RESOLUTIONS[4].problem, solution: RESOLUTIONS[4].solution },
    ],
    postedScenarios: {},
    journals: [],
    nextId: id + 10,
  };
}
