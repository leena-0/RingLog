import type { HelpCard, HelpCardDetail, HelpReport, HelpSolution, ISODate } from "../api/types";
import type { MockHelpCard, MockStore } from "./seed";

/**
 * mock 모드의 막힌 일 도우미. 백엔드(app/services/help_agent.py)와 같은 흐름을 LLM 없이 흉내 낸다.
 * - 대화: 같은 항목·같은 질문 순서. 답은 방금 물어본 항목에 문장 순서대로 나눠 넣는다 (백엔드는 LLM이 나눔)
 * - 검색: 임베딩 대신 글자 두 개씩 겹치는 정도. 본인·비공개 제외, 한 사람 2개, 최대 3개
 * - 요약·가이드: 해결 경험 원문과 기본 문구
 */

interface Target {
  key: string;
  group: "blocker" | "detail" | "task";
  label: string;
  question: string;
  required?: boolean;
}

export const TARGETS: Target[] = [
  { key: "blocker", group: "blocker", label: "막힌 점", question: "지금 정확히 어디에서 막혔나요? 어떤 증상이나 상황인지 알려 주세요.", required: true },
  { key: "tried", group: "blocker", label: "시도해 본 것", question: "해결하려고 이미 시도해 본 것이 있나요?" },
  { key: "motivation", group: "detail", label: "계기·목표", question: "어떤 계기로 이 활동을 시작했고, 최종적으로 달성하려는 목표는 무엇인가요?", required: true },
  { key: "period", group: "detail", label: "진행 기간", question: "전체 진행 기간은 언제부터 언제까지인가요?" },
  { key: "role", group: "detail", label: "역할·구성", question: "본인의 역할은 무엇이고, 전체 인원과 역할 분담은 어떻게 구성되어 있나요?" },
  { key: "audience", group: "detail", label: "대상·고객", question: "주요 타깃, 사용자, 혹은 고객은 누구인가요?" },
  { key: "stack", group: "detail", label: "기술·방법론·툴", question: "진행 과정에서 직접 활용하고 있는 기술, 방법론, 혹은 툴은 무엇인가요?", required: true },
  { key: "task", group: "task", label: "담당 업무", question: "담당한 주요 업무 또는 역할을 적어 주세요.", required: true },
  { key: "purpose", group: "task", label: "업무 목적", question: "이 업무를 진행하는 목적은 무엇이며, 구체적으로 어떤 목표를 달성하려고 하나요?" },
  { key: "research", group: "task", label: "조사·학습", question: "원활한 업무 수행을 위해 조사한 정보나 추가로 학습한 내용은 무엇인가요?" },
  { key: "process", group: "task", label: "진행 과정", question: "실제 작업은 어떤 방식으로, 어떤 과정을 거쳐서 진행하고 있나요?", required: true },
  { key: "result", group: "task", label: "결과·배운 점", question: "지금까지 나온 결과는 무엇이며, 이 과정을 통해 배운 점은 무엇인가요?" },
];
const GROUP_TITLE = { blocker: "막힌 점", detail: "상세 정보", task: "담당 업무" } as const;
const MAX_TURNS = 6;
const MAX_ASK = 2;
const MIN_SIMILARITY = 0.1; // 글자 겹침 기준 (백엔드 임베딩 기준과 다르다)

const order = (t: Target) => [t.required ? 0 : 1, TARGETS.indexOf(t)];

function missing(c: MockHelpCard) {
  return TARGETS.filter((t) => !c.answers[t.key] && (c.asked[t.key] ?? 0) < MAX_ASK).sort((a, b) => {
    const [x1, y1] = order(a);
    const [x2, y2] = order(b);
    return x1 - x2 || y1 - y2;
  });
}

function isReady(c: MockHelpCard) {
  const turns = c.messages.filter((m) => m.role === "assistant").length;
  const requiredDone = TARGETS.filter((t) => t.required).every((t) => c.answers[t.key]);
  const allAsked = TARGETS.every((t) => c.answers[t.key] || c.asked[t.key]);
  return (requiredDone && allAsked) || turns >= MAX_TURNS || missing(c).length === 0;
}

function nextQuestion(c: MockHelpCard) {
  const left = missing(c);
  c.lastAsked = [];
  if (!left.length) return "";
  const pick = left.filter((t) => t.group === left[0].group).slice(0, 3);
  const again = pick.some((t) => c.asked[t.key]);
  for (const t of pick) c.asked[t.key] = (c.asked[t.key] ?? 0) + 1;
  c.lastAsked = pick.map((t) => t.key);
  const head = again ? "조금만 더 알려 주세요." : `이번에는 ${GROUP_TITLE[left[0].group]}를 여쭤볼게요.`;
  return [head, ...pick.map((t) => `• ${t.question}`)].join("\n");
}

