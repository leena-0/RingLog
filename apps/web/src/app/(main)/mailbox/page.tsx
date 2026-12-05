"use client";

import clsx from "clsx";
import { useState } from "react";
import { HelpBox } from "@/components/mailbox/HelpBox";
import { PendingLinks } from "@/components/mailbox/PendingLinks";
import { WeeklyReportCard } from "@/components/mailbox/WeeklyReportCard";
import { TopBar } from "@/components/ui/TopBar";
import { useHelpRequests, usePendingLinks } from "@/lib/hooks/queries";

const TABS = [
  { id: "confirm", label: "확인 필요" },
  { id: "help", label: "도움" },
  { id: "news", label: "소식" },
] as const;

export default function MailboxPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("confirm");
  const pending = usePendingLinks();
  const help = useHelpRequests();
  const counts = {
    confirm: pending.data?.length ?? 0,
    help: help.data?.filter((h) => h.direction === "received" && h.status === "pending").length ?? 0,
    news: 0,
  };

  return (
    <main>
      <TopBar title="우체통" />
      <div role="tablist" aria-label="우체통 종류" className="mx-5 lg:mx-0 lg:max-w-xl mb-4 grid grid-cols-3 gap-1 rounded-full bg-paper/80 p-1 border-2 border-line">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={clsx("min-h-11 rounded-full font-[family-name:var(--font-display)] text-[15px]", tab === t.id ? "bg-pink text-ink" : "text-ink-soft")}
          >
            {t.label}
            {counts[t.id] > 0 && <span className="ml-1 rounded-full bg-ink px-1.5 text-[11px] text-white">{counts[t.id]}</span>}
          </button>
        ))}
      </div>
      <div role="tabpanel" className="px-5 lg:px-0 lg:max-w-2xl">
        {tab === "confirm" && <PendingLinks />}
        {tab === "help" && <HelpBox />}
        {tab === "news" && <WeeklyReportCard />}
      </div>
    </main>
  );
}
