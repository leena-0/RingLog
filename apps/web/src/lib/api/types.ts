/**
 * Ringtopia API 타입.
 * 백엔드(FastAPI) 응답 형식과 1:1로 맞춘다. 필드 이름은 백엔드가 snake_case로 주면
 * client.ts의 toCamel()에서 camelCase로 바꿔 받는다.
 * 계약 전체는 docs/API_CONTRACT.md 참고.
 */

export type ISODate = string; // "2026-12-05"

/** journal_items.type — 수행 / 계획 / 어려움 / 기타 */
/** resolution: 업무일지 '어려웠던 점 · 해결'의 [해결]. 막힌 일 도우미가 참고하는 동료 경험 */
export type ItemType = "done" | "plan" | "blocker" | "other" | "resolution";

/** goal_links.status — 확정 / 확인 대기(우체통) / 거절 */
export type LinkStatus = "confirmed" | "pending" | "rejected";

/** 건물 단계: 부지 → 골조 → 층 공사 중 → 완공 */
export type BuildingStage = "lot" | "frame" | "building" | "completed";

/** 내 캐릭터와 나이테 땅. 처음 로그인하면 null → 온보딩으로 고른다 */
export interface Profile {
  /** 사람(얼굴·머리). lib/customize.ts PEOPLE. 예전 계정은 백엔드가 girl1로 채운다 */
  personId: string;
  characterId: string; // lib/customize.ts CHARACTERS (모자)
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

export type UserRole = "member" | "admin";

/**
 * 로그인한 본인 정보 (GET /api/me). 동료 목록(User)에는 없는 이메일·역할이 있다.
 * 화면 순서: signedUp이 false면 /signup(부서·동의) → profile이 null이면 /onboarding → 마을
 */
/** 회사 = Slack 워크스페이스. Slack으로 가입하면 정해진다 */
export interface Company {
  id: number;
  name: string;
}

export interface Me extends User {
  company: Company | null;
  /** Slack 계정 이메일. 비밀번호를 정하면 이메일 로그인 아이디가 된다 */
  email: string | null;
  /** admin은 회사 설정(부서·분기·회사 목표·KPI)만 관리한다. 다른 사람 기록은 볼 수 없다 */
  role: UserRole;
  departmentId: number | null;
  jobTitle: string | null;
  avatarUrl: string | null;
  signedUp: boolean;
  /** 이 계정에 이어진 업무일지 수. 가입 화면에서 "지난 업무일지 N건을 찾았어요" */
  journalCount: number;
}

export interface Department {
  id: number;
  name: string;
  code: string;
  parentId: number | null;
}

/** 회사(워크스페이스) 설정. 관리자만 (GET·PUT /api/admin/company) */
export interface CompanySettings {
  id: number;
  name: string;
  slackTeamId: string | null;
  slackTeamDomain: string | null;
  /** 이 워크스페이스에 봇이 설치돼 일지를 받을 수 있는지 */
  botInstalled: boolean;
  /** 업무일지 채널 ID (C...). 봇을 이 채널에 초대해야 한다 */
  journalChannelId: string | null;
  /** 봇 설치·다시 설치 주소 */
  installUrl: string;
}

export interface SignupDetails {
  departmentId: number;
  jobTitle: string | null;
  consent: boolean;
}

export interface Quarter {
  id: number;
  label: string; // "2026 Q4"
  startDate: ISODate;
  endDate: ISODate;
  isCurrent: boolean;
}

/** 상위 목표(회사 목표). 관리자가 분기마다 정하고, 사원은 하나를 골라 자기 목표(하위 목표)를 만든다 */
export interface CompanyGoal {
  id: number;
  quarterId: number;
  title: string;
  /** 연결된 KPI 설명. 정성 목표면 null */
  kpi: string | null;
  /** 레몬베이스에서 가져온 목표인지. 관리자가 Ringtopia에서 정하면 manual */
  source: "lemonbase" | "manual";
}

/** 관리자 화면의 상위 목표. 걸린 하위 목표 수만 보이고 누구 것인지는 없다 */
export interface AdminCompanyGoal extends CompanyGoal {
  goalCount: number;
}

/** 상위 목표 추가·고치기 (관리자) */
export interface CompanyGoalInput {
  title: string;
  /** KPI·측정 기준 설명. 비우면 정성 목표 */
  kpi: string | null;
}

export interface GoalMember {
  userId: number;
  name: string;
  /** 인부로 서는 캐릭터 (프로필이 없으면 null → 기본 새싹) */
  personId?: string | null;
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
  createdById: number; // 만든 사람. 목표 삭제는 이 사람만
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
  /** 층마다 완성된 날. 공동 목표는 모든 참여자 작업일을 합쳐 계산하고, 누가 일했는지는 없다 */
  floorCompletedOn: { floor: number; date: ISODate }[];
  /** 이번 분기 목표만 고치거나 지울 수 있다 */
  editable: boolean;
}

/**
 * 내 정원의 꽃. 누군가 막힌 일 도우미에서 내 해결 경험을 고르면 핀다.
 * 누가 골랐는지는 익명이고, 꽃을 누르면 도움이 된 내 해결 방법을 보여 준다.
 */
export interface Flower {
  id: number;
  date: ISODate;
  /** 내 경험이 도움이 된 막힌 일 */
  topic: string;
  /** 내가 남긴 [문제] */
  problem: string;
  /** 내가 남긴 [해결] */
  solution: string;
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
  /** Slack 원문 링크. 워크스페이스 주소를 모르면 null */
  slackPermalink: string | null;
  candidates: LinkCandidate[];
}

/** 정기 작업이 우체통에 넣어 둔 리포트 PDF (GET /api/mailbox/reports) */
export interface MailboxReport {
  id: number;
  kind: "weekly" | "quarter" | "half";
  title: string;
  periodStart: ISODate;
  periodEnd: ISODate;
  pendingLinkCount: number;
  llmUsed: boolean;
  createdAt: string;
  readAt: string | null;
  slackSentAt: string | null;
}

/* ---------- 도움: 막힌 일 도우미 (AI 에이전트) ---------- */

/** reported면 카드를 눌렀을 때 리포트, 그 밖에는 AI와 대화로 간다 */
export type HelpCardStatus = "draft" | "chatting" | "choosing" | "reported";

export interface HelpCard {
  id: number;
  title: string; // 막힌 업무 이름
  goal: { id: number; title: string } | null;
  status: HelpCardStatus;
  progress: number; // 0~100
  chosenTitle: string | null; // 고른 해결 경험
  createdAt: ISODate;
  updatedAt: ISODate;
}

export interface HelpMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
}

