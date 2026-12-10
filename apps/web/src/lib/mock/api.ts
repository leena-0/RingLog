import type { RingtopiaApi } from "../api/client";
import { ApiError } from "../api/client";
import type {
  AdminCompanyGoal,
  CompanyGoal,
  Department,
  Goal,
  GoalDetail,
  ISODate,
  JournalResult,
  Me,
  MailboxNews,
  MyLink,
  ParsedItem,
  PendingLink,
  User,
  Village,
} from "../api/types";
import { DAYS_PER_FLOOR, floorsOf, isCraneActive, nextFloorIn, stageOf } from "../rules";
import { chooseSolution, findSolutions, replyCard, startCard, toCard, toDetail } from "./helpAgent";
import { SCENARIOS } from "./scenarios";
import { createSeed, type MockGoal, type MockLink, type MockStore } from "./seed";

/**
 * 백엔드 없이 도는 가짜 API. 상태는 브라우저 localStorage에 저장한다.
 * 규칙(작업일 = 확정된 '수행' 항목이 있는 날짜 수)은 백엔드와 같게 계산한다.
 */
const STORE_KEY = "ringlog-mock-v3"; // v3: 도움 = 막힌 일 도우미(카드·해결 경험)
const USER_KEY = "ringlog-mock-user";

let memory: MockStore | null = null;

function load(): MockStore {
  if (memory) return memory;
  if (typeof window !== "undefined") {
    try {
      const raw = window.localStorage.getItem(STORE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as MockStore;
        if (parsed.version === 1) return (memory = parsed);
      }
    } catch {
      /* 저장소를 못 쓰면 메모리로만 */
    }
  }
  return (memory = createSeed());
}

function save(store: MockStore) {
  memory = store;
  try {
    window.localStorage.setItem(STORE_KEY, JSON.stringify(store));
  } catch {
    /* 무시 */
  }
}

function currentUserId(): number | null {
  try {
    const v = window.localStorage.getItem(USER_KEY);
    return v ? Number(v) : null;
  } catch {
    return null;
  }
}

function requireUser(store: MockStore): User {
  const id = currentUserId();
  const user = store.users.find((u) => u.id === id);
  if (!user) throw new ApiError(401, "로그인이 필요해요");
  return user;
}

/** 시연 사용자는 모두 가입을 마친 상태다. (seed.ts의 사용자 → GET /api/me 모양) */
const MOCK_DEPARTMENTS: Department[] = [
  { id: 1, name: "사업부", code: "biz", parentId: null },
  { id: 2, name: "R&D", code: "rnd", parentId: null },
  { id: 3, name: "경영관리", code: "mgmt", parentId: null },
];

/** 시연에서 상위 목표 관리 화면을 볼 수 있는 관리자 (이나영) */
const ADMIN_ID = 1;

function requireAdmin(store: MockStore): User {
  const me = requireUser(store);
  if (me.id !== ADMIN_ID) throw new ApiError(403, "관리자만 할 수 있어요");
  return me;
}

function adminGoal(store: MockStore, c: CompanyGoal): AdminCompanyGoal {
  return { ...c, goalCount: store.goals.filter((g) => g.companyGoalId === c.id).length };
}

/** 관리자가 고칠 수 있는 이번 분기 상위 목표 */
function myCompanyGoal(store: MockStore, id: number): CompanyGoal {
  const c = store.companyGoals.find((x) => x.id === id && x.quarterId === currentQuarter(store).id);
  if (!c) throw new ApiError(404, "상위 목표를 찾을 수 없어요");
  return c;
}

function checkCompanyGoal(store: MockStore, title: string, selfId?: number): string {
  const t = title.split(/\s+/).filter(Boolean).join(" ");
  if (t.length < 2) throw new ApiError(422, "상위 목표 이름을 두 글자 이상 적어 주세요");
  const q = currentQuarter(store).id;
  if (store.companyGoals.some((c) => c.quarterId === q && c.id !== selfId && c.title.toLowerCase() === t.toLowerCase()))
    throw new ApiError(409, "이번 분기에 같은 이름의 상위 목표가 있어요");
  return t;
}

