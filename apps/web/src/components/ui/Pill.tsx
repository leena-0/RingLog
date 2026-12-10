import clsx from "clsx";
import type { ReactNode } from "react";

const TONES = {
  pink: "bg-pink-soft text-ink",
  mint: "bg-mint-soft text-ink",
  lemon: "bg-lemon-soft text-ink",
  lavender: "bg-lavender-soft text-ink",
  sky: "bg-sky-soft text-ink",
  gray: "bg-[#F1ECF2] text-ink-soft",
} as const;

export type Tone = keyof typeof TONES;

/** wrap: 긴 글(KPI 설명 등)을 칸 안에서 줄바꿈한다. 기본은 한 줄 */
export function Pill({ tone = "gray", children, className, wrap = false }: { tone?: Tone; children: ReactNode; className?: string; wrap?: boolean }) {
  return (
    <span className={clsx("inline-flex items-center gap-1 px-2.5 py-0.5 text-[12px] font-[family-name:var(--font-display)]", wrap ? "max-w-full whitespace-normal break-keep [overflow-wrap:anywhere] rounded-[10px] leading-snug" : "whitespace-nowrap rounded-full", TONES[tone], className)}>
      {children}
    </span>
  );
}
