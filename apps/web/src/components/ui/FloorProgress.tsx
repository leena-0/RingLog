import { DAYS_PER_FLOOR } from "@/lib/rules";

/** 다음 층까지 벽돌 5칸. 채운 칸은 Ringtopia 잎새 초록(마을·목표 상세와 같은 계열), 빈 칸은 점선 */
export function FloorProgress({ workDays }: { workDays: number }) {
  const filled = workDays % DAYS_PER_FLOOR;
  return (
    <div className="flex gap-1.5" role="img" aria-label={`다음 층까지 ${DAYS_PER_FLOOR - filled}작업일`}>
      {Array.from({ length: DAYS_PER_FLOOR }, (_, i) => (
        <span
          key={i}
          className={`h-4 flex-1 rounded-md border-2 ${
            i < filled
              ? "border-[var(--color-leaf-deep)] bg-[var(--color-leaf-base)] shadow-[inset_0_1px_0_rgba(255,255,255,.45)]"
              : "border-dashed border-[#d4d9ca] bg-[#fbfaf5]"
          }`}
        />
      ))}
    </div>
  );
}
