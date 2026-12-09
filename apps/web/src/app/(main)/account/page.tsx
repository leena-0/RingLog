"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { FormError, messageOf } from "@/components/auth/AuthShell";
import { PaintedBadge } from "@/components/village/ArtSprite";
import { CompanyCard } from "@/components/customize/CompanyCard";
import { Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { API_MODE, api } from "@/lib/api";
import type { Department, Me } from "@/lib/api/types";
import { outfitColor } from "@/lib/customize";
import { startTour } from "@/lib/tour";
import { keys, useDepartments, useMe } from "@/lib/hooks/queries";

export default function AccountPage() {
  const { data: me } = useMe();
  const departments = useDepartments();
  const qc = useQueryClient();
  const router = useRouter();
  if (!me) return <Loading />;

  const logout = async () => {
    await api.logout();
    qc.clear();
    router.replace("/login");
  };

  return (
    <main>
      <TopBar title="내 계정" back="/" sub="내 정보와 소속을 관리해요" />
      <div className="mx-auto grid w-full max-w-4xl gap-5 px-5 lg:grid-cols-[280px_minmax(0,1fr)] lg:px-0">
        <aside className="ring-card flex flex-col items-center p-6 text-center">
          <span className="grid size-28 place-items-center rounded-full" style={{ background: `color-mix(in srgb, ${outfitColor(me.profile?.outfitId)} 32%, #fffdf8)` }}>
            <PaintedBadge person={me.profile?.personId} kind={me.profile?.characterId} outfitId={me.profile?.outfitId} size={96} />
          </span>
          <p className="mt-4 text-xl font-bold">{me.name}</p>
          <p className="mt-1 text-sm text-ink-soft">{me.profile?.villageName || `${me.name}의 마을`}</p>
          {me.role === "admin" && <span className="mt-3 rounded-full bg-[#f3e3c4] px-3 py-1 text-xs font-bold text-[#8a5f42]">관리자</span>}
          <Link href="/customize" className="candy candy-white mt-5 w-full">아바타와 마을 꾸미기</Link>
          <button type="button" className="candy candy-white mt-2 w-full" onClick={() => { startTour(me.id); router.push("/"); }}>링링이 안내 다시 보기</button>
        </aside>

        <div className="space-y-5">
          <section className="ring-card p-6" aria-labelledby="account-basic">
            <p className="detail-kicker">ACCOUNT</p>
            <h2 id="account-basic" className="detail-section-title mt-1">기본 정보</h2>
            <dl className="mt-4 divide-y divide-[#eee8da] text-sm">
              <Row label="이름" value={me.name} />
              <Row label="이메일" value={me.email} />
              <Row label="회사" value={me.company?.name} />
            </dl>
            <p className="mt-3 text-xs text-ink-soft">이름·이메일·회사는 Slack 계정에서 가져와요.</p>
          </section>

          {departments.data
            ? <WorkForm key={`${me.departmentId}-${me.jobTitle}`} me={me} departments={departments.data} />
            : <section className="ring-card p-6"><Loading /></section>}

          {me.role === "admin" && (
            <section className="ring-card p-6" aria-labelledby="account-admin">
              <p className="detail-kicker">ADMIN</p>
              <h2 id="account-admin" className="detail-section-title mt-1">회사 관리</h2>
              <p className="mt-2 text-sm text-ink-soft">회사 상위 목표와 업무일지 채널을 관리해요. 다른 사람의 기록은 볼 수 없어요.</p>
              <Link href="/admin/goals" className="candy candy-white mt-4">상위 목표 관리</Link>
              {API_MODE === "live" && <div className="mt-5"><CompanyCard /></div>}
            </section>
          )}
        </div>
      </div>
      {/* 로그아웃은 두 칸 아래에 따로 둬서 왼쪽·오른쪽 카드 높이가 같게 끝난다 */}
      <div className="mx-auto mt-4 flex w-full max-w-4xl justify-end px-5 lg:px-0">
        <button type="button" className="text-sm font-semibold text-ink-soft underline underline-offset-4 hover:text-ink" onClick={logout}>로그아웃</button>
      </div>
    </main>
  );
}

function Row({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="truncate font-semibold">{value || "미등록"}</dd>
    </div>
  );
}

/** 부서와 직무는 직접 고칠 수 있다. 동의는 가입 때 이미 했으므로 그대로 둔다. */
function WorkForm({ me, departments }: { me: Me; departments: Department[] }) {
  const qc = useQueryClient();
  const [departmentId, setDepartmentId] = useState(me.departmentId ?? departments[0]?.id ?? 0);
  const [jobTitle, setJobTitle] = useState(me.jobTitle ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const dirty = departmentId !== me.departmentId || jobTitle.trim() !== (me.jobTitle ?? "");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const next = await api.saveSignup({ departmentId, jobTitle: jobTitle.trim() || null, consent: true });
      qc.setQueryData(keys.me, next);
      setSaved(true);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const inputClass = "cozy-field !min-h-11 !text-[15px]";

  return (
    <form className="ring-card p-6" aria-labelledby="account-work" onSubmit={submit}>
      <p className="detail-kicker">WORK</p>
      <h2 id="account-work" className="detail-section-title mt-1">소속과 직무</h2>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <label className="flex flex-col gap-1.5">
          <span className="cozy-label">부서</span>
          <select className={inputClass} value={departmentId} onChange={(e) => { setDepartmentId(Number(e.target.value)); setSaved(false); }}>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="cozy-label">직무</span>
          <input className={inputClass} value={jobTitle} maxLength={60} placeholder="예: 인사 담당" onChange={(e) => { setJobTitle(e.target.value); setSaved(false); }} />
        </label>
      </div>
      <div className="mt-5 flex items-center justify-end gap-3">
        <FormError message={error} />
        {saved && !dirty && <span role="status" className="text-sm text-[var(--color-leaf-deep)]">저장했어요</span>}
        <button type="submit" className="candy candy-wood" disabled={!dirty || busy || !departmentId}>{busy ? "저장 중…" : "저장"}</button>
      </div>
    </form>
  );
}
