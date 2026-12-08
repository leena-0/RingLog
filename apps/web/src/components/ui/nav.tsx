import type { ReactNode } from "react";

/** 모바일 탭바와 PC 사이드바가 같이 쓰는 메뉴 */
export const NAV: { href: string; label: string; icon: ReactNode }[] = [
  { href: "/", label: "마을", icon: <path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z" /> },
  { href: "/goals", label: "목표", icon: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="4" /><circle cx="12" cy="12" r="0.6" /></> },
  { href: "/help", label: "도움", icon: <><circle cx="12" cy="12" r="8.5" /><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6" /><circle cx="12" cy="16.9" r="0.4" /></> },
  { href: "/mailbox", label: "우체통", icon: <><rect x="3" y="6" width="18" height="13" rx="4" /><path d="M3 9l9 5 9-5" /></> },
  { href: "/company", label: "회사 목표", icon: <path d="M5 20V11M12 20V5M19 20v-6" /> },
];

export const isActive = (href: string, path: string) => (href === "/" ? path === "/" : path.startsWith(href));
