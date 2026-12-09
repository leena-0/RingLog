"use client";

import Link from "next/link";
import { Fragment, useState } from "react";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { useCompanyGoalItems, useCompanySummary, useDepartments, useMe } from "@/lib/hooks/queries";
import type { BuildingStage, CompanyGoalItem } from "@/lib/api/types";
import { outfitColor } from "@/lib/customize";

export type GoalScope = "mine" | "team" | "all";

type Status = "ready" | "active" | "completed";

const STATUS: Record<Status, { label: string; dot: string }> = {
  ready: { label: "준비", dot: "bg-[#b8b8ab]" },
  active: { label: "진행 중", dot: "bg-[var(--color-leaf-deep)]" },
  completed: { label: "완공", dot: "bg-[#5b86b8]" },
};

const statusOf = (stage: BuildingStage): Status => (stage === "lot" ? "ready" : stage === "completed" ? "completed" : "active");

const SCOPE_LABEL: Record<GoalScope, string> = { mine: "내 목표", team: "내 팀 목표", all: "전체 목표" };

type Owner = { name: string; outfitId: string | null };
const ownersOf = (item: CompanyGoalItem): Owner[] => item.ownerNames.map((name, i) => ({ name, outfitId: item.ownerOutfitIds[i] ?? null }));
/** 이름 기준으로 겹치는 담당자를 한 번만 남긴다 */
const uniqueOwners = (owners: Owner[]) => [...new Map(owners.map((o) => [o.name, o])).values()].sort((a, b) => a.name.localeCompare(b.name));

