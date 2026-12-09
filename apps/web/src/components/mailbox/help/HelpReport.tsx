"use client";

import { useState } from "react";
import type { HelpCardDetail, HelpReport as Report, HelpReportRow, HelpTarget } from "@/lib/api/types";
import { useHelpCardActions } from "@/lib/hooks/queries";
import { AgentSteps } from "./AgentSteps";

// 저장할 수 있는 최대 글자 수 (API help_agent와 같은 값)
const ROW_MAX = 300;
const HEADLINE_MAX = 120;
const STEP_MAX = 200;
const STEPS_MAX = 5;
const CHECK_MAX = 200;

type Group = HelpTarget["group"];
type Editing = Group | "guide" | null;

const field = "w-full rounded-lg border border-[#cdd3c4] bg-[#fffdf8] px-3 py-2 text-[14px] leading-6 outline-none focus:border-[var(--color-leaf-deep)]";

/** 문서형 리포트: 왼쪽 목차, 오른쪽 내용과 수정 버튼 */
function Section({ title, onEdit, children }: { title: string; onEdit?: () => void; children: React.ReactNode }) {
  return (
    <section className="grid gap-3 border-b border-[#deded0] py-6 last:border-0 sm:grid-cols-[8rem_1fr] sm:gap-7">
      <h3 className="font-semibold text-[15px]">{title}</h3>
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1 text-[14px] leading-7">{children}</div>
        {onEdit && (
          <button type="button" onClick={onEdit} className="detail-action shrink-0" aria-label={`${title} 수정하기`}>
            수정
          </button>
        )}
      </div>
    </section>
  );
}

function Rows({ rows, empty }: { rows: HelpReportRow[]; empty: string }) {
  if (!rows.length) return <p className="text-ink-soft">{empty}</p>;
  return (
    <dl className="flex flex-col gap-1.5">
      {rows.map((r) => (
        <div key={r.label}>
          <dt className="inline font-semibold">{r.label}</dt>
          <dd className="inline"> · {r.text}</dd>
        </div>
      ))}
    </dl>
  );
}

function Actions({ pending, error, onCancel }: { pending: boolean; error: unknown; onCancel: () => void }) {
  return (
    <>
      {error ? <p role="alert" className="text-[13px] text-pink-deep">{error instanceof Error ? error.message : "저장하지 못했어요"}</p> : null}
      <div className="flex gap-2">
        <button type="button" className="candy candy-white !min-h-10" onClick={onCancel}>취소</button>
        <button type="submit" className="candy candy-mint !min-h-10" disabled={pending}>{pending ? "저장 중…" : "저장"}</button>
      </div>
    </>
  );
}

/** 그 섹션 항목(라벨)마다 한 칸. 비워 두면 그 항목은 빠진다 */
function RowsEditor({ targets, rows, pending, error, onCancel, onSave }: {
  targets: HelpTarget[]; rows: HelpReportRow[]; pending: boolean; error: unknown;
  onCancel: () => void; onSave: (rows: HelpReportRow[]) => void;
}) {
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(targets.map((t) => [t.label, rows.find((r) => r.label === t.label)?.text ?? ""])));
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        onSave(targets.map((t) => ({ label: t.label, text: values[t.label] ?? "" })).filter((r) => r.text.trim()));
      }}
    >
      {targets.map((t) => (
        <label key={t.key} className="flex flex-col gap-1">
          <span className="text-[13px] font-semibold">{t.label}</span>
          <textarea className={`${field} min-h-16 resize-y`} value={values[t.label]} maxLength={ROW_MAX}
            onChange={(e) => setValues((v) => ({ ...v, [t.label]: e.target.value }))} />
        </label>
      ))}
      <p className="text-[12px] text-ink-soft">항목마다 {ROW_MAX}자까지 · 비워 두면 그 항목은 빠져요</p>
      <Actions pending={pending} error={error} onCancel={onCancel} />
    </form>
  );
}

