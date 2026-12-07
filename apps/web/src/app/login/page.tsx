"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { Field, FormError, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { Avatar } from "@/components/ui/Avatar";
import { SproutBadge } from "@/components/village/Sprout";
import { api, API_MODE } from "@/lib/api";
import { keys } from "@/lib/hooks/queries";

/** 백엔드 Slack 로그인·봇 설치 콜백이 /login?error=<code>로 보낸다 (app/routers/auth.py, workspaces.py) */
const SLACK_ERRORS: Record<string, string> = {
  slack_cancelled: "Slack 로그인을 취소했어요.",
  state_mismatch: "로그인 요청이 만료됐어요. 다시 시도해 주세요.",
  slack_failed: "Slack 로그인에 실패했어요. 잠시 후 다시 시도해 주세요.",
  slack_not_configured: "Slack 로그인이 아직 준비되지 않았어요. 이메일로 로그인해 주세요.",
  other_workspace: "RingLog 봇이 설치된 워크스페이스의 Slack 계정으로 로그인해 주세요. 우리 회사에서 처음 쓰면 아래에서 봇을 먼저 설치해 주세요.",
  not_allowed: "게스트나 비활성 Slack 계정은 쓸 수 없어요.",
  inactive: "사용할 수 없는 계정이에요. 관리자에게 문의해 주세요.",
  install_cancelled: "봇 설치를 취소했어요.",
  install_failed: "봇 설치에 실패했어요. 잠시 후 다시 시도해 주세요.",
  enterprise_install: "조직(Enterprise Grid) 전체 설치는 아직 지원하지 않아요. 워크스페이스 하나에 설치해 주세요.",
};

/** Slack 워크스페이스 ID (T...) */
const TEAM_ID = /^[TE][A-Z0-9]{2,30}$/;

export default function LoginPage() {
  return (
    <main className="mx-auto max-w-md min-h-dvh px-6 pt-safe flex flex-col">
      <div className="flex-1 grid place-items-center text-center py-10">
        <div>
          <div className="mx-auto w-fit anim-pop"><SproutBadge size={120} /></div>
          <h1 className="font-[family-name:var(--font-display)] text-[44px] leading-none mt-2">RingLog</h1>
          <p className="mt-3 text-[16px] text-ink-soft leading-relaxed">
            Slack에 쓴 업무일지가<br />내 목표 건물로 자라는 마을
          </p>
        </div>
      </div>
      <div className="pb-safe mb-6 flex flex-col gap-3">
        <Suspense fallback={null}>{API_MODE === "live" ? <LiveLogin /> : <DemoLogin />}</Suspense>
      </div>
    </main>
  );
}

function LiveLogin() {
  const router = useRouter();
  const qc = useQueryClient();
  const params = useSearchParams();
  const slackError = params.get("error");
  const installed = params.get("installed") === "1";
  const team = params.get("team");
  const loginTeam = team && TEAM_ID.test(team) ? team : null;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(slackError ? (SLACK_ERRORS[slackError] ?? SLACK_ERRORS.slack_failed) : null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = await api.emailLogin(email, password);
      qc.clear();
      qc.setQueryData(keys.me, me);
      router.replace("/"); // 가입 정보·온보딩이 남았으면 (main) 레이아웃이 그쪽으로 보낸다
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };

  return (
    <>
      {installed && (
        <p role="status" className="rounded-2xl border-2 border-line bg-white px-4 py-3 text-[14px] leading-relaxed">
          RingLog 봇을 설치했어요. 설치한 Slack 계정으로 시작하면 우리 회사 관리자가 되고, 마을 꾸미기에서 업무일지 채널을 정할 수 있어요.
        </p>
      )}
      <a href={api.slackLoginUrl(loginTeam)} className="candy w-full">Slack으로 시작하기</a>
      <div className="flex items-center gap-3 text-[13px] text-ink-soft my-1" aria-hidden="true">
        <span className="h-px flex-1 bg-line" />또는 이메일 로그인<span className="h-px flex-1 bg-line" />
      </div>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field label="이메일">
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={fieldClass} />
        </Field>
        <Field label="비밀번호">
          <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className={fieldClass} />
        </Field>
        <FormError message={error} />
        <button type="submit" disabled={busy} className="candy candy-white w-full">{busy ? "로그인하는 중" : "이메일로 로그인"}</button>
      </form>
      <p className="text-[13px] text-ink-soft leading-relaxed">
        처음이면 Slack으로 시작해 주세요. 이메일 로그인은 Slack으로 가입한 뒤 마을 꾸미기에서 비밀번호를 정하면 쓸 수 있어요.
      </p>
      <Link href="/forgot-password" className="text-center text-[14px] underline text-ink-soft">비밀번호를 잊었어요</Link>
      <a href={api.slackInstallUrl()} className="text-center text-[14px] underline text-ink-soft">우리 회사 Slack에 RingLog 설치하기</a>
    </>
  );
}

function DemoLogin() {
  const router = useRouter();
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["demoUsers"], queryFn: api.listDemoUsers });

  const pick = async (id: number) => {
    await api.loginAs(id);
    qc.clear();
    router.replace("/");
  };

  return (
    <>
      <p className="text-center text-[14px] text-ink-soft">시연용 사용자를 골라 주세요</p>
      {users.data?.map((u) => (
        <button key={u.id} type="button" onClick={() => pick(u.id)} className="candy candy-white w-full !justify-start">
          <Avatar name={u.name} id={u.id} color={u.color} size={34} />
          <span className="flex-1 text-left">{u.name}</span>
          <span className="text-[12px] text-ink-soft font-[family-name:var(--font-body)]">{u.slackUserId ? "Slack 연결됨" : "Slack 미연결"}</span>
        </button>
      ))}
      <Link href="/demo" className="text-center text-[14px] underline text-ink-soft mt-1">시연 도구: Slack 일지 올려 보기</Link>
    </>
  );
}