function step(c: MockHelpCard, name: string, detail: string) {
  c.steps.push({ name, detail });
}

export function startCard(store: MockStore, c: MockHelpCard) {
  const goal = store.goals.find((g) => g.id === c.goalId);
  const about = goal ? ` '${goal.title}' 목표를 하다가 생긴 일이군요.` : "";
  const hello = `'${c.title}'에서 막히셨군요.${about} 상황을 조금 여쭤보고, 비슷한 문제를 먼저 풀어 본 동료들의 해결 경험을 이름 없이 찾아 드릴게요.`;
  c.messages.push({ id: store.nextId++, role: "assistant", text: `${hello}\n\n${nextQuestion(c)}` });
  c.status = "chatting";
  step(c, "대화 시작", "막힌 점부터 여쭤봤어요");
}

export function replyCard(store: MockStore, c: MockHelpCard, text: string) {
  const asked = TARGETS.filter((t) => c.lastAsked.includes(t.key) && !c.answers[t.key]);
  c.messages.push({ id: store.nextId++, role: "user", text });
  // 문장을 물어본 항목 순서대로 나눠 넣는다. 문장이 더 많으면 나머지는 마지막 항목에
  const sentences = text.split(/(?<=[.!?요다])\s+/).map((x) => x.trim()).filter(Boolean);
  const filledTargets = asked.slice(0, Math.max(1, Math.min(asked.length, sentences.length)));
  filledTargets.forEach((t, i) => {
    const part = i === filledTargets.length - 1 ? sentences.slice(i).join(" ") : sentences[i];
    c.answers[t.key] = (part || text).replace(/\s+/g, " ").slice(0, 500);
  });
  if (isReady(c)) {
    c.messages.push({ id: store.nextId++, role: "assistant", text: "정리 고마워요! 이 내용으로 비슷한 문제를 해결한 동료들의 경험을 찾아볼게요." });
    return;
  }
  const ack = filledTargets.length ? `${filledTargets.map((t) => t.label).join(", ")} 정리했어요. ` : "";
  c.messages.push({ id: store.nextId++, role: "assistant", text: ack + nextQuestion(c) });
}

/** 공백을 뺀 두 글자 조각이 겹치는 정도 (0~1) */
export function similarity(a: string, b: string) {
  const grams = (s: string) => {
    const t = s.replace(/\s+/g, "").toLowerCase();
    return Array.from({ length: Math.max(t.length - 1, 0) }, (_, i) => t.slice(i, i + 2));
  };
  const ga = grams(a);
  const rest = grams(b);
  if (!ga.length || !rest.length) return 0;
  const total = ga.length + rest.length;
  let common = 0;
  for (const g of ga) {
    const i = rest.indexOf(g);
    if (i >= 0) {
      common++;
      rest.splice(i, 1);
    }
  }
  return (2 * common) / total;
}

const situation = (c: MockHelpCard) => [c.title, c.answers.blocker, c.answers.tried, c.answers.stack, c.answers.task].filter(Boolean).join(" ");

export function findSolutions(store: MockStore, c: MockHelpCard) {
  const query = situation(c);
  step(c, "상황 정리", TARGETS.filter((t) => c.answers[t.key]).map((t) => t.label).join(", ") || "막힌 업무 이름");
  const scored = store.resolutions
    .filter((r) => r.userId !== c.userId && r.shared)
    .map((r) => ({ r, score: Math.max(similarity(query, `${r.problem} ${r.solution}`), similarity(query, r.problem)) }))
    .filter((x) => x.score >= MIN_SIMILARITY)
    .sort((a, b) => b.score - a.score);
  const perAuthor = new Map<number, number>();
  const picked = scored.filter(({ r }) => {
    const n = perAuthor.get(r.userId) ?? 0;
    if (n >= 2) return false;
    perAuthor.set(r.userId, n + 1);
    return true;
  }).slice(0, 3);
  step(c, "동료 해결 경험 검색", `${picked.length}건 찾았어요`);
  c.solutions = picked.map(({ r, score }) => ({
    id: store.nextId++,
    resolutionId: r.id,
    title: r.problem.length > 24 ? `${r.problem.slice(0, 24)}…` : r.problem,
    summary: r.solution,
    why: `'${c.title}'와(과) 비슷한 문제를 해결한 경험이에요.`,
    // 글자 겹침 점수를 임베딩 유사도 정도의 범위로 옮겨 보여 준다 (mock 전용)
    similarity: Math.round(Math.min(0.95, 0.45 + score * 1.5) * 100) / 100,
    chosen: false,
  }));
  step(c, "해결 경험 정리", picked.length ? `${picked.length}개를 이름 없이 정리했어요` : "비슷한 경험이 없어요");
  c.status = "choosing";
}