/** AI가 대화에서 정리하는 항목 (상세 정보 / 담당 업무 / 막힌 점) */
export interface HelpTarget {
  key: string;
  label: string;
  group: "blocker" | "detail" | "task";
  required: boolean;
  done: boolean;
}

/** 동료 해결 경험. 누가 했는지는 익명 */
export interface HelpSolution {
  id: number;
  title: string;
  summary: string; // 어떻게 해결했는지
  why: string; // 내 상황과 왜 비슷한지
  similarity: number;
  chosen: boolean;
}

export interface HelpStep {
  name: string;
  detail: string;
}

export interface HelpReportRow {
  label: string;
  text: string;
}

export interface HelpReport {
  detail: HelpReportRow[]; // 상세 정보
  task: HelpReportRow[]; // 담당 업무
  blocker: HelpReportRow[]; // 막힌 점
  solution: { title: string; summary: string; why: string } | null; // 참고한 해결 경험
  guide: { headline: string; steps: string[]; check: string }; // 해결 가이드
}

/** 리포트 직접 수정. 보낸 섹션만 바뀐다. 동료의 '참고한 해결'은 고칠 수 없다 */
export type HelpReportEdit = Partial<Pick<HelpReport, "detail" | "task" | "blocker" | "guide">>;

export interface HelpCardDetail extends HelpCard {
  messages: HelpMessage[];
  targets: HelpTarget[];
  ready: boolean; // 해결 경험을 찾아볼 수 있는지
  solutions: HelpSolution[];
  steps: HelpStep[]; // 에이전트가 거친 단계
  report: HelpReport | null;
}

export interface WeeklyReportGoalRow {
  goalId: number;
  title: string;
  weekDays: number;
  totalDays: number;
  floors: number;
}

/** 막힌 점 → 해결 조치 → 현재 상태. 같은 일지의 [문제]·[해결] 쌍이 있으면 resolved */
export interface WeeklyReportBlocker {
  date: ISODate;
  problem: string;
  solution: string | null;
  status: "resolved" | "unresolved";
}

export interface WeeklyReport {
  weekStart: ISODate;
  weekEnd: ISODate;
  rows: WeeklyReportGoalRow[];
  highlights: MyLink[];
  idleGoals: string[];
  outOfGoal: { date: ISODate; text: string }[];
  /** 막힌 점과 해결. mock에는 없을 수 있다 */
  blockers?: WeeklyReportBlocker[];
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

/** 전체 목표 목록의 공개 범위. 상세 일지와 완료 기준은 포함하지 않는다. */
export interface CompanyGoalItem {
  id: number;
  companyGoalId: number | null;
  title: string;
  ownerNames: string[];
  /** ownerNames와 같은 순서. 캐릭터 옷 색으로 담당자 아바타를 칠한다 */
  ownerOutfitIds: (string | null)[];
  ownerPersonIds: (string | null)[];
  ownerCharacterIds: (string | null)[];
  departmentIds: number[];
  departmentNames: string[];
  workDays: number;
  floors: number;
  stage: BuildingStage;
  isMine: boolean;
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

/** 목표 수정. 보낸 항목만 바뀐다. memberIds는 본인 외 참여자 전체 */
export type UpdateGoalInput = Partial<CreateGoalInput>;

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

export interface GuestbookEntry { id: string; authorName: string; text: string; createdAt: string; }
export interface GuestbookNotifications { unreadCount: number; latestAuthorName: string | null; }
export interface Visit { owner: User; village: Village; }
