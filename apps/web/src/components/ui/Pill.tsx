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

export function Pill({ tone = "gray", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-[family-name:var(--font-display)] whitespace-nowrap", TONES[tone], className)}>
      {children}
    </span>
  );
}
