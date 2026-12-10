"use client";

import { useState } from "react";
import type { HelpCardDetail, HelpReport as Report, HelpReportRow, HelpTarget } from "@/lib/api/types";
import { useHelpCardActions } from "@/lib/hooks/queries";
import { Agent } from "@/components/ui/Agent";

// 저장할 수 있는 최대 글자 수 (API help_agent와 같은 값)
const ROW_MAX = 300;
const HEADLINE_MAX = 120;
const STEP_MAX = 200;
const STEPS_MAX = 5;
const CHECK_MAX = 200;

type Group = HelpTarget["group"];
type Editing = Group | "guide" | null;

const field = "w-full rounded-lg border border-[#cdd3c4] bg-[#fffdf8] px-3 py-2 text-[14px] leading-6 outline-none focus:border-[var(--color-leaf-deep)]";

/** 번호 동그라미: 해결 경험 고르기 칸의 번호와 같은 연한 갈색 */
function Num({ n, small = false }: { n: number; small?: boolean }) {
  return (
    <span aria-hidden="true" className={small
      ? "mt-1 grid size-5 shrink-0 place-items-center rounded-full bg-[#ecd6b2] text-[11px] font-extrabold leading-none text-[#7a5636]"
      : "grid size-6 shrink-0 place-items-center rounded-full bg-[#ecd6b2] text-[12px] font-extrabold leading-none text-[#7a5636]"}>{n}</span>
  );
}

