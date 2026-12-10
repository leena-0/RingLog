"use client";

import { useSyncExternalStore } from "react";

/**
 * 처음 온 사람을 위한 링링이 안내 투어. 지금 몇 번째 단계인지를 사람마다 브라우저에 저장한다.
 * 값이 없으면 투어를 하지 않는다 (예전부터 쓰던 사람에게는 뜨지 않는다).
 * 온보딩을 마치거나 계정 화면에서 '다시 보기'를 누를 때만 0단계로 시작한다.
 */
const key = (userId: number) => `ringtopia-tour:${userId}`;
/** 같은 탭 안에서 투어를 다시 시작했다고 알린다 (localStorage의 storage 이벤트는 다른 탭에만 간다) */
export const TOUR_EVENT = "ringtopia-tour";
/** 안내 투어가 우체통 화면에 열어 둘 탭을 알린다 (detail: "confirm" | "news") */
export const MAILBOX_TAB_EVENT = "ringtopia-mailbox-tab";

export function tourStep(userId: number): number | null {
  try {
    const v = window.localStorage.getItem(key(userId));
    return v === null ? null : Number(v);
  } catch {
    return null;
  }
}

export function setTourStep(userId: number, step: number | null) {
  try {
    if (step === null) window.localStorage.removeItem(key(userId));
    else window.localStorage.setItem(key(userId), String(step));
  } catch {
    /* 저장소를 못 쓰면 이번 화면에서만 */
  }
  window.dispatchEvent(new Event(TOUR_EVENT));
}

export const startTour = (userId: number) => setTourStep(userId, 0);

/** 지금 투어 단계 (없으면 null). 다른 화면·다른 탭에서 바꿔도 바로 따라온다 */
export function useTourStep(userId: number | undefined): number | null {
  return useSyncExternalStore(
    (on) => {
      window.addEventListener(TOUR_EVENT, on);
      window.addEventListener("storage", on);
      return () => { window.removeEventListener(TOUR_EVENT, on); window.removeEventListener("storage", on); };
    },
    () => (userId === undefined ? null : tourStep(userId)),
    () => null,
  );
}
