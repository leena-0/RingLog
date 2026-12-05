import type { ISODate } from "./api/types";

const DOW = ["일", "월", "화", "수", "목", "금", "토"];

/** "12/5 (금)" */
export function shortDate(d: ISODate) {
  const date = new Date(d + "T00:00:00Z");
  return `${date.getUTCMonth() + 1}/${date.getUTCDate()} (${DOW[date.getUTCDay()]})`;
}

export const percent = (v: number) => `${Math.round(v * 100)}%`;
