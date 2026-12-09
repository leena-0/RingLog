"use client";

import clsx from "clsx";
import { useState } from "react";
import { MailboxReports } from "@/components/mailbox/MailboxReports";
import { PendingLinks } from "@/components/mailbox/PendingLinks";
import { WeeklyReportCard } from "@/components/mailbox/WeeklyReportCard";
import { TopBar } from "@/components/ui/TopBar";
import { useMailboxReports, usePendingLinks } from "@/lib/hooks/queries";

const TABS = [
  { id: "confirm", label: "확인 필요" },
  { id: "news", label: "소식" },
] as const;

export default function MailboxPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("confirm");
  const pending = usePendingLinks();
  const reports = useMailboxReports();
  const counts = { confirm: pending.data?.length ?? 0, news: reports.data?.filter((r) => !r.readAt).length ?? 0 };

  return (
    <main>
      <TopBar title="우체통" icon="mailbox" kicker="MAILBOX" sub="확인이 필요한 일지와 도착한 리포트를 살펴보세요." />
      <div role="tablist" aria-label="우체통 종류" className="mx-5 lg:mx-0 mb-6 flex gap-7 border-b border-[#d9d9ca]">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={clsx("-mb-px flex min-h-12 items-center gap-1 border-b-2 px-1 text-[15px] font-semibold transition-colors", tab === t.id ? "border-[var(--color-leaf-deep)] text-[#3f4035]" : "border-transparent text-ink-soft hover:text-[#3f4035]")}
          >
            {t.label}
            {counts[t.id] > 0 && <span className="ml-1 rounded-md bg-[var(--color-leaf-soft)] px-1.5 text-[11px] text-[var(--color-leaf-ink)]">{counts[t.id]}</span>}
          </button>
        ))}
      </div>
      <div role="tabpanel" className="px-5 lg:px-0">
        {tab === "confirm" && <PendingLinks />}
        {tab === "news" && (
          <div className="flex flex-col gap-7">
            <MailboxReports />
            <WeeklyReportCard />
          </div>
        )}
      </div>
    </main>
  );
}
