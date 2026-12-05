import clsx from "clsx";
import type { HTMLAttributes } from "react";

/** 둥글고 폭신한 카드 */
export function Card({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={clsx("rounded-[var(--radius-blob)] bg-paper border-2 border-line shadow-[var(--shadow-soft)] p-4", className)}
      {...rest}
    />
  );
}
