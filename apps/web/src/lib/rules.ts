import type { BuildingStage, ISODate } from "./api/types";

/**
 * 건물 규칙. 백엔드가 계산한 값을 그대로 쓰는 게 원칙이고,
 * 이 파일은 mock 모드 계산과 화면 문구에만 쓴다. 숫자를 바꾸면 백엔드와 같이 바꿀 것.
 */
export const DAYS_PER_FLOOR = 5;
export const CRANE_WINDOW_DAYS = 7;

export const floorsOf = (workDays: number) => Math.floor(workDays / DAYS_PER_FLOOR);
export const nextFloorIn = (workDays: number) => DAYS_PER_FLOOR - (workDays % DAYS_PER_FLOOR);

export function daysBetween(a: ISODate, b: ISODate) {
  return Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);
}

export function isCraneActive(lastWorkDate: ISODate | null, today: ISODate) {
  if (!lastWorkDate) return false;
  return daysBetween(lastWorkDate, today) < CRANE_WINDOW_DAYS;
}

export function stageOf(workDays: number, completed: boolean): BuildingStage {
  if (completed) return "completed";
  if (workDays === 0) return "lot";
  if (floorsOf(workDays) === 0) return "frame";
  return "building";
}

export const STAGE_LABEL: Record<BuildingStage, string> = {
  lot: "부지",
  frame: "골조 공사 중",
  building: "공사 중",
  completed: "완공",
};
