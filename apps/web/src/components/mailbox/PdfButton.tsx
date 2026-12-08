"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { messageOf } from "../auth/AuthShell";

/**
 * PDF 받기 버튼. AI 문장을 쓰느라 수십 초 걸릴 수 있어 '만드는 중'을 보여 주고,
 * 실패하면 서버가 준 문장을 버튼 아래에 보여 준다. (새 탭에 JSON 오류가 뜨지 않게)
 */
export function PdfButton({ url, filename, children, className = "candy candy-white w-full mt-3", onDone }: {
  url: string;
  filename: string;
  children: React.ReactNode;
  className?: string;
  /** 받은 뒤 (예: 우체통 리포트를 읽음으로 다시 불러오기) */
  onDone?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const download = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.downloadPdf(url, filename);
      onDone?.();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" className={className} disabled={busy} onClick={download} aria-busy={busy}>
        {busy ? "PDF를 만드는 중… AI가 정리하느라 몇 분 걸릴 수 있어요" : children}
      </button>
      {error && <p role="alert" className="mt-1.5 text-[13px] text-pink-deep">{error}</p>}
    </>
  );
}
