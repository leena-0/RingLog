"use client";

import clsx from "clsx";
import { useEffect, useState } from "react";
import { MailboxNews } from "@/components/mailbox/MailboxNews";
import { PendingLinks } from "@/components/mailbox/PendingLinks";
import { TopBar } from "@/components/ui/TopBar";
import { useMailboxNews, usePendingLinks } from "@/lib/hooks/queries";
import { MAILBOX_TAB_EVENT } from "@/lib/tour";

const TABS = [
  { id: "confirm", label: "확인 필요" },
  { id: "news", label: "소식" },
] as const;

export default function MailboxPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("confirm");
  const pending = usePendingLinks();
  const news = useMailboxNews();
  // 안내 투어가 '확인 필요'·'소식' 탭을 차례로 열어 보여 준다
  useEffect(() => {
    const onTab = (e: Event) => {
      const id = (e as CustomEvent<string>).detail;
      if (TABS.some((t) => t.id === id)) setTab(id as (typeof TABS)[number]["id"]);
    };
    window.addEventListener(MAILBOX_TAB_EVENT, onTab);
    return () => window.removeEventListener(MAILBOX_TAB_EVENT, onTab);
  }, []);
  const counts = { confirm: pending.data?.length ?? 0, news: news.data?.filter((n) => !n.read).length ?? 0 };

  return (
    <main>
      <TopBar title="우체통" icon="mailbox" kicker="MAILBOX" sub="확인이 필요한 일지와 도착한 리포트·꽃 소식을 살펴보세요." />
      <div className="mx-5 mb-6 lg:mx-0"><div role="tablist" aria-label="우체통 종류" className="ring-tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            id={`mailbox-tab-${t.id}`}
            aria-controls="mailbox-panel"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className="ring-tab inline-flex items-center gap-1.5"
          >
            {t.label}
            {counts[t.id] > 0 && <span className={clsx("mailbox-count", t.id === "confirm" ? "is-alert" : "is-new")}>{counts[t.id]}</span>}
          </button>
        ))}
      </div></div>
      <div id="mailbox-panel" role="tabpanel" aria-labelledby={`mailbox-tab-${tab}`} className="px-5 lg:px-0">
        {tab === "confirm" && <PendingLinks />}
        {tab === "news" && <MailboxNews />}
      </div>
    </main>
  );
}
