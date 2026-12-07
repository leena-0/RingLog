import type {
  Album,
  CompanyGoal,
  CompanyGoalSummary,
  CreateGoalInput,
  Goal,
  GoalDetail,
  HelpCard,
  HelpCardDetail,
  JournalResult,
  PendingLink,
  User,
  Profile,
  Village,
  WeeklyReport,
} from "./types";

/**
 * 화면이 쓰는 API 전체. live(FastAPI)와 mock(브라우저 시드 데이터)이 같은 모양을 구현한다.
 * 화면 코드는 어느 쪽인지 모른다.
 */
export interface RingLogApi {
  // 로그인
  me(): Promise<User | null>;
  listDemoUsers(): Promise<User[]>; // 시연용 로그인 사용자. live는 백엔드 DEV_LOGIN=true일 때만 (아니면 빈 배열)
  loginAs(userId: number): Promise<User>; // 시연용 로그인 (live: 세션 쿠키)
  slackLoginUrl(): string; // live: 백엔드의 Slack OAuth 시작 주소
  logout(): Promise<void>;
  saveProfile(profile: Profile): Promise<User>; // 캐릭터·땅·마을 이름

  // 마을·목표
  village(): Promise<Village>;
  goal(goalId: number): Promise<GoalDetail>;
  createGoal(input: CreateGoalInput): Promise<Goal>;
  completeGoal(goalId: number): Promise<Goal>;
  companyGoals(): Promise<CompanyGoal[]>; // 레몬베이스에서 동기화된 이번 분기 회사 목표
  colleagues(): Promise<User[]>;
  album(quarterId: number): Promise<Album>;

  // 우체통
  pendingLinks(): Promise<PendingLink[]>;
  resolveLink(linkId: number, goalId: number | null): Promise<void>; // null = 목표 밖 업무
  weeklyReport(): Promise<WeeklyReport>;
  evidencePdfUrl(quarterId: number): string;

  // 도움: 막힌 일 도우미
  helpCards(): Promise<HelpCard[]>;
  createHelpCard(title: string, goalId: number | null): Promise<HelpCardDetail>; // 인사·첫 질문 포함
  helpCard(id: number): Promise<HelpCardDetail>;
  sendHelpMessage(id: number, text: string): Promise<HelpCardDetail>;
  findSolutions(id: number): Promise<HelpCardDetail>; // 동료 해결 경험(익명) 최대 3개
  chooseSolution(id: number, solutionId: number | null): Promise<HelpCardDetail>; // null = 맞는 게 없음
  deleteHelpCard(id: number): Promise<void>;

  // 회사 목표 현황
  companySummary(): Promise<CompanyGoalSummary[]>;

  // 시연 도구 (mock 전용)
  postDemoJournal(scenarioId: string): Promise<JournalResult>;
  resetDemo(): Promise<void>;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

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
  if (res.status === 401) throw new ApiError(401, "로그인이 필요해요");
  if (!res.ok) throw new ApiError(res.status, await res.text());
  if (res.status === 204) return undefined as T;
  return toCamel<T>(await res.json());
}

export const liveApi: RingLogApi = {
  me: () => http<User>("/api/me").catch((e) => (e instanceof ApiError && e.status === 401 ? null : Promise.reject(e))),
  listDemoUsers: () =>
    http<User[]>("/auth/dev-users").catch((e) => (e instanceof ApiError && e.status === 404 ? [] : Promise.reject(e))),
  loginAs: (userId) => http<User>("/auth/dev-login", { method: "POST", json: { userId } }),
  slackLoginUrl: () => `${BASE}/auth/slack/login`,
  logout: () => http<void>("/auth/logout", { method: "POST" }),
  saveProfile: (profile) => http<User>("/api/me/profile", { method: "PUT", json: profile }),

  village: () => http<Village>("/api/village"),
  goal: (id) => http<GoalDetail>(`/api/goals/${id}`),
  createGoal: (input) => http<Goal>("/api/goals", { method: "POST", json: input }),
  completeGoal: (id) => http<Goal>(`/api/goals/${id}/complete`, { method: "POST" }),
  companyGoals: () => http<CompanyGoal[]>("/api/company-goals?quarter=current"),
  colleagues: () => http<User[]>("/api/users"),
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
  deleteHelpCard: (id) => http<void>(`/api/help-cards/${id}`, { method: "DELETE" }),
  weeklyReport: () => http<WeeklyReport>("/api/reports/weekly?week=last"),
  evidencePdfUrl: (quarterId) => `${BASE}/api/reports/evidence.pdf?quarter_id=${quarterId}`,

  companySummary: () => http<CompanyGoalSummary[]>("/api/company-goals/summary?quarter=current"),

  postDemoJournal: async () => {
    throw new ApiError(400, "live 모드에서는 Slack 채널에 직접 일지를 올려요");
  },
  resetDemo: async () => {},
};
