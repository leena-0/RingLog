/**
 * RingLog API 타입.
 * 백엔드(FastAPI) 응답 형식과 1:1로 맞춘다. 필드 이름은 백엔드가 snake_case로 주면
 * client.ts의 toCamel()에서 camelCase로 바꿔 받는다.
 * 계약 전체는 docs/API_CONTRACT.md 참고.
 */

export type ISODate = string; // "2026-12-05"

/** journal_items.type — 수행 / 계획 / 어려움 / 기타 */
export type ItemType = "done" | "plan" | "blocker" | "other";

/** goal_links.status — 확정 / 확인 대기(우체통) / 거절 */
export type LinkStatus = "confirmed" | "pending" | "rejected";

/** 건물 단계: 부지 → 골조 → 층 공사 중 → 완공 */
export type BuildingStage = "lot" | "frame" | "building" | "completed";

/** 내 캐릭터와 나이테 땅. 처음 로그인하면 null → 온보딩으로 고른다 */
export interface Profile {
  characterId: string; // lib/customize.ts CHARACTERS
  outfitId: string; // OUTFITS
  landId: string; // LANDS
  villageName: string;
}

export interface User {
  id: number;
  name: string;
  slackUserId: string | null;
  /** 아바타 배경색 (프론트 표시용, 백엔드가 안 주면 id로 정함) */
  color?: string;
  profile: Profile | null;
}

export interface Quarter {
  id: number;
  label: string; // "2026 Q4"
  startDate: ISODate;
  endDate: ISODate;
  isCurrent: boolean;
}

export interface CompanyGoal {
  id: number;
  quarterId: number;
  title: string;
  /** 연결된 KPI 설명. 정성 목표면 null */
  kpi: string | null;
  /** 레몬베이스에서 가져온 목표인지 */
  source: "lemonbase" | "manual";
}

export interface GoalMember {
  userId: number;
  name: string;
  /** 인부로 서는 캐릭터 (프로필이 없으면 null → 기본 새싹) */
  characterId: string | null;
  outfitId: string | null;
  /** 이 사람의 작업일 (공동 목표 층수 = 참여자 작업일 합) */
  workDays: number;
}

export interface Goal {
  id: number;
  quarterId: number;
  companyGoalId: number;
  companyGoalTitle: string;
  title: string; // = 건물 이름
  doneCriteria: string;
  isShared: boolean;
  members: GoalMember[];
  workDays: number; // 참여자 합계
  floors: number; // workDays / 5 내림
  nextFloorIn: number; // 다음 층까지 남은 작업일
  lastWorkDate: ISODate | null;
  craneActive: boolean; // 최근 7일 안에 작업일이 있는가
  stage: BuildingStage;
  completedAt: ISODate | null;
}

/** 목표 상세에서 보여주는 '본인' 연결 일지 한 줄 */
export interface MyLink {
  linkId: number;
  itemId: number;
  date: ISODate;
  text: string;
  /** 번호 목록의 상위 업무 (예: "1. 온보딩 가이드 리뉴얼") */
  parentText: string | null;
  confidence: number; // 0~1
  status: LinkStatus;
  slackPermalink: string | null;
}

export interface GoalDetail extends Goal {
  myLinks: MyLink[];
}

export interface Flower {
  id: number;
  /** 꽃 이름 = 도와준 사람 이름 */
  name: string;
  date: ISODate;
  /** 어떤 도움이었는지 (도움 요청 주제) */
  topic?: string;
}

export interface Ring {
  quarterId: number;
  label: string;
  goalCount: number;
  completedCount: number;
}

export interface Village {
  quarter: Quarter;
  today: ISODate;
  goals: Goal[];
  rings: Ring[]; // 지난 분기, 오래된 것 먼저
  flowers: Flower[];
  mailboxCount: number;
}

export interface LinkCandidate {
  goalId: number;
  title: string;
  confidence: number;
}

export interface PendingLink {
  linkId: number;
  itemId: number;
  date: ISODate;
  text: string;
  parentText: string | null;
  candidates: LinkCandidate[];
}

export interface HelpRequest {
  id: number;
  direction: "received" | "sent";
  otherUser: { id: number; name: string };
  /** 원문 대신 주제만 */
  topic: string;
  status: "pending" | "accepted" | "declined" | "resolved";
  createdAt: ISODate;
}

export interface HelpCandidate {
  userId: number;
  name: string;
  reason: string;
}

export interface WeeklyReportGoalRow {
  goalId: number;
  title: string;
  weekDays: number;
  totalDays: number;
  floors: number;
}

export interface WeeklyReport {
  weekStart: ISODate;
  weekEnd: ISODate;
  rows: WeeklyReportGoalRow[];
  highlights: MyLink[];
  idleGoals: string[];
  outOfGoal: { date: ISODate; text: string }[];
  pendingCount: number;
  helpGiven: number;
  helpReceived: number;
  flowersReceived: number;
}

export interface CompanyGoalSummary {
  companyGoal: CompanyGoal;
  goalCount: number;
  completedCount: number;
  workDaysTotal: number;
}

export interface Album {
  quarter: Quarter;
  goals: Goal[];
  flowers: Flower[];
}

export interface CreateGoalInput {
  companyGoalId: number;
  title: string;
  doneCriteria: string;
  memberIds: number[]; // 본인 외 공동 참여자
}

/** 시연 도구: 일지 한 건을 처리한 결과 */
export interface ParsedItem {
  text: string;
  parentText: string | null;
  type: ItemType;
  goalTitle: string | null;
  confidence: number | null;
  status: LinkStatus | "out_of_goal" | "not_linked";
}

export interface JournalResult {
  journalId: number;
  userName: string;
  date: ISODate;
  rawText: string;
  items: ParsedItem[];
  skippedEmpty: number;
  notes: string[];
}