export function chooseSolution(store: MockStore, c: MockHelpCard, solutionId: number | null, today: ISODate) {
  if (c.status !== "choosing") throw new Error(c.status === "reported" ? "이미 리포트가 있어요" : "해결 경험을 먼저 찾아야 해요");
  const chosen = solutionId === null ? null : c.solutions.find((s) => s.id === solutionId);
  if (solutionId !== null && !chosen) throw new Error("이 카드의 해결 경험이 아니에요");
  if (chosen) {
    chosen.chosen = true;
    const r = store.resolutions.find((x) => x.id === chosen.resolutionId);
    if (r && r.userId !== c.userId) {
      store.flowers.push({ id: store.nextId++, ownerId: r.userId, cardId: c.id, date: today, topic: c.title, problem: r.problem, solution: r.solution });
      step(c, "꽃 피우기", "해결 경험을 남긴 동료 정원에 꽃을 피웠어요");
    }
  }
  const guide: HelpReport["guide"] = chosen
    ? {
        headline: `'${chosen.title}' 방법을 내 상황에 맞게 적용해 보세요.`,
        steps: [
          `참고한 방법: ${chosen.summary}`,
          "내 환경에서 같은 역할을 하는 설정·코드를 찾아, 한 번에 하나씩 바꿔 보세요.",
          c.answers.tried ? "이미 시도해 본 방법은 빼고, 바꾼 것과 결과를 업무일지 [해결]에 남겨 두세요." : "바꾼 것과 결과를 업무일지 [해결]에 남겨 두세요.",
        ],
        check: "같은 상황을 다시 만들어 문제가 사라졌는지 확인해 보세요.",
      }
    : {
        headline: "막힌 지점을 작게 나눠 원인부터 확인해 보세요.",
        steps: ["문제가 생기는 조건(입력, 환경, 시점)을 한 줄씩 적어 보세요.", "가장 의심되는 조건 하나만 바꿔서 다시 시도해 보세요.", "같은 목표를 하는 동료에게 정리한 내용을 공유하고 물어보세요."],
        check: "같은 상황을 다시 만들어 문제가 사라졌는지 확인해 보세요.",
      };
  step(c, "해결 가이드 작성", guide.headline);
  const rows = (group: "blocker" | "detail" | "task") => TARGETS.filter((t) => t.group === group && c.answers[t.key]).map((t) => ({ label: t.label, text: c.answers[t.key] }));
  c.report = {
    detail: rows("detail"),
    task: rows("task"),
    blocker: rows("blocker"),
    solution: chosen ? { title: chosen.title, summary: chosen.summary, why: chosen.why } : null,
    guide,
  };
  c.status = "reported";
}

const STAGE = { draft: 0, chatting: 20, choosing: 80, reported: 100 } as const;

export function toCard(store: MockStore, c: MockHelpCard): HelpCard {
  const goal = store.goals.find((g) => g.id === c.goalId);
  const required = TARGETS.filter((t) => t.required);
  const progress = c.status === "chatting" ? 20 + Math.round((50 * required.filter((t) => c.answers[t.key]).length) / required.length) : STAGE[c.status];
  return {
    id: c.id,
    title: c.title,
    goal: goal ? { id: goal.id, title: goal.title } : null,
    status: c.status,
    progress,
    chosenTitle: c.solutions.find((s) => s.chosen)?.title ?? null,
    createdAt: c.createdAt,
    updatedAt: c.updatedAt,
  };
}

export function toDetail(store: MockStore, c: MockHelpCard): HelpCardDetail {
  return {
    ...toCard(store, c),
    messages: c.messages,
    targets: TARGETS.map((t) => ({ key: t.key, label: t.label, group: t.group, required: !!t.required, done: !!c.answers[t.key] })),
    ready: c.status === "chatting" && c.messages.some((m) => m.role === "user"),
    solutions: c.solutions.map(({ id, title, summary, why, similarity: sim, chosen }): HelpSolution => ({ id, title, summary, why, similarity: sim, chosen })),
    steps: c.steps,
    report: c.report,
  };
}
