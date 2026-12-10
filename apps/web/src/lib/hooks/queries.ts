"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { CompanyGoalInput, CreateGoalInput, UpdateGoalInput } from "../api/types";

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
  weekly: ["weekly"] as const,
  company: ["companySummary"] as const,
  companyGoalItems: ["companyGoalItems"] as const,
  adminCompanyGoals: ["adminCompanyGoals"] as const,
  mailboxReports: ["mailboxReports"] as const,
  guestbookNotifications: ["guestbookNotifications"] as const,
  departments: ["departments"] as const,
};

export const useMe = () => useQuery({ queryKey: keys.me, queryFn: api.me });
export const useVillage = (enabled = true) => useQuery({ queryKey: keys.village, queryFn: api.village, enabled });
export const useGoal = (id: number) => useQuery({ queryKey: keys.goal(id), queryFn: () => api.goal(id) });
export const useCompanyGoals = () => useQuery({ queryKey: keys.companyGoals, queryFn: api.companyGoals });
export const useColleagues = () => useQuery({ queryKey: keys.colleagues, queryFn: api.colleagues });
export const useNeighbors = () => useQuery({ queryKey: keys.neighbors, queryFn: api.neighbors });
export const useAlbum = (id: number) => useQuery({ queryKey: keys.album(id), queryFn: () => api.album(id) });
export const usePendingLinks = () => useQuery({ queryKey: keys.pending, queryFn: api.pendingLinks });
export const useHelpCards = () => useQuery({ queryKey: keys.helpCards, queryFn: api.helpCards });
export const useHelpCard = (id: number) => useQuery({ queryKey: keys.helpCard(id), queryFn: () => api.helpCard(id) });
export const useWeeklyReport = () => useQuery({ queryKey: keys.weekly, queryFn: api.weeklyReport });
export const useCompanySummary = () => useQuery({ queryKey: keys.company, queryFn: api.companySummary });
export const useCompanyGoalItems = () => useQuery({ queryKey: keys.companyGoalItems, queryFn: api.companyGoalItems });
export const useMailboxReports = () => useQuery({ queryKey: keys.mailboxReports, queryFn: api.mailboxReports });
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
    send: useMutation({ mutationKey: helpMutationKey("send", id), mutationFn: (text: string) => api.sendHelpMessage(id, text), onSuccess, onSettled }),
    find: useMutation({ mutationKey: helpMutationKey("find", id), mutationFn: () => api.findSolutions(id), onSuccess, onSettled }),
    choose: useMutation({
      mutationKey: helpMutationKey("choose", id),
      onSettled,
      mutationFn: (solutionId: number | null) => api.chooseSolution(id, solutionId),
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
