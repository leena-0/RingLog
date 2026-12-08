"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Field, FormError, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { Card } from "@/components/ui/Card";
import { api } from "@/lib/api";
import type { CompanySettings } from "@/lib/api/types";

const KEY = ["companySettings"];

/**
 * 관리자만: 우리 회사(Slack 워크스페이스)의 봇 설치 상태와 업무일지 채널.
 * 다른 사람의 일지·리포트를 보는 권한은 아니다.
 */
export function CompanyCard() {
  const settings = useQuery({ queryKey: KEY, queryFn: api.companySettings });
  if (!settings.data) return null;
  return <CompanyForm key={settings.data.journalChannelId ?? ""} company={settings.data} />;
}

function CompanyForm({ company }: { company: CompanySettings }) {
  const qc = useQueryClient();
  const [channel, setChannel] = useState(company.journalChannelId ?? "");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      qc.setQueryData(KEY, await api.saveCompanySettings({ journalChannelId: channel.trim() || null }));
      setDone(true);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mt-8">
      <h2 className="font-[family-name:var(--font-display)] text-[18px]">회사 설정 (관리자)</h2>
      <p className="mt-1 text-[14px] text-ink-soft">
        {company.name}
        {company.slackTeamDomain && ` · ${company.slackTeamDomain}.slack.com`}
      </p>
      <p className="mt-3 text-[14px]">
        {company.botInstalled ? "Ringtopia 봇이 설치돼 있어요." : "아직 봇이 설치되지 않아 업무일지를 받을 수 없어요."}{" "}
        <a href={company.installUrl} className="underline text-ink-soft">
          {company.botInstalled ? "다시 설치" : "봇 설치하기"}
        </a>
      </p>
      <form onSubmit={submit} className="mt-3 flex flex-col gap-3">
        <Field label="업무일지 채널 ID" hint="채널 이름 클릭 → 맨 아래 채널 ID (C로 시작). 봇을 채널에 초대해 주세요: /invite @Ringtopia">
          <input value={channel} onChange={(e) => setChannel(e.target.value)} placeholder="C0123ABCD" maxLength={21} className={fieldClass} />
        </Field>
        <FormError message={error} />
        {done && <p role="status" className="text-[14px] text-ink-soft">저장했어요.</p>}
        <button type="submit" disabled={busy} className="candy candy-white w-full">{busy ? "저장하는 중" : "채널 저장"}</button>
      </form>
    </Card>
  );
}
