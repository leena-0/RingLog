"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { AuthShell, messageOf } from "@/components/auth/AuthShell";
import { Loading } from "@/components/ui/States";
import { api } from "@/lib/api";
import { keys } from "@/lib/hooks/queries";

/** 인증 메일의 링크(/verify-email?token=...)가 여는 화면. 인증되면 바로 로그인된다. */
export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<Loading label="인증하는 중" />}>
      <VerifyEmail />
    </Suspense>
  );
}

function VerifyEmail() {
  const router = useRouter();
  const qc = useQueryClient();
  const token = useSearchParams().get("token");
  const [error, setError] = useState<string | null>(token ? null : "인증 링크가 올바르지 않아요.");
  const started = useRef(false); // 링크는 한 번만 쓸 수 있어서 개발 모드의 effect 두 번 실행을 막는다

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    api
      .verifyEmail(token)
      .then((me) => {
        qc.clear();
        qc.setQueryData(keys.me, me);
        router.replace(me.signedUp ? "/" : "/signup");
      })
      .catch((e) => setError(messageOf(e)));
  }, [token, qc, router]);

  if (!error) return <Loading label="인증하는 중" />;
  return (
    <AuthShell title="인증하지 못했어요" subtitle={error}>
      <Link href="/signup" className="candy w-full">다시 가입하기</Link>
      <Link href="/login" className="candy candy-white w-full">로그인 화면으로</Link>
    </AuthShell>
  );
}
