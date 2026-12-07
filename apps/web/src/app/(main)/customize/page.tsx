"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { CompanyCard } from "@/components/customize/CompanyCard";
import { PasswordCard } from "@/components/customize/PasswordCard";
import { ProfileEditor } from "@/components/customize/ProfileEditor";
import { TopBar } from "@/components/ui/TopBar";
import { api, API_MODE } from "@/lib/api";
import { useMe } from "@/lib/hooks/queries";

export default function CustomizePage() {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useMe();

  return (
    <main>
      <TopBar title="마을 꾸미기" back="/" sub="캐릭터, 나이테 땅, 마을 이름을 언제든 바꿀 수 있어요" />
      <div className="px-5 lg:px-0 pb-6">
        <ProfileEditor mode="edit" />
        {API_MODE === "live" && me.data && <PasswordCard me={me.data} />}
        {API_MODE === "live" && me.data?.role === "admin" && <CompanyCard />}
        <button
          type="button"
          className="mt-8 min-h-11 text-[14px] text-ink-soft underline"
          onClick={async () => {
            await api.logout();
            qc.clear();
            router.replace("/login");
          }}
        >
          {API_MODE === "mock" ? "다른 사용자로 보기" : "로그아웃"}
        </button>
      </div>
    </main>
  );
}
