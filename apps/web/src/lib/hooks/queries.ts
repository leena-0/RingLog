"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { CompanyGoalInput, CreateGoalInput, UpdateGoalInput } from "../api/types";

/** 해결 노트에 보내는 답. base는 보낼 때 대화에 있던 말 수 (답이 도착했는지 화면이 알아보는 데 쓴다, HelpChat) */
export type HelpSend = { text: string; base: number };

/** 링링이 답·해결 경험 찾기·해결 방법 고르기를 기다리는 최소 시간 */
const REPLY_MIN_MS = 3000;
/** 요청이 ms보다 빨리 끝나도 ms까지 기다렸다가 결과를 돌려준다. 요청이 실패하면 기다리지 않고 바로 실패한다 */
function atLeast<T>(request: Promise<T>, ms: number): Promise<T> {
  return Promise.all([request, new Promise((resolve) => setTimeout(resolve, ms))]).then(([value]) => value);
}

/** 서버 상태는 전부 여기서 TanStack Query로 가져온다. 키를 한곳에 모아 갱신을 쉽게 한다. */
export const keys = {
  me: ["me"] as const,
  village: ["village"] as const,
  goal: (id: number) => ["goal", id] as const,
  companyGoals: ["companyGoals"] as const,
  colleagues: ["colleagues"] as const,
  neighbors: ["neighbors"] as const,
  album: (id: number) => ["album", id] as const,
  pending: ["pendingLinks"] as const,
  helpCards: ["helpCards"] as const,
  helpCard: (id: number) => ["helpCard", id] as const,
  company: ["companySummary"] as const,
  companyGoalItems: ["companyGoalItems"] as const,
  adminCompanyGoals: ["adminCompanyGoals"] as const,
  news: ["mailboxNews"] as const,
  guestbookNotifications: ["guestbookNotifications"] as const,
  departments: ["departments"] as const,
};

/**
 * Slack 일지는 서버가 받아서 AI가 목표에 연결하기까지 시간이 걸린다(수 초~수십 초).
 * 그동안 화면을 새로고침하지 않아도 건물·근거 일지·확인 필요가 바뀌도록, 화면을 보고 있는 동안만
 * 이 간격으로 다시 불러온다. (다른 탭에 있을 때는 부르지 않는다. 내용이 같으면 화면도 그대로다)
 */
const LIVE = { refetchInterval: 15_000 } as const;

export const useMe = () => useQuery({ queryKey: keys.me, queryFn: api.me });
export const useVillage = (enabled = true) => useQuery({ queryKey: keys.village, queryFn: api.village, enabled, ...LIVE });
export const useGoal = (id: number) => useQuery({ queryKey: keys.goal(id), queryFn: () => api.goal(id), ...LIVE });
export const useCompanyGoals = () => useQuery({ queryKey: keys.companyGoals, queryFn: api.companyGoals });
export const useColleagues = () => useQuery({ queryKey: keys.colleagues, queryFn: api.colleagues });
export const useNeighbors = () => useQuery({ queryKey: keys.neighbors, queryFn: api.neighbors });
export const useAlbum = (id: number) => useQuery({ queryKey: keys.album(id), queryFn: () => api.album(id) });
export const usePendingLinks = () => useQuery({ queryKey: keys.pending, queryFn: api.pendingLinks, ...LIVE });
export const useHelpCards = () => useQuery({ queryKey: keys.helpCards, queryFn: api.helpCards });
export const useHelpCard = (id: number) => useQuery({ queryKey: keys.helpCard(id), queryFn: () => api.helpCard(id) });
export const useCompanySummary = () => useQuery({ queryKey: keys.company, queryFn: api.companySummary });
export const useCompanyGoalItems = () => useQuery({ queryKey: keys.companyGoalItems, queryFn: api.companyGoalItems });
export const useMailboxNews = () => useQuery({ queryKey: keys.news, queryFn: api.mailboxNews });
export const useGuestbookNotifications = (enabled = true) => useQuery({
  queryKey: keys.guestbookNotifications,
  queryFn: api.guestbookNotifications,
  enabled,
  refetchInterval: enabled ? 30_000 : false,
});
export const useDepartments = () => useQuery({ queryKey: keys.departments, queryFn: api.departments });

/** 부서 추가·이름 바꾸기 (관리자) */
export function useDepartmentActions() {
  const qc = useQueryClient();
  const onSuccess = () => qc.invalidateQueries({ queryKey: keys.departments });
  return {
    create: useMutation({ mutationFn: (name: string) => api.createDepartment(name), onSuccess }),
    rename: useMutation({ mutationFn: ({ id, name }: { id: number; name: string }) => api.renameDepartment(id, name), onSuccess }),
  };
}

export const useAdminCompanyGoals = () => useQuery({ queryKey: keys.adminCompanyGoals, queryFn: api.adminCompanyGoals });