function GuideEditor({ guide, pending, error, onCancel, onSave }: {
  guide: Report["guide"]; pending: boolean; error: unknown;
  onCancel: () => void; onSave: (guide: Report["guide"]) => void;
}) {
  const [headline, setHeadline] = useState(guide.headline);
  const [steps, setSteps] = useState(guide.steps.length ? guide.steps : [""]);
  const [check, setCheck] = useState(guide.check);
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({ headline, steps: steps.filter((s) => s.trim()), check });
      }}
    >
      <label className="flex flex-col gap-1">
        <span className="text-[13px] font-semibold">한 줄 요약</span>
        <input className={field} value={headline} maxLength={HEADLINE_MAX} onChange={(e) => setHeadline(e.target.value)} />
      </label>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-[13px] font-semibold">해 볼 순서 (최대 {STEPS_MAX}개)</legend>
        {steps.map((s, i) => (
          <div key={i} className="flex items-start gap-2">
            <span className="mt-2 w-5 text-right text-[13px] text-ink-soft">{i + 1}.</span>
            <textarea className={`${field} min-h-12 flex-1 resize-y`} value={s} maxLength={STEP_MAX} aria-label={`${i + 1}번째 단계`}
              onChange={(e) => setSteps((all) => all.map((x, j) => (j === i ? e.target.value : x)))} />
            {steps.length > 1 && (
              <button type="button" className="detail-action mt-2 shrink-0" aria-label={`${i + 1}번째 단계 지우기`}
                onClick={() => setSteps((all) => all.filter((_, j) => j !== i))}>지우기</button>
            )}
          </div>
        ))}
        {steps.length < STEPS_MAX && (
          <button type="button" className="detail-action self-start" onClick={() => setSteps((all) => [...all, ""])}>+ 단계 추가</button>
        )}
      </fieldset>
      <label className="flex flex-col gap-1">
        <span className="text-[13px] font-semibold">확인하기</span>
        <input className={field} value={check} maxLength={CHECK_MAX} onChange={(e) => setCheck(e.target.value)} />
      </label>
      <Actions pending={pending} error={error} onCancel={onCancel} />
    </form>
  );
}

/** 카드를 눌렀는데 리포트가 있으면 바로 이 화면. 대화에서 정리한 내용 + 고른 해결 경험 + 해결 가이드. */
export function HelpReport({ card }: { card: HelpCardDetail }) {
  const r = card.report!;
  const { editReport } = useHelpCardActions(card.id);
  const [editing, setEditing] = useState<Editing>(null);
  const open = (next: Editing) => () => { editReport.reset(); setEditing(next); };
  const close = () => setEditing(null);
  const save = (edit: Parameters<typeof editReport.mutate>[0]) => editReport.mutate(edit, { onSuccess: close });
  const targets = (group: Group) => card.targets.filter((t) => t.group === group);

  const rowsSection = (group: Group, title: string, rows: HelpReportRow[], empty: string) => (
    <Section title={title} onEdit={editing ? undefined : open(group)}>
      {editing === group ? (
        <RowsEditor targets={targets(group)} rows={rows} pending={editReport.isPending} error={editReport.error}
          onCancel={close} onSave={(next) => save({ [group]: next })} />
      ) : (
        <Rows rows={rows} empty={empty} />
      )}
    </Section>
  );

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_240px]">
      <div className="min-w-0">
        <div className="border-b border-[#d9d9ca] pb-4"><p className="detail-kicker">SOLUTION GUIDE</p><h2 className="mt-1 text-[22px] font-bold">해결 가이드 리포트</h2><p className="mt-1 text-sm text-ink-soft">대화에서 정리한 상황과 참고한 경험을 한눈에 확인하세요. 내용이 다르면 직접 고칠 수 있어요.</p></div>
        <div>
          {rowsSection("detail", "상세 정보", r.detail, "대화에서 나오지 않았어요")}
          {rowsSection("task", "담당 업무", r.task, "대화에서 나오지 않았어요")}
          {rowsSection("blocker", "막힌 점", r.blocker, card.title)}
          <Section title="참고한 해결">
            {r.solution ? (
              <>
                <p className="font-semibold">{r.solution.title}</p>
                <p>{r.solution.summary}</p>
                <p className="mt-1 text-[12px] text-ink-soft">{r.solution.why} · 이 경험을 남긴 동료 정원에 꽃이 피었어요 🌸</p>
              </>
            ) : (
              <p className="text-ink-soft">맞는 동료 해결 경험이 없어서, 대화한 내용만으로 가이드를 만들었어요.</p>
            )}
          </Section>
          <Section title="해결 가이드" onEdit={editing ? undefined : open("guide")}>
            {editing === "guide" ? (
              <GuideEditor guide={r.guide} pending={editReport.isPending} error={editReport.error} onCancel={close} onSave={(guide) => save({ guide })} />
            ) : (
              <>
                <p className="font-semibold">{r.guide.headline}</p>
                <ol className="mt-1.5 flex list-decimal flex-col gap-1 pl-5">
                  {r.guide.steps.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ol>
                {r.guide.check && <p className="mt-3 border-l-2 border-[#dfbd68] bg-[#f7efd7] px-3 py-2 text-[13px]">확인하기 · {r.guide.check}</p>}
              </>
            )}
          </Section>
        </div>
      </div>
      <details className="h-fit border-t border-[var(--color-leaf-line)] pt-4 lg:border-t-0 lg:border-l lg:pl-6">
        <summary className="cursor-pointer font-semibold text-[15px]">AI가 거친 단계 보기</summary>
        <div className="mt-3">
          <AgentSteps steps={card.steps} />
        </div>
      </details>
    </div>
  );
}
