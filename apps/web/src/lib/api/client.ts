import type {
  AdminCompanyGoal,
  Album,
  CompanyGoal,
  CompanySettings,
  CompanyGoalSummary,
  CompanyGoalItem,
  CompanyGoalInput,
  CreateGoalInput,
  Department,
  Goal,
  GoalDetail,
  HelpCard,
  HelpCardDetail,
  HelpReportEdit,
  JournalResult,
  MailboxNews,
  Me,
  PendingLink,
  User,
  Profile,
  SignupDetails,
  UpdateGoalInput,
  Village,
} from "./types";

/**
 * 화면이 쓰는 API 전체. live(FastAPI)와 mock(브라우저 시드 데이터)이 같은 모양을 구현한다.
 * 화면 코드는 어느 쪽인지 모른다.
 */
export interface RingtopiaApi {
  neighbors(): Promise<User[]>; // 놀러 갈 수 있는 이웃 (같은 회사, 가입을 마친 사람)
  visit(userId: number): Promise<import("./types").Visit>;
  guestbook(userId: number): Promise<import("./types").GuestbookEntry[]>;
  signGuestbook(userId: number, text: string): Promise<void>;
  guestbookNotifications(): Promise<import("./types").GuestbookNotifications>;
  readGuestbookNotifications(): Promise<void>;
  // 로그인
  me(): Promise<Me | null>;
  listDemoUsers(): Promise<User[]>; // 시연용 로그인 사용자. live는 백엔드 DEV_LOGIN=true일 때만 (아니면 빈 배열)
  loginAs(userId: number): Promise<Me>; // 시연용 로그인 (live: 세션 쿠키)
  slackLoginUrl(team?: string | null): string; // live: 백엔드의 Slack OAuth 시작 주소. team이면 그 워크스페이스로
  slackInstallUrl(): string; // live: 워크스페이스에 봇 설치 (처음 설치한 사람이 그 회사 관리자)
  logout(): Promise<void>;

  // 이메일 로그인 (가입은 Slack으로만. 가입한 뒤 비밀번호를 정하면 쓸 수 있다)

  // 가입 정보·프로필
  departments(): Promise<Department[]>;
  createDepartment(name: string): Promise<Department>; // 관리자. 가입 전에도 된다 (새 회사의 첫 부서)
  renameDepartment(id: number, name: string): Promise<Department>; // 관리자
  saveSignup(details: SignupDetails): Promise<Me>; // 부서(필수)·직무·AI 분석 동의
  saveProfile(profile: Profile): Promise<Me>; // 캐릭터·땅·마을 이름

  // 회사 설정 (관리자)
  companySettings(): Promise<CompanySettings>;
  saveCompanySettings(input: { journalChannelId: string | null }): Promise<CompanySettings>;

  // 상위 목표 관리 (관리자). 이번 분기 것만
  adminCompanyGoals(): Promise<AdminCompanyGoal[]>;
  createCompanyGoal(input: CompanyGoalInput): Promise<AdminCompanyGoal>;
  updateCompanyGoal(id: number, input: CompanyGoalInput): Promise<AdminCompanyGoal>;
  deleteCompanyGoal(id: number): Promise<void>; // 하위 목표가 걸려 있으면 409

  // 마을·목표
  village(): Promise<Village>;
  goal(goalId: number): Promise<GoalDetail>;
  createGoal(input: CreateGoalInput): Promise<Goal>;
  updateGoal(goalId: number, input: UpdateGoalInput): Promise<Goal>; // 이번 분기 목표만. 일지가 연결된 동료는 못 뺌(409)
  deleteGoal(goalId: number): Promise<void>; // 만든 사람만(403). 일지는 남고 연결만 지움
  completeGoal(goalId: number): Promise<Goal>;
  companyGoals(): Promise<CompanyGoal[]>; // 관리자가 정한 이번 분기 상위 목표
  colleagues(): Promise<User[]>;
  album(quarterId: number): Promise<Album>;

  // 우체통
  pendingLinks(): Promise<PendingLink[]>;
  resolveLink(linkId: number, goalId: number | null): Promise<void>; // null = 목표 밖 업무
  /** PDF를 받아 파일로 저장한다. 실패하면 ApiError (화면에서 문장을 보여 준다) */
  downloadPdf(url: string, filename: string): Promise<void>;
  /** 소식: 도착한 리포트와 받은 꽃 (최근 것부터) */
  mailboxNews(): Promise<MailboxNews[]>;
  mailboxReportPdfUrl(id: number): string; // 처음 받으면 읽음이 된다
  readFlower(id: number): Promise<void>;
  readAllNews(): Promise<void>;