/** 상위 목표 관리 (관리자). 바뀌면 목표 등록 화면의 목록과 회사 목표 현황도 새로 받는다 */
export function useCompanyGoalActions() {
  const qc = useQueryClient();
  const onSuccess = () =>
    Promise.all(
      [keys.adminCompanyGoals, keys.companyGoals, keys.company].map((queryKey) => qc.invalidateQueries({ queryKey })),
    );
  return {
    create: useMutation({ mutationFn: (input: CompanyGoalInput) => api.createCompanyGoal(input), onSuccess }),
    update: useMutation({
      mutationFn: ({ id, input }: { id: number; input: CompanyGoalInput }) => api.updateCompanyGoal(id, input),
      onSuccess,
    }),
    remove: useMutation({ mutationFn: (id: number) => api.deleteCompanyGoal(id), onSuccess }),
  };
}

/** 일지·목표가 바뀌면 마을과 관련 화면을 모두 새로 받는다 */
function useInvalidateAll() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
}

export function useCreateGoal() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: (input: CreateGoalInput) => api.createGoal(input), onSuccess: invalidate });
}
export function useUpdateGoal(id: number) {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: (input: UpdateGoalInput) => api.updateGoal(id, input), onSuccess: invalidate });
}
export function useDeleteGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.deleteGoal(id),
    // 지운 목표 자신은 다시 불러오지 않는다. 다시 불러오면 404가 나서, 목록으로 넘어가기 전에 상세 화면이 '공사 중' 화면으로 바뀐다
    onSuccess: (_data, id) => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" && !(q.queryKey[0] === "goal" && q.queryKey[1] === id) }),
  });
}
export function useCompleteGoal() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: (id: number) => api.completeGoal(id), onSuccess: invalidate });
}
export function useResolveLink() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ linkId, goalId }: { linkId: number; goalId: number | null }) => api.resolveLink(linkId, goalId),
    onSuccess: invalidate,
  });
}

/** 소식 읽음 표시. 마을 우체통 숫자도 함께 줄어든다 */
export function useNewsActions() {
  const qc = useQueryClient();
  const onSuccess = () => {
    qc.invalidateQueries({ queryKey: keys.news });
    qc.invalidateQueries({ queryKey: keys.village });
  };
  return {
    readFlower: useMutation({ mutationFn: (id: number) => api.readFlower(id), onSuccess }),
    readAll: useMutation({ mutationFn: () => api.readAllNews(), onSuccess }),
    /** 리포트 PDF를 받은 뒤 (서버가 읽음으로 바꿈) */
    refresh: onSuccess,
  };
}

/** 막힌 일 도우미: 카드 하나의 대화·검색·고르기는 모두 카드 상세를 돌려준다 */
/** 해결 노트 카드 작업의 mutationKey */
export const helpMutationKey = (kind: "send" | "find" | "choose", id: number) => ["help", kind, id] as const;

export function useHelpCardActions(id: number) {
  const qc = useQueryClient();
  const onSuccess = (card: import("../api/types").HelpCardDetail) => {
    qc.setQueryData(keys.helpCard(id), card);
    qc.invalidateQueries({ queryKey: keys.helpCards });
  };
  // 화면을 떠났다 돌아와도 보내는 중인 답을 이어 보이도록 mutationKey를 붙인다 (HelpChat의 useMutationState).
  // 끝나면 성공·실패와 상관없이 카드를 다시 받아 화면을 서버와 맞춘다.
  const onSettled = () => qc.invalidateQueries({ queryKey: keys.helpCard(id) });
  return {
    // 답이 너무 빨리 와도 생각 중 표시가 번쩍했다 사라지지 않게 최소 3초는 보여 준다 (실패는 바로 알린다)
    send: useMutation({ mutationKey: helpMutationKey("send", id), mutationFn: ({ text }: HelpSend) => atLeast(api.sendHelpMessage(id, text), REPLY_MIN_MS), onSuccess, onSettled }),
    // 해결 경험 찾기·해결 방법 고르기도 같은 이유로 진행 표시를 최소 3초는 보여 준다
    find: useMutation({ mutationKey: helpMutationKey("find", id), mutationFn: () => atLeast(api.findSolutions(id), REPLY_MIN_MS), onSuccess, onSettled }),
    choose: useMutation({
      mutationKey: helpMutationKey("choose", id),
      onSettled,
      mutationFn: (solutionId: number | null) => atLeast(api.chooseSolution(id, solutionId), REPLY_MIN_MS),
      onSuccess: (card) => {
        onSuccess(card);
        qc.invalidateQueries({ queryKey: keys.village }); // 꽃
      },
    }),
    editReport: useMutation({
      mutationFn: (edit: import("../api/types").HelpReportEdit) => api.editHelpReport(id, edit),
      onSuccess,
    }),
  };
}

export function useCreateHelpCard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ title, goalId }: { title: string; goalId: number | null }) => api.createHelpCard(title, goalId),
    onSuccess: (card) => {
      qc.setQueryData(keys.helpCard(card.id), card);
      qc.invalidateQueries({ queryKey: keys.helpCards });
    },
  });
}

export function useDeleteHelpCard() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: number) => api.deleteHelpCard(id), onSuccess: () => qc.invalidateQueries({ queryKey: keys.helpCards }) });
}
