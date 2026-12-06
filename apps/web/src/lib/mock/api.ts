import type { RingLogApi } from "../api/client";
import { ApiError } from "../api/client";
import type {
  Goal,
  GoalDetail,
  HelpRequest,
  ISODate,
  JournalResult,
  MyLink,
  ParsedItem,
  PendingLink,
  User,
  Village,
  WeeklyReport,
} from "../api/types";
import { floorsOf, isCraneActive, nextFloorIn, stageOf } from "../rules";
import { SCENARIOS } from "./scenarios";
import { createSeed, type MockGoal, type MockLink, type MockStore } from "./seed";

/**
 * 백엔드 없이 도는 가짜 API. 상태는 브라우저 localStorage에 저장한다.
 * 규칙(작업일 = 확정된 '수행' 항목이 있는 날짜 수)은 백엔드와 같게 계산한다.
 */
const STORE_KEY = "ringlog-mock-v2";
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

const delay = <T,>(v: T) => new Promise<T>((r) => setTimeout(() => r(v), 120));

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
    return { userId: uid, name: user.name, workDays, characterId: user.profile?.characterId ?? null, outfitId: user.profile?.outfitId ?? null };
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

export const mockApi: RingLogApi = {
  async me() {
    const store = load();
    const id = currentUserId();
    return delay(store.users.find((u) => u.id === id) ?? null);
  },
  async listDemoUsers() {
    return delay(load().users);
  },
  async loginAs(userId) {
    window.localStorage.setItem(USER_KEY, String(userId));
    return delay(load().users.find((u) => u.id === userId)!);
  },
  slackLoginUrl: () => "/login",
  async saveProfile(profile) {
    const store = load();
    const me = requireUser(store);
    const user = store.users.find((u) => u.id === me.id)!;
    user.profile = { ...profile, villageName: profile.villageName.trim() || `${user.name}의 마을` };
    save(store);
    return delay(user);
  },
  async logout() {
    window.localStorage.removeItem(USER_KEY);
  },

  async village(): Promise<Village> {
    const store = load();
    const me = requireUser(store);
    const q = currentQuarter(store);
    const mine = store.goals.filter((g) => g.memberIds.includes(me.id));
    const rings = store.quarters
      .filter((x) => !x.isCurrent)
      .map((x) => {
        const goals = mine.filter((g) => g.quarterId === x.id);
        return { quarterId: x.id, label: x.label, goalCount: goals.length, completedCount: goals.filter((g) => g.completedAt).length };
      });
    const pending = store.links.filter((l) => l.userId === me.id && l.status === "pending").length;
    const helpPending = store.help.filter((h) => h.toUserId === me.id && h.status === "pending").length;
    return delay({
      quarter: q,
      today: store.today,
      goals: mine.filter((g) => g.quarterId === q.id).map((g) => computeGoal(store, g)),
      rings,
      flowers: store.flowers
        .filter((f) => f.ownerId === me.id && f.date >= q.startDate)
        .map(({ id, name, date, topic }) => ({ id, name, date, topic })),
      mailboxCount: pending + helpPending,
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
    return delay({ ...computeGoal(store, g), myLinks });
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
      completedAt: null,
    };
    store.goals.push(g);
    save(store);
    return delay(computeGoal(store, g));
  },

  async completeGoal(goalId) {
    const store = load();
    requireUser(store);
    const g = store.goals.find((x) => x.id === goalId)!;
    g.completedAt = store.today;
    save(store);
    return delay(computeGoal(store, g));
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
        .map(({ id, name, date, topic }) => ({ id, name, date, topic })),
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

  async helpRequests(): Promise<HelpRequest[]> {
    const store = load();
    const me = requireUser(store);
    const name = (id: number) => store.users.find((u) => u.id === id)!.name;
    return delay(
      store.help
        .filter((h) => h.toUserId === me.id || h.fromUserId === me.id)
        .map((h) => {
          const received = h.toUserId === me.id;
          const other = received ? h.fromUserId : h.toUserId;
          return { id: h.id, direction: received ? "received" : "sent", otherUser: { id: other, name: name(other) }, topic: h.topic, status: h.status, createdAt: h.createdAt };
        }),
    );
  },

  async respondHelp(id, accept) {
    const store = load();
    store.help.find((h) => h.id === id)!.status = accept ? "accepted" : "declined";
    save(store);
    await delay(null);
  },

  async resolveHelp(id) {
    const store = load();
    const h = store.help.find((x) => x.id === id)!;
    h.status = "resolved";
    // 도움받은 사람 정원에 꽃 한 송이. 꽃 이름 = 도와준 사람 이름
    const helper = store.users.find((u) => u.id === h.toUserId)!;
    store.flowers.push({ id: store.nextId++, ownerId: h.fromUserId, name: helper.name, date: store.today, topic: h.topic });
    save(store);
    await delay(null);
  },

  async helpCandidates() {
    const store = load();
    const me = requireUser(store);
    const reasons: Record<number, string> = {
      1: "비슷한 문제를 해결했다고 쓴 일지가 있어요",
      2: "결제·PG 연동 일지가 많아요",
      3: "분류·데이터 정리 경험 일지가 있어요",
    };
    return delay(store.users.filter((u) => u.id !== me.id).slice(0, 3).map((u) => ({ userId: u.id, name: u.name, reason: reasons[u.id] ?? "관련 일지가 있어요" })));
  },

  async sendHelp(toUserId, topic) {
    const store = load();
    const me = requireUser(store);
    store.help.push({ id: store.nextId++, fromUserId: me.id, toUserId, topic, status: "pending", createdAt: store.today });
    save(store);
    await delay(null);
  },

  async weeklyReport(): Promise<WeeklyReport> {
    const store = load();
    const me = requireUser(store);
    const weekStart = addDays(mondayOf(store.today), -7);
    const weekEnd = addDays(weekStart, 6);
    const inWeek = (d: ISODate) => d >= weekStart && d <= weekEnd;
    const q = currentQuarter(store);
    const mine = store.goals.filter((g) => g.quarterId === q.id && g.memberIds.includes(me.id) && !g.completedAt);
    const rows = mine.map((g) => {
      const goal = computeGoal(store, g);
      const weekDays = workDatesOf(store, g.id, me.id).filter(inWeek).length;
      return { goalId: g.id, title: g.title, weekDays, totalDays: goal.workDays, floors: goal.floors };
    });
    const myWeekLinks = store.links.filter((l) => l.userId === me.id && inWeek(l.date));
    return delay({
      weekStart,
      weekEnd,
      rows,
      highlights: myWeekLinks.filter((l) => l.goalId && l.status === "confirmed").slice(-3).map(toMyLink),
      idleGoals: rows.filter((r) => r.weekDays === 0).map((r) => r.title),
      outOfGoal: myWeekLinks.filter((l) => l.goalId === null).map((l) => ({ date: l.date, text: l.text })),
      pendingCount: store.links.filter((l) => l.userId === me.id && l.status === "pending").length,
      helpGiven: store.help.filter((h) => h.toUserId === me.id && h.status === "resolved" && inWeek(h.createdAt)).length,
      helpReceived: store.help.filter((h) => h.fromUserId === me.id && inWeek(h.createdAt)).length,
      flowersReceived: store.flowers.filter((f) => f.ownerId === me.id && inWeek(f.date)).length,
    });
  },

  evidencePdfUrl: () => "#",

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
    const result: JournalResult = { journalId, userName: user.name, date: sc.date, rawText: sc.rawText, items, skippedEmpty: sc.skippedEmpty, notes };
    store.journals.push(result);
    store.postedScenarios[scenarioId] = journalId;
    save(store);
    return delay(result);
  },

  async resetDemo() {
    memory = createSeed();
    save(memory);
  },
};