  // 도움: 막힌 일 도우미
  helpCards(): Promise<HelpCard[]>;
  createHelpCard(title: string, goalId: number | null): Promise<HelpCardDetail>; // 인사·첫 질문 포함
  helpCard(id: number): Promise<HelpCardDetail>;
  sendHelpMessage(id: number, text: string): Promise<HelpCardDetail>;
  findSolutions(id: number): Promise<HelpCardDetail>; // 동료 해결 경험(익명) 최대 3개
  chooseSolution(id: number, solutionId: number | null): Promise<HelpCardDetail>; // null = 맞는 게 없음
  editHelpReport(id: number, edit: HelpReportEdit): Promise<HelpCardDetail>; // 리포트 직접 수정
  deleteHelpCard(id: number): Promise<void>;

  // 회사 목표 현황
  companySummary(): Promise<CompanyGoalSummary[]>;
  companyGoalItems(): Promise<CompanyGoalItem[]>;

  // 시연 도구 (mock 전용)
  postDemoJournal(scenarioId: string): Promise<JournalResult>;
  resetDemo(): Promise<void>;
}

export class ApiError extends Error {
  /** code: 백엔드 인증 오류 종류 (invalid_credentials, invalid_token, email_domain ...) */
  constructor(public status: number, message: string, public code?: string) {
    super(message);
  }
}

/** FastAPI 오류 본문({detail, code})에서 보여 줄 문장을 꺼낸다. 422 검증 오류는 문장이 아니라 배열이다. */
async function errorOf(res: Response): Promise<ApiError> {
  const fallback = res.status === 401 ? "로그인이 필요해요" : res.status === 422 ? "입력한 값을 확인해 주세요" : "잠시 후 다시 시도해 주세요";
  try {
    const body = (await res.json()) as { detail?: unknown; code?: string };
    return new ApiError(res.status, typeof body.detail === "string" ? body.detail : fallback, body.code);
  } catch {
    return new ApiError(res.status, fallback);
  }
}

/** API 주소. 빈 문자열이면 웹과 같은 주소(리버스 프록시)로 부른다. 값이 없으면 로컬 개발 주소 */
const BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** snake_case JSON → camelCase */
function toCamel<T>(value: unknown): T {
  if (Array.isArray(value)) return value.map((v) => toCamel(v)) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([k, v]) => [
        k.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase()),
        toCamel(v),
      ]),
    ) as T;
  }
  return value as T;
}

function toSnake(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(toSnake);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([k, v]) => [
        k.replace(/[A-Z]/g, (c) => "_" + c.toLowerCase()),
        toSnake(v),
      ]),
    );
  }
  return value;
}

async function http<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    credentials: "include", // Slack 로그인 세션 쿠키
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    body: init?.json !== undefined ? JSON.stringify(toSnake(init.json)) : init?.body,
  });
  if (!res.ok) throw await errorOf(res);
  if (res.status === 204) return undefined as T;
  return toCamel<T>(await res.json());
}

/**
 * PDF 받기. 새 탭 링크로 열면 실패했을 때 JSON 오류가 그대로 보이고, AI 문장 생성으로 오래 걸리면
 * 아무 표시도 없다. fetch로 받아 화면이 '만드는 중'과 오류 문장을 보여 줄 수 있게 한다.
 */
export async function downloadPdf(url: string, filename: string): Promise<void> {
  const res = await fetch(url, { credentials: "include" });
  if (!res.ok) throw await errorOf(res);
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? filename;
  const href = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}

