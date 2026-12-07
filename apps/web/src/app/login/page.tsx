"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Avatar } from "@/components/ui/Avatar";
import { SproutBadge } from "@/components/village/Sprout";
import { api, API_MODE } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const qc = useQueryClient();
  // live 모드는 백엔드가 시연용 로그인(DEV_LOGIN=true)을 켰을 때만 사용자 목록이 온다
  const users = useQuery({ queryKey: ["demoUsers"], queryFn: api.listDemoUsers });
  const demoUsers = users.data ?? [];

  const pick = async (id: number) => {
    await api.loginAs(id);
    qc.clear();
    router.replace("/");
  };

  return (
    <main className="mx-auto max-w-md min-h-dvh px-6 pt-safe flex flex-col">
      <div className="flex-1 grid place-items-center text-center">
        <div>
          <div className="mx-auto w-fit anim-pop"><SproutBadge size={120} /></div>
          <h1 className="font-[family-name:var(--font-display)] text-[44px] leading-none mt-2">RingLog</h1>
          <p className="mt-3 text-[16px] text-ink-soft leading-relaxed">
            Slack에 쓴 업무일지가<br />내 목표 건물로 자라는 마을
          </p>
        </div>
      </div>

      <div className="pb-safe mb-6 flex flex-col gap-3">
        {API_MODE === "live" && <a href={api.slackLoginUrl()} className="candy w-full">Slack으로 시작하기</a>}
        {demoUsers.length > 0 && (
          <>
            <p className="text-center text-[14px] text-ink-soft">시연용 사용자를 골라 주세요</p>
            {demoUsers.map((u) => (
              <button key={u.id} type="button" onClick={() => pick(u.id)} className="candy candy-white w-full !justify-start">
                <Avatar name={u.name} id={u.id} color={u.color} size={34} />
                <span className="flex-1 text-left">{u.name}</span>
                <span className="text-[12px] text-ink-soft font-[family-name:var(--font-body)]">{u.slackUserId ? "Slack 연결됨" : "Slack 미연결"}</span>
              </button>
            ))}
            {API_MODE === "mock" && <Link href="/demo" className="text-center text-[14px] underline text-ink-soft mt-1">시연 도구: Slack 일지 올려 보기</Link>}
          </>
        )}
      </div>
    </main>
  );
}
