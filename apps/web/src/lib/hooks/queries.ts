"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { CreateGoalInput } from "../api/types";

/** 서버 상태는 전부 여기서 TanStack Query로 가져온다. 키를 한곳에 모아 갱신을 쉽게 한다. */
export const keys = {
  me: ["me"] as const,
  village: ["village"] as const,
  goal: (id: number) => ["goal", id] as const,
  companyGoals: ["companyGoals"] as const,
  colleagues: ["colleagues"] as const,
  album: (id: number) => ["album", id] as const,
  pending: ["pendingLinks"] as const,
  help: ["help"] as const,
  weekly: ["weekly"] as const,
  company: ["companySummary"] as const,
};

export const useMe = () => useQuery({ queryKey: keys.me, queryFn: api.me });
export const useVillage = (enabled = true) => useQuery({ queryKey: keys.village, queryFn: api.village, enabled });
export const useGoal = (id: number) => useQuery({ queryKey: keys.goal(id), queryFn: () => api.goal(id) });
export const useCompanyGoals = () => useQuery({ queryKey: keys.companyGoals, queryFn: api.companyGoals });
export const useColleagues = () => useQuery({ queryKey: keys.colleagues, queryFn: api.colleagues });
export const useAlbum = (id: number) => useQuery({ queryKey: keys.album(id), queryFn: () => api.album(id) });
export const usePendingLinks = () => useQuery({ queryKey: keys.pending, queryFn: api.pendingLinks });
export const useHelpRequests = () => useQuery({ queryKey: keys.help, queryFn: api.helpRequests });
export const useWeeklyReport = () => useQuery({ queryKey: keys.weekly, queryFn: api.weeklyReport });
export const useCompanySummary = () => useQuery({ queryKey: keys.company, queryFn: api.companySummary });

/** 일지·목표가 바뀌면 마을과 관련 화면을 모두 새로 받는다 */
function useInvalidateAll() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
}

export function useCreateGoal() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: (input: CreateGoalInput) => api.createGoal(input), onSuccess: invalidate });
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
export function useRespondHelp() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: ({ id, accept }: { id: number; accept: boolean }) => api.respondHelp(id, accept), onSuccess: invalidate });
}
export function useResolveHelp() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: (id: number) => api.resolveHelp(id), onSuccess: invalidate });
}
export function useSendHelp() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: ({ to, topic }: { to: number; topic: string }) => api.sendHelp(to, topic), onSuccess: invalidate });
}
