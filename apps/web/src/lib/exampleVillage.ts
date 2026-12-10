import type { Goal, Village } from "./api/types";
import { DAYS_PER_FLOOR, floorsOf, nextFloorIn, stageOf } from "./rules";

/**
 * 링링이 안내 투어에서 보여 주는 예시 마을. 막 가입한 사람은 건물·나이테·꽃이 하나도 없어서
 * 무엇을 설명하는지 보이지 않으므로, 안내하는 동안만 이 마을을 대신 그린다. 서버에는 아무것도 저장하지 않는다.
 */
export function exampleVillage(base: Village, me: { id: number; name: string }): Village {
  const goal = (id: number, title: string, workDays: number, opts: { completed?: boolean; active?: boolean; coworker?: boolean } = {}): Goal => {
    const members = [{ userId: me.id, name: me.name, characterId: null, outfitId: null, workDays }];
    if (opts.coworker) members.push({ userId: -100 - id, name: "동료", characterId: null, outfitId: null, workDays: DAYS_PER_FLOOR });
    return {
      id: -id, quarterId: base.quarter.id, companyGoalId: 0, companyGoalTitle: "예시 상위 목표", title, doneCriteria: "",
      createdById: me.id, isShared: Boolean(opts.coworker), members, workDays,
      floors: floorsOf(workDays), nextFloorIn: nextFloorIn(workDays), lastWorkDate: base.today,
      craneActive: opts.active ?? false, stage: stageOf(workDays, Boolean(opts.completed)), completedAt: opts.completed ? base.today : null,
    };
  };
  const year = Number(base.quarter.label.slice(0, 4)) || new Date().getFullYear();
  return {
    ...base,
    goals: [
      // 완공(불 켜진 건물) · 공사 중(크레인) · 막 시작한 골조를 한 번에 보여 준다
      goal(1, "Ringtopia 이해하기", 20, { completed: true }),
      goal(2, "링링이와 친해지기", 17, { active: true, coworker: true }),
      goal(3, "나의 아바타와 성장하기", 3, { active: true }),
    ],
    rings: [
      { quarterId: -1, label: `${year} Q1`, goalCount: 2, completedCount: 2 },
      { quarterId: -2, label: `${year} Q2`, goalCount: 3, completedCount: 2 },
    ],
    flowers: [
      { id: -1, date: base.today, topic: "배포 후 캐시 문제", problem: "예시", solution: "예시" },
      { id: -2, date: base.today, topic: "API 타임아웃", problem: "예시", solution: "예시" },
      { id: -3, date: base.today, topic: "문서 목차 정리", problem: "예시", solution: "예시" },
    ],
    mailboxCount: 2,
  };
}
