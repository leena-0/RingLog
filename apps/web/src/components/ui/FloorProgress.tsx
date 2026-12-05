import { DAYS_PER_FLOOR } from "@/lib/rules";

/** 다음 층까지 벽돌 5칸 */
export function FloorProgress({ workDays }: { workDays: number }) {
  const filled = workDays % DAYS_PER_FLOOR;
  return (
    <div className="flex gap-1.5" role="img" aria-label={`다음 층까지 ${DAYS_PER_FLOOR - filled}작업일`}>
      {Array.from({ length: DAYS_PER_FLOOR }, (_, i) => (
        <span key={i} className={`h-4 flex-1 rounded-md border-2 ${i < filled ? "bg-pink border-pink-deep" : "bg-paper border-line border-dashed"}`} />
      ))}
    </div>
  );
}