/** 문서형 리포트 한 칸: 왼쪽 번호와 제목, 오른쪽 내용과 수정 버튼 */
function Section({ n, title, onEdit, children }: { n: number; title: string; onEdit?: () => void; children: React.ReactNode }) {
  return (
    <section className="grid gap-3 border-b border-[#efe6d4] py-6 first:pt-2 last:border-0 last:pb-0 sm:grid-cols-[9rem_1fr] sm:gap-7">
      <h3 className="flex items-center gap-2 text-[15px] font-bold text-[#3b3226] sm:items-start"><Num n={n} />{title}</h3>
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1 text-[14px] leading-7 text-[#3b3226]">{children}</div>
        {onEdit && (
          <button type="button" onClick={onEdit} className="candy candy-white candy-sm shrink-0" aria-label={`${title} 수정하기`}>
            수정
          </button>
        )}
      </div>
    </section>
  );
}

function Rows({ rows, empty }: { rows: HelpReportRow[]; empty: string }) {
  if (!rows.length) return <p className="text-[#8a7a64]">{empty}</p>;
  return (
    <dl className="flex flex-col gap-2">
      {rows.map((r) => (
        <div key={r.label}>
          <dt className="inline font-bold text-[#7a5636]">{r.label}</dt>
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
        <button type="button" className="candy candy-white" onClick={onCancel}>취소</button>
        <button type="submit" className="candy candy-wood" disabled={pending}>{pending ? "저장 중…" : "저장"}</button>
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

/** 단계 이름별 작은 그림. 모르는 이름이면 체크 표시 */
const STEP_ICON: Record<string, string> = {
  "대화 시작": "M4 5.5h16v10H9l-5 4z",
  "상황 정리": "M6 4h12v16H6zM9 8.5h6M9 12h6M9 15.5h4",
  "동료 해결 경험 검색": "M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13zM15.5 15.5 20 20",
  "해결 경험 정리": "M5 6h14M5 12h14M5 18h9",
  "꽃 피우기": "M12 6.5a2 2 0 1 1 0 4 2 2 0 0 1 0-4zM12 6.5c-.5-2.2 1.5-3.4 2.7-2.2 1.1 1.1.4 3-1.4 3.8M14 9c2.2.2 2.9 2.4 1.4 3.2-1.3.8-2.9-.2-3.3-1.8M10 9c-2.2.2-2.9 2.4-1.4 3.2 1.3.8 2.9-.2 3.3-1.8M12 6.5c.5-2.2-1.5-3.4-2.7-2.2-1.1 1.1-.4 3 1.4 3.8M12 10.5V20M12 17c-1.6-1.4-3.2-1.4-4.2-.9",
  "해결 가이드 작성": "M5 19l1-4L16 5l3 3L9 18zM14 7l3 3",
};

/** 리포트 옆 '링링이가 거친 단계': 무엇을 보고 어떻게 판단했는지 처음부터 펼쳐서 시간 순서대로 보여 준다 */
function RingringSteps({ steps }: { steps: HelpCardDetail["steps"] }) {
  if (!steps.length) return null;
  return (
    <aside aria-labelledby="ringring-steps-title" className="ringring-steps lg:sticky lg:top-4">
      <header className="flex items-center gap-3 border-b border-[#efe6d4] pb-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-full bg-[#fff4e2] ring-1 ring-[#ecd6b2]"><Agent pose="avatar" size={36} /></span>
        <div className="min-w-0">
          <h2 id="ringring-steps-title" className="text-[15px] font-bold text-[#3b3226]">링링이가 거친 단계</h2>
          <p className="text-[12.5px] text-[#8a7a64]">이 리포트를 이렇게 만들었어요</p>
        </div>
      </header>
      <ol className="ringring-timeline">
        {steps.map((st, i) => (
          <li key={i} className="ringring-timeline-item">
            <span className="ringring-timeline-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" className="size-[15px]" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <path d={STEP_ICON[st.name] ?? "M5 12.5l4.5 4.5L19 7.5"} />
              </svg>
            </span>
            <div className="min-w-0 pb-4">
              <p className="text-[13.5px] font-bold text-[#3b3226]"><span className="sr-only">{i + 1}단계 </span>{st.name}</p>
              <p className="mt-0.5 text-[12.5px] leading-5 text-[#6b5a46] break-keep">{st.detail}</p>
            </div>
          </li>
        ))}
      </ol>
    </aside>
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

  const rowsSection = (n: number, group: Group, title: string, rows: HelpReportRow[], empty: string) => (
    <Section n={n} title={title} onEdit={editing ? undefined : open(group)}>
      {editing === group ? (
        <RowsEditor targets={targets(group)} rows={rows} pending={editReport.isPending} error={editReport.error}
          onCancel={close} onSave={(next) => save({ [group]: next })} />
      ) : (
        <Rows rows={rows} empty={empty} />
      )}
    </Section>
  );

  return (
    // 흰 카드 안에 문서처럼: 제목 → 번호 붙은 칸 다섯 개. 오른쪽(좁은 화면은 아래)에 링링이가 거친 단계
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_280px] lg:items-start">
      <article className="min-w-0 rounded-[22px] border border-[#ebe3d2] bg-white p-5 shadow-[0_8px_24px_-16px_rgb(120_90_50_/_0.28)] sm:p-8">
        <header className="border-b border-[#efe6d4] pb-5">
          <h2 className="text-[22px] font-bold text-[#3b3226]">해결 가이드 리포트</h2>
          <p className="mt-1 text-[13.5px] leading-6 text-[#6b5a46]">대화에서 정리한 상황과 참고한 경험을 한눈에 확인하세요. 내용이 다르면 직접 고칠 수 있어요.</p>
        </header>
        <div className="pt-6">
          {rowsSection(1, "detail", "상세 정보", r.detail, "대화에서 나오지 않았어요")}
          {rowsSection(2, "task", "담당 업무", r.task, "대화에서 나오지 않았어요")}
          {rowsSection(3, "blocker", "막힌 점", r.blocker, card.title)}
          <Section n={4} title="참고한 해결">
            {r.solution ? (
              <>
                <p className="font-bold">{r.solution.title}</p>
                <p>{r.solution.summary}</p>
                <p className="mt-1 text-[12.5px] text-[#8a7a64]">{r.solution.why} · 이 경험을 남긴 동료 정원에 꽃이 피었어요 🌸</p>
              </>
            ) : (
              <p className="text-[#8a7a64]">맞는 동료 해결 경험이 없어서, 대화한 내용만으로 가이드를 만들었어요.</p>
            )}
          </Section>
          <Section n={5} title="해결 가이드" onEdit={editing ? undefined : open("guide")}>
            {editing === "guide" ? (
              <GuideEditor guide={r.guide} pending={editReport.isPending} error={editReport.error} onCancel={close} onSave={(guide) => save({ guide })} />
            ) : (
              <>
                <p className="font-bold">{r.guide.headline}</p>
                <ol className="mt-2 flex flex-col gap-2">
                  {r.guide.steps.map((s, i) => (
                    <li key={i} className="flex gap-2.5"><Num n={i + 1} small /><span className="min-w-0 flex-1">{s}</span></li>
                  ))}
                </ol>
                {r.guide.check && (
                  <p className="mt-4 rounded-xl bg-[var(--color-leaf-soft)] px-4 py-2.5 text-[13.5px] text-[var(--color-leaf-ink)]">
                    <strong className="font-bold">확인하기</strong> · {r.guide.check}
                  </p>
                )}
              </>
            )}
          </Section>
        </div>
      </article>
      <RingringSteps steps={card.steps} />
    </div>
  );
}