function toMe(store: MockStore, user: User): Me {
  return {
    ...user,
    company: { id: 1, name: "10M_Heroes" },
    email: null,
    role: user.id === ADMIN_ID ? "admin" : "member",
    departmentId: store.accounts?.[user.id]?.departmentId ?? (user.id === 3 ? 2 : 3),
    jobTitle: store.accounts?.[user.id]?.jobTitle ?? null,
    avatarUrl: null,
    signedUp: true,
    journalCount: new Set(store.links.filter((l) => l.userId === user.id).map((l) => l.journalId)).size,
  };
}

const MOCK_ONLY_DEMO = "시연 모드에서는 이메일 로그인을 쓸 수 없어요. 시연용 사용자를 골라 주세요.";

/** ms: 막힌 일 도우미는 AI가 생각하는 시간을 흉내 내려고 조금 길게 기다린다 */
const delay = <T,>(v: T, ms = 120) => new Promise<T>((r) => setTimeout(() => r(v), ms));

function myCard(store: MockStore, id: number) {
  const me = requireUser(store);
  const card = store.helpCards.find((c) => c.id === id && c.userId === me.id);
  if (!card) throw new ApiError(404, "카드를 찾을 수 없어요");
  return card;
}

/** 작업일 = 확정된 수행 항목이 있는 '서로 다른 날짜' 수 */
function workDatesOf(store: MockStore, goalId: number, userId: number): ISODate[] {
  const dates = new Set(
    store.links
      .filter((l) => l.goalId === goalId && l.userId === userId && l.status === "confirmed" && l.type === "done")
      .map((l) => l.date),
  );
  return [...dates].sort();
}

function computeGoal(store: MockStore, g: MockGoal): Goal {
  const members = g.memberIds.map((uid) => {
    const user = store.users.find((u) => u.id === uid)!;
    const workDays = g.staticWorkDays?.[uid] ?? workDatesOf(store, g.id, uid).length;
    return { userId: uid, name: user.name, workDays, personId: user.profile?.personId ?? null, characterId: user.profile?.characterId ?? null, outfitId: user.profile?.outfitId ?? null };
  });
  const workDays = members.reduce((s, m) => s + m.workDays, 0);
  const allDates = g.memberIds.flatMap((uid) => workDatesOf(store, g.id, uid)).sort();
  const lastWorkDate = g.staticLastWorkDate ?? allDates.at(-1) ?? null;
  const cg = store.companyGoals.find((c) => c.id === g.companyGoalId)!;
  return {
    id: g.id,
    quarterId: g.quarterId,
    companyGoalId: g.companyGoalId,
    companyGoalTitle: cg.title,
    title: g.title,
    doneCriteria: g.doneCriteria,
    createdById: g.createdById ?? g.memberIds[0],
    isShared: g.memberIds.length > 1,
    members,
    workDays,
    floors: floorsOf(workDays),
    nextFloorIn: nextFloorIn(workDays),
    lastWorkDate,
    craneActive: !g.completedAt && isCraneActive(lastWorkDate, store.today),
    stage: stageOf(workDays, !!g.completedAt),
    completedAt: g.completedAt,
  };
}

const toMyLink = (l: MockLink): MyLink => ({
  linkId: l.id,
  itemId: l.itemId,
  date: l.date,
  text: l.text,
  parentText: l.parentText,
  confidence: l.confidence,
  status: l.status,
  slackPermalink: null,
});

function mondayOf(date: ISODate): ISODate {
  const d = new Date(date + "T00:00:00Z");
  const diff = (d.getUTCDay() + 6) % 7;
  return new Date(d.getTime() - diff * 86_400_000).toISOString().slice(0, 10);
}
const addDays = (date: ISODate, n: number) =>
  new Date(Date.parse(date + "T00:00:00Z") + n * 86_400_000).toISOString().slice(0, 10);

const currentQuarter = (s: MockStore) => s.quarters.find((q) => q.isCurrent)!;
/** 올해 지난 분기 (최대 3개). 지난해 분기는 나이테에서 빠지고 기록만 남는다 */
const yearPastQuarters = (s: MockStore) => {
  const q = currentQuarter(s);
  return s.quarters.filter((x) => !x.isCurrent && x.startDate.slice(0, 4) === q.startDate.slice(0, 4) && x.endDate < q.startDate)
    .sort((a, b) => a.startDate.localeCompare(b.startDate));
};

