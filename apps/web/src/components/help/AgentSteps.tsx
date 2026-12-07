import type { HelpStep } from "@/lib/api/types";

/** 에이전트가 거친 단계. 무엇을 보고 어떻게 판단했는지 그대로 보여 준다. */
export function AgentSteps({ steps, running }: { steps: HelpStep[]; running?: string }) {
  if (!steps.length && !running) return null;
  return (
    <ol className="flex flex-col gap-1.5 text-[13px]" aria-label="AI가 한 일">
      {steps.map((s, i) => (
        <li key={i} className="flex gap-2">
          <span aria-hidden="true" className="mt-0.5 grid size-4 shrink-0 place-items-center rounded-full bg-mint-deep text-[10px] text-white">
            ✓
          </span>
          <span>
            <span className="font-semibold">{s.name}</span>
            <span className="text-ink-soft"> — {s.detail}</span>
          </span>
        </li>
      ))}
      {running && (
        <li className="flex gap-2" role="status">
          <span aria-hidden="true" className="mt-0.5 size-4 shrink-0 animate-spin rounded-full border-2 border-mint border-t-transparent" />
          <span className="text-ink-soft">{running}</span>
        </li>
      )}
    </ol>
  );
}