/** 회사 상위 목표 아래에 구성원의 하위 목표를 트리로 보여 준다. 다른 사람 목표는 제목·담당자·상태만 공개한다. */
export function AllGoalsOverview({ scope }: { scope: GoalScope }) {
  const me = useMe().data;
  const summaries = useCompanySummary();
  const items = useCompanyGoalItems();
  const [query, setQuery] = useState("");
  const [who, setWho] = useState("");
  const [status, setStatus] = useState<"" | Status>("");
  const [closed, setClosed] = useState<Set<number>>(new Set());

  const scoped = (items.data ?? []).filter((item) => {
    if (scope === "mine") return item.isMine;
    if (scope === "team") return me?.departmentId != null && item.departmentIds.includes(me.departmentId);
    return true;
  });
  const companyDepartments = useDepartments().data ?? [];
  // 전체 목표에서는 아직 목표가 없는 부서도 고를 수 있게 회사 부서를 모두 보여 준다
  const departments = unique([
    ...(scope === "all" ? companyDepartments.map((d) => d.name) : []),
    ...scoped.flatMap((g) => g.departmentNames),
  ]);
  const owners = unique(scoped.flatMap((g) => g.ownerNames));

  if (summaries.isPending || items.isPending) return <Loading />;
  if (summaries.error || items.error || !summaries.data || !items.data) return <ErrorBox error={summaries.error ?? items.error} />;

  const needle = query.trim().toLocaleLowerCase();
  const filtering = Boolean(needle || who || status);
  const [whoKind, whoName] = who.split(":");
  const matches = (item: CompanyGoalItem, parentMatches = false) => {
    const text = `${item.title} ${item.ownerNames.join(" ")} ${item.departmentNames.join(" ")}`.toLocaleLowerCase();
    return (!needle || parentMatches || text.includes(needle))
      && (!who || (whoKind === "dept" ? item.departmentNames.includes(whoName) : item.ownerNames.includes(whoName)))
      && (!status || statusOf(item.stage) === status);
  };

  const groups = summaries.data.map((summary) => {
    const all = scoped.filter((item) => item.companyGoalId === summary.companyGoal.id);
    const parentMatches = !!needle && summary.companyGoal.title.toLocaleLowerCase().includes(needle);
    const children = all.filter((item) => matches(item, parentMatches));
    // 전체 목표에서는 하위 목표가 없는 상위 목표도 보여 준다. 내/팀 목표에서는 관련 있는 것만.
    const visible = children.length > 0 || (scope === "all" && !who && !status && (!needle || parentMatches));
    return { summary, all, children, visible };
  }).filter((g) => g.visible);
  const ungrouped = scoped.filter((item) => item.companyGoalId === null && matches(item));

  const toggle = (id: number) => setClosed((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  const selectClass = "min-h-9 rounded-md border border-[#dcdcd2] bg-[#fffdf9] px-3 text-[13px] text-ink-soft outline-none focus:border-[var(--color-leaf-deep)]";

  return <section aria-label={SCOPE_LABEL[scope]} className="px-5 lg:px-0">
    <div className="mb-4 flex flex-wrap gap-2">
      <label className="sr-only" htmlFor={`goal-search-${scope}`}>목표 검색</label>
      <div className="relative w-full max-w-[220px]">
        <svg aria-hidden="true" viewBox="0 0 20 20" className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-soft"><circle cx="9" cy="9" r="6" fill="none" stroke="currentColor" strokeWidth="2" /><path d="m14 14 4 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
        <input id={`goal-search-${scope}`} type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="목표 검색" className={`${selectClass} w-full pl-8 text-ink`} />
      </div>
      <label className="sr-only" htmlFor={`goal-who-${scope}`}>담당자 및 담당 조직</label>
      <select id={`goal-who-${scope}`} value={who} onChange={(e) => setWho(e.target.value)} className={selectClass}>
        <option value="">담당자 및 담당 조직</option>
        {departments.length > 0 && <optgroup label="담당 조직">{departments.map((name) => <option key={name} value={`dept:${name}`}>{name}</option>)}</optgroup>}
        {owners.length > 0 && <optgroup label="담당자">{owners.map((name) => <option key={name} value={`owner:${name}`}>{name}</option>)}</optgroup>}
      </select>
      <label className="sr-only" htmlFor={`goal-status-${scope}`}>목표 상태</label>
      <select id={`goal-status-${scope}`} value={status} onChange={(e) => setStatus(e.target.value as "" | Status)} className={selectClass}>
        <option value="">목표 상태 선택</option>
        {(Object.keys(STATUS) as Status[]).map((key) => <option key={key} value={key}>{STATUS[key].label}</option>)}
      </select>
    </div>

    <div className="ring-card overflow-x-auto">
      <table className="w-full min-w-[760px] table-fixed text-left text-[13px]">
        <caption className="sr-only">회사 상위 목표와 하위 목표의 담당 조직, 담당자, 진척도</caption>
        <colgroup><col /><col className="w-[140px]" /><col className="w-[140px]" /><col className="w-[150px]" /></colgroup>
        <thead className="border-b border-[#e7e1d2] bg-[#f6f1e6] text-xs text-[#8a7560]">
          <tr><th className="px-6 py-3.5 font-medium">목표</th><th className="px-3 py-3.5 text-center font-medium">담당 조직</th><th className="px-3 py-3.5 text-center font-medium">담당자</th><th className="px-4 py-3.5 font-medium">진척도</th></tr>
        </thead>
        <tbody className="divide-y divide-[#ecece4]">
          {groups.map(({ summary, all, children }) => {
            const id = summary.companyGoal.id;
            const open = filtering || !closed.has(id);
            const done = all.filter((g) => g.stage === "completed").length;
            const parentStatus: Status = all.length === 0 || all.every((g) => g.stage === "lot") ? "ready" : done === all.length ? "completed" : "active";
            const pct = all.length ? Math.round((done / all.length) * 100) : 0;
            return <Fragment key={id}>
              <tr>
                <th scope="row" className="px-3 py-3.5 font-semibold">
                  <button type="button" className="flex min-h-7 w-full items-center gap-2 text-left" aria-expanded={open} aria-label={`${summary.companyGoal.title} 하위 목표 ${open ? "접기" : "펼치기"}`} onClick={() => toggle(id)} disabled={children.length === 0}>
                    <span className={`w-3 text-[10px] text-ink-soft ${children.length === 0 ? "invisible" : ""}`} aria-hidden="true">{open ? "▼" : "▶"}</span>
                    <TargetIcon />
                    <span className="truncate">{summary.companyGoal.title}</span>
                  </button>
                </th>
                <td className="px-3 py-3.5 text-center text-ink-soft">{unique(all.flatMap((g) => g.departmentNames)).join(", ") || "회사"}</td>
                <td className="px-3 py-3.5"><Avatars owners={uniqueOwners(all.flatMap(ownersOf))} /></td>
                <td className="px-4 py-3.5"><Progress status={parentStatus} pct={parentStatus === "active" ? pct : undefined} /></td>
              </tr>
              {open && children.map((item) => <GoalRow key={item.id} item={item} />)}
            </Fragment>;
          })}
          {ungrouped.map((item) => <GoalRow key={item.id} item={item} depth={0} />)}
        </tbody>
      </table>
    </div>

    {groups.length === 0 && ungrouped.length === 0 && <Empty>{filtering ? "조건에 맞는 목표가 없어요." : scope === "mine" ? "아직 등록한 목표가 없어요." : scope === "team" ? "우리 팀이 등록한 목표가 없어요." : "이번 분기 목표가 없어요."}</Empty>}
  </section>;
}

function unique(values: string[]) { return [...new Set(values)].sort(); }

function GoalRow({ item, depth = 1 }: { item: CompanyGoalItem; depth?: number }) {
  const title = <span className="truncate">{item.title}</span>;
  return <tr className="transition-colors hover:bg-[var(--color-leaf-soft)]">
    <th scope="row" className={`py-3.5 pr-3 font-medium ${depth ? "pl-9" : "pl-3"}`}>
      <span className="flex min-h-7 items-center gap-2">
        <span className="w-3 text-center text-[8px] text-ink-soft" aria-hidden="true">●</span>
        <TargetIcon />
        {item.isMine ? <Link href={`/goals/${item.id}`} className="flex min-w-0 items-center gap-1 hover:underline">{title}<span className="text-ink-soft" aria-hidden="true">↗</span></Link> : title}
      </span>
    </th>
    <td className="px-3 py-3.5 text-center text-ink-soft">{item.departmentNames.join(", ") || "—"}</td>
    <td className="px-3 py-3.5"><Avatars owners={ownersOf(item)} /></td>
    <td className="px-4 py-3.5"><Progress status={statusOf(item.stage)} detail={item.stage === "lot" ? undefined : `${item.floors}층`} /></td>
  </tr>;
}

function Progress({ status, pct, detail }: { status: Status; pct?: number; detail?: string }) {
  if (pct !== undefined && pct > 0) {
    return <span className="flex items-center gap-2"><span className="w-9 text-xs tabular-nums">{pct}%</span><span className="h-1 w-16 rounded-full bg-[#e3e6dc]"><span className="block h-full rounded-full bg-[var(--color-leaf-deep)]" style={{ width: `${pct}%` }} /></span></span>;
  }
  return <span className="flex items-center gap-1.5 text-xs">
    <span className={`size-1.5 rounded-[2px] ${STATUS[status].dot}`} aria-hidden="true" />
    {STATUS[status].label}
    {detail && <span className="text-ink-soft">· {detail}</span>}
  </span>;
}

/** 담당자 아바타는 그 사람이 고른 캐릭터 옷 색으로 칠한다 */
function Avatars({ owners }: { owners: Owner[] }) {
  if (owners.length === 0) return <span className="block text-center text-ink-soft">—</span>;
  const shown = owners.slice(0, 3);
  const names = owners.map((o) => o.name).join(", ");
  return <span className="flex justify-center" title={names}>
    <span className="sr-only">{names}</span>
    {shown.map((o, i) => <span key={o.name} aria-hidden="true" className={`grid size-7 place-items-center rounded-full border-2 border-[#fffdf9] text-[10px] font-bold text-ink shadow-[0_1px_2px_rgb(0_0_0/0.08)] ${i ? "-ml-2" : ""}`} style={{ background: outfitColor(o.outfitId) }}>{o.name.slice(-2)}</span>)}
    {owners.length > shown.length && <span aria-hidden="true" className="-ml-2 grid size-7 place-items-center rounded-full border-2 border-[#fffdf9] bg-[#e6e6dc] text-[10px] font-semibold">+{owners.length - shown.length}</span>}
  </span>;
}

function TargetIcon() {
  return <svg aria-hidden="true" viewBox="0 0 16 16" className="size-3.5 shrink-0 text-ink"><circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" strokeWidth="1.6" /><circle cx="8" cy="8" r="3" fill="none" stroke="currentColor" strokeWidth="1.6" /><circle cx="8" cy="8" r="0.9" fill="currentColor" /></svg>;
}