/**
 * 우체통 소식 (백엔드 services/notifications.py와 같은 문장).
 * mock에는 정기 작업이 없어서, 지난주 주간 리포트(월요일 9시 도착)와 지난 분기 평가 근거 패키지를 만들어 둔다.
 */
function newsOf(store: MockStore, userId: number): MailboxNews[] {
  const q = currentQuarter(store);
  const prev = yearPastQuarters(store).at(-1);
  const read = new Set(store.newsRead ?? []);
  const isRead = (key: string, created: string) => read.has(key) || created < q.startDate;
  const weekStart = addDays(mondayOf(store.today), -7);
  const reports: Omit<MailboxNews, "read">[] = [
    { key: "report:9001", kind: "weekly", title: "주간 리포트가 도착했어요", body: `주간 리포트 ${weekStart.replaceAll("-", ".")} ~ ${addDays(weekStart, 6).slice(5).replace("-", ".")}`,
      createdAt: `${mondayOf(store.today)}T09:00:00`, reportId: 9001, flowerId: null, periodStart: weekStart, periodEnd: addDays(weekStart, 6) },
  ];
  if (prev) reports.push(
    { key: "report:9002", kind: "quarter", title: "분기 평가 근거 패키지가 도착했어요", body: `평가 근거 패키지 ${prev.startDate.slice(0, 4)}년 ${Math.floor(+prev.startDate.slice(5, 7) / 3) + 1}분기`,
      createdAt: `${addDays(prev.endDate, 1)}T09:00:00`, reportId: 9002, flowerId: null, periodStart: prev.startDate, periodEnd: prev.endDate },
  );
  const flowers = store.flowers.filter((f) => f.ownerId === userId).map((f): Omit<MailboxNews, "read"> => ({
    key: `flower:${f.id}`, kind: "flower", title: "정원에 꽃이 피었어요", body: `내 해결 경험이 동료의 막힌 일 '${f.topic}'에 도움이 됐어요`,
    createdAt: `${f.date}T12:00:00`, reportId: null, flowerId: f.id, periodStart: null, periodEnd: null,
  }));
  return [...reports, ...flowers]
    .map((n) => ({ ...n, read: isRead(n.key, n.createdAt) }))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export const mockApi: RingtopiaApi = {
  async visit(userId) {
    const store = load(); const me = requireUser(store);
    const owner = store.users.find(u => u.id === userId);
    if (!owner) throw new ApiError(404, "없는 마을이에요");
    const q = currentQuarter(store);
    const goals = store.goals.filter(g => g.quarterId === q.id && g.memberIds.includes(me.id) && g.memberIds.includes(userId)).map(g => {
      const goal = computeGoal(store, g);
      return {...goal, doneCriteria: "", companyGoalTitle: "", members: [], workDays: 0, lastWorkDate: null};
    });
    const rings = yearPastQuarters(store).map(x => ({quarterId: x.id, label: x.label, goalCount: 0, completedCount: 0}));
    return delay({owner, village: {quarter: q, today: store.today, goals, rings, flowers: [], mailboxCount: 0}});
  },
  async guestbook(userId) {
    requireUser(load());
    return delay(JSON.parse(localStorage.getItem(`ringlog-guestbook-${userId}`) || "[]") as import("../api/types").GuestbookEntry[]);
  },
  async signGuestbook(userId, text) {
    const store = load(); const me = requireUser(store);
    if (!store.users.some(u => u.id === userId)) throw new ApiError(404, "없는 마을이에요");
    if (!text.trim() || text.trim().length > 500) throw new ApiError(400, "1~500자로 작성해 주세요");
    const entries = JSON.parse(localStorage.getItem(`ringlog-guestbook-${userId}`) || "[]");
    entries.unshift({id: crypto.randomUUID(), authorName: me.name, text: text.trim(), createdAt: new Date().toISOString()});
    localStorage.setItem(`ringlog-guestbook-${userId}`, JSON.stringify(entries.slice(0, 100)));
  },
  async guestbookNotifications() {
    const store = load(); const me = requireUser(store);
    const entries = JSON.parse(localStorage.getItem(`ringlog-guestbook-${me.id}`) || "[]") as import("../api/types").GuestbookEntry[];
    const lastReadId = localStorage.getItem(`ringtopia-guestbook-read-${me.id}`);
    const readIndex = lastReadId ? entries.findIndex((entry) => entry.id === lastReadId) : -1;
    const unread = readIndex < 0 ? entries : entries.slice(0, readIndex);
    return delay({unreadCount: unread.length, latestAuthorName: unread[0]?.authorName ?? null});
  },
  async readGuestbookNotifications() {
    const store = load(); const me = requireUser(store);
    const entries = JSON.parse(localStorage.getItem(`ringlog-guestbook-${me.id}`) || "[]") as import("../api/types").GuestbookEntry[];
    if (entries[0]) localStorage.setItem(`ringtopia-guestbook-read-${me.id}`, entries[0].id);
    return delay(undefined);
  },
  async me() {
    const store = load();
    const id = currentUserId();
    const user = store.users.find((u) => u.id === id);
    return delay(user ? toMe(store, user) : null);
  },
  async listDemoUsers() {
    return delay(load().users);
  },
  async loginAs(userId) {
    window.localStorage.setItem(USER_KEY, String(userId));
    const store = load();
    return delay(toMe(store, store.users.find((u) => u.id === userId)!));
  },
  slackLoginUrl: () => "/login",
  slackInstallUrl: () => "/login",
  async companySettings() {
    throw new ApiError(400, MOCK_ONLY_DEMO);
  },
  async saveCompanySettings() {
    throw new ApiError(400, MOCK_ONLY_DEMO);
  },
  async saveProfile(profile) {
    const store = load();
    const me = requireUser(store);
    const user = store.users.find((u) => u.id === me.id)!;
    user.profile = { ...profile, villageName: profile.villageName.trim() || `${user.name}의 마을` };
    save(store);
    return delay(toMe(store, user));
  },
  async departments() {
    return delay(MOCK_DEPARTMENTS);
  },
  async createDepartment(name) {
    requireAdmin(load());
    const d = { id: Math.max(...MOCK_DEPARTMENTS.map((x) => x.id)) + 1, name: name.trim(), code: `dept-${Date.now()}`, parentId: null };
    MOCK_DEPARTMENTS.push(d);
    return delay(d);
  },
  async renameDepartment(id, name) {
    requireAdmin(load());
    const d = MOCK_DEPARTMENTS.find((x) => x.id === id);
    if (!d) throw new ApiError(404, "부서를 찾을 수 없어요");
    d.name = name.trim();
    return delay(d);
  },
  async saveSignup(details) {
    const store = load();
    const me = requireUser(store);
    store.accounts = { ...store.accounts, [me.id]: { departmentId: details.departmentId, jobTitle: details.jobTitle } };
    save(store);
    return delay(toMe(store, me));
  },
  async logout() {
    window.localStorage.removeItem(USER_KEY);
  },

  async village(): Promise<Village> {
    const store = load();
    const me = requireUser(store);
    const q = currentQuarter(store);
    const mine = store.goals.filter((g) => g.memberIds.includes(me.id));
    const rings = yearPastQuarters(store)
      .map((x) => {
        const goals = mine.filter((g) => g.quarterId === x.id);
        return { quarterId: x.id, label: x.label, goalCount: goals.length, completedCount: goals.filter((g) => g.completedAt).length };
      });
    const pending = store.links.filter((l) => l.userId === me.id && l.status === "pending").length;
    const unread = newsOf(store, me.id).filter((n) => !n.read).length;
    return delay({
      quarter: q,
      today: store.today,
      goals: mine.filter((g) => g.quarterId === q.id).map((g) => computeGoal(store, g)),
      rings,
      flowers: store.flowers
        .filter((f) => f.ownerId === me.id && f.date >= q.startDate)
        .map(({ id, date, topic, problem, solution }) => ({ id, date, topic, problem, solution })),
      mailboxCount: pending + unread,
    });
  },

  async goal(goalId): Promise<GoalDetail> {
    const store = load();
    const me = requireUser(store);
    const g = store.goals.find((x) => x.id === goalId);
    if (!g || !g.memberIds.includes(me.id)) throw new ApiError(404, "내 목표가 아니에요");
    // 공동 목표여도 근거는 '본인' 일지만
    const myLinks = store.links
      .filter((l) => l.goalId === goalId && l.userId === me.id && l.status === "confirmed")
      .sort((a, b) => b.date.localeCompare(a.date))
      .map(toMyLink);
    // 층 완성일: 참여자 작업일을 날짜순으로 쌓아 5·10·15번째가 놓인 날 (백엔드 floor_completions와 같다)
    const allDates = g.memberIds.flatMap((uid) => workDatesOf(store, g.id, uid)).sort();
    const floorCompletedOn = allDates.flatMap((date, i) =>
      (i + 1) % DAYS_PER_FLOOR === 0 ? [{ floor: (i + 1) / DAYS_PER_FLOOR, date }] : []);
    const editable = g.quarterId === currentQuarter(store).id;
    return delay({ ...computeGoal(store, g), myLinks, floorCompletedOn, editable });
  },

  async createGoal(input) {
    const store = load();
    const me = requireUser(store);
    const g: MockGoal = {
      id: store.nextId++,
      quarterId: currentQuarter(store).id,
      companyGoalId: input.companyGoalId,
      title: input.title.trim(),
      doneCriteria: input.doneCriteria.trim(),
      memberIds: [me.id, ...input.memberIds.filter((id) => id !== me.id)],
      createdById: me.id,
      completedAt: null,
    };
    store.goals.push(g);
    save(store);
    return delay(computeGoal(store, g));
  },

  async updateGoal(goalId, input) {
    const store = load();
    const me = requireUser(store);
    const g = store.goals.find((x) => x.id === goalId);
    if (!g || !g.memberIds.includes(me.id)) throw new ApiError(404, "내 목표가 아니에요");
    if (g.quarterId !== currentQuarter(store).id) throw new ApiError(409, "지난 분기 목표는 고치거나 지울 수 없어요");
    if (input.companyGoalId !== undefined) g.companyGoalId = input.companyGoalId;
    if (input.title !== undefined) g.title = input.title.trim().split(/\s+/).join(" ");
    if (input.doneCriteria !== undefined) g.doneCriteria = input.doneCriteria.trim();
    if (input.memberIds !== undefined) {
      const wanted = [me.id, ...input.memberIds.filter((id) => id !== me.id)];
      const removed = g.memberIds.filter((id) => !wanted.includes(id));
      if (removed.some((uid) => store.links.some((l) => l.goalId === g.id && l.userId === uid && l.status !== "rejected")))
        throw new ApiError(409, "이 목표에 일지가 연결된 동료는 뺄 수 없어요");
      g.memberIds = [...g.memberIds.filter((id) => wanted.includes(id)), ...wanted.filter((id) => !g.memberIds.includes(id))];
    }
    save(store);
    return delay(computeGoal(store, g));
  },

  async deleteGoal(goalId) {
    const store = load();
    const me = requireUser(store);
    const g = store.goals.find((x) => x.id === goalId);
    if (!g || !g.memberIds.includes(me.id)) throw new ApiError(404, "내 목표가 아니에요");
    if (g.quarterId !== currentQuarter(store).id) throw new ApiError(409, "지난 분기 목표는 고치거나 지울 수 없어요");
    if ((g.createdById ?? g.memberIds[0]) !== me.id) throw new ApiError(403, "목표를 만든 사람만 지울 수 있어요");
    store.goals = store.goals.filter((x) => x.id !== goalId);
    store.links = store.links.filter((l) => l.goalId !== goalId);
    save(store);
    return delay(undefined);
  },

  async completeGoal(goalId) {
    const store = load();
    requireUser(store);
    const g = store.goals.find((x) => x.id === goalId)!;
    g.completedAt = store.today;
    save(store);
    return delay(computeGoal(store, g));
  },

  async adminCompanyGoals() {
    const store = load();
    requireAdmin(store);
    const q = currentQuarter(store).id;
    return delay(store.companyGoals.filter((c) => c.quarterId === q).map((c) => adminGoal(store, c)));
  },
  async createCompanyGoal(input) {
    const store = load();
    requireAdmin(store);
    const c: CompanyGoal = {
      id: store.nextId++,
      quarterId: currentQuarter(store).id,
      title: checkCompanyGoal(store, input.title),
      kpi: input.kpi?.trim() || null,
      source: "manual",
    };
    store.companyGoals.push(c);
    save(store);
    return delay(adminGoal(store, c));
  },
  async updateCompanyGoal(id, input) {
    const store = load();
    requireAdmin(store);
    const c = myCompanyGoal(store, id);
    c.title = checkCompanyGoal(store, input.title, id);
    c.kpi = input.kpi?.trim() || null;
    save(store);
    return delay(adminGoal(store, c));
  },
  async deleteCompanyGoal(id) {
    const store = load();
    requireAdmin(store);
    const c = myCompanyGoal(store, id);
    if (adminGoal(store, c).goalCount > 0)
      throw new ApiError(409, "이 상위 목표를 고른 목표가 있어 지울 수 없어요. 이름을 고쳐 주세요");
    store.companyGoals = store.companyGoals.filter((x) => x.id !== id);
    save(store);
    return delay(undefined);
  },

  async companyGoals() {
    const store = load();
    return delay(store.companyGoals.filter((c) => c.quarterId === currentQuarter(store).id));
  },

  async colleagues() {
    const store = load();
    const me = requireUser(store);
    return delay(store.users.filter((u) => u.id !== me.id));
  },

  async neighbors() {
    const store = load();
    const me = requireUser(store);
    return delay(store.users.filter((u) => u.id !== me.id));
  },

  async album(quarterId) {
    const store = load();
    const me = requireUser(store);
    const quarter = store.quarters.find((q) => q.id === quarterId);
    if (!quarter) throw new ApiError(404, "없는 분기예요");
    return delay({
      quarter,
      goals: store.goals.filter((g) => g.quarterId === quarterId && g.memberIds.includes(me.id)).map((g) => computeGoal(store, g)),
      flowers: store.flowers
        .filter((f) => f.ownerId === me.id && f.date >= quarter.startDate && f.date <= quarter.endDate)
        .map(({ id, date, topic, problem, solution }) => ({ id, date, topic, problem, solution })),
    });
  },

  async pendingLinks(): Promise<PendingLink[]> {
    const store = load();
    const me = requireUser(store);
    return delay(
      store.links
        .filter((l) => l.userId === me.id && l.status === "pending")
        .map((l) => ({
          linkId: l.id,
          itemId: l.itemId,
          date: l.date,
          text: l.text,
          parentText: l.parentText,
          slackPermalink: null,
          candidates: (l.candidates ?? []).map((c) => ({
            goalId: c.goalId,
            confidence: c.confidence,
            title: store.goals.find((g) => g.id === c.goalId)?.title ?? "",
          })),
        })),
    );
  },

  async resolveLink(linkId, goalId) {
    const store = load();
    const link = store.links.find((l) => l.id === linkId)!;
    link.goalId = goalId;
    link.status = "confirmed";
    link.confidence = 1; // 사람이 확정 → 이후 비슷한 일지 분류 예시로 쓰임 (백엔드)
    save(store);
    await delay(null);
  },

  async downloadPdf() {
    throw new ApiError(400, "시연 모드에서는 PDF를 만들지 않아요");
  },
  async mailboxNews() {
    const store = load();
    return delay(newsOf(store, requireUser(store).id));
  },
  mailboxReportPdfUrl: () => "#",
  async readFlower(id) {
    const store = load();
    store.newsRead = [...new Set([...(store.newsRead ?? []), `flower:${id}`])];
    save(store);
    await delay(null);
  },
  async readAllNews() {
    const store = load();
    const me = requireUser(store);
    store.newsRead = [...new Set([...(store.newsRead ?? []), ...newsOf(store, me.id).map((n) => n.key)])];
    save(store);
    await delay(null);
  },

  async companySummary() {
    const store = load();
    requireUser(store);
    const q = currentQuarter(store);
    return delay(
      store.companyGoals
        .filter((c) => c.quarterId === q.id)
        .map((c) => {
          const goals = store.goals.filter((g) => g.companyGoalId === c.id).map((g) => computeGoal(store, g));
          return {
            companyGoal: c,
            goalCount: goals.length,
            completedCount: goals.filter((g) => g.stage === "completed").length,
            workDaysTotal: goals.reduce((s, g) => s + g.workDays, 0),
          };
        }),
    );
  },

  async companyGoalItems() {
    const store = load();
    const me = requireUser(store);
    const q = currentQuarter(store);
    return delay(store.goals.filter((g) => g.quarterId === q.id).map((g) => {
      const view = computeGoal(store, g);
      const owners = g.memberIds.map((id) => store.users.find((u) => u.id === id)!).filter(Boolean);
      const departmentIds = [...new Set(owners.map((u) => toMe(store, u).departmentId).filter((id): id is number => id !== null))].sort((a, b) => a - b);
      const departmentNames = departmentIds.map((id) => MOCK_DEPARTMENTS.find((d) => d.id === id)?.name).filter((name): name is string => Boolean(name)).sort();
      return { id: g.id, companyGoalId: g.companyGoalId, title: g.title, ownerNames: owners.map((u) => u.name), ownerOutfitIds: owners.map((u) => u.profile?.outfitId ?? null), ownerPersonIds: owners.map((u) => u.profile?.personId ?? null), ownerCharacterIds: owners.map((u) => u.profile?.characterId ?? null), departmentIds, departmentNames, workDays: view.workDays, floors: view.floors, stage: view.stage, isMine: g.memberIds.includes(me.id) };
    }));
  },

  async postDemoJournal(scenarioId): Promise<JournalResult> {
    const store = load();
    const sc = SCENARIOS.find((s) => s.id === scenarioId)!;
    const user = store.users.find((u) => u.id === sc.userId)!;
    const already = store.journals.find((j) => j.journalId === store.postedScenarios[scenarioId]);
    if (already) {
      return delay({ ...already, notes: ["이미 올린 일지예요. 같은 메시지는 두 번 수집하지 않아요.", ...already.notes.filter((n) => !n.startsWith("이미"))] });
    }
    const journalId = store.nextId++;
    const goalTitle = (id?: number) => store.goals.find((g) => g.id === id)?.title ?? null;
    const before = new Map(store.goals.map((g) => [g.id, computeGoal(store, g)]));
    const items: ParsedItem[] = [];
    for (const it of sc.items) {
      if (it.type === "resolution" && it.problemText) {
        // [문제]·[해결] 쌍 → 해결 경험. 막힌 일 도우미가 이름 없이 참고한다
        store.resolutions.push({ id: store.nextId++, userId: sc.userId, date: sc.date, problem: it.problemText, solution: it.text, shared: true });
      }
      if (it.type !== "done") {
        items.push({ text: it.text, parentText: it.parentText, type: it.type, goalTitle: null, confidence: null, status: "not_linked" });
        continue;
      }
      const base = { id: store.nextId++, itemId: store.nextId++, journalId, userId: sc.userId, date: sc.date, text: it.text, parentText: it.parentText, type: "done" as const, confidence: it.confidence ?? 0 };
      if (it.outcome === "out_of_goal") {
        store.links.push({ ...base, goalId: null, status: "confirmed" });
        items.push({ text: it.text, parentText: it.parentText, type: "done", goalTitle: null, confidence: it.confidence ?? null, status: "out_of_goal" });
      } else {
        const status = it.outcome === "pending" ? "pending" : "confirmed";
        store.links.push({ ...base, goalId: it.goalId ?? null, status, candidates: it.candidates });
        items.push({ text: it.text, parentText: it.parentText, type: "done", goalTitle: goalTitle(it.goalId), confidence: it.confidence ?? null, status });
      }
    }
    if (sc.date > store.today) store.today = sc.date;
    const notes: string[] = [];
    for (const g of store.goals) {
      const b = before.get(g.id)!;
      const a = computeGoal(store, g);
      if (a.workDays !== b.workDays) notes.push(`${g.title}: 작업일 ${b.workDays}일 → ${a.workDays}일${a.floors > b.floors ? ` · ${a.floors}층 완성!` : ""}`);
      if (a.craneActive && !b.craneActive) notes.push(`${g.title}: 멈춰 있던 크레인이 다시 움직여요`);
    }
    const solved = sc.items.filter((it) => it.type === "resolution").length;
    if (solved) notes.push(`해결 경험 ${solved}건이 막힌 일 도우미에 추가됐어요 (이름 없이 참고)`);
    const result: JournalResult = { journalId, userName: user.name, date: sc.date, rawText: sc.rawText, items, skippedEmpty: sc.skippedEmpty, notes };
    store.journals.push(result);
    store.postedScenarios[scenarioId] = journalId;
    save(store);
    return delay(result);
  },

  async helpCards() {
    const store = load();
    const me = requireUser(store);
    return delay(
      store.helpCards
        .filter((c) => c.userId === me.id)
        .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt) || b.id - a.id)
        .map((c) => toCard(store, c)),
    );
  },

  async createHelpCard(title, goalId) {
    const store = load();
    const me = requireUser(store);
    const card = {
      id: store.nextId++, userId: me.id, title: title.replace(/\s+/g, " ").trim(), goalId, status: "draft" as const,
      answers: {}, asked: {}, lastAsked: [], messages: [], solutions: [], steps: [], report: null, createdAt: store.today, updatedAt: store.today,
    };
    startCard(store, card);
    store.helpCards.push(card);
    save(store);
    return delay(toDetail(store, card));
  },

  async helpCard(id) {
    const store = load();
    return delay(toDetail(store, myCard(store, id)));
  },

  async sendHelpMessage(id, text) {
    const store = load();
    const card = myCard(store, id);
    if (card.status !== "chatting" && card.status !== "draft") throw new ApiError(409, "대화가 끝난 카드예요");
    replyCard(store, card, text.trim());
    card.updatedAt = store.today;
    save(store);
    return delay(toDetail(store, card), 700);
  },

  async findSolutions(id) {
    const store = load();
    const card = myCard(store, id);
    if (card.status === "reported") throw new ApiError(409, "이미 리포트가 있어요");
    findSolutions(store, card);
    card.updatedAt = store.today;
    save(store);
    return delay(toDetail(store, card), 1600);
  },

  async chooseSolution(id, solutionId) {
    const store = load();
    const card = myCard(store, id);
    try {
      chooseSolution(store, card, solutionId, store.today);
    } catch (e) {
      throw new ApiError(409, e instanceof Error ? e.message : "고를 수 없어요");
    }
    card.updatedAt = store.today;
    save(store);
    return delay(toDetail(store, card), 1200);
  },

  async editHelpReport(id, edit) {
    const store = load();
    const card = myCard(store, id);
    if (card.status !== "reported" || !card.report) throw new ApiError(409, "리포트가 아직 없어요");
    const squash = (t: string) => t.split(/\s+/).join(" ").trim();
    const rows = (r: { label: string; text: string }[]) => r.map((x) => ({ label: x.label, text: squash(x.text) })).filter((x) => x.text);
    const next = { ...card.report };
    if (edit.detail) next.detail = rows(edit.detail);
    if (edit.task) next.task = rows(edit.task);
    if (edit.blocker) next.blocker = rows(edit.blocker);
    if (edit.guide) {
      const steps = edit.guide.steps.map(squash).filter(Boolean).slice(0, 5);
      if (!squash(edit.guide.headline) || !steps.length) throw new ApiError(400, "한 줄 요약과 단계는 하나 이상 있어야 해요");
      next.guide = { headline: squash(edit.guide.headline), steps, check: squash(edit.guide.check) };
    }
    card.report = next;
    card.updatedAt = store.today;
    save(store);
    return delay(toDetail(store, card));
  },

  async deleteHelpCard(id) {
    const store = load();
    const card = myCard(store, id);
    store.helpCards = store.helpCards.filter((c) => c.id !== card.id);
    store.flowers = store.flowers.filter((f) => f.cardId !== card.id);
    save(store);
    await delay(null);
  },

  async resetDemo() {
    memory = createSeed();
    save(memory);
  },
};