export const liveApi: RingtopiaApi = {
  visit: (id) => http(`/api/visits/${id}`),
  guestbook: (id) => http(`/api/visits/${id}/guestbook`),
  signGuestbook: (id, text) => http(`/api/visits/${id}/guestbook`, {method: "POST", json: {text}}),
  guestbookNotifications: () => http("/api/visits/guestbook-notifications"),
  readGuestbookNotifications: () => http("/api/visits/guestbook-notifications/read", {method: "POST"}),
  me: () => http<Me>("/api/me").catch((e) => (e instanceof ApiError && e.status === 401 ? null : Promise.reject(e))),
  listDemoUsers: () =>
    http<User[]>("/auth/dev-users").catch((e) => (e instanceof ApiError && e.status === 404 ? [] : Promise.reject(e))),
  loginAs: (userId) => http<Me>("/auth/dev-login", { method: "POST", json: { userId } }),
  slackLoginUrl: (team) => `${BASE}/auth/slack/login${team ? `?team=${encodeURIComponent(team)}` : ""}`,
  slackInstallUrl: () => `${BASE}/slack/install`,
  logout: () => http<void>("/auth/logout", { method: "POST" }),

  departments: () => http<Department[]>("/departments"),
  createDepartment: (name) => http<Department>("/departments", { method: "POST", json: { name } }),
  renameDepartment: (id, name) => http<Department>(`/departments/${id}`, { method: "PATCH", json: { name } }),
  saveSignup: (details) => http<Me>("/api/me/signup", { method: "PUT", json: details }),
  saveProfile: (profile) => http<Me>("/api/me/profile", { method: "PUT", json: profile }),

  companySettings: () => http<CompanySettings>("/api/admin/company"),
  saveCompanySettings: (input) => http<CompanySettings>("/api/admin/company", { method: "PUT", json: input }),

  adminCompanyGoals: () => http<AdminCompanyGoal[]>("/api/admin/company-goals"),
  createCompanyGoal: (input) => http<AdminCompanyGoal>("/api/admin/company-goals", { method: "POST", json: input }),
  updateCompanyGoal: (id, input) =>
    http<AdminCompanyGoal>(`/api/admin/company-goals/${id}`, { method: "PATCH", json: input }),
  deleteCompanyGoal: (id) => http<void>(`/api/admin/company-goals/${id}`, { method: "DELETE" }),

  village: () => http<Village>("/api/village"),
  goal: (id) => http<GoalDetail>(`/api/goals/${id}`),
  createGoal: (input) => http<Goal>("/api/goals", { method: "POST", json: input }),
  updateGoal: (id, input) => http<Goal>(`/api/goals/${id}`, { method: "PATCH", json: input }),
  deleteGoal: (id) => http<void>(`/api/goals/${id}`, { method: "DELETE" }),
  completeGoal: (id) => http<Goal>(`/api/goals/${id}/complete`, { method: "POST" }),
  companyGoals: () => http<CompanyGoal[]>("/api/company-goals?quarter=current"),
  colleagues: () => http<User[]>("/api/users"),
  neighbors: () => http<User[]>("/api/visits"),
  album: (quarterId) => http<Album>(`/api/quarters/${quarterId}/album`),

  pendingLinks: () => http<PendingLink[]>("/api/mailbox/pending-links"),
  resolveLink: (linkId, goalId) =>
    http<void>(`/api/goal-links/${linkId}/resolve`, { method: "POST", json: { goalId } }),
  helpCards: () => http<HelpCard[]>("/api/help-cards"),
  createHelpCard: (title, goalId) => http<HelpCardDetail>("/api/help-cards", { method: "POST", json: { title, goalId } }),
  helpCard: (id) => http<HelpCardDetail>(`/api/help-cards/${id}`),
  sendHelpMessage: (id, text) => http<HelpCardDetail>(`/api/help-cards/${id}/messages`, { method: "POST", json: { text } }),
  findSolutions: (id) => http<HelpCardDetail>(`/api/help-cards/${id}/solutions`, { method: "POST" }),
  chooseSolution: (id, solutionId) =>
    http<HelpCardDetail>(`/api/help-cards/${id}/choose`, { method: "POST", json: { solutionId } }),
  editHelpReport: (id, edit) => http<HelpCardDetail>(`/api/help-cards/${id}/report`, { method: "PATCH", json: edit }),
  deleteHelpCard: (id) => http<void>(`/api/help-cards/${id}`, { method: "DELETE" }),
  downloadPdf: (url, filename) => downloadPdf(url, filename),
  mailboxNews: () => http<MailboxNews[]>("/api/mailbox/news"),
  mailboxReportPdfUrl: (id) => `${BASE}/api/mailbox/reports/${id}/pdf`,
  readFlower: (id) => http<void>(`/api/mailbox/flowers/${id}/read`, { method: "POST" }),
  readAllNews: () => http<void>("/api/mailbox/news/read-all", { method: "POST" }),

  companySummary: () => http<CompanyGoalSummary[]>("/api/company-goals/summary?quarter=current"),
  companyGoalItems: () => http<CompanyGoalItem[]>("/api/company-goals/items?quarter=current"),

  postDemoJournal: async () => {
    throw new ApiError(400, "live 모드에서는 Slack 채널에 직접 일지를 올려요");
  },
  resetDemo: async () => {},
};
